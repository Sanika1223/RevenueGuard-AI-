import json
from backend.core.db import connect
from backend.core.util import stamp,uid,money

TRANSITIONS={"Open":{"Investigating","Dismissed"},"Investigating":{"Confirmed","Dismissed"},"Confirmed":{"Resolved","Dismissed"},"Resolved":set(),"Dismissed":set()}
def get_case(case_id):
    with connect() as db:
        case=db.row("SELECT c.*,t.region,t.channel,t.category,t.ordered_at FROM cases c JOIN transactions t ON c.transaction_id=t.transaction_id WHERE c.case_id=?",(case_id,))
        if not case: return None
        case["evidence"]=json.loads(case["evidence"])
        case["history"]=db.rows("SELECT occurred_at,action,note FROM audit_log WHERE case_id=? ORDER BY occurred_at,event_id",(case_id,))
        return case

def update_case(case_id,status,note,recovered_paise=None):
    from automation.alerts.outbox import queue_recovery
    if not note.strip(): raise ValueError("An audit note is required.")
    with connect() as db:
        q="SELECT * FROM cases WHERE case_id=?" + (" FOR UPDATE" if db.pg else "")
        c=db.row(q,(case_id,))
        if not c: raise KeyError(case_id)
        if status!=c["status"] and status not in TRANSITIONS[c["status"]]: raise ValueError(f"Invalid transition {c['status']} → {status}")
        recovered=int(c["recovered_paise"] if recovered_paise is None else recovered_paise)
        if not 0<=recovered<=c["detected_paise"]: raise ValueError("Recovery must be between zero and estimated loss.")
        if recovered and status not in {"Confirmed","Resolved"}: raise ValueError("Only approved/confirmed cases may record recovery.")
        if recovered<c["recovered_paise"]: raise ValueError("Recovery cannot decrease; corrections require separate audit policy.")
        if c["status"]=="Resolved" or c["status"]=="Dismissed": raise ValueError("Closed cases cannot be modified.")
        now=stamp()
        cur=db.execute("UPDATE cases SET status=?,recovered_paise=?,updated_at=? WHERE case_id=? AND status=? AND recovered_paise=?",
                       (status,recovered,now,case_id,c["status"],c["recovered_paise"]))
        if cur.rowcount!=1: raise ValueError("Case changed concurrently; reload.")
        db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",(uid(),case_id,now,f"{c['status']} → {status}",note+f" | Recovered {money(recovered)}"))
        if recovered>c["recovered_paise"]: queue_recovery(db,c,recovered)
    return get_case(case_id)
