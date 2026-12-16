import logging
import os
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, inspect, text as sa_text
from sqlalchemy.orm import declarative_base, sessionmaker

try:
    import numpy as _np
    from psycopg2.extensions import AsIs as _PgAsIs, register_adapter as _pg_register_adapter

    _pg_register_adapter(_np.float64, lambda v: _PgAsIs(float(v)))
    _pg_register_adapter(_np.float32, lambda v: _PgAsIs(float(v)))
    _pg_register_adapter(_np.int64, lambda v: _PgAsIs(int(v)))
    _pg_register_adapter(_np.int32, lambda v: _PgAsIs(int(v)))
except Exception:
    pass

load_dotenv()

logger = logging.getLogger("cekgarasi.db")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
SQLITE_PATH = os.path.join(DATA_DIR, "cekgarasi.db").replace("\\", "/")
DEFAULT_SQLITE_URL = f"sqlite:///{SQLITE_PATH}"


def normalize_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL (Supabase/Vercel), MySQL (Railway), and relative SQLite URLs safely."""
    url = (raw_url or "").strip()
    if not url:
        return DEFAULT_SQLITE_URL

    lower = url.lower()
    if lower.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif lower.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    elif lower.startswith("mysql://"):
        url = "mysql+pymysql://" + url[len("mysql://"):]
    elif lower.startswith("mysql2://"):
        url = "mysql+pymysql://" + url[len("mysql2://"):]

    if url.lower().startswith("postgresql+psycopg2://"):
        parts = urlsplit(url)
        query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
        # Supabase / managed Postgres requires TLS; enforce sslmode=require when omitted
        host_lower = (parts.hostname or "").lower()
        if ("supabase" in host_lower or "pooler" in host_lower) and "sslmode" not in {
            k.lower() for k in query_items
        }:
            query_items["sslmode"] = "require"
        url = urlunsplit((
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(query_items),
            parts.fragment,
        ))
    elif url.lower().startswith("mysql+pymysql://"):
        parts = urlsplit(url)
        query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
        if "charset" not in {k.lower() for k in query_items}:
            query_items["charset"] = "utf8mb4"
        url = urlunsplit((
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(query_items),
            parts.fragment,
        ))
    elif url.lower().startswith("sqlite:///") and not url.lower().startswith("sqlite:///:memory:"):
        raw_path = url[len("sqlite:///"):]
        if raw_path and not os.path.isabs(raw_path):
            cwd_candidate = os.path.abspath(raw_path)
            backend_candidate = os.path.abspath(os.path.join(BASE_DIR, raw_path))
            if os.path.isfile(cwd_candidate):
                resolved = cwd_candidate
            elif os.path.isfile(backend_candidate) or os.path.isdir(os.path.dirname(backend_candidate)):
                resolved = backend_candidate
            else:
                resolved = cwd_candidate
            url = "sqlite:///" + resolved.replace("\\", "/")

    return url


def resolve_database_url() -> tuple[str, str]:
    """Resolve DB URL from env vars (prefer PostgreSQL/Supabase or Railway MySQL over local SQLite)."""
    db_url = (os.getenv("DATABASE_URL") or "").strip()
    if db_url and not is_sqlite_url(db_url):
        return normalize_database_url(db_url), "DATABASE_URL"

    for env_key in (
        "POSTGRES_URL_NON_POOLING",
        "POSTGRES_URL",
        "POSTGRES_PRISMA_URL",
        "MYSQL_PRIVATE_URL",
        "MYSQL_URL",
    ):
        val = (os.getenv(env_key) or "").strip()
        if val:
            return normalize_database_url(val), env_key

    if db_url:
        return normalize_database_url(db_url), "DATABASE_URL"

    return DEFAULT_SQLITE_URL, "local_sqlite_default"


def is_sqlite_url(url: str) -> bool:
    return (url or "").strip().lower().startswith("sqlite")


def build_engine(db_url: str):
    """Create a SQLAlchemy engine tuned for either SQLite (local) or MySQL (production)."""
    normalized = normalize_database_url(db_url)
    if is_sqlite_url(normalized):
        eng = create_engine(
            normalized,
            connect_args={"check_same_thread": False},
            echo=False,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return eng

    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        max_overflow=10,
        echo=False,
    )


DATABASE_URL, DATABASE_URL_SOURCE = resolve_database_url()
engine = build_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_safe_db_summary(target_engine=None) -> dict:
    """Return connection metadata safe for logs, /api/health, and UI (never exposes passwords)."""
    eng = target_engine or engine
    dialect = eng.dialect.name.lower()
    is_persistent = dialect != "sqlite"
    is_railway = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"))
    is_production = bool(is_persistent or is_railway)

    if dialect == "sqlite":
        db_file = os.path.basename(eng.url.database or "cekgarasi.db")
        host = "local-file"
        safe_url = f"sqlite:///{db_file}"
        db_name = db_file
    else:
        host = eng.url.host or "remote-host"
        port = f":{eng.url.port}" if eng.url.port else ""
        db_name = eng.url.database or "railway"
        safe_url = f"{eng.url.drivername}://{host}{port}/{db_name}"

    return {
        "dialect": dialect,
        "is_persistent": is_persistent,
        "is_production": is_production,
        "database_name": db_name,
        "host": host,
        "source": DATABASE_URL_SOURCE if target_engine is None else "custom",
        "safe_url": safe_url,
    }


def wait_for_db_ready(target_engine=None, max_attempts: int = 10, base_delay: float = 2.0) -> None:
    """
    Verify DB connectivity on startup.
    For external DBs (Railway MySQL), retries during container cold-start and FAILS FAST
    instead of silently falling back to ephemeral SQLite.
    """
    eng = target_engine or engine
    summary = get_safe_db_summary(eng)
    attempts = 1 if summary["dialect"] == "sqlite" else max(1, int(max_attempts))

    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with eng.connect() as conn:
                conn.execute(sa_text("SELECT 1"))
            if attempt > 1:
                logger.info(
                    "Koneksi database (%s @ %s) berhasil pada percobaan ke-%d.",
                    summary["dialect"],
                    summary["host"],
                    attempt,
                )
            return
        except Exception as exc:
            last_err = exc
            if attempt < attempts:
                logger.warning(
                    "Menunggu database %s (%s) siap... percobaan %d/%d gagal: %s",
                    summary["dialect"],
                    summary["host"],
                    attempt,
                    attempts,
                    exc,
                )
                time.sleep(base_delay)

    raise RuntimeError(
        f"GAGAL terhubung ke database produksi ({summary['safe_url']}) setelah {attempts} percobaan. "
        f"Aplikasi dihentikan (fail-fast) agar data tidak jatuh ke SQLite sementara. Error terakhir: {last_err}"
    ) from last_err


def ensure_user_identity_columns(target_engine=None) -> None:
    """Idempotently add newer optional columns on users table for older SQLite/MySQL schemas."""
    eng = target_engine or engine
    inspector = inspect(eng)
    if "users" not in inspector.get_table_names():
        return

    dt_type = "TIMESTAMP" if eng.dialect.name.lower() == "postgresql" else "DATETIME"
    existing_cols = {col["name"].lower() for col in inspector.get_columns("users")}
    columns_to_add = [
        ("nama_depan", "VARCHAR(60)"),
        ("nama_belakang", "VARCHAR(60)"),
        ("nik", "VARCHAR(20)"),
        ("jenis_kelamin", "VARCHAR(20)"),
        ("tanggal_lahir", "VARCHAR(20)"),
        ("pekerjaan", "VARCHAR(80)"),
        ("kota_domisili", "VARCHAR(80)"),
        ("alamat_lengkap", "VARCHAR(255)"),
        ("slip_gaji_nominal", "BIGINT"),
        ("slip_gaji_url", "TEXT"),
        ("slip_gaji_filename", "VARCHAR(190)"),
        ("auth_provider", "VARCHAR(30)"),
        ("otp_terakhir", "VARCHAR(10)"),
        ("otp_expires_at", dt_type),
        ("terakhir_login_at", dt_type),
        ("terakhir_reset_at", dt_type),
        ("password_terdaftar", "VARCHAR(120)"),
    ]
    for col_name, col_type in columns_to_add:
        if col_name.lower() in existing_cols:
            continue
        try:
            with eng.begin() as conn:
                conn.execute(sa_text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}"))
        except Exception as exc:
            logger.warning("Gagal menambahkan kolom opsional users.%s: %s", col_name, exc)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_auth_users_synced(target_engine=None) -> None:
    """Ensure demo accounts exist and repair any mock/missing bcrypt hashes on startup."""
    from . import auth, models

    eng = target_engine or engine
    models.Base.metadata.create_all(bind=eng)
    session_factory = SessionLocal if target_engine is None else sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = session_factory()
    try:
        demo_accounts = [
            {
                "email": "admin@cekgarasi.test",
                "nama": "Admin Dealer CekGarasi",
                "role": "admin",
                "password": "adminsecretpassword123",
            },
            {
                "email": "buyer@cekgarasi.test",
                "nama": "Pembeli Demo CekGarasi",
                "role": "pembeli",
                "password": "buyersecretpassword123",
            },
        ]
        changed = False
        for acc in demo_accounts:
            existing = db.query(models.User).filter(models.User.email == acc["email"]).first()
            if not existing:
                db.add(models.User(
                    nama=acc["nama"],
                    email=acc["email"],
                    role=acc["role"],
                    hp_terverifikasi=1,
                    is_active=1,
                    password_terdaftar=acc["password"],
                    password_hash=auth.hash_password(acc["password"]),
                ))
                changed = True

        users = db.query(models.User).all()
        for u in users:
            pw_plain = (u.password_terdaftar or "").strip()
            pwh = (u.password_hash or "").strip()
            is_real_bcrypt = pwh.startswith(("$2a$", "$2b$", "$2y$"))
            if not is_real_bcrypt:
                target_pw = pw_plain or "password123"
                u.password_terdaftar = target_pw
                u.password_hash = auth.hash_password(target_pw)
                changed = True

        if changed:
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_clean_dataset_and_metrics_synced(target_engine=None) -> None:
    """
    One-time idempotent alignment for existing production DBs (e.g., Railway MySQL)
    that bootstrapped before the authoritative 609-row used_car.csv + K-Medoids update:
    - Removes legacy corrupted row #610 ('Xenia Kalcer', 61300 rb km) if present.
    - Restores exact CSV feature rows on IDs (242, 427, 494, 600, 605) if they still carry legacy total_fitur=8.
    - Ensures dual-model K-Means & K-Medoids metrics exist in ml_metrik.
    Never overwrites future admin car additions.
    """
    from . import models

    eng = target_engine or engine
    session_factory = SessionLocal if target_engine is None else sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = session_factory()
    try:
        changed = False

        # 1. Remove legacy corrupted row #610 ('Xenia Kalcer' with typo 61,300 rb km) if still present
        legacy_610 = (
            db.query(models.Car)
            .filter(models.Car.id == 610, models.Car.nama_mobil == "Xenia Kalcer")
            .first()
        )
        if legacy_610 and float(legacy_610.jarak_tempuh_ribu_km) > 1000.0:
            old_model_id = legacy_610.model_id
            db.query(models.CarFeature).filter(models.CarFeature.car_id == 610).delete(synchronize_session=False)
            db.query(models.Favorite).filter(models.Favorite.car_id == 610).delete(synchronize_session=False)
            db.query(models.ViewHistory).filter(models.ViewHistory.car_id == 610).delete(synchronize_session=False)
            db.query(models.TestDrive).filter(models.TestDrive.car_id == 610).delete(synchronize_session=False)
            db.delete(legacy_610)
            db.flush()
            if old_model_id and db.query(models.Car).filter(models.Car.model_id == old_model_id).count() == 0:
                db.query(models.CarModel).filter(models.CarModel.id == old_model_id).delete(synchronize_session=False)
            changed = True

        # 2. Repair the 5 legacy rows if they still carry total_fitur=8 instead of used_car.csv values
        legacy_5 = (
            db.query(models.Car)
            .filter(models.Car.id.in_([242, 427, 494, 600, 605]), models.Car.total_fitur == 8)
            .all()
        )
        if legacy_5:
            csv_fixes = {
                242: (2, ["auto retract mirror", "electric parking brake"]),
                427: (0, []),
                494: (1, ["auto retract mirror"]),
                600: (2, ["auto retract mirror", "keyless push start"]),
                605: (1, ["auto retract mirror"]),
            }
            feat_by_code = {f.kode.strip(): f.id for f in db.query(models.Feature).all()}
            for c_obj in legacy_5:
                tf, codes = csv_fixes[c_obj.id]
                c_obj.total_fitur = tf
                db.query(models.CarFeature).filter(models.CarFeature.car_id == c_obj.id).delete(synchronize_session=False)
                for code in codes:
                    if code in feat_by_code:
                        db.add(models.CarFeature(car_id=c_obj.id, feature_id=feat_by_code[code]))
            changed = True

        # 3. Ensure dual-model K-Means + K-Medoids FasterPAM metrics are present in ml_metrik
        dual_metrics = [
            ("davies_bouldin", 1.1081, "Davies-Bouldin Index K-Means (K=3, 609 unit)"),
            ("calinski_harabasz", 283.96, "Calinski-Harabasz Index K-Means (K=3, 609 unit)"),
            ("kmedoids_silhouette", 0.3028, "Silhouette Score K-Medoids FasterPAM (K=3, 609 unit)"),
            ("kmedoids_davies_bouldin", 1.1104, "Davies-Bouldin Index K-Medoids FasterPAM (K=3, 609 unit)"),
            ("kmedoids_calinski_harabasz", 277.34, "Calinski-Harabasz Index K-Medoids FasterPAM (K=3, 609 unit)"),
            ("ari_kmeans_vs_kmedoids", 0.8167, "Adjusted Rand Index K-Means vs K-Medoids FasterPAM (K=3)"),
            ("konsensus_kmeans_kmedoids_persen", 93.27, "Persentase kesepakatan segmen K-Means vs K-Medoids (K=3)"),
        ]
        existing_keys = {m.kunci for m in db.query(models.MLMetrik).all()}
        for kunci, nilai, ket in dual_metrics:
            if kunci not in existing_keys:
                db.add(models.MLMetrik(kunci=kunci, nilai=nilai, keterangan=ket))
                changed = True

        if changed:
            db.commit()
            logger.info("Sinkronisasi dataset 609 unit & metrik dual-model (K-Means + K-Medoids) selesai.")
    except Exception as exc:
        db.rollback()
        logger.warning("Sinkronisasi metrik dual-model dilewati: %s", exc)
    finally:
        db.close()


def init_database(target_engine=None) -> dict:
    """
    Full startup DB initialization sequence:
    1. Wait for DB (fail-fast for remote MySQL).
    2. Create schema tables (including media_assets).
    3. Ensure optional identity columns on users table.
    4. Idempotent 1-time bootstrap from cekgarasi.db when remote DB is empty.
    5. Align legacy 610-row anomaly & dual-model metrics if needed.
    6. Ensure demo accounts and bcrypt hashes are valid.
    """
    from . import models
    from .bootstrap_mysql import bootstrap_from_sqlite_if_empty

    eng = target_engine or engine
    summary = get_safe_db_summary(eng)
    logger.info(
        "Inisialisasi database CekGarasi: dialect=%s persistent=%s target=%s",
        summary["dialect"],
        summary["is_persistent"],
        summary["safe_url"],
    )

    wait_for_db_ready(eng)
    models.Base.metadata.create_all(bind=eng)
    ensure_user_identity_columns(eng)

    if summary["dialect"] != "sqlite":
        bootstrap_from_sqlite_if_empty(eng)

    ensure_clean_dataset_and_metrics_synced(eng)
    ensure_auth_users_synced(eng)
    return summary
