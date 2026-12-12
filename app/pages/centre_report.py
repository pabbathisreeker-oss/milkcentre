"""Admin-only Centre Performance Report page with on-screen preview and PDF export."""

from __future__ import annotations

from datetime import timedelta

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from app.analytics_helpers import get_ist_today
from app.auth import require_auth
from app.components import (
    DEFAULT_MILK_SVG,
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    page_header,
    render_feedback,
    section,
    status_badge,
    style_chart_figure,
)
from services.advance_service import list_refund_states
from services.analytics.centre_report import (
    build_centre_performance_data,
    render_centre_performance_pdf,
)
from services.analytics.charts import (
    plot_daily_collection_trend,
    plot_quality_trends,
    plot_top_farmers,
)
from services.analytics.queries import (
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    validate_date_range,
)
from services.farmer_service import list_farmers
from services.payment_service import list_cycles


def render_centre_report_page() -> None:
    """Render the Admin-only Centre Performance Report preview and PDF download."""
    require_auth()

    page_header(
        "Centre Performance Report",
        "Generate a period-scoped operational, quality, and financial summary and download as PDF.",
    )

    with st.container(border=True):
        today_ist = get_ist_today()
        c1, c2, c3 = st.columns([1, 1, 1])
        with c1:
            from_date = st.date_input(
                "From Date",
                value=today_ist - timedelta(days=30),
                key="cpr_from_date",
            )
        with c2:
            to_date = st.date_input(
                "To Date",
                value=today_ist,
                key="cpr_to_date",
            )
        with c3:
            st.caption("Report Scope")
            st.write("All 8 DairyFlow audit sections")

    try:
        validate_date_range(from_date, to_date)
        collections_df = fetch_collections_df(start_date=from_date, end_date=to_date)
        statements_df = fetch_payment_statements_df()
        advances_df = fetch_advance_summary_df()
    except (ValueError, RuntimeError) as exc:
        inline_alert(str(exc), kind="error", title="Unable to build report")
        return

    farmers_res = list_farmers()
    cycles_res = list_cycles()
    refunds_res = list_refund_states()
    for res in (farmers_res, cycles_res, refunds_res):
        if not res.ok:
            render_feedback(res)
            return

    report = build_centre_performance_data(
        from_date=from_date,
        to_date=to_date,
        collections_df=collections_df,
        farmers=farmers_res.data or [],
        statements_df=statements_df,
        advances_df=advances_df,
        cycles=cycles_res.data or [],
        refunds=refunds_res.data or [],
    )

    ov = report["overview"]
    co = report["collections"]
    qu = report["quality"]
    fp = report["farmers_perf"]
    fi = report["financials"]
    ad = report["advances_refunds"]
    cy = report["cycles_summary"]
    su = report["final_summary"]

    pdf_bytes = render_centre_performance_pdf(report)
    st.download_button(
        "Download Complete PDF Report",
        data=pdf_bytes,
        file_name=f"dairyflow_centre_report_{from_date.isoformat()}_{to_date.isoformat()}.pdf",
        mime="application/pdf",
        type="primary",
        key="cpr_download_pdf_btn",
    )

    # 1. Centre Overview
    section("1. Centre Overview", subtitle=f"Generated {ov['generated_at']}")
    o1, o2, o3, o4 = st.columns(4)
    with o1:
        kpi_card("Period", f"{ov['calendar_days']} days", hint=f"{ov['from_date']} to {ov['to_date']}", tone="blue")
    with o2:
        kpi_card("Registered Farmers", str(ov["total_farmers"]), hint=f"{ov['active_farmers']} active · {ov['inactive_farmers']} inactive")
    with o3:
        kpi_card("Villages Covered", str(ov["villages_count"]), hint="Unique supplier villages")
    with o4:
        kpi_card("Supplying in Period", str(fp["supplying_farmers_count"]), hint="Distinct farmers with deliveries")

    # 2. Milk Collection Summary
    section("2. Milk Collection Summary")
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        kpi_card("Total Litres", f"{co['total_litres']:,.2f} L", hint=f"{co['delivery_count']} deliveries", tone="blue")
    with m2:
        kpi_card("Cow / Buffalo", f"{co['cow_litres']:,.2f} / {co['buffalo_litres']:,.2f} L", hint="Cow L / Buffalo L")
    with m3:
        kpi_card("Morning / Evening", f"{co['morning_litres']:,.2f} / {co['evening_litres']:,.2f} L", hint=f"{co['morning_count']}M / {co['evening_count']}E shifts")
    with m4:
        avg_day = f"{co['avg_per_collection_day']:,.2f} L" if co["avg_per_collection_day"] is not None else "Unavailable"
        kpi_card("Avg / Active Day", avg_day, hint=f"{co['active_collection_days']} active day(s)")

    if co["delivery_count"] == 0:
        empty_state(
            DEFAULT_MILK_SVG,
            "No Milk Deliveries in Selected Range",
            "Zero non-voided collections were logged between these dates. Adjust the From/To dates or log intake first.",
        )
    else:
        fig_daily = style_chart_figure(plot_daily_collection_trend(co["daily_summary_df"]))
        st.pyplot(fig_daily, width="stretch")
        plt.close(fig_daily)

    # 3. Milk Quality Analysis
    section("3. Milk Quality Analysis")
    q1, q2, q3 = st.columns(3)
    with q1:
        kpi_card("Samples", str(qu["sample_count"]), hint="Non-voided deliveries")
    with q2:
        kpi_card(
            "Weighted Avg FAT",
            f"{qu['weighted_avg_fat']:.2f}%" if qu["weighted_avg_fat"] is not None else "Unavailable",
            hint="Quantity-weighted" if qu["weighted_avg_fat"] is not None else "No deliveries in range",
        )
    with q3:
        kpi_card(
            "Weighted Avg SNF",
            f"{qu['weighted_avg_snf']:.2f}%" if qu["weighted_avg_snf"] is not None else "Unavailable",
            hint="Quantity-weighted" if qu["weighted_avg_snf"] is not None else "No deliveries in range",
        )
    if qu["by_milk_type"]:
        q_rows = [
            {
                "Milk Type": mtype,
                "Weighted FAT (%)": stats["weighted_avg_fat"],
                "Weighted SNF (%)": stats["weighted_avg_snf"],
                "Min–Max FAT (%)": f"{stats['min_fat']}–{stats['max_fat']}",
                "Min–Max SNF (%)": f"{stats['min_snf']}–{stats['max_snf']}",
            }
            for mtype, stats in qu["by_milk_type"].items()
        ]
        data_table(pd.DataFrame(q_rows))
        fig_q = style_chart_figure(plot_quality_trends(qu["quality_trends_df"]))
        st.pyplot(fig_q, width="stretch")
        plt.close(fig_q)

    # 4. Farmer Performance
    section("4. Farmer Performance")
    if fp["top_suppliers_df"].empty:
        empty_state(DEFAULT_MILK_SVG, "No Supplier Deliveries", "No farmer supply records exist in this date range.")
    else:
        fig_top = style_chart_figure(plot_top_farmers(fp["ranked_df"], top_n=8))
        st.pyplot(fig_top, width="stretch")
        plt.close(fig_top)
        data_table(fp["top_suppliers_df"])

    # 5. Financial Summary
    section("5. Financial Summary", subtitle="Statements reflect cycles overlapping the selected period.")
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        kpi_card("Period Collection Value", format_inr(fi["period_collection_value"]), hint="Deliveries in date range", tone="blue")
    with f2:
        kpi_card("Statement Net Payable", format_inr(fi["net_payable"]), hint=f"Gross {format_inr(fi['statement_gross_milk'])} · Ded {format_inr(fi['total_deductions'])}")
    with f3:
        kpi_card("Amount Paid", format_inr(fi["amount_paid"]), hint=f"Refund credits {format_inr(fi['advance_refund_credits'])}")
    with f4:
        kpi_card("Pending Payments", format_inr(fi["pending_payments"]), hint=f"{fi['overlapping_statement_count']} overlapping statement(s)", tone="amber" if fi["pending_payments"] > 0 else "default")

    # 6. Advances and Refunds
    section("6. Advances & Refunds")
    a1, a2, a3, a4 = st.columns(4)
    with a1:
        kpi_card("Issued in Period", format_inr(ad["issued_in_period_amount"]), hint=f"{ad['issued_in_period_count']} advance(s)")
    with a2:
        kpi_card("Recovered (Centre Total)", format_inr(ad["recovered_amount"]), hint=f"Effective {format_inr(ad['effective_principal'])}")
    with a3:
        kpi_card("Outstanding Advances", format_inr(ad["outstanding_amount"]), hint=f"{ad['cancelled_count']} cancelled ({format_inr(ad['cancelled_amount'])})", tone="amber" if ad["outstanding_amount"] > 0 else "default")
    with a4:
        kpi_card("Pending Refunds", format_inr(ad["pending_refund_amount"]), hint=f"{ad['pending_refund_count']} pending · {ad['refunded_count']} refunded")

    # 7. Payment Cycle Summary
    section("7. Payment Cycle Summary")
    c_cols = st.columns(4)
    with c_cols[0]:
        kpi_card("Overlapping Cycles", str(cy["total_cycles"]), hint=f"{cy['open_cycles']} open · {cy['closed_cycles']} closed · {cy['paid_cycles']} paid")
    with c_cols[1]:
        kpi_card("Statements Generated", str(cy["statements_generated"]), hint="Across overlapping cycles")
    with c_cols[2]:
        kpi_card("Paid / Partially Paid", f"{cy['paid_statements']} / {cy['partially_paid_statements']}", hint="Settled / in progress")
    with c_cols[3]:
        kpi_card("Pending Statements", str(cy["pending_statements"]), hint=f"{cy['finalized_unpaid_statements']} finalized · {cy['draft_statements']} draft")

    # 8. Final Centre Summary
    section("8. Final Centre Summary")
    for obs in su["observations"]:
        st.markdown(f"- {obs}")


render_centre_report_page()
