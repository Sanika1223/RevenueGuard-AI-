# Portfolio interview notes

## 60-second explanation

RevenueGuard AI is an end-to-end financial monitoring platform. I designed six linked e-commerce financial ledgers containing 120,000 synthetic transactions, implemented SQL reconciliation to find five kinds of leakage, trained Isolation Forest and a supervised risk classifier on chronologically split data, and built an API and investigation dashboard. The automation worker ingests new batches and creates cases, alerts, reports and audit records. It distinguishes estimated loss from confirmed loss and approved recovery. I validated the pipeline using a separate batch, including a forced critical invoice mismatch and duplicate-alert prevention.

## Demonstration sequence

1. Overview: show order count, estimated leakage, confirmed outstanding and actual recovered amount.
2. Investigations: open high-impact case, review expected vs observed ledger values.
3. AI/SHAP only if enabled; explain that the deterministic SQL evidence is the financial control, not hallucinated AI.
4. Run the separate input batch; show automation run, preview/sent email and attached report.
5. Move a case to Investigating, Confirmed and Resolved with audit notes and an approved simulated recovery.
6. Show model metrics and discuss synthetic bias, time-based split and false positives.

## Be honest

- No real company money was recovered.
- High classifier scores are from generated test patterns.
- ML probability and amount-based severity are distinct.
- Isolation Forest flags anomalies; these are not counted as financial losses without reconciliation evidence.
- Automatic email is event-driven after a polling/import step, not a bank streaming feed.
- Do not claim tools you have not configured and verified.
