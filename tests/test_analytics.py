"""Offline unit tests for services.analytics (no PostgreSQL required)."""

from __future__ import annotations

import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.figure import Figure

from services.analytics import (
    analyze_fat_snf_quality,
    analyze_quality_trends,
    build_outstanding_balance_report,
    build_period_report,
    compare_milk_types,
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    fetch_statement_outstanding_df,
    filter_by_date_range,
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
    rank_farmer_performance,
    summarize_daily_collections,
    summarize_farmer_collections,
    summarize_monthly_collections,
    summarize_payments_and_advances,
    validate_date_range,
)
from services.base import ServiceResult


def _sample_collections_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "collection_id": 1,
                "farmer_id": 10,
                "farmer_code": "F000010",
                "full_name": "Ramesh",
                "village": "Anand",
                "collection_date": pd.Timestamp("2026-11-01"),
                "shift": "MORNING",
                "milk_type": "COW",
                "quantity_litres": 10.0,
                "fat_percent": 4.0,
                "snf_percent": 8.5,
                "applied_rate_per_litre": 38.0,
                "total_amount": 380.0,
            },
            {
                "collection_id": 2,
                "farmer_id": 10,
                "farmer_code": "F000010",
                "full_name": "Ramesh",
                "village": "Anand",
                "collection_date": pd.Timestamp("2026-11-01"),
                "shift": "EVENING",
                "milk_type": "BUFFALO",
                "quantity_litres": 20.0,
                "fat_percent": 7.0,
                "snf_percent": 9.1,
                "applied_rate_per_litre": 64.0,
                "total_amount": 1280.0,
            },
            {
                "collection_id": 3,
                "farmer_id": 11,
                "farmer_code": "F000011",
                "full_name": "Sita",
                "village": "Bori",
                "collection_date": pd.Timestamp("2026-12-02"),
                "shift": "MORNING",
                "milk_type": "COW",
                "quantity_litres": 10.0,
                "fat_percent": 4.5,
                "snf_percent": 8.7,
                "applied_rate_per_litre": 40.0,
                "total_amount": 400.0,
            },
        ]
    )


class TestAnalyticsQueriesOffline(unittest.TestCase):
    """Verify query wrappers use parameterized fetch_all and convert numeric types."""

    @patch("services.analytics.queries.fetch_all")
    def test_fetch_collections_df_parses_numeric_and_dates(self, mock_fetch: MagicMock) -> None:
        mock_fetch.return_value = ServiceResult(
            ok=True,
            data=[
                {
                    "collection_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F000001",
                    "full_name": "Ram",
                    "village": "Anand",
                    "payment_statement_id": None,
                    "collection_date": date(2026, 12, 1),
                    "collected_at": "2026-12-01T07:00:00+05:30",
                    "shift": "MORNING",
                    "milk_type": "COW",
                    "quantity_litres": "10.50",
                    "fat_percent": "4.20",
                    "snf_percent": "8.50",
                    "applied_rate_per_litre": "38.50",
                    "total_amount": "404.25",
                }
            ],
        )
        df = fetch_collections_df(start_date=date(2026, 12, 1))
        self.assertEqual(len(df), 1)
        self.assertAlmostEqual(float(df["total_amount"].iloc[0]), 404.25)

    @patch("services.analytics.queries.fetch_all")
    def test_fetch_statements_and_advances_handle_empty(self, mock_fetch: MagicMock) -> None:
        mock_fetch.return_value = ServiceResult(ok=True, data=[])
        self.assertTrue(fetch_payment_statements_df().empty)
        self.assertTrue(fetch_advance_summary_df().empty)
        self.assertTrue(fetch_statement_outstanding_df(only_outstanding=True).empty)

    def test_fetch_collections_rejects_invalid_date_range(self) -> None:
        with self.assertRaises(ValueError):
            fetch_collections_df(
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 1),
            )

    @patch("services.analytics.queries.fetch_all")
    def test_fetch_statement_outstanding_df_filters_unpaid(self, mock_fetch: MagicMock) -> None:
        mock_fetch.return_value = ServiceResult(
            ok=True,
            data=[
                {
                    "statement_id": 1,
                    "cycle_id": 1,
                    "cycle_name": "C1",
                    "start_date": date(2026, 11, 1),
                    "end_date": date(2026, 11, 10),
                    "cycle_status": "CLOSED",
                    "farmer_id": 10,
                    "farmer_code": "F000010",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "total_milk_litres": "20.00",
                    "gross_milk_amount": "800.00",
                    "advance_refund_credits": "0.00",
                    "total_deductions": "0.00",
                    "net_payable_amount": "800.00",
                    "total_paid": "800.00",
                    "remaining_payable": "0.00",
                    "payment_status": "PAID",
                    "generated_at": "2026-11-11",
                    "finalized_at": "2026-11-11",
                },
                {
                    "statement_id": 2,
                    "cycle_id": 1,
                    "cycle_name": "C1",
                    "start_date": date(2026, 11, 1),
                    "end_date": date(2026, 11, 10),
                    "cycle_status": "CLOSED",
                    "farmer_id": 11,
                    "farmer_code": "F000011",
                    "full_name": "Sita",
                    "village": "Bori",
                    "total_milk_litres": "10.00",
                    "gross_milk_amount": "400.00",
                    "advance_refund_credits": "0.00",
                    "total_deductions": "0.00",
                    "net_payable_amount": "400.00",
                    "total_paid": "150.00",
                    "remaining_payable": "250.00",
                    "payment_status": "PARTIALLY_PAID",
                    "generated_at": "2026-11-11",
                    "finalized_at": "2026-11-11",
                },
            ],
        )
        unpaid = fetch_statement_outstanding_df(only_outstanding=True)
        self.assertEqual(len(unpaid), 1)
        self.assertEqual(int(unpaid.iloc[0]["farmer_id"]), 11)


