"""System Status page verifying database connection without exposing secrets."""

from __future__ import annotations

import streamlit as st

from app.auth import require_auth
from app.components import (
    inline_alert,
    kpi_card,
    page_header,
    render_detail_card,
    section,
    show_error,
    show_success,
    status_badge,
)
from database import verify_connection


def render_system_status_page() -> None:
    """Display live PostgreSQL health check and active module readiness."""
    require_auth()
    status = verify_connection()

    def _badge_action() -> None:
        status_badge("ACTIVE" if status.ok else "VOIDED", label="Connected" if status.ok else "Unavailable")

    page_header(
        "System & Database Status",
        "Read-only connectivity diagnostics against PostgreSQL without exposing credentials.",
        actions=_badge_action,
    )

    if st.button("Re-check Database Connection", type="primary"):
        st.rerun()

    if status.ok:
        show_success(
            f"Connected to `{status.database}` (SELECT 1 = {status.select_one}, "
            f"TimeZone = `{status.timezone}`)."
        )
    else:
        show_error(f"Database connection check failed: {status.error}")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Connection State", "Healthy" if status.ok else "Offline", hint="PostgreSQL pool ping", tone="blue" if status.ok else "amber")
    with k2:
        kpi_card("Active Database", str(status.database or "Unavailable"), hint="Target schema: public")
    with k3:
        kpi_card("Session Timezone", str(status.timezone or "Unknown"), hint="Expected: Asia/Kolkata")
    with k4:
        kpi_card("Health Probe", f"SELECT 1 → {status.select_one}" if status.ok else "Failed", hint="Read-only verification")

    section(
        "Application Module Readiness",
        subtitle="All operational workflows execute exclusively through PostgreSQL stored procedures and views.",
    )
    render_detail_card(
        "DairyFlow Active Subsystems",
        [
            ("Supplier CRM", "Farmers & Herd Counts (Stored Procedures)"),
            ("Daily Intake", "Manual-Rate Milk Collections & Quality Log"),
            ("Billing & Statements", "Cycles, Drafts & FIFO Deductions"),
            ("Disbursements & Credit", "Statement Payments, Reversals & Refunds"),
            ("Business Intelligence", "Read-Only Pandas/NumPy Analytics & PDF"),
            ("Security Posture", "Least-Privilege DB Login · Argon2id Web Auth"),
        ],
        footer="Database credentials stay isolated in .env and are never displayed in the UI.",
    )

    inline_alert(
        "Connection parameters are read from environment configuration only. Passwords and DSN strings are masked.",
        kind="info",
        title="Environment & Credentials Notice",
    )


render_system_status_page()
