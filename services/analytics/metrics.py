"""Pandas and NumPy aggregation helpers for milk quality and payment analytics."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from services.analytics.queries import validate_date_range


def _weighted_avg(values: pd.Series, weights: pd.Series) -> float | None:
    """Compute a NaN-safe weighted average using NumPy."""
    mask = values.notna() & weights.notna() & (weights > 0)
    if not mask.any():
        return None
    v = values[mask].to_numpy(dtype=float)
    w = weights[mask].to_numpy(dtype=float)
    total_w = float(np.sum(w))
    if total_w <= 0:
        return None
    return round(float(np.average(v, weights=w)), 2)


def _aggregate_collection_group(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for keys, grp in df.groupby(group_cols, sort=True, dropna=False):
        key_tuple = keys if isinstance(keys, tuple) else (keys,)
        row = dict(zip(group_cols, key_tuple))
        total_litres = float(grp["quantity_litres"].fillna(0).sum())
        total_amount = float(grp["total_amount"].fillna(0).sum())
        row.update(
            {
                "delivery_count": int(len(grp)),
                "total_litres": round(total_litres, 2),
                "total_amount": round(total_amount, 2),
                "avg_fat": _weighted_avg(grp["fat_percent"], grp["quantity_litres"]),
                "avg_snf": _weighted_avg(grp["snf_percent"], grp["quantity_litres"]),
                "avg_rate": round(total_amount / total_litres, 2) if total_litres > 0 else None,
            }
        )
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_daily_collections(collections_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize daily milk volume, payout amount, and weighted FAT/SNF."""
    cols = [
        "collection_date",
        "delivery_count",
        "total_litres",
        "total_amount",
        "avg_fat",
        "avg_snf",
        "avg_rate",
    ]
    if collections_df.empty:
        return pd.DataFrame(columns=cols)

    work = collections_df.copy()
    work["collection_date"] = pd.to_datetime(work["collection_date"]).dt.date
    return _aggregate_collection_group(work, ["collection_date"])[cols]


