from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass

import snowflake.connector
from snowflake.connector import DictCursor


@dataclass
class TableProfile:
    table_name: str
    total_rows: int
    columns: list[dict]          # [{name, type, null_count, distinct_count}]
    sample_rows: list[dict]      # up to 10 rows for LLM context
    duplicate_count: int
    stats: dict                  # numeric column stats (min/max/avg/stddev)


def _env(key: str) -> str:
    val = os.environ.get(key)
    if not val:
        raise EnvironmentError(f"Required env var '{key}' is not set")
    return val


@contextmanager
def _connection():
    conn = snowflake.connector.connect(
        account=_env("SNOWFLAKE_ACCOUNT"),
        user=_env("SNOWFLAKE_USER"),
        password=_env("SNOWFLAKE_PASSWORD"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        database=_env("SNOWFLAKE_DATABASE"),
        schema=os.environ.get("SNOWFLAKE_SCHEMA", "PUBLIC"),
    )
    try:
        yield conn
    finally:
        conn.close()


def profile_table(table_name: str) -> TableProfile:
    """Run a suite of SQL quality checks and return a structured profile."""
    safe_name = _sanitize(table_name)

    with _connection() as conn:
        cur = conn.cursor(DictCursor)

        total_rows: int = cur.execute(
            f"SELECT COUNT(*) AS cnt FROM {safe_name}"
        ).fetchone()["CNT"]

        columns_raw = cur.execute(
            "SELECT COLUMN_NAME, DATA_TYPE "
            "FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_NAME = %s "
            "ORDER BY ORDINAL_POSITION",
            (table_name.upper(),),
        ).fetchall()

        columns: list[dict] = []
        for col in columns_raw:
            col_name = col["COLUMN_NAME"]
            null_count = cur.execute(
                f"SELECT COUNT(*) AS cnt FROM {safe_name} WHERE {col_name} IS NULL"
            ).fetchone()["CNT"]
            distinct_count = cur.execute(
                f"SELECT COUNT(DISTINCT {col_name}) AS cnt FROM {safe_name}"
            ).fetchone()["CNT"]
            columns.append(
                {
                    "name": col_name,
                    "type": col["DATA_TYPE"],
                    "null_count": null_count,
                    "null_pct": round(null_count / total_rows * 100, 2) if total_rows else 0,
                    "distinct_count": distinct_count,
                }
            )

        sample_rows = cur.execute(
            f"SELECT * FROM {safe_name} LIMIT 10"
        ).fetchall()

        # Approximate duplicate detection via row hash
        col_list = ", ".join(c["name"] for c in columns)
        dup_result = cur.execute(
            f"""
            SELECT COUNT(*) AS cnt FROM (
                SELECT {col_list}, COUNT(*) AS n
                FROM {safe_name}
                GROUP BY {col_list}
                HAVING n > 1
            )
            """
        ).fetchone()
        duplicate_count: int = dup_result["CNT"] if dup_result else 0

        numeric_cols = [c["name"] for c in columns if "NUMBER" in c["type"] or "FLOAT" in c["type"] or "INT" in c["type"]]
        stats: dict = {}
        for nc in numeric_cols:
            row = cur.execute(
                f"SELECT MIN({nc}) AS mn, MAX({nc}) AS mx, AVG({nc}) AS avg, STDDEV({nc}) AS sd FROM {safe_name}"
            ).fetchone()
            if row:
                stats[nc] = {
                    "min": row["MN"],
                    "max": row["MX"],
                    "avg": float(row["AVG"]) if row["AVG"] is not None else None,
                    "stddev": float(row["SD"]) if row["SD"] is not None else None,
                }

    return TableProfile(
        table_name=table_name,
        total_rows=total_rows,
        columns=columns,
        sample_rows=list(sample_rows),
        duplicate_count=duplicate_count,
        stats=stats,
    )


def _sanitize(name: str) -> str:
    """Reject names with anything other than word chars and dots/quotes."""
    import re
    if not re.fullmatch(r'[\w."]+', name):
        raise ValueError(f"Invalid table name: {name!r}")
    return name
