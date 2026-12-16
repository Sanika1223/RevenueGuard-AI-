-- 1. Estimated revenue leakage by pattern (excludes dismissed investigations).
SELECT leakage_type, COUNT(*) AS cases,
 ROUND(SUM(detected_paise)/100.0,2) AS estimated_loss_inr
FROM cases WHERE status <> 'Dismissed'
GROUP BY leakage_type ORDER BY estimated_loss_inr DESC;

-- 2. Revenue recovery, confirmed cases only.
SELECT SUM(detected_paise)/100.0 AS confirmed_loss_inr,
 SUM(recovered_paise)/100.0 AS recovered_inr,
 SUM(detected_paise-recovered_paise)/100.0 AS unrecovered_inr,
 100.0*SUM(recovered_paise)/NULLIF(SUM(detected_paise),0) AS recovery_rate_pct
FROM cases WHERE status IN ('Confirmed','Resolved');

-- 3. Risk queue, ranked by financial exposure.
SELECT case_id,transaction_id,leakage_type,severity,status,detected_paise/100.0 AS loss_inr
FROM cases WHERE status IN ('Open','Investigating','Confirmed')
ORDER BY detected_paise DESC LIMIT 30;

-- 4. Month-by-month exposure using order month, not detection date.
SELECT SUBSTR(t.ordered_at,1,7) AS month, COUNT(*) AS cases,
 SUM(c.detected_paise)/100.0 AS estimated_loss_inr
FROM cases c JOIN transactions t ON t.transaction_id=c.transaction_id
WHERE c.status <> 'Dismissed' GROUP BY SUBSTR(t.ordered_at,1,7) ORDER BY month;

-- 5. Duplicate merchant disbursement references (not duplicate customer captures).
SELECT transaction_id,payment_ref,COUNT(*) AS event_count,SUM(amount_paise)/100.0 AS total_inr
FROM payments WHERE event_type='DISBURSEMENT'
GROUP BY transaction_id,payment_ref HAVING COUNT(*)>1 ORDER BY total_inr DESC;

-- 6. Outbox monitoring.
SELECT kind,status,COUNT(*) AS alerts FROM outbox GROUP BY kind,status ORDER BY kind,status;

-- 7. Evidence values from normalized reconciliation view.
SELECT transaction_id,expected_invoice_paise/100.0 AS expected_invoice_inr,
 invoice_paise/100.0 AS actual_invoice_inr,invoice_mismatch_paise/100.0 AS variance_inr
FROM reconciliation WHERE invoice_mismatch_paise>0 ORDER BY invoice_mismatch_paise DESC;
