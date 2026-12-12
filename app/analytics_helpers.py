"""Pure UI KPI, refund-summary, and CSV export helpers for Analytics & Dashboard."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from services.analytics.metrics import (
    analyze_fat_snf_quality,
    analyze_quality_trends,
    compare_milk_types,
    filter_by_date_range,
    summarize_payments_and_advances,
)

IST_ZONE = ZoneInfo("Asia/Kolkata")
LARGE_ADVANCE_THRESHOLD = 5000.0


def get_ist_today_and_shift(now: datetime | None = None) -> tuple[date, str]:
    """Return (today_date, current_shift) in Asia/Kolkata (MORNING < 12:00, else EVENING)."""
    now_ist = now.astimezone(IST_ZONE) if now is not None else datetime.now(IST_ZONE)
    shift = "MORNING" if now_ist.hour < 12 else "EVENING"
    return now_ist.date(), shift


def get_ist_today(now: datetime | None = None) -> date:
    """Return the current business date in Asia/Kolkata."""
    return get_ist_today_and_shift(now)[0]


def compute_stage5_dashboard_metrics(
    *,
    today_ist: date,
    collections_df: pd.DataFrame,
    farmers: list[dict[str, Any]],
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
    cycles: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute all 5 Dashboard sections strictly from real query outputs."""
    yesterday = today_ist - timedelta(days=1)
    active_farmer_ids = {int(f["farmer_id"]) for f in farmers if f.get("is_active")}
    active_count = len(active_farmer_ids)

    today_df = filter_by_date_range(
        collections_df, date_col="collection_date", start_date=today_ist, end_date=today_ist
    )
    yest_df = filter_by_date_range(
        collections_df, date_col="collection_date", start_date=yesterday, end_date=yesterday
    )

    today_litres = round(float(today_df["quantity_litres"].fillna(0).sum()), 2) if not today_df.empty else 0.0
    today_morning = (
        round(float(today_df[today_df["shift"] == "MORNING"]["quantity_litres"].fillna(0).sum()), 2)
        if not today_df.empty
        else 0.0
    )
    today_evening = (
        round(float(today_df[today_df["shift"] == "EVENING"]["quantity_litres"].fillna(0).sum()), 2)
        if not today_df.empty
        else 0.0
    )
    yest_litres = round(float(yest_df["quantity_litres"].fillna(0).sum()), 2) if not yest_df.empty else 0.0

    litres_delta: str | None = None
    if yest_litres > 0:
        diff = today_litres - yest_litres
        pct = (diff / yest_litres) * 100.0
        sign = "+" if diff >= 0 else ""
        litres_delta = f"{sign}{diff:,.2f} L ({sign}{pct:.1f}%) vs yesterday"

    delivered_today_ids = (
        {int(fid) for fid in today_df["farmer_id"].dropna().unique()}
        if not today_df.empty
        else set()
    )
    delivered_active_today = len(delivered_today_ids & active_farmer_ids)
    delivery_progress = (delivered_active_today / active_count) if active_count > 0 else 0.0

    today_qual = analyze_fat_snf_quality(today_df)["overall"]
    base_qual = analyze_fat_snf_quality(collections_df)["overall"]
    today_fat = today_qual["weighted_avg_fat"]
    today_snf = today_qual["weighted_avg_snf"]
    base_fat = base_qual["weighted_avg_fat"]
    base_snf = base_qual["weighted_avg_snf"]

    quality_delta: str | None = None
    if today_fat is not None and base_fat is not None and today_snf is not None and base_snf is not None:
        dfat = today_fat - base_fat
        dsnf = today_snf - base_snf
        quality_delta = f"FAT {dfat:+.2f}% · SNF {dsnf:+.2f}% vs 30d avg"

    pa_summary = summarize_payments_and_advances(statements_df, advances_df)
    unpaid_balance = pa_summary["payments"]["remaining_payable"]
    total_paid = pa_summary["payments"]["total_paid"]

    # Section 2: Needs attention
    no_delivery_today_count = max(0, active_count - delivered_active_today)
    open_cycles = [c for c in cycles if c.get("status") == "OPEN"]
    open_cycle_sorted = sorted(open_cycles, key=lambda c: c.get("end_date") or today_ist)
    current_open_cycle = open_cycle_sorted[0] if open_cycle_sorted else None
    open_cycle_days_left: int | None = None
    if current_open_cycle and current_open_cycle.get("end_date"):
        open_cycle_days_left = (current_open_cycle["end_date"] - today_ist).days

    draft_count = 0
    finalized_unpaid_count = 0
    if not statements_df.empty:
        draft_count = int((statements_df["payment_status"] == "DRAFT").sum())
        finalized_unpaid_count = int(
            (
                statements_df["payment_status"].isin(["FINALIZED", "PARTIALLY_PAID"])
                & (statements_df["remaining_payable"].fillna(0) > 0)
            ).sum()
        )

    large_advance_count = 0
    if not advances_df.empty:
        by_farmer_adv = (
            advances_df[advances_df["advance_status"] != "CANCELLED"]
            .groupby("farmer_id")["outstanding_amount"]
            .sum()
        )
        large_advance_count = int((by_farmer_adv > LARGE_ADVANCE_THRESHOLD).sum())

    # Section 3: Chart DataFrames
    if collections_df.empty:
        daily_stack_df = pd.DataFrame(columns=["collection_date", "milk_type", "total_litres"])
        quality_long_df = pd.DataFrame(columns=["period", "metric", "value"])
    else:
        work = collections_df.copy()
        work["collection_date"] = pd.to_datetime(work["collection_date"]).dt.date
        daily_stack_df = (
            work.groupby(["collection_date", "milk_type"], as_index=False)["quantity_litres"]
            .sum()
            .rename(columns={"quantity_litres": "total_litres"})
        )
        daily_stack_df["total_litres"] = daily_stack_df["total_litres"].round(2)

        qt = analyze_quality_trends(collections_df, freq="D")
        if qt.empty:
            quality_long_df = pd.DataFrame(columns=["collection_date", "metric", "value"])
        else:
            q_fat = qt[["collection_date", "avg_fat"]].rename(columns={"avg_fat": "value"})
            q_fat["metric"] = "FAT %"
            q_snf = qt[["collection_date", "avg_snf"]].rename(columns={"avg_snf": "value"})
            q_snf["metric"] = "SNF %"
            quality_long_df = pd.concat([q_fat, q_snf], ignore_index=True).dropna(subset=["value"])

    # Section 4: Current Cycle Card
    target_cycle = current_open_cycle
    if target_cycle is None and cycles:
        target_cycle = sorted(cycles, key=lambda c: c.get("start_date") or date.min, reverse=True)[0]

    cycle_card: dict[str, Any] | None = None
    if target_cycle is not None:
        cid = int(target_cycle["cycle_id"])
        c_stmts = (
            statements_df[statements_df["cycle_id"] == cid]
            if not statements_df.empty
            else pd.DataFrame()
        )
        c_payable = round(float(c_stmts["net_payable_amount"].fillna(0).sum()), 2) if not c_stmts.empty else 0.0
        c_paid = round(float(c_stmts["total_paid"].fillna(0).sum()), 2) if not c_stmts.empty else 0.0
        c_colls = filter_by_date_range(
            collections_df,
            date_col="collection_date",
            start_date=target_cycle.get("start_date"),
            end_date=target_cycle.get("end_date"),
        )
        c_litres = round(float(c_colls["quantity_litres"].fillna(0).sum()), 2) if not c_colls.empty else 0.0
        cycle_card = {
            "cycle_id": cid,
            "cycle_name": target_cycle["cycle_name"],
            "start_date": target_cycle["start_date"],
            "end_date": target_cycle["end_date"],
            "status": target_cycle["status"],
            "litres": c_litres,
            "net_payable": c_payable,
            "paid": c_paid,
            "paid_progress": (c_paid / c_payable) if c_payable > 0 else 0.0,
            "advances_to_recover": pa_summary["advances"]["outstanding_amount"],
        }

    # Section 5: Recent 8 Collections
    if collections_df.empty:
        recent_df = pd.DataFrame()
    else:
        sort_cols = [c for c in ("collection_date", "collected_at", "collection_id") if c in collections_df.columns]
        recent_df = (
            collections_df.sort_values(sort_cols, ascending=[False] * len(sort_cols))
            .head(8)
            .reset_index(drop=True)
        )

    return {
        "today_litres": today_litres,
        "today_morning": today_morning,
        "today_evening": today_evening,
        "litres_delta": litres_delta,
        "delivered_today_count": len(delivered_today_ids),
        "delivered_active_today": delivered_active_today,
        "active_farmers": active_count,
        "delivery_progress": delivery_progress,
        "today_fat": today_fat,
        "today_snf": today_snf,
        "quality_delta": quality_delta,
        "unpaid_balance": unpaid_balance,
        "total_paid": total_paid,
        "attention": {
            "no_delivery_today_count": no_delivery_today_count,
            "open_cycle": current_open_cycle,
            "open_cycle_days_left": open_cycle_days_left,
            "draft_count": draft_count,
            "finalized_unpaid_count": finalized_unpaid_count,
            "large_advance_count": large_advance_count,
        },
        "daily_stack_df": daily_stack_df,
        "quality_long_df": quality_long_df,
        "cycle_card": cycle_card,
        "recent_df": recent_df,
    }


