"""Unit tests for Phase 6 (landing contact env config) and Phase 7 (Centre Report PDF)."""

from __future__ import annotations

import os
import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from services.analytics.centre_report import (
    _PDF_FONT,
    _RUPEE_PREFIX,
    _fmt_rs,
    build_centre_performance_data,
    render_centre_performance_pdf,
)


class TestLandingContactConfig(unittest.TestCase):
    """Verify landing contact helper hides placeholders and reads real env vars."""

    def test_placeholder_or_missing_values_are_hidden(self) -> None:
        from app.pages.landing import load_landing_contact

        with patch("app.pages.landing.load_dotenv"):
            with patch.dict(
                os.environ,
                {
                    "CONTACT_EMAIL": "hello@dairyflow.example",
                    "CONTACT_PHONE": "+91 00000 00000",
                    "CONTACT_WHATSAPP": "910000000000",
                },
                clear=False,
            ):
                res = load_landing_contact()
        self.assertEqual(res, {"email": "", "phone": "", "whatsapp": ""})

    def test_configured_contact_values_are_returned(self) -> None:
        from app.pages.landing import load_landing_contact

        with patch("app.pages.landing.load_dotenv"):
            with patch.dict(
                os.environ,
                {
                    "CONTACT_EMAIL": "centre@example.org",
                    "CONTACT_PHONE": "+91 98765 43210",
                    "CONTACT_WHATSAPP": "919876543210",
                },
                clear=False,
            ):
                res = load_landing_contact()
        self.assertEqual(
            res,
            {
                "email": "centre@example.org",
                "phone": "+91 98765 43210",
                "whatsapp": "919876543210",
            },
        )


class TestCentreReportPhase7(unittest.TestCase):
    """Verify Indian Rupee PDF font/formatting and PDF rendering."""

    def test_fmt_rs_indian_grouping(self) -> None:
        formatted = _fmt_rs(123456.78)
        self.assertEqual(formatted, f"{_RUPEE_PREFIX}1,23,456.78")
        if _PDF_FONT == "SegoeUI":
            self.assertTrue(formatted.startswith("₹"))

    def test_render_empty_period_pdf(self) -> None:
        report = build_centre_performance_data(
            from_date=date(2026, 12, 1),
            to_date=date(2026, 12, 10),
            collections_df=pd.DataFrame(),
            farmers=[],
            cycles=[],
            statements_df=pd.DataFrame(),
            advances_df=pd.DataFrame(),
            refunds=[],
        )
        pdf_bytes = render_centre_performance_pdf(report)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 3000)


if __name__ == "__main__":
    unittest.main()
