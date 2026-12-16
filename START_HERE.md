# RevenueGuard AI — Start here (Windows / VS Code)

This package includes 120,000 synthetic historical transactions, six linked ledgers, a separate 500-transaction alert demo, executed notebooks, SQL, ML code, FastAPI, an interactive dashboard, PDF & email automation, and tests.

## 1. Extract and open

Extract the ZIP. Copy the CONTENTS of the RevenueGuard-AI folder into your existing `D:\Project\RevenueGuard-AI-\` (or open the extracted RevenueGuard-AI directly). Keep your existing .venv. Do not copy a folder inside a folder accidentally.

Open the folder in VS Code. In its PowerShell terminal, use:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If you opened a fresh folder without a venv, first run `python -m venv .venv`.
If activation is blocked, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` then activate again.
The existing Python 3.14 environment may work, but this package was tested on Python 3.12. If pip fails to obtain compatible wheels, send the complete error. Use Python 3.12 or 3.13 for an alternative environment only if needed.

Create the local configuration file without deleting any existing settings:

```powershell
if (!(Test-Path .env) -or (Get-Item .env).Length -eq 0) { Copy-Item .env.example .env }
```

## 2. Choose a database

**Fastest demo:** leave `DATABASE_URL=sqlite:///data/revenueguard.sqlite` as it is. No database setup required; bootstrap creates a local database.

**Recommended for your portfolio:** PostgreSQL (already installed on your computer).

```powershell
python -m pip install -r requirements-postgres.txt
psql -h 127.0.0.1 -U postgres -c "CREATE DATABASE revenueguard;"
```

When prompted, enter your PostgreSQL password privately. If the database already exists, skip creating it. If the connection fails, check the PostgreSQL Windows service and port.

Update these settings in .env. Replace YOUR_PASSWORD locally; leave DATABASE_URL as-is, because DB_ENGINE overrides it.

```dotenv
DB_ENGINE=postgresql
PGHOST=127.0.0.1
PGPORT=5432
PGDATABASE=revenueguard
PGUSER=postgres
PGPASSWORD="YOUR_PASSWORD"
```

The bootstrap script creates tables and the reconciliation view for you. Optional manual schema: `psql -h 127.0.0.1 -U postgres -d revenueguard -f database/setup_postgres.sql`.

Never commit .env or paste its contents into ChatGPT/GitHub.

## 3. Build the project database and train ML

Run from the root (where requirements.txt exists):

```powershell
python -m scripts.bootstrap
```

Loads historical files, validates them, builds models, creates cases and writes `reports/generated/initial_summary.pdf`. Historical alert emails are deliberately suppressed.

Optional: install XGBoost and SHAP before bootstrap, or retrain after installing:

```powershell
python -m pip install -r requirements-ml.txt
python -m ml.training.train --engine xgboost
```

If XGBoost isn't installed, bootstrap uses the tested HistGradientBoosting classifier. To rescore already-scanned cases after retraining, do not delete scans; the original audit records intentionally retain the score at detection. New batches use the updated model.

## 4. Launch the dashboard

In Terminal 1:

```powershell
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser.
API documentation: http://127.0.0.1:8000/docs
No Node.js required for this dashboard.

## 5. Test alert automation without sending email

In Terminal 2, activate the same .venv, then:

```powershell
python -m scripts.submit_demo
python -m automation.scheduler.worker --once --no-schedules
```

Expected in the prepared batch: 500 orders, 38 cases, 2 high/critical email previews. The critical case has INR 125,000 potential leakage. Look inside `reports/generated/email_previews/` for .eml files, open one in an email client or text editor. The critical .eml contains a PDF.

Refresh the dashboard's Alerts & automation page. Re-running the worker generates no duplicate alert for the same case. This is a dry run, not email delivery.

## 6. Enable live Gmail alerts (your action)

In your Google Account, use 2-Step Verification and create a dedicated App Password if eligible. Google's instructions: https://support.google.com/accounts/answer/185833 . Prefer OAuth for a production integration; this local prototype uses SMTP app-password authentication. Your account must permit it.

Set these locally in .env:
```dotenv
EMAIL_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_address@gmail.com
SMTP_PASSWORD="YOUR_APP_PASSWORD_WITHOUT_SPACES"
ALERT_TO=your_address@gmail.com
```
Do not use your regular Gmail password. Never share the app password. Use your own address for testing, revoke the app password after the demo if desired.

Start the worker in Terminal 2:
```powershell
python -m automation.scheduler.worker
```

In Terminal 3, activate the venv and submit a NEW batch, not the already-previewed sample:
```powershell
python -m scripts.submit_demo --fresh
```

The worker checks ready batches every 30 seconds by default, then delivers high/critical alerts after reconciliation and report generation. Timing depends on workload and SMTP. It must remain running. Refresh Alerts & automation; Sent means SMTP accepted the email, not guaranteed inbox placement. Inspect Spam if needed. Failed/Uncertain means review before a retry; the worker does not blindly resend ambiguous submissions.

Daily/weekly cumulative portfolio snapshot emails and overdue escalation checks also run when the worker is running. Set EMAIL_ENABLED=false when not actively testing live email.

## 7. Open Jupyter notebooks

```powershell
python -m pip install -r requirements-notebook.txt
python -m jupyter lab notebooks
```

Open notebooks 01, 02, 03 in sequence. Executed example outputs are already included. Select the .venv Python kernel.

## 8. Optional React frontend, Ollama, Prefect

Core dashboard works now from FastAPI. For the dedicated React frontend, install Node.js LTS from https://nodejs.org/ and restart VS Code. With API running:
```powershell
cd frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. The Vite proxy forwards API requests to port 8000. This separate React source is provided but was not built in the authoring environment.

For local AI narrative: install Ollama from https://ollama.com/, choose a model you can run (example `ollama pull llama3.2`), set OLLAMA_ENABLED=true and restart backend. Click AI investigation on a case. Without Ollama, the application returns a deterministic evidence-based recommendation. SHAP similarly provides an honest unavailable message until installed/trained.

For Prefect orchestration, install `python -m pip install -r requirements-automation.txt`, then `python -m automation.pipelines.prefect_flow`. Run this INSTEAD OF the normal worker, not simultaneously.

## 9. Before GitHub

```powershell
python -m unittest discover -s tests -v
git init
git add .
git status
```
Check that .env, .venv, database runtime files, joblib and generated reports are not staged. Then create your GitHub repo, commit and push.

## 10. What still depends on you

- PostgreSQL password and server connectivity.
- Python 3.14 dependency install (3.12 tested).
- Gmail app password, actual inbox delivery and recipient configuration.
- Optional Node.js/React build, Ollama model, optional XGBoost/SHAP, Prefect and Docker.
- Any public deployment needs proper authentication, HTTPS, access controls, database backup, secret handling, monitoring and a persistent worker. This is a local portfolio prototype; do not expose it as-is.
