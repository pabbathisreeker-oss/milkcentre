"""Farmer Payment Statements page (DairyFlow design system)."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import streamlit as st

from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    page_header,
    render_detail_card,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import (
    load_cached_collections,
    load_cached_statements,
    load_dashboard_cycles,
    load_dashboard_farmers,
)
from app.illustrations import JUG_EMPTY_SVG
from app.payment_helpers import (
    VALID_STATEMENT_STATUSES,
    filter_statements,
    format_statement_label,
    summarize_statement_collections,
)
from services.payment_service import (
    delete_draft,
    finalize_statement,
    generate_statement,
    list_statement_payments,
    recalculate_draft,
)


def _render_generate_tab(cycles: list[dict], farmers: list[dict]) -> None:
    section(
        "Generate Farmer Payment Statement",
        subtitle="Creates a DRAFT statement linking unassigned cycle deliveries and computing FIFO advance deductions.",
    )

    open_cycles = [c for c in cycles if c.get("status") == "OPEN"]
    if not open_cycles:
        empty_state(
            JUG_EMPTY_SVG,
            "No OPEN Payment Cycles",
            "Create an OPEN payment cycle before generating farmer statements.",
        )
        return
    if not farmers:
        empty_state(
            JUG_EMPTY_SVG,
            "No Registered Farmers",
            "Register farmers and record milk collections first.",
        )
        return

    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            cycle_map = {
                f"#{c['cycle_id']} — {c['cycle_name']} ({c['start_date']} to {c['end_date']})": c
                for c in open_cycles
            }
            sel_cycle = st.selectbox(
                "Select OPEN Payment Cycle *",
                options=list(cycle_map.keys()),
                key="gen_stmt_cycle",
            )
            cycle = cycle_map[sel_cycle]
        with c2:
            farmer_map = {
                f"{f['farmer_code']} — {f['full_name']} ({f['phone_number']})": f
                for f in farmers
            }
            sel_farmer = st.selectbox(
                "Select Farmer *",
                options=list(farmer_map.keys()),
                key="gen_stmt_farmer",
            )
            farmer = farmer_map[sel_farmer]

    inline_alert(
        "Requires: today > cycle end date, zero existing DRAFT statements for this farmer, "
        "zero unassigned collections in an earlier cycle, and at least 1 unassigned collection in this cycle.",
        kind="info",
        title="Generation Prerequisites",
    )

    if st.button("Generate DRAFT Statement", type="primary", key="btn_generate_stmt"):
        res = generate_statement(
            cycle_id=int(cycle["cycle_id"]),
            farmer_id=int(farmer["farmer_id"]),
        )
        if render_feedback(
            res,
            success_message=(
                f"Generated DRAFT Statement #{res.data['statement_id']} for "
                f"{farmer['farmer_code']} ({farmer['full_name']}): "
                f"{res.data['total_milk_litres']} L, Gross {format_inr(res.data['gross_milk_amount'])}, "
                f"Deductions {format_inr(res.data['total_deductions'])}, Net {format_inr(res.data['net_payable_amount'])}."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def _render_directory_and_actions_tab(
    statements: list[dict],
    farmer_map: dict[int, dict],
    cycle_map: dict[int, dict],
) -> None:
    section(
        "Statements Directory",
        subtitle="Review gross milk payout, refund credits, FIFO advance deductions, and net payable amounts.",
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            search_query = st.text_input(
                "Search statement ID or farmer",
                placeholder="Statement ID, farmer code, name, or phone...",
                key="stmt_search_query",
            )
        with c2:
            status_filter = st.selectbox(
                "Status",
                options=["All", *VALID_STATEMENT_STATUSES],
                key="stmt_status_filter",
            )
        with c3:
            cycle_options = ["All", *[c["cycle_name"] for c in cycle_map.values()]]
            cycle_filter = st.selectbox(
                "Cycle", options=cycle_options, key="stmt_cycle_filter"
            )

    filtered = filter_statements(
        statements,
        farmer_map=farmer_map,
        status_filter=status_filter,
        search_query=search_query,
    )
    if cycle_filter != "All":
        filtered = [
            s
            for s in filtered
            if cycle_map.get(int(s["cycle_id"]), {}).get("cycle_name") == cycle_filter
        ]

    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Matching Statements",
            "No payment statements matched your search or status filter.",
        )
    else:
        rows = []
        for s in filtered:
            finfo = farmer_map.get(int(s["farmer_id"]), {})
            cinfo = cycle_map.get(int(s["cycle_id"]), {})
            rows.append(
                {
                    "ID": int(s["statement_id"]),
                    "Cycle": cinfo.get("cycle_name", s["cycle_id"]),
                    "Farmer Code": finfo.get("farmer_code", ""),
                    "Farmer Name": finfo.get("full_name", ""),
                    "Milk (L)": float(s["total_milk_litres"]),
                    "Gross": format_inr(s["gross_milk_amount"]),
                    "Refund Credits": format_inr(s["advance_refund_credits"]),
                    "Deductions": format_inr(s["total_deductions"]),
                    "Net Payable": format_inr(s["net_payable_amount"]),
                    "Status": s["payment_status"],
                    "Generated At": str(s["generated_at"]),
                    "Finalized At": str(s["finalized_at"] or "—"),
                }
            )
        data_table(pd.DataFrame(rows), formats={"Milk (L)": "%.2f"})

    section(
        "Draft Statement Actions",
        subtitle="Recalculate provisional collections/FIFO deductions, permanently finalize, or discard a DRAFT statement.",
    )
    drafts = [s for s in statements if s.get("payment_status") == "DRAFT"]
    if not drafts:
        empty_state(
            JUG_EMPTY_SVG,
            "No DRAFT Statements Open",
            "All existing statements are already finalized or paid.",
        )
        return

    draft_map = {
        format_statement_label(d, farmer_map, cycle_map): d for d in drafts
    }
    sel_draft_label = st.selectbox(
        "Select DRAFT Statement",
        options=list(draft_map.keys()),
        key="draft_action_select",
    )
    draft = draft_map[sel_draft_label]
    draft_id = int(draft["statement_id"])

    col_recalc, col_fin, col_del = st.columns(3)
    with col_recalc:
        with st.container(border=True):
            st.markdown("**Recalculate Draft**")
            st.caption("Refreshes milk totals, refund credits, and FIFO deductions after collection edits.")
            if st.button("Recalculate Draft", key="btn_recalc_draft"):
                res = recalculate_draft(draft_id)
                if render_feedback(
                    res,
                    success_message=f"Recalculated Draft #{draft_id}: Net Payable {format_inr(res.data['net_payable_amount'])}."
                    if res.ok
                    else None,
                ):
                    st.rerun()

    with col_fin:
        with st.container(border=True):
            st.markdown("**Finalize Statement**")
            st.caption("Locks linked collections & deductions permanently (auto-marks PAID if Net = ₹0).")
            confirm_fin = st.checkbox("Confirm finalize (locks deductions)", key="confirm_finalize")
            if st.button("Finalize Statement", type="primary", key="btn_finalize_stmt"):
                if not confirm_fin:
                    inline_alert("Please confirm before finalizing the statement.", kind="error")
                else:
                    res = finalize_statement(draft_id)
                    if render_feedback(
                        res,
                        success_message=f"Statement #{draft_id} finalized (Status: {res.data['payment_status']})."
                        if res.ok
                        else None,
                    ):
                        st.rerun()

    with col_del:
        with st.container(border=True):
            st.markdown("**Delete Draft**")
            st.caption("Unassigns linked collections and releases provisional FIFO reservations.")
            confirm_del = st.checkbox("Confirm delete draft", key="confirm_delete_draft")
            st.markdown('<div class="df-destructive-zone">', unsafe_allow_html=True)
            if st.button("Delete Draft", key="btn_delete_draft"):
                if not confirm_del:
                    inline_alert("Please confirm before deleting the draft statement.", kind="error")
                else:
                    res = delete_draft(draft_id)
                    if render_feedback(
                        res,
                        success_message=f"Deleted DRAFT Statement #{draft_id}.",
                    ):
                        st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)


def _render_details_tab(
    statements: list[dict],
    farmer_map: dict[int, dict],
    cycle_map: dict[int, dict],
) -> None:
    section(
        "Statement Breakdown & Linked Collections",
        subtitle="Inspect itemized payout calculation, payment progress, and cow/buffalo quality metrics.",
    )

    if not statements:
        empty_state(
            JUG_EMPTY_SVG,
            "No Statements Available",
            "Generate a statement first to inspect its line-by-line breakdown.",
        )
        return

    stmt_map = {
        format_statement_label(s, farmer_map, cycle_map): s for s in statements
    }
    sel_label = st.selectbox(
        "Select Statement", options=list(stmt_map.keys()), key="stmt_details_select"
    )
    stmt = stmt_map[sel_label]
    stmt_id = int(stmt["statement_id"])
    finfo = farmer_map.get(int(stmt["farmer_id"]), {})
    cinfo = cycle_map.get(int(stmt["cycle_id"]), {})

    paid_total = Decimal("0.00")
    if stmt.get("payment_status") != "DRAFT":
        pay_res = list_statement_payments(stmt_id)
        if pay_res.ok and pay_res.data:
            paid_total = sum(
                Decimal(str(p["amount_paid"]))
                for p in pay_res.data
                if not p.get("is_reversed")
            )
    net_payable = Decimal(str(stmt["net_payable_amount"]))
    remaining_due = max(Decimal("0.00"), net_payable - paid_total)

    left_h, right_h = st.columns([4, 1])
    with left_h:
        render_detail_card(
            f"Statement #{stmt_id}",
            [
                ("Farmer", f"{finfo.get('farmer_code', '')} — {finfo.get('full_name', '')}"),
                ("Village / Phone", f"{finfo.get('village', '—')} · {finfo.get('phone_number', '—')}"),
                ("Payment Cycle", str(cinfo.get("cycle_name", ""))),
                ("Period", f"{cinfo.get('start_date', '')} to {cinfo.get('end_date', '')}"),
            ],
            footer=f"Generated: {stmt.get('generated_at')} | Finalized: {stmt.get('finalized_at') or 'Not yet finalized'}",
        )
    with right_h:
        st.caption("Statement Status")
        status_badge(stmt["payment_status"])

    r1 = st.columns(4)
    with r1[0]:
        kpi_card("Milk Volume", f"{stmt['total_milk_litres']} L", hint="Linked deliveries", tone="blue")
    with r1[1]:
        kpi_card("Gross Milk", format_inr(stmt["gross_milk_amount"]), hint="Sum of deliveries")
    with r1[2]:
        kpi_card("Refund Credits", format_inr(stmt["advance_refund_credits"]), hint="Excess recovery credit")
    with r1[3]:
        kpi_card("FIFO Deductions", format_inr(stmt["total_deductions"]), hint="Applied to advances")

    r2 = st.columns(3)
    with r2[0]:
        kpi_card("Net Payable", format_inr(net_payable), hint="Statement payout", tone="blue")
    with r2[1]:
        kpi_card("Paid So Far", format_inr(paid_total), hint="Active disbursements")
    with r2[2]:
        kpi_card("Remaining Due", format_inr(remaining_due), hint="Unpaid balance", tone="amber" if remaining_due > 0 else "default")

    try:
        farmer_colls = load_cached_collections(farmer_id=int(stmt["farmer_id"]), include_voided=False)
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    summary = summarize_statement_collections(farmer_colls, stmt_id)

    section("Milk Breakdown & Quality Averages")
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        kpi_card("Cow Milk", f"{summary['cow_litres']} L", hint=f"Value: {format_inr(summary['cow_amount'])}")
    with b2:
        kpi_card("Buffalo Milk", f"{summary['buffalo_litres']} L", hint=f"Value: {format_inr(summary['buffalo_amount'])}")
    with b3:
        kpi_card("Weighted Avg FAT", f"{summary['avg_fat']}%" if summary["avg_fat"] is not None else "—", hint="Litre-weighted")
    with b4:
        kpi_card("Weighted Avg SNF", f"{summary['avg_snf']}%" if summary["avg_snf"] is not None else "—", hint="Litre-weighted")

    if summary["linked_rows"]:
        df = pd.DataFrame(summary["linked_rows"])[
            [
                "collection_id",
                "collection_date",
                "shift",
                "milk_type",
                "quantity_litres",
                "fat_percent",
                "snf_percent",
                "applied_rate_per_litre",
                "total_amount",
            ]
        ].copy()
        df["applied_rate_per_litre"] = df["applied_rate_per_litre"].map(format_inr)
        df["total_amount"] = df["total_amount"].map(format_inr)
        df = df.rename(
            columns={
                "collection_id": "ID",
                "collection_date": "Date",
                "shift": "Shift",
                "milk_type": "Type",
                "quantity_litres": "Litres",
                "fat_percent": "FAT %",
                "snf_percent": "SNF %",
                "applied_rate_per_litre": "Rate",
                "total_amount": "Total",
            }
        )
        data_table(df, formats={"Litres": "%.2f", "FAT %": "%.2f", "SNF %": "%.2f"})
    else:
        empty_state(
            JUG_EMPTY_SVG,
            "No Linked Collections Found",
            "No active deliveries are attached to this statement.",
        )


def render_statements_page() -> None:
    """Main entry point for Payment Statements management."""
    require_auth()
    page_header(
        "Payment Statements",
        "Generate cycle statements, manage DRAFT recalculations or finalization, and audit payout breakdowns.",
    )

    try:
        cycles = load_dashboard_cycles()
        farmers = load_dashboard_farmers()
        statements = load_cached_statements()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    farmer_map = {int(f["farmer_id"]): f for f in farmers}
    cycle_map = {int(c["cycle_id"]): c for c in cycles}

    draft_cnt = sum(1 for s in statements if s.get("payment_status") == "DRAFT")
    open_due_cnt = sum(
        1 for s in statements if s.get("payment_status") in ("FINALIZED", "PARTIALLY_PAID")
    )
    paid_cnt = sum(1 for s in statements if s.get("payment_status") == "PAID")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Total Statements", str(len(statements)), hint="All cycles", tone="blue")
    with k2:
        kpi_card("Draft Statements", str(draft_cnt), hint="Pending finalization")
    with k3:
        kpi_card("Awaiting Payout", str(open_due_cnt), hint="FINALIZED / PARTIALLY_PAID", tone="amber" if open_due_cnt else "default")
    with k4:
        kpi_card("Paid Statements", str(paid_cnt), hint="Fully settled")

    tab_gen, tab_dir, tab_det = st.tabs(
        ["Generate Statement", "Statements & Draft Actions", "Statement Details"]
    )
    with tab_gen:
        _render_generate_tab(cycles, farmers)
    with tab_dir:
        _render_directory_and_actions_tab(statements, farmer_map, cycle_map)
    with tab_det:
        _render_details_tab(statements, farmer_map, cycle_map)


render_statements_page()
