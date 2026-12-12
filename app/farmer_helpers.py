"""Pure UI validation, formatting, and filtering helpers for Farmer & Animal pages."""

from __future__ import annotations

import re
from typing import Any

_INDIAN_PHONE_RE = re.compile(r"^[6-9][0-9]{9}$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def normalize_phone_input(raw_phone: str) -> str:
    """Strip spaces, hyphens, parentheses, and optional +91/91 prefix."""
    cleaned = re.sub(r"[\s\-\(\)]+", "", raw_phone or "")
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif len(cleaned) == 12 and cleaned.startswith("91"):
        cleaned = cleaned[2:]
    return cleaned


def validate_farmer_form(
    *,
    full_name: str,
    phone_number: str,
    village: str,
    bank_account_number: str = "",
    ifsc_code: str = "",
) -> tuple[bool, str | None]:
    """Validate farmer registration/edit inputs before calling stored procedures."""
    if not (full_name or "").strip():
        return False, "Full name is required."

    normalized_phone = normalize_phone_input(phone_number)
    if not _INDIAN_PHONE_RE.match(normalized_phone):
        return (
            False,
            "Phone number must be a valid 10-digit Indian mobile number (starting with 6–9).",
        )

    if not (village or "").strip():
        return False, "Village is required."

    acct = (bank_account_number or "").strip()
    ifsc = (ifsc_code or "").strip().upper()
    if bool(acct) != bool(ifsc):
        return (
            False,
            "Bank account number and IFSC code must either both be provided or both be left blank.",
        )

    if ifsc and not _IFSC_RE.match(ifsc):
        return (
            False,
            "IFSC code must be 11 characters (e.g., SBIN0001234: 4 letters, 0, then 6 alphanumeric characters).",
        )

    return True, None


def validate_animal_counts(cow_count: int, buffalo_count: int) -> tuple[bool, str | None]:
    """Validate non-negative integer cow and buffalo counts."""
    if cow_count is None or buffalo_count is None:
        return False, "Cow and buffalo counts are required."
    if cow_count < 0 or buffalo_count < 0:
        return False, "Cow and buffalo counts cannot be negative."
    return True, None


def filter_farmers(
    farmers: list[dict[str, Any]],
    *,
    search_query: str = "",
    status_filter: str = "All",
    village_filter: str = "All",
) -> list[dict[str, Any]]:
    """Filter farmers by search text (code/name/phone), active status, and village."""
    query = (search_query or "").strip().lower()
    results: list[dict[str, Any]] = []

    for row in farmers:
        is_active = bool(row.get("is_active", True))
        if status_filter == "Active Only" and not is_active:
            continue
        if status_filter == "Inactive Only" and is_active:
            continue

        if village_filter != "All" and (row.get("village") or "") != village_filter:
            continue

        if query:
            haystack = " ".join(
                [
                    str(row.get("farmer_code") or ""),
                    str(row.get("full_name") or ""),
                    str(row.get("phone_number") or ""),
                ]
            ).lower()
            if query not in haystack:
                continue

        results.append(row)

    return results
