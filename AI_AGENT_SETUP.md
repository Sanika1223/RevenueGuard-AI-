# RevenueGuard AI — automatic investigation agent add-on

## Installation (Windows)

Extract the ZIP directly into the existing RevenueGuard-AI project root, not into a new nested directory. The add-on contains:
- automation/agents/investigator.py (background agent)
- automation/agents/__init__.py
- scripts/install_ai_agent.py (only patches the existing case PDF builder)
- tests/test_ai_investigation_agent.py (isolated automated tests)

It does not overwrite Gmail API code, credentials, frontend, database settings, or existing transaction processing code.

Activate your existing virtual environment in the VS Code terminal:

```powershell
.\.venv\Scripts\Activate.ps1
python -m scripts.install_ai_agent
```

Add these two variables to your existing .env file (edit existing entries instead of creating duplicates):

```dotenv
AI_AGENT_ENABLED=true
AI_AGENT_POLL_SECONDS=15
```

Ensure your existing OLLAMA_ENABLED=true, OLLAMA_MODEL, OLLAMA_URL, EMAIL_ENABLED=true and Gmail API settings remain configured. The selected local Ollama model must be downloaded and Ollama must be running.

## Optional isolated verification

```powershell
python -m unittest discover -s tests -p test_ai_investigation_agent.py -v
```

Tests use a temporary SQLite database, mock Ollama, and generate email previews; no Gmail messages are sent.

## Run

In one additional VS Code terminal (project root, virtual environment activated):

```powershell
python -m automation.agents.investigator
```

Keep the existing financial pipeline running via Prefect OR the standalone worker (not both), along with the backend and frontend. The agent is a separate background process to avoid delaying the instant alert. It creates its own database tables automatically and records its first activation timestamp. It handles only new high/critical cases whose instant alert has reached Sent or Preview.

Once the agent has started, the optional synthetic demo creates fresh transactions and may send real emails if live email is enabled:

```powershell
python -m scripts.submit_demo --fresh
```

The original instant alert is delivered first. The agent then investigates using Ollama, saves unverified advisory findings in the case's Audit trail, and queues a follow-up email containing an attached case PDF with the advisory. Open a case in Investigations to see its AI audit entry; look under Alerts & automation for the queued or sent follow-up. The worker or Prefect pipeline sends the queued email during a subsequent cycle. Click Refresh if the dashboard has not updated.

Inspect agent job status:

```powershell
python -m automation.agents.investigator --status
```

Ollama failure: retries after 60 and 120 seconds. If all attempts fail, the case remains available for manual review and no falsely-labelled AI result is emailed. Restarting the agent resumes pending jobs. Its fixed case-based identifiers prevent duplicate advisory emails from being queued. The original instant alerts are unaffected.

## Boundaries

The agent never confirms losses, changes case status, approves refunds, records recovery, changes risk thresholds or initiates financial transactions. It uses the existing LLM evidence prompt and labels results as unverified. Human approval is required. It processes one case at a time and prioritizes critical risk. Model latency and case backlog can delay the follow-up; it is not an instant email. Historical or pre-activation alerts are not backfilled.

The add-on was tested with SQLite and mocked Ollama, including PDF generation, email preview, duplicate prevention and failure retries. The local Windows PostgreSQL, Ollama and Gmail API integration must still be verified using the user's environment. A deployment must host the Ollama service and the agent process as well as the existing pipeline to continue automatically when the laptop is off.

For deployment, keep .env, token.json and credentials.json private and excluded from Git.
