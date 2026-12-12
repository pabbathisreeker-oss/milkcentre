-- 005_stored_procedures.sql
-- Stage 3C: Stored procedures, internal locking/FIFO helpers, and role permissions.
-- Requires Stage 3A (001, 002, 003) and Stage 3B (004) to have been run.
-- PostgreSQL 14+
-- Safe to run repeatedly.

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Ensure application role exists with least-privilege access (Rule R1)
-- ---------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dairy_app') THEN
        CREATE ROLE dairy_app NOLOGIN;
    END IF;
END;
$$;

-- ---------------------------------------------------------------------------
-- 2. Internal helper functions (not exposed to dairy_app or PUBLIC)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION normalize_indian_phone(p_raw TEXT)
RETURNS VARCHAR(10)
LANGUAGE plpgsql
IMMUTABLE
SET search_path = public, pg_temp
AS $$
DECLARE
    v_clean TEXT;
BEGIN
    v_clean := regexp_replace(COALESCE(p_raw, ''), '[\s\-\(\)]+', '', 'g');

    IF v_clean LIKE '+91%' THEN
        v_clean := substr(v_clean, 4);
    ELSIF length(v_clean) = 12 AND v_clean LIKE '91%' THEN
        v_clean := substr(v_clean, 3);
    END IF;

    IF v_clean !~ '^[6-9][0-9]{9}$' THEN
        RAISE EXCEPTION 'Invalid Indian mobile number (%). Must be 10 digits starting with 6-9.',
            COALESCE(p_raw, '<NULL>')
            USING ERRCODE = '22023';
    END IF;

    RETURN v_clean::VARCHAR(10);
END;
$$;

