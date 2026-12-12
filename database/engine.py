"""SQLAlchemy engine creation and live connection verification."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from database.config import ConfigurationError, DatabaseConfig, load_db_config

_ENGINE: Engine | None = None


@dataclass(frozen=True)
class ConnectionCheckResult:
    """Result of a database health/connection verification check."""

    ok: bool
    database: str | None = None
    timezone: str | None = None
    select_one: int | None = None
    error: str | None = None


def create_db_engine(
    config: DatabaseConfig | None = None,
    *,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout: int = 30,
    pool_recycle: int = 1800,
    echo: bool = False,
) -> Engine:
    """Create a SQLAlchemy Engine from validated environment configuration."""
    cfg = config if config is not None else load_db_config()
    return create_engine(
        cfg.sqlalchemy_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
        echo=echo,
        future=True,
    )


def get_engine() -> Engine:
    """Return a lazily initialized shared Engine instance."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = create_db_engine()
    return _ENGINE


def dispose_engine() -> None:
    """Dispose the shared Engine instance if initialized."""
    global _ENGINE
    if _ENGINE is not None:
        _ENGINE.dispose()
        _ENGINE = None


def _sanitize_error(exc: Exception, secret: str | None = None) -> str:
    """Return a concise error message without leaking passwords or secrets."""
    msg = str(exc)
    if secret:
        msg = msg.replace(secret, "***")
    return f"{type(exc).__name__}: {msg}"


def verify_connection(engine: Engine | None = None) -> ConnectionCheckResult:
    """Verify PostgreSQL connectivity, database name, and timezone."""
    secret: str | None = None
    try:
        target_engine = engine if engine is not None else get_engine()
        secret = getattr(target_engine.url, "password", None)
        with target_engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT 1 AS ok, current_database() AS db_name, "
                    "current_setting('TimeZone') AS tz"
                )
            ).one()
        return ConnectionCheckResult(
            ok=True,
            database=str(row.db_name),
            timezone=str(row.tz),
            select_one=int(row.ok),
        )
    except (ConfigurationError, SQLAlchemyError, Exception) as exc:
        return ConnectionCheckResult(
            ok=False,
            error=_sanitize_error(exc, secret=secret),
        )
