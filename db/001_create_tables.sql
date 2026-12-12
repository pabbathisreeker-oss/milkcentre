-- 001_create_tables.sql
-- Stage 3A: tables, columns, primary keys, foreign keys, and CHECK constraints.
-- PostgreSQL 14+
-- Safe to run repeatedly in order on the same database.

BEGIN;

-- Business-calendar date helper: always uses India Standard Time.
CREATE OR REPLACE FUNCTION business_today()
RETURNS DATE
LANGUAGE SQL
STABLE
AS $$
    SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date;
$$;

-- Separate sequence for human-readable farmer codes.
-- It deliberately does not use MAX()+1 and is independent of farmer_id.
CREATE SEQUENCE IF NOT EXISTS farmer_code_seq
    AS BIGINT
    START WITH 1
    INCREMENT BY 1
    MINVALUE 1
    NO CYCLE;

CREATE TABLE IF NOT EXISTS farmers (
    farmer_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_code VARCHAR(20) NOT NULL UNIQUE
        DEFAULT ('F' || LPAD(nextval('farmer_code_seq')::text, 6, '0')),
    full_name TEXT NOT NULL,
    phone_number VARCHAR(10) NOT NULL UNIQUE
        CHECK (phone_number ~ '^[6-9][0-9]{9}$'),
    village TEXT NOT NULL,
    address TEXT,
    bank_account_number VARCHAR(30),
    ifsc_code VARCHAR(15),
    upi_id VARCHAR(100),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    joined_date DATE NOT NULL DEFAULT business_today(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT farmers_bank_ifsc_pair_chk
        CHECK (
            (bank_account_number IS NULL AND ifsc_code IS NULL)
            OR
            (bank_account_number IS NOT NULL AND ifsc_code IS NOT NULL)
        ),
    CONSTRAINT farmers_ifsc_format_chk
        CHECK (
            ifsc_code IS NULL
            OR ifsc_code ~ '^[A-Z]{4}0[A-Z0-9]{6}$'
        )
);

CREATE TABLE IF NOT EXISTS animals (
    animal_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_id BIGINT NOT NULL UNIQUE
        REFERENCES farmers(farmer_id) ON DELETE RESTRICT,
    cow_count INTEGER NOT NULL DEFAULT 0 CHECK (cow_count >= 0),
    buffalo_count INTEGER NOT NULL DEFAULT 0 CHECK (buffalo_count >= 0),
    notes TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS payment_cycles (
    cycle_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_name VARCHAR(60) NOT NULL UNIQUE,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    status VARCHAR(15) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'CLOSED', 'PAID')),
    closed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT payment_cycles_date_range_chk
        CHECK (end_date >= start_date),
    CONSTRAINT payment_cycles_closed_at_chk
        CHECK (
            (status = 'OPEN' AND closed_at IS NULL)
            OR
            (status IN ('CLOSED', 'PAID') AND closed_at IS NOT NULL)
        ),
    CONSTRAINT payment_cycles_no_overlap_excl
        EXCLUDE USING gist (
            daterange(start_date, end_date, '[]') WITH &&
        )
);

CREATE TABLE IF NOT EXISTS payment_statements (
    statement_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id BIGINT NOT NULL
        REFERENCES payment_cycles(cycle_id) ON DELETE RESTRICT,
    farmer_id BIGINT NOT NULL
        REFERENCES farmers(farmer_id) ON DELETE RESTRICT,
    total_milk_litres NUMERIC(10,2) NOT NULL CHECK (total_milk_litres > 0),
    gross_milk_amount NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (gross_milk_amount >= 0),
    advance_refund_credits NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (advance_refund_credits >= 0),
    total_deductions NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (total_deductions >= 0),
    net_payable_amount NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (net_payable_amount >= 0),
    payment_status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (payment_status IN ('DRAFT', 'FINALIZED', 'PARTIALLY_PAID', 'PAID')),
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finalized_at TIMESTAMPTZ,

    CONSTRAINT payment_statements_cycle_farmer_uq UNIQUE (cycle_id, farmer_id),
    CONSTRAINT payment_statements_id_farmer_uq UNIQUE (statement_id, farmer_id),
    CONSTRAINT payment_statements_net_chk
        CHECK (
            net_payable_amount =
            gross_milk_amount + advance_refund_credits - total_deductions
        ),
    CONSTRAINT payment_statements_finalized_at_chk
        CHECK (
            (payment_status = 'DRAFT' AND finalized_at IS NULL)
            OR
            (payment_status <> 'DRAFT' AND finalized_at IS NOT NULL)
        )
);

