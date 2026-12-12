# DairyFlow — Final Security & Verification Report

**Date:** 2026-12-12 (IST)  
**Scope:** Security permission review, two-session concurrency verification (`dairy_milk_ledger_qa`), PDF structure/content inspection, real-browser auth check, hardcoded DB test investigation, and final isolation/regression verification.  
**Rules Followed:** Zero edits to application code, `.env`, schemas, stored procedures, permissions, or pre-existing databases (`dairy_milk_ledger_test`, `dairy_milk_ledger_demo`).

---

## 1. Executive Summary

| Verification Area | Status | Summary |
|---|---|---|
| 1. 15 `PUBLIC` `EXECUTE` permissions audit | **PASS** | Explained root cause (`004` vs `005` `REVOKE` scope); confirmed low risk & no revocation performed |
| 2. Two-session concurrency tests (`dairy_milk_ledger_qa`) | **PASS (4/4 scenarios)** / **BLOCKED (verbatim script)** | Executed all 4 concurrency scenarios via `dairy_app_user` (`PASS`); verbatim `test_two_session_concurrency.py` blocked by `reset_test_db_guard()` (`farmers > 0`) |
| 3. Populated & empty-period PDF inspection | **PASS** | Verified page counts, embedded `SegoeUI` `₹` fonts, image XObjects, and exact period/financial/quality totals |
| 4. Real-browser admin login & logout | **BLOCKED** | `chrome_devtools` MCP failed (`DevToolsActivePort` ENOENT); Streamlit server started on `localhost:8505` |
| 5. Hardcoded DB integration test investigation | **PASS** | Identified `test_live_connection.py:37` hardcoding `"dairy_milk_ledger_test"` and documented configurable fix |
| 6. Final test re-run & DB isolation check | **PASS** | 69/69 offline unit tests, 4/4 read-only live integration tests, `dairy_milk_ledger_test` & `dairy_milk_ledger_demo` 100% untouched |

---

## 2. Review of the 15 `PUBLIC` `EXECUTE` Permissions (`004_guard_and_deferred_triggers.sql`)

### Findings
`005_stored_procedures.sql` (lines 1979–2002) explicitly ran `REVOKE ALL ON FUNCTION ... FROM PUBLIC` on the **23** functions defined in `005_stored_procedures.sql` (`18` procedures + `business_today()` + `4` internal helpers), then granted `EXECUTE` to `dairy_app` on **19** of them. It did **not** revoke `PUBLIC` `EXECUTE` on the **15** functions defined in `004_guard_and_deferred_triggers.sql`:
- **9 Row Guard Trigger Functions (`RETURNS TRIGGER`):** `guard_farmer_row`, `guard_animal_row`, `guard_cycle_row`, `guard_statement_row`, `guard_collection_row`, `guard_advance_row`, `guard_deduction_row`, `guard_payment_row`, `guard_adjustment_row`.
- **3 Deferred Constraint Trigger Functions (`RETURNS TRIGGER`):** `deferred_check_statement_totals`, `deferred_check_advance_integrity`, `deferred_check_statement_payments`.
- **3 Integrity Assertion Functions (`RETURNS VOID`):** `assert_statement_totals`, `assert_advance_integrity`, `assert_statement_payment_integrity`.

### Are They Required for `dairy_app_user`?
- **No direct client call is required:**
  - Trigger functions (`RETURNS TRIGGER`, 12 functions) **cannot** be invoked directly via `SELECT` in PostgreSQL (`ERROR: trigger functions can only be called as triggers`). Furthermore, all writes by `dairy_app_user` go through `SECURITY DEFINER` procedures owned by `postgres`, so triggers execute under `postgres`.
  - Assertion functions (`assert_*`, 3 functions) are read-only checks invoked internally by `deferred_check_*` triggers.
- **Risk Assessment:** **Low / Minimal risk.** Keeping them as-is does not allow `dairy_app_user` to mutate any table or bypass any guard. If strict `pg_proc` hygiene is desired later, revoking `PUBLIC` `EXECUTE` on those 15 functions as `postgres` is safe because `postgres` (owner) always retains `EXECUTE`. Per instructions, **no permissions were revoked**.

---

## 3. Two-Session Concurrency Testing (`dairy_milk_ledger_qa` Only)

### Verbatim Script Status
- `tests/database/test_two_session_concurrency.py` is **BLOCKED** from running verbatim on `dairy_milk_ledger_qa` because `reset_test_db_guard()` (lines 25–33) raises `RuntimeError` whenever `SELECT COUNT(*) FROM farmers > 0` (and `dairy_milk_ledger_qa` has existing QA rows that must not be deleted).

### Equivalent Non-Destructive Concurrency Verification on `dairy_milk_ledger_qa` (`dairy_app_user`)
All 4 concurrency scenarios from `test_two_session_concurrency.py` were executed against `dairy_milk_ledger_qa` using isolated farmers (`TEST_Conc_A`, `TEST_Conc_B`) and cycles (`2026-04-01..10`, `2026-04-11..20`):

| Scenario | Actual Result | Status |
|---|---|---|
| 1. Different farmers in the same `OPEN` cycle (`intake_collection`) | Both sessions succeeded without blocking each other | **PASS** |
| 2. `close_cycle` while another session holds `FOR SHARE` on the cycle | `close_cycle` blocked cleanly with PostgreSQL `55P03` (`lock_not_available`) | **PASS** |
| 3. Concurrent `generate_statement` for same farmer & cycle (2 threads + barrier) | Exactly 1 `OK`, 1 `ERR:23505` (`unique_violation`) | **PASS** |
| 4. Concurrent `record_payment` exceeding remaining balance (2 threads + barrier) | Exactly 1 `OK`, 1 `ERR:23514` (`check_violation`) | **PASS** |
| 5. Post-concurrency SQL integrity (`assert_advance_integrity`, `assert_statement_totals`, `assert_statement_payment_integrity`) | All rows passed with zero exceptions | **PASS** |

