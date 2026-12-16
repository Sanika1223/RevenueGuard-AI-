import logging, shutil
from pathlib import Path
from backend.core.config import ROOT
from backend.core.db import connect,initialize
from backend.core.util import stamp,uid,jsonstr
from backend.services.ingestion import ingest
from backend.services.detection import scan
from automation.alerts.outbox import dispatch,queue
from automation.scheduler.jobs import scheduled_jobs

log=logging.getLogger("revenueguard")

def run_once(schedules=True):
    initialize(); run_id=uid()
    with connect() as db:
        db.execute("INSERT INTO pipeline_runs (run_id,started_at,status) VALUES (?,?,?)",(run_id,stamp(),"Running"))
    result={"batches":[],"errors":[]}
    try:
        inbox=ROOT/"data/incoming"; inbox.mkdir(parents=True,exist_ok=True)
        # A folder is visible only after _READY is added. Files are immutable after marker.
        for folder in sorted(inbox.iterdir()):
            if not folder.is_dir() or not (folder/"_READY").is_file(): continue
            try:
                b=ingest(folder); result["batches"].append(b)
                dest=ROOT/"data/processed"/f"{folder.name}-{b['batch_id']}"
                dest.parent.mkdir(exist_ok=True)
                if not dest.exists(): shutil.move(str(folder),str(dest))
                else: shutil.move(str(folder),str(dest.parent/f"{dest.name}-{uid()[:8]}"))
            except Exception as ex:
                result["errors"].append({"batch":folder.name,"type":type(ex).__name__,"message":str(ex)[:400]})
                # Keep rejected batch for inspection, remove marker to avoid repeated failures.
                (folder/"_READY").unlink(missing_ok=True)
                with connect() as db:
                    queue(db,"failure-"+run_id+"-"+uid()[:8],"Pipeline failure",f"Rejected batch | {folder.name}",
                          f"Batch validation or load failed: {type(ex).__name__}. Inspect the pipeline run in the dashboard.")
        result["scan"]=scan(notify=True,run_id=run_id)
        if schedules: scheduled_jobs()
        result["outbox"]=dispatch()
        status="Partial" if result["errors"] else "Success"
    except Exception as ex:
        status="Failed"; result["errors"].append({"type":type(ex).__name__,"message":str(ex)[:400]})
        with connect() as db:
            queue(db,"failure-"+run_id,"Pipeline failure","RevenueGuard pipeline failed",f"Run {run_id} failed: {type(ex).__name__}. Inspect logs.")
        try: dispatch()
        except Exception: log.exception("Could not dispatch failure alert")
        log.exception("Pipeline failed")
    with connect() as db:
        db.execute("UPDATE pipeline_runs SET finished_at=?,status=?,details=? WHERE run_id=?",(stamp(),status,jsonstr(result),run_id))
    return dict(result,status=status)