CREATE TABLE IF NOT EXISTS milk_collections (
    collection_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_id BIGINT NOT NULL
        REFERENCES farmers(farmer_id) ON DELETE RESTRICT,
    payment_statement_id BIGINT,
    collection_date DATE NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    shift VARCHAR(10) NOT NULL CHECK (shift IN ('MORNING', 'EVENING')),
    milk_type VARCHAR(10) NOT NULL CHECK (milk_type IN ('COW', 'BUFFALO')),
    quantity_litres NUMERIC(8,2) NOT NULL CHECK (quantity_litres > 0),
    fat_percent NUMERIC(4,2) NOT NULL CHECK (fat_percent > 0),
    snf_percent NUMERIC(4,2) NOT NULL CHECK (snf_percent > 0),
    applied_rate_per_litre NUMERIC(8,2) NOT NULL
        CHECK (applied_rate_per_litre >= 0),
    total_amount NUMERIC(12,2) NOT NULL CHECK (total_amount >= 0),
    remarks TEXT,
    voided_at TIMESTAMPTZ,
    void_reason TEXT,

    CONSTRAINT milk_collections_statement_farmer_fk
        FOREIGN KEY (payment_statement_id, farmer_id)
        REFERENCES payment_statements(statement_id, farmer_id)
        ON DELETE RESTRICT,
    CONSTRAINT milk_collections_amount_chk
        CHECK (
            total_amount = ROUND(quantity_litres * applied_rate_per_litre, 2)
        ),
    CONSTRAINT milk_collections_void_pair_chk
        CHECK (
            (voided_at IS NULL AND void_reason IS NULL)
            OR
            (voided_at IS NOT NULL
             AND void_reason IS NOT NULL
             AND BTRIM(void_reason) <> ''
             AND payment_statement_id IS NULL)
        )
);

CREATE TABLE IF NOT EXISTS farmer_advances (
    advance_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_id BIGINT NOT NULL
        REFERENCES farmers(farmer_id) ON DELETE RESTRICT,
    advance_date DATE NOT NULL DEFAULT business_today(),
    advance_type VARCHAR(20) NOT NULL
        CHECK (advance_type IN ('CASH_ADVANCE', 'CATTLE_FEED', 'VETERINARY', 'OTHER')),
    principal_amount NUMERIC(12,2) NOT NULL CHECK (principal_amount > 0),
    is_cancelled BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TIMESTAMPTZ,
    cancel_reason TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT farmer_advances_id_farmer_uq UNIQUE (advance_id, farmer_id),
    CONSTRAINT farmer_advances_cancellation_chk
        CHECK (
            (is_cancelled = FALSE AND cancelled_at IS NULL AND cancel_reason IS NULL)
            OR
            (is_cancelled = TRUE
             AND cancelled_at IS NOT NULL
             AND cancel_reason IS NOT NULL
             AND BTRIM(cancel_reason) <> '')
        )
);

CREATE TABLE IF NOT EXISTS advance_deductions (
    deduction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_id BIGINT NOT NULL,
    advance_id BIGINT NOT NULL,
    statement_id BIGINT NOT NULL,
    deduction_amount NUMERIC(12,2) NOT NULL CHECK (deduction_amount > 0),
    deducted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT advance_deductions_advance_farmer_fk
        FOREIGN KEY (advance_id, farmer_id)
        REFERENCES farmer_advances(advance_id, farmer_id)
        ON DELETE RESTRICT,
    CONSTRAINT advance_deductions_statement_farmer_fk
        FOREIGN KEY (statement_id, farmer_id)
        REFERENCES payment_statements(statement_id, farmer_id)
        ON DELETE RESTRICT,
    CONSTRAINT advance_deductions_advance_statement_uq
        UNIQUE (advance_id, statement_id)
);

CREATE TABLE IF NOT EXISTS statement_payments (
    payment_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    statement_id BIGINT NOT NULL
        REFERENCES payment_statements(statement_id) ON DELETE RESTRICT,
    payment_date DATE NOT NULL DEFAULT business_today(),
    paid_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    amount_paid NUMERIC(12,2) NOT NULL CHECK (amount_paid > 0),
    payment_mode VARCHAR(20) NOT NULL
        CHECK (payment_mode IN ('CASH', 'BANK_TRANSFER', 'UPI')),
    transaction_reference VARCHAR(100),
    notes TEXT,
    is_reversed BOOLEAN NOT NULL DEFAULT FALSE,
    reversed_at TIMESTAMPTZ,
    reversal_reason TEXT,

    CONSTRAINT statement_payments_reversal_chk
        CHECK (
            (is_reversed = FALSE
             AND reversed_at IS NULL
             AND reversal_reason IS NULL)
            OR
            (is_reversed = TRUE
             AND reversed_at IS NOT NULL
             AND reversal_reason IS NOT NULL
             AND BTRIM(reversal_reason) <> '')
        )
);

CREATE TABLE IF NOT EXISTS advance_adjustments (
    adjustment_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    farmer_id BIGINT NOT NULL,
    advance_id BIGINT NOT NULL,
    adjustment_amount NUMERIC(12,2) NOT NULL CHECK (adjustment_amount < 0),
    reason TEXT NOT NULL CHECK (BTRIM(reason) <> ''),
    excess_recovered_amount NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (excess_recovered_amount >= 0),
    refund_statement_id BIGINT,
    adjusted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT advance_adjustments_advance_farmer_fk
        FOREIGN KEY (advance_id, farmer_id)
        REFERENCES farmer_advances(advance_id, farmer_id)
        ON DELETE RESTRICT,
    CONSTRAINT advance_adjustments_refund_statement_farmer_fk
        FOREIGN KEY (refund_statement_id, farmer_id)
        REFERENCES payment_statements(statement_id, farmer_id)
        ON DELETE RESTRICT,
    CONSTRAINT advance_adjustments_refund_link_chk
        CHECK (refund_statement_id IS NULL OR excess_recovered_amount > 0)
);

-- Only one active DRAFT statement per farmer across all cycles.
CREATE UNIQUE INDEX IF NOT EXISTS payment_statements_one_draft_per_farmer_uq
    ON payment_statements (farmer_id)
    WHERE payment_status = 'DRAFT';

COMMIT;
