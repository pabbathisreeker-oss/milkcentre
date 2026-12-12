"""Offline unit tests for .env Argon2id auth, server-side lockout, and formatting."""

from __future__ import annotations

import py_compile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from argon2 import PasswordHasher

from app.auth import (
    IDLE_TIMEOUT_SECONDS,
    LOCKOUT_SECONDS,
    MAX_FAILED_ATTEMPTS,
    _get_lockout_store,
    authenticate,
    get_current_username,
    get_lockout_remaining_seconds,
    is_authenticated,
    login_session,
    logout_session,
    require_auth,
)
from app.components import format_inr


class TestEnvArgon2Auth(unittest.TestCase):
    """Verify .env Argon2id auth, server-side lockout, idle timeout, and Indian rupee format."""

    def setUp(self) -> None:
        lock, store = _get_lockout_store()
        with lock:
            store.clear()

    def test_authenticate_and_lockout(self) -> None:
        pw_hash = PasswordHasher().hash("SecretDairy99")
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                f"APP_USERNAME=centre_admin\nAPP_PASSWORD_HASH={pw_hash}\n",
                encoding="utf-8",
            )
            with patch.dict("os.environ", {}, clear=True):
                ok, err = authenticate("centre_admin", "SecretDairy99", env_path=env_file, now_ts=1000.0)
                self.assertTrue(ok)
                self.assertIsNone(err)

                # Wrong password returns generic error and triggers lockout on 5th attempt
                for i in range(MAX_FAILED_ATTEMPTS - 1):
                    bad_ok, bad_err = authenticate(
                        "centre_admin", "WrongPass", env_path=env_file, now_ts=1000.0 + i
                    )
                    self.assertFalse(bad_ok)
                    self.assertEqual(bad_err, "Invalid username or password.")

                locked_ok, locked_err = authenticate(
                    "centre_admin", "WrongPass", env_path=env_file, now_ts=1010.0
                )
                self.assertFalse(locked_ok)
                self.assertIn("locked", (locked_err or "").lower())
                self.assertGreater(get_lockout_remaining_seconds("centre_admin", now_ts=1010.0), 0)

                # Even correct password is blocked during 5-minute lockout
                blocked_ok, _ = authenticate(
                    "centre_admin", "SecretDairy99", env_path=env_file, now_ts=1050.0
                )
                self.assertFalse(blocked_ok)

                # After 5 minutes lockout expires
                ok_after, _ = authenticate(
                    "centre_admin",
                    "SecretDairy99",
                    env_path=env_file,
                    now_ts=1010.0 + LOCKOUT_SECONDS + 1.0,
                )
                self.assertTrue(ok_after)

    def test_session_idle_timeout_and_require_auth(self) -> None:
        import time

        fake_state: dict = {}
        now = time.time()
        with patch("app.auth.st") as mock_st:
            mock_st.session_state = fake_state
            self.assertFalse(is_authenticated(now_ts=now))
            self.assertFalse(require_auth())
            mock_st.stop.assert_called_once()

            login_session("admin", now_ts=now)
            self.assertTrue(is_authenticated(now_ts=now + 60.0))
            self.assertEqual(get_current_username(), "admin")

            # Exceed 30-minute idle timeout
            self.assertFalse(is_authenticated(now_ts=now + IDLE_TIMEOUT_SECONDS + 120.0))
            self.assertIsNone(get_current_username())

            login_session("admin", now_ts=now)
            logout_session()
            self.assertFalse(is_authenticated(now_ts=now + 1.0))

    def test_format_inr_indian_grouping(self) -> None:
        self.assertEqual(format_inr(0), "₹0.00")
        self.assertEqual(format_inr(950.5), "₹950.50")
        self.assertEqual(format_inr(18457), "₹18,457.00")
        self.assertEqual(format_inr(118457), "₹1,18,457.00")
        self.assertEqual(format_inr(-1234567.89), "-₹12,34,567.89")

    def test_stage2_files_compile_cleanly(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "app/theme.py",
            "app/auth.py",
            "app/components.py",
            "app/pages/landing.py",
            "app/pages/login.py",
            "scripts/make_password_hash.py",
            "streamlit_app.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
