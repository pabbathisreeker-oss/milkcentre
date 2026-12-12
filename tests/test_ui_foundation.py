"""Offline unit tests for Phase 6A Streamlit foundation components."""

from __future__ import annotations

import py_compile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.components import get_status_badge_spec, render_feedback
from services.base import ServiceResult


class TestStreamlitFoundation(unittest.TestCase):
    """Verify UI feedback helpers and Streamlit entry-point compilation."""

    def test_get_status_badge_spec_mappings(self) -> None:
        self.assertEqual(get_status_badge_spec("DRAFT"), ("Draft", "amber"))
        self.assertEqual(get_status_badge_spec("FINALIZED"), ("Finalized", "blue"))
        self.assertEqual(get_status_badge_spec("PARTIALLY_PAID"), ("Partially Paid", "amber"))
        self.assertEqual(get_status_badge_spec("PAID"), ("Paid", "green"))
        self.assertEqual(get_status_badge_spec("OPEN"), ("Open", "blue"))
        self.assertEqual(get_status_badge_spec("CLOSED"), ("Closed", "grey"))
        self.assertEqual(get_status_badge_spec("PENDING_REFUND"), ("Pending Refund", "amber"))
        self.assertEqual(get_status_badge_spec("REFUNDED"), ("Refunded", "green"))
        self.assertEqual(get_status_badge_spec(""), ("Unknown", "grey"))

    @patch("app.components.st")
    def test_render_feedback_success_and_error(self, mock_st: MagicMock) -> None:
        ok_res = ServiceResult(ok=True, data={"id": 1})
        self.assertTrue(render_feedback(ok_res, success_message="Saved!"))
        mock_st.success.assert_called_once_with("Saved!", icon="✅")

        err_res = ServiceResult(ok=False, error="Duplicate phone", pgcode="23505")
        self.assertFalse(render_feedback(err_res))
        mock_st.error.assert_called_once_with("Duplicate phone (Code: 23505)", icon="⚠️")

        self.assertFalse(render_feedback(None))

    def test_streamlit_files_compile_cleanly(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "streamlit_app.py",
            "app/components.py",
            "app/pages/dashboard.py",
            "app/pages/system_status.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
