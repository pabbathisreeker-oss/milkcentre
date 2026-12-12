"""Milk Collection Management page (DairyFlow design system + fast entry)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pandas as pd
import streamlit as st

from app.analytics_helpers import get_ist_today, get_ist_today_and_shift
from app.auth import require_auth
from app.collection_helpers import (
    VALID_MILK_TYPES,
    VALID_SHIFTS,
    compute_estimated_total,
    filter_collections,
    format_collection_label,
    validate_collection_inputs,
    validate_void_inputs,
)
from app.components import (
    DEFAULT_MILK_SVG,
    data_table,
    empty_state,
    format_inr,
    inline_alert,
    kpi_card,
    page_header,
    render_detail_card,
    render_feedback,
    section,
    status_badge,
)
from app.dashboard_cache import (
    load_cached_collections,
    load_dashboard_collections,
    load_dashboard_farmers,
)
from app.illustrations import JUG_EMPTY_SVG
from app.theme import TOKENS
from services.animal_service import get_animals_by_farmer
from services.collection_service import (
    correct_collection,
    intake_collection,
    void_collection,
)


def _sort_farmers_by_frequency(
    active_farmers: list[dict], today_ist
) -> list[dict]:
    """Order active farmers with most frequent recent suppliers first."""
    try:
        recent_df = load_dashboard_collections(today_ist - timedelta(days=29), today_ist)
        counts = (
            recent_df["farmer_id"].value_counts().to_dict()
            if not recent_df.empty
            else {}
        )
    except Exception:
        counts = {}

    return sorted(
        active_farmers,
        key=lambda f: (-int(counts.get(int(f["farmer_id"]), 0)), str(f.get("farmer_code", ""))),
    )


def _default_milk_type_for_farmer(farmer_id: int) -> str:
    """Pick COW or BUFFALO based on the farmer's herd counts."""
    res = get_animals_by_farmer(farmer_id)
    if res.ok and res.data:
        row = res.data[0]
        if int(row.get("buffalo_count") or 0) > int(row.get("cow_count") or 0):
            return "BUFFALO"
    return "COW"


