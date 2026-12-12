"""Offline unit tests for Phase 1 India (Asia/Kolkata) timezone handling."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.analytics_helpers import get_ist_today, get_ist_today_and_shift
from app.collection_helpers import validate_collection_inputs
from app.payment_helpers import validate_cycle_form


class TestIndiaTimezonePhase1(unittest.TestCase):
    """Verify UTC midnight crossover, IST shifts, future-date, historical, and cycle dates."""

    def test_utc_evening_rolls_over_to_next_ist_day(self) -> None:
        # 19:00 UTC on Dec 12 = 00:30 IST on Dec 13 (MORNING shift)
        utc_dt = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)
        ist_date, ist_shift = get_ist_today_and_shift(utc_dt)
        self.assertEqual(ist_date, date(2026, 12, 13))
        self.assertEqual(ist_shift, "MORNING")
        self.assertEqual(get_ist_today(utc_dt), date(2026, 12, 13))

    def test_normal_indian_business_hours(self) -> None:
        # 04:00 UTC = 09:30 IST -> MORNING
        d1, s1 = get_ist_today_and_shift(datetime(2026, 12, 12, 4, 0, tzinfo=timezone.utc))
        self.assertEqual((d1, s1), (date(2026, 12, 12), "MORNING"))

        # 11:30 UTC = 17:00 IST -> EVENING
        d2, s2 = get_ist_today_and_shift(datetime(2026, 12, 12, 11, 30, tzinfo=timezone.utc))
        self.assertEqual((d2, s2), (date(2026, 12, 12), "EVENING"))

    def test_future_and_historical_collection_date_validation(self) -> None:
        ist_today = get_ist_today(datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc))  # Dec 13 IST
        # Dec 13 IST is valid today
        ok_today, err_today = validate_collection_inputs(
            farmer_id=1,
            collection_date=ist_today,
            shift="MORNING",
            milk_type="COW",
            quantity_litres=Decimal("5.00"),
            fat_percent=Decimal("4.20"),
            snf_percent=Decimal("8.50"),
            applied_rate_per_litre=Decimal("40.00"),
            today=ist_today,
        )
        self.assertTrue(ok_today, err_today)

        # Dec 14 IST is future-dated -> rejected
        ok_future, err_future = validate_collection_inputs(
            farmer_id=1,
            collection_date=ist_today + timedelta(days=1),
            shift="MORNING",
            milk_type="COW",
            quantity_litres=Decimal("5.00"),
            fat_percent=Decimal("4.20"),
            snf_percent=Decimal("8.50"),
            applied_rate_per_litre=Decimal("40.00"),
            today=ist_today,
        )
        self.assertFalse(ok_future)
        self.assertIn("Future-dated", err_future or "")

        # Historical date Dec 3 IST is accepted
        ok_hist, err_hist = validate_collection_inputs(
            farmer_id=1,
            collection_date=ist_today - timedelta(days=10),
            shift="EVENING",
            milk_type="BUFFALO",
            quantity_litres=Decimal("8.00"),
            fat_percent=Decimal("6.50"),
            snf_percent=Decimal("9.00"),
            applied_rate_per_litre=Decimal("58.00"),
            today=ist_today,
        )
        self.assertTrue(ok_hist, err_hist)

    def test_payment_cycle_date_handling(self) -> None:
        ist_today = get_ist_today(datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc))
        ok, err = validate_cycle_form(
            cycle_name="Dec Cycle",
            start_date=ist_today - timedelta(days=9),
            end_date=ist_today,
        )
        self.assertTrue(ok, err)

        bad, bad_err = validate_cycle_form(
            cycle_name="Bad Cycle",
            start_date=ist_today,
            end_date=ist_today - timedelta(days=1),
        )
        self.assertFalse(bad)
        self.assertIsNotNone(bad_err)


if __name__ == "__main__":
    unittest.main()
