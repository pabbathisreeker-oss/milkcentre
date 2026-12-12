"""DairyFlow Operations Dashboard (Stage 5)."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from app.analytics_helpers import (
    LARGE_ADVANCE_THRESHOLD,
    compute_stage5_dashboard_metrics,
    get_ist_today_and_shift,
)
from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    section,
    status_badge,
)
from app.dashboard_cache import load_all_dashboard_inputs
from app.illustrations import COW_INLINE_SVG, JUG_EMPTY_SVG
from app.theme import TOKENS


def _nav_link(page_path: str, label: str) -> None:
    """Render st.page_link inside st.navigation, or a clean button fallback in standalone AppTest."""
    try:
        st.page_link(page_path, label=label)
    except st.errors.StreamlitPageNotFoundError:
        if st.button(label, key=f"fallback_{page_path}_{label}"):
            st.switch_page(page_path)


def _render_dashboard_header(today_ist, current_shift: str) -> None:
    left, right = st.columns([3.2, 1.3], vertical_alignment="center")
    with left:
        st.markdown(
            f'<h1 style="margin:0;font-family:var(--df-font-head);font-size:26px;'
            f'font-weight:800;color:var(--df-head);">Dashboard</h1>',
            unsafe_allow_html=True,
        )
        meta_col1, meta_col2 = st.columns([1.4, 3])
        with meta_col1:
            st.caption(f"Asia/Kolkata · {today_ist.isoformat()}")
        with meta_col2:
            status_badge("OPEN" if current_shift == "MORNING" else "ACTIVE", label=f"{current_shift} SHIFT")

    with right:
        c_btn, c_cow = st.columns([2, 1], vertical_alignment="center")
        with c_btn:
            if st.button(
                "+ Record collection",
                type="primary",
                use_container_width=True,
                key="dash_record_coll_btn",
            ):
                st.switch_page("app/pages/collections.py")
        with c_cow:
            cow_html = (
                '<div style="width:58px;height:58px;overflow:hidden;'
                'border-radius:58% 42% 55% 45%/52% 46% 54% 48%;'
                'border:1px solid var(--df-border);margin-left:auto;">'
                f"{COW_INLINE_SVG}</div>"
            )
            st.markdown(cow_html, unsafe_allow_html=True)

    st.divider()


def render_dashboard_page() -> None:
    """Render the 5-section DairyFlow Dashboard."""
    require_auth()

    today_ist, current_shift = get_ist_today_and_shift()
    _render_dashboard_header(today_ist, current_shift)

    try:
        datasets = load_all_dashboard_inputs(today_ist)
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error", title="Unable to load dashboard data")
        return

    metrics = compute_stage5_dashboard_metrics(
        today_ist=today_ist,
        collections_df=datasets["collections_df"],
        farmers=datasets["farmers"],
        statements_df=datasets["statements_df"],
        advances_df=datasets["advances_df"],
        cycles=datasets["cycles"],
    )

    # 1. Today Strip (4 KPIs of varied visual weight)
    k1, k2, k3, k4 = st.columns([1.25, 1.05, 1.0, 1.1])
    with k1:
        kpi_card(
            "Today's Milk",
            f"{metrics['today_litres']:,.2f} L",
            delta=metrics["litres_delta"],
            hint=f"Morning {metrics['today_morning']:,.2f} L · Evening {metrics['today_evening']:,.2f} L",
            tone="blue",
        )
    with k2:
        kpi_card(
            "Delivered Today",
            f"{metrics['delivered_active_today']} / {metrics['active_farmers']}",
            hint="Active farmers with a delivery today",
            progress=metrics["delivery_progress"],
        )
    with k3:
        if metrics["today_fat"] is not None and metrics["today_snf"] is not None:
            qual_val = f"{metrics['today_fat']:.2f}% / {metrics['today_snf']:.2f}%"
            qual_hint = "Weighted FAT / SNF today"
        else:
            qual_val = "No deliveries"
            qual_hint = "Awaiting today's first shift"
        kpi_card(
            "Today's Quality",
            qual_val,
            delta=metrics["quality_delta"],
            hint=qual_hint,
        )
    with k4:
        kpi_card(
            "Unpaid Balance",
            format_inr(metrics["unpaid_balance"]),
            hint=f"{format_inr(metrics['total_paid'])} paid to date",
            tone="amber" if metrics["unpaid_balance"] > 0 else "default",
        )

    # 2. Needs Attention + 4. Current Cycle Card
    col_att, col_cyc = st.columns([1.15, 1], gap="large")
    with col_att:
        section("Needs Attention", subtitle="Actionable items derived from live centre data")
        att = metrics["attention"]
        attention_rows: list[tuple[str, str, str, str]] = []
        if att["no_delivery_today_count"] > 0:
            attention_rows.append(
                (
                    "DRAFT",
                    f"{att['no_delivery_today_count']} active farmer(s) have no delivery logged today",
                    "app/pages/collections.py",
                    "Log intake",
                )
            )
        if att["open_cycle"] is not None and att["open_cycle_days_left"] is not None:
            days_left = int(att["open_cycle_days_left"])
            if days_left < 0:
                attention_rows.append(
                    (
                        "OVERDUE",
                        f"Open cycle '{att['open_cycle']['cycle_name']}' ended {abs(days_left)} day(s) ago",
                        "app/pages/payment_cycles.py",
                        "Review cycle",
                    )
                )
            else:
                attention_rows.append(
                    (
                        "OPEN",
                        f"Open cycle '{att['open_cycle']['cycle_name']}': {days_left} day(s) left",
                        "app/pages/payment_cycles.py",
                        "View cycle",
                    )
                )
        if att["draft_count"] > 0:
            attention_rows.append(
                (
                    "DRAFT",
                    f"{att['draft_count']} DRAFT statement(s) ready to review and finalize",
                    "app/pages/statements.py",
                    "Statements",
                )
            )
        if att["finalized_unpaid_count"] > 0:
            attention_rows.append(
                (
                    "FINALIZED",
                    f"{att['finalized_unpaid_count']} finalized statement(s) with unpaid balance",
                    "app/pages/payments.py",
                    "Record payout",
                )
            )
        if att["large_advance_count"] > 0:
            attention_rows.append(
                (
                    "PARTIALLY_SETTLED",
                    f"{att['large_advance_count']} farmer(s) owe over {format_inr(LARGE_ADVANCE_THRESHOLD)} in advances",
                    "app/pages/advances.py",
                    "Advances",
                )
            )

        if not attention_rows:
            empty_state(
                JUG_EMPTY_SVG,
                "All clear",
                "No pending deliveries, overdue cycles, draft statements, or large advance alerts.",
            )
        else:
            with st.container(border=True):
                for idx, (badge_key, text_msg, target_page, link_label) in enumerate(attention_rows):
                    c_b, c_t, c_l = st.columns([1.1, 2.6, 1.1], vertical_alignment="center")
                    with c_b:
                        status_badge(badge_key)
                    with c_t:
                        st.markdown(f"**{text_msg}**")
                    with c_l:
                        _nav_link(target_page, link_label)
                    if idx < len(attention_rows) - 1:
                        st.divider()

    with col_cyc:
        section("Current Cycle", subtitle="Latest billing window and settlement progress")
        cyc = metrics["cycle_card"]
        if cyc is None:
            empty_state(
                JUG_EMPTY_SVG,
                "No Payment Cycles Yet",
                "Create a payment cycle to group collections into farmer statements.",
                cta=lambda: _nav_link("app/pages/payment_cycles.py", "Create payment cycle"),
            )
        else:
            with st.container(border=True):
                ch_l, ch_r = st.columns([3, 1], vertical_alignment="center")
                with ch_l:
                    st.markdown(f"#### {cyc['cycle_name']}")
                    st.caption(f"{cyc['start_date']} to {cyc['end_date']}")
                with ch_r:
                    status_badge(cyc["status"])

                cm1, cm2 = st.columns(2)
                with cm1:
                    kpi_card("Cycle Milk", f"{cyc['litres']:,.2f} L", hint="Non-voided in cycle dates")
                with cm2:
                    kpi_card(
                        "Advances to Recover",
                        format_inr(cyc["advances_to_recover"]),
                        hint="Active FIFO balance",
                    )

                kpi_card(
                    "Settled vs Net Payable",
                    f"{format_inr(cyc['paid'])} / {format_inr(cyc['net_payable'])}",
                    progress=cyc["paid_progress"],
                    hint=f"{cyc['paid_progress'] * 100:.1f}% disbursed",
                    tone="blue",
                )

    # 3. Two Altair Charts (30-day Supply Stacked Cow vs Buffalo + FAT/SNF Trend)
    section("30-Day Supply & Quality Trends", subtitle="Daily Cow vs Buffalo intake and weighted FAT/SNF")
    stack_df = metrics["daily_stack_df"]
    qual_df = metrics["quality_long_df"]

    if stack_df.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Supply Data in Last 30 Days",
            "Record morning or evening collections to populate supply and quality charts.",
        )
    else:
        ch1, ch2 = st.columns(2, gap="large")
        with ch1:
            with st.container(border=True):
                st.caption("Daily Milk Intake (Cow vs Buffalo)")
                color_scale = alt.Scale(
                    domain=["COW", "BUFFALO"],
                    range=[TOKENS["primary"], "#2A9D8F"],
                )
                supply_chart = (
                    alt.Chart(stack_df)
                    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                    .encode(
                        x=alt.X("collection_date:T", title="Date", axis=alt.Axis(format="%b %d")),
                        y=alt.Y("total_litres:Q", title="Litres", axis=alt.Axis(gridColor="#DCE4EE")),
                        color=alt.Color("milk_type:N", title="Milk Type", scale=color_scale),
                        tooltip=[
                            alt.Tooltip("collection_date:T", title="Date"),
                            alt.Tooltip("milk_type:N", title="Type"),
                            alt.Tooltip("total_litres:Q", title="Litres", format=",.2f"),
                        ],
                    )
                    .properties(height=280)
                    .configure_view(strokeWidth=0)
                )
                st.altair_chart(supply_chart, width="stretch")

        with ch2:
            with st.container(border=True):
                st.caption("Daily Weighted FAT% & SNF%")
                if qual_df.empty:
                    st.info("No FAT/SNF trend points available.")
                else:
                    q_scale = alt.Scale(
                        domain=["FAT %", "SNF %"],
                        range=[TOKENS["primary"], "#2A9D8F"],
                    )
                    qual_chart = (
                        alt.Chart(qual_df)
                        .mark_line(point=True, strokeWidth=2.5)
                        .encode(
                            x=alt.X("collection_date:T", title="Date", axis=alt.Axis(format="%b %d")),
                            y=alt.Y("value:Q", title="Percentage (%)", scale=alt.Scale(zero=False), axis=alt.Axis(gridColor="#DCE4EE")),
                            color=alt.Color("metric:N", title="Metric", scale=q_scale),
                            tooltip=[
                                alt.Tooltip("collection_date:T", title="Date"),
                                alt.Tooltip("metric:N", title="Metric"),
                                alt.Tooltip("value:Q", title="%", format=".2f"),
                            ],
                        )
                        .properties(height=280)
                        .configure_view(strokeWidth=0)
                    )
                    st.altair_chart(qual_chart, width="stretch")

    # 5. Recent 8 Collections
    section(
        "Recent Collections",
        action=lambda: _nav_link("app/pages/collections.py", "View all collections →"),
        subtitle="Last 8 non-voided milk deliveries",
    )
    rec_df = metrics["recent_df"]
    if rec_df.empty:
        empty_state(
            JUG_EMPTY_SVG,
            "No Recent Deliveries",
            "Use '+ Record collection' above to log today's milk intake.",
        )
    else:
        display_rows = []
        for _, r in rec_df.iterrows():
            cdate = r["collection_date"]
            if hasattr(cdate, "date"):
                cdate = cdate.date()
            display_rows.append(
                {
                    "Date": str(cdate),
                    "Shift": str(r["shift"]),
                    "Code": str(r["farmer_code"]),
                    "Farmer": str(r["full_name"]),
                    "Type": str(r["milk_type"]),
                    "Litres": float(r["quantity_litres"]),
                    "FAT %": float(r["fat_percent"]),
                    "SNF %": float(r["snf_percent"]),
                    "Rate": format_inr(r["applied_rate_per_litre"]),
                    "Total": format_inr(r["total_amount"]),
                }
            )
        data_table(
            pd.DataFrame(display_rows),
            formats={"Litres": "%.2f", "FAT %": "%.2f", "SNF %": "%.2f"},
        )


render_dashboard_page()
