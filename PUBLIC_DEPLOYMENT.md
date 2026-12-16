# RevenueGuard AI — Free public portfolio version

This add-on does not replace any existing automation, AI agent, Gmail API, database settings, or dashboard design. Only a one-line import is added to the existing React entry file. The public backend uses a separate, limited cloud database login and has no financial mutation or AI/email triggering routes.

## Install on your local Windows project

Extract the ZIP contents directly into the existing RevenueGuard-AI root. Activate the existing virtual environment.

```powershell
python -m scripts.install_public_dashboard
python -m scripts.setup_public_access
```

Paste the Neon direct **owner** URL when prompted (hidden), and type PUBLIC. This command creates a new dedicated login, masks human notes and private logs using views, and prints a **different**, read-only URL for the deployment. Copy that URL directly into Render's DATABASE_URL secret. Never paste it into chat or commit it to GitHub. Do not rerun the setup if the role already exists.

The data must be synthetic and appropriate for the public portfolio. Saved AI advisories are unverified and visible in the public audit trail. Human review notes, email bodies, operational error messages and raw pipeline logs are not exposed.

Optional local regression tests (temporary SQLite; no cloud credentials or emails):

```powershell
python -m unittest discover -s tests -p test_public_dashboard.py -v
```

## Commit these files after verifying secrets are ignored

```powershell
git check-ignore .env credentials.json token.json
git ls-files -- .env credentials.json token.json

git add backend/api/public.py frontend/src/main.jsx frontend/src/portfolio-mode.js frontend/src/portfolio-mode.css scripts/install_public_dashboard.py scripts/setup_public_access.py tests/test_public_dashboard.py requirements-public.txt Dockerfile.public render.yaml PUBLIC_DEPLOYMENT.md ml/saved_models/metrics.json

git diff --cached --stat
git commit -m "Deploy read-only RevenueGuard AI portfolio"
git push
```

If git ls-files lists credentials, stop and remove/rotate exposed credentials before pushing. Never commit the printed URL.

## Render deployment

1. Sign up at render.com and connect GitHub.
2. Create a Blueprint from your existing repository using render.yaml. It selects a free Docker web service and the dedicated Dockerfile.public. Alternatively create a Free Web Service, runtime Docker, Dockerfile Path ./Dockerfile.public and health check /api/health.
3. Supply the generated **read-only** DATABASE_URL as the environment secret when prompted. Do not use the owner connection URL.
4. Create the service and watch its build logs. No Docker Desktop is needed because Render builds the image.
5. Open the resulting public website and verify the dashboard, filters, case detail and PDF downloads.
6. Once publicly working, request the free is-a.dev custom subdomain using the official registration instructions.

## Boundaries and deployment notes

- Public visitors can view the 120900 migrated transactions, investigations, recorded AI advisories, alert history, model evaluation, and generate PDFs.
- No email credentials, Ollama, background worker or Prefect process is configured on Render.
- Public case-edit controls, live AI generation and live SHAP generation are unavailable. Local application features remain unchanged.
- The cloud database is presently a migrated snapshot. Your local PostgreSQL database remains untouched. Future local changes will not appear online until a separate synchronization/configuration step is completed.
- Render's free service may sleep when idle, and Neon free quotas apply. The public application is a portfolio demo, not a production financial service.
- The API was tested against isolated SQLite data for read endpoints, PDF output, masked notes, and blocking mutation endpoints. The actual Neon role setup and Render Docker build require live verification.
