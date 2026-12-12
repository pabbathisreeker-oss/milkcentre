"""Read-only data science and analytics layer for the Dairy Milk Ledger."""

from services.analytics.charts import (
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
)
from services.analytics.metrics import (
    analyze_fat_snf_quality,
    analyze_quality_trends,
    build_outstanding_balance_report,
    build_period_report,
    compare_milk_types,
    filter_by_date_range,
    rank_farmer_performance,
    summarize_daily_collections,
    summarize_farmer_collections,
    summarize_monthly_collections,
    summarize_payments_and_advances,
)
from services.analytics.queries import (
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    fetch_statement_outstanding_df,
    validate_date_range,
)

__all__ = [
    "analyze_fat_snf_quality",
    "analyze_quality_trends",
    "build_outstanding_balance_report",
    "build_period_report",
    "compare_milk_types",
    "fetch_advance_summary_df",
    "fetch_collections_df",
    "fetch_payment_statements_df",
    "fetch_statement_outstanding_df",
    "filter_by_date_range",
    "plot_cow_vs_buffalo",
    "plot_daily_collection_trend",
    "plot_fat_snf_distribution",
    "plot_outstanding_balances",
    "plot_quality_trends",
    "plot_top_farmers",
    "rank_farmer_performance",
    "summarize_daily_collections",
    "summarize_farmer_collections",
    "summarize_monthly_collections",
    "summarize_payments_and_advances",
    "validate_date_range",
]
