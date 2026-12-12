"""Offline unit tests for Phase 6E Statement Payment & Advance UI helpers."""

from __future__ import annotations

import py_compile
import unittest
from decimal import Decimal
from pathlib import Path

from app.transaction_helpers import (
    filter_advances,
    filter_payment_history,
    filter_refund_states,
    validate_adjustment_inputs,
    validate_advance_inputs,
    validate_cancel_advance_inputs,
    validate_payment_inputs,
    validate_reversal_inputs,
)


class TestTransactionHelpers(unittest.TestCase):
    """Verify payment, reversal, advance, adjustment, and refund UI helpers."""

    def test_validate_payment_and_reversal_inputs(self) -> None:
        self.assertEqual(
            validate_payment_inputs(
                statement_id=1,
                amount_paid="500.00",
                payment_mode="CASH",
                remaining_payable="500.00",
            ),
            (True, None),
        )
        # Overpayment rejected
        self.assertFalse(
            validate_payment_inputs(
                statement_id=1,
                amount_paid="600.00",
                payment_mode="UPI",
                remaining_payable="500.00",
            )[0]
        )
        # Non-positive rejected
        self.assertFalse(
            validate_payment_inputs(
                statement_id=1,
                amount_paid="0.00",
                payment_mode="CASH",
            )[0]
        )

        # Reversal validation
        self.assertEqual(
            validate_reversal_inputs(
                payment_id=2, reversal_reason="Wrong amount", confirmed=True
            ),
            (True, None),
        )
        self.assertFalse(
            validate_reversal_inputs(
                payment_id=2, reversal_reason="   ", confirmed=True
            )[0]
        )
        self.assertFalse(
            validate_reversal_inputs(
                payment_id=2, reversal_reason="Mistake", confirmed=False
            )[0]
        )

    def test_validate_advance_cancel_and_adjustment_inputs(self) -> None:
        self.assertEqual(
            validate_advance_inputs(
                farmer_id=1, advance_type="CASH_ADVANCE", principal_amount="1000.00"
            ),
            (True, None),
        )
        self.assertFalse(
            validate_advance_inputs(
                farmer_id=1, advance_type="CASH_ADVANCE", principal_amount="0"
            )[0]
        )

        self.assertEqual(
            validate_cancel_advance_inputs(
                advance_id=3, cancel_reason="Duplicate", confirmed=True
            ),
            (True, None),
        )
        self.assertFalse(
            validate_cancel_advance_inputs(
                advance_id=3, cancel_reason="Duplicate", confirmed=False
            )[0]
        )

        self.assertEqual(
            validate_adjustment_inputs(
                advance_id=3,
                adjustment_amount="-500.00",
                reason="Overstated",
                confirmed=True,
            ),
            (True, None),
        )
        # Positive adjustment rejected
        self.assertFalse(
            validate_adjustment_inputs(
                advance_id=3,
                adjustment_amount="500.00",
                reason="Invalid",
                confirmed=True,
            )[0]
        )
        # Unconfirmed rejected
        self.assertFalse(
            validate_adjustment_inputs(
                advance_id=3,
                adjustment_amount="-500.00",
                reason="Overstated",
                confirmed=False,
            )[0]
        )

    def test_filters_and_empty_states(self) -> None:
        fmap = {
            1: {"farmer_code": "F000001", "full_name": "Ramesh", "phone_number": "9876543210"},
        }
        payments = [
            {"payment_id": 1, "payment_mode": "CASH", "is_reversed": False},
            {"payment_id": 2, "payment_mode": "UPI", "is_reversed": True},
        ]
        self.assertEqual(len(filter_payment_history(payments)), 2)
        self.assertEqual(len(filter_payment_history(payments, include_reversed=False)), 1)
        self.assertEqual(len(filter_payment_history(payments, mode_filter="UPI")), 1)
        self.assertEqual(filter_payment_history([]), [])

        advances = [
            {
                "advance_id": 10,
                "farmer_id": 1,
                "advance_type": "CASH_ADVANCE",
                "advance_status": "OPEN",
                "outstanding_amount": Decimal("500.00"),
            }
        ]
        self.assertEqual(
            len(filter_advances(advances, farmer_map=fmap, search_query="ramesh", status_filter="OPEN")),
            1,
        )
        self.assertEqual(filter_advances(advances, farmer_map=fmap, status_filter="SETTLED"), [])
        self.assertEqual(filter_advances([]), [])

        refunds = [
            {
                "adjustment_id": 4,
                "advance_id": 10,
                "farmer_id": 1,
                "refund_state": "PENDING_REFUND",
            }
        ]
        self.assertEqual(
            len(filter_refund_states(refunds, farmer_map=fmap, state_filter="PENDING_REFUND")),
            1,
        )
        self.assertEqual(filter_refund_states([]), [])

    def test_transaction_pages_compile(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "streamlit_app.py",
            "app/transaction_helpers.py",
            "app/pages/payments.py",
            "app/pages/advances.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
