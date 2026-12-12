"""Live integration test for Phase 6C Milk Collection Management workflow."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from app.collection_helpers import filter_collections
from database import create_db_engine, create_session_factory
from services.collection_service import (
    correct_collection,
    intake_collection,
    list_collections,
    void_collection,
)
from services.farmer_service import register_farmer
from services.payment_service import create_cycle


class TestLiveCollectionsFlow(unittest.TestCase):
    """Verify intake, listing/filtering, correction, and voiding in a rolled-back tx."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.db = self.session_factory()
        self.today: date = self.db.execute(text("SELECT business_today()")).scalar_one()

    def tearDown(self) -> None:
        self.db.rollback()
        self.db.close()

    def test_collection_intake_filter_correct_void_flow(self) -> None:
        f_res = register_farmer("Phase6C Farmer", "9999022222", "Anand", session=self.db)
        self.assertTrue(f_res.ok, f_res.error)
        farmer = f_res.data
        fid = farmer["farmer_id"]

        c_res = create_cycle(
            "P6C-Cycle",
            self.today - timedelta(days=65),
            self.today - timedelta(days=56),
            session=self.db,
        )
        self.assertTrue(c_res.ok, c_res.error)

        # Intake two collections in the same shift
        in1 = intake_collection(
            fid,
            self.today - timedelta(days=60),
            "MORNING",
            "COW",
            Decimal("10.00"),
            Decimal("4.20"),
            Decimal("8.50"),
            Decimal("38.50"),
            remarks="Pour 1",
            session=self.db,
        )
        self.assertTrue(in1.ok, in1.error)
        self.assertEqual(in1.data["total_amount"], Decimal("385.00"))

        in2 = intake_collection(
            fid,
            self.today - timedelta(days=60),
            "MORNING",
            "COW",
            Decimal("5.00"),
            Decimal("4.50"),
            Decimal("8.60"),
            Decimal("40.00"),
            remarks="Pour 2",
            session=self.db,
        )
        self.assertTrue(in2.ok, in2.error)

        # List & filter
        listed = list_collections(farmer_id=fid, include_voided=True, session=self.db)
        self.assertTrue(listed.ok, listed.error)
        filtered = filter_collections(
            listed.data,
            farmer_map={fid: farmer},
            search_query=farmer["farmer_code"],
            milk_type="COW",
        )
        self.assertEqual(len(filtered), 2)

        # Correct second collection
        corr = correct_collection(
            in2.data["collection_id"],
            self.today - timedelta(days=59),
            "EVENING",
            "BUFFALO",
            Decimal("6.00"),
            Decimal("6.50"),
            Decimal("9.00"),
            Decimal("60.00"),
            remarks="Corrected to buffalo",
            session=self.db,
        )
        self.assertTrue(corr.ok, corr.error)
        self.assertEqual(corr.data["total_amount"], Decimal("360.00"))

        # Void first collection
        voided = void_collection(in1.data["collection_id"], "Duplicate entry", session=self.db)
        self.assertTrue(voided.ok, voided.error)
        self.assertIsNotNone(voided.data["voided_at"])

        # Filtered non-voided should now be 1
        active_only = list_collections(farmer_id=fid, include_voided=False, session=self.db)
        self.assertTrue(active_only.ok)
        self.assertEqual(len(active_only.data), 1)


if __name__ == "__main__":
    unittest.main()
