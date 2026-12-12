"""Analytics and Reports page (DairyFlow design system)."""

from __future__ import annotations

from datetime import timedelta

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from app.analytics_helpers import (
    dataframe_to_csv_bytes,
    get_ist_today,
    summarize_refund_overview,
)
from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    page_header,
    section,
    style_chart_figure,
)
from app.dashboard_cache import (
    load_cached_refund_states,
    load_dashboard_advances,
    load_dashboard_collections,
    load_dashboard_statements,
)
from app.illustrations import JUG_EMPTY_SVG
from services.analytics import (
    analyze_quality_trends,
    build_period_report,
    filter_by_date_range,
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
    rank_farmer_performance,
    summarize_monthly_collections,
    validate_date_range,
)
from services.analytics.queries import fetch_collections_df

_RANK_METRIC_LABELS = {
    "total_litres": "Total Milk Volume (Litres)",
    "total_amount": "Gross Milk Value (₹)",
    "avg_fat": "Weighted Avg FAT (%)",
    "avg_snf": "Weighted Avg SNF (%)",
    "delivery_count": "Number of Deliveries",
}


def _render_collection_analytics_tab(
    filtered_collections: pd.DataFrame, report: dict
) -> None:
    section(
        "Milk Collection & Supply Trends",
        subtitle="Daily intake progression and cow vs. buffalo supply breakdown.",
    )

    daily_df = report["daily_summary"]
    comp_df = report["milk_type_comparison"]
    monthly_df = summarize_monthly_collections(filtered_collections)

    if filtered_collections.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Collections in Selected Period",
            "Adjust the From Date, To Date, or Milk Type filter above to inspect deliveries.",
        )
        return

    c1, c2 = st.columns(2)
    with c1:
        fig_daily = style_chart_figure(plot_daily_collection_trend(daily_df))
        st.pyplot(fig_daily, width="stretch")
        plt.close(fig_daily)
    with c2:
        fig_comp = style_chart_figure(plot_cow_vs_buffalo(comp_df))
        st.pyplot(fig_comp, width="stretch")
        plt.close(fig_comp)

    section("Cow vs. Buffalo Comparison")
    comp_disp = comp_df.copy()
    if not comp_disp.empty and "total_amount" in comp_disp.columns:
        comp_disp["total_amount"] = comp_disp["total_amount"].map(format_inr)
    data_table(
        comp_disp,
        formats={"total_litres": "%.2f", "litres_share_pct": "%.2f", "amount_share_pct": "%.2f", "avg_fat": "%.2f", "avg_snf": "%.2f", "avg_rate": "%.2f"},
    )

    c3, c4 = st.columns(2)
    with c3:
        section("Daily Summary")
        if daily_df.empty:
            empty_state(JUG_EMPTY_SVG, "No Daily Records", "No deliveries match this filter.")
        else:
            d_disp = daily_df.copy()
            if "total_amount" in d_disp.columns:
                d_disp["total_amount"] = d_disp["total_amount"].map(format_inr)
            data_table(d_disp, formats={"total_litres": "%.2f", "avg_fat": "%.2f", "avg_snf": "%.2f", "avg_rate": "%.2f"})
    with c4:
        section("Monthly Summary")
        if monthly_df.empty:
            empty_state(JUG_EMPTY_SVG, "No Monthly Records", "No deliveries match this filter.")
        else:
            m_disp = monthly_df.copy()
            if "total_amount" in m_disp.columns:
                m_disp["total_amount"] = m_disp["total_amount"].map(format_inr)
            data_table(m_disp, formats={"total_litres": "%.2f", "avg_fat": "%.2f", "avg_snf": "%.2f", "avg_rate": "%.2f"})


