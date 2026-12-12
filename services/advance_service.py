"""Farmer advance, cancellation, and excess-recovery adjustment wrappers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from services.base import ServiceResult, call_proc_one, fetch_all


def issue_advance(
    farmer_id: int,
    advance_type: str,
    principal_amount: Decimal | float | str,
    *,
    advance_date: date | None = None,
    notes: str | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call issue_advance(...) to record a new farmer advance and recalculate any DRAFT."""
    sql = """
        SELECT * FROM issue_advance(
            :p_farmer_id,
            :p_advance_type,
            :p_principal_amount,
            :p_advance_date,
            :p_notes
        )
    """
    return call_proc_one(
        sql,
        {
            "p_farmer_id": farmer_id,
            "p_advance_type": advance_type,
            "p_principal_amount": Decimal(str(principal_amount)),
            "p_advance_date": advance_date,
            "p_notes": notes,
        },
        session=session,
    )


def cancel_advance(
    advance_id: int,
    cancel_reason: str,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Call cancel_advance(...) to cancel an advance that has no deductions/adjustments."""
    sql = "SELECT * FROM cancel_advance(:p_advance_id, :p_cancel_reason)"
    return call_proc_one(
        sql,
        {"p_advance_id": advance_id, "p_cancel_reason": cancel_reason},
        session=session,
    )


def record_adjustment(
    advance_id: int,
    adjustment_amount: Decimal | float | str,
    reason: str,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Call record_adjustment(...) to record a negative advance correction and refund."""
    sql = """
        SELECT * FROM record_adjustment(
            :p_advance_id,
            :p_adjustment_amount,
            :p_reason
        )
    """
    return call_proc_one(
        sql,
        {
            "p_advance_id": advance_id,
            "p_adjustment_amount": Decimal(str(adjustment_amount)),
            "p_reason": reason,
        },
        session=session,
    )


def list_advance_balances(
    *, farmer_id: int | None = None, session: Session | None = None
) -> ServiceResult:
    """Read derived advance balances from v_advance_balance."""
    sql = """
        SELECT advance_id, farmer_id, advance_date, advance_type,
               principal_amount, effective_principal, finalized_deductions,
               outstanding_amount, advance_status
          FROM v_advance_balance
         WHERE (:farmer_id IS NULL OR farmer_id = :farmer_id)
         ORDER BY advance_date ASC, advance_id ASC
    """
    return fetch_all(sql, {"farmer_id": farmer_id}, session=session)


def list_refund_states(
    *, farmer_id: int | None = None, session: Session | None = None
) -> ServiceResult:
    """Read derived excess-recovery refund states from v_refund_state."""
    sql = """
        SELECT adjustment_id, farmer_id, advance_id,
               excess_recovered_amount, refund_statement_id, refund_state
          FROM v_refund_state
         WHERE (:farmer_id IS NULL OR farmer_id = :farmer_id)
         ORDER BY adjustment_id ASC
    """
    return fetch_all(sql, {"farmer_id": farmer_id}, session=session)
