"""Pure UI validation, filtering, and statement breakdown helpers (Phase 6D)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

VALID_CYCLE_STATUSES = ("OPEN", "CLOSED", "PAID")
VALID_STATEMENT_STATUSES = ("DRAFT", "FINALIZED", "PARTIALLY_PAID", "PAID")


def validate_cycle_form(
    *,
    cycle_name: str,
    start_date: date | None,
    end_date: date | None,
) -> tuple[bool, str | None]:
    """Validate payment cycle creation inputs before calling create_cycle."""
    if not (cycle_name or "").strip():
        return False, "Cycle name is required."
    if start_date is None or end_date is None:
        return False, "Start date and end date are required."
    if end_date < start_date:
        return False, "End date cannot be earlier than start date."
    return True, None


def filter_cycles(
    cycles: list[dict[str, Any]],
    *,
    status_filter: str = "All",
    search_query: str = "",
) -> list[dict[str, Any]]:
    """Filter payment cycles by status and cycle name."""
    query = (search_query or "").strip().lower()
    results: list[dict[str, Any]] = []
    for row in cycles:
        if status_filter != "All" and row.get("status") != status_filter:
            continue
        if query and query not in str(row.get("cycle_name") or "").lower():
            continue
        results.append(row)
    return results


def filter_statements(
    statements: list[dict[str, Any]],
    *,
    farmer_map: dict[int, dict[str, Any]] | None = None,
    status_filter: str = "All",
    search_query: str = "",
) -> list[dict[str, Any]]:
    """Filter payment statements by status and farmer search or statement ID."""
    query = (search_query or "").strip().lower()
    fmap = farmer_map or {}
    results: list[dict[str, Any]] = []

    for row in statements:
        if status_filter != "All" and row.get("payment_status") != status_filter:
            continue
        if query:
            fid = row.get("farmer_id")
            finfo = fmap.get(int(fid), {}) if fid is not None else {}
            haystack = " ".join(
                [
                    str(row.get("statement_id") or ""),
                    str(finfo.get("farmer_code") or ""),
                    str(finfo.get("full_name") or ""),
                    str(finfo.get("phone_number") or ""),
                ]
            ).lower()
            if query not in haystack:
                continue
        results.append(row)
    return results


def summarize_statement_collections(
    collections: list[dict[str, Any]],
    statement_id: int,
) -> dict[str, Any]:
    """Compute Cow/Buffalo breakdown and weighted FAT/SNF for a statement's collections."""
    linked = [
        r
        for r in collections
        if r.get("payment_statement_id") == statement_id and r.get("voided_at") is None
    ]
    if not linked:
        return {
            "collection_count": 0,
            "total_litres": Decimal("0.00"),
            "total_amount": Decimal("0.00"),
            "cow_litres": Decimal("0.00"),
            "cow_amount": Decimal("0.00"),
            "buffalo_litres": Decimal("0.00"),
            "buffalo_amount": Decimal("0.00"),
            "avg_fat": None,
            "avg_snf": None,
            "linked_rows": [],
        }

    total_litres = Decimal("0.00")
    total_amount = Decimal("0.00")
    cow_litres = Decimal("0.00")
    cow_amount = Decimal("0.00")
    buffalo_litres = Decimal("0.00")
    buffalo_amount = Decimal("0.00")
    weighted_fat_sum = Decimal("0")
    weighted_snf_sum = Decimal("0")

    for r in linked:
        qty = Decimal(str(r["quantity_litres"]))
        amt = Decimal(str(r["total_amount"]))
        fat = Decimal(str(r["fat_percent"]))
        snf = Decimal(str(r["snf_percent"]))

        total_litres += qty
        total_amount += amt
        weighted_fat_sum += qty * fat
        weighted_snf_sum += qty * snf

        if r.get("milk_type") == "COW":
            cow_litres += qty
            cow_amount += amt
        elif r.get("milk_type") == "BUFFALO":
            buffalo_litres += qty
            buffalo_amount += amt

    avg_fat = round(float(weighted_fat_sum / total_litres), 2) if total_litres > 0 else None
    avg_snf = round(float(weighted_snf_sum / total_litres), 2) if total_litres > 0 else None

    return {
        "collection_count": len(linked),
        "total_litres": total_litres,
        "total_amount": total_amount,
        "cow_litres": cow_litres,
        "cow_amount": cow_amount,
        "buffalo_litres": buffalo_litres,
        "buffalo_amount": buffalo_amount,
        "avg_fat": avg_fat,
        "avg_snf": avg_snf,
        "linked_rows": linked,
    }


def format_statement_label(
    stmt: dict[str, Any],
    farmer_map: dict[int, dict[str, Any]],
    cycle_map: dict[int, dict[str, Any]],
) -> str:
    """Format a readable label for a statement selectbox."""
    fid = int(stmt["farmer_id"])
    cid = int(stmt["cycle_id"])
    finfo = farmer_map.get(fid, {})
    cinfo = cycle_map.get(cid, {})
    return (
        f"Stmt #{stmt['statement_id']} | {cinfo.get('cycle_name', cid)} | "
        f"{finfo.get('farmer_code', fid)} ({finfo.get('full_name', '')}) | "
        f"Net ₹{stmt['net_payable_amount']} [{stmt['payment_status']}]"
    )