def _render_quality_analytics_tab(
    filtered_collections: pd.DataFrame, report: dict
) -> None:
    section(
        "Milk Quality Analytics",
        subtitle="Quantity-weighted FAT% and SNF% averages across milk types and delivery dates.",
    )

    quality = report["quality_summary"]
    overall = quality["overall"]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Samples Analysed", str(quality["sample_count"]), hint="Filtered deliveries", tone="blue")
    with k2:
        kpi_card(
            "Weighted Avg FAT",
            f"{overall['weighted_avg_fat']:.2f}%" if overall["weighted_avg_fat"] is not None else "—",
            hint="Litre-weighted mean",
        )
    with k3:
        kpi_card(
            "Weighted Avg SNF",
            f"{overall['weighted_avg_snf']:.2f}%" if overall["weighted_avg_snf"] is not None else "—",
            hint="Litre-weighted mean",
        )
    with k4:
        kpi_card(
            "FAT Range (Min–Max)",
            f"{overall['min_fat']}–{overall['max_fat']}%" if overall["min_fat"] is not None else "—",
            hint="Observed spread",
        )

    by_type = quality.get("by_milk_type", {})
    if by_type:
        type_rows = [
            {
                "Milk Type": mtype,
                "Weighted FAT (%)": stats["weighted_avg_fat"],
                "Weighted SNF (%)": stats["weighted_avg_snf"],
                "Min/Max FAT (%)": f"{stats['min_fat']}–{stats['max_fat']}",
                "Min/Max SNF (%)": f"{stats['min_snf']}–{stats['max_snf']}",
            }
            for mtype, stats in by_type.items()
        ]
        data_table(pd.DataFrame(type_rows), formats={"Weighted FAT (%)": "%.2f", "Weighted SNF (%)": "%.2f"})

    if filtered_collections.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Quality Samples Found",
            "No milk collections matched the selected date and milk type filters.",
        )
        return

    trend_freq = st.radio(
        "Trend Granularity",
        options=["D", "M"],
        format_func=lambda x: "Daily" if x == "D" else "Monthly",
        horizontal=True,
        key="quality_trend_freq",
    )
    trend_df = analyze_quality_trends(filtered_collections, freq=trend_freq)

    c1, c2 = st.columns(2)
    with c1:
        fig_q = style_chart_figure(plot_quality_trends(trend_df))
        st.pyplot(fig_q, width="stretch")
        plt.close(fig_q)
    with c2:
        fig_scatter = style_chart_figure(plot_fat_snf_distribution(filtered_collections))
        st.pyplot(fig_scatter, width="stretch")
        plt.close(fig_scatter)

    if not trend_df.empty:
        section("Quality Trend Table")
        data_table(trend_df, formats={"total_litres": "%.2f", "avg_fat": "%.2f", "avg_snf": "%.2f", "fat_change": "%.2f", "snf_change": "%.2f"})


def _render_farmer_performance_tab(filtered_collections: pd.DataFrame) -> None:
    section(
        "Farmer Performance Rankings",
        subtitle="Compare farmer supply volume, gross milk earnings, and average quality.",
    )

    c1, c2 = st.columns([1.2, 1])
    with c1:
        metric = st.selectbox(
            "Rank Farmers By",
            options=list(_RANK_METRIC_LABELS.keys()),
            format_func=lambda k: _RANK_METRIC_LABELS[k],
            key="rank_metric_select",
        )
    with c2:
        top_n = st.slider("Top Farmers in Chart", min_value=3, max_value=25, value=10)

    ranked_df = rank_farmer_performance(filtered_collections, metric=metric)
    if ranked_df.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Farmer Supply in Selected Range",
            "Broaden the date range or switch Milk Type to All to rank farmer deliveries.",
        )
        return

    fig_top = style_chart_figure(plot_top_farmers(ranked_df, top_n=top_n))
    st.pyplot(fig_top, width="stretch")
    plt.close(fig_top)

    ranked_disp = ranked_df.copy()
    if "total_amount" in ranked_disp.columns:
        ranked_disp["total_amount"] = ranked_disp["total_amount"].map(format_inr)
    data_table(
        ranked_disp,
        formats={"total_litres": "%.2f", "litres_share_pct": "%.2f", "amount_share_pct": "%.2f", "avg_fat": "%.2f", "avg_snf": "%.2f", "avg_rate": "%.2f"},
    )


