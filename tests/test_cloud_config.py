"""Offline unit tests for Neon PostgreSQL SSL config & Streamlit Cloud readiness."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from database.config import load_db_config

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCloudDeploymentConfig(unittest.TestCase):
    """Verify Neon SSL support, packages.txt, and .gitignore safety."""

    def test_neon_host_defaults_sslmode_to_require(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "ep-cool-meadow-123456.ap-southeast-1.aws.neon.tech",
                "DB_PORT": "5432",
                "DB_NAME": "dairy_cloud_demo",
                "DB_USER": "dairy_app_user",
                "DB_PASSWORD": "secret",
            },
            clear=True,
        ):
            cfg = load_db_config(env_path=Path("nonexistent.env"))
        self.assertEqual(cfg.sslmode, "require")
        self.assertEqual(cfg.sqlalchemy_url.query.get("sslmode"), "require")

    def test_explicit_sslmode_overrides_default(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "localhost",
                "DB_PORT": "5432",
                "DB_NAME": "dairy_milk_ledger_test",
                "DB_USER": "dairy_app_user",
                "DB_PASSWORD": "secret",
                "DB_SSLMODE": "prefer",
            },
            clear=True,
        ):
            cfg = load_db_config(env_path=Path("nonexistent.env"))
        self.assertEqual(cfg.sslmode, "prefer")
        self.assertEqual(cfg.sqlalchemy_url.query.get("sslmode"), "prefer")

    def test_packages_txt_and_gitignore_present(self) -> None:
        pkg = (REPO_ROOT / "packages.txt").read_text(encoding="utf-8")
        self.assertIn("fonts-dejavu-core", pkg)
        gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", gi)
        self.assertIn(".venv/", gi)
        self.assertIn(".streamlit/secrets.toml", gi)


if __name__ == "__main__":
    unittest.main()
