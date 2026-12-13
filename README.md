# DairyFlow — Dairy Collection Centre Milk Quality & Payment Ledger

**DairyFlow** is a full-stack **Dairy Collection Centre Management System** built with **Python, Streamlit, SQLAlchemy, PostgreSQL, Pandas, NumPy, Matplotlib, Seaborn, and ReportLab**.

It replaces manual paper ledgers at milk collection centres with an auditable, concurrency-safe PostgreSQL backend and a clean Admin web interface for farmer registration, morning/evening milk intake, payment cycles, itemised farmer statements, FIFO advance recovery, payments, analytics, and downloadable PDF performance reports.

---

## Key Features

- **Admin-Only Authentication:** Session-based login powered by **Argon2id** password hashing (`APP_USERNAME` / `APP_PASSWORD_HASH`), server-side 5-attempt lockout (5 minutes), and idle session timeout.
- **Farmer & Herd Management:** Register farmers with canonical 10-digit Indian mobile validation (`+91` normalization), update profiles (`farmer_code` immutable), and track cow/buffalo counts.
- **Morning & Evening Milk Collections:** Manual rate-per-litre entry per delivery (`total_amount = ROUND(quantity_litres * applied_rate_per_litre, 2)`), FAT & SNF quality tracking, multiple deliveries per shift, collection correction, and auditable voiding.
- **Non-Overlapping Payment Cycles:** `OPEN` → `CLOSED` → `PAID` lifecycle enforced at the database level with PostgreSQL exclusion constraints (`daterange` GiST).
- **Itemised Farmer Statements:** `DRAFT` → `FINALIZED` → `PARTIALLY_PAID` → `PAID` workflow, with automatic draft recalculation and immutability once finalized.
- **Strict FIFO Advances & Excess-Recovery Refunds:** Issue advances (`CASH_ADVANCE`, `CATTLE_FEED`, `VETERINARY`, `OTHER`), recover oldest-first (`advance_date ASC, advance_id ASC`), cancel unused advances, and track overstated advance adjustments (`v_refund_state`).
- **Payments & Reversals:** Record full or multiple partial payments (`CASH`, `BANK_TRANSFER`, `UPI`) and reverse payments only while a statement is `PARTIALLY_PAID`.
- **Analytics & Centre Performance PDF:** Interactive daily/monthly trends, Cow vs Buffalo comparisons, quantity-weighted FAT/SNF analysis, farmer rankings, CSV exports, and an 8-section downloadable **Centre Performance Report** PDF.

---

## Architecture & Database Design

DairyFlow uses a **9-table normalized PostgreSQL schema (3NF)** with strict privilege separation:

- **Tables (`db/001_create_tables.sql`):** `farmers`, `animals`, `payment_cycles`, `payment_statements`, `milk_collections`, `farmer_advances`, `advance_deductions`, `statement_payments`, `advance_adjustments`
- **Indexes & Views (`db/002_create_indexes.sql`, `db/003_create_views.sql`):** `v_advance_balance`, `v_refund_state`
- **Integrity Guards (`db/004_guard_and_deferred_triggers.sql`):** Row-level immutability triggers (`guard_*_row`) and `DEFERRABLE INITIALLY DEFERRED` cross-table financial assertions
- **Stored Procedures (`db/005_stored_procedures.sql`):** 18 `SECURITY DEFINER` business procedures + `business_today()` (`Asia/Kolkata`)
- **Least-Privilege Access:** The application connects as `dairy_app_user` (member of `dairy_app`), which has `SELECT` on tables/views and `EXECUTE` on the 19 public routines—**no direct `INSERT`, `UPDATE`, `DELETE`, or DDL privileges**.

---

## Project Structure

