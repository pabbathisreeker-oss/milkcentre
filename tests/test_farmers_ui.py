"""Offline unit tests for Phase 6B Farmer & Animal UI helpers and page compilation."""

from __future__ import annotations

import py_compile
import unittest
from pathlib import Path

from app.farmer_helpers import (
    filter_farmers,
    normalize_phone_input,
    validate_animal_counts,
    validate_farmer_form,
)


class TestFarmerHelpers(unittest.TestCase):
    """Verify UI validation, phone normalization, and directory search/filtering."""

    def test_normalize_phone_input(self) -> None:
        self.assertEqual(normalize_phone_input("+91 98765-43210"), "9876543210")
        self.assertEqual(normalize_phone_input("(91) 9876543210"), "9876543210")
        self.assertEqual(normalize_phone_input("9876543210"), "9876543210")

    def test_validate_farmer_form_valid_and_invalid_cases(self) -> None:
        ok, err = validate_farmer_form(
            full_name="Ramesh Patel",
            phone_number="+91 98765-43210",
            village="Anandpur",
            bank_account_number="1234567890",
            ifsc_code="sbin0001234",
        )
        self.assertTrue(ok, err)

        # Missing required fields
        self.assertFalse(
            validate_farmer_form(full_name="  ", phone_number="9876543210", village="Anand")[0]
        )
        self.assertFalse(
            validate_farmer_form(full_name="Ram", phone_number="12345", village="Anand")[0]
        )
        self.assertFalse(
            validate_farmer_form(full_name="Ram", phone_number="9876543210", village="")[0]
        )

        # Paired bank & IFSC validation
        self.assertFalse(
            validate_farmer_form(
                full_name="Ram",
                phone_number="9876543210",
                village="Anand",
                bank_account_number="12345",
                ifsc_code="",
            )[0]
        )
        self.assertFalse(
            validate_farmer_form(
                full_name="Ram",
                phone_number="9876543210",
                village="Anand",
                bank_account_number="12345",
                ifsc_code="BADIFSC",
            )[0]
        )

    def test_validate_animal_counts(self) -> None:
        self.assertEqual(validate_animal_counts(0, 0), (True, None))
        self.assertEqual(validate_animal_counts(3, 2), (True, None))
        self.assertFalse(validate_animal_counts(-1, 2)[0])
        self.assertFalse(validate_animal_counts(1, -2)[0])

    def test_filter_farmers_search_status_village_and_empty(self) -> None:
        sample = [
            {
                "farmer_id": 1,
                "farmer_code": "F000001",
                "full_name": "Ramesh Patel",
                "phone_number": "9876543210",
                "village": "Anand",
                "is_active": True,
            },
            {
                "farmer_id": 2,
                "farmer_code": "F000002",
                "full_name": "Sita Devi",
                "phone_number": "9876543211",
                "village": "Bori",
                "is_active": False,
            },
        ]

        self.assertEqual(len(filter_farmers(sample)), 2)
        self.assertEqual(len(filter_farmers(sample, search_query="F000002")), 1)
        self.assertEqual(len(filter_farmers(sample, search_query="ramesh")), 1)
        self.assertEqual(len(filter_farmers(sample, search_query="9876543211")), 1)
        self.assertEqual(len(filter_farmers(sample, status_filter="Active Only")), 1)
        self.assertEqual(len(filter_farmers(sample, status_filter="Inactive Only")), 1)
        self.assertEqual(len(filter_farmers(sample, village_filter="Bori")), 1)
        self.assertEqual(filter_farmers(sample, search_query="nomatch"), [])
        self.assertEqual(filter_farmers([]), [])

    def test_farmers_page_and_entry_compile(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in ("streamlit_app.py", "app/farmer_helpers.py", "app/pages/farmers.py"):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
