"""
Idempotent initial data bootstrap from local SQLite (backend/data/cekgarasi.db)
into a fresh remote MySQL database (e.g., Railway Managed MySQL).

Runs automatically once on startup ONLY when:
- Target database dialect is not SQLite (unless allow_sqlite_target=True in tests), AND
- Target `cars` table is empty (0 rows).

Can also be invoked manually:
    python -m backend.app.bootstrap_mysql
"""

import argparse
import json
import logging
import os
import sqlite3
from datetime import date, datetime, time as dt_time
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import Date, DateTime, DECIMAL, Float, Integer, JSON, SmallInteger, BigInteger, Time, text
from sqlalchemy.orm import sessionmaker

from . import models
from .db import SQLITE_PATH, engine as default_engine, wait_for_db_ready, ensure_user_identity_columns
from .routers.media_router import (
    FRONTEND_UPLOADS_DIR,
    normalize_car_media_fields,
    store_media_asset,
)

logger = logging.getLogger("cekgarasi.bootstrap")

# Strict foreign-key topological order
BOOTSTRAP_MODELS = [
    models.Segment,
    models.Brand,
    models.CarModel,
    models.Feature,
    models.User,
    models.Car,
    models.CarFeature,
    models.Favorite,
    models.ViewHistory,
    models.TestDrive,
    models.MLEvaluasiK,
    models.MLMetrik,
    models.MLUjiSkenario,
    models.AuthOtpLog,
    models.SmtpSetting,
    models.WhatsAppSetting,
]

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def _coerce_value(col, val: Any) -> Any:
    if val is None:
        return None

    col_type = col.type

    if isinstance(col_type, JSON):
        if isinstance(val, (list, dict)):
            return val
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                return None
            try:
                return json.loads(stripped)
            except Exception:
                return [stripped]
        return val

    if isinstance(col_type, DateTime):
        if isinstance(val, datetime):
            return val.replace(microsecond=0)
        if isinstance(val, str):
            s = val.strip().rstrip("Z")
            if not s:
                return None
            return datetime.fromisoformat(s).replace(microsecond=0)
        return val

    if isinstance(col_type, Date):
        if isinstance(val, date) and not isinstance(val, datetime):
            return val
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return None
            return date.fromisoformat(s[:10])
        return val

    if isinstance(col_type, Time):
        if isinstance(val, dt_time):
            return val.replace(microsecond=0)
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return None
            return dt_time.fromisoformat(s).replace(microsecond=0)
        return val

    if isinstance(col_type, DECIMAL):
        return Decimal(str(val))

    if isinstance(col_type, (Integer, SmallInteger, BigInteger)):
        return int(val)

    if isinstance(col_type, Float):
        return float(val)

    return val


def _collect_upload_filenames_from_car(foto_url: Optional[str], foto_gallery: Any) -> set[str]:
    found: set[str] = set()
    candidates = []
    if isinstance(foto_url, str):
        candidates.append(foto_url)
    if isinstance(foto_gallery, list):
        candidates.extend(x for x in foto_gallery if isinstance(x, str))

    for url in candidates:
        clean = url.strip()
        if "/images/uploads/" in clean:
            fname = os.path.basename(clean.split("?", 1)[0])
            if fname:
                found.add(fname)
    return found


def _migrate_disk_uploads(target_db, referenced_filenames: set[str], uploads_dir: str) -> int:
    """Import referenced upload files (plus any remaining images in uploads_dir) into media_assets."""
    if not os.path.isdir(uploads_dir):
        return 0

    files_to_import: set[str] = set(referenced_filenames)
    for fname in os.listdir(uploads_dir):
        if fname.lower().endswith(IMAGE_EXTENSIONS):
            files_to_import.add(fname)

    imported = 0
    for fname in sorted(files_to_import):
        safe_name = os.path.basename(fname)
        full_path = os.path.join(uploads_dir, safe_name)
        if not os.path.isfile(full_path):
            continue
        exists = target_db.query(models.MediaAsset.id).filter(models.MediaAsset.filename == safe_name).first()
        if exists:
            continue
        try:
            with open(full_path, "rb") as f:
                raw_bytes = f.read()
            if len(raw_bytes) < 32:
                continue
            store_media_asset(
                target_db,
                filename=safe_name,
                raw_bytes=raw_bytes,
                optimize=True,
                commit=False,
            )
            imported += 1
        except Exception as exc:
            logger.warning("Gagal memigrasikan file upload '%s' ke media_assets: %s", safe_name, exc)

    return imported


