"""Animal herd-count management wrappers."""

from __future__ import annotations

from sqlalchemy.orm import Session

from services.base import ServiceResult, call_proc_one, fetch_all


def upsert_animals(
    farmer_id: int,
    cow_count: int,
    buffalo_count: int,
    *,
    notes: str | None = None,
    session: Session | None = None,
) -> ServiceResult:
    """Call upsert_animals(...) to insert or update a farmer's cow and buffalo counts."""
    sql = """
        SELECT * FROM upsert_animals(
            :p_farmer_id,
            :p_cow_count,
            :p_buffalo_count,
            :p_notes
        )
    """
    return call_proc_one(
        sql,
        {
            "p_farmer_id": farmer_id,
            "p_cow_count": cow_count,
            "p_buffalo_count": buffalo_count,
            "p_notes": notes,
        },
        session=session,
    )


def get_animals_by_farmer(
    farmer_id: int, *, session: Session | None = None
) -> ServiceResult:
    """Fetch the herd-count record for a farmer, if any."""
    sql = """
        SELECT animal_record_id, farmer_id, cow_count, buffalo_count, notes, updated_at
          FROM animals
         WHERE farmer_id = :farmer_id
    """
    return fetch_all(sql, {"farmer_id": farmer_id}, session=session)
