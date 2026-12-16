"""Read-only portfolio API. No email, Ollama, model loading or mutation endpoints."""
import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from backend.core.config import ROOT, env
from backend.core.db import connect
from backend.core.util import money, stamp
from backend.services.reporting import summary_data, summary_pdf, pdf_document

@asynccontextmanager
async def lifespan(app):
    # Never accidentally run this public service with the owner's database login.
    if not env("DATABASE_URL").startswith(("postgresql://","postgres://")):
        raise RuntimeError("Configure the read-only Neon DATABASE_URL in Render.")
    with connect() as db:
        if not db.pg or db.row("SELECT current_user AS db_user")["db_user"] != "revenueguard_portfolio":
            raise RuntimeError("Public service requires the dedicated portfolio login.")
    yield


app = FastAPI(title="RevenueGuard AI - read-only portfolio", docs_url=None,
              redoc_url=None, openapi_url=None,lifespan=lifespan)


@app.get("/api/health")
def health():
    with connect() as db:
        db.row("SELECT 1 AS ok")
    return {"status":"ok","email_mode":"Read-only portfolio",
            "model_ready":(ROOT/"ml/saved_models/metrics.json").is_file()}


@app.get("/api/summary")
def summary():
    return summary_data()


@app.get("/api/cases")
def cases(search: str = Query("",max_length=120),
          severity: str = Query("",max_length=20),
          status: str = Query("",max_length=20),
          pattern: str = Query("",max_length=50),
          limit: int = Query(30,ge=1,le=100), offset: int = Query(0,ge=0,le=100000)):
    conditions, args = [], []
    if search:
        conditions.append("(LOWER(c.case_id) LIKE ? OR LOWER(c.transaction_id) LIKE ?)")
        args.extend(["%"+search.lower()+"%"]*2)
    for column,value in (("severity",severity),("status",status),("leakage_type",pattern)):
        if value:
            conditions.append("c."+column+"=?")
            args.append(value)
    where = " WHERE "+" AND ".join(conditions) if conditions else ""
    with connect() as db:
        count = db.row("SELECT COUNT(*) AS n FROM cases c"+where,args)["n"]
        items=db.rows("""SELECT c.case_id,c.transaction_id,c.leakage_type,
            c.detected_paise,c.severity,c.status,c.recovered_paise,
            c.ml_probability,c.detected_at,t.region
            FROM cases c JOIN transactions t ON c.transaction_id=t.transaction_id"""
            +where+" ORDER BY c.detected_paise DESC,c.case_id LIMIT ? OFFSET ?",
            [*args,limit,offset])
    return {"total":count,"items":items,"limit":limit,"offset":offset}


def public_case(case_id):
    with connect() as db:
        c=db.row("""SELECT c.case_id,c.transaction_id,c.leakage_type,c.detected_paise,
            c.severity,c.status,c.recovered_paise,c.ml_probability,c.evidence,c.summary,
            t.region,t.channel,t.category,t.ordered_at FROM cases c
            JOIN transactions t ON c.transaction_id=t.transaction_id
            WHERE c.case_id=?""",(case_id,))
        if not c:
            raise HTTPException(404,"Case not found")
        c["evidence"]=json.loads(c["evidence"])
        c["history"]=db.rows("""SELECT occurred_at,action,note FROM portfolio_history
            WHERE case_id=? ORDER BY occurred_at,event_id""",(case_id,))
    return c


@app.get("/api/cases/{case_id}")
def case(case_id: str):
    return public_case(case_id)


@app.get("/api/cases/{case_id}/explain")
def explain(case_id:str):
    public_case(case_id)
    return {"available":False,"reason":"Interactive model explanations are available in the local application."}


def render_pdf(build,filename):
    with TemporaryDirectory() as temp:
        path=Path(temp)/"report.pdf"
        build(path)
        return Response(path.read_bytes(),media_type="application/pdf",
            headers={"Content-Disposition":f'attachment; filename="{filename}"',
                     "Cache-Control":"no-store"})


@app.get("/api/report")
def report_summary():
    return render_pdf(lambda p:summary_pdf(p,"Read-only portfolio snapshot"),"dashboard_summary.pdf")


@app.get("/api/cases/{case_id}/pdf")
def report_case(case_id:str):
    c=public_case(case_id)
    e=c["evidence"]
    def build(path):
        sections=[
            ("Case overview",[("Case",c["case_id"]),("Transaction",c["transaction_id"]),
            ("Risk",c["severity"]),("Status",c["status"]),("Pattern",c["leakage_type"]),
            ("Estimated exposure",money(c["detected_paise"])),
            ("Recorded recovery",money(c["recovered_paise"])),("Region",c["region"])]),
            ("Ledger evidence",[("Expected",money(e["expected"])),("Observed",money(e["actual"])),
            ("ML probability",f'{c["ml_probability"]:.1%}' if c["ml_probability"] is not None else "Not scored")]),
            ("Recommended next action",c["summary"]),
        ]
        advisory=[h["note"] for h in c["history"] if h["action"]=="AI investigation completed"]
        if advisory:
            sections.append(("AI investigation advisory (unverified)",advisory[-1]))
        pdf_document(path,"Investigation report",f"Public synthetic demo | Generated {stamp()}",sections)
    return render_pdf(build,"investigation_report.pdf")


@app.get("/api/alerts")
def alerts(limit:int=Query(50,ge=1,le=100)):
    with connect() as db:
        return db.rows("""SELECT alert_id,case_id,kind,subject,status,attempts,created_at,sent_at
            FROM portfolio_alerts ORDER BY created_at DESC,alert_id DESC LIMIT ?""",(limit,))


@app.get("/api/runs")
def runs(limit:int=Query(20,ge=1,le=100)):
    with connect() as db:
        return db.rows("""SELECT run_id,started_at,finished_at,status,details
            FROM portfolio_runs ORDER BY started_at DESC LIMIT ?""",(limit,))


@app.get("/api/anomalies")
def anomalies(limit:int=Query(50,ge=1,le=100)):
    with connect() as db:
        return db.rows("""SELECT transaction_id,anomaly_score,ml_probability,flagged_at,reason
            FROM anomaly_reviews ORDER BY anomaly_score DESC LIMIT ?""",(limit,))


@app.get("/api/model")
def model():
    path=ROOT/"ml/saved_models/metrics.json"
    with connect() as db:
        monitor=db.row("SELECT * FROM model_monitor ORDER BY observed_at DESC LIMIT 1")
    return {"metrics":json.loads(path.read_text(encoding="utf-8")) if path.exists() else None,
            "latest_drift":monitor}


# Production uses the React bundle built by Dockerfile.public.
dist=ROOT/"frontend/dist"
if dist.is_dir():
    app.mount("/",StaticFiles(directory=dist,html=True),name="dashboard")
