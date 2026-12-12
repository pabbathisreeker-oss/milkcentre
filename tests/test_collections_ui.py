"""Offline unit tests for Phase 6C Milk Collection UI helpers and page compilation."""

from __future__ import annotations

import py_compile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.collection_helpers import (
    compute_estimated_total,
    filter_collections,
    format_collection_label,
    validate_collection_inputs,
    validate_void_inputs,
)


class TestCollectionHelpers(unittest.TestCase):
    """Verify collection validation, preview math, filtering, and void checks."""

    def test_compute_estimated_total_uses_commercial_rounding(self) -> None:
        self.assertEqual(compute_estimated_total("12.50", "38.50"), Decimal("481.25"))
        self.assertEqual(compute_estimated_total("1.005", "10.00"), Decimal("10.05"))
        self.assertEqual(compute_estimated_total("5.00", "0.00"), Decimal("0.00"))

    def test_validate_collection_inputs(self) -> None:
        today = date(2026, 12, 10)
        ok, err = validate_collection_inputs(
            farmer_id=1,
            collection_date=today,
            shift="MORNING",
            milk_type="COW",
            quantity_litres="10.00",
            fat_percent="4.20",
            snf_percent="8.50",
            applied_rate_per_litre="38.50",
            today=today,
        )
        self.assertTrue(ok, err)

        # Future date rejected
        self.assertFalse(
            validate_collection_inputs(
                farmer_id=1,
                collection_date=date(2026, 12, 11),
                shift="MORNING",
                milk_type="COW",
                quantity_litres="10",
                fat_percent="4.2",
                snf_percent="8.5",
                applied_rate_per_litre="38.5",
                today=today,
            )[0]
        )

        # Non-positive qty/fat/snf or negative rate rejected
        self.assertFalse(
            validate_collection_inputs(
                farmer_id=1,
                collection_date=today,
                shift="MORNING",
                milk_type="COW",
                quantity_litres="0",
                fat_percent="4.2",
                snf_percent="8.5",
                applied_rate_per_litre="38.5",
                today=today,
            )[0]
        )
        self.assertFalse(
            validate_collection_inputs(
                farmer_id=1,
                collection_date=today,
                shift="MORNING",
                milk_type="BUFFALO",
                quantity_litres="5",
                fat_percent="0",
                snf_percent="8.5",
                applied_rate_per_litre="50",
                today=today,
            )[0]
        )
        self.assertFalse(
            validate_collection_inputs(
                farmer_id=1,
                collection_date=today,
                shift="EVENING",
                milk_type="BUFFALO",
                quantity_litres="5",
                fat_percent="6.5",
                snf_percent="9.0",
                applied_rate_per_litre="-1",
                today=today,
            )[0]
        )

    def test_validate_void_inputs(self) -> None:
        self.assertEqual(
            validate_void_inputs(collection_id=5, void_reason="Typo", confirmed=True),
            (True, None),
        )
        self.assertFalse(
            validate_void_inputs(collection_id=5, void_reason="  ", confirmed=True)[0]
        )
        self.assertFalse(
            validate_void_inputs(collection_id=5, void_reason="Typo", confirmed=False)[0]
        )

    def test_filter_collections_and_empty_states(self) -> None:
        fmap = {
            1: {"farmer_code": "F000001", "full_name": "Ramesh", "phone_number": "9876543210"},
            2: {"farmer_code": "F000002", "full_name": "Sita", "phone_number": "9876543211"},
        }
        rows = [
            {
                "collection_id": 10,
                "farmer_id": 1,
                "collection_date": date(2026, 12, 1),
                "shift": "MORNING",
                "milk_type": "COW",
                "quantity_litres": Decimal("10.00"),
                "applied_rate_per_litre": Decimal("38.00"),
                "total_amount": Decimal("380.00"),
                "voided_at": None,
            },
            {
                "collection_id": 11,
                "farmer_id": 2,
                "collection_date": date(2026, 12, 5),
                "shift": "EVENING",
                "milk_type": "BUFFALO",
                "quantity_litres": Decimal("8.00"),
                "applied_rate_per_litre": Decimal("60.00"),
                "total_amount": Decimal("480.00"),
                "voided_at": "2026-12-06T10:00:00Z",
            },
        ]

        # Excludes voided by default
        self.assertEqual(len(filter_collections(rows, farmer_map=fmap)), 1)
        # Include voided + filter by farmer name
        self.assertEqual(
            len(
                filter_collections(
                    rows, farmer_map=fmap, search_query="sita", include_voided=True
                )
            ),
            1,
        )
        # Filter by milk_type and date range
        self.assertEqual(
            len(
                filter_collections(
                    rows,
                    farmer_map=fmap,
                    milk_type="BUFFALO",
                    start_date=date(2026, 12, 4),
                    end_date=date(2026, 12, 6),
                    include_voided=True,
                )
            ),
            1,
        )
        # Invalid date range raises ValueError
        with self.assertRaises(ValueError):
            filter_collections(
                rows, start_date=date(2026, 12, 10), end_date=date(2026, 12, 1)
            )
        # Empty list
        self.assertEqual(filter_collections([]), [])

        label = format_collection_label(rows[0], fmap)
        self.assertIn("#10", label)
        self.assertIn("F000001", label)

    def test_collections_page_compiles(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in ("streamlit_app.py", "app/collection_helpers.py", "app/pages/collections.py"):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