class TestAnalyticsMetricsAndCharts(unittest.TestCase):
    """Verify Pandas/NumPy aggregations, empty handling, and Matplotlib figures."""

    def test_daily_and_monthly_summaries(self) -> None:
        df = _sample_collections_df()
        daily = summarize_daily_collections(df)
        self.assertEqual(len(daily), 2)
        self.assertEqual(float(daily.iloc[0]["total_litres"]), 30.0)
        # Weighted avg FAT on day 1: (10*4.0 + 20*7.0) / 30 = 6.0
        self.assertEqual(float(daily.iloc[0]["avg_fat"]), 6.0)

        monthly = summarize_monthly_collections(df)
        self.assertEqual(list(monthly["year_month"]), ["2026-11", "2026-12"])

    def test_compare_milk_types_and_quality_stats(self) -> None:
        df = _sample_collections_df()
        comp = compare_milk_types(df)
        self.assertEqual(set(comp["milk_type"]), {"COW", "BUFFALO"})
        self.assertAlmostEqual(float(comp["litres_share_pct"].sum()), 100.0, places=1)

        qual = analyze_fat_snf_quality(df)
        self.assertEqual(qual["sample_count"], 3)
        self.assertEqual(qual["overall"]["min_fat"], 4.0)
        self.assertEqual(qual["overall"]["max_fat"], 7.0)
        self.assertIn("COW", qual["by_milk_type"])
        self.assertIn("BUFFALO", qual["by_milk_type"])

    def test_farmer_summary_and_payments_advances(self) -> None:
        df = _sample_collections_df()
        farmers_df = summarize_farmer_collections(df)
        self.assertEqual(int(farmers_df.iloc[0]["farmer_id"]), 10)
        self.assertEqual(float(farmers_df.iloc[0]["total_litres"]), 30.0)

        stmts = pd.DataFrame(
            [
                {
                    "gross_milk_amount": 1000.0,
                    "advance_refund_credits": 100.0,
                    "total_deductions": 300.0,
                    "net_payable_amount": 800.0,
                    "total_paid": 500.0,
                    "remaining_payable": 300.0,
                    "payment_status": "PARTIALLY_PAID",
                }
            ]
        )
        advs = pd.DataFrame(
            [
                {
                    "principal_amount": 1000.0,
                    "effective_principal": 1000.0,
                    "finalized_deductions": 300.0,
                    "outstanding_amount": 700.0,
                    "advance_status": "PARTIALLY_SETTLED",
                }
            ]
        )
        summary = summarize_payments_and_advances(stmts, advs)
        self.assertEqual(summary["payments"]["remaining_payable"], 300.0)
        self.assertEqual(summary["advances"]["outstanding_amount"], 700.0)

    def test_empty_datasets_and_charts_never_crash(self) -> None:
        empty = pd.DataFrame()
        self.assertTrue(summarize_daily_collections(empty).empty)
        self.assertTrue(summarize_monthly_collections(empty).empty)
        self.assertTrue(compare_milk_types(empty).empty)
        self.assertTrue(summarize_farmer_collections(empty).empty)
        self.assertEqual(analyze_fat_snf_quality(empty)["sample_count"], 0)
        pa = summarize_payments_and_advances(empty, empty)
        self.assertEqual(pa["payments"]["total_statements"], 0)
        self.assertEqual(pa["advances"]["total_advances"], 0)

        df = _sample_collections_df()
        figs = [
            plot_daily_collection_trend(summarize_daily_collections(df)),
            plot_cow_vs_buffalo(compare_milk_types(df)),
            plot_fat_snf_distribution(df),
            plot_top_farmers(summarize_farmer_collections(df)),
            plot_daily_collection_trend(empty),
            plot_cow_vs_buffalo(empty),
            plot_fat_snf_distribution(empty),
            plot_top_farmers(empty),
        ]
        for fig in figs:
            self.assertIsInstance(fig, Figure)
            plt.close(fig)

    def test_weighted_average_ignores_zero_quantity_and_nan(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "collection_date": pd.Timestamp("2026-12-01"),
                    "milk_type": "COW",
                    "quantity_litres": 0.0,
                    "fat_percent": 9.9,
                    "snf_percent": 9.9,
                    "total_amount": 0.0,
                },
                {
                    "collection_date": pd.Timestamp("2026-12-01"),
                    "milk_type": "COW",
                    "quantity_litres": 10.0,
                    "fat_percent": 4.0,
                    "snf_percent": float("nan"),
                    "total_amount": 380.0,
                },
                {
                    "collection_date": pd.Timestamp("2026-12-01"),
                    "milk_type": "COW",
                    "quantity_litres": 30.0,
                    "fat_percent": 4.4,
                    "snf_percent": 8.6,
                    "total_amount": 1140.0,
                },
            ]
        )
        daily = summarize_daily_collections(df)
        # Weighted FAT: (10*4.0 + 30*4.4) / 40 = 4.30 (zero-qty row ignored)
        self.assertEqual(float(daily.iloc[0]["avg_fat"]), 4.30)
        # Weighted SNF: NaN row excluded, only 30L @ 8.6 used -> 8.60
        self.assertEqual(float(daily.iloc[0]["avg_snf"]), 8.60)

    def test_date_range_filtering_and_validation(self) -> None:
        with self.assertRaises(ValueError):
            validate_date_range(date(2026, 12, 10), date(2026, 12, 5))

        df = _sample_collections_df()
        nov_only = filter_by_date_range(
            df, start_date=date(2026, 11, 1), end_date=date(2026, 11, 30)
        )
        self.assertEqual(len(nov_only), 2)
        self.assertTrue(
            filter_by_date_range(
                pd.DataFrame(), start_date=date(2026, 11, 1), end_date=date(2026, 11, 30)
            ).empty
        )

    def test_farmer_rankings_quality_trends_and_outstanding_report(self) -> None:
        df = _sample_collections_df()
        ranked = rank_farmer_performance(df, metric="total_litres", top_n=1)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(int(ranked.iloc[0]["rank"]), 1)
        self.assertEqual(int(ranked.iloc[0]["farmer_id"]), 10)
        self.assertEqual(float(ranked.iloc[0]["litres_share_pct"]), 75.0)

        with self.assertRaises(ValueError):
            rank_farmer_performance(df, metric="invalid_col")
        with self.assertRaises(ValueError):
            rank_farmer_performance(df, top_n=0)

        trends_d = analyze_quality_trends(df, freq="D")
        self.assertEqual(len(trends_d), 2)
        self.assertTrue(pd.isna(trends_d.iloc[0]["fat_change"]))
        # Day 1 avg_fat = 6.0, Day 2 avg_fat = 4.5 -> change = -1.5
        self.assertEqual(float(trends_d.iloc[1]["fat_change"]), -1.5)

        trends_m = analyze_quality_trends(df, freq="M")
        self.assertEqual(list(trends_m["year_month"]), ["2026-11", "2026-12"])

        with self.assertRaises(ValueError):
            analyze_quality_trends(df, freq="W")

        stmts = pd.DataFrame(
            [
                {
                    "statement_id": 1,
                    "farmer_id": 10,
                    "farmer_code": "F000010",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "gross_milk_amount": 1000.0,
                    "advance_refund_credits": 0.0,
                    "total_deductions": 200.0,
                    "net_payable_amount": 800.0,
                    "total_paid": 300.0,
                    "remaining_payable": 500.0,
                    "payment_status": "PARTIALLY_PAID",
                }
            ]
        )
        advs = pd.DataFrame(
            [
                {
                    "advance_id": 1,
                    "farmer_id": 10,
                    "farmer_code": "F000010",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "principal_amount": 500.0,
                    "effective_principal": 500.0,
                    "finalized_deductions": 200.0,
                    "outstanding_amount": 300.0,
                    "advance_status": "PARTIALLY_SETTLED",
                },
                {
                    "advance_id": 2,
                    "farmer_id": 11,
                    "farmer_code": "F000011",
                    "full_name": "Sita",
                    "village": "Bori",
                    "principal_amount": 400.0,
                    "effective_principal": 400.0,
                    "finalized_deductions": 0.0,
                    "outstanding_amount": 400.0,
                    "advance_status": "OPEN",
                },
            ]
        )
        report_df = build_outstanding_balance_report(stmts, advs)
        self.assertEqual(len(report_df), 2)
        # Farmer 10: 500 remaining_payable - 300 advance_outstanding = +200 net_position
        self.assertEqual(float(report_df.iloc[0]["net_position"]), 200.0)
        # Farmer 11: 0 - 400 = -400 net_position
        self.assertEqual(float(report_df.iloc[1]["net_position"]), -400.0)

        period = build_period_report(
            df, stmts, advs, start_date=date(2026, 11, 1), end_date=date(2026, 12, 31)
        )
        self.assertEqual(len(period["farmer_rankings"]), 2)

        for fig in (
            plot_quality_trends(trends_d),
            plot_quality_trends(pd.DataFrame()),
            plot_outstanding_balances(report_df),
            plot_outstanding_balances(pd.DataFrame()),
        ):
            self.assertIsInstance(fig, Figure)
            plt.close(fig)


if __name__ == "__main__":
    unittest.main()