def compute_dashboard_kpis(
    collections_df: pd.DataFrame,
    farmers: list[dict[str, Any]],
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
    *,
    today: date | None = None,
) -> dict[str, Any]:
    """Compute live dashboard KPIs using existing analytics helpers."""
    ref_today = today or date.today()

    total_milk_litres = (
        round(float(collections_df["quantity_litres"].fillna(0).sum()), 2)
        if not collections_df.empty
        else 0.0
    )

    todays_df = filter_by_date_range(
        collections_df,
        date_col="collection_date",
        start_date=ref_today,
        end_date=ref_today,
    )
    todays_milk_litres = (
        round(float(todays_df["quantity_litres"].fillna(0).sum()), 2)
        if not todays_df.empty
        else 0.0
    )

    comp_df = compare_milk_types(collections_df)
    cow_litres = 0.0
    buffalo_litres = 0.0
    if not comp_df.empty:
        for _, row in comp_df.iterrows():
            if row["milk_type"] == "COW":
                cow_litres = float(row["total_litres"])
            elif row["milk_type"] == "BUFFALO":
                buffalo_litres = float(row["total_litres"])

    pa = summarize_payments_and_advances(statements_df, advances_df)
    active_farmers = sum(1 for f in farmers if f.get("is_active"))

    return {
        "total_milk_litres": total_milk_litres,
        "todays_milk_litres": todays_milk_litres,
        "active_farmer_count": active_farmers,
        "total_farmer_count": len(farmers),
        "cow_milk_litres": cow_litres,
        "buffalo_milk_litres": buffalo_litres,
        "total_payable_amount": pa["payments"]["net_payable_amount"],
        "total_outstanding_amount": pa["payments"]["remaining_payable"],
        "outstanding_advances": pa["advances"]["outstanding_amount"],
    }


def summarize_refund_overview(refunds: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize v_refund_state records by refund_state."""
    if not refunds:
        return {"total_count": 0, "by_state": {}}

    by_state: dict[str, dict[str, Any]] = {}
    for row in refunds:
        state = str(row.get("refund_state") or "UNKNOWN")
        amt = Decimal(str(row.get("excess_recovered_amount") or 0))
        bucket = by_state.setdefault(state, {"count": 0, "amount": Decimal("0.00")})
        bucket["count"] += 1
        bucket["amount"] += amt

    return {
        "total_count": len(refunds),
        "by_state": {
            k: {"count": v["count"], "amount": float(v["amount"])}
            for k, v in by_state.items()
        },
    }


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes for Streamlit download buttons."""
    return df.to_csv(index=False).encode("utf-8")
