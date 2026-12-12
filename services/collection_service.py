"""Milk collection intake, correction, voiding, and query wrappers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from services.base import ServiceResult, call_proc_one, fetch_all


def intake_collection(
    farmer_id: int,
    collection_date: date,
    shift: str,
    milk_type: str,
    quantity_litres: Decimal | float | str,
    fat_percent: Decimal | float | str,
    snf_percent: Decimal | float | str,
    applied_rate_per_litre: Decimal | float | str,
    *,
    remarks: str | None = None,
    collected_at: datetime | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call intake_collection(...) to record a milk delivery with manual rate entry."""
    sql = """
        SELECT * FROM intake_collection(
            :p_farmer_id,
            :p_collection_date,
            :p_shift,
            :p_milk_type,
            :p_quantity_litres,
            :p_fat_percent,
            :p_snf_percent,
            :p_applied_rate_per_litre,
            :p_remarks,
            :p_collected_at
        )
    """
    return call_proc_one(
        sql,
        {
            "p_farmer_id": farmer_id,
            "p_collection_date": collection_date,
            "p_shift": shift,
            "p_milk_type": milk_type,
            "p_quantity_litres": Decimal(str(quantity_litres)),
            "p_fat_percent": Decimal(str(fat_percent)),
            "p_snf_percent": Decimal(str(snf_percent)),
            "p_applied_rate_per_litre": Decimal(str(applied_rate_per_litre)),
            "p_remarks": remarks,
            "p_collected_at": collected_at,
        },
        session=session,
    )


def correct_collection(
    collection_id: int,
    collection_date: date,
    shift: str,
    milk_type: str,
    quantity_litres: Decimal | float | str,
    fat_percent: Decimal | float | str,
    snf_percent: Decimal | float | str,
    applied_rate_per_litre: Decimal | float | str,
    *,
    remarks: str | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call correct_collection(...) to edit an unassigned or DRAFT milk collection."""
    sql = """
        SELECT * FROM correct_collection(
            :p_collection_id,
            :p_collection_date,
            :p_shift,
            :p_milk_type,
            :p_quantity_litres,
            :p_fat_percent,
            :p_snf_percent,
            :p_applied_rate_per_litre,
            :p_remarks
        )
    """
    return call_proc_one(
        sql,
        {
            "p_collection_id": collection_id,
            "p_collection_date": collection_date,
            "p_shift": shift,
            "p_milk_type": milk_type,
            "p_quantity_litres": Decimal(str(quantity_litres)),
            "p_fat_percent": Decimal(str(fat_percent)),
            "p_snf_percent": Decimal(str(snf_percent)),
            "p_applied_rate_per_litre": Decimal(str(applied_rate_per_litre)),
            "p_remarks": remarks,
        },
        session=session,
    )


def void_collection(
    collection_id: int,
    void_reason: str,
    *,
    session: Session | None = None,
) -> ServiceResult:
    """Call void_collection(...) to void an unassigned or DRAFT collection."""
    sql = """
        SELECT * FROM void_collection(
            :p_collection_id,
            :p_void_reason
        )
    """
    return call_proc_one(
        sql,
        {
            "p_collection_id": collection_id,
            "p_void_reason": void_reason,
        },
        session=session,
    )


def list_collections(
    *,
    farmer_id: int | None = None,
    include_voided: bool = False,
    session: Session | None = None,
) -> ServiceResult:
    """List milk collections with optional farmer and voided filters."""
    sql = """
        SELECT collection_id, farmer_id, payment_statement_id, collection_date,
               collected_at, shift, milk_type, quantity_litres, fat_percent,
               snf_percent, applied_rate_per_litre, total_amount, remarks,
               voided_at, void_reason
          FROM milk_collections
         WHERE (:farmer_id IS NULL OR farmer_id = :farmer_id)
           AND (:include_voided = TRUE OR voided_at IS NULL)
         ORDER BY collection_date DESC, collected_at DESC, collection_id DESC
    """
    return fetch_all(
        sql,
        {"farmer_id": farmer_id, "include_voided": include_voided},
        session=session,
    )
