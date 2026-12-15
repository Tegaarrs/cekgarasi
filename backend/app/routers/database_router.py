import csv
import io
import math
import re
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import engine, get_db, get_safe_db_summary

router = APIRouter(prefix="/api/database", tags=["Web Database Explorer"])


class SQLQueryRequest(BaseModel):
    query: str
    limit: Optional[int] = 200


ALLOWED_TABLES = [
    "segments",
    "brands",
    "car_models",
    "features",
    "users",
    "auth_otp_logs",
    "cars",
    "car_features",
    "favorites",
    "view_history",
    "test_drives",
    "ml_evaluasi_k",
    "ml_metrik",
    "ml_uji_skenario",
    "media_assets",
]


def _serialize_cell(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary {len(value):,} bytes>"
    if isinstance(value, time.struct_time):
        return str(value)
    return value


def _is_binary_column(col_meta: Dict[str, Any]) -> bool:
    col_type = str(col_meta.get("type", "")).upper()
    return any(tok in col_type for tok in ("BLOB", "BINARY", "BYTEA"))


def _quote_ident(name: str) -> str:
    return engine.dialect.identifier_preparer.quote(name)


@router.get("/info")
def get_database_info(db: Session = Depends(get_db)):
    summary = get_safe_db_summary(engine)
    inspector = inspect(engine)
    all_table_names = [t for t in inspector.get_table_names() if not t.startswith("alembic_")]

    total_records = 0
    for tbl in all_table_names:
        try:
            cnt = db.execute(text(f"SELECT COUNT(*) FROM {_quote_ident(tbl)}")).scalar() or 0
            total_records += cnt
        except Exception:
            pass

    return {
        "status": "connected",
        "dialect": summary["dialect"].upper(),
        "database_name": summary["database_name"],
        "host": summary["host"],
        "total_tables": len(all_table_names),
        "total_records": total_records,
        "is_production": summary["is_production"],
        "is_persistent": summary["is_persistent"],
        "engine_url": summary["safe_url"],
    }


@router.get("/tables")
def list_tables(db: Session = Depends(get_db)):
    inspector = inspect(engine)
    table_names = inspector.get_table_names()

    tables = []
    for tbl in table_names:
        if tbl.startswith("alembic_"):
            continue

        try:
            count = db.execute(text(f"SELECT COUNT(*) FROM {_quote_ident(tbl)}")).scalar() or 0
        except Exception:
            count = 0

        columns = []
        for col in inspector.get_columns(tbl):
            columns.append({
                "name": col["name"],
                "type": str(col["type"]),
                "nullable": col.get("nullable", True),
                "primary_key": bool(col.get("primary_key", False)),
            })

        tables.append({
            "table_name": tbl,
            "row_count": count,
            "column_count": len(columns),
            "columns": columns,
        })

    return sorted(tables, key=lambda x: x["table_name"])


@router.get("/tables/{table_name}")
def get_table_data(
    table_name: str,
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=200),
    q: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_dir: Optional[str] = "asc",
    db: Session = Depends(get_db),
):
    clean_table = re.sub(r"[^a-zA-Z0-9_]", "", table_name)
    inspector = inspect(engine)
    if clean_table not in inspector.get_table_names():
        raise HTTPException(status_code=404, detail=f"Tabel '{clean_table}' tidak ditemukan di database.")

    col_metas = inspector.get_columns(clean_table)
    columns = [col["name"] for col in col_metas]
    searchable_columns = [col["name"] for col in col_metas if not _is_binary_column(col)]

    quoted_table = _quote_ident(clean_table)
    count_sql = f"SELECT COUNT(*) FROM {quoted_table}"
    params: Dict[str, Any] = {}

    keyword = (q or search or "").strip()
    dialect_name = engine.dialect.name.lower()
    cast_type = "CHAR" if dialect_name == "mysql" else "TEXT"
    like_op = "ILIKE" if dialect_name == "postgresql" else "LIKE"
    where_clauses = []
    if keyword and searchable_columns:
        search_terms = [
            f"CAST({_quote_ident(col_name)} AS {cast_type}) {like_op} :search_query"
            for col_name in searchable_columns
        ]
        where_clauses.append(f"({' OR '.join(search_terms)})")
        params["search_query"] = f"%{keyword}%"

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    total_count = db.execute(text(f"{count_sql}{where_sql}"), params).scalar() or 0

    order_sql = ""
    if sort_by and sort_by in columns:
        direction = "DESC" if str(sort_dir).lower() == "desc" else "ASC"
        order_sql = f" ORDER BY {_quote_ident(sort_by)} {direction}"
    elif "id" in columns:
        order_sql = f" ORDER BY {_quote_ident('id')} ASC"

    offset = (page - 1) * limit
    select_sql = f"SELECT * FROM {quoted_table}{where_sql}{order_sql} LIMIT :limit OFFSET :offset"
    params["limit"] = limit
    params["offset"] = offset

    result = db.execute(text(select_sql), params)
    rows = [{k: _serialize_cell(v) for k, v in r.items()} for r in result.mappings()]

    return {
        "table_name": clean_table,
        "columns": columns,
        "rows": rows,
        "total": total_count,
        "page": page,
        "limit": limit,
        "total_pages": math.ceil(total_count / limit) if total_count > 0 else 1,
    }


@router.post("/query")
def execute_sql_query(
    payload: SQLQueryRequest,
    admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db),
):
    query_str = payload.query.strip()

    clean_check = query_str.lstrip(" \t\n\r;(").upper()
    allowed_prefixes = ("SELECT", "WITH", "SHOW", "EXPLAIN", "PRAGMA", "DESCRIBE")
    if not clean_check.startswith(allowed_prefixes):
        raise HTTPException(
            status_code=400,
            detail="Demi keamanan data, hanya query baca (SELECT / WITH / SHOW / EXPLAIN / PRAGMA) yang diizinkan melalui Web SQL Console.",
        )

    forbidden = ["DROP", "DELETE", "TRUNCATE", "UPDATE", "INSERT", "ALTER", "REPLACE"]
    for word in forbidden:
        if re.search(r"\b" + word + r"\b", query_str, re.IGNORECASE):
            raise HTTPException(
                status_code=400,
                detail=f"Operasi manipulasi data '{word}' tidak diizinkan di Web SQL Console.",
            )

    max_rows = min(max(int(payload.limit or 200), 1), 1000)
    start_time = time.time()
    try:
        result = db.execute(text(query_str))
        elapsed_ms = round((time.time() - start_time) * 1000, 2)

        if result.returns_rows:
            columns = list(result.keys())
            rows = [
                {k: _serialize_cell(v) for k, v in r.items()}
                for r in result.mappings().fetchmany(max_rows)
            ]
            return {
                "status": "success",
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "elapsed_ms": elapsed_ms,
            }
        return {
            "status": "success",
            "message": "Query berhasil dieksekusi.",
            "elapsed_ms": elapsed_ms,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error saat mengeksekusi SQL: {str(e)}")


@router.get("/export/{table_name}")
def export_table(
    table_name: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
):
    clean_table = re.sub(r"[^a-zA-Z0-9_]", "", table_name)
    inspector = inspect(engine)
    if clean_table not in inspector.get_table_names():
        raise HTTPException(status_code=404, detail="Tabel tidak ditemukan.")

    result = db.execute(text(f"SELECT * FROM {_quote_ident(clean_table)}"))
    rows = [{k: _serialize_cell(v) for k, v in r.items()} for r in result.mappings().fetchall()]

    if format == "csv":
        output = io.StringIO()
        if rows:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={clean_table}.csv"},
        )

    return rows
