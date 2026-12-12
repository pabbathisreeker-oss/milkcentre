"""Pure UI validation, preview math, and filtering helpers for Milk Collections."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

VALID_SHIFTS = ("MORNING", "EVENING")
VALID_MILK_TYPES = ("COW", "BUFFALO")


def compute_estimated_total(
    quantity_litres: Decimal | float | str,
    applied_rate_per_litre: Decimal | float | str,
) -> Decimal:
    """Compute ROUND(quantity_litres * applied_rate_per_litre, 2) for UI preview."""
    qty = Decimal(str(quantity_litres))
    rate = Decimal(str(applied_rate_per_litre))
    return (qty * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def validate_collection_inputs(
    *,
    farmer_id: int | None,
    collection_date: date | None,
    shift: str,
    milk_type: str,
    quantity_litres: Decimal | float | str,
    fat_percent: Decimal | float | str,
    snf_percent: Decimal | float | str,
    applied_rate_per_litre: Decimal | float | str,
    today: date | None = None,
) -> tuple[bool, str | None]:
    """Validate milk collection entry/correction fields before calling backend services."""
    if farmer_id is None or int(farmer_id) <= 0:
        return False, "Please select a valid farmer."

    if collection_date is None:
        return False, "Collection date is required."

    if today is not None and collection_date > today:
        return False, "Future-dated milk deliveries are not allowed."

    if shift not in VALID_SHIFTS:
        return False, f"Shift must be one of {VALID_SHIFTS}."

    if milk_type not in VALID_MILK_TYPES:
        return False, f"Milk type must be one of {VALID_MILK_TYPES}."

    try:
        qty = Decimal(str(quantity_litres))
        fat = Decimal(str(fat_percent))
        snf = Decimal(str(snf_percent))
        rate = Decimal(str(applied_rate_per_litre))
    except Exception:
        return False, "Quantity, FAT%, SNF%, and rate must be valid numbers."

    if qty <= 0:
        return False, "Milk quantity (litres) must be greater than zero."
    if fat <= 0:
        return False, "FAT percentage must be greater than zero."
    if snf <= 0:
        return False, "SNF percentage must be greater than zero."
    if rate < 0:
        return False, "Rate per litre cannot be negative."

    return True, None


def validate_void_inputs(
    *,
    collection_id: int | None,
    void_reason: str,
    confirmed: bool,
) -> tuple[bool, str | None]:
    """Validate void-collection confirmation and mandatory reason."""
    if collection_id is None or int(collection_id) <= 0:
        return False, "Please select a collection to void."
    if not (void_reason or "").strip():
        return False, "A reason is required to void a collection."
    if not confirmed:
        return False, "Please check the confirmation box before voiding."
    return True, None


def filter_collections(
    collections: list[dict[str, Any]],
    *,
    farmer_map: dict[int, dict[str, Any]] | None = None,
    search_query: str = "",
    start_date: date | None = None,
    end_date: date | None = None,
    milk_type: str = "All",
    shift: str = "All",
    include_voided: bool = False,
) -> list[dict[str, Any]]:
    """Filter collection records by farmer search, date range, milk type, shift, and void status."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError("Start date cannot be after end date.")

    query = (search_query or "").strip().lower()
    fmap = farmer_map or {}
    results: list[dict[str, Any]] = []

    for row in collections:
        if not include_voided and row.get("voided_at") is not None:
            continue

        if milk_type != "All" and row.get("milk_type") != milk_type:
            continue

        if shift != "All" and row.get("shift") != shift:
            continue

        cdate = row.get("collection_date")
        if cdate is not None:
            if start_date is not None and cdate < start_date:
                continue
            if end_date is not None and cdate > end_date:
                continue

        if query:
            fid = row.get("farmer_id")
            finfo = fmap.get(int(fid), {}) if fid is not None else {}
            haystack = " ".join(
                [
                    str(row.get("collection_id") or ""),
                    str(finfo.get("farmer_code") or ""),
                    str(finfo.get("full_name") or ""),
                    str(finfo.get("phone_number") or ""),
                ]
            ).lower()
            if query not in haystack:
                continue

        results.append(row)

    return results


def format_collection_label(
    row: dict[str, Any],
    farmer_map: dict[int, dict[str, Any]],
) -> str:
    """Format a concise human-readable label for a milk collection record."""
    fid = row.get("farmer_id")
    finfo = farmer_map.get(int(fid), {}) if fid is not None else {}
    fcode = finfo.get("farmer_code", f"ID:{fid}")
    fname = finfo.get("full_name", "Unknown")
    return (
        f"#{row.get('collection_id')} | {row.get('collection_date')} {row.get('shift')} | "
        f"{fcode} ({fname}) | {row.get('milk_type')} {row.get('quantity_litres')} L "
        f"@ ₹{row.get('applied_rate_per_litre')} = ₹{row.get('total_amount')}"
    )
