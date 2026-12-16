CREATE TABLE IF NOT EXISTS batches (
 batch_id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, received_at TEXT NOT NULL, row_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
 transaction_id TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES batches(batch_id),
 ordered_at TEXT NOT NULL, region TEXT NOT NULL, channel TEXT NOT NULL,
 category TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
 gross_paise BIGINT NOT NULL CHECK(gross_paise > 0),
 approved_discount_paise BIGINT NOT NULL CHECK(approved_discount_paise >= 0),
 approved_disbursement_paise BIGINT NOT NULL CHECK(approved_disbursement_paise >= 0)
);
CREATE TABLE IF NOT EXISTS invoices (
 invoice_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL UNIQUE REFERENCES transactions(transaction_id),
 invoice_paise BIGINT NOT NULL CHECK(invoice_paise >= 0)
);
CREATE TABLE IF NOT EXISTS discounts (
 discount_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL UNIQUE REFERENCES transactions(transaction_id),
 applied_discount_paise BIGINT NOT NULL CHECK(applied_discount_paise >= 0)
);
CREATE TABLE IF NOT EXISTS payments (
 payment_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL REFERENCES transactions(transaction_id),
 payment_ref TEXT NOT NULL, event_type TEXT NOT NULL CHECK(event_type IN ('CAPTURE','DISBURSEMENT')),
 amount_paise BIGINT NOT NULL CHECK(amount_paise > 0)
);
CREATE TABLE IF NOT EXISTS refunds (
 refund_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL UNIQUE REFERENCES transactions(transaction_id),
 approved_refund_paise BIGINT NOT NULL CHECK(approved_refund_paise >= 0),
 paid_refund_paise BIGINT NOT NULL CHECK(paid_refund_paise >= 0)
);
CREATE TABLE IF NOT EXISTS product_costs (
 cost_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL UNIQUE REFERENCES transactions(transaction_id),
 contract_cost_paise BIGINT NOT NULL CHECK(contract_cost_paise >= 0),
 actual_cost_paise BIGINT NOT NULL CHECK(actual_cost_paise >= 0)
);
CREATE INDEX IF NOT EXISTS ix_payments_tx ON payments(transaction_id);
CREATE INDEX IF NOT EXISTS ix_transactions_batch ON transactions(batch_id);
CREATE INDEX IF NOT EXISTS ix_transactions_date ON transactions(ordered_at);
CREATE TABLE IF NOT EXISTS scans (
 transaction_id TEXT PRIMARY KEY REFERENCES transactions(transaction_id), scanned_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
 case_id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL REFERENCES transactions(transaction_id),
 leakage_type TEXT NOT NULL, detected_paise BIGINT NOT NULL CHECK(detected_paise > 0),
 severity TEXT NOT NULL, evidence TEXT NOT NULL, ml_probability REAL, anomaly_score REAL,
 status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','Investigating','Confirmed','Resolved','Dismissed')),
 recovered_paise BIGINT NOT NULL DEFAULT 0 CHECK(recovered_paise >= 0),
 detected_at TEXT NOT NULL, updated_at TEXT NOT NULL, summary TEXT NOT NULL,
 UNIQUE(transaction_id, leakage_type), CHECK(recovered_paise <= detected_paise)
);
CREATE INDEX IF NOT EXISTS ix_cases_status ON cases(status,severity);
CREATE TABLE IF NOT EXISTS audit_log (
 event_id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(case_id),
 occurred_at TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
 alert_id TEXT PRIMARY KEY, case_id TEXT REFERENCES cases(case_id),
 kind TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, attachment TEXT,
 status TEXT NOT NULL CHECK(status IN ('Pending','Sending','Sent','Preview','Failed','Uncertain')),
 attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, next_attempt TEXT NOT NULL,
 sent_at TEXT, last_error TEXT
);
CREATE TABLE IF NOT EXISTS pipeline_runs (
 run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, details TEXT
);
CREATE TABLE IF NOT EXISTS model_monitor (
 run_id TEXT PRIMARY KEY REFERENCES pipeline_runs(run_id), observed_at TEXT NOT NULL,
 scored_rows INTEGER NOT NULL, drift_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anomaly_reviews (
 transaction_id TEXT PRIMARY KEY REFERENCES transactions(transaction_id),
 anomaly_score REAL NOT NULL, ml_probability REAL, flagged_at TEXT NOT NULL,
 reason TEXT NOT NULL
);
