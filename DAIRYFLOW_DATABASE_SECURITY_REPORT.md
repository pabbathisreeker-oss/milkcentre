# DairyFlow Database Security Report (Phase 2)

**Database:** `dairy_milk_ledger_test` (PostgreSQL `18.7`, `Asia/Kolkata`)  
**Scope:** Replace the PostgreSQL superuser (`postgres`) runtime login in `.env` with a least-privilege application login role (`dairy_app_user`) inheriting from `dairy_app` (`NOLOGIN`). Zero schema changes, zero record modifications, and zero credentials exposed.

---

## 1. Previous Database Connection Configuration — **PARTIAL (Hardened)**
- **Previous `.env`:** Connected as `DB_USER=postgres` (PostgreSQL superuser with `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION`, `BYPASSRLS`).
- **Backup:** Existing `.env` backed up securely outside the repository before modification.
- **Updated `.env`:** `DB_USER=dairy_app_user` with a newly generated unique password; `.gitignore` excludes `.env`, and `.env.example` retains only placeholder values.

## 2. New PostgreSQL Role Architecture — **PASS**
- `postgres`: Remains database administrator / owner of all 9 dairy tables, 2 views, and 19 public routines.
- `dairy_app`: Remains `NOLOGIN` (`rolsuper=False`, `rolinherit=True`, `rolcreatedb=False`, `rolcreaterole=False`, `rolcanlogin=False`, `rolreplication=False`, `rolbypassrls=False`).
- `dairy_app_user`: Created with `LOGIN` and `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT`, member of `dairy_app`.

## 3. Role Membership Verification — **PASS**
- Verified via `pg_roles` and `pg_auth_members`:
  - `dairy_app` has `rolcanlogin = False`.
  - `dairy_app_user` has `rolcanlogin = True` and all privileged flags `False`.
  - Membership: `dairy_app_user` → `dairy_app` (`[('dairy_app', 'dairy_app_user')]`), no duplicate or administrative memberships.
  - Database `CONNECT` on `dairy_milk_ledger_test` = `True`; schema `public` `USAGE` = `True`; `PUBLIC` `CREATE` on `public` schema = `False`.

## 4. Permission Audit (`dairy_app_user`) — **PASS**

| Operation | Expected | Observed Result | Status |
|---|---|---|---|
| Connect to PostgreSQL (`dairy_milk_ledger_test`) | Allowed | Connected as `dairy_app_user` | **PASS** |
| `SELECT` on all 9 dairy tables (`farmers`, `animals`, `payment_cycles`, `payment_statements`, `milk_collections`, `farmer_advances`, `advance_deductions`, `statement_payments`, `advance_adjustments`) | Allowed | All 9 queried (`22`, `18`, `4`, `28`, `261`, `11`, `8`, `25`, `3` rows) | **PASS** |
| `SELECT` on both views (`v_advance_balance`, `v_refund_state`) | Allowed | Both queried (`11`, `3` rows) | **PASS** |
| `EXECUTE` `business_today()` | Allowed | Returned `2026-12-12` | **PASS** |
| `EXECUTE` approved `SECURITY DEFINER` procedure (`register_farmer`) | Allowed | Entered procedure body (validation `22023`, not `42501`) | **PASS** |
| Direct `INSERT` into `farmers` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| Direct `UPDATE` on `farmers` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| Direct `DELETE` on `farmers` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| `DROP TABLE farmers` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| `ALTER TABLE farmers` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| `CREATE DATABASE` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| `CREATE ROLE` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |
| `SET ROLE postgres` | Denied | Denied (`SQLSTATE 42501`) | **PASS** |

## 5. Stored Procedure Security Verification — **PASS**
- All 18 business procedures (`register_farmer`, `update_farmer`, `upsert_animals`, `intake_collection`, `correct_collection`, `void_collection`, `generate_statement`, `recalculate_draft`, `delete_draft`, `finalize_statement`, `record_payment`, `reverse_payment`, `issue_advance`, `cancel_advance`, `record_adjustment`, `create_cycle`, `close_cycle`, `settle_cycle`):
  - Owned by `postgres`.
  - Configured with `SECURITY DEFINER` (`prosecdef = True`).
  - Pinned `proconfig = ['search_path=public, pg_temp', 'TimeZone=Asia/Kolkata']`.
  - `PUBLIC` `EXECUTE` privilege revoked (`pub_exec = False`); granted exclusively to `dairy_app`.
- `PUBLIC` has no `CREATE` privilege on schema `public` (`False`), preventing search-path object shadowing.

## 6. Application Connection Test — **PASS**
- `database.verify_connection()` as `dairy_app_user` returned `ok=True`, `database='dairy_milk_ledger_test'`, `timezone='Asia/Kolkata'`, `select_one=1`.
- All 10 authenticated Streamlit pages (`dashboard.py`, `farmers.py`, `collections.py`, `payment_cycles.py`, `statements.py`, `payments.py`, `advances.py`, `analytics.py`, `centre_report.py`, `system_status.py`) rendered cleanly via `AppTest` under `dairy_app_user` with zero exceptions.

## 7. Admin / Application Security Boundary — **PASS**
- DairyFlow's web login (`app/auth.py`, `.env` `APP_USERNAME` + `APP_PASSWORD_HASH`) is decoupled from PostgreSQL roles.
- Verified via `AppTest` that `dairy_app_user`, `DB_PASSWORD`, and DSN strings never appear in Streamlit page output, sidebar status pills, or logs.

## 8. Regression Test Results — **PASS (Read-Only Scope)**
- **Offline Unit Tests** (`unittest discover -s tests -v`): **65/65 passed** (`3.490s`), including `test_timezone_phase1.py`.
- **Read-Only Live Integration Tests** (`test_live_connection.py`, `test_live_analytics.py`, `test_live_analytics_ui.py`): **4/4 passed** (`1.875s`) under `dairy_app_user`.
- **Write-Performing Live Integration Suites:** **NOT TESTED** against `dairy_milk_ledger_test` to preserve existing dairy records (requires an isolated test DB such as `dairy_milk_ledger_demo` if write integration testing is desired).

## 9. Previous Audit Exit-Code Investigation — **RESOLVED (Catalog Query Typo, Not a DB Error)**
- The earlier read-only inspection exited with code `1` due to `psycopg2.errors.UndefinedTable: relation "information_schema.role_table_grantees" does not exist`.
- PostgreSQL's `information_schema` exposes granted table privileges via `information_schema.table_privileges`, not `role_table_grantees`.
- Re-running with `information_schema.table_privileges` exited with code `0` and confirmed all 14 expected `SELECT` (plus leftover `admin_users` `INSERT`/`UPDATE`) grants and all 19 `EXECUTE` grants on `dairy_app`. It had zero impact on the application.

## 10. Remaining Security Concerns — **PARTIAL (Low Risk)**
1. **Leftover `admin_users` table:** `dairy_app` still holds `SELECT, INSERT, UPDATE` on the unused `admin_users` table from an earlier auth iteration (`.env` Argon2id auth does not use it).
2. **PostgreSQL `PUBLIC` `CONNECT` default:** By default in PostgreSQL, `PUBLIC` can connect to `dairy_milk_ledger_test` (even though `dairy_app_user` is the only active app login).
3. **Write-procedure integration coverage under `dairy_app_user`:** Full end-to-end write procedures were verified for `EXECUTE` entry without modifying data; full write-commit cycles were not run on the populated `dairy_milk_ledger_test` database.