---

## 4. Populated & Empty-Period PDF Inspection

Generated from `dairy_milk_ledger_qa` via `build_centre_performance_data()` and `render_centre_performance_pdf()` (no code changes):

- **Populated PDF (`2026-06-01` to `2026-06-20`):**
  - Size: `233,902` bytes | Pages: `3` | Chart/Image XObjects: `5`
  - Embedded Fonts: `['AAAAAA+SegoeUI', 'AAAAAA+SegoeUI-Bold', 'AAAAAA+SegoeUI-Italic', 'Helvetica']` (`SegoeUI` supports `₹` natively)
  - Verified Totals: `53.00 L` (`6` deliveries: `23.00 L` Cow, `30.00 L` Buffalo; `37.50 L` Morning, `15.50 L` Evening), `5.65%` weighted FAT, `8.85%` weighted SNF, `₹2,618.25` gross, `₹1,300.00` deductions, `₹1,318.25` net payable, `₹1,318.25` paid, `₹0.00` pending, `2` overlapping cycles (`1` `PAID`, `1` `OPEN`), `1` `PENDING_REFUND` (`₹250.00`).
- **Empty-Period PDF (`2025-01-01` to `2025-01-05`):**
  - Size: `62,200` bytes | Pages: `2` | Chart/Image XObjects: `0` (charts cleanly omitted)
  - Embedded Fonts: `['AAAAAA+SegoeUI', 'AAAAAA+SegoeUI-Bold', 'AAAAAA+SegoeUI-Italic', 'Helvetica']`
  - Verified Empty Handling: `delivery_count=0`, `total_litres=0.0`, `weighted_avg_fat=None`, `weighted_avg_snf=None`, explicit empty-period observations rendered.
- **Note:** Automated PDF text-layer extraction via `pypdf` was `NOT TESTED` because `pypdf` is not installed in `.venv` (and package installation was prohibited).

---

## 5. Real-Browser Admin Login & Logout Testing

- **Status:** **BLOCKED**
- **Evidence:** Streamlit server was started on `http://localhost:8505` and delegated to the `browser` subagent, which reported:
  `Could not connect to Chrome via chrome_devtools MCP. Error: Could not find DevToolsActivePort for chrome at C:\Users\sreek\AppData\Local\Google\Chrome\User Data\DevToolsActivePort (ENOENT).`
- **Mitigation:** Authentication logic (empty/wrong credentials, 5-attempt / 300s lockout, unauthenticated page guard, and authenticated 10-page `AppTest` rendering) was verified via Python/`AppTest` in `DAIRYFLOW_COMPLETE_FUNCTIONAL_TEST_REPORT.md` and `tests/test_auth.py`.

---

## 6. Hardcoded Database Name in `tests/integration/test_live_connection.py`

### Finding
In [test_live_connection.py](file:///c:/Users/sreek/Desktop/milk%20centre%20collection/dairy_milk_ledger/tests/integration/test_live_connection.py#L37), line 37 hardcodes:
```python
self.assertEqual(result.database, "dairy_milk_ledger_test")
```
When `DB_NAME=dairy_milk_ledger_qa` is passed in the environment, `verify_connection()` connects to `dairy_milk_ledger_qa` and this assertion fails (`'dairy_milk_ledger_qa' != 'dairy_milk_ledger_test'`).

### Recommended Fix (Not Applied)
Import `load_db_config` from `database.config` (or read `os.getenv("DB_NAME", "dairy_milk_ledger_test")`) and assert against the configured target:
```python
expected_db = load_db_config().name
self.assertEqual(result.database, expected_db)
```
This keeps `.env` as the single source of truth while allowing `DB_NAME=...` overrides during QA runs.

---

## 7. Final Test Re-Run & Database Isolation Verification

- **Offline Unit Tests** (`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`): **69 / 69 PASS** (`6.774s`).
- **Read-Only Live Integration Tests** (`test_live_connection.py`, `test_live_analytics.py`, `test_live_analytics_ui.py` against `.env`'s default `dairy_milk_ledger_test`): **4 / 4 PASS** (`3.256s`).
- **Final Database Row Counts (Verified After All Tests):**
  - **`dairy_milk_ledger_test` (unchanged):** `farmers=22`, `animals=18`, `payment_cycles=4`, `payment_statements=28`, `milk_collections=261`, `farmer_advances=11`, `advance_deductions=8`, `advance_adjustments=3`, `statement_payments=25`.
  - **`dairy_milk_ledger_demo` (unchanged):** `0` rows across all 9 tables.
  - **`dairy_milk_ledger_qa` (QA records preserved):** `farmers=20`, `animals=15`, `payment_cycles=12`, `payment_statements=3`, `milk_collections=37`, `farmer_advances=10`, `advance_deductions=2`, `advance_adjustments=1`, `statement_payments=5`.

---

## 8. Remaining Risks & Recommendations

1. **Real-Browser Chrome DevTools Login/Logout:** Re-run in Chrome with remote debugging enabled (`chrome://inspect/#remote-debugging`) to visually confirm end-to-end cookie/session behavior in a live browser tab.
2. **Optional `pg_proc` Hygiene:** Revoking `PUBLIC` `EXECUTE` on the 15 `004_guard_and_deferred_triggers.sql` functions as `postgres` is safe and optional if you want `has_function_privilege('dairy_app_user', ...)` to match only the 19 explicitly granted routines.
3. **Make `test_live_connection.py:37` Configurable:** Use `load_db_config().name` instead of hardcoding `"dairy_milk_ledger_test"`.
