"""Live integration test for Phase 6B Farmer & Animal management workflow."""

from __future__ import annotations

import unittest

from app.farmer_helpers import filter_farmers
from database import create_db_engine, create_session_factory
from services.animal_service import get_animals_by_farmer, upsert_animals
from services.farmer_service import list_farmers, register_farmer, update_farmer


class TestLiveFarmersAndAnimalsFlow(unittest.TestCase):
    """Verify farmer registration, listing/search, update, and animals in a rolled-back tx."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.db = self.session_factory()

    def tearDown(self) -> None:
        self.db.rollback()
        self.db.close()

    def test_farmer_and_animal_lifecycle(self) -> None:
        reg = register_farmer(
            "Phase6B Farmer",
            "+91 99990-12345",
            "Anandpur",
            bank_account_number="9988776655",
            ifsc_code="SBIN0001234",
            upi_id="p6b@upi",
            session=self.db,
        )
        self.assertTrue(reg.ok, reg.error)
        farmer_id = reg.data["farmer_id"]
        farmer_code = reg.data["farmer_code"]

        # Listing & searching
        listed = list_farmers(session=self.db)
        self.assertTrue(listed.ok, listed.error)
        matches = filter_farmers(listed.data, search_query=farmer_code)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["phone_number"], "9999012345")

        # Update farmer
        upd = update_farmer(
            farmer_id,
            "Phase6B Farmer Edited",
            "9999012346",
            "Keshavnagar",
            is_active=False,
            session=self.db,
        )
        self.assertTrue(upd.ok, upd.error)
        self.assertFalse(upd.data["is_active"])
        self.assertEqual(upd.data["farmer_code"], farmer_code)

        # Animals empty initially, then upserted & fetched
        ani_before = get_animals_by_farmer(farmer_id, session=self.db)
        self.assertTrue(ani_before.ok)
        self.assertEqual(ani_before.data, [])

        ani_set = upsert_animals(farmer_id, 4, 2, notes="4 cows, 2 buffaloes", session=self.db)
        self.assertTrue(ani_set.ok, ani_set.error)

        ani_after = get_animals_by_farmer(farmer_id, session=self.db)
        self.assertTrue(ani_after.ok)
        self.assertEqual(len(ani_after.data), 1)
        self.assertEqual(ani_after.data[0]["cow_count"], 4)
        self.assertEqual(ani_after.data[0]["buffalo_count"], 2)


if __name__ == "__main__":
    unittest.main()
