"""Unit tests for database.config without connecting to PostgreSQL."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from database.config import ConfigurationError, DatabaseConfig, load_db_config


class TestDatabaseConfig(unittest.TestCase):
    """Validate .env loading, required variable checks, and secret masking."""

    def test_loads_valid_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "DB_HOST=localhost",
                        "DB_PORT=5432",
                        "DB_NAME=dairy_milk_ledger_test",
                        "DB_USER=postgres",
                        "DB_PASSWORD=test_secret_value",
                    ]
                ),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                cfg = load_db_config(env_path=env_file)

        self.assertIsInstance(cfg, DatabaseConfig)
        self.assertEqual(cfg.host, "localhost")
        self.assertEqual(cfg.port, 5432)
        self.assertEqual(cfg.name, "dairy_milk_ledger_test")
        self.assertEqual(cfg.user, "postgres")
        self.assertEqual(cfg.sqlalchemy_url.drivername, "postgresql+psycopg2")
        self.assertEqual(cfg.sqlalchemy_url.database, "dairy_milk_ledger_test")
        self.assertNotIn("test_secret_value", repr(cfg))

    def test_raises_when_required_variables_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text("DB_HOST=localhost\nDB_PORT=5432\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ConfigurationError) as ctx:
                    load_db_config(env_path=env_file)

        msg = str(ctx.exception)
        self.assertIn("DB_NAME", msg)
        self.assertIn("DB_USER", msg)
        self.assertIn("DB_PASSWORD", msg)

    def test_raises_on_blank_password(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "localhost",
                "DB_PORT": "5432",
                "DB_NAME": "dairy_milk_ledger_test",
                "DB_USER": "postgres",
                "DB_PASSWORD": "   ",
            },
            clear=True,
        ):
            with self.assertRaises(ConfigurationError) as ctx:
                load_db_config(env_path=Path("nonexistent.env"))

        self.assertIn("DB_PASSWORD", str(ctx.exception))

    def test_raises_on_invalid_port(self) -> None:
        for bad_port in ("abc", "0", "70000"):
            with patch.dict(
                os.environ,
                {
                    "DB_HOST": "localhost",
                    "DB_PORT": bad_port,
                    "DB_NAME": "dairy_milk_ledger_test",
                    "DB_USER": "postgres",
                    "DB_PASSWORD": "pw",
                },
                clear=True,
            ):
                with self.assertRaises(ConfigurationError):
                    load_db_config(env_path=Path("nonexistent.env"))


if __name__ == "__main__":
    unittest.main()
