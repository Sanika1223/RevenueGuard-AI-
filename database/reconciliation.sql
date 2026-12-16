-- Aggregate the one-to-many payment ledger before joining to avoid duplicating values.
CREATE VIEW IF NOT EXISTS reconciliation AS
WITH payment_summary AS (
 SELECT transaction_id,
 SUM(CASE WHEN event_type='CAPTURE' THEN amount_paise ELSE 0 END) AS captured_paise,
 SUM(CASE WHEN event_type='DISBURSEMENT' THEN amount_paise ELSE 0 END) AS disbursed_paise,
 COUNT(CASE WHEN event_type='DISBURSEMENT' THEN 1 END) AS disbursement_count,
 COUNT(DISTINCT CASE WHEN event_type='DISBURSEMENT' THEN payment_ref END) AS disbursement_refs
 FROM payments GROUP BY transaction_id
), baseline AS (
 SELECT t.*, i.invoice_paise, d.applied_discount_paise,
 p.captured_paise, p.disbursed_paise, p.disbursement_count, p.disbursement_refs,
 r.approved_refund_paise, r.paid_refund_paise, c.contract_cost_paise, c.actual_cost_paise,
 t.gross_paise-t.approved_discount_paise AS authorized_net_paise,
 t.gross_paise-d.applied_discount_paise AS expected_invoice_paise
 FROM transactions t JOIN invoices i ON i.transaction_id=t.transaction_id
 JOIN discounts d ON d.transaction_id=t.transaction_id
 JOIN payment_summary p ON p.transaction_id=t.transaction_id
 JOIN refunds r ON r.transaction_id=t.transaction_id
 JOIN product_costs c ON c.transaction_id=t.transaction_id
)
SELECT *,
 CASE WHEN disbursement_count>disbursement_refs AND disbursed_paise>approved_disbursement_paise
      THEN disbursed_paise-approved_disbursement_paise ELSE 0 END AS duplicate_payment_paise,
 CASE WHEN expected_invoice_paise>invoice_paise THEN expected_invoice_paise-invoice_paise ELSE 0 END AS invoice_mismatch_paise,
 CASE WHEN applied_discount_paise>approved_discount_paise THEN applied_discount_paise-approved_discount_paise ELSE 0 END AS excessive_discount_paise,
 CASE WHEN paid_refund_paise>approved_refund_paise THEN paid_refund_paise-approved_refund_paise ELSE 0 END AS refund_discrepancy_paise,
 CASE WHEN actual_cost_paise>contract_cost_paise THEN actual_cost_paise-contract_cost_paise ELSE 0 END AS margin_loss_paise,
 captured_paise-invoice_paise AS capture_variance_paise
FROM baseline;
