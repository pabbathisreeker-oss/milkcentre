"""Offline unit tests for Phase 6D Payment Cycle & Statement UI helpers."""

from __future__ import annotations

import py_compile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.payment_helpers import (
    filter_cycles,
    filter_statements,
    format_statement_label,
    summarize_statement_collections,
    validate_cycle_form,
)


class TestPaymentHelpers(unittest.TestCase):
    """Verify cycle validation, filtering, and statement collection summaries."""

    def test_validate_cycle_form(self) -> None:
        self.assertEqual(
            validate_cycle_form(
                cycle_name="Dec 1-10",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 10),
            ),
            (True, None),
        )
        self.assertFalse(
            validate_cycle_form(
                cycle_name="   ",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 10),
            )[0]
        )
        self.assertFalse(
            validate_cycle_form(
                cycle_name="Bad Dates",
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 1),
            )[0]
        )

    def test_filter_cycles_and_statements(self) -> None:
        cycles = [
            {"cycle_id": 1, "cycle_name": "Nov Cycle", "status": "PAID"},
            {"cycle_id": 2, "cycle_name": "Dec Cycle", "status": "OPEN"},
        ]
        self.assertEqual(len(filter_cycles(cycles)), 2)
        self.assertEqual(len(filter_cycles(cycles, status_filter="OPEN")), 1)
        self.assertEqual(len(filter_cycles(cycles, search_query="nov")), 1)
        self.assertEqual(filter_cycles([]), [])

        fmap = {
            1: {"farmer_code": "F000001", "full_name": "Ramesh", "phone_number": "9876543210"},
        }
        cmap = {1: {"cycle_name": "Nov Cycle"}}
        stmts = [
            {
                "statement_id": 5,
                "cycle_id": 1,
                "farmer_id": 1,
                "net_payable_amount": Decimal("500.00"),
                "payment_status": "DRAFT",
            }
        ]
        self.assertEqual(len(filter_statements(stmts, farmer_map=fmap, status_filter="DRAFT")), 1)
        self.assertEqual(len(filter_statements(stmts, farmer_map=fmap, search_query="ramesh")), 1)
        self.assertEqual(filter_statements(stmts, farmer_map=fmap, status_filter="PAID"), [])
        self.assertEqual(filter_statements([]), [])

        lbl = format_statement_label(stmts[0], fmap, cmap)
        self.assertIn("Stmt #5", lbl)
        self.assertIn("Nov Cycle", lbl)

    def test_summarize_statement_collections(self) -> None:
        rows = [
            {
                "collection_id": 1,
                "payment_statement_id": 10,
                "voided_at": None,
                "milk_type": "COW",
                "quantity_litres": Decimal("10.00"),
                "fat_percent": Decimal("4.00"),
                "snf_percent": Decimal("8.50"),
                "total_amount": Decimal("400.00"),
            },
            {
                "collection_id": 2,
                "payment_statement_id": 10,
                "voided_at": None,
                "milk_type": "BUFFALO",
                "quantity_litres": Decimal("10.00"),
                "fat_percent": Decimal("7.00"),
                "snf_percent": Decimal("9.10"),
                "total_amount": Decimal("600.00"),
            },
            {
                "collection_id": 3,
                "payment_statement_id": 99,
                "voided_at": None,
                "milk_type": "COW",
                "quantity_litres": Decimal("5.00"),
                "fat_percent": Decimal("4.00"),
                "snf_percent": Decimal("8.50"),
                "total_amount": Decimal("200.00"),
            },
        ]
        summary = summarize_statement_collections(rows, 10)
        self.assertEqual(summary["collection_count"], 2)
        self.assertEqual(summary["total_litres"], Decimal("20.00"))
        self.assertEqual(summary["cow_litres"], Decimal("10.00"))
        self.assertEqual(summary["buffalo_litres"], Decimal("10.00"))
        self.assertEqual(summary["avg_fat"], 5.5)
        self.assertEqual(summary["avg_snf"], 8.8)

        empty = summarize_statement_collections(rows, 999)
        self.assertEqual(empty["collection_count"], 0)
        self.assertIsNone(empty["avg_fat"])

    def test_payment_pages_compile(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "streamlit_app.py",
            "app/payment_helpers.py",
            "app/pages/payment_cycles.py",
            "app/pages/statements.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
