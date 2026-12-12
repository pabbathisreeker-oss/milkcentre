"""Session-based authentication using .env Argon2id credentials & server-side lockout."""

from __future__ import annotations

import hmac
import os
import threading
import time
from pathlib import Path
from typing import Any

import streamlit as st
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from dotenv import load_dotenv

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 5 * 60
IDLE_TIMEOUT_SECONDS = 30 * 60

_DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
_PASSWORD_HASHER = PasswordHasher()
_DUMMY_HASH = _PASSWORD_HASHER.hash("DairyFlow-Dummy-Timing-Guard-99!")

_AUTH_KEY = "authenticated"
_USER_KEY = "auth_username"
_LAST_ACTIVE_KEY = "auth_last_activity"


@st.cache_resource
def _get_lockout_store() -> tuple[threading.Lock, dict[str, dict[str, Any]]]:
    """Server-side per-username lockout store shared across refreshes."""
    return threading.Lock(), {}


def _load_env_credentials(env_path: str | Path | None = None) -> tuple[str, str]:
    """Read APP_USERNAME and APP_PASSWORD_HASH from .env / environment safely."""
    target = Path(env_path) if env_path is not None else _DEFAULT_ENV_PATH
    if target.is_file():
        load_dotenv(dotenv_path=target, override=False)
    username = (os.getenv("APP_USERNAME") or "").strip()
    pw_hash = (os.getenv("APP_PASSWORD_HASH") or "").strip()
    return username, pw_hash


def _verify_argon2id(password_hash: str, plain_password: str) -> bool:
    """Verify a password against an Argon2id PHC hash without raising."""
    if not password_hash or not plain_password:
        return False
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, plain_password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def get_lockout_remaining_seconds(
    username: str,
    *,
    now_ts: float | None = None,
) -> int:
    """Return remaining lockout seconds for a username, or 0 if not locked."""
    key = (username or "").strip().lower()
    if not key:
        return 0
    now = now_ts if now_ts is not None else time.time()
    lock, store = _get_lockout_store()
    with lock:
        entry = store.get(key)
        if not entry:
            return 0
        locked_until = float(entry.get("locked_until", 0.0))
        if locked_until <= now:
            if locked_until > 0:
                store.pop(key, None)
            return 0
        return int(locked_until - now + 0.999)


def _record_failed_attempt(username: str, *, now_ts: float | None = None) -> int:
    """Increment failed attempts for username; return remaining lockout seconds if locked."""
    key = (username or "").strip().lower() or "__anonymous__"
    now = now_ts if now_ts is not None else time.time()
    lock, store = _get_lockout_store()
    with lock:
        entry = store.get(key)
        if not entry or float(entry.get("locked_until", 0.0)) <= now and entry.get("locked_until", 0.0) > 0:
            entry = {"count": 0, "locked_until": 0.0}
        entry["count"] = int(entry.get("count", 0)) + 1
        if entry["count"] >= MAX_FAILED_ATTEMPTS:
            entry["locked_until"] = now + LOCKOUT_SECONDS
        store[key] = entry
        locked_until = float(entry.get("locked_until", 0.0))
        return int(locked_until - now + 0.999) if locked_until > now else 0


def _clear_failed_attempts(username: str) -> None:
    """Reset failed attempts after a successful login."""
    key = (username or "").strip().lower()
    if not key:
        return
    lock, store = _get_lockout_store()
    with lock:
        store.pop(key, None)


def authenticate(
    username: str,
    password: str,
    *,
    env_path: str | Path | None = None,
    now_ts: float | None = None,
) -> tuple[bool, str | None]:
    """Authenticate against .env APP_USERNAME & APP_PASSWORD_HASH (Argon2id).

    Enforces server-side 5-attempt / 5-minute lockout and generic error messages.
    """
    clean_user = (username or "").strip()
    if not clean_user or not password:
        return False, "Please enter both username and password."

    now = now_ts if now_ts is not None else time.time()
    remaining = get_lockout_remaining_seconds(clean_user, now_ts=now)
    if remaining > 0:
        mins = max(1, (remaining + 59) // 60)
        return (
            False,
            f"Too many failed login attempts. Try again in {mins} minute(s).",
        )

    expected_user, expected_hash = _load_env_credentials(env_path=env_path)
    if not expected_user or not expected_hash:
        return (
            False,
            "Authentication is not configured. Set APP_USERNAME and APP_PASSWORD_HASH in .env.",
        )

    user_ok = hmac.compare_digest(clean_user.lower(), expected_user.lower())
    pw_ok = _verify_argon2id(expected_hash if user_ok else _DUMMY_HASH, password)

    if not (user_ok and pw_ok):
        locked_secs = _record_failed_attempt(clean_user, now_ts=now)
        if locked_secs > 0:
            return (
                False,
                "Too many failed login attempts. Account locked for 5 minutes.",
            )
        return False, "Invalid username or password."

    _clear_failed_attempts(clean_user)
    return True, None


def login_session(username: str, *, now_ts: float | None = None) -> None:
    """Mark the current Streamlit session as authenticated."""
    now = now_ts if now_ts is not None else time.time()
    st.session_state[_AUTH_KEY] = True
    st.session_state[_USER_KEY] = username.strip()
    st.session_state[_LAST_ACTIVE_KEY] = now


def logout_session() -> None:
    """Clear authentication keys from st.session_state."""
    for key in (_AUTH_KEY, _USER_KEY, _LAST_ACTIVE_KEY):
        st.session_state.pop(key, None)


def is_authenticated(*, now_ts: float | None = None) -> bool:
    """Return True if authenticated and not idle-timed-out (30 min)."""
    if st.session_state.get(_AUTH_KEY) is not True:
        return False
    now = now_ts if now_ts is not None else time.time()
    last_active = float(st.session_state.get(_LAST_ACTIVE_KEY) or 0.0)
    if last_active <= 0.0 or (now - last_active) > IDLE_TIMEOUT_SECONDS:
        logout_session()
        return False
    st.session_state[_LAST_ACTIVE_KEY] = now
    return True


def get_current_username() -> str | None:
    """Return the authenticated username, or None if logged out."""
    if not is_authenticated():
        return None
    return str(st.session_state.get(_USER_KEY) or "admin")


def require_auth() -> bool:
    """Block unauthenticated access to protected app pages via st.stop()."""
    if is_authenticated():
        return True
    st.error("Please sign in to access DairyFlow.", icon="⚠️")
    st.stop()
    return False


# Backward-compatible aliases during Stage 2 transition
is_admin_authenticated = is_authenticated
logout_admin_session = logout_session
require_admin_auth = require_auth