def summarize_monthly_collections(collections_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize monthly milk volume, payout amount, and weighted FAT/SNF."""
    cols = [
        "year_month",
        "delivery_count",
        "total_litres",
        "total_amount",
        "avg_fat",
        "avg_snf",
        "avg_rate",
    ]
    if collections_df.empty:
        return pd.DataFrame(columns=cols)

    work = collections_df.copy()
    work["year_month"] = pd.to_datetime(work["collection_date"]).dt.to_period("M").astype(str)
    return _aggregate_collection_group(work, ["year_month"])[cols]


def compare_milk_types(collections_df: pd.DataFrame) -> pd.DataFrame:
    """Compare COW vs. BUFFALO collection volume, revenue, and quality."""
    cols = [
        "milk_type",
        "delivery_count",
        "total_litres",
        "litres_share_pct",
        "total_amount",
        "amount_share_pct",
        "avg_fat",
        "avg_snf",
        "avg_rate",
    ]
    if collections_df.empty:
        return pd.DataFrame(columns=cols)

    summary = _aggregate_collection_group(collections_df, ["milk_type"])
    grand_litres = float(summary["total_litres"].sum())
    grand_amount = float(summary["total_amount"].sum())
    summary["litres_share_pct"] = (
        np.round((summary["total_litres"] / grand_litres) * 100.0, 2)
        if grand_litres > 0
        else 0.0
    )
    summary["amount_share_pct"] = (
        np.round((summary["total_amount"] / grand_amount) * 100.0, 2)
        if grand_amount > 0
        else 0.0
    )
    return summary[cols]


def analyze_fat_snf_quality(collections_df: pd.DataFrame) -> dict[str, Any]:
    """Compute overall and milk-type-wise FAT% and SNF% statistics using NumPy."""
    if collections_df.empty:
        return {
            "sample_count": 0,
            "overall": {
                "weighted_avg_fat": None,
                "weighted_avg_snf": None,
                "mean_fat": None,
                "std_fat": None,
                "min_fat": None,
                "max_fat": None,
                "mean_snf": None,
                "std_snf": None,
                "min_snf": None,
                "max_snf": None,
            },
            "by_milk_type": {},
        }

    def _stats(sub: pd.DataFrame) -> dict[str, float | None]:
        fat = sub["fat_percent"].dropna().to_numpy(dtype=float)
        snf = sub["snf_percent"].dropna().to_numpy(dtype=float)
        return {
            "weighted_avg_fat": _weighted_avg(sub["fat_percent"], sub["quantity_litres"]),
            "weighted_avg_snf": _weighted_avg(sub["snf_percent"], sub["quantity_litres"]),
            "mean_fat": round(float(np.mean(fat)), 2) if fat.size else None,
            "std_fat": round(float(np.std(fat)), 2) if fat.size else None,
            "min_fat": round(float(np.min(fat)), 2) if fat.size else None,
            "max_fat": round(float(np.max(fat)), 2) if fat.size else None,
            "mean_snf": round(float(np.mean(snf)), 2) if snf.size else None,
            "std_snf": round(float(np.std(snf)), 2) if snf.size else None,
            "min_snf": round(float(np.min(snf)), 2) if snf.size else None,
            "max_snf": round(float(np.max(snf)), 2) if snf.size else None,
        }

    by_type = {
        str(mtype): _stats(grp)
        for mtype, grp in collections_df.groupby("milk_type", sort=True)
    }
    return {
        "sample_count": int(len(collections_df)),
        "overall": _stats(collections_df),
        "by_milk_type": by_type,
    }


def summarize_farmer_collections(collections_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize total litres, payouts, and average quality per farmer."""
    cols = [
        "farmer_id",
        "farmer_code",
        "full_name",
        "village",
        "delivery_count",
        "total_litres",
        "total_amount",
        "avg_fat",
        "avg_snf",
        "avg_rate",
        "last_collection_date",
    ]
    if collections_df.empty:
        return pd.DataFrame(columns=cols)

    summary = _aggregate_collection_group(
        collections_df, ["farmer_id", "farmer_code", "full_name", "village"]
    )
    last_dates = (
        collections_df.groupby("farmer_id")["collection_date"]
        .max()
        .dt.date
        .rename("last_collection_date")
    )
    summary = summary.merge(last_dates, on="farmer_id", how="left")
    return summary.sort_values("total_litres", ascending=False)[cols].reset_index(drop=True)


def summarize_payments_and_advances(
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
) -> dict[str, Any]:
    """Summarize payment statements and derived advance balances."""
    if statements_df.empty:
        stmt_summary: dict[str, Any] = {
            "total_statements": 0,
            "gross_milk_amount": 0.0,
            "advance_refund_credits": 0.0,
            "total_deductions": 0.0,
            "net_payable_amount": 0.0,
            "total_paid": 0.0,
            "remaining_payable": 0.0,
            "by_status": {},
        }
    else:
        stmt_summary = {
            "total_statements": int(len(statements_df)),
            "gross_milk_amount": round(float(statements_df["gross_milk_amount"].fillna(0).sum()), 2),
            "advance_refund_credits": round(float(statements_df["advance_refund_credits"].fillna(0).sum()), 2),
            "total_deductions": round(float(statements_df["total_deductions"].fillna(0).sum()), 2),
            "net_payable_amount": round(float(statements_df["net_payable_amount"].fillna(0).sum()), 2),
            "total_paid": round(float(statements_df["total_paid"].fillna(0).sum()), 2),
            "remaining_payable": round(float(statements_df["remaining_payable"].fillna(0).sum()), 2),
            "by_status": {
                str(k): int(v)
                for k, v in statements_df["payment_status"].value_counts().items()
            },
        }

    if advances_df.empty:
        adv_summary: dict[str, Any] = {
            "total_advances": 0,
            "principal_amount": 0.0,
            "effective_principal": 0.0,
            "finalized_deductions": 0.0,
            "outstanding_amount": 0.0,
            "by_status": {},
        }
    else:
        adv_summary = {
            "total_advances": int(len(advances_df)),
            "principal_amount": round(float(advances_df["principal_amount"].fillna(0).sum()), 2),
            "effective_principal": round(float(advances_df["effective_principal"].fillna(0).sum()), 2),
            "finalized_deductions": round(float(advances_df["finalized_deductions"].fillna(0).sum()), 2),
            "outstanding_amount": round(float(advances_df["outstanding_amount"].fillna(0).sum()), 2),
            "by_status": {
                str(k): int(v)
                for k, v in advances_df["advance_status"].value_counts().items()
            },
        }

    return {"payments": stmt_summary, "advances": adv_summary}


def filter_by_date_range(
    df: pd.DataFrame,
    *,
    date_col: str = "collection_date",
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Filter a DataFrame inclusively by date range, validating start_date <= end_date."""
    validate_date_range(start_date, end_date)
    if df.empty or (start_date is None and end_date is None):
        return df.copy()
    if date_col not in df.columns:
        raise ValueError(f"Column '{date_col}' not found in DataFrame.")

    series = pd.to_datetime(df[date_col]).dt.date
    mask = pd.Series(True, index=df.index)
    if start_date is not None:
        mask &= series >= start_date
    if end_date is not None:
        mask &= series <= end_date
    return df.loc[mask].copy().reset_index(drop=True)


def rank_farmer_performance(
    collections_df: pd.DataFrame,
    *,
    metric: str = "total_litres",
    top_n: int | None = None,
) -> pd.DataFrame:
    """Rank farmers by a chosen collection metric with volume and payout share percentages."""
    allowed_metrics = ("total_litres", "total_amount", "avg_fat", "avg_snf", "delivery_count")
    if metric not in allowed_metrics:
        raise ValueError(f"Invalid ranking metric '{metric}'. Allowed: {allowed_metrics}")

    cols = [
        "rank",
        "farmer_id",
        "farmer_code",
        "full_name",
        "village",
        "delivery_count",
        "total_litres",
        "litres_share_pct",
        "total_amount",
        "amount_share_pct",
        "avg_fat",
        "avg_snf",
        "avg_rate",
        "last_collection_date",
    ]
    base = summarize_farmer_collections(collections_df)
    if base.empty:
        return pd.DataFrame(columns=cols)

    grand_litres = float(base["total_litres"].sum())
    grand_amount = float(base["total_amount"].sum())
    base["litres_share_pct"] = (
        np.round((base["total_litres"] / grand_litres) * 100.0, 2)
        if grand_litres > 0
        else 0.0
    )
    base["amount_share_pct"] = (
        np.round((base["total_amount"] / grand_amount) * 100.0, 2)
        if grand_amount > 0
        else 0.0
    )

    ranked = base.sort_values(
        by=[metric, "total_litres", "farmer_code"],
        ascending=[False, False, True],
        na_position="last",
    ).reset_index(drop=True)
    ranked["rank"] = np.arange(1, len(ranked) + 1)

    if top_n is not None:
        if top_n <= 0:
            raise ValueError("top_n must be a positive integer.")
        ranked = ranked.head(top_n).reset_index(drop=True)

    return ranked[cols]


def analyze_quality_trends(
    collections_df: pd.DataFrame,
    *,
    freq: str = "D",
) -> pd.DataFrame:
    """Analyze quantity-weighted FAT% and SNF% trends daily ('D') or monthly ('M')."""
    if freq not in ("D", "M"):
        raise ValueError("freq must be 'D' (daily) or 'M' (monthly).")

    period_col = "collection_date" if freq == "D" else "year_month"
    cols = [
        period_col,
        "delivery_count",
        "total_litres",
        "avg_fat",
        "avg_snf",
        "fat_change",
        "snf_change",
    ]
    if collections_df.empty:
        return pd.DataFrame(columns=cols)

    summary = (
        summarize_daily_collections(collections_df)
        if freq == "D"
        else summarize_monthly_collections(collections_df)
    )
    if summary.empty:
        return pd.DataFrame(columns=cols)

    summary = summary.sort_values(period_col, ascending=True).reset_index(drop=True)
    summary["fat_change"] = summary["avg_fat"].diff().round(2)
    summary["snf_change"] = summary["avg_snf"].diff().round(2)
    return summary[cols]


def build_outstanding_balance_report(
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build a farmer-wise report of unpaid statement balances and outstanding advances."""
    cols = [
        "farmer_id",
        "farmer_code",
        "full_name",
        "village",
        "statement_count",
        "net_payable_amount",
        "total_paid",
        "remaining_payable",
        "advance_count",
        "advance_outstanding",
        "net_position",
    ]
    if statements_df.empty and advances_df.empty:
        return pd.DataFrame(columns=cols)

    if not statements_df.empty:
        stmt_grp = (
            statements_df.groupby(
                ["farmer_id", "farmer_code", "full_name", "village"],
                as_index=False,
            )
            .agg(
                statement_count=("statement_id", "count"),
                net_payable_amount=("net_payable_amount", "sum"),
                total_paid=("total_paid", "sum"),
                remaining_payable=("remaining_payable", "sum"),
            )
        )
    else:
        stmt_grp = pd.DataFrame(
            columns=[
                "farmer_id",
                "farmer_code",
                "full_name",
                "village",
                "statement_count",
                "net_payable_amount",
                "total_paid",
                "remaining_payable",
            ]
        )

    if not advances_df.empty:
        adv_grp = (
            advances_df.groupby(
                ["farmer_id", "farmer_code", "full_name", "village"],
                as_index=False,
            )
            .agg(
                advance_count=("advance_id", "count"),
                advance_outstanding=("outstanding_amount", "sum"),
            )
        )
    else:
        adv_grp = pd.DataFrame(
            columns=[
                "farmer_id",
                "farmer_code",
                "full_name",
                "village",
                "advance_count",
                "advance_outstanding",
            ]
        )

    merged = pd.merge(
        stmt_grp,
        adv_grp,
        on=["farmer_id", "farmer_code", "full_name", "village"],
        how="outer",
    )

    for int_col in ("statement_count", "advance_count"):
        merged[int_col] = merged[int_col].fillna(0).astype(int)
    for num_col in (
        "net_payable_amount",
        "total_paid",
        "remaining_payable",
        "advance_outstanding",
    ):
        merged[num_col] = merged[num_col].fillna(0.0).round(2)

    merged["net_position"] = (
        merged["remaining_payable"] - merged["advance_outstanding"]
    ).round(2)

    return merged.sort_values(
        by=["remaining_payable", "advance_outstanding", "farmer_code"],
        ascending=[False, False, True],
    )[cols].reset_index(drop=True)


def build_period_report(
    collections_df: pd.DataFrame,
    statements_df: pd.DataFrame,
    advances_df: pd.DataFrame,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Assemble a complete read-only analytics report for an optional date range."""
    filtered_collections = filter_by_date_range(
        collections_df,
        date_col="collection_date",
        start_date=start_date,
        end_date=end_date,
    )
    return {
        "start_date": start_date,
        "end_date": end_date,
        "daily_summary": summarize_daily_collections(filtered_collections),
        "milk_type_comparison": compare_milk_types(filtered_collections),
        "quality_summary": analyze_fat_snf_quality(filtered_collections),
        "quality_trends": analyze_quality_trends(filtered_collections, freq="D"),
        "farmer_rankings": rank_farmer_performance(filtered_collections),
        "payments_and_advances": summarize_payments_and_advances(
            statements_df, advances_df
        ),
        "outstanding_balances": build_outstanding_balance_report(
            statements_df, advances_df
        ),
    }
