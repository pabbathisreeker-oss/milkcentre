"""Pure UI validation and filtering helpers for Statement Payments and Farmer Advances."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

VALID_PAYMENT_MODES = ("CASH", "BANK_TRANSFER", "UPI")
VALID_ADVANCE_TYPES = ("CASH_ADVANCE", "CATTLE_FEED", "VETERINARY", "OTHER")
VALID_ADVANCE_STATUSES = ("OPEN", "PARTIALLY_SETTLED", "SETTLED", "CANCELLED")
VALID_REFUND_STATES = (
    "NOT_REQUIRED",
    "PENDING_REFUND",
    "APPLIED_TO_DRAFT",
    "CREDITED",
    "REFUNDED",
)


def validate_payment_inputs(
    *,
    statement_id: int | None,
    amount_paid: Decimal | float | str,
    payment_mode: str,
    remaining_payable: Decimal | float | str | None = None,
) -> tuple[bool, str | None]:
    """Validate statement payment inputs before calling record_payment."""
    if statement_id is None or int(statement_id) <= 0:
        return False, "Please select a valid statement."
    if payment_mode not in VALID_PAYMENT_MODES:
        return False, f"Payment mode must be one of {VALID_PAYMENT_MODES}."

    try:
        amt = Decimal(str(amount_paid))
    except Exception:
        return False, "Payment amount must be a valid number."

    if amt <= 0:
        return False, "Payment amount must be greater than zero."

    if remaining_payable is not None:
        rem = Decimal(str(remaining_payable))
        if amt > rem:
            return (
                False,
                f"Payment amount (₹{amt:.2f}) exceeds remaining payable balance (₹{rem:.2f}).",
            )

    return True, None


def validate_reversal_inputs(
    *,
    payment_id: int | None,
    reversal_reason: str,
    confirmed: bool,
) -> tuple[bool, str | None]:
    """Validate payment reversal confirmation and mandatory reason."""
    if payment_id is None or int(payment_id) <= 0:
        return False, "Please select a payment to reverse."
    if not (reversal_reason or "").strip():
        return False, "A reversal reason is required."
    if not confirmed:
        return False, "Please confirm before reversing this payment."
    return True, None


def validate_advance_inputs(
    *,
    farmer_id: int | None,
    advance_type: str,
    principal_amount: Decimal | float | str,
) -> tuple[bool, str | None]:
    """Validate advance issuance inputs before calling issue_advance."""
    if farmer_id is None or int(farmer_id) <= 0:
        return False, "Please select an active farmer."
    if advance_type not in VALID_ADVANCE_TYPES:
        return False, f"Advance type must be one of {VALID_ADVANCE_TYPES}."

    try:
        amt = Decimal(str(principal_amount))
    except Exception:
        return False, "Principal amount must be a valid number."

    if amt <= 0:
        return False, "Advance amount must be greater than zero."

    return True, None


def validate_cancel_advance_inputs(
    *,
    advance_id: int | None,
    cancel_reason: str,
    confirmed: bool,
) -> tuple[bool, str | None]:
    """Validate advance cancellation inputs."""
    if advance_id is None or int(advance_id) <= 0:
        return False, "Please select an advance to cancel."
    if not (cancel_reason or "").strip():
        return False, "A cancellation reason is required."
    if not confirmed:
        return False, "Please confirm before cancelling this advance."
    return True, None


def validate_adjustment_inputs(
    *,
    advance_id: int | None,
    adjustment_amount: Decimal | float | str,
    reason: str,
    confirmed: bool,
) -> tuple[bool, str | None]:
    """Validate advance adjustment inputs (must be strictly negative)."""
    if advance_id is None or int(advance_id) <= 0:
        return False, "Please select an advance to adjust."

    try:
        amt = Decimal(str(adjustment_amount))
    except Exception:
        return False, "Adjustment amount must be a valid number."

    if amt >= 0:
        return False, "Adjustment amount must be strictly negative (e.g., -500.00)."
    if not (reason or "").strip():
        return False, "An adjustment reason is required."
    if not confirmed:
        return False, "Please confirm before recording this advance adjustment."
    return True, None


def filter_payment_history(
    payments: list[dict[str, Any]],
    *,
    mode_filter: str = "All",
    include_reversed: bool = True,
) -> list[dict[str, Any]]:
    """Filter statement payment records by mode and reversal status."""
    results: list[dict[str, Any]] = []
    for row in payments:
        if not include_reversed and row.get("is_reversed"):
            continue
        if mode_filter != "All" and row.get("payment_mode") != mode_filter:
            continue
        results.append(row)
    return results


def filter_advances(
    advances: list[dict[str, Any]],
    *,
    farmer_map: dict[int, dict[str, Any]] | None = None,
    search_query: str = "",
    status_filter: str = "All",
    type_filter: str = "All",
) -> list[dict[str, Any]]:
    """Filter v_advance_balance rows by farmer search, status, and advance type."""
    query = (search_query or "").strip().lower()
    fmap = farmer_map or {}
    results: list[dict[str, Any]] = []

    for row in advances:
        if status_filter != "All" and row.get("advance_status") != status_filter:
            continue
        if type_filter != "All" and row.get("advance_type") != type_filter:
            continue
        if query:
            fid = row.get("farmer_id")
            finfo = fmap.get(int(fid), {}) if fid is not None else {}
            haystack = " ".join(
                [
                    str(row.get("advance_id") or ""),
                    str(finfo.get("farmer_code") or ""),
                    str(finfo.get("full_name") or ""),
                    str(finfo.get("phone_number") or ""),
                ]
            ).lower()
            if query not in haystack:
                continue
        results.append(row)
    return results


def filter_refund_states(
    refunds: list[dict[str, Any]],
    *,
    farmer_map: dict[int, dict[str, Any]] | None = None,
    search_query: str = "",
    state_filter: str = "All",
) -> list[dict[str, Any]]:
    """Filter v_refund_state rows by farmer search and refund state."""
    query = (search_query or "").strip().lower()
    fmap = farmer_map or {}
    results: list[dict[str, Any]] = []

    for row in refunds:
        if state_filter != "All" and row.get("refund_state") != state_filter:
            continue
        if query:
            fid = row.get("farmer_id")
            finfo = fmap.get(int(fid), {}) if fid is not None else {}
            haystack = " ".join(
                [
                    str(row.get("adjustment_id") or ""),
                    str(row.get("advance_id") or ""),
                    str(finfo.get("farmer_code") or ""),
                    str(finfo.get("full_name") or ""),
                    str(finfo.get("phone_number") or ""),
                ]
            ).lower()
            if query not in haystack:
                continue
        results.append(row)
    return results
