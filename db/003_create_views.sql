-- 003_create_views.sql
-- Stage 3A: derived advance balance and refund-state views.
-- These views do not store or mutate financial values.
-- Safe to run repeatedly.

BEGIN;

CREATE OR REPLACE VIEW v_advance_balance AS
WITH adjustment_totals AS (
    SELECT
        aa.advance_id,
        SUM(aa.adjustment_amount)::NUMERIC(12,2) AS total_adjustments
    FROM advance_adjustments aa
    GROUP BY aa.advance_id
),
finalized_deduction_totals AS (
    SELECT
        ad.advance_id,
        SUM(ad.deduction_amount)::NUMERIC(12,2) AS finalized_deductions
    FROM advance_deductions ad
    JOIN payment_statements ps
      ON ps.statement_id = ad.statement_id
    WHERE ps.payment_status <> 'DRAFT'
    GROUP BY ad.advance_id
),
balances AS (
    SELECT
        fa.advance_id,
        fa.farmer_id,
        fa.advance_date,
        fa.advance_type,
        fa.principal_amount,
        fa.is_cancelled,
        (fa.principal_amount + COALESCE(at.total_adjustments, 0))::NUMERIC(12,2)
            AS effective_principal,
        COALESCE(fdt.finalized_deductions, 0)::NUMERIC(12,2)
            AS finalized_deductions
    FROM farmer_advances fa
    LEFT JOIN adjustment_totals at
      ON at.advance_id = fa.advance_id
    LEFT JOIN finalized_deduction_totals fdt
      ON fdt.advance_id = fa.advance_id
)
SELECT
    advance_id,
    farmer_id,
    advance_date,
    advance_type,
    principal_amount,
    effective_principal,
    finalized_deductions,
    GREATEST(0, effective_principal - finalized_deductions)::NUMERIC(12,2)
        AS outstanding_amount,
    CASE
        WHEN is_cancelled THEN 'CANCELLED'
        WHEN GREATEST(0, effective_principal - finalized_deductions) = 0
            THEN 'SETTLED'
        WHEN finalized_deductions > 0 THEN 'PARTIALLY_SETTLED'
        ELSE 'OPEN'
    END AS advance_status
FROM balances;

CREATE OR REPLACE VIEW v_refund_state AS
SELECT
    aa.adjustment_id,
    aa.farmer_id,
    aa.advance_id,
    aa.excess_recovered_amount,
    aa.refund_statement_id,
    CASE
        WHEN aa.excess_recovered_amount = 0 THEN 'NOT_REQUIRED'
        WHEN aa.refund_statement_id IS NULL THEN 'PENDING_REFUND'
        WHEN ps.payment_status = 'DRAFT' THEN 'APPLIED_TO_DRAFT'
        WHEN ps.payment_status IN ('FINALIZED', 'PARTIALLY_PAID') THEN 'CREDITED'
        WHEN ps.payment_status = 'PAID' THEN 'REFUNDED'
        ELSE 'PENDING_REFUND'
    END AS refund_state
FROM advance_adjustments aa
LEFT JOIN payment_statements ps
  ON ps.statement_id = aa.refund_statement_id;

COMMIT;
