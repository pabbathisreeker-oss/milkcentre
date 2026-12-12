"""Farmer registration, profile updates, and read queries."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from services.base import ServiceResult, call_proc_one, fetch_all


def register_farmer(
    full_name: str,
    phone_number: str,
    village: str,
    *,
    address: str | None = None,
    bank_account_number: str | None = None,
    ifsc_code: str | None = None,
    upi_id: str | None = None,
    joined_date: date | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call register_farmer(...) to normalize phone, generate farmer_code, and insert."""
    sql = """
        SELECT * FROM register_farmer(
            :p_full_name,
            :p_phone_number,
            :p_village,
            :p_address,
            :p_bank_account_number,
            :p_ifsc_code,
            :p_upi_id,
            :p_joined_date
        )
    """
    return call_proc_one(
        sql,
        {
            "p_full_name": full_name,
            "p_phone_number": phone_number,
            "p_village": village,
            "p_address": address,
            "p_bank_account_number": bank_account_number,
            "p_ifsc_code": ifsc_code,
            "p_upi_id": upi_id,
            "p_joined_date": joined_date,
        },
        session=session,
    )


def update_farmer(
    farmer_id: int,
    full_name: str,
    phone_number: str,
    village: str,
    *,
    address: str | None = None,
    bank_account_number: str | None = None,
    ifsc_code: str | None = None,
    upi_id: str | None = None,
    is_active: bool = True,
    session: Session | None = None,
) -> ServiceResult:
    """Call update_farmer(...) keeping farmer_code immutable and revalidating phone."""
    sql = """
        SELECT * FROM update_farmer(
            :p_farmer_id,
            :p_full_name,
            :p_phone_number,
            :p_village,
            :p_address,
            :p_bank_account_number,
            :p_ifsc_code,
            :p_upi_id,
            :p_is_active
        )
    """
    return call_proc_one(
        sql,
        {
            "p_farmer_id": farmer_id,
            "p_full_name": full_name,
            "p_phone_number": phone_number,
            "p_village": village,
            "p_address": address,
            "p_bank_account_number": bank_account_number,
            "p_ifsc_code": ifsc_code,
            "p_upi_id": upi_id,
            "p_is_active": is_active,
        },
        session=session,
    )


def list_farmers(
    *, active_only: bool = False, session: Session | None = None
) -> ServiceResult:
    """List farmers ordered by farmer_code."""
    sql = """
        SELECT farmer_id, farmer_code, full_name, phone_number, village,
               address, bank_account_number, ifsc_code, upi_id,
               is_active, joined_date, created_at, updated_at
          FROM farmers
         WHERE (:active_only = FALSE OR is_active = TRUE)
         ORDER BY farmer_code ASC
    """
    return fetch_all(sql, {"active_only": active_only}, session=session)
