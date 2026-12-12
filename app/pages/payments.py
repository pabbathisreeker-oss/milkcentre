"""Statement Payment Transactions page (DairyFlow design system)."""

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
    render_detail_card,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import load_dashboard_statements
from app.illustrations import JUG_EMPTY_SVG
from app.transaction_helpers import (
    VALID_PAYMENT_MODES,
    filter_payment_history,
    validate_payment_inputs,
    validate_reversal_inputs,
)
from services.payment_service import (
    list_statement_payments,
    record_payment,
    reverse_payment,
)


def _load_statements_records() -> list[dict]:
    df = load_dashboard_statements()
    if df.empty:
        return []
    return df.to_dict(orient="records")


def _render_record_payment_tab(all_statements: list[dict]) -> None:
    section(
        "Record Statement Payment",
        subtitle="Disburse full or partial payouts against FINALIZED or PARTIALLY_PAID statements.",
    )

    payable = [
        s
        for s in all_statements
        if s.get("payment_status") in ("FINALIZED", "PARTIALLY_PAID")
        and Decimal(str(s.get("remaining_payable", 0))) > 0
    ]

    if not payable:
        empty_state(
            JUG_EMPTY_SVG,
            "All Finalized Statements Settled",
            "There are currently no finalized statements with an outstanding payable balance.",
        )
        return

    stmt_map = {
        (
            f"Stmt #{int(s['statement_id'])} | {s['cycle_name']} | "
            f"{s['farmer_code']} ({s['full_name']}) | "
            f"Outstanding {format_inr(s['remaining_payable'])} [{s['payment_status']}]"
        ): s
        for s in payable
    }

    sel_label = st.selectbox(
        "Select Statement with Outstanding Balance *",
        options=list(stmt_map.keys()),
        key="pay_stmt_select",
    )
    stmt = stmt_map[sel_label]
    stmt_id = int(stmt["statement_id"])
    remaining = Decimal(f"{float(stmt['remaining_payable']):.2f}")

    c_l, c_r = st.columns([4, 1])
    with c_l:
        render_detail_card(
            f"Statement #{stmt_id} · {stmt['farmer_code']} — {stmt['full_name']}",
            [
                ("Village", str(stmt["village"])),
                ("Cycle", str(stmt["cycle_name"])),
                ("Period", f"{stmt['start_date']} to {stmt['end_date']}"),
                ("Remaining Payable", format_inr(remaining)),
            ],
        )
    with c_r:
        st.caption("Current Status")
        status_badge(stmt["payment_status"])

    m1, m2, m3 = st.columns(3)
    with m1:
        kpi_card("Net Payable", format_inr(stmt["net_payable_amount"]), hint="Finalized payout")
    with m2:
        kpi_card("Already Paid", format_inr(stmt["total_paid"]), hint="Active payments", tone="blue")
    with m3:
        kpi_card("Remaining Payable", format_inr(remaining), hint="Maximum allowed now", tone="amber")

    with st.form(f"record_payment_form_{stmt_id}"):
        c1, c2, c3 = st.columns(3)
        with c1:
            amount_paid = st.number_input(
                "Payment Amount (₹) *",
                min_value=0.01,
                max_value=float(remaining),
                value=float(remaining),
                step=50.0,
                format="%.2f",
            )
        with c2:
            payment_mode = st.selectbox(
                "Payment Mode *", options=list(VALID_PAYMENT_MODES)
            )
        with c3:
            payment_date = st.date_input("Payment Date *", value=get_ist_today())

        is_partial = Decimal(f"{amount_paid:.2f}") < remaining
        st.caption(
            f"Settlement Type: **{'Partial Installment' if is_partial else 'Full Final Settlement'}** "
            f"(Overpayments are strictly prevented by PostgreSQL)."
        )

        c4, c5 = st.columns(2)
        with c4:
            tx_ref = st.text_input(
                "Transaction Reference (Optional)",
                placeholder="e.g., UTR / Cheque / Receipt No.",
            )
        with c5:
            notes = st.text_input("Notes (Optional)", placeholder="e.g., First installment")

        submitted = st.form_submit_button("Record Payment", type="primary")

    if submitted:
        valid, err = validate_payment_inputs(
            statement_id=stmt_id,
            amount_paid=amount_paid,
            payment_mode=payment_mode,
            remaining_payable=remaining,
        )
        if not valid:
            inline_alert(err or "Invalid payment input.", kind="error")
            return

        res = record_payment(
            statement_id=stmt_id,
            amount_paid=Decimal(f"{amount_paid:.2f}"),
            payment_mode=payment_mode,
            payment_date=payment_date,
            transaction_reference=tx_ref or None,
            notes=notes or None,
        )
        if render_feedback(
            res,
            success_message=(
                f"Recorded Payment #{res.data['payment_id']} of {format_inr(res.data['amount_paid'])} "
                f"({res.data['payment_mode']}) for Statement #{stmt_id}."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def _render_history_and_reversal_tab(all_statements: list[dict]) -> None:
    section(
        "Payment History & Safe Reversal",
        subtitle="Audit active or reversed transactions; reversal is restricted to PARTIALLY_PAID statements.",
    )

    non_draft = [s for s in all_statements if s.get("payment_status") != "DRAFT"]
    if not non_draft:
        empty_state(
            JUG_EMPTY_SVG,
            "No Finalized Statements",
            "Finalize a payment statement first to record or inspect transactions.",
        )
        return

    stmt_map = {
        (
            f"Stmt #{int(s['statement_id'])} | {s['cycle_name']} | "
            f"{s['farmer_code']} ({s['full_name']}) | "
            f"Paid {format_inr(s['total_paid'])} / {format_inr(s['net_payable_amount'])} "
            f"[{s['payment_status']}]"
        ): s
        for s in non_draft
    }

    sel_label = st.selectbox(
        "Select Statement to View Payments",
        options=list(stmt_map.keys()),
        key="hist_stmt_select",
    )
    stmt = stmt_map[sel_label]
    stmt_id = int(stmt["statement_id"])

    pay_res = list_statement_payments(stmt_id)
    if not pay_res.ok:
        render_feedback(pay_res)
        return

    payments: list[dict] = pay_res.data or []
    with st.container(border=True):
        f1, f2 = st.columns([1, 1])
        with f1:
            mode_filter = st.selectbox(
                "Filter by Mode",
                options=["All", *VALID_PAYMENT_MODES],
                key="pay_hist_mode_filter",
            )
        with f2:
            include_reversed = st.checkbox(
                "Include reversed payments", value=True, key="pay_hist_include_rev"
            )

    filtered = filter_payment_history(
        payments, mode_filter=mode_filter, include_reversed=include_reversed
    )
    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Payment Transactions Found",
            "No payment transactions match the selected mode or reversal filter.",
        )
    else:
        df = pd.DataFrame(filtered)[
            [
                "payment_id",
                "payment_date",
                "paid_at",
                "amount_paid",
                "payment_mode",
                "transaction_reference",
                "notes",
                "is_reversed",
                "reversed_at",
                "reversal_reason",
            ]
        ].copy()
        df["amount_paid"] = df["amount_paid"].map(format_inr)
        df["is_reversed"] = df["is_reversed"].map(lambda v: "Reversed" if v else "Posted")
        df = df.rename(
            columns={
                "payment_id": "Payment ID",
                "payment_date": "Date",
                "paid_at": "Paid At",
                "amount_paid": "Amount",
                "payment_mode": "Mode",
                "transaction_reference": "Reference",
                "notes": "Notes",
                "is_reversed": "Status",
                "reversed_at": "Reversed At",
                "reversal_reason": "Reversal Reason",
            }
        )
        data_table(df)

    section("Reverse an Eligible Payment")
    if stmt.get("payment_status") != "PARTIALLY_PAID":
        inline_alert(
            f"Payments can be reversed only while a statement is PARTIALLY_PAID "
            f"(this statement is currently {stmt['payment_status']}).",
            kind="info",
            title="Reversal Not Permitted",
        )
        return

    active_payments = [p for p in payments if not p.get("is_reversed")]
    if not active_payments:
        empty_state(
            JUG_EMPTY_SVG,
            "No Active Payments to Reverse",
            "All recorded transactions on this statement have already been reversed.",
        )
        return

    pay_map = {
        (
            f"Payment #{p['payment_id']} | {p['payment_date']} | "
            f"{format_inr(p['amount_paid'])} via {p['payment_mode']} "
            f"({p['transaction_reference'] or 'No ref'})"
        ): p
        for p in active_payments
    }
    sel_pay_label = st.selectbox(
        "Select Payment to Reverse",
        options=list(pay_map.keys()),
        key="rev_pay_select",
    )
    pay_row = pay_map[sel_pay_label]

    inline_alert(
        "Reversing marks this transaction as reversed with a reason and timestamp; ledger rows are never deleted.",
        kind="error",
        title="One-Way Financial Reversal",
    )

    st.markdown('<div class="df-destructive-zone">', unsafe_allow_html=True)
    with st.form(f"reverse_payment_form_{pay_row['payment_id']}"):
        reversal_reason = st.text_input(
            "Reversal Reason *",
            placeholder="e.g., Incorrect amount or duplicate entry",
        )
        confirm_rev = st.checkbox(
            "I confirm reversing this payment (payment history is preserved, never deleted).",
            value=False,
        )
        submitted_rev = st.form_submit_button("Reverse Payment")
    st.markdown("</div>", unsafe_allow_html=True)

    if submitted_rev:
        valid_r, err_r = validate_reversal_inputs(
            payment_id=int(pay_row["payment_id"]),
            reversal_reason=reversal_reason,
            confirmed=confirm_rev,
        )
        if not valid_r:
            inline_alert(err_r or "Please provide a reversal reason and confirm.", kind="error")
            return

        res_rev = reverse_payment(
            payment_id=int(pay_row["payment_id"]),
            reversal_reason=reversal_reason,
        )
        if render_feedback(
            res_rev,
            success_message=f"Payment #{pay_row['payment_id']} has been reversed.",
        ):
            st.rerun()


def render_payments_page() -> None:
    """Main entry point for Statement Payments."""
    require_auth()
    page_header(
        "Statement Payments",
        "Disburse full or partial payouts against finalized statements and audit payment reversals.",
    )

    try:
        all_statements = _load_statements_records()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    fin_open = [
        s
        for s in all_statements
        if s.get("payment_status") in ("FINALIZED", "PARTIALLY_PAID")
        and Decimal(str(s.get("remaining_payable", 0))) > 0
    ]
    total_due = sum(Decimal(str(s.get("remaining_payable", 0))) for s in fin_open)
    total_paid = sum(Decimal(str(s.get("total_paid", 0))) for s in all_statements)
    paid_count = sum(1 for s in all_statements if s.get("payment_status") == "PAID")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Awaiting Payout", str(len(fin_open)), hint="FINALIZED or PARTIALLY_PAID", tone="amber" if fin_open else "default")
    with k2:
        kpi_card("Remaining Due", format_inr(total_due), hint="Pending disbursement", tone="amber" if total_due > 0 else "default")
    with k3:
        kpi_card("Total Paid Out", format_inr(total_paid), hint="Posted disbursements", tone="blue")
    with k4:
        kpi_card("Fully Paid", str(paid_count), hint="Locked & settled statements")

    tab_pay, tab_hist = st.tabs(["Record Payment", "Payment History & Reversal"])
    with tab_pay:
        _render_record_payment_tab(all_statements)
    with tab_hist:
        _render_history_and_reversal_tab(all_statements)


render_payments_page()
