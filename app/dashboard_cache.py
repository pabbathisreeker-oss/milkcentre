"""Cached read-only query loaders and cache-invalidation helpers."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from services.advance_service import list_advance_balances, list_refund_states
from services.analytics.queries import (
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
)
from services.collection_service import list_collections
from services.farmer_service import list_farmers
from services.payment_service import list_cycles, list_statements


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_collections(start_date: date, end_date: date) -> pd.DataFrame:
    """Fetch non-voided collections for [start_date, end_date] in one query."""
    return fetch_collections_df(start_date=start_date, end_date=end_date)


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_statements() -> pd.DataFrame:
    """Fetch all payment statements with active paid totals in one query."""
    return fetch_payment_statements_df()


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_advances() -> pd.DataFrame:
    """Fetch derived advance balances from v_advance_balance in one query."""
    return fetch_advance_summary_df()


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_farmers(active_only: bool = False) -> list[dict[str, Any]]:
    """Fetch registered farmers in one cached read-only query."""
    res = list_farmers(active_only=active_only)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load farmers.")
    return res.data or []


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_cycles() -> list[dict[str, Any]]:
    """Fetch payment cycles in one cached read-only query."""
    res = list_cycles()
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load payment cycles.")
    return res.data or []


@st.cache_data(ttl=30, show_spinner=False)
def load_cached_collections(
    *,
    farmer_id: int | None = None,
    include_voided: bool = False,
) -> list[dict[str, Any]]:
    """Fetch collection records with filter-keyed short-TTL caching."""
    res = list_collections(farmer_id=farmer_id, include_voided=include_voided)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load collections.")
    return res.data or []


@st.cache_data(ttl=30, show_spinner=False)
def load_cached_statements(
    *,
    cycle_id: int | None = None,
    farmer_id: int | None = None,
) -> list[dict[str, Any]]:
    """Fetch payment statements with filter-keyed short-TTL caching."""
    res = list_statements(cycle_id=cycle_id, farmer_id=farmer_id)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load statements.")
    return res.data or []


@st.cache_data(ttl=30, show_spinner=False)
def load_cached_advance_balances(
    *,
    farmer_id: int | None = None,
) -> list[dict[str, Any]]:
    """Fetch derived advance balances with filter-keyed short-TTL caching."""
    res = list_advance_balances(farmer_id=farmer_id)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load advance balances.")
    return res.data or []


@st.cache_data(ttl=30, show_spinner=False)
def load_cached_refund_states(
    *,
    farmer_id: int | None = None,
) -> list[dict[str, Any]]:
    """Fetch advance refund states with filter-keyed short-TTL caching."""
    res = list_refund_states(farmer_id=farmer_id)
    if not res.ok:
        raise RuntimeError(res.error or "Failed to load refund states.")
    return res.data or []


def clear_dashboard_cache() -> None:
    """Invalidate all cached read-only queries after any write operation."""
    load_dashboard_collections.clear()
    load_dashboard_statements.clear()
    load_dashboard_advances.clear()
    load_dashboard_farmers.clear()
    load_dashboard_cycles.clear()
    load_cached_collections.clear()
    load_cached_statements.clear()
    load_cached_advance_balances.clear()
    load_cached_refund_states.clear()


def load_all_dashboard_inputs(today_ist: date) -> dict[str, Any]:
    """Load all 5 cached read-only datasets for the Dashboard."""
    start_30d = today_ist - timedelta(days=29)
    return {
        "collections_df": load_dashboard_collections(start_30d, today_ist),
        "statements_df": load_dashboard_statements(),
        "advances_df": load_dashboard_advances(),
        "farmers": load_dashboard_farmers(),
        "cycles": load_dashboard_cycles(),
    }