def _render_payments_reports_tab(
    report: dict,
    refunds: list[dict],
) -> None:
    section(
        "Payments, Advances & Settlement Reports",
        subtitle="Statement settlement totals, recoverable advances, refund credits, and CSV exports.",
    )

    pa = report["payments_and_advances"]
    pay = pa["payments"]
    adv = pa["advances"]
    ref_summary = summarize_refund_overview(refunds)

    p_cols = st.columns(4)
    with p_cols[0]:
        kpi_card("Total Statements", str(pay["total_statements"]), hint="Issued statements", tone="blue")
    with p_cols[1]:
        kpi_card("Net Payable", format_inr(pay["net_payable_amount"]), hint="After deductions & credits")
    with p_cols[2]:
        kpi_card("Total Paid", format_inr(pay["total_paid"]), hint="Settled payouts", tone="blue")
    with p_cols[3]:
        kpi_card("Remaining Payable", format_inr(pay["remaining_payable"]), hint="Pending disbursement", tone="amber" if pay["remaining_payable"] > 0 else "default")

    a_cols = st.columns(4)
    with a_cols[0]:
        kpi_card("Total Advances", str(adv["total_advances"]), hint="Recorded advances")
    with a_cols[1]:
        kpi_card("Effective Principal", format_inr(adv["effective_principal"]), hint="Adjusted principal")
    with a_cols[2]:
        kpi_card("Finalized Deductions", format_inr(adv["finalized_deductions"]), hint="Recovered via statements")
    with a_cols[3]:
        kpi_card("Advance Outstanding", format_inr(adv["outstanding_amount"]), hint="Remaining to recover", tone="amber" if adv["outstanding_amount"] > 0 else "default")

    if ref_summary["by_state"]:
        section("Excess-Recovery Refund Status Summary")
        ref_rows = [
            {
                "Refund State": state,
                "Count": info["count"],
                "Amount": format_inr(info["amount"]),
            }
            for state, info in ref_summary["by_state"].items()
        ]
        data_table(pd.DataFrame(ref_rows))

    balances_df = report["outstanding_balances"]
    section("Farmer Outstanding Balance Report")
    if balances_df.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Statement or Advance Balances",
            "Outstanding balances will appear once statements or advances are recorded.",
        )
    else:
        fig_bal = style_chart_figure(plot_outstanding_balances(balances_df))
        st.pyplot(fig_bal, width="stretch")
        plt.close(fig_bal)

        bal_disp = balances_df.copy()
        for col in ("net_payable_amount", "total_paid", "remaining_payable", "advance_outstanding", "net_position"):
            if col in bal_disp.columns:
                bal_disp[col] = bal_disp[col].map(format_inr)
        data_table(bal_disp)

    section(
        "Export CSV Reports",
        subtitle="Download filtered analytics datasets for audit, spreadsheet review, or record archiving.",
    )
    d1, d2, d3, d4 = st.columns(4)
    with d1:
        st.download_button(
            "Collection Summary CSV",
            data=dataframe_to_csv_bytes(report["daily_summary"]),
            file_name="collection_summary_report.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with d2:
        st.download_button(
            "Milk Quality CSV",
            data=dataframe_to_csv_bytes(report["quality_trends"]),
            file_name="milk_quality_report.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with d3:
        st.download_button(
            "Farmer Performance CSV",
            data=dataframe_to_csv_bytes(report["farmer_rankings"]),
            file_name="farmer_performance_report.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with d4:
        st.download_button(
            "Outstanding Balances CSV",
            data=dataframe_to_csv_bytes(balances_df),
            file_name="payment_outstanding_report.csv",
            mime="text/csv",
            use_container_width=True,
        )


def render_analytics_page() -> None:
    """Main entry point for Analytics & Reports."""
    require_auth()
    page_header(
        "Analytics & Reports",
        "Supply trends, quantity-weighted FAT/SNF quality, farmer rankings, and CSV exports.",
    )

    with st.container(border=True):
        today_ist = get_ist_today()
        f1, f2, f3 = st.columns([1, 1, 1])
        with f1:
            start_date = st.date_input(
                "From Date", value=today_ist - timedelta(days=30), key="ana_start_date"
            )
        with f2:
            end_date = st.date_input("To Date", value=today_ist, key="ana_end_date")
        with f3:
            milk_filter = st.selectbox(
                "Milk Type", options=["All", "COW", "BUFFALO"], key="ana_milk_filter"
            )

    try:
        validate_date_range(start_date, end_date)
        if milk_filter == "All":
            collections_df = load_dashboard_collections(start_date, end_date)
        else:
            collections_df = fetch_collections_df(
                start_date=start_date,
                end_date=end_date,
                milk_type=milk_filter,
            )
        statements_df = load_dashboard_statements()
        advances_df = load_dashboard_advances()
        refunds = load_cached_refund_states()
    except (ValueError, RuntimeError) as exc:
        inline_alert(str(exc), kind="error")
        return

    filtered_collections = filter_by_date_range(
        collections_df,
        date_col="collection_date",
        start_date=start_date,
        end_date=end_date,
    )
    report = build_period_report(
        filtered_collections,
        statements_df,
        advances_df,
        start_date=start_date,
        end_date=end_date,
    )

    tab_col, tab_qual, tab_farm, tab_rep = st.tabs(
        [
            "Collection Analytics",
            "Milk Quality (FAT & SNF)",
            "Farmer Performance",
            "Payments, Advances & CSV",
        ]
    )
    with tab_col:
        _render_collection_analytics_tab(filtered_collections, report)
    with tab_qual:
        _render_quality_analytics_tab(filtered_collections, report)
    with tab_farm:
        _render_farmer_performance_tab(filtered_collections)
    with tab_rep:
        _render_payments_reports_tab(report, refunds)


render_analytics_page()
