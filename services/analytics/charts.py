"""Matplotlib and Seaborn chart builders for milk quality and supply analytics."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib.figure import Figure

sns.set_theme(style="whitegrid")


def _empty_figure(title: str, message: str = "No data available.") -> Figure:
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=11, color="#555555")
    ax.set_title(title)
    ax.set_axis_off()
    fig.tight_layout()
    return fig


def plot_daily_collection_trend(daily_df: pd.DataFrame) -> Figure:
    """Plot daily milk collection volume (litres) over time."""
    if daily_df.empty:
        return _empty_figure("Daily Milk Collection Trend")

    fig, ax = plt.subplots(figsize=(8, 4))
    sns.lineplot(
        data=daily_df,
        x="collection_date",
        y="total_litres",
        marker="o",
        ax=ax,
    )
    ax.set_title("Daily Milk Collection Volume (Litres)")
    ax.set_xlabel("Collection Date")
    ax.set_ylabel("Total Litres")
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


def plot_cow_vs_buffalo(comparison_df: pd.DataFrame) -> Figure:
    """Plot Cow vs. Buffalo total litres comparison."""
    if comparison_df.empty:
        return _empty_figure("Cow vs. Buffalo Collection Comparison")

    fig, ax = plt.subplots(figsize=(6, 4))
    sns.barplot(
        data=comparison_df,
        x="milk_type",
        y="total_litres",
        hue="milk_type",
        legend=False,
        ax=ax,
    )
    ax.set_title("Cow vs. Buffalo Collection Volume")
    ax.set_xlabel("Milk Type")
    ax.set_ylabel("Total Litres")
    fig.tight_layout()
    return fig


def plot_fat_snf_distribution(collections_df: pd.DataFrame) -> Figure:
    """Plot FAT% vs. SNF% scatter grouped by milk type."""
    if collections_df.empty:
        return _empty_figure("FAT% vs. SNF% Quality Distribution")

    fig, ax = plt.subplots(figsize=(7, 4))
    sns.scatterplot(
        data=collections_df,
        x="fat_percent",
        y="snf_percent",
        hue="milk_type",
        alpha=0.8,
        ax=ax,
    )
    ax.set_title("Milk Quality: FAT% vs. SNF%")
    ax.set_xlabel("FAT (%)")
    ax.set_ylabel("SNF (%)")
    fig.tight_layout()
    return fig


def plot_top_farmers(farmer_df: pd.DataFrame, *, top_n: int = 10) -> Figure:
    """Plot top N farmers by total milk litres."""
    if farmer_df.empty:
        return _empty_figure("Top Farmers by Milk Volume")

    top_df = farmer_df.head(max(1, top_n))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    sns.barplot(
        data=top_df,
        y="full_name",
        x="total_litres",
        hue="full_name",
        legend=False,
        ax=ax,
    )
    ax.set_title(f"Top {len(top_df)} Farmers by Milk Volume")
    ax.set_xlabel("Total Litres")
    ax.set_ylabel("Farmer")
    fig.tight_layout()
    return fig


def plot_quality_trends(trend_df: pd.DataFrame) -> Figure:
    """Plot weighted FAT% and SNF% trends over time."""
    if trend_df.empty:
        return _empty_figure("Milk Quality Trends (FAT% & SNF%)")

    x_col = "collection_date" if "collection_date" in trend_df.columns else "year_month"
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.lineplot(
        data=trend_df,
        x=x_col,
        y="avg_fat",
        marker="o",
        label="Avg FAT (%)",
        ax=ax,
    )
    sns.lineplot(
        data=trend_df,
        x=x_col,
        y="avg_snf",
        marker="s",
        label="Avg SNF (%)",
        ax=ax,
    )
    ax.set_title("Milk Quality Trends (Quantity-Weighted FAT% & SNF%)")
    ax.set_xlabel("Period")
    ax.set_ylabel("Percentage (%)")
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


def plot_outstanding_balances(report_df: pd.DataFrame, *, top_n: int = 10) -> Figure:
    """Plot farmer-wise unpaid statement balances vs. outstanding advances."""
    if report_df.empty:
        return _empty_figure("Outstanding Statement & Advance Balances")

    top_df = report_df.head(max(1, top_n))
    melted = top_df.melt(
        id_vars=["full_name"],
        value_vars=["remaining_payable", "advance_outstanding"],
        var_name="balance_type",
        value_name="amount",
    )
    melted["balance_type"] = melted["balance_type"].map(
        {
            "remaining_payable": "Unpaid Statement",
            "advance_outstanding": "Outstanding Advance",
        }
    )
    fig, ax = plt.subplots(figsize=(8, 4.5))
    sns.barplot(
        data=melted,
        y="full_name",
        x="amount",
        hue="balance_type",
        ax=ax,
    )
    ax.set_title("Farmer Outstanding Balances (INR)")
    ax.set_xlabel("Amount (INR)")
    ax.set_ylabel("Farmer")
    fig.tight_layout()
    return fig
