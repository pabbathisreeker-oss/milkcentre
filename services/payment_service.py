"""Payment cycle, payment statement, and statement payment wrappers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from services.base import ServiceResult, call_proc_one, call_proc_void, fetch_all


def create_cycle(
    cycle_name: str,
    start_date: date,
    end_date: date,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Call create_cycle(...) to create a non-overlapping centre-wide payment cycle."""
    sql = """
        SELECT * FROM create_cycle(
            :p_cycle_name,
            :p_start_date,
            :p_end_date
        )
    """
    return call_proc_one(
        sql,
        {
            "p_cycle_name": cycle_name,
            "p_start_date": start_date,
            "p_end_date": end_date,
        },
        session=session,
    )


def close_cycle(
    cycle_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call close_cycle(...) to transition an OPEN cycle to CLOSED."""
    sql = "SELECT * FROM close_cycle(:p_cycle_id)"
    return call_proc_one(sql, {"p_cycle_id": cycle_id}, session=session)


def settle_cycle(
    cycle_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call settle_cycle(...) to transition a CLOSED cycle to PAID."""
    sql = "SELECT * FROM settle_cycle(:p_cycle_id)"
    return call_proc_one(sql, {"p_cycle_id": cycle_id}, session=session)


def generate_statement(
    cycle_id: int, farmer_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call generate_statement(...) to create a DRAFT statement with FIFO deductions."""
    sql = "SELECT * FROM generate_statement(:p_cycle_id, :p_farmer_id)"
    return call_proc_one(
        sql,
        {"p_cycle_id": cycle_id, "p_farmer_id": farmer_id},
        session=session,
    )


def recalculate_draft(
    statement_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call recalculate_draft(...) to recompute a DRAFT statement's totals and FIFO."""
    sql = "SELECT * FROM recalculate_draft(:p_statement_id)"
    return call_proc_one(sql, {"p_statement_id": statement_id}, session=session)


def delete_draft(
    statement_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call delete_draft(...) to remove a DRAFT statement and release its links."""
    sql = "SELECT delete_draft(:p_statement_id)"
    return call_proc_void(sql, {"p_statement_id": statement_id}, session=session)


def finalize_statement(
    statement_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Call finalize_statement(...) to finalize a DRAFT (or mark PAID if net is 0)."""
    sql = "SELECT * FROM finalize_statement(:p_statement_id)"
    return call_proc_one(sql, {"p_statement_id": statement_id}, session=session)


def record_payment(
    statement_id: int,
    amount_paid: Decimal | float | str,
    payment_mode: str,
    *,
    payment_date: date | None = None,
    transaction_reference: str | None = None,
    notes: str | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call record_payment(...) to record a partial or full payment against a statement."""
    sql = """
        SELECT * FROM record_payment(
            :p_statement_id,
            :p_amount_paid,
            :p_payment_mode,
            :p_payment_date,
            :p_transaction_reference,
            :p_notes
        )
    """
    return call_proc_one(
        sql,
        {
            "p_statement_id": statement_id,
            "p_amount_paid": Decimal(str(amount_paid)),
            "p_payment_mode": payment_mode,
            "p_payment_date": payment_date,
            "p_transaction_reference": transaction_reference,
            "p_notes": notes,
        },
        session=session,
    )


def reverse_payment(
    payment_id: int,
    reversal_reason: str,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Call reverse_payment(...) to reverse a payment while statement is PARTIALLY_PAID."""
    sql = "SELECT * FROM reverse_payment(:p_payment_id, :p_reversal_reason)"
    return call_proc_one(
        sql,
        {"p_payment_id": payment_id, "p_reversal_reason": reversal_reason},
        session=session,
    )


def list_cycles(*, session: Session | None = None) -> ServiceResult:
    """List all payment cycles ordered newest first."""
    sql = """
        SELECT cycle_id, cycle_name, start_date, end_date, status, closed_at, created_at
          FROM payment_cycles
         ORDER BY start_date DESC
    """
    return fetch_all(sql, session=session)


def list_statements(
    *,
    cycle_id: int | None = None,
    farmer_id: int | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """List payment statements with optional cycle and farmer filters."""
    sql = """
        SELECT statement_id, cycle_id, farmer_id, total_milk_litres,
               gross_milk_amount, advance_refund_credits, total_deductions,
               net_payable_amount, payment_status, generated_at, finalized_at
          FROM payment_statements
         WHERE (:cycle_id IS NULL OR cycle_id = :cycle_id)
           AND (:farmer_id IS NULL OR farmer_id = :farmer_id)
         ORDER BY statement_id DESC
    """
    return fetch_all(
        sql,
        {"cycle_id": cycle_id, "farmer_id": farmer_id},
        session=session,
    )


def list_statement_payments(
    statement_id: int, *, session: Session | None = None
) -> ServiceResult:
    """List all payment and reversal records for a statement."""
    sql = """
        SELECT payment_id, statement_id, payment_date, paid_at, amount_paid,
               payment_mode, transaction_reference, notes, is_reversed,
               reversed_at, reversal_reason
          FROM statement_payments
         WHERE statement_id = :statement_id
         ORDER BY payment_id ASC
    """
    return fetch_all(sql, {"statement_id": statement_id}, session=session)