def _render_entry_tab(active_farmers: list[dict]) -> None:
    section(
        "Record Milk Collection",
        subtitle="Frequent suppliers appear first; shift and milk type prefill from IST time & herd.",
    )

    if not active_farmers:
        empty_state(
            JUG_EMPTY_SVG,
            "No Active Farmers Found",
            "Register or activate a farmer in Farmers before recording deliveries.",
        )
        return

    today_ist, default_shift = get_ist_today_and_shift()
    ordered_farmers = _sort_farmers_by_frequency(active_farmers, today_ist)
    farmer_options = {
        f"{f['farmer_code']} — {f['full_name']} ({f['phone_number']})": f
        for f in ordered_farmers
    }

    # Clear numeric fields cleanly if flagged by a prior successful save
    if st.session_state.pop("_intake_clear_numbers", False):
        for k in ("intake_qty", "intake_fat", "intake_snf", "intake_rate", "intake_remarks"):
            st.session_state.pop(k, None)

    with st.container(border=True):
        selected_label = st.selectbox(
            "Farmer *",
            options=list(farmer_options.keys()),
            key="intake_farmer_select",
        )
        farmer = farmer_options[selected_label]
        farmer_id = int(farmer["farmer_id"])

        # Auto-select milk type when farmer selection changes
        if st.session_state.get("_intake_last_farmer_id") != farmer_id:
            st.session_state["_intake_last_farmer_id"] = farmer_id
            st.session_state["intake_milk_type"] = _default_milk_type_for_farmer(farmer_id)

        c1, c2, c3 = st.columns(3)
        with c1:
            collection_date = st.date_input(
                "Collection Date *",
                value=today_ist,
                max_value=today_ist,
                key="intake_date",
            )
        with c2:
            shift = st.selectbox(
                "Shift *",
                options=list(VALID_SHIFTS),
                index=list(VALID_SHIFTS).index(default_shift),
                key="intake_shift",
            )
        with c3:
            milk_type = st.selectbox(
                "Milk Type *",
                options=list(VALID_MILK_TYPES),
                key="intake_milk_type",
            )

        q1, q2, q3, q4 = st.columns(4)
        with q1:
            quantity_litres = st.number_input(
                "Quantity (Litres) *",
                min_value=0.0,
                value=0.0,
                step=0.50,
                format="%.2f",
                key="intake_qty",
            )
        with q2:
            fat_percent = st.number_input(
                "FAT (%) *",
                min_value=0.0,
                value=0.0,
                step=0.10,
                format="%.2f",
                key="intake_fat",
            )
        with q3:
            snf_percent = st.number_input(
                "SNF (%) *",
                min_value=0.0,
                value=0.0,
                step=0.10,
                format="%.2f",
                key="intake_snf",
            )
        with q4:
            applied_rate = st.number_input(
                "Manual Rate (₹/Litre) *",
                min_value=0.0,
                value=0.0,
                step=0.50,
                format="%.2f",
                key="intake_rate",
            )

        remarks = st.text_input(
            "Remarks (Optional)",
            placeholder="e.g., Morning pour",
            key="intake_remarks",
        )

        est_total = compute_estimated_total(quantity_litres, applied_rate)
        p_col, btn_col = st.columns([2.2, 1], vertical_alignment="center")
        with p_col:
            st.markdown(
                f'<div style="background:{TOKENS["sky"]};border:1px solid {TOKENS["border"]};'
                f'border-radius:12px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;">'
                f'<span style="font-size:13px;font-weight:600;color:{TOKENS["muted"]};">'
                f'LIVE TOTAL ({farmer["farmer_code"]} · {milk_type})</span>'
                f'<span class="df-num" style="font-size:20px;font-weight:700;color:{TOKENS["ink"]};">'
                f'{format_inr(est_total)}</span></div>',
                unsafe_allow_html=True,
            )
        with btn_col:
            submit_clicked = st.button(
                "Save Milk Collection",
                type="primary",
                use_container_width=True,
                key="intake_submit_btn",
            )

    if submit_clicked:
        valid, err = validate_collection_inputs(
            farmer_id=farmer_id,
            collection_date=collection_date,
            shift=shift,
            milk_type=milk_type,
            quantity_litres=quantity_litres,
            fat_percent=fat_percent,
            snf_percent=snf_percent,
            applied_rate_per_litre=applied_rate,
            today=get_ist_today(),
        )
        if not valid:
            inline_alert(err or "Please check the collection details.", kind="error")
            return

        res = intake_collection(
            farmer_id=farmer_id,
            collection_date=collection_date,
            shift=shift,
            milk_type=milk_type,
            quantity_litres=Decimal(f"{quantity_litres:.2f}"),
            fat_percent=Decimal(f"{fat_percent:.2f}"),
            snf_percent=Decimal(f"{snf_percent:.2f}"),
            applied_rate_per_litre=Decimal(f"{applied_rate:.2f}"),
            remarks=remarks or None,
        )
        if render_feedback(
            res,
            success_message=(
                f"Saved Collection #{res.data['collection_id']} for "
                f"{farmer['farmer_code']} ({farmer['full_name']}): "
                f"{res.data['quantity_litres']} L {res.data['milk_type']} "
                f"@ {format_inr(res.data['applied_rate_per_litre'])}/L = {format_inr(res.data['total_amount'])}."
                if res.ok
                else None
            ),
        ):
            st.session_state["last_saved_collection"] = res.data
            st.session_state["_intake_clear_numbers"] = True
            st.toast(f"Collection #{res.data['collection_id']} saved ({format_inr(res.data['total_amount'])})")
            st.rerun()


