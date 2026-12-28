# RevenueGuard AI

### AI-Powered Revenue Leakage Intelligence & Financial Automation Platform

RevenueGuard AI is an end-to-end financial intelligence system designed to identify revenue leakage, investigate financial discrepancies, explain machine learning predictions and automate reporting and stakeholder notifications.

## Live dashboard

[Open the RevenueGuard AI demo](https://revenueguard-ai.paratesanika.workers.dev/)

The Cloudflare demo is read-only and uses a synthetic snapshot of 120,000 orders. Explore monthly leakage, compare patterns and regions, and inspect case evidence. Filter investigations by risk, pattern, or status, review model evaluation, and download sample PDF reports.

The full local setup supports case updates, Ollama-assisted investigations, report generation, and Gmail alerts.

## Key Features

- Automated financial data ingestion and validation
- SQL-based financial reconciliation
- Five revenue leakage detection patterns
- Isolation Forest anomaly detection
- XGBoost risk classification with a Scikit-learn histogram gradient boosting fallback
- SHAP model explainability
- Ollama-powered financial investigations
- Real-time-style email alerts using Gmail API and OAuth 2.0
- Automated PDF investigation reports
- Daily and weekly financial reporting
- Investigation management and revenue recovery tracking
- Prefect workflow orchestration
- Interactive React dashboard

## Dataset

The project uses entirely synthetic e-commerce financial data.

| Dataset | Historical records |
|---|---:|
| Transactions | 120,000 |
| Invoices | 120,000 |
| Discounts | 120,000 |
| Payments | 241,079 |
| Refunds | 120,000 |
| Product Costs | 120,000 |
| **Total** | **841,079** |

## Revenue Leakage Patterns

| Pattern | Description |
|---|---|
| Duplicate Payments | Repeated merchant disbursements |
| Invoice Mismatches | Differences between expected and recorded invoices |
| Excessive Discounts | Discounts exceeding authorized amounts |
| Refund Discrepancies | Refunds exceeding approved amounts |
| Margin Loss | Recorded costs exceeding contracted costs |

## System Architecture

```mermaid
flowchart TD
    A[Financial Data Sources] --> B[Automated Data Validation]
    B --> C[(PostgreSQL)]
    C --> D[SQL Reconciliation Engine]
    D --> E[Isolation Forest]
    D --> F[XGBoost Risk Classification]
    F --> G[SHAP Explainability]
    D --> H[Investigation Management]
    G --> H
    H --> I[Ollama AI Investigation]
    H --> J[PDF Report Generation]
    H --> K[Gmail API OAuth 2.0]
    H --> L[FastAPI Backend]
    L --> M[React Dashboard]
    N[Prefect Orchestration] --> B
    N --> J
    N --> K
```

## Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQL, Psycopg |
| Data Analysis | Pandas, NumPy, Matplotlib |
| Machine Learning | Scikit-learn, Isolation Forest, XGBoost |
| Explainable AI | SHAP |
| Generative AI | Ollama, Llama 3.2 |
| Workflow Automation | Prefect |
| Email Automation | Gmail API, OAuth 2.0 |
| Reporting | ReportLab |
| Development | VS Code, Git, GitHub |

## Experimental Results

| Metric | Result |
|---|---:|
| Historical transactions analyzed | 120,000 |
| Revenue leakage cases detected | 5,363 |
| Estimated simulated leakage | ₹1,33,62,251.36 |
| Training records | 96,000 |
| Testing records | 24,000 |
| XGBoost accuracy | 99.88% |
| XGBoost precision | 100% |
| XGBoost recall | 97.42% |
| XGBoost F1-score | 98.70% |
| XGBoost ROC-AUC | 0.99996 |

These results reflect a chronological holdout evaluation of synthetic data with deliberately injected financial discrepancies. They do not establish production performance or actual financial recovery.

## Getting Started

### Install Python dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-postgres.txt
pip install -r requirements-ml.txt
pip install -r requirements-gmail.txt
pip install -r requirements-automation.txt
```

Configure PostgreSQL using `.env.example` as a template. Keep the actual `.env` file private.

### Initialize the project

```bash
python -m scripts.bootstrap
```

### Start FastAPI

```bash
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

### Start React

```bash
cd frontend
npm install
npm run dev
```

Dashboard: http://127.0.0.1:5173

### Start Prefect

```bash
prefect server start --host 127.0.0.1 --port 4201
```

Configure the Prefect API URL and run:

```powershell
$env:PREFECT_API_URL = "http://127.0.0.1:4201/api"
python -m automation.pipelines.prefect_flow
```

Alternatively, run the standalone automation worker instead of Prefect.

### Test with new financial transactions

```bash
python -m scripts.submit_demo --fresh
```

The active scheduler will automatically process the new batch.

## Email and AI Integration

Live email delivery requires Google Cloud OAuth credentials and local Gmail authorization. Email preview mode is available without credentials.

Ollama must be installed locally with the Llama 3.2 model for generative AI investigations.

## Security and Limitations

- All financial data is synthetic.
- Estimated leakage requires human verification.
- No financial transactions or recoveries are executed automatically.
- Credentials and OAuth tokens must never be committed to version control.
- The local OAuth testing application may require periodic reauthorization.
- Public deployment requires production authentication, secure secret management, persistent workers and appropriate infrastructure.

## Project Objective

To demonstrate how financial analytics, machine learning, explainable AI and workflow automation can be combined into an actionable business intelligence system.

## Author

**Sanika Parate**  
Data Analyst | Business Intelligence | Machine Learning
