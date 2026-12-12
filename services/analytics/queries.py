"""Read-only SQL data access helpers for analytics (using existing views & tables)."""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy.orm import Session

from services.base import fetch_all

_COLLECTION_NUMERIC_COLS = (
    "quantity_litres",
    "fat_percent",
    "snf_percent",
    "applied_rate_per_litre",
    "total_amount",
)

_STATEMENT_NUMERIC_COLS = (
    "total_milk_litres",
    "gross_milk_amount",
    "advance_refund_credits",
    "total_deductions",
    "net_payable_amount",
    "total_paid",
    "remaining_payable",
)

_ADVANCE_NUMERIC_COLS = (
    "principal_amount",
    "effective_principal",
    "finalized_deductions",
    "outstanding_amount",
)


def _to_dataframe(rows: list[dict], numeric_cols: tuple[str, ...]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def validate_date_range(start_date: date | None, end_date: date | None) -> None:
    """Ensure start_date is not after end_date when both are supplied."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError(
            f"Invalid date range: start_date ({start_date}) cannot be after end_date ({end_date})."
        )


def fetch_collections_df(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    farmer_id: int | None = None,
    milk_type: str | None = None,
    session: Session | None = None,
) -> pd.DataFrame:
    """Fetch non-voided milk collections joined with farmer metadata as a DataFrame."""
    validate_date_range(start_date, end_date)
    sql = """
        SELECT mc.collection_id,
               mc.farmer_id,
               f.farmer_code,
               f.full_name,
               f.village,
               mc.payment_statement_id,
               mc.collection_date,
               mc.collected_at,
               mc.shift,
               mc.milk_type,
               mc.quantity_litres,
               mc.fat_percent,
               mc.snf_percent,
               mc.applied_rate_per_litre,
               mc.total_amount
          FROM milk_collections mc
          JOIN farmers f
            ON f.farmer_id = mc.farmer_id
         WHERE mc.voided_at IS NULL
           AND (:start_date IS NULL OR mc.collection_date >= :start_date)
           AND (:end_date IS NULL OR mc.collection_date <= :end_date)
           AND (:farmer_id IS NULL OR mc.farmer_id = :farmer_id)
           AND (:milk_type IS NULL OR mc.milk_type = :milk_type)
         ORDER BY mc.collection_date ASC, mc.collected_at ASC, mc.collection_id ASC
    """
    res = fetch_all(
        sql,
        {
            "start_date": start_date,
            "end_date": end_date,
            "farmer_id": farmer_id,
            "milk_type": milk_type,
        },
        session=session,
    )
    if not res.ok:
        raise RuntimeError(res.error or "Failed to fetch milk collections for analytics.")
    df = _to_dataframe(res.data or [], _COLLECTION_NUMERIC_COLS)
    if not df.empty and "collection_date" in df.columns:
        df["collection_date"] = pd.to_datetime(df["collection_date"])
    return df


def fetch_payment_statements_df(
    *,
    cycle_id: int | None = None,
    farmer_id: int | None = None,
    session: Session | None = None,
) -> pd.DataFrame:
    """Fetch payment statements with cycle, farmer, and active paid totals."""
    sql = """
        WITH active_paid AS (
            SELECT sp.statement_id,
                   COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0) AS total_paid
              FROM statement_payments sp
             GROUP BY sp.statement_id
        )
        SELECT ps.statement_id,
               ps.cycle_id,
               pc.cycle_name,
               pc.start_date,
               pc.end_date,
               pc.status AS cycle_status,
               ps.farmer_id,
               f.farmer_code,
               f.full_name,
               f.village,
               ps.total_milk_litres,
               ps.gross_milk_amount,
               ps.advance_refund_credits,
               ps.total_deductions,
               ps.net_payable_amount,
               COALESCE(ap.total_paid, 0) AS total_paid,
               GREATEST(0, ps.net_payable_amount - COALESCE(ap.total_paid, 0)) AS remaining_payable,
               ps.payment_status,
               ps.generated_at,
               ps.finalized_at
          FROM payment_statements ps
          JOIN payment_cycles pc
            ON pc.cycle_id = ps.cycle_id
          JOIN farmers f
            ON f.farmer_id = ps.farmer_id
          LEFT JOIN active_paid ap
            ON ap.statement_id = ps.statement_id
         WHERE (:cycle_id IS NULL OR ps.cycle_id = :cycle_id)
           AND (:farmer_id IS NULL OR ps.farmer_id = :farmer_id)
         ORDER BY pc.start_date DESC, ps.statement_id DESC
    """
    res = fetch_all(
        sql,
        {"cycle_id": cycle_id, "farmer_id": farmer_id},
        session=session,
    )
    if not res.ok:
        raise RuntimeError(res.error or "Failed to fetch payment statements for analytics.")
    return _to_dataframe(res.data or [], _STATEMENT_NUMERIC_COLS)


def fetch_advance_summary_df(
    *,
    farmer_id: int | None = None,
    session: Session | None = None,
) -> pd.DataFrame:
    """Fetch derived advance balances from v_advance_balance joined with farmers."""
    sql = """
        SELECT vab.advance_id,
               vab.farmer_id,
               f.farmer_code,
               f.full_name,
               f.village,
               vab.advance_date,
               vab.advance_type,
               vab.principal_amount,
               vab.effective_principal,
               vab.finalized_deductions,
               vab.outstanding_amount,
               vab.advance_status
          FROM v_advance_balance vab
          JOIN farmers f
            ON f.farmer_id = vab.farmer_id
         WHERE (:farmer_id IS NULL OR vab.farmer_id = :farmer_id)
         ORDER BY vab.advance_date ASC, vab.advance_id ASC
    """
    res = fetch_all(sql, {"farmer_id": farmer_id}, session=session)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to fetch advance balances for analytics.")
    return _to_dataframe(res.data or [], _ADVANCE_NUMERIC_COLS)


def fetch_statement_outstanding_df(
    *,
    cycle_id: int | None = None,
    farmer_id: int | None = None,
    only_outstanding: bool = False,
    session: Session | None = None,
) -> pd.DataFrame:
    """Fetch payment statements with optional filter for unpaid remaining balances."""
    df = fetch_payment_statements_df(
        cycle_id=cycle_id,
        farmer_id=farmer_id,
        session=session,
    )
    if df.empty or not only_outstanding:
        return df
    return df[df["remaining_payable"] > 0].reset_index(drop=True)