def _render_directory_tab(farmer_map: dict[int, dict]) -> None:
    section(
        "Collection Directory",
        subtitle="Filter deliveries by farmer, date range, milk type, shift, or voided status.",
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
        with c1:
            search_query = st.text_input(
                "Search farmer or collection ID",
                placeholder="Farmer name, code, phone, or #ID...",
                key="coll_search_query",
            )
        with c2:
            milk_type_filter = st.selectbox(
                "Milk Type", options=["All", *VALID_MILK_TYPES], key="coll_milk_filter"
            )
        with c3:
            shift_filter = st.selectbox(
                "Shift", options=["All", *VALID_SHIFTS], key="coll_shift_filter"
            )
        with c4:
            include_voided = st.checkbox(
                "Include voided", value=False, key="coll_include_voided"
            )

        d1, d2 = st.columns(2)
        today_ist = get_ist_today()
        with d1:
            start_date = st.date_input(
                "From Date",
                value=today_ist - timedelta(days=30),
                key="coll_start_date",
            )
        with d2:
            end_date = st.date_input("To Date", value=today_ist, key="coll_end_date")

    try:
        collections = load_cached_collections(include_voided=include_voided)
        filtered = filter_collections(
            collections,
            farmer_map=farmer_map,
            search_query=search_query,
            start_date=start_date,
            end_date=end_date,
            milk_type=milk_type_filter,
            shift=shift_filter,
            include_voided=include_voided,
        )
    except (ValueError, RuntimeError) as exc:
        inline_alert(str(exc), kind="error")
        return

    if not filtered:
        empty_state(
            JUG_EMPTY_SVG,
            "No Collection Records Found",
            "Adjust your date window, shift, or search query to view deliveries.",
        )
        return

    active_rows = [r for r in filtered if r.get("voided_at") is None]
    total_litres = sum(Decimal(str(r["quantity_litres"])) for r in active_rows)
    total_amount = sum(Decimal(str(r["total_amount"])) for r in active_rows)

    k1, k2, k3 = st.columns(3)
    with k1:
        kpi_card("Records Shown", str(len(filtered)), hint="Matching current filters", tone="blue")
    with k2:
        kpi_card("Active Litres", f"{total_litres:,.2f} L", hint="Excludes voided entries", tone="blue")
    with k3:
        kpi_card("Active Value", format_inr(total_amount), hint="Gross milk value")

    table_rows = []
    for r in filtered:
        finfo = farmer_map.get(int(r["farmer_id"]), {})
        table_rows.append(
            {
                "ID": int(r["collection_id"]),
                "Date": str(r["collection_date"]),
                "Shift": str(r["shift"]),
                "Farmer Code": finfo.get("farmer_code", ""),
                "Farmer Name": finfo.get("full_name", ""),
                "Milk Type": str(r["milk_type"]),
                "Litres": float(r["quantity_litres"]),
                "FAT %": float(r["fat_percent"]),
                "SNF %": float(r["snf_percent"]),
                "Rate": format_inr(r["applied_rate_per_litre"]),
                "Total": format_inr(r["total_amount"]),
                "Status": "Voided" if r["voided_at"] is not None else "Active",
                "Remarks": r["remarks"] or "",
            }
        )

    data_table(
        pd.DataFrame(table_rows),
        formats={"Litres": "%.2f", "FAT %": "%.2f", "SNF %": "%.2f"},
    )


def _render_correct_tab(farmer_map: dict[int, dict]) -> None:
    section(
        "Correct Existing Collection",
        subtitle="Allowed only on unassigned collections or collections linked to a DRAFT statement.",
    )
    editable = load_cached_collections(include_voided=False)

    if not editable:
        empty_state(
            DEFAULT_MILK_SVG,
            "No Active Collections Available",
            "Only non-voided milk collection records can be corrected.",
        )
        return

    labels = {format_collection_label(r, farmer_map): r for r in editable}
    selected_label = st.selectbox(
        "Select Collection to Correct",
        options=list(labels.keys()),
        key="correct_select",
    )
    row = labels[selected_label]
    finfo = farmer_map.get(int(row["farmer_id"]), {})

    render_detail_card(
        f"Collection #{row['collection_id']} · Current Record",
        [
            ("Farmer (Immutable)", f"{finfo.get('farmer_code', '')} — {finfo.get('full_name', '')}"),
            ("Statement ID", str(row["payment_statement_id"] or "Unassigned")),
            ("Current Qty / Rate", f"{row['quantity_litres']} L @ {format_inr(row['applied_rate_per_litre'])}/L"),
            ("Current Total", format_inr(row["total_amount"])),
        ],
        footer="Collections linked to FINALIZED, PARTIALLY_PAID, or PAID statements are locked by PostgreSQL.",
    )

    with st.form(f"correct_collection_form_{row['collection_id']}"):
        c1, c2, c3 = st.columns(3)
        today_ist = get_ist_today()
        with c1:
            new_date = st.date_input(
                "Collection Date *",
                value=row["collection_date"],
                max_value=today_ist,
            )
        with c2:
            new_shift = st.selectbox(
                "Shift *",
                options=list(VALID_SHIFTS),
                index=list(VALID_SHIFTS).index(row["shift"]),
            )
        with c3:
            new_milk_type = st.selectbox(
                "Milk Type *",
                options=list(VALID_MILK_TYPES),
                index=list(VALID_MILK_TYPES).index(row["milk_type"]),
            )

        q1, q2, q3, q4 = st.columns(4)
        with q1:
            new_qty = st.number_input(
                "Quantity (Litres) *",
                min_value=0.01,
                value=float(row["quantity_litres"]),
                step=0.50,
                format="%.2f",
            )
        with q2:
            new_fat = st.number_input(
                "FAT (%) *",
                min_value=0.01,
                value=float(row["fat_percent"]),
                step=0.10,
                format="%.2f",
            )
        with q3:
            new_snf = st.number_input(
                "SNF (%) *",
                min_value=0.01,
                value=float(row["snf_percent"]),
                step=0.10,
                format="%.2f",
            )
        with q4:
            new_rate = st.number_input(
                "Manual Rate (₹/Litre) *",
                min_value=0.00,
                value=float(row["applied_rate_per_litre"]),
                step=0.50,
                format="%.2f",
            )

        new_remarks = st.text_input("Remarks", value=row["remarks"] or "")
        confirm_edit = st.checkbox(
            "I confirm these corrected collection values are accurate.",
            value=False,
        )
        submitted = st.form_submit_button("Update Collection", type="primary")

    if submitted:
        if not confirm_edit:
            inline_alert("Please confirm the correction before submitting.", kind="error")
            return

        valid, err = validate_collection_inputs(
            farmer_id=int(row["farmer_id"]),
            collection_date=new_date,
            shift=new_shift,
            milk_type=new_milk_type,
            quantity_litres=new_qty,
            fat_percent=new_fat,
            snf_percent=new_snf,
            applied_rate_per_litre=new_rate,
            today=get_ist_today(),
        )
        if not valid:
            inline_alert(err or "Invalid collection values.", kind="error")
            return

        res = correct_collection(
            collection_id=int(row["collection_id"]),
            collection_date=new_date,
            shift=new_shift,
            milk_type=new_milk_type,
            quantity_litres=Decimal(f"{new_qty:.2f}"),
            fat_percent=Decimal(f"{new_fat:.2f}"),
            snf_percent=Decimal(f"{new_snf:.2f}"),
            applied_rate_per_litre=Decimal(f"{new_rate:.2f}"),
            remarks=new_remarks or None,
        )
        if render_feedback(
            res,
            success_message=(
                f"Updated Collection #{res.data['collection_id']}: "
                f"{res.data['quantity_litres']} L @ {format_inr(res.data['applied_rate_per_litre'])}/L "
                f"= {format_inr(res.data['total_amount'])}."
                if res.ok
                else None
            ),
        ):
            st.rerun()


def _render_void_tab(farmer_map: dict[int, dict]) -> None:
    section(
        "Void Milk Collection",
        subtitle="Voiding preserves the historical record for audit while removing it from statement totals.",
    )
    voidable = load_cached_collections(include_voided=False)

    if not voidable:
        empty_state(
            DEFAULT_MILK_SVG,
            "No Active Collections Available",
            "There are no non-voided milk collections available to void.",
        )
        return

    labels = {format_collection_label(r, farmer_map): r for r in voidable}
    selected_label = st.selectbox(
        "Select Collection to Void",
        options=list(labels.keys()),
        key="void_select",
    )
    row = labels[selected_label]
    finfo = farmer_map.get(int(row["farmer_id"]), {})

    render_detail_card(
        f"Collection #{row['collection_id']} · Selected for Voiding",
        [
            ("Farmer", f"{finfo.get('farmer_code', '')} — {finfo.get('full_name', '')}"),
            ("Date / Shift", f"{row['collection_date']} ({row['shift']})"),
            ("Milk Type & Qty", f"{row['milk_type']} · {row['quantity_litres']} L"),
            ("Total Value", f"{format_inr(row['total_amount'])} (@ {format_inr(row['applied_rate_per_litre'])}/L)"),
        ],
        footer=f"FAT: {row['fat_percent']}% | SNF: {row['snf_percent']}% | Statement: {row['payment_statement_id'] or 'Unassigned'}",
    )

    inline_alert(
        "Voided collections remain visible when 'Include voided' is checked and cannot be un-voided.",
        kind="error",
        title="Irreversible Audit Action",
    )

    st.markdown('<div class="df-destructive-zone">', unsafe_allow_html=True)
    with st.form(f"void_collection_form_{row['collection_id']}"):
        void_reason = st.text_input(
            "Reason for Voiding *",
            placeholder="e.g., Duplicate entry or wrong farmer selected",
        )
        confirm_void = st.checkbox(
            "I confirm voiding this collection record (records are preserved as voided and never deleted).",
            value=False,
        )
        submitted = st.form_submit_button("Void Collection")
    st.markdown("</div>", unsafe_allow_html=True)

    if submitted:
        valid, err = validate_void_inputs(
            collection_id=int(row["collection_id"]),
            void_reason=void_reason,
            confirmed=confirm_void,
        )
        if not valid:
            inline_alert(err or "Please provide a reason and confirm.", kind="error")
            return

        res = void_collection(
            collection_id=int(row["collection_id"]),
            void_reason=void_reason,
        )
        if render_feedback(
            res,
            success_message=f"Collection #{row['collection_id']} has been voided.",
        ):
            st.rerun()


def render_collections_page() -> None:
    """Main entry point for the Milk Collection Management page."""
    require_auth()
    page_header(
        "Milk Collections",
        "Record morning/evening deliveries, inspect intake history, correct provisional records, or void mistakes.",
    )

    try:
        all_farmers = load_dashboard_farmers()
    except RuntimeError as exc:
        inline_alert(str(exc), kind="error")
        return

    active_farmers = [f for f in all_farmers if f.get("is_active")]
    farmer_map = {int(f["farmer_id"]): f for f in all_farmers}

    tab_entry, tab_dir, tab_corr, tab_void = st.tabs(
        [
            "Record Collection",
            "Collection Directory",
            "Correct Collection",
            "Void Collection",
        ]
    )
    with tab_entry:
        _render_entry_tab(active_farmers)
    with tab_dir:
        _render_directory_tab(farmer_map)
    with tab_corr:
        _render_correct_tab(farmer_map)
    with tab_void:
        _render_void_tab(farmer_map)


render_collections_page()
