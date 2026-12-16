# Operations and extension notes

Use only one pipeline worker. PostgreSQL is recommended for persistent local integration; SQLite is the zero-configuration demo. The worker polls immutable folders, inserts each batch transactionally, generates cases and queues email in the same detection transaction. SMTP sending is outside that transaction, so a crash between SMTP acceptance and status commit is uncertain. Rows stuck in Sending for over 15 minutes are marked Uncertain for human verification rather than blindly resent. Pending failures before submission retry with delay up to three attempts. Preview alerts intentionally do not automatically become live messages on enabling SMTP.

Alerts and PDF reports contain synthetic order IDs and estimates, not customer PII. SMTP uses STARTTLS on port 587 and local credentials. Google documentation: https://developers.google.com/workspace/gmail/imap/imap-smtp and https://support.google.com/accounts/answer/185833. For a production app use OAuth or a properly managed mail service.

## Data quality and reconciliation
A failed batch is rejected; it is retained without the _READY marker to prevent a repeated failure storm. If a previous successful load could not move the batch, re-marking is safe for an identical digest. The transaction tables use stable IDs, so changing an existing transaction in a new batch is rejected. The prototype does not implement late-arriving correction events or full general-ledger accounting.

## Models and explainability
Training labels are from independently saved injection metadata. Time-based holdout and exclusion of ground-truth fields reduce ordinary train/test contamination. Nevertheless the injected cases are explicitly defined using the same kinds of observable financial discrepancies as the rule and features, hence measured performance is not independent evidence for production. New unseen patterns need real reviewed data. PSI per feature is a review trigger; values near or above 0.2 are a heuristic, not proof of drift. Re-train only with vetted data and validate before replacing artifacts. Model scores in existing cases represent detection-time model evidence.

## Security
Localhost only, synthetic data only. ADMIN_TOKEN is a basic optional mutation guard; configure actual identity/RBAC, TLS, authorized recipients, encrypted secrets, logs retention, backups and rate limits before public deployment. Do not allow public access to this prototype. Avoid multiple parallel workers. No automatic refunds or payment actions occur.

## Schedules
The worker uses local time Asia/Kolkata by default. Daily snapshot after REPORT_HOUR, Monday weekly snapshot after REPORT_HOUR, and escalation after ESCALATE_HOURS for high/critical cases that were alert-enabled on detection. A worker must be running; missed runs are not replayed for dates when it was stopped. Stop the worker with Ctrl+C.

## Future work
Add authentic finance ledger imports and correction events; role-based access; separate verified training label feedback; backtesting of alternate thresholds; human-reviewed candidate promotion; audit-grade accounting; monitored SMTP/OAuth integration and independent worker deployment. The optional Prefect flow replaces the standalone scheduler. Celery/Redis are not required for this single-worker prototype.

For a candidate retraining run without writing over the live bundle:
```powershell
python -m ml.training.train --engine auto --output-dir ml/candidates/review
```
Compare metrics and review validated labels; promote only after offline review with a stopped worker. This is intentionally manual, not automatic deployment.