CREATE OR REPLACE FUNCTION _compute_fifo_allocations(
    p_farmer_id BIGINT,
    p_cycle_end_date DATE,
    p_gross_amount NUMERIC(12,2)
)
RETURNS TABLE (
    advance_id BIGINT,
    deduction_amount NUMERIC(12,2)
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
BEGIN
    -- Lock all non-cancelled candidate advances in strict global FIFO order (R5).
    PERFORM 1
      FROM farmer_advances fa
     WHERE fa.farmer_id = p_farmer_id
       AND NOT fa.is_cancelled
       AND fa.advance_date <= p_cycle_end_date
     ORDER BY fa.advance_date ASC, fa.advance_id ASC
       FOR UPDATE;

    -- Lock any adjustments for this farmer's advances in R5 order.
    PERFORM 1
      FROM advance_adjustments aa
     WHERE aa.farmer_id = p_farmer_id
     ORDER BY aa.adjustment_id ASC
       FOR UPDATE;

    RETURN QUERY
    WITH adj AS (
        SELECT
            aa.advance_id,
            SUM(aa.adjustment_amount)::NUMERIC(12,2) AS total_adj
        FROM advance_adjustments aa
        WHERE aa.farmer_id = p_farmer_id
        GROUP BY aa.advance_id
    ),
    fin_ded AS (
        SELECT
            ad.advance_id,
            SUM(ad.deduction_amount)::NUMERIC(12,2) AS finalized_ded
        FROM advance_deductions ad
        JOIN payment_statements ps
          ON ps.statement_id = ad.statement_id
        WHERE ad.farmer_id = p_farmer_id
          AND ps.payment_status <> 'DRAFT'
        GROUP BY ad.advance_id
    ),
    candidates AS (
        SELECT
            fa.advance_id,
            fa.advance_date,
            GREATEST(
                0,
                (fa.principal_amount + COALESCE(adj.total_adj, 0))
                - COALESCE(fin_ded.finalized_ded, 0)
            )::NUMERIC(12,2) AS outstanding
        FROM farmer_advances fa
        LEFT JOIN adj
          ON adj.advance_id = fa.advance_id
        LEFT JOIN fin_ded
          ON fin_ded.advance_id = fa.advance_id
        WHERE fa.farmer_id = p_farmer_id
          AND NOT fa.is_cancelled
          AND fa.advance_date <= p_cycle_end_date
    ),
    eligible AS (
        SELECT
            c.advance_id,
            c.advance_date,
            c.outstanding,
            COALESCE(
                SUM(c.outstanding) OVER (
                    ORDER BY c.advance_date ASC, c.advance_id ASC
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ),
                0
            )::NUMERIC(12,2) AS cum_before
        FROM candidates c
        WHERE c.outstanding > 0
    ),
    allocated AS (
        SELECT
            e.advance_id,
            GREATEST(0, LEAST(e.outstanding, p_gross_amount - e.cum_before))::NUMERIC(12,2)
                AS deduction_amount
        FROM eligible e
    )
    SELECT a.advance_id, a.deduction_amount
      FROM allocated a
     WHERE a.deduction_amount > 0;
END;
$$;

CREATE OR REPLACE FUNCTION _recalculate_draft_locked(p_statement_id BIGINT)
RETURNS payment_statements
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_stmt payment_statements%ROWTYPE;
    v_cycle payment_cycles%ROWTYPE;
    v_litres NUMERIC(10,2);
    v_gross NUMERIC(12,2);
    v_alloc_json JSONB;
    v_refund_credits NUMERIC(12,2);
    v_total_deductions NUMERIC(12,2);
    v_updated payment_statements%ROWTYPE;
BEGIN
    SELECT *
      INTO v_stmt
      FROM payment_statements
     WHERE statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    IF v_stmt.payment_status <> 'DRAFT' THEN
        RAISE EXCEPTION 'Only DRAFT statements can be recalculated (statement % is %).',
            p_statement_id, v_stmt.payment_status
            USING ERRCODE = '55000';
    END IF;

    SELECT *
      INTO v_cycle
      FROM payment_cycles
     WHERE cycle_id = v_stmt.cycle_id;

    -- Lock linked collections in R5 order.
    PERFORM 1
      FROM milk_collections mc
     WHERE mc.payment_statement_id = p_statement_id
       AND mc.voided_at IS NULL
     ORDER BY mc.collection_id ASC
       FOR UPDATE;

    SELECT
        COALESCE(SUM(mc.quantity_litres), 0)::NUMERIC(10,2),
        COALESCE(SUM(mc.total_amount), 0)::NUMERIC(12,2)
      INTO v_litres, v_gross
      FROM milk_collections mc
     WHERE mc.payment_statement_id = p_statement_id
       AND mc.voided_at IS NULL;

    IF v_litres <= 0 THEN
        RAISE EXCEPTION 'DRAFT statement % has no non-voided collections; delete the draft instead.',
            p_statement_id
            USING ERRCODE = '23514';
    END IF;

    -- Compute FIFO allocation first (locks farmer_advances & advance_adjustments in R5 order).
    SELECT COALESCE(
        jsonb_agg(
            jsonb_build_object(
                'advance_id', f.advance_id,
                'deduction_amount', f.deduction_amount
            )
        ),
        '[]'::jsonb
    )
      INTO v_alloc_json
      FROM _compute_fifo_allocations(v_stmt.farmer_id, v_cycle.end_date, v_gross) f;

    -- Attach any pending excess-recovery refunds for this farmer to this DRAFT.
    UPDATE advance_adjustments aa
       SET refund_statement_id = p_statement_id
     WHERE aa.farmer_id = v_stmt.farmer_id
       AND aa.excess_recovered_amount > 0
       AND aa.refund_statement_id IS NULL;

    SELECT COALESCE(SUM(aa.excess_recovered_amount), 0)::NUMERIC(12,2)
      INTO v_refund_credits
      FROM advance_adjustments aa
     WHERE aa.refund_statement_id = p_statement_id;

    -- Lock existing deductions in R5 order, then replace them.
    PERFORM 1
      FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id
     ORDER BY ad.deduction_id ASC
       FOR UPDATE;

    DELETE FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id;

    INSERT INTO advance_deductions (farmer_id, advance_id, statement_id, deduction_amount)
    SELECT v_stmt.farmer_id, x.advance_id, p_statement_id, x.deduction_amount
      FROM jsonb_to_recordset(v_alloc_json) AS x(
          advance_id BIGINT,
          deduction_amount NUMERIC(12,2)
      );

    SELECT COALESCE(SUM(x.deduction_amount), 0)::NUMERIC(12,2)
      INTO v_total_deductions
      FROM jsonb_to_recordset(v_alloc_json) AS x(
          advance_id BIGINT,
          deduction_amount NUMERIC(12,2)
      );

    -- Single UPDATE writing all statement totals (per Phase 2 rule).
    UPDATE payment_statements ps
       SET total_milk_litres = v_litres,
           gross_milk_amount = v_gross,
           advance_refund_credits = v_refund_credits,
           total_deductions = v_total_deductions,
           net_payable_amount = (v_gross + v_refund_credits - v_total_deductions)::NUMERIC(12,2)
     WHERE ps.statement_id = p_statement_id
    RETURNING * INTO v_updated;

    RETURN v_updated;
END;
$$;

CREATE OR REPLACE FUNCTION _delete_draft_locked(p_statement_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    SELECT ps.payment_status
      INTO v_status
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    IF v_status <> 'DRAFT' THEN
        RAISE EXCEPTION 'Only DRAFT statements can be deleted (statement % is %).',
            p_statement_id, v_status
            USING ERRCODE = '55000';
    END IF;

    -- Clear child references in R5 order before deleting the DRAFT statement.
    PERFORM 1
      FROM milk_collections mc
     WHERE mc.payment_statement_id = p_statement_id
     ORDER BY mc.collection_id ASC
       FOR UPDATE;

    UPDATE milk_collections mc
       SET payment_statement_id = NULL
     WHERE mc.payment_statement_id = p_statement_id;

    PERFORM 1
      FROM advance_adjustments aa
     WHERE aa.refund_statement_id = p_statement_id
     ORDER BY aa.adjustment_id ASC
       FOR UPDATE;

    UPDATE advance_adjustments aa
       SET refund_statement_id = NULL
     WHERE aa.refund_statement_id = p_statement_id;

    PERFORM 1
      FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id
     ORDER BY ad.deduction_id ASC
       FOR UPDATE;

    DELETE FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id;

    DELETE FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;
END;
$$;

-- ---------------------------------------------------------------------------
-- 3. Public Stored Procedures (18 total, one transaction each)
-- ---------------------------------------------------------------------------

-- (1) register_farmer
CREATE OR REPLACE FUNCTION register_farmer(
    p_full_name TEXT,
    p_phone_number TEXT,
    p_village TEXT,
    p_address TEXT DEFAULT NULL,
    p_bank_account_number TEXT DEFAULT NULL,
    p_ifsc_code TEXT DEFAULT NULL,
    p_upi_id TEXT DEFAULT NULL,
    p_joined_date DATE DEFAULT NULL
)
RETURNS farmers
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_phone VARCHAR(10);
    v_full_name TEXT := NULLIF(BTRIM(p_full_name), '');
    v_village TEXT := NULLIF(BTRIM(p_village), '');
    v_address TEXT := NULLIF(BTRIM(p_address), '');
    v_bank TEXT := NULLIF(BTRIM(p_bank_account_number), '');
    v_ifsc TEXT := UPPER(NULLIF(BTRIM(p_ifsc_code), ''));
    v_upi TEXT := NULLIF(BTRIM(p_upi_id), '');
    v_row farmers%ROWTYPE;
BEGIN
    IF v_full_name IS NULL THEN
        RAISE EXCEPTION 'Farmer full name is required.'
            USING ERRCODE = '22023';
    END IF;
    IF v_village IS NULL THEN
        RAISE EXCEPTION 'Farmer village is required.'
            USING ERRCODE = '22023';
    END IF;

    v_phone := normalize_indian_phone(p_phone_number);

    BEGIN
        INSERT INTO farmers (
            full_name,
            phone_number,
            village,
            address,
            bank_account_number,
            ifsc_code,
            upi_id,
            joined_date
        )
        VALUES (
            v_full_name,
            v_phone,
            v_village,
            v_address,
            v_bank,
            v_ifsc,
            v_upi,
            COALESCE(p_joined_date, business_today())
        )
        RETURNING * INTO v_row;
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'A farmer with phone number % is already registered.', v_phone
                USING ERRCODE = '23505';
    END;

    RETURN v_row;
END;
$$;

-- (2) update_farmer
CREATE OR REPLACE FUNCTION update_farmer(
    p_farmer_id BIGINT,
    p_full_name TEXT,
    p_phone_number TEXT,
    p_village TEXT,
    p_address TEXT DEFAULT NULL,
    p_bank_account_number TEXT DEFAULT NULL,
    p_ifsc_code TEXT DEFAULT NULL,
    p_upi_id TEXT DEFAULT NULL,
    p_is_active BOOLEAN DEFAULT TRUE
)
RETURNS farmers
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_phone VARCHAR(10);
    v_full_name TEXT := NULLIF(BTRIM(p_full_name), '');
    v_village TEXT := NULLIF(BTRIM(p_village), '');
    v_address TEXT := NULLIF(BTRIM(p_address), '');
    v_bank TEXT := NULLIF(BTRIM(p_bank_account_number), '');
    v_ifsc TEXT := UPPER(NULLIF(BTRIM(p_ifsc_code), ''));
    v_upi TEXT := NULLIF(BTRIM(p_upi_id), '');
    v_row farmers%ROWTYPE;
BEGIN
    -- R1: Lock farmer row first.
    SELECT *
      INTO v_row
      FROM farmers f
     WHERE f.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Farmer % not found.', p_farmer_id
            USING ERRCODE = 'P0002';
    END IF;

    IF v_full_name IS NULL THEN
        RAISE EXCEPTION 'Farmer full name is required.'
            USING ERRCODE = '22023';
    END IF;
    IF v_village IS NULL THEN
        RAISE EXCEPTION 'Farmer village is required.'
            USING ERRCODE = '22023';
    END IF;
    IF p_is_active IS NULL THEN
        RAISE EXCEPTION 'is_active cannot be NULL.'
            USING ERRCODE = '22023';
    END IF;

    v_phone := normalize_indian_phone(p_phone_number);

    BEGIN
        UPDATE farmers f
           SET full_name = v_full_name,
               phone_number = v_phone,
               village = v_village,
               address = v_address,
               bank_account_number = v_bank,
               ifsc_code = v_ifsc,
               upi_id = v_upi,
               is_active = p_is_active
         WHERE f.farmer_id = p_farmer_id
        RETURNING * INTO v_row;
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'Another farmer is already registered with phone number %.', v_phone
                USING ERRCODE = '23505';
    END;

    RETURN v_row;
END;
$$;

-- (3) upsert_animals
CREATE OR REPLACE FUNCTION upsert_animals(
    p_farmer_id BIGINT,
    p_cow_count INTEGER,
    p_buffalo_count INTEGER,
    p_notes TEXT DEFAULT NULL
)
RETURNS animals
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_exists BOOLEAN;
    v_row animals%ROWTYPE;
BEGIN
    -- R1: Lock farmer row first.
    SELECT TRUE
      INTO v_exists
      FROM farmers f
     WHERE f.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Farmer % not found.', p_farmer_id
            USING ERRCODE = 'P0002';
    END IF;

    IF p_cow_count IS NULL OR p_cow_count < 0
       OR p_buffalo_count IS NULL OR p_buffalo_count < 0 THEN
        RAISE EXCEPTION 'Cow and buffalo counts must be non-negative integers.'
            USING ERRCODE = '23514';
    END IF;

    INSERT INTO animals (farmer_id, cow_count, buffalo_count, notes)
    VALUES (p_farmer_id, p_cow_count, p_buffalo_count, NULLIF(BTRIM(p_notes), ''))
    ON CONFLICT (farmer_id) DO UPDATE
        SET cow_count = EXCLUDED.cow_count,
            buffalo_count = EXCLUDED.buffalo_count,
            notes = EXCLUDED.notes
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

-- (4) create_cycle
CREATE OR REPLACE FUNCTION create_cycle(
    p_cycle_name TEXT,
    p_start_date DATE,
    p_end_date DATE
)
RETURNS payment_cycles
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_name TEXT := NULLIF(BTRIM(p_cycle_name), '');
    v_row payment_cycles%ROWTYPE;
BEGIN
    IF v_name IS NULL THEN
        RAISE EXCEPTION 'Cycle name is required.'
            USING ERRCODE = '22023';
    END IF;
    IF p_start_date IS NULL OR p_end_date IS NULL OR p_end_date < p_start_date THEN
        RAISE EXCEPTION 'Cycle end date must be on or after start date.'
            USING ERRCODE = '23514';
    END IF;

    BEGIN
        INSERT INTO payment_cycles (cycle_name, start_date, end_date)
        VALUES (v_name, p_start_date, p_end_date)
        RETURNING * INTO v_row;
    EXCEPTION
        WHEN exclusion_violation THEN
            RAISE EXCEPTION 'Cycle date range % to % overlaps an existing payment cycle.',
                p_start_date, p_end_date
                USING ERRCODE = '23P01';
        WHEN unique_violation THEN
            RAISE EXCEPTION 'A payment cycle named "%" already exists.', v_name
                USING ERRCODE = '23505';
    END;

    RETURN v_row;
END;
$$;

-- (5) close_cycle
CREATE OR REPLACE FUNCTION close_cycle(p_cycle_id BIGINT)
RETURNS payment_cycles
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_row payment_cycles%ROWTYPE;
BEGIN
    -- R7: Close uses transaction-local lock_timeout to avoid blocking behind streams of FOR SHARE.
    PERFORM set_config('lock_timeout', '3000', true);

    -- R3 & R4: Lock only the cycle row with FOR NO KEY UPDATE; never lock farmers or statements.
    SELECT *
      INTO v_row
      FROM payment_cycles pc
     WHERE pc.cycle_id = p_cycle_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Payment cycle % not found.', p_cycle_id
            USING ERRCODE = 'P0002';
    END IF;

    -- guard_cycle_row() validates OPEN -> CLOSED, business_today() > end_date,
    -- zero DRAFT statements, and zero unassigned non-voided collections.
    UPDATE payment_cycles pc
       SET status = 'CLOSED',
           closed_at = NOW()
     WHERE pc.cycle_id = p_cycle_id
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

-- (6) settle_cycle
CREATE OR REPLACE FUNCTION settle_cycle(p_cycle_id BIGINT)
RETURNS payment_cycles
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_row payment_cycles%ROWTYPE;
BEGIN
    PERFORM set_config('lock_timeout', '3000', true);

    -- R3 & R4: Lock only the cycle row with FOR NO KEY UPDATE.
    SELECT *
      INTO v_row
      FROM payment_cycles pc
     WHERE pc.cycle_id = p_cycle_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Payment cycle % not found.', p_cycle_id
            USING ERRCODE = 'P0002';
    END IF;

    -- guard_cycle_row() validates CLOSED -> PAID and that every statement is PAID.
    UPDATE payment_cycles pc
       SET status = 'PAID'
     WHERE pc.cycle_id = p_cycle_id
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

-- (7) intake_collection
CREATE OR REPLACE FUNCTION intake_collection(
    p_farmer_id BIGINT,
    p_collection_date DATE,
    p_shift TEXT,
    p_milk_type TEXT,
    p_quantity_litres NUMERIC(8,2),
    p_fat_percent NUMERIC(4,2),
    p_snf_percent NUMERIC(4,2),
    p_applied_rate_per_litre NUMERIC(8,2),
    p_remarks TEXT DEFAULT NULL,
    p_collected_at TIMESTAMPTZ DEFAULT NULL
)
RETURNS milk_collections
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer farmers%ROWTYPE;
    v_cycle payment_cycles%ROWTYPE;
    v_stmt payment_statements%ROWTYPE;
    v_has_stmt BOOLEAN := FALSE;
    v_has_later BOOLEAN;
    v_total NUMERIC(12,2);
    v_row milk_collections%ROWTYPE;
BEGIN
    -- R1: Lock farmer first.
    SELECT *
      INTO v_farmer
      FROM farmers f
     WHERE f.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Farmer % not found.', p_farmer_id
            USING ERRCODE = 'P0002';
    END IF;

    IF NOT v_farmer.is_active THEN
        RAISE EXCEPTION 'Inactive farmer % cannot receive new milk collections.', p_farmer_id
            USING ERRCODE = '23514';
    END IF;

    IF p_collection_date IS NULL OR p_collection_date > business_today() THEN
        RAISE EXCEPTION 'Future-dated milk deliveries are not allowed (%).', p_collection_date
            USING ERRCODE = '23514';
    END IF;

    -- R3 & R5: Lock the cycle containing collection_date with FOR SHARE.
    SELECT *
      INTO v_cycle
      FROM payment_cycles pc
     WHERE p_collection_date BETWEEN pc.start_date AND pc.end_date
       FOR SHARE;

    IF NOT FOUND OR v_cycle.status <> 'OPEN' THEN
        RAISE EXCEPTION 'Collection date % does not fall within an OPEN payment cycle.',
            p_collection_date
            USING ERRCODE = '23514';
    END IF;

    -- Reject if the farmer already has a statement in a LATER cycle.
    SELECT EXISTS (
        SELECT 1
          FROM payment_statements ps
          JOIN payment_cycles pc2
            ON pc2.cycle_id = ps.cycle_id
         WHERE ps.farmer_id = p_farmer_id
           AND pc2.start_date > v_cycle.start_date
    ) INTO v_has_later;

    IF v_has_later THEN
        RAISE EXCEPTION 'Cannot record collection in cycle % because farmer % already has a statement in a later cycle.',
            v_cycle.cycle_name, p_farmer_id
            USING ERRCODE = '23514';
    END IF;

    -- Lock any statement for this farmer in this cycle (R5 order).
    SELECT *
      INTO v_stmt
      FROM payment_statements ps
     WHERE ps.cycle_id = v_cycle.cycle_id
       AND ps.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;
    v_has_stmt := FOUND;

    IF v_has_stmt AND v_stmt.payment_status <> 'DRAFT' THEN
        RAISE EXCEPTION 'Farmer % already has a non-DRAFT (%) statement in cycle %.',
            p_farmer_id, v_stmt.payment_status, v_cycle.cycle_name
            USING ERRCODE = '23514';
    END IF;

    v_total := ROUND(p_quantity_litres * p_applied_rate_per_litre, 2);

    INSERT INTO milk_collections (
        farmer_id,
        payment_statement_id,
        collection_date,
        collected_at,
        shift,
        milk_type,
        quantity_litres,
        fat_percent,
        snf_percent,
        applied_rate_per_litre,
        total_amount,
        remarks
    )
    VALUES (
        p_farmer_id,
        CASE WHEN v_has_stmt THEN v_stmt.statement_id ELSE NULL END,
        p_collection_date,
        COALESCE(p_collected_at, NOW()),
        p_shift,
        p_milk_type,
        p_quantity_litres,
        p_fat_percent,
        p_snf_percent,
        p_applied_rate_per_litre,
        v_total,
        NULLIF(BTRIM(p_remarks), '')
    )
    RETURNING * INTO v_row;

    IF v_has_stmt THEN
        PERFORM _recalculate_draft_locked(v_stmt.statement_id);
    END IF;

    RETURN v_row;
END;
$$;

-- (8) correct_collection
CREATE OR REPLACE FUNCTION correct_collection(
    p_collection_id BIGINT,
    p_collection_date DATE,
    p_shift TEXT,
    p_milk_type TEXT,
    p_quantity_litres NUMERIC(8,2),
    p_fat_percent NUMERIC(4,2),
    p_snf_percent NUMERIC(4,2),
    p_applied_rate_per_litre NUMERIC(8,2),
    p_remarks TEXT DEFAULT NULL
)
RETURNS milk_collections
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer_id BIGINT;
    v_coll milk_collections%ROWTYPE;
    v_cycle payment_cycles%ROWTYPE;
    v_stmt payment_statements%ROWTYPE;
    v_has_later BOOLEAN;
    v_total NUMERIC(12,2);
    v_updated milk_collections%ROWTYPE;
BEGIN
    SELECT mc.farmer_id
      INTO v_farmer_id
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Collection % not found.', p_collection_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first (allowed even when is_active = FALSE).
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    -- Re-read collection under farmer lock so date and statement link cannot drift.
    SELECT *
      INTO v_coll
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id;

    -- R3 & R5: Always lock the cycle containing the collection's date FOR SHARE.
    SELECT *
      INTO v_cycle
      FROM payment_cycles pc
     WHERE v_coll.collection_date BETWEEN pc.start_date AND pc.end_date
       FOR SHARE;

    IF NOT FOUND OR v_cycle.status <> 'OPEN' THEN
        RAISE EXCEPTION 'Collection % cannot be corrected because its cycle is not OPEN.',
            p_collection_id
            USING ERRCODE = '23514';
    END IF;

    -- If assigned to a statement, lock it in R5 order before locking the collection.
    IF v_coll.payment_statement_id IS NOT NULL THEN
        SELECT *
          INTO v_stmt
          FROM payment_statements ps
         WHERE ps.statement_id = v_coll.payment_statement_id
           FOR NO KEY UPDATE;

        IF v_stmt.payment_status <> 'DRAFT' THEN
            RAISE EXCEPTION 'Collections on non-DRAFT statements cannot be corrected.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    -- Lock the collection row in R5 order.
    SELECT *
      INTO v_coll
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id
       FOR UPDATE;

    IF v_coll.voided_at IS NOT NULL THEN
        RAISE EXCEPTION 'Voided collection % cannot be edited.', p_collection_id
            USING ERRCODE = '55000';
    END IF;

    IF p_collection_date IS NULL THEN
        RAISE EXCEPTION 'collection_date cannot be NULL.'
            USING ERRCODE = '22023';
    END IF;

    IF p_collection_date IS DISTINCT FROM v_coll.collection_date THEN
        IF p_collection_date > business_today() THEN
            RAISE EXCEPTION 'Future-dated milk deliveries are not allowed (%).', p_collection_date
                USING ERRCODE = '23514';
        END IF;

        IF p_collection_date < v_cycle.start_date OR p_collection_date > v_cycle.end_date THEN
            RAISE EXCEPTION 'Corrected collection_date % must remain within the same OPEN cycle (% to %).',
                p_collection_date, v_cycle.start_date, v_cycle.end_date
                USING ERRCODE = '23514';
        END IF;

        SELECT EXISTS (
            SELECT 1
              FROM payment_statements ps
              JOIN payment_cycles pc2
                ON pc2.cycle_id = ps.cycle_id
             WHERE ps.farmer_id = v_farmer_id
               AND pc2.start_date > v_cycle.start_date
        ) INTO v_has_later;

        IF v_has_later THEN
            RAISE EXCEPTION 'Cannot change collection date because farmer % already has a statement in a later cycle.',
                v_farmer_id
                USING ERRCODE = '23514';
        END IF;

        IF v_coll.payment_statement_id IS NULL THEN
            SELECT *
              INTO v_stmt
              FROM payment_statements ps
             WHERE ps.cycle_id = v_cycle.cycle_id
               AND ps.farmer_id = v_farmer_id;

            IF FOUND AND v_stmt.payment_status <> 'DRAFT' THEN
                RAISE EXCEPTION 'Farmer % already has a non-DRAFT statement in this cycle.',
                    v_farmer_id
                    USING ERRCODE = '23514';
            END IF;
        END IF;
    END IF;

    v_total := ROUND(p_quantity_litres * p_applied_rate_per_litre, 2);

    UPDATE milk_collections mc
       SET collection_date = p_collection_date,
           shift = p_shift,
           milk_type = p_milk_type,
           quantity_litres = p_quantity_litres,
           fat_percent = p_fat_percent,
           snf_percent = p_snf_percent,
           applied_rate_per_litre = p_applied_rate_per_litre,
           total_amount = v_total,
           remarks = NULLIF(BTRIM(p_remarks), '')
     WHERE mc.collection_id = p_collection_id
    RETURNING * INTO v_updated;

    IF v_coll.payment_statement_id IS NOT NULL THEN
        PERFORM _recalculate_draft_locked(v_coll.payment_statement_id);
    END IF;

    RETURN v_updated;
END;
$$;

-- (9) void_collection
CREATE OR REPLACE FUNCTION void_collection(
    p_collection_id BIGINT,
    p_void_reason TEXT
)
RETURNS milk_collections
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_reason TEXT := NULLIF(BTRIM(p_void_reason), '');
    v_farmer_id BIGINT;
    v_coll milk_collections%ROWTYPE;
    v_cycle payment_cycles%ROWTYPE;
    v_stmt payment_statements%ROWTYPE;
    v_remaining_count BIGINT;
    v_updated milk_collections%ROWTYPE;
BEGIN
    IF v_reason IS NULL THEN
        RAISE EXCEPTION 'A non-empty void_reason is required.'
            USING ERRCODE = '22023';
    END IF;

    SELECT mc.farmer_id
      INTO v_farmer_id
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Collection % not found.', p_collection_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first (allowed even when is_active = FALSE).
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT *
      INTO v_coll
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id;

    -- R3 & R5: Always lock the cycle containing the collection's date FOR SHARE.
    SELECT *
      INTO v_cycle
      FROM payment_cycles pc
     WHERE v_coll.collection_date BETWEEN pc.start_date AND pc.end_date
       FOR SHARE;

    IF NOT FOUND OR v_cycle.status <> 'OPEN' THEN
        RAISE EXCEPTION 'Collection % cannot be voided because its cycle is not OPEN.',
            p_collection_id
            USING ERRCODE = '23514';
    END IF;

    IF v_coll.payment_statement_id IS NOT NULL THEN
        SELECT *
          INTO v_stmt
          FROM payment_statements ps
         WHERE ps.statement_id = v_coll.payment_statement_id
           FOR NO KEY UPDATE;

        IF v_stmt.payment_status <> 'DRAFT' THEN
            RAISE EXCEPTION 'Collections on non-DRAFT statements cannot be voided.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    SELECT *
      INTO v_coll
      FROM milk_collections mc
     WHERE mc.collection_id = p_collection_id
       FOR UPDATE;

    IF v_coll.voided_at IS NOT NULL THEN
        RAISE EXCEPTION 'Collection % is already voided.', p_collection_id
            USING ERRCODE = '55000';
    END IF;

    UPDATE milk_collections mc
       SET payment_statement_id = NULL,
           voided_at = NOW(),
           void_reason = v_reason
     WHERE mc.collection_id = p_collection_id
    RETURNING * INTO v_updated;

    IF v_coll.payment_statement_id IS NOT NULL THEN
        SELECT COUNT(*)
          INTO v_remaining_count
          FROM milk_collections mc
         WHERE mc.payment_statement_id = v_coll.payment_statement_id
           AND mc.voided_at IS NULL;

        IF v_remaining_count = 0 THEN
            PERFORM _delete_draft_locked(v_coll.payment_statement_id);
        ELSE
            PERFORM _recalculate_draft_locked(v_coll.payment_statement_id);
        END IF;
    END IF;

    RETURN v_updated;
END;
$$;

-- (10) generate_statement
CREATE OR REPLACE FUNCTION generate_statement(
    p_cycle_id BIGINT,
    p_farmer_id BIGINT
)
RETURNS payment_statements
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_cycle payment_cycles%ROWTYPE;
    v_has_draft BOOLEAN;
    v_has_existing BOOLEAN;
    v_has_earlier_unassigned BOOLEAN;
    v_litres NUMERIC(10,2);
    v_gross NUMERIC(12,2);
    v_stmt_id BIGINT;
BEGIN
    -- R1: Lock farmer first (works for inactive farmers too).
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Farmer % not found.', p_farmer_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R3 & R5: Lock cycle row FOR SHARE.
    SELECT *
      INTO v_cycle
      FROM payment_cycles pc
     WHERE pc.cycle_id = p_cycle_id
       FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Payment cycle % not found.', p_cycle_id
            USING ERRCODE = 'P0002';
    END IF;

    IF v_cycle.status <> 'OPEN' THEN
        RAISE EXCEPTION 'Statements can be generated only for an OPEN cycle (cycle % is %).',
            v_cycle.cycle_name, v_cycle.status
            USING ERRCODE = '23514';
    END IF;

    IF business_today() <= v_cycle.end_date THEN
        RAISE EXCEPTION 'Statements for cycle % can be generated only after its end date (%).',
            v_cycle.cycle_name, v_cycle.end_date
            USING ERRCODE = '23514';
    END IF;

    SELECT EXISTS (
        SELECT 1
          FROM payment_statements ps
         WHERE ps.farmer_id = p_farmer_id
           AND ps.payment_status = 'DRAFT'
    ) INTO v_has_draft;

    IF v_has_draft THEN
        RAISE EXCEPTION 'Farmer % already has an active DRAFT statement.', p_farmer_id
            USING ERRCODE = '23505';
    END IF;

    SELECT EXISTS (
        SELECT 1
          FROM payment_statements ps
         WHERE ps.cycle_id = p_cycle_id
           AND ps.farmer_id = p_farmer_id
    ) INTO v_has_existing;

    IF v_has_existing THEN
        RAISE EXCEPTION 'A statement already exists for farmer % in cycle %.',
            p_farmer_id, v_cycle.cycle_name
            USING ERRCODE = '23505';
    END IF;

    -- Chronological cycle check before assigning collections.
    SELECT EXISTS (
        SELECT 1
          FROM milk_collections mc
         WHERE mc.farmer_id = p_farmer_id
           AND mc.payment_statement_id IS NULL
           AND mc.voided_at IS NULL
           AND mc.collection_date < v_cycle.start_date
    ) INTO v_has_earlier_unassigned;

    IF v_has_earlier_unassigned THEN
        RAISE EXCEPTION 'Cannot generate statement for cycle %: an earlier cycle must be processed first for farmer %.',
            v_cycle.cycle_name, p_farmer_id
            USING ERRCODE = '23514';
    END IF;

    -- Lock eligible collections in R5 order.
    PERFORM 1
      FROM milk_collections mc
     WHERE mc.farmer_id = p_farmer_id
       AND mc.payment_statement_id IS NULL
       AND mc.voided_at IS NULL
       AND mc.collection_date BETWEEN v_cycle.start_date AND v_cycle.end_date
     ORDER BY mc.collection_id ASC
       FOR UPDATE;

    SELECT
        COALESCE(SUM(mc.quantity_litres), 0)::NUMERIC(10,2),
        COALESCE(SUM(mc.total_amount), 0)::NUMERIC(12,2)
      INTO v_litres, v_gross
      FROM milk_collections mc
     WHERE mc.farmer_id = p_farmer_id
       AND mc.payment_statement_id IS NULL
       AND mc.voided_at IS NULL
       AND mc.collection_date BETWEEN v_cycle.start_date AND v_cycle.end_date;

    IF v_litres <= 0 THEN
        RAISE EXCEPTION 'No eligible unassigned milk collections found for farmer % in cycle %.',
            p_farmer_id, v_cycle.cycle_name
            USING ERRCODE = '23514';
    END IF;

    INSERT INTO payment_statements (
        cycle_id,
        farmer_id,
        total_milk_litres,
        gross_milk_amount,
        advance_refund_credits,
        total_deductions,
        net_payable_amount,
        payment_status
    )
    VALUES (
        p_cycle_id,
        p_farmer_id,
        v_litres,
        v_gross,
        0,
        0,
        v_gross,
        'DRAFT'
    )
    RETURNING statement_id INTO v_stmt_id;

    UPDATE milk_collections mc
       SET payment_statement_id = v_stmt_id
     WHERE mc.farmer_id = p_farmer_id
       AND mc.payment_statement_id IS NULL
       AND mc.voided_at IS NULL
       AND mc.collection_date BETWEEN v_cycle.start_date AND v_cycle.end_date;

    RETURN _recalculate_draft_locked(v_stmt_id);
END;
$$;

-- (11) recalculate_draft
CREATE OR REPLACE FUNCTION recalculate_draft(p_statement_id BIGINT)
RETURNS payment_statements
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer_id BIGINT;
    v_cycle_id BIGINT;
BEGIN
    SELECT ps.farmer_id
      INTO v_farmer_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT ps.cycle_id
      INTO v_cycle_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % no longer exists.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R3 & R5: Cycle FOR SHARE, then statement FOR NO KEY UPDATE.
    PERFORM 1
      FROM payment_cycles pc
     WHERE pc.cycle_id = v_cycle_id
       FOR SHARE;

    PERFORM 1
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id
       FOR NO KEY UPDATE;

    RETURN _recalculate_draft_locked(p_statement_id);
END;
$$;

-- (12) delete_draft
CREATE OR REPLACE FUNCTION delete_draft(p_statement_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer_id BIGINT;
    v_cycle_id BIGINT;
BEGIN
    SELECT ps.farmer_id
      INTO v_farmer_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT ps.cycle_id
      INTO v_cycle_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % no longer exists.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R3 & R5: Cycle FOR SHARE, then statement FOR NO KEY UPDATE (DELETE takes FOR UPDATE per R6).
    PERFORM 1
      FROM payment_cycles pc
     WHERE pc.cycle_id = v_cycle_id
       FOR SHARE;

    PERFORM 1
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id
       FOR NO KEY UPDATE;

    PERFORM _delete_draft_locked(p_statement_id);
END;
$$;

-- (13) finalize_statement
CREATE OR REPLACE FUNCTION finalize_statement(p_statement_id BIGINT)
RETURNS payment_statements
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer_id BIGINT;
    v_stmt payment_statements%ROWTYPE;
    v_cycle payment_cycles%ROWTYPE;
    v_alloc_json JSONB;
    v_mismatch_count BIGINT;
BEGIN
    SELECT ps.farmer_id
      INTO v_farmer_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT *
      INTO v_stmt
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % no longer exists.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R3 & R5: Cycle FOR SHARE, then statement FOR NO KEY UPDATE.
    SELECT *
      INTO v_cycle
      FROM payment_cycles pc
     WHERE pc.cycle_id = v_stmt.cycle_id
       FOR SHARE;

    SELECT *
      INTO v_stmt
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id
       FOR NO KEY UPDATE;

    IF v_stmt.payment_status <> 'DRAFT' THEN
        RAISE EXCEPTION 'Only DRAFT statements can be finalized (statement % is %).',
            p_statement_id, v_stmt.payment_status
            USING ERRCODE = '55000';
    END IF;

    -- Lock linked collections in R5 order.
    PERFORM 1
      FROM milk_collections mc
     WHERE mc.payment_statement_id = p_statement_id
     ORDER BY mc.collection_id ASC
       FOR UPDATE;

    -- Re-run FIFO allocation (locks advances & adjustments in R5 order) and compare row-for-row.
    SELECT COALESCE(
        jsonb_agg(
            jsonb_build_object(
                'advance_id', f.advance_id,
                'deduction_amount', f.deduction_amount
            )
        ),
        '[]'::jsonb
    )
      INTO v_alloc_json
      FROM _compute_fifo_allocations(v_stmt.farmer_id, v_cycle.end_date, v_stmt.gross_milk_amount) f;

    PERFORM 1
      FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id
     ORDER BY ad.deduction_id ASC
       FOR UPDATE;

    SELECT COUNT(*)
      INTO v_mismatch_count
      FROM jsonb_to_recordset(v_alloc_json) AS expected(
          advance_id BIGINT,
          deduction_amount NUMERIC(12,2)
      )
      FULL OUTER JOIN (
          SELECT ad.advance_id, ad.deduction_amount
            FROM advance_deductions ad
           WHERE ad.statement_id = p_statement_id
      ) stored
        ON stored.advance_id = expected.advance_id
     WHERE stored.advance_id IS NULL
        OR expected.advance_id IS NULL
        OR stored.deduction_amount IS DISTINCT FROM expected.deduction_amount;

    IF v_mismatch_count > 0 THEN
        RAISE EXCEPTION 'Stored deductions on statement % do not match current FIFO allocation; recalculate draft before finalizing.',
            p_statement_id
            USING ERRCODE = '23514';
    END IF;

    -- Step 1: DRAFT -> FINALIZED (sets finalized_at).
    UPDATE payment_statements ps
       SET payment_status = 'FINALIZED',
           finalized_at = NOW()
     WHERE ps.statement_id = p_statement_id
    RETURNING * INTO v_stmt;

    -- Step 2: If zero-payable, move FINALIZED -> PAID in the same transaction.
    IF v_stmt.net_payable_amount = 0 THEN
        UPDATE payment_statements ps
           SET payment_status = 'PAID'
         WHERE ps.statement_id = p_statement_id
        RETURNING * INTO v_stmt;
    END IF;

    RETURN v_stmt;
END;
$$;

-- (14) record_payment
CREATE OR REPLACE FUNCTION record_payment(
    p_statement_id BIGINT,
    p_amount_paid NUMERIC(12,2),
    p_payment_mode TEXT,
    p_payment_date DATE DEFAULT NULL,
    p_transaction_reference TEXT DEFAULT NULL,
    p_notes TEXT DEFAULT NULL
)
RETURNS statement_payments
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer_id BIGINT;
    v_stmt payment_statements%ROWTYPE;
    v_active_paid NUMERIC(12,2);
    v_new_paid NUMERIC(12,2);
    v_pay statement_payments%ROWTYPE;
BEGIN
    IF p_amount_paid IS NULL OR p_amount_paid <= 0 THEN
        RAISE EXCEPTION 'Payment amount must be greater than zero.'
            USING ERRCODE = '23514';
    END IF;

    SELECT ps.farmer_id
      INTO v_farmer_id
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Statement % not found.', p_statement_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first; payments do NOT lock the cycle row.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT *
      INTO v_stmt
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id
       FOR NO KEY UPDATE;

    IF v_stmt.payment_status NOT IN ('FINALIZED', 'PARTIALLY_PAID') THEN
        RAISE EXCEPTION 'Payments can be recorded only on FINALIZED or PARTIALLY_PAID statements (statement % is %).',
            p_statement_id, v_stmt.payment_status
            USING ERRCODE = '23514';
    END IF;

    PERFORM 1
      FROM statement_payments sp
     WHERE sp.statement_id = p_statement_id
     ORDER BY sp.payment_id ASC
       FOR UPDATE;

    SELECT COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0)::NUMERIC(12,2)
      INTO v_active_paid
      FROM statement_payments sp
     WHERE sp.statement_id = p_statement_id;

    v_new_paid := (v_active_paid + p_amount_paid)::NUMERIC(12,2);

    IF v_new_paid > v_stmt.net_payable_amount THEN
        RAISE EXCEPTION 'Payment (%) exceeds remaining payable balance (%) on statement %.',
            p_amount_paid, (v_stmt.net_payable_amount - v_active_paid), p_statement_id
            USING ERRCODE = '23514';
    END IF;

    INSERT INTO statement_payments (
        statement_id,
        payment_date,
        amount_paid,
        payment_mode,
        transaction_reference,
        notes
    )
    VALUES (
        p_statement_id,
        COALESCE(p_payment_date, business_today()),
        p_amount_paid,
        p_payment_mode,
        NULLIF(BTRIM(p_transaction_reference), ''),
        NULLIF(BTRIM(p_notes), '')
    )
    RETURNING * INTO v_pay;

    UPDATE payment_statements ps
       SET payment_status = CASE
               WHEN v_new_paid = v_stmt.net_payable_amount THEN 'PAID'
               ELSE 'PARTIALLY_PAID'
           END
     WHERE ps.statement_id = p_statement_id;

    RETURN v_pay;
END;
$$;

-- (15) reverse_payment
CREATE OR REPLACE FUNCTION reverse_payment(
    p_payment_id BIGINT,
    p_reversal_reason TEXT
)
RETURNS statement_payments
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_reason TEXT := NULLIF(BTRIM(p_reversal_reason), '');
    v_farmer_id BIGINT;
    v_stmt_id BIGINT;
    v_stmt payment_statements%ROWTYPE;
    v_pay statement_payments%ROWTYPE;
    v_active_paid NUMERIC(12,2);
BEGIN
    IF v_reason IS NULL THEN
        RAISE EXCEPTION 'A non-empty reversal_reason is required.'
            USING ERRCODE = '22023';
    END IF;

    SELECT ps.farmer_id, sp.statement_id
      INTO v_farmer_id, v_stmt_id
      FROM statement_payments sp
      JOIN payment_statements ps
        ON ps.statement_id = sp.statement_id
     WHERE sp.payment_id = p_payment_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Payment % not found.', p_payment_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first; payments do NOT lock the cycle row.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT *
      INTO v_stmt
      FROM payment_statements ps
     WHERE ps.statement_id = v_stmt_id
       FOR NO KEY UPDATE;

    IF v_stmt.payment_status <> 'PARTIALLY_PAID' THEN
        RAISE EXCEPTION 'Payments can be reversed only while the statement is PARTIALLY_PAID (statement % is %).',
            v_stmt_id, v_stmt.payment_status
            USING ERRCODE = '23514';
    END IF;

    PERFORM 1
      FROM statement_payments sp
     WHERE sp.statement_id = v_stmt_id
     ORDER BY sp.payment_id ASC
       FOR UPDATE;

    SELECT *
      INTO v_pay
      FROM statement_payments sp
     WHERE sp.payment_id = p_payment_id;

    IF v_pay.is_reversed THEN
        RAISE EXCEPTION 'Payment % is already reversed.', p_payment_id
            USING ERRCODE = '55000';
    END IF;

    UPDATE statement_payments sp
       SET is_reversed = TRUE,
           reversed_at = NOW(),
           reversal_reason = v_reason
     WHERE sp.payment_id = p_payment_id
    RETURNING * INTO v_pay;

    SELECT COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0)::NUMERIC(12,2)
      INTO v_active_paid
      FROM statement_payments sp
     WHERE sp.statement_id = v_stmt_id;

    IF v_active_paid = 0 THEN
        UPDATE payment_statements ps
           SET payment_status = 'FINALIZED'
         WHERE ps.statement_id = v_stmt_id;
    END IF;

    RETURN v_pay;
END;
$$;

-- (16) issue_advance
CREATE OR REPLACE FUNCTION issue_advance(
    p_farmer_id BIGINT,
    p_advance_type TEXT,
    p_principal_amount NUMERIC(12,2),
    p_advance_date DATE DEFAULT NULL,
    p_notes TEXT DEFAULT NULL
)
RETURNS farmer_advances
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_farmer farmers%ROWTYPE;
    v_eff_date DATE := COALESCE(p_advance_date, business_today());
    v_draft_stmt_id BIGINT;
    v_draft_cycle_id BIGINT;
    v_has_later_finalized BOOLEAN;
    v_row farmer_advances%ROWTYPE;
BEGIN
    -- R1: Lock farmer first.
    SELECT *
      INTO v_farmer
      FROM farmers f
     WHERE f.farmer_id = p_farmer_id
       FOR NO KEY UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Farmer % not found.', p_farmer_id
            USING ERRCODE = 'P0002';
    END IF;

    IF NOT v_farmer.is_active THEN
        RAISE EXCEPTION 'Inactive farmer % cannot receive new advances.', p_farmer_id
            USING ERRCODE = '23514';
    END IF;

    -- Look up any active DRAFT after taking the farmer lock; if present, lock cycle FOR SHARE
    -- then DRAFT statement FOR NO KEY UPDATE (preserves R5 lock order when recalculating DRAFT).
    SELECT ps.statement_id, ps.cycle_id
      INTO v_draft_stmt_id, v_draft_cycle_id
      FROM payment_statements ps
     WHERE ps.farmer_id = p_farmer_id
       AND ps.payment_status = 'DRAFT';

    IF FOUND THEN
        PERFORM 1
          FROM payment_cycles pc
         WHERE pc.cycle_id = v_draft_cycle_id
           FOR SHARE;

        PERFORM 1
          FROM payment_statements ps
         WHERE ps.statement_id = v_draft_stmt_id
           FOR NO KEY UPDATE;
    END IF;

    -- Lock farmer's advances in R5 order.
    PERFORM 1
      FROM farmer_advances fa
     WHERE fa.farmer_id = p_farmer_id
     ORDER BY fa.advance_date ASC, fa.advance_id ASC
       FOR UPDATE;

    -- Backdating guard: reject if any advance with a later advance_date already has FINALIZED deductions.
    SELECT EXISTS (
        SELECT 1
          FROM farmer_advances fa
          JOIN advance_deductions ad
            ON ad.advance_id = fa.advance_id
          JOIN payment_statements ps
            ON ps.statement_id = ad.statement_id
         WHERE fa.farmer_id = p_farmer_id
           AND NOT fa.is_cancelled
           AND fa.advance_date > v_eff_date
           AND ps.payment_status <> 'DRAFT'
    ) INTO v_has_later_finalized;

    IF v_has_later_finalized THEN
        RAISE EXCEPTION 'Cannot issue advance dated % because an advance with a later date already has FINALIZED deductions; record the true date in notes.',
            v_eff_date
            USING ERRCODE = '23514';
    END IF;

    INSERT INTO farmer_advances (
        farmer_id,
        advance_date,
        advance_type,
        principal_amount,
        notes
    )
    VALUES (
        p_farmer_id,
        v_eff_date,
        p_advance_type,
        p_principal_amount,
        NULLIF(BTRIM(p_notes), '')
    )
    RETURNING * INTO v_row;

    IF v_draft_stmt_id IS NOT NULL THEN
        PERFORM _recalculate_draft_locked(v_draft_stmt_id);
    END IF;

    RETURN v_row;
END;
$$;

-- (17) cancel_advance
CREATE OR REPLACE FUNCTION cancel_advance(
    p_advance_id BIGINT,
    p_cancel_reason TEXT
)
RETURNS farmer_advances
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_reason TEXT := NULLIF(BTRIM(p_cancel_reason), '');
    v_farmer_id BIGINT;
    v_adv farmer_advances%ROWTYPE;
BEGIN
    IF v_reason IS NULL THEN
        RAISE EXCEPTION 'A non-empty cancel_reason is required.'
            USING ERRCODE = '22023';
    END IF;

    SELECT fa.farmer_id
      INTO v_farmer_id
      FROM farmer_advances fa
     WHERE fa.advance_id = p_advance_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Advance % not found.', p_advance_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    SELECT *
      INTO v_adv
      FROM farmer_advances fa
     WHERE fa.advance_id = p_advance_id
       FOR UPDATE;

    IF v_adv.is_cancelled THEN
        RAISE EXCEPTION 'Advance % is already cancelled.', p_advance_id
            USING ERRCODE = '55000';
    END IF;

    -- guard_advance_row() and deferred check verify zero deductions and zero adjustments.
    UPDATE farmer_advances fa
       SET is_cancelled = TRUE,
           cancelled_at = NOW(),
           cancel_reason = v_reason
     WHERE fa.advance_id = p_advance_id
    RETURNING * INTO v_adv;

    RETURN v_adv;
END;
$$;

-- (18) record_adjustment
CREATE OR REPLACE FUNCTION record_adjustment(
    p_advance_id BIGINT,
    p_adjustment_amount NUMERIC(12,2),
    p_reason TEXT
)
RETURNS advance_adjustments
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
SET timezone = 'Asia/Kolkata'
AS $$
DECLARE
    v_reason TEXT := NULLIF(BTRIM(p_reason), '');
    v_farmer_id BIGINT;
    v_draft_stmt_id BIGINT;
    v_draft_cycle_id BIGINT;
    v_adv farmer_advances%ROWTYPE;
    v_prev_adj NUMERIC(12,2);
    v_prev_excess NUMERIC(12,2);
    v_new_effective NUMERIC(12,2);
    v_finalized_ded NUMERIC(12,2);
    v_total_excess_after NUMERIC(12,2);
    v_incremental_excess NUMERIC(12,2);
    v_adj advance_adjustments%ROWTYPE;
BEGIN
    IF p_adjustment_amount IS NULL OR p_adjustment_amount >= 0 THEN
        RAISE EXCEPTION 'Adjustment amount must be strictly negative.'
            USING ERRCODE = '23514';
    END IF;
    IF v_reason IS NULL THEN
        RAISE EXCEPTION 'A non-empty adjustment reason is required.'
            USING ERRCODE = '22023';
    END IF;

    SELECT fa.farmer_id
      INTO v_farmer_id
      FROM farmer_advances fa
     WHERE fa.advance_id = p_advance_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Advance % not found.', p_advance_id
            USING ERRCODE = 'P0002';
    END IF;

    -- R1: Lock farmer first.
    PERFORM 1
      FROM farmers f
     WHERE f.farmer_id = v_farmer_id
       FOR NO KEY UPDATE;

    -- Look up any active DRAFT after taking the farmer lock; if present, lock cycle FOR SHARE
    -- then DRAFT statement FOR NO KEY UPDATE FIRST so R5 lock order holds across recalculate_draft.
    SELECT ps.statement_id, ps.cycle_id
      INTO v_draft_stmt_id, v_draft_cycle_id
      FROM payment_statements ps
     WHERE ps.farmer_id = v_farmer_id
       AND ps.payment_status = 'DRAFT';

    IF FOUND THEN
        PERFORM 1
          FROM payment_cycles pc
         WHERE pc.cycle_id = v_draft_cycle_id
           FOR SHARE;

        PERFORM 1
          FROM payment_statements ps
         WHERE ps.statement_id = v_draft_stmt_id
           FOR NO KEY UPDATE;
    END IF;

    -- Lock advances, adjustments, and deductions in strict R5 order.
    PERFORM 1
      FROM farmer_advances fa
     WHERE fa.farmer_id = v_farmer_id
     ORDER BY fa.advance_date ASC, fa.advance_id ASC
       FOR UPDATE;

    SELECT *
      INTO v_adv
      FROM farmer_advances fa
     WHERE fa.advance_id = p_advance_id;

    IF v_adv.is_cancelled THEN
        RAISE EXCEPTION 'Cannot adjust cancelled advance %.', p_advance_id
            USING ERRCODE = '23514';
    END IF;

    PERFORM 1
      FROM advance_adjustments aa
     WHERE aa.farmer_id = v_farmer_id
     ORDER BY aa.adjustment_id ASC
       FOR UPDATE;

    PERFORM 1
      FROM advance_deductions ad
     WHERE ad.advance_id = p_advance_id
     ORDER BY ad.deduction_id ASC
       FOR UPDATE;

    SELECT
        COALESCE(SUM(aa.adjustment_amount), 0)::NUMERIC(12,2),
        COALESCE(SUM(aa.excess_recovered_amount), 0)::NUMERIC(12,2)
      INTO v_prev_adj, v_prev_excess
      FROM advance_adjustments aa
     WHERE aa.advance_id = p_advance_id;

    v_new_effective := (v_adv.principal_amount + v_prev_adj + p_adjustment_amount)::NUMERIC(12,2);
    IF v_new_effective < 0 THEN
        RAISE EXCEPTION 'Adjustment (%) would make effective principal negative (%) for advance %.',
            p_adjustment_amount, v_new_effective, p_advance_id
            USING ERRCODE = '23514';
    END IF;

    SELECT COALESCE(SUM(ad.deduction_amount), 0)::NUMERIC(12,2)
      INTO v_finalized_ded
      FROM advance_deductions ad
      JOIN payment_statements ps
        ON ps.statement_id = ad.statement_id
     WHERE ad.advance_id = p_advance_id
       AND ps.payment_status <> 'DRAFT';

    v_total_excess_after := GREATEST(0, v_finalized_ded - v_new_effective)::NUMERIC(12,2);
    v_incremental_excess := GREATEST(0, v_total_excess_after - v_prev_excess)::NUMERIC(12,2);

    INSERT INTO advance_adjustments (
        farmer_id,
        advance_id,
        adjustment_amount,
        reason,
        excess_recovered_amount,
        refund_statement_id
    )
    VALUES (
        v_farmer_id,
        p_advance_id,
        p_adjustment_amount,
        v_reason,
        v_incremental_excess,
        NULL
    )
    RETURNING * INTO v_adj;

    -- Recalculate DRAFT once if present (also attaches pending refund).
    IF v_draft_stmt_id IS NOT NULL THEN
        PERFORM _recalculate_draft_locked(v_draft_stmt_id);
        SELECT *
          INTO v_adj
          FROM advance_adjustments aa
         WHERE aa.adjustment_id = v_adj.adjustment_id;
    END IF;

    RETURN v_adj;
END;
$$;

-- ---------------------------------------------------------------------------
-- 4. Permissions & Privilege Lockdown (Rule R1)
-- ---------------------------------------------------------------------------

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, dairy_app;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, dairy_app;

-- Application role may read tables and views, never directly INSERT/UPDATE/DELETE/TRUNCATE.
GRANT USAGE ON SCHEMA public TO dairy_app;
GRANT SELECT ON
    farmers,
    animals,
    payment_cycles,
    payment_statements,
    milk_collections,
    farmer_advances,
    advance_deductions,
    statement_payments,
    advance_adjustments,
    v_advance_balance,
    v_refund_state
TO dairy_app;

-- Revoke PUBLIC execute on all helper & procedure functions first.
REVOKE ALL ON FUNCTION business_today() FROM PUBLIC;
REVOKE ALL ON FUNCTION normalize_indian_phone(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION _compute_fifo_allocations(BIGINT, DATE, NUMERIC) FROM PUBLIC;
REVOKE ALL ON FUNCTION _recalculate_draft_locked(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION _delete_draft_locked(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION register_farmer(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, DATE) FROM PUBLIC;
REVOKE ALL ON FUNCTION update_farmer(BIGINT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, BOOLEAN) FROM PUBLIC;
REVOKE ALL ON FUNCTION upsert_animals(BIGINT, INTEGER, INTEGER, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION create_cycle(TEXT, DATE, DATE) FROM PUBLIC;
REVOKE ALL ON FUNCTION close_cycle(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION settle_cycle(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION intake_collection(BIGINT, DATE, TEXT, TEXT, NUMERIC, NUMERIC, NUMERIC, NUMERIC, TEXT, TIMESTAMPTZ) FROM PUBLIC;
REVOKE ALL ON FUNCTION correct_collection(BIGINT, DATE, TEXT, TEXT, NUMERIC, NUMERIC, NUMERIC, NUMERIC, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION void_collection(BIGINT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION generate_statement(BIGINT, BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION recalculate_draft(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION delete_draft(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION finalize_statement(BIGINT) FROM PUBLIC;
REVOKE ALL ON FUNCTION record_payment(BIGINT, NUMERIC, TEXT, DATE, TEXT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION reverse_payment(BIGINT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION issue_advance(BIGINT, TEXT, NUMERIC, DATE, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION cancel_advance(BIGINT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION record_adjustment(BIGINT, NUMERIC, TEXT) FROM PUBLIC;

-- Grant EXECUTE to dairy_app ONLY on business_today() and the 18 public stored procedures.
GRANT EXECUTE ON FUNCTION business_today() TO dairy_app;
GRANT EXECUTE ON FUNCTION register_farmer(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, DATE) TO dairy_app;
GRANT EXECUTE ON FUNCTION update_farmer(BIGINT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, BOOLEAN) TO dairy_app;
GRANT EXECUTE ON FUNCTION upsert_animals(BIGINT, INTEGER, INTEGER, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION create_cycle(TEXT, DATE, DATE) TO dairy_app;
GRANT EXECUTE ON FUNCTION close_cycle(BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION settle_cycle(BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION intake_collection(BIGINT, DATE, TEXT, TEXT, NUMERIC, NUMERIC, NUMERIC, NUMERIC, TEXT, TIMESTAMPTZ) TO dairy_app;
GRANT EXECUTE ON FUNCTION correct_collection(BIGINT, DATE, TEXT, TEXT, NUMERIC, NUMERIC, NUMERIC, NUMERIC, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION void_collection(BIGINT, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION generate_statement(BIGINT, BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION recalculate_draft(BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION delete_draft(BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION finalize_statement(BIGINT) TO dairy_app;
GRANT EXECUTE ON FUNCTION record_payment(BIGINT, NUMERIC, TEXT, DATE, TEXT, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION reverse_payment(BIGINT, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION issue_advance(BIGINT, TEXT, NUMERIC, DATE, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION cancel_advance(BIGINT, TEXT) TO dairy_app;
GRANT EXECUTE ON FUNCTION record_adjustment(BIGINT, NUMERIC, TEXT) TO dairy_app;

COMMIT;
