"""Shared PostgreSQL stored-procedure execution and error-handling helpers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import ConfigurationError, get_session

RETRYABLE_PGCODES = frozenset({"40P01", "55P03"})


@dataclass(frozen=True)
class ServiceResult:
    """Consistent response envelope returned by all service functions."""

    ok: bool
    data: Any = None
    error: str | None = None
    pgcode: str | None = None
    retryable: bool = False


def _extract_pg_error(exc: Exception) -> tuple[str, str | None]:
    """Extract a clean user-facing error message and SQLSTATE without leaking secrets."""
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None) if orig is not None else None
    diag = getattr(orig, "diag", None) if orig is not None else None
    primary = getattr(diag, "message_primary", None) if diag is not None else None

    if primary:
        return str(primary).strip(), pgcode

    raw = str(orig if orig is not None else exc).strip()
    first_line = raw.splitlines()[0] if raw else type(exc).__name__
    return first_line, pgcode


def call_proc_one(
    sql: str,
    params: Mapping[str, Any] | None = None,
    *,
    session: Session | None = None,
    max_retries: int = 2,
) -> ServiceResult:
    """Execute a parameterized stored procedure returning one row as a dict."""
    return _call_proc(
        sql,
        params or {},
        fetch_row=True,
        session=session,
        max_retries=max_retries,
    )


def call_proc_void(
    sql: str,
    params: Mapping[str, Any] | None = None,
    *,
    session: Session | None = None,
    max_retries: int = 2,
) -> ServiceResult:
    """Execute a parameterized stored procedure returning VOID."""
    return _call_proc(
        sql,
        params or {},
        fetch_row=False,
        session=session,
        max_retries=max_retries,
    )


def fetch_all(
    sql: str,
    params: Mapping[str, Any] | None = None,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Execute a parameterized read-only SELECT returning a list of dicts."""
    try:
        if session is not None:
            rows = session.execute(text(sql), params or {}).mappings().all()
            return ServiceResult(ok=True, data=[dict(r) for r in rows])

        with get_session(auto_commit=False) as db:
            rows = db.execute(text(sql), params or {}).mappings().all()
            return ServiceResult(ok=True, data=[dict(r) for r in rows])
    except (ConfigurationError, SQLAlchemyError) as exc:
        msg, pgcode = _extract_pg_error(exc)
        return ServiceResult(
            ok=False,
            error=msg,
            pgcode=pgcode,
            retryable=pgcode in RETRYABLE_PGCODES,
        )


def _call_proc(
    sql: str,
    params: Mapping[str, Any],
    *,
    fetch_row: bool,
    session: Session | None,
    max_retries: int,
) -> ServiceResult:
    if session is not None:
        try:
            res = session.execute(text(sql), params)
            data = dict(res.mappings().one()) if fetch_row else None
            return ServiceResult(ok=True, data=data)
        except (ConfigurationError, SQLAlchemyError) as exc:
            msg, pgcode = _extract_pg_error(exc)
            return ServiceResult(
                ok=False,
                error=msg,
                pgcode=pgcode,
                retryable=pgcode in RETRYABLE_PGCODES,
            )

    attempts = max(1, max_retries + 1)
    for attempt in range(attempts):
        try:
            with get_session(auto_commit=True) as db:
                res = db.execute(text(sql), params)
                data = dict(res.mappings().one()) if fetch_row else None
                return ServiceResult(ok=True, data=data)
        except (ConfigurationError, SQLAlchemyError) as exc:
            msg, pgcode = _extract_pg_error(exc)
            retryable = pgcode in RETRYABLE_PGCODES
            if retryable and attempt < attempts - 1:
                continue
            return ServiceResult(
                ok=False,
                error=msg,
                pgcode=pgcode,
                retryable=retryable,
            )

    return ServiceResult(ok=False, error="Procedure execution failed.")
