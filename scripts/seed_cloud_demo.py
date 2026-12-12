"""Populate a brand-new empty Neon Cloud Demo database with 100% fictional expo data.

Safety guards:
- Requires --confirm-cloud-demo flag.
- Refuses to run if DB_HOST is localhost/127.0.0.1 (unless --allow-local is passed).
- Refuses to run if the target database already has any farmers (farmers > 0).
- Uses ONLY approved stored procedures via the Python service layer.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import text

from database.config import load_db_config
from database.session import get_session
from services import (
    advance_service,
    animal_service,
    collection_service,
    farmer_service,
    payment_service,
)

DEMO_FARMERS = [
    ("Demo Farmer 01 (Aarav)", "9000000001", "Greenfield", 3, 2),
    ("Demo Farmer 02 (Bhavna)", "9000000002", "Meadowvale", 2, 3),
    ("Demo Farmer 03 (Chetan)", "9000000003", "Sunridge", 4, 1),
    ("Demo Farmer 04 (Divya)", "9000000004", "Riverbend", 1, 4),
    ("Demo Farmer 05 (Eshan)", "9000000005", "Greenfield", 5, 0),
    ("Demo Farmer 06 (Farah)", "9000000006", "Meadowvale", 0, 5),
    ("Demo Farmer 07 (Gaurav)", "9000000007", "Sunridge", 2, 2),
    ("Demo Farmer 08 (Hema)", "9000000008", "Riverbend", 3, 1),
    ("Demo Farmer 09 (Ishaan)", "9000000009", "Greenfield", 2, 1),
    ("Demo Farmer 10 (Jaya)", "9000000010", "Meadowvale", 1, 2),
]


def seed_cloud_demo(*, allow_local: bool = False) -> None:
    cfg = load_db_config()
    if not allow_local and cfg.host.lower() in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError(
            f"Refusing to seed local database '{cfg.name}' on {cfg.host}. "
            "Set DB_HOST/DB_NAME to your Neon cloud demo database."
        )

    with get_session() as s:
        existing = s.execute(text("SELECT COUNT(*) FROM farmers")).scalar() or 0
        if existing > 0:
            raise RuntimeError(
                f"Target database '{cfg.name}' is not empty (farmers={existing}). Aborting."
            )
        today: date = s.execute(text("SELECT business_today()")).scalar()

    # 1. Register 10 fictional farmers and animal counts
    farmer_ids: list[int] = []
    for name, phone, village, cows, buffaloes in DEMO_FARMERS:
        res = farmer_service.register_farmer(
            name, phone, village, joined_date=today - timedelta(days=45)
        )
        assert res.ok, f"register_farmer failed for {name}: {res.error}"
        fid = int(res.data["farmer_id"])
        farmer_ids.append(fid)
        ares = animal_service.upsert_animals(fid, cows, buffaloes)
        assert ares.ok, f"upsert_animals failed for {name}: {ares.error}"

    # 2. Create 2 non-overlapping payment cycles:
    #    Cycle 1 (closed & settled): [today-15 .. today-6]
    #    Cycle 2 (active OPEN):      [today-5  .. today+4]
    c1_start, c1_end = today - timedelta(days=15), today - timedelta(days=6)
    c2_start, c2_end = today - timedelta(days=5), today + timedelta(days=4)
    c1 = payment_service.create_cycle("Expo Demo Cycle 1 (Settled)", c1_start, c1_end)
    c2 = payment_service.create_cycle("Expo Demo Cycle 2 (Active)", c2_start, c2_end)
    assert c1.ok and c2.ok, f"create_cycle failed: {c1.error} / {c2.error}"
    c1_id = int(c1.data["cycle_id"])

    # 3. Record realistic morning/evening Cow & Buffalo collections across Cycle 1 & Cycle 2
    void_target_id: int | None = None
    for day_offset in range(0, 10):
        cdate = c1_start + timedelta(days=day_offset)
        for idx, fid in enumerate(farmer_ids[:8]):
            is_buf = idx % 2 == 1
            mtype = "BUFFALO" if is_buf else "COW"
            fat = "6.8" if is_buf else "4.1"
            snf = "9.1" if is_buf else "8.5"
            rate = "58.50" if is_buf else "39.00"
            qty_m = f"{8.0 + (idx % 4) * 1.5:.2f}"
            qty_e = f"{6.5 + (idx % 3) * 1.25:.2f}"
            r1 = collection_service.intake_collection(
                fid, cdate, "MORNING", mtype, qty_m, fat, snf, rate, remarks="Expo demo morning"
            )
            r2 = collection_service.intake_collection(
                fid, cdate, "EVENING", mtype, qty_e, fat, snf, rate, remarks="Expo demo evening"
            )
            assert r1.ok and r2.ok
            if day_offset == 2 and idx == 7:
                void_target_id = int(r2.data["collection_id"])

    if void_target_id is not None:
        vres = collection_service.void_collection(void_target_id, "Demo sample spill correction")
        assert vres.ok

    # Active Cycle 2 collections (up to business_today())
    active_days = max(1, (today - c2_start).days + 1)
    for day_offset in range(active_days):
        cdate = c2_start + timedelta(days=day_offset)
        if cdate > today:
            continue
        for idx, fid in enumerate(farmer_ids):
            is_buf = idx % 2 == 1
            mtype = "BUFFALO" if is_buf else "COW"
            fat = "7.0" if is_buf else "4.3"
            snf = "9.2" if is_buf else "8.6"
            rate = "60.00" if is_buf else "40.00"
            r1 = collection_service.intake_collection(
                fid, cdate, "MORNING", mtype, "9.50", fat, snf, rate, remarks="Expo active morning"
            )
            assert r1.ok

    # 4. Issue FIFO advances (older + newer) & 1 excess-recovery refund example
    adv1 = advance_service.issue_advance(
        farmer_ids[0], "CASH_ADVANCE", "600.00", advance_date=c1_start, notes="Demo advance 1 (older)"
    )
    adv2 = advance_service.issue_advance(
        farmer_ids[0], "CATTLE_FEED", "700.00", advance_date=c1_start + timedelta(days=2), notes="Demo advance 2 (newer)"
    )
    adv3 = advance_service.issue_advance(
        farmer_ids[1], "VETERINARY", "900.00", advance_date=c1_start + timedelta(days=1), notes="Demo vet advance"
    )
    adv4 = advance_service.issue_advance(
        farmer_ids[2], "CASH_ADVANCE", "1500.00", advance_date=today, notes="Demo active cycle advance"
    )
    assert adv1.ok and adv2.ok and adv3.ok and adv4.ok

    # 5. Generate & finalize Cycle 1 statements, close Cycle 1, record payments & settle Cycle 1
    stmt_ids: list[tuple[int, str]] = []
    for fid in farmer_ids[:8]:
        st_res = payment_service.generate_statement(c1_id, fid)
        assert st_res.ok, f"generate_statement failed: {st_res.error}"
        sid = int(st_res.data["statement_id"])
        fin_res = payment_service.finalize_statement(sid)
        assert fin_res.ok, f"finalize_statement failed: {fin_res.error}"
        stmt_ids.append((sid, str(fin_res.data["net_payable_amount"])))

    cl_res = payment_service.close_cycle(c1_id)
    assert cl_res.ok, f"close_cycle failed: {cl_res.error}"

    for idx, (sid, net_str) in enumerate(stmt_ids):
        if float(net_str) <= 0:
            continue
        mode = "UPI" if idx % 2 == 0 else "BANK_TRANSFER"
        pay_res = payment_service.record_payment(
            sid, net_str, mode, payment_date=today, transaction_reference=f"EXPO-DEMO-{sid:03d}"
        )
        assert pay_res.ok, f"record_payment failed: {pay_res.error}"

    stl_res = payment_service.settle_cycle(c1_id)
    assert stl_res.ok, f"settle_cycle failed: {stl_res.error}"

    # 6. Record 1 overstated advance adjustment to showcase PENDING_REFUND in UI & PDF
    adj_res = advance_service.record_adjustment(
        int(adv1.data["advance_id"]), "-150.00", "Demo overstated advance refund example"
    )
    assert adj_res.ok, f"record_adjustment failed: {adj_res.error}"

    print(
        f"Cloud demo seeded successfully in '{cfg.name}': "
        f"{len(farmer_ids)} fictional farmers, 2 cycles (1 PAID, 1 OPEN), "
        f"{len(stmt_ids)} settled statements, FIFO advances, and 1 refund example."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed fictional expo demo data into an empty cloud DB.")
    parser.add_argument("--confirm-cloud-demo", action="store_true", help="Required safety confirmation flag.")
    parser.add_argument("--allow-local", action="store_true", help="Allow seeding localhost (disabled by default).")
    args = parser.parse_args()
    if not args.confirm_cloud_demo:
        raise SystemExit("Refusing to run without --confirm-cloud-demo.")
    seed_cloud_demo(allow_local=args.allow_local)
