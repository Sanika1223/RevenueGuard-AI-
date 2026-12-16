from contextlib import asynccontextmanager
import json, secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from backend.core.config import ROOT,env,flag
from backend.core.db import initialize,connect
from backend.services.reporting import summary_data,case_pdf,summary_pdf
from backend.services.cases import get_case,update_case
from backend.services.ai import investigate
from ml.explainability.explain import explain_row

@asynccontextmanager
async def lifespan(app):
    initialize(); yield
app=FastAPI(title="RevenueGuard AI",version="1.0.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:5173","http://localhost:5173"],allow_methods=["GET","POST"],allow_headers=["Content-Type","X-Admin-Token"])

def require_admin(x_admin_token:str|None=Header(default=None)):
    token=env("ADMIN_TOKEN")
    if token and (not x_admin_token or not secrets.compare_digest(token,x_admin_token)):
        raise HTTPException(403,"Invalid admin token")

@app.get("/api/health")
def health():
    with connect() as db: db.row("SELECT 1 AS ok")
    return {"status":"ok","email_mode":"Live SMTP" if flag("EMAIL_ENABLED") else "Preview only","model_ready":(ROOT/"ml/saved_models/revenueguard.joblib").exists()}

@app.get("/api/summary")
def summary(): return summary_data()

@app.get("/api/cases")
def cases(search:str="",severity:str="",status:str="",pattern:str="",limit:int=Query(30,ge=1,le=200),offset:int=Query(0,ge=0)):
    conditions=[]; args=[]
    if search:
        conditions.append("(LOWER(c.case_id) LIKE ? OR LOWER(c.transaction_id) LIKE ?)")
        args.extend(["%"+search.lower()+"%"]*2)
    for col,value in (("severity",severity),("status",status),("leakage_type",pattern)):
        if value: conditions.append("c."+col+"=?"); args.append(value)
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    with connect() as db:
        n=db.row("SELECT COUNT(*) AS n FROM cases c"+where,args)["n"]
        rows=db.rows("""SELECT c.case_id,c.transaction_id,c.leakage_type,c.detected_paise,c.severity,c.status,c.recovered_paise,c.ml_probability,c.detected_at,t.region
             FROM cases c JOIN transactions t ON c.transaction_id=t.transaction_id"""+where+" ORDER BY c.detected_paise DESC,c.case_id LIMIT ? OFFSET ?",[*args,limit,offset])
    return {"total":n,"items":rows,"limit":limit,"offset":offset}

@app.get("/api/cases/{case_id}")
def case(case_id:str):
    c=get_case(case_id)
    if not c: raise HTTPException(404,"Case not found")
    return c

class CaseUpdate(BaseModel):
    status:str
    note:str=Field(min_length=1,max_length=500)
    recovered_paise:int|None=Field(default=None,ge=0)

@app.post("/api/cases/{case_id}",dependencies=[Depends(require_admin)])
def update(case_id:str,body:CaseUpdate):
    try: return update_case(case_id,body.status,body.note,body.recovered_paise)
    except ValueError as ex: raise HTTPException(400,str(ex))
    except KeyError: raise HTTPException(404,"Case not found")

@app.get("/api/cases/{case_id}/pdf")
def report(case_id:str):
    try: path=case_pdf(case_id)
    except KeyError: raise HTTPException(404,"Case not found")
    return FileResponse(path,media_type="application/pdf",filename=path.name)
@app.get("/api/report")
def report_summary():
    path=summary_pdf(ROOT/"reports/generated/dashboard_summary.pdf")
    return FileResponse(path,media_type="application/pdf",filename=path.name)

@app.post("/api/cases/{case_id}/investigate",dependencies=[Depends(require_admin)])
def ai(case_id:str):
    try: return investigate(case_id)
    except KeyError: raise HTTPException(404,"Case not found")

@app.get("/api/cases/{case_id}/explain")
def explain(case_id:str):
    with connect() as db:
        row=db.row("SELECT r.* FROM reconciliation r JOIN cases c ON c.transaction_id=r.transaction_id WHERE c.case_id=?",(case_id,))
    if not row: raise HTTPException(404,"Case not found")
    return explain_row(row)
@app.get("/api/alerts")
def alerts(limit:int=Query(50,ge=1,le=200)):
    with connect() as db: return db.rows("SELECT alert_id,case_id,kind,subject,status,attempts,created_at,sent_at,last_error FROM outbox ORDER BY created_at DESC,alert_id DESC LIMIT ?",(limit,))
@app.get("/api/runs")
def runs(limit:int=Query(20,ge=1,le=100)):
    with connect() as db: return db.rows("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT ?",(limit,))
@app.get("/api/anomalies")
def anomalies(limit:int=Query(50,ge=1,le=200)):
    with connect() as db:
        return db.rows("SELECT * FROM anomaly_reviews ORDER BY anomaly_score DESC LIMIT ?",(limit,))
@app.get("/api/model")
def model():
    path=ROOT/"ml/saved_models/metrics.json"
    with connect() as db: monitor=db.row("SELECT * FROM model_monitor ORDER BY observed_at DESC LIMIT 1")
    return {"metrics":json.loads(path.read_text()) if path.exists() else None,"latest_drift":monitor}

app.mount("/",StaticFiles(directory=ROOT/"frontend/static",html=True),name="dashboard")
