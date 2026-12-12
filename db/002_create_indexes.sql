-- 002_create_indexes.sql
-- Stage 3A: supporting indexes for common lookups, FIFO processing, and FKs.
-- Safe to run repeatedly.

BEGIN;

-- Full FK-supporting index, including assigned and voided collection history.
CREATE INDEX IF NOT EXISTS milk_collections_farmer_idx
    ON milk_collections (farmer_id);

CREATE INDEX IF NOT EXISTS milk_collections_unassigned_farmer_date_idx
    ON milk_collections (farmer_id, collection_date)
    WHERE payment_statement_id IS NULL AND voided_at IS NULL;

CREATE INDEX IF NOT EXISTS milk_collections_unassigned_date_idx
    ON milk_collections (collection_date)
    WHERE payment_statement_id IS NULL AND voided_at IS NULL;

CREATE INDEX IF NOT EXISTS milk_collections_statement_idx
    ON milk_collections (payment_statement_id);

-- Full index supports the farmer FK even when an advance is cancelled.
CREATE INDEX IF NOT EXISTS farmer_advances_farmer_idx
    ON farmer_advances (farmer_id);

CREATE INDEX IF NOT EXISTS farmer_advances_farmer_fifo_idx
    ON farmer_advances (farmer_id, advance_date, advance_id)
    WHERE NOT is_cancelled;

CREATE INDEX IF NOT EXISTS advance_deductions_statement_idx
    ON advance_deductions (statement_id);

CREATE INDEX IF NOT EXISTS advance_deductions_advance_idx
    ON advance_deductions (advance_id);

CREATE INDEX IF NOT EXISTS advance_adjustments_advance_idx
    ON advance_adjustments (advance_id);

CREATE INDEX IF NOT EXISTS advance_adjustments_refund_statement_idx
    ON advance_adjustments (refund_statement_id);

CREATE INDEX IF NOT EXISTS advance_adjustments_pending_farmer_idx
    ON advance_adjustments (farmer_id)
    WHERE excess_recovered_amount > 0 AND refund_statement_id IS NULL;

-- Full index supports the statement FK, including reversed payment history.
CREATE INDEX IF NOT EXISTS statement_payments_statement_idx
    ON statement_payments (statement_id);

CREATE INDEX IF NOT EXISTS statement_payments_active_statement_idx
    ON statement_payments (statement_id)
    WHERE NOT is_reversed;

CREATE INDEX IF NOT EXISTS payment_statements_farmer_idx
    ON payment_statements (farmer_id);

CREATE INDEX IF NOT EXISTS payment_statements_cycle_status_idx
    ON payment_statements (cycle_id, payment_status);

COMMIT;
