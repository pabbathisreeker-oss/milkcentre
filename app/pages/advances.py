"""Farmer Advances, Cancellations, Adjustments & Refund Tracking page (DairyFlow design system)."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import streamlit as st

from app.analytics_helpers import get_ist_today
from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    page_header,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import (
    load_cached_advance_balances,
    load_cached_refund_states,
    load_dashboard_farmers,
)
from app.illustrations import JUG_EMPTY_SVG
from app.transaction_helpers import (
    VALID_ADVANCE_STATUSES,
    VALID_ADVANCE_TYPES,
    VALID_REFUND_STATES,
    filter_advances,
    filter_refund_states,
    validate_adjustment_inputs,
    validate_advance_inputs,
    validate_cancel_advance_inputs,
)
from services.advance_service import (
    cancel_advance,
    issue_advance,
    record_adjustment,
)


def _render_issue_advance_tab(
    active_farmers: list[dict], advances: list[dict]
) -> None:
    section(
        "Issue New Farmer Advance",
        subtitle="Record cash, cattle feed, veterinary, or other advances for FIFO statement recovery.",
    )

    if not active_farmers:
        empty_state(
            JUG_EMPTY_SVG,
            "No Active Farmers Found",
            "Register or activate a farmer in Farmers before issuing an advance.",
        )
        return

    farmer_map = {
        f"{f['farmer_code']} — {f['full_name']} ({f['phone_number']})": f
        for f in active_farmers
    }
    sel_label = st.selectbox(
        "Select Active Farmer *",
        options=list(farmer_map.keys()),
        key="adv_issue_farmer",
    )
    farmer = farmer_map[sel_label]
    farmer_id = int(farmer["farmer_id"])

    farmer_advances = [a for a in advances if int(a["farmer_id"]) == farmer_id]
    current_outstanding = sum(
        Decimal(str(a["outstanding_amount"])) for a in farmer_advances
    )
    open_adv_count = sum(
        1
        for a in farmer_advances
        if a.get("advance_status") in ("OPEN", "PARTIALLY_SETTLED")
    )

    k1, k2, k3 = st.columns(3)
    with k1:
        kpi_card("Selected Farmer", f"{farmer['farmer_code']} · {farmer['full_name']}", hint=farmer["village"], tone="blue")
    with k2:
        kpi_card("Active Advances", str(open_adv_count), hint="OPEN / PARTIALLY_SETTLED")
    with k3:
        kpi_card("Current Balance", format_inr(current_outstanding), hint="Outstanding before new issue", tone="amber" if current_outstanding > 0 else "default")

    inline_alert(
        "Advances are automatically recovered oldest-first (advance_date ASC, advance_id ASC) during statement generation without pushing net payout negative.",
        kind="info",
        title="Strict FIFO Recovery Policy",
    )

    with st.form("issue_advance_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            advance_type = st.selectbox(
                "Advance Type *", options=list(VALID_ADVANCE_TYPES)
            )
        with c2:
            principal_amount = st.number_input(
                "Amount (₹) *", min_value=1.00, value=500.00, step=100.00, format="%.2f"
            )
        with c3:
            advance_date = st.date_input("Advance Date *", value=get_ist_today())

        notes = st.text_input("Notes (Optional)", placeholder="e.g., 2 bags cattle feed")
        submitted = st.form_submit_button("Issue Advance", type="primary")

    if submitted:
        valid, err = validate_advance_inputs(
            farmer_id=farmer_id,
            advance_type=advance_type,
            principal_amount=principal_amount,
        )
        if not valid:
            inline_alert(err or "Invalid advance inputs.", kind="error")
            return

        res = issue_advance(
            farmer_id=farmer_id,
            advance_type=advance_type,
            principal_amount=Decimal(f"{principal_amount:.2f}"),
            advance_date=advance_date,
            notes=notes or None,
        )
        if render_feedback(
            res,
            success_message=(
                f"Issued Advance #{res.data['advance_id']} ({res.data['advance_type']}) "
                f"of {format_inr(res.data['principal_amount'])} to {farmer['farmer_code']} ({farmer['full_name']})."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def _render_balances_and_actions_tab(
    advances: list[dict], farmer_map: dict[int, dict]
) -> None:
    section(
        "Advance Balances & Management",
        subtitle="Filter farmer advances and perform eligible cancellations or overstated principal adjustments.",
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            search_query = st.text_input(
                "Search advance ID or farmer",
                placeholder="Advance ID, farmer code, name, or phone...",
                key="adv_search_query",
            )
        with c2:
            status_filter = st.selectbox(
                "Status",
                options=["All", *VALID_ADVANCE_STATUSES],
                key="adv_status_filter",
            )
        with c3:
            type_filter = st.selectbox(
                "Type",
                options=["All", *VALID_ADVANCE_TYPES],
                key="adv_type_filter",
            )

    filtered = filter_advances(
        advances,
        farmer_map=farmer_map,
        search_query=search_query,
        status_filter=status_filter,
        type_filter=type_filter,
    )

    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Matching Advances",
            "Adjust the search text, status, or type filters above.",
        )
    else:
        tot_prin = sum(Decimal(str(a["principal_amount"])) for a in filtered)
        tot_eff = sum(Decimal(str(a["effective_principal"])) for a in filtered)
        tot_ded = sum(Decimal(str(a["finalized_deductions"])) for a in filtered)
        tot_out = sum(Decimal(str(a["outstanding_amount"])) for a in filtered)

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            kpi_card("Original Principal", format_inr(tot_prin), hint="Filtered total")
        with k2:
            kpi_card("Effective Principal", format_inr(tot_eff), hint="After adjustments")
        with k3:
            kpi_card("Finalized Deductions", format_inr(tot_ded), hint="Recovered so far", tone="blue")
        with k4:
            kpi_card("Total Outstanding", format_inr(tot_out), hint="Pending recovery", tone="amber" if tot_out > 0 else "default")

        rows = []
        for a in filtered:
            finfo = farmer_map.get(int(a["farmer_id"]), {})
            rows.append(
                {
                    "Advance ID": int(a["advance_id"]),
                    "Date": str(a["advance_date"]),
                    "Farmer Code": finfo.get("farmer_code", ""),
                    "Farmer Name": finfo.get("full_name", ""),
                    "Type": str(a["advance_type"]),
                    "Principal": format_inr(a["principal_amount"]),
                    "Effective": format_inr(a["effective_principal"]),
                    "Deducted": format_inr(a["finalized_deductions"]),
                    "Outstanding": format_inr(a["outstanding_amount"]),
                    "Status": str(a["advance_status"]),
                }
            )
        data_table(pd.DataFrame(rows))

    section(
        "Advance Corrections & Cancellations",
        subtitle="Cancel unused OPEN advances or record negative adjustments for overstated entries.",
    )
    col_can, col_adj = st.columns(2)

    with col_can:
        with st.container(border=True):
            st.markdown("**Cancel Eligible Advance**")
            cancellable = [a for a in advances if a.get("advance_status") == "OPEN"]
            if not cancellable:
                empty_state(
                    JUG_EMPTY_SVG,
                    "No OPEN Advances to Cancel",
                    "Advances with deductions or adjustments cannot be cancelled.",
                )
            else:
                can_map = {
                    (
                        f"Adv #{a['advance_id']} | {farmer_map.get(int(a['farmer_id']), {}).get('farmer_code', a['farmer_id'])} | "
                        f"{a['advance_type']} {format_inr(a['principal_amount'])} ({a['advance_date']})"
                    ): a
                    for a in cancellable
                }
                sel_can = st.selectbox("Select OPEN Advance", options=list(can_map.keys()), key="can_adv_sel")
                adv_c = can_map[sel_can]
                st.markdown('<div class="df-destructive-zone">', unsafe_allow_html=True)
                with st.form(f"cancel_advance_form_{adv_c['advance_id']}"):
                    cancel_reason = st.text_input(
                        "Cancellation Reason *", placeholder="e.g., Entered for wrong farmer"
                    )
                    confirm_can = st.checkbox(
                        "I confirm cancelling this advance (only allowed with 0 deductions/adjustments).",
                        value=False,
                    )
                    sub_can = st.form_submit_button("Cancel Advance")
                st.markdown("</div>", unsafe_allow_html=True)

                if sub_can:
                    ok_c, err_c = validate_cancel_advance_inputs(
                        advance_id=int(adv_c["advance_id"]),
                        cancel_reason=cancel_reason,
                        confirmed=confirm_can,
                    )
                    if not ok_c:
                        inline_alert(err_c or "Please provide a reason and confirm.", kind="error")
                    else:
                        res_c = cancel_advance(int(adv_c["advance_id"]), cancel_reason)
                        if render_feedback(
                            res_c,
                            success_message=f"Cancelled Advance #{adv_c['advance_id']}.",
                        ):
                            st.rerun()

    with col_adj:
        with st.container(border=True):
            st.markdown("**Record Overstated Advance Adjustment**")
            adjustable = [a for a in advances if a.get("advance_status") != "CANCELLED"]
            if not adjustable:
                empty_state(
                    JUG_EMPTY_SVG,
                    "No Eligible Advances",
                    "No non-cancelled advances are available for principal adjustment.",
                )
            else:
                adj_map = {
                    (
                        f"Adv #{a['advance_id']} | {farmer_map.get(int(a['farmer_id']), {}).get('farmer_code', a['farmer_id'])} | "
                        f"Eff {format_inr(a['effective_principal'])} / Ded {format_inr(a['finalized_deductions'])} [{a['advance_status']}]"
                    ): a
                    for a in adjustable
                }
                sel_adj = st.selectbox("Select Advance to Adjust", options=list(adj_map.keys()), key="adj_adv_sel")
                adv_a = adj_map[sel_adj]
                h1, h2 = st.columns([3, 1])
                with h1:
                    st.caption(
                        f"Original: {format_inr(adv_a['principal_amount'])} · "
                        f"Effective: {format_inr(adv_a['effective_principal'])} · "
                        f"Deducted: {format_inr(adv_a['finalized_deductions'])}"
                    )
                with h2:
                    status_badge(adv_a["advance_status"])

                with st.form(f"adjust_advance_form_{adv_a['advance_id']}"):
                    adj_amount = st.number_input(
                        "Adjustment Amount (Negative ₹) *",
                        max_value=-0.01,
                        value=-100.00,
                        step=50.00,
                        format="%.2f",
                        help="Negative amount reducing effective principal (e.g., -500.00).",
                    )
                    adj_reason = st.text_input(
                        "Adjustment Reason *", placeholder="e.g., Principal overstated; actual was lower"
                    )
                    confirm_adj = st.checkbox(
                        "I confirm recording this permanent negative adjustment.",
                        value=False,
                    )
                    sub_adj = st.form_submit_button("Record Adjustment", type="primary")

                if sub_adj:
                    ok_a, err_a = validate_adjustment_inputs(
                        advance_id=int(adv_a["advance_id"]),
                        adjustment_amount=adj_amount,
                        reason=adj_reason,
                        confirmed=confirm_adj,
                    )
                    if not ok_a:
                        inline_alert(err_a or "Invalid adjustment inputs.", kind="error")
                    else:
                        res_a = record_adjustment(
                            advance_id=int(adv_a["advance_id"]),
                            adjustment_amount=Decimal(f"{adj_amount:.2f}"),
                            reason=adj_reason,
                        )
                        if render_feedback(
                            res_a,
                            success_message=(
                                f"Recorded Adjustment #{res_a.data['adjustment_id']} ({format_inr(res_a.data['adjustment_amount'])}); "
                                f"Incremental Excess Refund: {format_inr(res_a.data['excess_recovered_amount'])}."
                                if res_a.ok
                                else None
                            ),
                        ):
                            st.rerun()


def _render_refund_tracking_tab(
    refunds: list[dict], farmer_map: dict[int, dict]
) -> None:
    section(
        "Advance Excess-Recovery & Refund Tracking",
        subtitle="Monitor adjustments that created excess recovery owed back to the farmer across future statements.",
    )

    with st.container(border=True):
        c1, c2 = st.columns([2, 1])
        with c1:
            search_query = st.text_input(
                "Search adjustment, advance ID, or farmer",
                placeholder="Adjustment ID, advance ID, farmer code, name, or phone...",
                key="ref_search_query",
            )
        with c2:
            state_filter = st.selectbox(
                "Refund State",
                options=["All", *VALID_REFUND_STATES],
                key="ref_state_filter",
            )

    filtered = filter_refund_states(
        refunds,
        farmer_map=farmer_map,
        search_query=search_query,
        state_filter=state_filter,
    )

    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Adjustment Refunds Found",
            "No excess-recovery refund rows matched the current search or state filter.",
        )
        return

    pending_amt = sum(
        Decimal(str(r["excess_recovered_amount"]))
        for r in filtered
        if r.get("refund_state") == "PENDING_REFUND"
    )
    credited_amt = sum(
        Decimal(str(r["excess_recovered_amount"]))
        for r in filtered
        if r.get("refund_state") in ("APPLIED_TO_DRAFT", "CREDITED")
    )
    refunded_amt = sum(
        Decimal(str(r["excess_recovered_amount"]))
        for r in filtered
        if r.get("refund_state") == "REFUNDED"
    )

    r1, r2, r3 = st.columns(3)
    with r1:
        kpi_card("Pending Refund", format_inr(pending_amt), hint="Awaiting statement credit", tone="amber" if pending_amt > 0 else "default")
    with r2:
        kpi_card("Applied / Credited", format_inr(credited_amt), hint="Allocated to statement")
    with r3:
        kpi_card("Refunded (Paid)", format_inr(refunded_amt), hint="Settled to farmer", tone="blue")

    rows = []
    for r in filtered:
        finfo = farmer_map.get(int(r["farmer_id"]), {})
        rows.append(
            {
                "Adjustment ID": int(r["adjustment_id"]),
                "Advance ID": int(r["advance_id"]),
                "Farmer Code": finfo.get("farmer_code", ""),
                "Farmer Name": finfo.get("full_name", ""),
                "Excess Recovered": format_inr(r["excess_recovered_amount"]),
                "Refund Statement ID": r["refund_statement_id"],
                "Refund State": str(r["refund_state"]),
            }
        )
    data_table(pd.DataFrame(rows))


def render_advances_page() -> None:
    """Main entry point for Farmer Advances & Refunds."""
    require_auth()
    page_header(
        "Farmer Advances",
        "Issue supplier advances, inspect FIFO recovery balances, record adjustments, and track excess-recovery refunds.",
    )

    try:
        all_farmers = load_dashboard_farmers()
        advances = load_cached_advance_balances()
        refunds = load_cached_refund_states()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    active_farmers = [f for f in all_farmers if f.get("is_active")]
    farmer_map = {int(f["farmer_id"]): f for f in all_farmers}

    tot_eff = sum(Decimal(str(a["effective_principal"])) for a in advances)
    tot_ded = sum(Decimal(str(a["finalized_deductions"])) for a in advances)
    tot_out = sum(Decimal(str(a["outstanding_amount"])) for a in advances)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Total Advances", str(len(advances)), hint="All recorded entries", tone="blue")
    with k2:
        kpi_card("Effective Principal", format_inr(tot_eff), hint="Net after adjustments")
    with k3:
        kpi_card("Recovered (Finalized)", format_inr(tot_ded), hint="Settled via statements", tone="blue")
    with k4:
        kpi_card("Outstanding Due", format_inr(tot_out), hint="Carry-forward FIFO balance", tone="amber" if tot_out > 0 else "default")

    tab_issue, tab_bal, tab_ref = st.tabs(
        ["Issue Advance", "Advance Balances & Adjustments", "Refund Tracking"]
    )
    with tab_issue:
        _render_issue_advance_tab(active_farmers, advances)
    with tab_bal:
        _render_balances_and_actions_tab(advances, farmer_map)
    with tab_ref:
        _render_refund_tracking_tab(refunds, farmer_map)


render_advances_page()
