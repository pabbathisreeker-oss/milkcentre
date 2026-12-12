"""Farmers & Animals management page (DairyFlow design system)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.auth import require_auth
from app.components import (
    data_table,
    empty_state,
    inline_alert,
    kpi_card,
    page_header,
    render_detail_card,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import load_dashboard_farmers
from app.farmer_helpers import (
    filter_farmers,
    validate_animal_counts,
    validate_farmer_form,
)
from app.illustrations import JUG_EMPTY_SVG
from services.animal_service import get_animals_by_farmer, upsert_animals
from services.farmer_service import register_farmer, update_farmer


def _render_directory_tab(farmers: list[dict]) -> None:
    section(
        "Farmer Directory",
        subtitle="Search registered suppliers by name, mobile number, farmer code, or village.",
    )

    villages = sorted({str(f["village"]) for f in farmers if f.get("village")})
    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            search_query = st.text_input(
                "Search farmers",
                placeholder="Search by name, phone number, or farmer code...",
                key="farmer_search_query",
            )
        with c2:
            status_filter = st.selectbox(
                "Status",
                options=["All", "Active Only", "Inactive Only"],
                key="farmer_status_filter",
            )
        with c3:
            village_filter = st.selectbox(
                "Village",
                options=["All", *villages],
                key="farmer_village_filter",
            )

    filtered = filter_farmers(
        farmers,
        search_query=search_query,
        status_filter=status_filter,
        village_filter=village_filter,
    )

    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Matching Farmers",
            "Try clearing your search text or selecting 'All' for status and village.",
        )
        return

    df = pd.DataFrame(filtered)[
        [
            "farmer_code",
            "full_name",
            "phone_number",
            "village",
            "is_active",
            "joined_date",
            "bank_account_number",
            "ifsc_code",
            "upi_id",
        ]
    ].copy()
    df["is_active"] = df["is_active"].map(lambda v: "Active" if v else "Inactive")
    df = df.rename(
        columns={
            "farmer_code": "Code",
            "full_name": "Full Name",
            "phone_number": "Phone",
            "village": "Village",
            "is_active": "Status",
            "joined_date": "Joined",
            "bank_account_number": "Bank Account",
            "ifsc_code": "IFSC",
            "upi_id": "UPI ID",
        }
    )
    st.caption(f"Showing {len(df)} of {len(farmers)} registered farmer(s).")
    data_table(df)


def _render_details_edit_animals_tab(farmers: list[dict]) -> None:
    section(
        "Farmer Profile, Edits & Herd Counts",
        subtitle="Inspect supplier profile details, update contact/payout info, and maintain cow & buffalo counts.",
    )

    if not farmers:
        empty_state(
            JUG_EMPTY_SVG,
            "No Farmers Registered Yet",
            "Open the Register Farmer tab to onboard your first dairy supplier.",
        )
        return

    farmer_map = {
        f"{f['farmer_code']} — {f['full_name']} ({f['phone_number']})": f
        for f in farmers
    }
    selected_label = st.selectbox(
        "Select Farmer",
        options=list(farmer_map.keys()),
        key="selected_farmer_label",
    )
    farmer = farmer_map[selected_label]
    farmer_id = int(farmer["farmer_id"])

    animals_res = get_animals_by_farmer(farmer_id)
    animal_row = animals_res.data[0] if animals_res.ok and animals_res.data else None

    top_left, top_right = st.columns([4, 1])
    with top_left:
        render_detail_card(
            f"{farmer['farmer_code']} · {farmer['full_name']}",
            [
                ("Mobile", str(farmer.get("phone_number") or "—")),
                ("Village", str(farmer.get("village") or "—")),
                ("Joined Date", str(farmer.get("joined_date") or "—")),
                ("UPI ID", str(farmer.get("upi_id") or "Not set")),
            ],
            footer=f"Address: {farmer.get('address') or 'No street address on file'}",
        )
    with top_right:
        st.caption("Account Status")
        status_badge("ACTIVE" if farmer["is_active"] else "INACTIVE")

    k1, k2, k3, k4 = st.columns(4)
    cows = int(animal_row["cow_count"]) if animal_row else 0
    buffs = int(animal_row["buffalo_count"]) if animal_row else 0
    with k1:
        kpi_card("Farmer Code", str(farmer["farmer_code"]), hint="Immutable identifier", tone="blue")
    with k2:
        kpi_card("Cows", str(cows), hint="Registered cows")
    with k3:
        kpi_card("Buffaloes", str(buffs), hint="Registered buffaloes")
    with k4:
        kpi_card("Total Herd", str(cows + buffs), hint="Combined milking herd")

    if not animals_res.ok:
        render_feedback(animals_res)
    elif animal_row is None:
        inline_alert(
            "No cow/buffalo count record exists for this farmer yet. Save counts using the form on the right.",
            kind="info",
            title="Herd Record Not Set",
        )

    col_edit, col_animals = st.columns(2)

    with col_edit:
        section("Edit Farmer Details")
        with st.form(f"edit_farmer_form_{farmer_id}"):
            st.text_input(
                "Farmer Code (Immutable)", value=farmer["farmer_code"], disabled=True
            )
            full_name = st.text_input("Full Name *", value=farmer["full_name"] or "")
            phone_number = st.text_input(
                "Phone Number *", value=farmer["phone_number"] or ""
            )
            village = st.text_input("Village *", value=farmer["village"] or "")
            address = st.text_area("Address", value=farmer["address"] or "")
            st.caption("Payout Details (provide both Bank Account & IFSC if linking a bank)")
            bank_acct = st.text_input(
                "Bank Account Number", value=farmer["bank_account_number"] or ""
            )
            ifsc_code = st.text_input("IFSC Code", value=farmer["ifsc_code"] or "")
            upi_id = st.text_input("UPI ID", value=farmer["upi_id"] or "")
            is_active = st.checkbox("Active Farmer", value=bool(farmer["is_active"]))

            submitted_edit = st.form_submit_button("Save Farmer Changes", type="primary")

        if submitted_edit:
            valid, err = validate_farmer_form(
                full_name=full_name,
                phone_number=phone_number,
                village=village,
                bank_account_number=bank_acct,
                ifsc_code=ifsc_code,
            )
            if not valid:
                inline_alert(err or "Invalid farmer details.", kind="error")
            else:
                res = update_farmer(
                    farmer_id=farmer_id,
                    full_name=full_name,
                    phone_number=phone_number,
                    village=village,
                    address=address or None,
                    bank_account_number=bank_acct or None,
                    ifsc_code=ifsc_code or None,
                    upi_id=upi_id or None,
                    is_active=is_active,
                )
                if render_feedback(
                    res,
                    success_message=f"Updated farmer {res.data['full_name']} ({res.data['farmer_code']})."
                    if res.ok
                    else None,
                ):
                    st.rerun()

    with col_animals:
        section("Manage Herd Counts")
        with st.form(f"upsert_animals_form_{farmer_id}"):
            cow_count = st.number_input(
                "Cow Count",
                min_value=0,
                step=1,
                value=cows,
            )
            buffalo_count = st.number_input(
                "Buffalo Count",
                min_value=0,
                step=1,
                value=buffs,
            )
            animal_notes = st.text_area(
                "Herd Notes",
                value=(animal_row["notes"] or "") if animal_row else "",
                placeholder="Optional breed or herd notes",
            )
            submitted_animals = st.form_submit_button("Save Animal Counts", type="primary")

        if submitted_animals:
            valid_cnt, err_cnt = validate_animal_counts(
                int(cow_count), int(buffalo_count)
            )
            if not valid_cnt:
                inline_alert(err_cnt or "Invalid animal counts.", kind="error")
            else:
                res_ani = upsert_animals(
                    farmer_id=farmer_id,
                    cow_count=int(cow_count),
                    buffalo_count=int(buffalo_count),
                    notes=animal_notes or None,
                )
                if render_feedback(
                    res_ani,
                    success_message=(
                        f"Saved herd counts for {farmer['full_name']}: "
                        f"{cow_count} cow(s), {buffalo_count} buffalo(es)."
                    ),
                ):
                    st.rerun()


def _render_register_tab() -> None:
    section(
        "Register New Farmer",
        subtitle="Phone numbers are normalized to canonical 10-digit Indian mobile format.",
    )

    with st.form("register_farmer_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**1. Identity & Location**")
            full_name = st.text_input("Full Name *", placeholder="e.g., Ramesh Patel")
            phone_number = st.text_input(
                "Mobile Number *", placeholder="10-digit Indian mobile (or +91...)"
            )
            village = st.text_input("Village *", placeholder="e.g., Anandpur")
            address = st.text_area("Address", placeholder="Optional street / landmark")
        with c2:
            st.markdown("**2. Payout & Onboarding**")
            bank_acct = st.text_input("Bank Account Number", placeholder="Optional")
            ifsc_code = st.text_input("IFSC Code", placeholder="e.g., SBIN0001234")
            upi_id = st.text_input("UPI ID", placeholder="e.g., farmer@upi")
            use_custom_date = st.checkbox("Specify custom joined date", value=False)
            joined_date = st.date_input("Joined Date") if use_custom_date else None

        submitted = st.form_submit_button("Register Farmer", type="primary")

    if submitted:
        valid, err = validate_farmer_form(
            full_name=full_name,
            phone_number=phone_number,
            village=village,
            bank_account_number=bank_acct,
            ifsc_code=ifsc_code,
        )
        if not valid:
            inline_alert(err or "Please check the farmer details.", kind="error")
            return

        res = register_farmer(
            full_name=full_name,
            phone_number=phone_number,
            village=village,
            address=address or None,
            bank_account_number=bank_acct or None,
            ifsc_code=ifsc_code or None,
            upi_id=upi_id or None,
            joined_date=joined_date,
        )
        if render_feedback(
            res,
            success_message=(
                f"Registered {res.data['full_name']} with code {res.data['farmer_code']}."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def render_farmers_page() -> None:
    """Main entry point for the Farmers & Animals management page."""
    require_auth()
    page_header(
        "Farmers & Herd Registry",
        "Register dairy suppliers, update contact/payout profiles, and manage cow & buffalo counts.",
    )

    try:
        farmers = load_dashboard_farmers()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    active_count = sum(1 for f in farmers if f.get("is_active"))
    inactive_count = len(farmers) - active_count
    village_count = len({str(f["village"]) for f in farmers if f.get("village")})

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Registered Farmers", str(len(farmers)), hint="Total directory records", tone="blue")
    with k2:
        kpi_card("Active Suppliers", str(active_count), hint="Eligible for milk intake", tone="blue")
    with k3:
        kpi_card("Inactive Suppliers", str(inactive_count), hint="Paused intake")
    with k4:
        kpi_card("Villages Covered", str(village_count), hint="Unique collection routes")

    tab_dir, tab_details, tab_reg = st.tabs(
        ["Farmer Directory", "Farmer Details, Edit & Animals", "Register Farmer"]
    )
    with tab_dir:
        _render_directory_tab(farmers)
    with tab_details:
        _render_details_edit_animals_tab(farmers)
    with tab_reg:
        _render_register_tab()


render_farmers_page()
