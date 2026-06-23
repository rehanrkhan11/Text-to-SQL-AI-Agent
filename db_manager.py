from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text, inspect, event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, ProgrammingError, DatabaseError

import config

logger = logging.getLogger(__name__)

WRITE_KEYWORDS = {"INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE", "ALTER"}


def _is_write_query(sql):
    first_token = sql.strip().split()[0].upper()
    return first_token in WRITE_KEYWORDS


def _build_engine():
    url = (
        "mysql+pymysql://"
        + config.DB_USER
        + ":"
        + quote_plus(config.DB_PASSWORD)
        + "@"
        + config.DB_HOST
        + ":"
        + config.DB_PORT
        + "/"
        + config.DB_NAME
    )
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"connect_timeout": 10},
    )
    return engine


def _clean_exc(exc):
    msg = str(exc)
    if "(pymysql" in msg:
        start = msg.rfind("(pymysql")
        return msg[start:]
    return msg.split("\n")[0]


class DBManager:

    def __init__(self):
        self._engine = None

    def connect(self):
        try:
            self._engine = _build_engine()
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database connection established: %s", config.DB_NAME)
        except OperationalError as exc:
            raise ConnectionError(
                "Cannot connect to database '"
                + config.DB_NAME
                + "' at "
                + config.DB_HOST
                + ":"
                + config.DB_PORT
                + ". Check your .env credentials.\nDetail: "
                + str(exc)
            ) from exc

    @property
    def engine(self):
        if self._engine is None:
            raise RuntimeError("DBManager.connect() has not been called.")
        return self._engine

    def get_schema(self):
        inspector = inspect(self.engine)
        lines = ["Database: " + config.DB_NAME + "\n"]

        for table_name in inspector.get_table_names():
            lines.append("Table: " + table_name)
            columns = inspector.get_columns(table_name)

            try:
                pk_info = inspector.get_pk_constraint(table_name)
                pk_cols = set(pk_info.get("constrained_columns", []))
            except Exception:
                pk_cols = set()

            for col in columns:
                pk_marker = " [PK]" if col["name"] in pk_cols else ""
                nullable = "" if col.get("nullable", True) else " NOT NULL"
                lines.append(
                    "  - " + col["name"] + "  " + str(col["type"]) + nullable + pk_marker
                )
            lines.append("")

        return "\n".join(lines)

    def execute_query(self, sql):
        sql = sql.strip().rstrip(";")
        is_write = _is_write_query(sql)

        try:
            with self.engine.begin() as conn:
                result = conn.execute(text(sql))

                if not is_write:
                    rows = result.fetchall()
                    columns = list(result.keys())
                    return {
                        "success": True,
                        "is_write": False,
                        "columns": columns,
                        "rows": [tuple(r) for r in rows],
                        "rowcount": len(rows),
                        "error": None,
                    }
                else:
                    return {
                        "success": True,
                        "is_write": True,
                        "columns": [],
                        "rows": [],
                        "rowcount": result.rowcount,
                        "error": None,
                    }

        except ProgrammingError as exc:
            logger.warning("SQL error: %s", exc)
            return {
                "success": False,
                "is_write": is_write,
                "columns": [],
                "rows": [],
                "rowcount": 0,
                "error": "SQL error: " + _clean_exc(exc),
            }
        except OperationalError as exc:
            logger.error("Operational error: %s", exc)
            return {
                "success": False,
                "is_write": is_write,
                "columns": [],
                "rows": [],
                "rowcount": 0,
                "error": "Database connection error: " + _clean_exc(exc),
            }
        except DatabaseError as exc:
            logger.error("Database error: %s", exc)
            return {
                "success": False,
                "is_write": is_write,
                "columns": [],
                "rows": [],
                "rowcount": 0,
                "error": "Database error: " + _clean_exc(exc),
            }

    def is_write_query(self, sql):
        return _is_write_query(sql)