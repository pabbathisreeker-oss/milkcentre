"""Database package for configuration, engine, and session management."""

from database.config import (
    REQUIRED_DB_ENV_VARS,
    ConfigurationError,
    DatabaseConfig,
    load_db_config,
)
from database.engine import (
    ConnectionCheckResult,
    create_db_engine,
    dispose_engine,
    get_engine,
    verify_connection,
)
from database.session import create_session_factory, get_session

__all__ = [
    "REQUIRED_DB_ENV_VARS",
    "ConfigurationError",
    "ConnectionCheckResult",
    "DatabaseConfig",
    "create_db_engine",
    "create_session_factory",
    "dispose_engine",
    "get_engine",
    "get_session",
    "load_db_config",
    "verify_connection",
]
