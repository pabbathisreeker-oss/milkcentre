"""Database environment configuration loader using python-dotenv."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

REQUIRED_DB_ENV_VARS: tuple[str, ...] = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)

_DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class ConfigurationError(ValueError):
    """Raised when required database configuration is missing or invalid."""


@dataclass(frozen=True)
class DatabaseConfig:
    """Validated PostgreSQL connection settings."""

    host: str
    port: int
    name: str
    user: str
    password: str = field(repr=False)
    sslmode: str | None = None

    @property
    def sqlalchemy_url(self) -> URL:
        """Build a SQLAlchemy connection URL without exposing credentials in logs."""
        query = {"sslmode": self.sslmode} if self.sslmode else {}
        return URL.create(
            drivername="postgresql+psycopg2",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query=query,
        )


def _get_env_or_secret(key: str) -> str:
    """Read config from process environment first, then Streamlit secrets if available."""
    val = (os.getenv(key) or "").strip()
    if val:
        return val
    try:
        import streamlit as st

        secret_val = st.secrets.get(key)
        if secret_val is not None:
            return str(secret_val).strip()
    except Exception:
        pass
    return ""


def load_db_config(
    env_path: str | Path | None = None,
    *,
    override: bool = False,
) -> DatabaseConfig:
    """Load and validate PostgreSQL configuration from .env, env vars, or Streamlit secrets."""
    target_env = Path(env_path) if env_path is not None else _DEFAULT_ENV_PATH
    if target_env.is_file():
        load_dotenv(dotenv_path=target_env, override=override)

    resolved = {var: _get_env_or_secret(var) for var in REQUIRED_DB_ENV_VARS}
    missing = [var for var, val in resolved.items() if not val]
    if missing:
        raise ConfigurationError(
            "Missing required database environment variable(s): "
            + ", ".join(missing)
        )

    raw_port = resolved["DB_PORT"]
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ConfigurationError(
            f"Invalid DB_PORT value '{raw_port}'; must be an integer between 1 and 65535."
        ) from exc

    if not 1 <= port <= 65535:
        raise ConfigurationError(
            f"Invalid DB_PORT value '{port}'; must be between 1 and 65535."
        )

    host = resolved["DB_HOST"]
    sslmode = _get_env_or_secret("DB_SSLMODE") or (
        "require" if host.endswith(".neon.tech") else None
    )

    return DatabaseConfig(
        host=host,
        port=port,
        name=resolved["DB_NAME"],
        user=resolved["DB_USER"],
        password=resolved["DB_PASSWORD"],
        sslmode=sslmode,
    )