```text
dairy_milk_ledger/
├── streamlit_app.py              # Main Streamlit entrypoint & page router
├── requirements.txt              # Python dependencies
├── packages.txt                  # System packages for Linux (fonts-dejavu-core for ₹ PDF glyph)
├── .env.example                  # Environment variable template
├── .streamlit/config.toml        # Streamlit theme & server config
├── app/
│   ├── auth.py                   # Argon2id authentication & server-side lockout
│   ├── components.py             # Shared UI components & INR formatting
│   ├── dashboard_cache.py        # @st.cache_data(ttl=30) read-only loaders
│   ├── theme.py                  # Central CSS design system
│   └── pages/                    # Landing, Login, Dashboard, & 9 operational/reporting pages
├── database/
│   ├── config.py                 # .env / env / st.secrets loader (supports Neon DB_SSLMODE)
│   ├── engine.py                 # SQLAlchemy engine & verify_connection()
│   └── session.py                # Safe session context manager
├── db/
│   ├── 001_create_tables.sql
│   ├── 002_create_indexes.sql
│   ├── 003_create_views.sql
│   ├── 004_guard_and_deferred_triggers.sql
│   └── 005_stored_procedures.sql
├── services/                     # Python wrappers for all 18 PostgreSQL procedures + analytics/PDF
├── scripts/
│   ├── make_password_hash.py     # Generate Argon2id hash for APP_PASSWORD_HASH
│   └── seed_cloud_demo.py        # Seed fictional demo data into an empty cloud DB
└── tests/                        # Offline unit tests & live integration tests
```

---

## Local Setup Instructions

### 1. Prerequisites
- Python **3.11+**
- PostgreSQL **14+** (tested on PostgreSQL 18)

### 2. Clone & Create Virtual Environment
```powershell
git clone https://github.com/pabbathisreeker-oss/milkcentre.git
cd milkcentre
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(On Linux/macOS: `source .venv/bin/activate`)*

### 3. Create & Migrate PostgreSQL Database
Create a database with timezone `Asia/Kolkata`, then run migrations `001` through `005` in order:
```powershell
psql -U postgres -h localhost -d postgres -c "CREATE DATABASE dairy_milk_ledger_test;"
psql -U postgres -h localhost -d postgres -c "ALTER DATABASE dairy_milk_ledger_test SET TimeZone TO 'Asia/Kolkata';"

psql -U postgres -h localhost -d dairy_milk_ledger_test -v ON_ERROR_STOP=1 -f db/001_create_tables.sql
psql -U postgres -h localhost -d dairy_milk_ledger_test -v ON_ERROR_STOP=1 -f db/002_create_indexes.sql
psql -U postgres -h localhost -d dairy_milk_ledger_test -v ON_ERROR_STOP=1 -f db/003_create_views.sql
psql -U postgres -h localhost -d dairy_milk_ledger_test -v ON_ERROR_STOP=1 -f db/004_guard_and_deferred_triggers.sql
psql -U postgres -h localhost -d dairy_milk_ledger_test -v ON_ERROR_STOP=1 -f db/005_stored_procedures.sql
```

Create a restricted application login (`dairy_app_user` inheriting `dairy_app`):
```sql
CREATE ROLE dairy_app_user WITH LOGIN PASSWORD 'your_strong_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT;
GRANT dairy_app TO dairy_app_user;
```

### 4. Configure `.env`
Copy `.env.example` to `.env` and fill in your values:
```powershell
Copy-Item .env.example .env
```
Generate your Argon2id admin password hash:
```powershell
python scripts/make_password_hash.py
```
Paste the generated `$argon2id$...` hash into `.env` as `APP_PASSWORD_HASH`.

### 5. Run the Application
```powershell
streamlit run streamlit_app.py
```

---

## Cloud Deployment (Neon PostgreSQL + Streamlit Community Cloud)

1. **Neon PostgreSQL:**
   - Create a Neon project/database and run `db/001` through `db/005` in order.
   - Set timezone (`ALTER DATABASE neondb SET TimeZone TO 'Asia/Kolkata';`).
   - Create a non-superuser role `dairy_app_user` and run `GRANT dairy_app TO dairy_app_user;`.
   - Optionally seed fictional demo data into the empty cloud database:
     ```powershell
     python scripts/seed_cloud_demo.py --confirm-cloud-demo
     ```

2. **Streamlit Community Cloud:**
   - Connect your GitHub repository (`main` branch, entrypoint `streamlit_app.py`).
   - Add your **Secrets** (TOML format) under **App Settings → Secrets**:
     ```toml
     DB_HOST = "your-neon-host.neon.tech"
     DB_PORT = "5432"
     DB_NAME = "neondb"
     DB_USER = "dairy_app_user"
     DB_PASSWORD = "your_dairy_app_user_password"
     DB_SSLMODE = "require"

     APP_USERNAME = "admin"
     APP_PASSWORD_HASH = "$argon2id$v=19$..."
     ```

---

## Running Tests

Run the offline unit test suite (no database connection required):
```powershell
python -m unittest discover -s tests -v
```