def bootstrap_from_sqlite_if_empty(
    target_engine=None,
    source_sqlite_path: Optional[str] = None,
    uploads_dir: Optional[str] = None,
    allow_sqlite_target: bool = False,
) -> dict:
    """
    Copy initial dataset from cekgarasi.db into target DB once when `cars` is empty.
    Never overwrites or truncates populated tables.
    """
    eng = target_engine or default_engine
    dialect = eng.dialect.name.lower()

    if dialect == "sqlite" and not allow_sqlite_target:
        return {"bootstrapped": False, "reason": "target_is_local_sqlite"}

    src_path = source_sqlite_path or SQLITE_PATH
    if not os.path.isfile(src_path):
        logger.warning("File sumber SQLite tidak ditemukan di '%s'. Bootstrap dilewati.", src_path)
        return {"bootstrapped": False, "reason": "source_sqlite_missing", "source_path": src_path}

    models.Base.metadata.create_all(bind=eng)

    TargetSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    target_db = TargetSession()

    try:
        existing_cars = target_db.execute(text("SELECT COUNT(*) FROM cars")).scalar() or 0
        if existing_cars > 0:
            logger.info("Bootstrap awal dilewati: tabel cars sudah terisi (%d unit).", existing_cars)
            return {
                "bootstrapped": False,
                "reason": "already_populated",
                "cars_count": int(existing_cars),
            }

        logger.info("Memulai bootstrap awal 1x dari '%s' ke database %s...", src_path, dialect)

        if dialect == "mysql":
            target_db.execute(
                text("SET SESSION sql_mode = CONCAT_WS(',', NULLIF(@@sql_mode, ''), 'NO_AUTO_VALUE_ON_ZERO')")
            )

        src_conn = sqlite3.connect(src_path)
        src_conn.row_factory = sqlite3.Row
        src_cur = src_conn.cursor()

        try:
            src_tables = {
                r[0]
                for r in src_cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }

            copied_counts: dict[str, int] = {}
            referenced_uploads: set[str] = set()
            valid_user_ids: set[int] = set()
            valid_segment_ids: set[int] = set()

            for model_cls in BOOTSTRAP_MODELS:
                table = model_cls.__table__
                table_name = table.name
                if table_name not in src_tables:
                    copied_counts[table_name] = 0
                    continue

                quoted_tbl = eng.dialect.identifier_preparer.quote(table_name)
                already_rows = target_db.execute(text(f"SELECT COUNT(*) FROM {quoted_tbl}")).scalar() or 0
                if already_rows > 0:
                    logger.info("Tabel '%s' sudah memiliki %d baris, dilewati.", table_name, already_rows)
                    if table_name == "segments":
                        valid_segment_ids = {r[0] for r in target_db.query(models.Segment.id).all()}
                    elif table_name == "users":
                        valid_user_ids = {r[0] for r in target_db.query(models.User.id).all()}
                    copied_counts[table_name] = 0
                    continue

                src_cols = {
                    r[1] for r in src_cur.execute(f"PRAGMA table_info(`{table_name}`)").fetchall()
                }
                orm_cols = [c for c in table.columns if c.name in src_cols]
                col_names = [c.name for c in orm_cols]

                select_cols_sql = ", ".join(f"`{name}`" for name in col_names)
                src_rows = src_cur.execute(f"SELECT {select_cols_sql} FROM `{table_name}`").fetchall()

                inserted = 0
                for raw_row in src_rows:
                    row_data = {col.name: _coerce_value(col, raw_row[col.name]) for col in orm_cols}

                    # Defensive FK sanitization for nullable references
                    if table_name == "users":
                        if row_data.get("segmen_awal_id") not in valid_segment_ids:
                            row_data["segmen_awal_id"] = None
                    elif table_name == "cars":
                        if row_data.get("dibuat_oleh") not in valid_user_ids:
                            row_data["dibuat_oleh"] = None
                        clean_url, clean_gallery = normalize_car_media_fields(
                            target_db,
                            row_data.get("foto_url"),
                            row_data.get("foto_gallery"),
                            car_hint=f"car_{row_data.get('id', inserted)}",
                        )
                        row_data["foto_url"] = clean_url
                        row_data["foto_gallery"] = clean_gallery
                        referenced_uploads.update(
                            _collect_upload_filenames_from_car(clean_url, clean_gallery)
                        )

                    target_db.add(model_cls(**row_data))
                    inserted += 1

                target_db.flush()
                copied_counts[table_name] = inserted

                if table_name == "segments":
                    valid_segment_ids = {r[0] for r in target_db.query(models.Segment.id).all()}
                elif table_name == "users":
                    valid_user_ids = {r[0] for r in target_db.query(models.User.id).all()}

            # Also import referenced & local upload images into media_assets
            media_from_disk = _migrate_disk_uploads(
                target_db,
                referenced_filenames=referenced_uploads,
                uploads_dir=uploads_dir or FRONTEND_UPLOADS_DIR,
            )
            total_media = target_db.query(models.MediaAsset).count()
            copied_counts["media_assets"] = total_media

            if dialect == "postgresql":
                for model_cls in BOOTSTRAP_MODELS + [models.MediaAsset]:
                    tbl = model_cls.__table__
                    if "id" in tbl.c and tbl.c["id"].autoincrement is not False:
                        tname = tbl.name
                        target_db.execute(
                            text(
                                f"SELECT setval(pg_get_serial_sequence('{tname}', 'id'), "
                                f"COALESCE((SELECT MAX(id) FROM \"{tname}\"), 1), "
                                f"(SELECT COUNT(*) > 0 FROM \"{tname}\"))"
                            )
                        )

            target_db.commit()
            logger.info(
                "Bootstrap selesai! Ringkasan baris disalin: %s (media dari disk: %d, total media_assets: %d)",
                copied_counts,
                media_from_disk,
                total_media,
            )
            return {
                "bootstrapped": True,
                "copied_counts": copied_counts,
                "media_from_disk": media_from_disk,
            }
        finally:
            src_conn.close()
    except Exception:
        target_db.rollback()
        logger.exception("Bootstrap dari SQLite gagal dan di-rollback.")
        raise
    finally:
        target_db.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Bootstrap data CekGarasi dari SQLite ke database aktif (MySQL).")
    parser.add_argument("--source", default=SQLITE_PATH, help="Path file SQLite sumber (default: backend/data/cekgarasi.db)")
    parser.add_argument("--allow-sqlite-target", action="store_true", help="Izinkan bootstrap ke target SQLite (khusus pengujian)")
    args = parser.parse_args()

    wait_for_db_ready(default_engine)
    models.Base.metadata.create_all(bind=default_engine)
    ensure_user_identity_columns(default_engine)
    result = bootstrap_from_sqlite_if_empty(
        target_engine=default_engine,
        source_sqlite_path=args.source,
        allow_sqlite_target=args.allow_sqlite_target,
    )
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
