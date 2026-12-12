"""Payment Cycles Management page (DairyFlow design system)."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

from app.analytics_helpers import get_ist_today
from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    inline_alert,
    kpi_card,
    page_header,
    render_detail_card,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import load_dashboard_cycles
from app.illustrations import JUG_EMPTY_SVG
from app.payment_helpers import (
    VALID_CYCLE_STATUSES,
    filter_cycles,
    validate_cycle_form,
)
from services.payment_service import close_cycle, create_cycle, settle_cycle


def _render_cycles_directory_tab(cycles: list[dict]) -> None:
    section(
        "Existing Payment Cycles",
        subtitle="Inspect centre-wide billing windows and advance their lifecycle status.",
    )

    with st.container(border=True):
        c1, c2 = st.columns([2, 1])
        with c1:
            search_query = st.text_input(
                "Search cycle name",
                placeholder="Search by cycle name...",
                key="cycle_search_query",
            )
        with c2:
            status_filter = st.selectbox(
                "Status",
                options=["All", *VALID_CYCLE_STATUSES],
                key="cycle_status_filter",
            )

    filtered = filter_cycles(
        cycles, status_filter=status_filter, search_query=search_query
    )
    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Payment Cycles Found",
            "Adjust your filter or create a new payment cycle in the Create Cycle tab.",
        )
    else:
        df = pd.DataFrame(filtered)[
            ["cycle_id", "cycle_name", "start_date", "end_date", "status", "closed_at", "created_at"]
        ].rename(
            columns={
                "cycle_id": "ID",
                "cycle_name": "Cycle Name",
                "start_date": "Start Date",
                "end_date": "End Date",
                "status": "Status",
                "closed_at": "Closed At",
                "created_at": "Created At",
            }
        )
        data_table(df)

    section(
        "Cycle Lifecycle Actions",
        subtitle="Transitions are strictly validated in PostgreSQL: OPEN → CLOSED → PAID.",
    )
    col_close, col_settle = st.columns(2)

    open_cycles = [c for c in cycles if c.get("status") == "OPEN"]
    with col_close:
        with st.container(border=True):
            h_l, h_r = st.columns([3, 1])
            with h_l:
                st.markdown("**Close an OPEN Cycle**")
            with h_r:
                status_badge("OPEN")

            if not open_cycles:
                empty_state(
                    JUG_EMPTY_SVG,
                    "No OPEN Cycles",
                    "All existing payment cycles have already been closed or paid.",
                )
            else:
                open_map = {
                    f"#{c['cycle_id']} — {c['cycle_name']} ({c['start_date']} to {c['end_date']})": c
                    for c in open_cycles
                }
                sel_open = st.selectbox(
                    "Select OPEN Cycle", options=list(open_map.keys()), key="close_cycle_sel"
                )
                cyc = open_map[sel_open]
                render_detail_card(
                    cyc["cycle_name"],
                    [
                        ("Start Date", str(cyc["start_date"])),
                        ("End Date", str(cyc["end_date"])),
                    ],
                    footer="Requires: business_today() > end_date, 0 DRAFT statements, and 0 unassigned collections.",
                )
                confirm_close = st.checkbox(
                    f"Confirm closing cycle '{cyc['cycle_name']}'",
                    key="confirm_close_cycle",
                )
                if st.button("Close Cycle", type="primary", key="btn_close_cycle"):
                    if not confirm_close:
                        inline_alert("Please confirm before closing the payment cycle.", kind="error")
                    else:
                        res = close_cycle(int(cyc["cycle_id"]))
                        if render_feedback(
                            res,
                            success_message=f"Cycle '{cyc['cycle_name']}' is now CLOSED.",
                        ):
                            st.rerun()

    closed_cycles = [c for c in cycles if c.get("status") == "CLOSED"]
    with col_settle:
        with st.container(border=True):
            h_l, h_r = st.columns([3, 1])
            with h_l:
                st.markdown("**Settle a CLOSED Cycle**")
            with h_r:
                status_badge("CLOSED")

            if not closed_cycles:
                empty_state(
                    JUG_EMPTY_SVG,
                    "No CLOSED Cycles",
                    "Close an eligible OPEN cycle first once all its statements are finalized.",
                )
            else:
                closed_map = {
                    f"#{c['cycle_id']} — {c['cycle_name']} ({c['start_date']} to {c['end_date']})": c
                    for c in closed_cycles
                }
                sel_closed = st.selectbox(
                    "Select CLOSED Cycle", options=list(closed_map.keys()), key="settle_cycle_sel"
                )
                cyc_c = closed_map[sel_closed]
                render_detail_card(
                    cyc_c["cycle_name"],
                    [
                        ("Start Date", str(cyc_c["start_date"])),
                        ("End Date", str(cyc_c["end_date"])),
                    ],
                    footer="Requires every payment statement in this cycle to be in PAID status.",
                )
                confirm_settle = st.checkbox(
                    f"Confirm marking cycle '{cyc_c['cycle_name']}' as PAID",
                    key="confirm_settle_cycle",
                )
                if st.button("Settle Cycle (Mark PAID)", type="primary", key="btn_settle_cycle"):
                    if not confirm_settle:
                        inline_alert("Please confirm before settling the payment cycle.", kind="error")
                    else:
                        res = settle_cycle(int(cyc_c["cycle_id"]))
                        if render_feedback(
                            res,
                            success_message=f"Cycle '{cyc_c['cycle_name']}' is now PAID.",
                        ):
                            st.rerun()


def _render_create_cycle_tab() -> None:
    section(
        "Create New Payment Cycle",
        subtitle="Date ranges must be non-overlapping across all existing centre cycles.",
    )

    inline_alert(
        "PostgreSQL enforces unique, non-overlapping date intervals using an exclusion constraint.",
        kind="info",
        title="Non-Overlapping Billing Periods",
    )

    with st.form("create_cycle_form"):
        cycle_name = st.text_input(
            "Cycle Name *",
            placeholder="e.g., 2026-12 Cycle 1 (Dec 1-10)",
        )
        today_ist = get_ist_today()
        c1, c2 = st.columns(2)
        with c1:
            start_date = st.date_input("Start Date *", value=today_ist - timedelta(days=9))
        with c2:
            end_date = st.date_input("End Date *", value=today_ist)

        submitted = st.form_submit_button("Create Payment Cycle", type="primary")

    if submitted:
        valid, err = validate_cycle_form(
            cycle_name=cycle_name, start_date=start_date, end_date=end_date
        )
        if not valid:
            inline_alert(err or "Invalid cycle details.", kind="error")
            return

        res = create_cycle(cycle_name=cycle_name, start_date=start_date, end_date=end_date)
        if render_feedback(
            res,
            success_message=(
                f"Created cycle #{res.data['cycle_id']} '{res.data['cycle_name']}' "
                f"({res.data['start_date']} to {res.data['end_date']})."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def render_payment_cycles_page() -> None:
    """Main entry point for Payment Cycles management."""
    require_auth()
    page_header(
        "Payment Cycles",
        "Define centre-wide billing intervals and oversee OPEN → CLOSED → PAID cycle settlement.",
    )

    try:
        cycles = load_dashboard_cycles()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    open_cnt = sum(1 for c in cycles if c.get("status") == "OPEN")
    closed_cnt = sum(1 for c in cycles if c.get("status") == "CLOSED")
    paid_cnt = sum(1 for c in cycles if c.get("status") == "PAID")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Total Cycles", str(len(cycles)), hint="Configured billing periods", tone="blue")
    with k2:
        kpi_card("Open Cycles", str(open_cnt), hint="Accepting intake & statements")
    with k3:
        kpi_card("Closed Cycles", str(closed_cnt), hint="Awaiting full payout settlement", tone="amber" if closed_cnt else "default")
    with k4:
        kpi_card("Paid Cycles", str(paid_cnt), hint="Fully settled cycles")

    tab_dir, tab_create = st.tabs(["Cycles Directory & Lifecycle", "Create Cycle"])
    with tab_dir:
        _render_cycles_directory_tab(cycles)
    with tab_create:
        _render_create_cycle_tab()


render_payment_cycles_page()
