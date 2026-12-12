-- 004_guard_and_deferred_triggers.sql
-- Stage 3B only: same-row guard triggers and deferred cross-table integrity checks.
-- Requires Stage 3A files 001_create_tables.sql, 002_create_indexes.sql,
-- and 003_create_views.sql to have been run successfully.
-- PostgreSQL 14+
--
-- Important design boundary:
--   * BEFORE/AFTER guard triggers reject invalid writes. They do not update
--     totals or write to other business tables.
--   * DEFERRABLE constraint triggers validate final transaction state at COMMIT.
--   * Financial totals are written only by Stage 3C procedures.

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Small helper assertions used by deferred constraint triggers
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION assert_statement_totals(p_statement_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_exists BOOLEAN;
    v_total_litres NUMERIC(10,2);
    v_gross NUMERIC(12,2);
    v_refund_credits NUMERIC(12,2);
    v_deductions NUMERIC(12,2);
    v_actual_litres NUMERIC(10,2);
    v_actual_gross NUMERIC(12,2);
    v_actual_refunds NUMERIC(12,2);
    v_actual_deductions NUMERIC(12,2);
BEGIN
    SELECT TRUE,
           ps.total_milk_litres,
           ps.gross_milk_amount,
           ps.advance_refund_credits,
           ps.total_deductions
      INTO v_exists, v_total_litres, v_gross, v_refund_credits, v_deductions
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    -- A DRAFT may be deleted by delete_draft. Its final-state absence is valid.
    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT
        COALESCE(SUM(mc.quantity_litres), 0)::NUMERIC(10,2),
        COALESCE(SUM(mc.total_amount), 0)::NUMERIC(12,2)
      INTO v_actual_litres, v_actual_gross
      FROM milk_collections mc
     WHERE mc.payment_statement_id = p_statement_id
       AND mc.voided_at IS NULL;

    SELECT COALESCE(SUM(aa.excess_recovered_amount), 0)::NUMERIC(12,2)
      INTO v_actual_refunds
      FROM advance_adjustments aa
     WHERE aa.refund_statement_id = p_statement_id;

    SELECT COALESCE(SUM(ad.deduction_amount), 0)::NUMERIC(12,2)
      INTO v_actual_deductions
      FROM advance_deductions ad
     WHERE ad.statement_id = p_statement_id;

    IF v_total_litres IS DISTINCT FROM v_actual_litres
       OR v_gross IS DISTINCT FROM v_actual_gross
       OR v_refund_credits IS DISTINCT FROM v_actual_refunds
       OR v_deductions IS DISTINCT FROM v_actual_deductions THEN
        RAISE EXCEPTION
            'Statement % totals do not match source rows. Stored litres/gross/refunds/deductions: %/%/%/%. Actual: %/%/%/%.',
            p_statement_id,
            v_total_litres, v_gross, v_refund_credits, v_deductions,
            v_actual_litres, v_actual_gross, v_actual_refunds, v_actual_deductions
            USING ERRCODE = '23514';
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION assert_advance_integrity(p_advance_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_exists BOOLEAN;
    v_farmer_id BIGINT;
    v_is_cancelled BOOLEAN;
    v_effective_principal NUMERIC(12,2);
    v_finalized_deductions NUMERIC(12,2);
    v_stored_excess NUMERIC(12,2);
    v_expected_excess NUMERIC(12,2);
    v_any_deductions BOOLEAN;
    v_any_adjustments BOOLEAN;
BEGIN
    SELECT TRUE, fa.farmer_id, fa.is_cancelled,
           (fa.principal_amount + COALESCE((
               SELECT SUM(aa.adjustment_amount)
                 FROM advance_adjustments aa
                WHERE aa.advance_id = fa.advance_id
           ), 0))::NUMERIC(12,2)
      INTO v_exists, v_farmer_id, v_is_cancelled, v_effective_principal
      FROM farmer_advances fa
     WHERE fa.advance_id = p_advance_id;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT COALESCE(SUM(ad.deduction_amount), 0)::NUMERIC(12,2)
      INTO v_finalized_deductions
      FROM advance_deductions ad
      JOIN payment_statements ps
        ON ps.statement_id = ad.statement_id
     WHERE ad.advance_id = p_advance_id
       AND ps.payment_status <> 'DRAFT';

    SELECT COALESCE(SUM(aa.excess_recovered_amount), 0)::NUMERIC(12,2)
      INTO v_stored_excess
      FROM advance_adjustments aa
     WHERE aa.advance_id = p_advance_id;

    v_expected_excess :=
        GREATEST(0, v_finalized_deductions - v_effective_principal)::NUMERIC(12,2);

    IF v_effective_principal < 0 THEN
        RAISE EXCEPTION
            'Advance % has negative effective principal (%).',
            p_advance_id, v_effective_principal
            USING ERRCODE = '23514';
    END IF;

    IF v_stored_excess IS DISTINCT FROM v_expected_excess THEN
        RAISE EXCEPTION
            'Advance % excess-refund ledger mismatch. Stored incremental excess: %, expected cumulative excess: %.',
            p_advance_id, v_stored_excess, v_expected_excess
            USING ERRCODE = '23514';
    END IF;

    IF v_is_cancelled THEN
        SELECT EXISTS (
            SELECT 1 FROM advance_deductions ad
             WHERE ad.advance_id = p_advance_id
        ) INTO v_any_deductions;

        SELECT EXISTS (
            SELECT 1 FROM advance_adjustments aa
             WHERE aa.advance_id = p_advance_id
        ) INTO v_any_adjustments;

        IF v_any_deductions OR v_any_adjustments THEN
            RAISE EXCEPTION
                'Cancelled advance % cannot have deductions or adjustments.',
                p_advance_id
                USING ERRCODE = '23514';
        END IF;
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION assert_statement_payment_integrity(p_statement_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(20);
    v_net NUMERIC(12,2);
    v_active_paid NUMERIC(12,2);
    v_any_payment BOOLEAN;
BEGIN
    SELECT ps.payment_status, ps.net_payable_amount
      INTO v_status, v_net
      FROM payment_statements ps
     WHERE ps.statement_id = p_statement_id;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    SELECT
        COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0)::NUMERIC(12,2),
        EXISTS (SELECT 1 FROM statement_payments sp2
                 WHERE sp2.statement_id = p_statement_id)
      INTO v_active_paid, v_any_payment
      FROM statement_payments sp
     WHERE sp.statement_id = p_statement_id;

    IF v_status = 'DRAFT' AND v_any_payment THEN
        RAISE EXCEPTION
            'DRAFT statement % cannot have payment records.',
            p_statement_id
            USING ERRCODE = '23514';
    END IF;

    IF v_active_paid > v_net THEN
        RAISE EXCEPTION
            'Statement % has active payments (%) greater than net payable (%).',
            p_statement_id, v_active_paid, v_net
            USING ERRCODE = '23514';
    END IF;

    IF v_status = 'FINALIZED' AND v_active_paid <> 0 THEN
        RAISE EXCEPTION
            'FINALIZED statement % must have zero active payments; active amount is %.',
            p_statement_id, v_active_paid
            USING ERRCODE = '23514';
    END IF;

    IF v_status = 'PARTIALLY_PAID'
       AND (v_active_paid <= 0 OR v_active_paid >= v_net) THEN
        RAISE EXCEPTION
            'PARTIALLY_PAID statement % must have active payments greater than zero and less than net payable. Paid: %, net: %.',
            p_statement_id, v_active_paid, v_net
            USING ERRCODE = '23514';
    END IF;

    IF v_status = 'PAID' AND v_active_paid IS DISTINCT FROM v_net THEN
        RAISE EXCEPTION
            'PAID statement % must have active payments exactly equal to net payable. Paid: %, net: %.',
            p_statement_id, v_active_paid, v_net
            USING ERRCODE = '23514';
    END IF;

    -- A zero-net statement must complete DRAFT -> FINALIZED -> PAID
    -- within one transaction and must not be committed as FINALIZED.
    IF v_status = 'FINALIZED' AND v_net = 0 THEN
        RAISE EXCEPTION
            'Zero-payable statement % must be PAID in the same transaction that finalizes it.',
            p_statement_id
            USING ERRCODE = '23514';
    END IF;
END;
$$;

-- ---------------------------------------------------------------------------
-- 2. Generic deferred-trigger dispatchers
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION deferred_check_statement_totals()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_ids BIGINT[] := ARRAY[]::BIGINT[];
    v_id BIGINT;
BEGIN
    IF TG_TABLE_NAME = 'payment_statements' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.statement_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.statement_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'milk_collections' THEN
        IF TG_OP <> 'INSERT' AND OLD.payment_statement_id IS NOT NULL THEN
            v_ids := array_append(v_ids, OLD.payment_statement_id);
        END IF;
        IF TG_OP <> 'DELETE' AND NEW.payment_statement_id IS NOT NULL THEN
            v_ids := array_append(v_ids, NEW.payment_statement_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'advance_deductions' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.statement_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.statement_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'advance_adjustments' THEN
        IF TG_OP <> 'INSERT' AND OLD.refund_statement_id IS NOT NULL THEN
            v_ids := array_append(v_ids, OLD.refund_statement_id);
        END IF;
        IF TG_OP <> 'DELETE' AND NEW.refund_statement_id IS NOT NULL THEN
            v_ids := array_append(v_ids, NEW.refund_statement_id);
        END IF;
    END IF;

    FOREACH v_id IN ARRAY v_ids LOOP
        IF v_id IS NOT NULL THEN
            PERFORM assert_statement_totals(v_id);
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION deferred_check_advance_integrity()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_ids BIGINT[] := ARRAY[]::BIGINT[];
    v_id BIGINT;
BEGIN
    IF TG_TABLE_NAME = 'farmer_advances' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.advance_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.advance_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'advance_deductions' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.advance_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.advance_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'advance_adjustments' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.advance_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.advance_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'payment_statements' THEN
        IF TG_OP <> 'INSERT' THEN
            SELECT COALESCE(array_agg(DISTINCT ad.advance_id), ARRAY[]::BIGINT[])
              INTO v_ids
              FROM advance_deductions ad
             WHERE ad.statement_id = OLD.statement_id;
        END IF;
        IF TG_OP <> 'DELETE' THEN
            SELECT v_ids || COALESCE(array_agg(DISTINCT ad.advance_id), ARRAY[]::BIGINT[])
              INTO v_ids
              FROM advance_deductions ad
             WHERE ad.statement_id = NEW.statement_id;
        END IF;
    END IF;

    FOREACH v_id IN ARRAY v_ids LOOP
        IF v_id IS NOT NULL THEN
            PERFORM assert_advance_integrity(v_id);
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION deferred_check_statement_payments()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_ids BIGINT[] := ARRAY[]::BIGINT[];
    v_id BIGINT;
BEGIN
    IF TG_TABLE_NAME = 'payment_statements' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.statement_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.statement_id);
        END IF;
    ELSIF TG_TABLE_NAME = 'statement_payments' THEN
        IF TG_OP <> 'INSERT' THEN
            v_ids := array_append(v_ids, OLD.statement_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            v_ids := array_append(v_ids, NEW.statement_id);
        END IF;
    END IF;

    FOREACH v_id IN ARRAY v_ids LOOP
        IF v_id IS NOT NULL THEN
            PERFORM assert_statement_payment_integrity(v_id);
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$;

-- ---------------------------------------------------------------------------
-- 3. Same-row guard trigger functions
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION guard_farmer_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Farmers are historical records and cannot be deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.farmer_id IS DISTINCT FROM OLD.farmer_id THEN
        RAISE EXCEPTION 'farmer_id is immutable.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.farmer_code IS DISTINCT FROM OLD.farmer_code THEN
        RAISE EXCEPTION 'farmer_code is immutable.'
            USING ERRCODE = '55000';
    END IF;

    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_animal_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Animal-count records are maintained through upsert and cannot be deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.animal_record_id IS DISTINCT FROM OLD.animal_record_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id THEN
        RAISE EXCEPTION 'Animal record identity and farmer ownership are immutable.'
            USING ERRCODE = '55000';
    END IF;

    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_cycle_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_has_draft BOOLEAN;
    v_has_unassigned BOOLEAN;
    v_all_paid BOOLEAN;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Payment cycles cannot be deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.cycle_id IS DISTINCT FROM OLD.cycle_id
       OR NEW.start_date IS DISTINCT FROM OLD.start_date
       OR NEW.end_date IS DISTINCT FROM OLD.end_date THEN
        RAISE EXCEPTION 'Cycle identity and date boundaries are immutable.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
        IF NEW.closed_at IS DISTINCT FROM OLD.closed_at THEN
            RAISE EXCEPTION 'closed_at can change only during a valid cycle status transition.'
                USING ERRCODE = '55000';
        END IF;
        RETURN NEW;
    END IF;

    IF OLD.status = 'OPEN' AND NEW.status = 'CLOSED' THEN
        IF business_today() <= OLD.end_date THEN
            RAISE EXCEPTION 'A cycle can close only after its end date.'
                USING ERRCODE = '23514';
        END IF;

        SELECT EXISTS (
            SELECT 1
              FROM payment_statements ps
             WHERE ps.cycle_id = OLD.cycle_id
               AND ps.payment_status = 'DRAFT'
        ) INTO v_has_draft;

        IF v_has_draft THEN
            RAISE EXCEPTION 'A cycle cannot close while any DRAFT statement exists.'
                USING ERRCODE = '23514';
        END IF;

        SELECT EXISTS (
            SELECT 1
              FROM milk_collections mc
             WHERE mc.collection_date BETWEEN OLD.start_date AND OLD.end_date
               AND mc.payment_statement_id IS NULL
               AND mc.voided_at IS NULL
        ) INTO v_has_unassigned;

        IF v_has_unassigned THEN
            RAISE EXCEPTION 'A cycle cannot close while unassigned, non-voided collections remain in its date range.'
                USING ERRCODE = '23514';
        END IF;

        IF NEW.closed_at IS NULL THEN
            RAISE EXCEPTION 'closed_at is required when closing a cycle.'
                USING ERRCODE = '23514';
        END IF;

        RETURN NEW;
    ELSIF OLD.status = 'CLOSED' AND NEW.status = 'PAID' THEN
        SELECT NOT EXISTS (
            SELECT 1
              FROM payment_statements ps
             WHERE ps.cycle_id = OLD.cycle_id
               AND ps.payment_status <> 'PAID'
        ) INTO v_all_paid;

        IF NOT v_all_paid THEN
            RAISE EXCEPTION 'A cycle can become PAID only when every statement is PAID.'
                USING ERRCODE = '23514';
        END IF;

        IF NEW.closed_at IS DISTINCT FROM OLD.closed_at THEN
            RAISE EXCEPTION 'closed_at must remain unchanged when a cycle becomes PAID.'
                USING ERRCODE = '23514';
        END IF;

        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'Invalid payment-cycle status transition: % -> %.',
        OLD.status, NEW.status
        USING ERRCODE = '23514';
END;
$$;

CREATE OR REPLACE FUNCTION guard_statement_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_active_paid NUMERIC(12,2);
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.payment_status <> 'DRAFT' THEN
            RAISE EXCEPTION 'Only a DRAFT statement may be deleted.'
                USING ERRCODE = '55000';
        END IF;
        RETURN OLD;
    END IF;

    IF TG_OP = 'INSERT' THEN
        IF NEW.payment_status <> 'DRAFT' OR NEW.finalized_at IS NOT NULL THEN
            RAISE EXCEPTION 'New statements must begin as DRAFT with finalized_at NULL.'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.statement_id IS DISTINCT FROM OLD.statement_id
       OR NEW.cycle_id IS DISTINCT FROM OLD.cycle_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id
       OR NEW.generated_at IS DISTINCT FROM OLD.generated_at THEN
        RAISE EXCEPTION 'Statement identity, ownership, cycle, and generated_at are immutable.'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.payment_status <> 'DRAFT' THEN
        IF NEW.total_milk_litres IS DISTINCT FROM OLD.total_milk_litres
           OR NEW.gross_milk_amount IS DISTINCT FROM OLD.gross_milk_amount
           OR NEW.advance_refund_credits IS DISTINCT FROM OLD.advance_refund_credits
           OR NEW.total_deductions IS DISTINCT FROM OLD.total_deductions
           OR NEW.net_payable_amount IS DISTINCT FROM OLD.net_payable_amount
           OR NEW.finalized_at IS DISTINCT FROM OLD.finalized_at THEN
            RAISE EXCEPTION 'Financial fields of a non-DRAFT statement are immutable.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF OLD.payment_status = 'DRAFT' AND NEW.payment_status = 'DRAFT' THEN
        IF NEW.finalized_at IS DISTINCT FROM OLD.finalized_at THEN
            RAISE EXCEPTION 'finalized_at can only be set during DRAFT -> FINALIZED.'
                USING ERRCODE = '55000';
        END IF;
    ELSIF OLD.payment_status IS DISTINCT FROM NEW.payment_status THEN
        IF OLD.payment_status = 'DRAFT' AND NEW.payment_status = 'FINALIZED' THEN
            IF NEW.finalized_at IS NULL THEN
                RAISE EXCEPTION 'finalized_at is required when finalizing a statement.'
                    USING ERRCODE = '23514';
            END IF;
        ELSIF OLD.payment_status = 'FINALIZED'
              AND NEW.payment_status = 'PARTIALLY_PAID' THEN
            IF NEW.finalized_at IS NULL THEN
                RAISE EXCEPTION 'A finalized statement must retain finalized_at.'
                    USING ERRCODE = '23514';
            END IF;
        ELSIF OLD.payment_status = 'FINALIZED'
              AND NEW.payment_status = 'PAID' THEN
            SELECT COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0)
              INTO v_active_paid
              FROM statement_payments sp
             WHERE sp.statement_id = OLD.statement_id;

            IF NEW.net_payable_amount = 0 THEN
                IF v_active_paid <> 0 THEN
                    RAISE EXCEPTION 'Zero-payable statement cannot have active payments.'
                        USING ERRCODE = '23514';
                END IF;
            ELSIF v_active_paid IS DISTINCT FROM NEW.net_payable_amount THEN
                RAISE EXCEPTION 'FINALIZED -> PAID requires net payable = 0 or active payments equal to net payable.'
                    USING ERRCODE = '23514';
            END IF;
        ELSIF OLD.payment_status = 'PARTIALLY_PAID'
              AND NEW.payment_status = 'FINALIZED' THEN
            SELECT COALESCE(SUM(sp.amount_paid) FILTER (WHERE NOT sp.is_reversed), 0)
              INTO v_active_paid
              FROM statement_payments sp
             WHERE sp.statement_id = OLD.statement_id;

            IF v_active_paid <> 0 THEN
                RAISE EXCEPTION 'A partially paid statement can return to FINALIZED only after all payments are reversed.'
                    USING ERRCODE = '23514';
            END IF;
        ELSIF OLD.payment_status = 'PARTIALLY_PAID'
              AND NEW.payment_status = 'PAID' THEN
            NULL; -- Exact settlement is verified by the deferred payment constraint.
        ELSE
            RAISE EXCEPTION 'Invalid statement status transition: % -> %.',
                OLD.payment_status, NEW.payment_status
                USING ERRCODE = '23514';
        END IF;
    ELSIF OLD.payment_status = 'PAID' THEN
        RAISE EXCEPTION 'PAID statements are permanently locked.'
            USING ERRCODE = '55000';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_collection_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_old_status VARCHAR(20);
    v_new_status VARCHAR(20);
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Milk collections are voided, not deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'INSERT' THEN
        RETURN NEW;
    END IF;

    IF NEW.collection_id IS DISTINCT FROM OLD.collection_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id
       OR NEW.collected_at IS DISTINCT FROM OLD.collected_at THEN
        RAISE EXCEPTION 'Collection identity, farmer, and collected_at are immutable.'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.voided_at IS NOT NULL THEN
        RAISE EXCEPTION 'A voided collection cannot be edited.'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.payment_statement_id IS NOT NULL THEN
        SELECT ps.payment_status
          INTO v_old_status
          FROM payment_statements ps
         WHERE ps.statement_id = OLD.payment_statement_id;

        IF v_old_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'Collections on non-DRAFT statements are immutable.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF NEW.payment_statement_id IS NOT NULL THEN
        SELECT ps.payment_status
          INTO v_new_status
          FROM payment_statements ps
         WHERE ps.statement_id = NEW.payment_statement_id;

        IF v_new_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'A collection may be assigned only to a DRAFT statement.'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF OLD.voided_at IS NOT NULL AND NEW.voided_at IS DISTINCT FROM OLD.voided_at THEN
        RAISE EXCEPTION 'A collection cannot be unvoided.'
            USING ERRCODE = '55000';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_advance_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_has_deductions BOOLEAN;
    v_has_adjustments BOOLEAN;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Advances are cancelled, not deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.advance_id IS DISTINCT FROM OLD.advance_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id THEN
        RAISE EXCEPTION 'Advance identity and farmer ownership are immutable.'
            USING ERRCODE = '55000';
    END IF;

    IF NEW.principal_amount IS DISTINCT FROM OLD.principal_amount
       OR NEW.advance_date IS DISTINCT FROM OLD.advance_date
       OR NEW.advance_type IS DISTINCT FROM OLD.advance_type THEN
        SELECT EXISTS (
            SELECT 1 FROM advance_deductions ad
             WHERE ad.advance_id = OLD.advance_id
        ) INTO v_has_deductions;

        SELECT EXISTS (
            SELECT 1 FROM advance_adjustments aa
             WHERE aa.advance_id = OLD.advance_id
        ) INTO v_has_adjustments;

        IF v_has_deductions OR v_has_adjustments THEN
            RAISE EXCEPTION 'Advance principal, date, and type are immutable after deductions or adjustments exist.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF OLD.is_cancelled AND NOT NEW.is_cancelled THEN
        RAISE EXCEPTION 'A cancelled advance cannot be reactivated.'
            USING ERRCODE = '55000';
    END IF;

    IF NOT OLD.is_cancelled AND NEW.is_cancelled THEN
        SELECT EXISTS (
            SELECT 1 FROM advance_deductions ad
             WHERE ad.advance_id = OLD.advance_id
        ) INTO v_has_deductions;

        SELECT EXISTS (
            SELECT 1 FROM advance_adjustments aa
             WHERE aa.advance_id = OLD.advance_id
        ) INTO v_has_adjustments;

        IF v_has_deductions OR v_has_adjustments THEN
            RAISE EXCEPTION 'An advance can be cancelled only when it has no deductions or adjustments.'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF OLD.is_cancelled AND (
        NEW.principal_amount IS DISTINCT FROM OLD.principal_amount
        OR NEW.advance_date IS DISTINCT FROM OLD.advance_date
        OR NEW.advance_type IS DISTINCT FROM OLD.advance_type
        OR NEW.notes IS DISTINCT FROM OLD.notes
        OR NEW.cancelled_at IS DISTINCT FROM OLD.cancelled_at
        OR NEW.cancel_reason IS DISTINCT FROM OLD.cancel_reason
    ) THEN
        RAISE EXCEPTION 'A cancelled advance is immutable.'
            USING ERRCODE = '55000';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_deduction_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    IF TG_OP = 'DELETE' THEN
        SELECT ps.payment_status
          INTO v_status
          FROM payment_statements ps
         WHERE ps.statement_id = OLD.statement_id;

        IF v_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'Deductions on non-DRAFT statements are immutable.'
                USING ERRCODE = '55000';
        END IF;
        RETURN OLD;
    END IF;

    IF TG_OP = 'INSERT' THEN
        SELECT ps.payment_status
          INTO v_status
          FROM payment_statements ps
         WHERE ps.statement_id = NEW.statement_id;

        IF v_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'Deductions may be inserted only for a DRAFT statement.'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1 FROM farmer_advances fa
             WHERE fa.advance_id = NEW.advance_id
               AND fa.is_cancelled
        ) THEN
            RAISE EXCEPTION 'A cancelled advance cannot receive deductions.'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.deduction_id IS DISTINCT FROM OLD.deduction_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id
       OR NEW.advance_id IS DISTINCT FROM OLD.advance_id
       OR NEW.statement_id IS DISTINCT FROM OLD.statement_id
       OR NEW.deducted_at IS DISTINCT FROM OLD.deducted_at THEN
        RAISE EXCEPTION 'Deduction identity and ownership fields are immutable; change the amount or replace a DRAFT deduction.'
            USING ERRCODE = '55000';
    END IF;

    SELECT ps.payment_status
      INTO v_status
      FROM payment_statements ps
     WHERE ps.statement_id = OLD.statement_id;

    IF v_status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'Deductions on non-DRAFT statements are immutable.'
            USING ERRCODE = '55000';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_payment_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Payment records are reversed, not deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'INSERT' THEN
        SELECT ps.payment_status
          INTO v_status
          FROM payment_statements ps
         WHERE ps.statement_id = NEW.statement_id;

        IF v_status NOT IN ('FINALIZED', 'PARTIALLY_PAID') THEN
            RAISE EXCEPTION 'Payments may be recorded only on FINALIZED or PARTIALLY_PAID statements.'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.payment_id IS DISTINCT FROM OLD.payment_id
       OR NEW.statement_id IS DISTINCT FROM OLD.statement_id
       OR NEW.payment_date IS DISTINCT FROM OLD.payment_date
       OR NEW.paid_at IS DISTINCT FROM OLD.paid_at
       OR NEW.amount_paid IS DISTINCT FROM OLD.amount_paid
       OR NEW.payment_mode IS DISTINCT FROM OLD.payment_mode
       OR NEW.transaction_reference IS DISTINCT FROM OLD.transaction_reference
       OR NEW.notes IS DISTINCT FROM OLD.notes THEN
        RAISE EXCEPTION 'Payment details are immutable; a payment can only be reversed.'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.is_reversed OR NOT NEW.is_reversed THEN
        RAISE EXCEPTION 'The only permitted payment update is a one-way FALSE -> TRUE reversal.'
            USING ERRCODE = '55000';
    END IF;

    SELECT ps.payment_status
      INTO v_status
      FROM payment_statements ps
     WHERE ps.statement_id = OLD.statement_id;

    IF v_status IS DISTINCT FROM 'PARTIALLY_PAID' THEN
        RAISE EXCEPTION 'A payment can be reversed only while its statement is PARTIALLY_PAID.'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.reversed_at IS NULL OR NEW.reversal_reason IS NULL
       OR BTRIM(NEW.reversal_reason) = '' THEN
        RAISE EXCEPTION 'A reversal requires reversed_at and a non-empty reversal_reason.'
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_adjustment_row()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_old_status VARCHAR(20);
    v_new_status VARCHAR(20);
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Advance adjustments are permanent historical records and cannot be deleted.'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'INSERT' THEN
        IF EXISTS (
            SELECT 1 FROM farmer_advances fa
             WHERE fa.advance_id = NEW.advance_id
               AND fa.is_cancelled
        ) THEN
            RAISE EXCEPTION 'A cancelled advance cannot receive an adjustment.'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.adjustment_id IS DISTINCT FROM OLD.adjustment_id
       OR NEW.farmer_id IS DISTINCT FROM OLD.farmer_id
       OR NEW.advance_id IS DISTINCT FROM OLD.advance_id
       OR NEW.adjustment_amount IS DISTINCT FROM OLD.adjustment_amount
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.excess_recovered_amount IS DISTINCT FROM OLD.excess_recovered_amount
       OR NEW.adjusted_at IS DISTINCT FROM OLD.adjusted_at THEN
        RAISE EXCEPTION 'Adjustment details are immutable; only the refund_statement_id link may change.'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.refund_statement_id IS NOT NULL THEN
        SELECT ps.payment_status
          INTO v_old_status
          FROM payment_statements ps
         WHERE ps.statement_id = OLD.refund_statement_id;

        IF v_old_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'A refund link is frozen once its statement is no longer DRAFT.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF NEW.refund_statement_id IS NOT NULL THEN
        SELECT ps.payment_status
          INTO v_new_status
          FROM payment_statements ps
         WHERE ps.statement_id = NEW.refund_statement_id;

        IF v_new_status IS DISTINCT FROM 'DRAFT' THEN
            RAISE EXCEPTION 'A refund can be linked only to a DRAFT statement.'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------------
-- 4. Attach guard triggers (drop/recreate makes this file safely rerunnable)
-- ---------------------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_farmers_guard ON farmers;
CREATE TRIGGER trg_farmers_guard
BEFORE UPDATE OR DELETE ON farmers
FOR EACH ROW EXECUTE FUNCTION guard_farmer_row();

DROP TRIGGER IF EXISTS trg_animals_guard ON animals;
CREATE TRIGGER trg_animals_guard
BEFORE UPDATE OR DELETE ON animals
FOR EACH ROW EXECUTE FUNCTION guard_animal_row();

DROP TRIGGER IF EXISTS trg_payment_cycles_guard ON payment_cycles;
CREATE TRIGGER trg_payment_cycles_guard
BEFORE UPDATE OR DELETE ON payment_cycles
FOR EACH ROW EXECUTE FUNCTION guard_cycle_row();

DROP TRIGGER IF EXISTS trg_payment_statements_guard ON payment_statements;
CREATE TRIGGER trg_payment_statements_guard
BEFORE INSERT OR UPDATE OR DELETE ON payment_statements
FOR EACH ROW EXECUTE FUNCTION guard_statement_row();

DROP TRIGGER IF EXISTS trg_milk_collections_guard ON milk_collections;
CREATE TRIGGER trg_milk_collections_guard
BEFORE UPDATE OR DELETE ON milk_collections
FOR EACH ROW EXECUTE FUNCTION guard_collection_row();

DROP TRIGGER IF EXISTS trg_farmer_advances_guard ON farmer_advances;
CREATE TRIGGER trg_farmer_advances_guard
BEFORE UPDATE OR DELETE ON farmer_advances
FOR EACH ROW EXECUTE FUNCTION guard_advance_row();

DROP TRIGGER IF EXISTS trg_advance_deductions_guard ON advance_deductions;
CREATE TRIGGER trg_advance_deductions_guard
BEFORE INSERT OR UPDATE OR DELETE ON advance_deductions
FOR EACH ROW EXECUTE FUNCTION guard_deduction_row();

DROP TRIGGER IF EXISTS trg_statement_payments_guard ON statement_payments;
CREATE TRIGGER trg_statement_payments_guard
BEFORE INSERT OR UPDATE OR DELETE ON statement_payments
FOR EACH ROW EXECUTE FUNCTION guard_payment_row();

DROP TRIGGER IF EXISTS trg_advance_adjustments_guard ON advance_adjustments;
CREATE TRIGGER trg_advance_adjustments_guard
BEFORE INSERT OR UPDATE OR DELETE ON advance_adjustments
FOR EACH ROW EXECUTE FUNCTION guard_adjustment_row();

-- updated_at is maintained by the farmer/animal guard triggers above.
-- No trigger writes totals or modifies a different table.

-- ---------------------------------------------------------------------------
-- 5. Attach deferred constraint triggers (validate final state at COMMIT)
-- ---------------------------------------------------------------------------

-- Statement totals must match collections, linked refund credits, and deductions.
DROP TRIGGER IF EXISTS ct_statement_totals_statements ON payment_statements;
CREATE CONSTRAINT TRIGGER ct_statement_totals_statements
AFTER INSERT OR UPDATE OR DELETE ON payment_statements
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_totals();

DROP TRIGGER IF EXISTS ct_statement_totals_collections ON milk_collections;
CREATE CONSTRAINT TRIGGER ct_statement_totals_collections
AFTER INSERT OR UPDATE OR DELETE ON milk_collections
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_totals();

DROP TRIGGER IF EXISTS ct_statement_totals_deductions ON advance_deductions;
CREATE CONSTRAINT TRIGGER ct_statement_totals_deductions
AFTER INSERT OR UPDATE OR DELETE ON advance_deductions
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_totals();

DROP TRIGGER IF EXISTS ct_statement_totals_adjustments ON advance_adjustments;
CREATE CONSTRAINT TRIGGER ct_statement_totals_adjustments
AFTER INSERT OR UPDATE OR DELETE ON advance_adjustments
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_totals();

-- For every advance, finalized deductions cannot exceed effective principal
-- without an exactly matching incremental excess-refund ledger.
DROP TRIGGER IF EXISTS ct_advance_integrity_advances ON farmer_advances;
CREATE CONSTRAINT TRIGGER ct_advance_integrity_advances
AFTER INSERT OR UPDATE OR DELETE ON farmer_advances
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_advance_integrity();

DROP TRIGGER IF EXISTS ct_advance_integrity_deductions ON advance_deductions;
CREATE CONSTRAINT TRIGGER ct_advance_integrity_deductions
AFTER INSERT OR UPDATE OR DELETE ON advance_deductions
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_advance_integrity();

DROP TRIGGER IF EXISTS ct_advance_integrity_adjustments ON advance_adjustments;
CREATE CONSTRAINT TRIGGER ct_advance_integrity_adjustments
AFTER INSERT OR UPDATE OR DELETE ON advance_adjustments
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_advance_integrity();

DROP TRIGGER IF EXISTS ct_advance_integrity_statements ON payment_statements;
CREATE CONSTRAINT TRIGGER ct_advance_integrity_statements
AFTER INSERT OR UPDATE OR DELETE ON payment_statements
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_advance_integrity();

-- Active payments cannot exceed net payable; PAID means exact settlement.
DROP TRIGGER IF EXISTS ct_statement_payments_payments ON statement_payments;
CREATE CONSTRAINT TRIGGER ct_statement_payments_payments
AFTER INSERT OR UPDATE OR DELETE ON statement_payments
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_payments();

DROP TRIGGER IF EXISTS ct_statement_payments_statements ON payment_statements;
CREATE CONSTRAINT TRIGGER ct_statement_payments_statements
AFTER INSERT OR UPDATE OR DELETE ON payment_statements
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION deferred_check_statement_payments();

COMMIT;
