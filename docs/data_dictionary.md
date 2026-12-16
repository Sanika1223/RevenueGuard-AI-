# Source data dictionary

All IDs are fictitious strings; all timestamps are timezone-aware ISO 8601; all financial amount fields are integer paise (100 paise = 1 INR).

| Table | Column | Meaning |
|---|---|---|
| transactions | transaction_id | Unique order ID; primary key |
| transactions | ordered_at | Synthetic order timestamp (UTC) |
| transactions | region | North, South, East, West, Central |
| transactions | channel | Web, App, Marketplace |
| transactions | category | Product category |
| transactions | quantity | Units purchased |
| transactions | gross_paise | Pre-discount gross order amount |
| transactions | approved_discount_paise | Approved promotion amount |
| transactions | approved_disbursement_paise | Authorized merchant payout |
| invoices | invoice_id | Unique invoice ID |
| invoices | transaction_id | Foreign key to order |
| invoices | invoice_paise | Actual invoiced amount |
| discounts | discount_id | Unique discount record |
| discounts | transaction_id | Foreign key to order |
| discounts | applied_discount_paise | Actual discount |
| payments | payment_id | Unique payment event ID |
| payments | transaction_id | Foreign key to order |
| payments | payment_ref | Business reference; can repeat for duplicate payout |
| payments | event_type | CAPTURE (incoming) or DISBURSEMENT (outgoing) |
| payments | amount_paise | Positive event amount; direction given by event_type |
| refunds | refund_id | Unique refund control record |
| refunds | transaction_id | Foreign key to order |
| refunds | approved_refund_paise | Authorized refund (zero if none) |
| refunds | paid_refund_paise | Actual refund |
| product_costs | cost_id | Unique cost record |
| product_costs | transaction_id | Foreign key to order |
| product_costs | contract_cost_paise | Contracted cost baseline |
| product_costs | actual_cost_paise | Recorded cost |

Foreign keys are one-to-one except payments. Product costs are realized order-level costs rather than a product master. The simulation uses a simplified settlement model and not full double-entry accounting.

## Evaluation-only files
- ground_truth.csv: transaction_id, injected_type ("None" or one of five), injected_loss_paise.
- demo_ground_truth.csv: equivalent for demonstration batch.
- data_quality.csv: actual source counts, structural checks.
- reconciliation_summary.csv: actual aggregated sample-run pattern exposure.

## Operational tables
batches = immutable content digest; scans = completed detection markers; cases = quantified suspects; anomaly_reviews = unquantified ML anomalies; audit_log = decisions; outbox = durable email requests/status; pipeline_runs = operational logs; model_monitor = drift statistics. See database/schema.sql for exact columns and constraints.
