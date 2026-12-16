import hashlib, json
import numpy as np
import joblib
from backend.core.config import ROOT, severity
from backend.core.db import connect
from backend.core.util import stamp, uid, jsonstr, money
from ml.features import FEATURES, RULES, features

EVIDENCE = {
 "Duplicate payment":("approved_disbursement_paise","disbursed_paise","Check repeated processor disbursement references; request reversal only after approval."),
 "Invoice mismatch":("expected_invoice_paise","invoice_paise","Check invoice against applied discount and approved sale; request corrected invoice."),
 "Excessive discount":("approved_discount_paise","applied_discount_paise","Verify promotion authorization and discount application."),
 "Refund discrepancy":("approved_refund_paise","paid_refund_paise","Review refund authorization and processor settlement."),
 "Margin loss":("contract_cost_paise","actual_cost_paise","Compare recorded supplier cost to contract; investigate cost correction."),
}

def stable_case(tid, kind):
    return "RG-"+hashlib.sha256(f"{tid}|{kind}".encode()).hexdigest()[:14].upper()

def score(rows):
    path=ROOT/"ml/saved_models/revenueguard.joblib"
    if not path.exists(): return [None]*len(rows),[None]*len(rows),{}
    bundle=joblib.load(path); X=features(rows)
    p=bundle["classifier"].predict_proba(X)[:,1]
    anomaly=-bundle["isolation"].decision_function(X)
    drift={}
    for f,b in bundle["baseline"].items():
        observed=np.histogram(X[f].to_numpy(),bins=b["edges"])[0]/len(X)
        exp=np.maximum(np.array(b["proportions"]),1e-6); obs=np.maximum(observed,1e-6)
        drift[f]=round(float(np.sum((obs-exp)*np.log(obs/exp))),4)
    return p.tolist(),anomaly.tolist(),drift

def scan(notify=True, run_id=None):
    from automation.alerts.outbox import queue_case
    with connect() as db:
        rows=db.rows("SELECT r.* FROM reconciliation r WHERE NOT EXISTS (SELECT 1 FROM scans s WHERE s.transaction_id=r.transaction_id)")
        if not rows: return {"scanned":0,"created":0,"drift":{}}
        probabilities,anomalies,drift=score(rows)
        created=0; review_count=0; now=stamp()
        for row,p,a in zip(rows,probabilities,anomalies):
            tid=row["transaction_id"]
            for field,kind in RULES.items():
                amount=int(row[field])
                if amount<=0: continue
                case_id=stable_case(tid,kind); sev=severity(amount); exp,actual,action=EVIDENCE[kind]
                evidence={"expected":int(row[exp]),"actual":int(row[actual]),"expected_field":exp,"actual_field":actual,
                          "transaction_id":tid,"gross_paise":int(row["gross_paise"]),"recommendation":action}
                summary=f"{kind}: reconciled variance of {money(amount)}. {action}"
                cur=db.execute("""INSERT INTO cases (case_id,transaction_id,leakage_type,detected_paise,severity,evidence,ml_probability,anomaly_score,status,detected_at,updated_at,summary)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (case_id) DO NOTHING""",
                    (case_id,tid,kind,amount,sev,jsonstr(evidence),p,a,"Open",now,now,summary))
                if cur.rowcount:
                    created+=1
                    db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",(uid(),case_id,now,"Detected",summary))
                    if notify and sev in ("High","Critical"):
                        queue_case(db,case_id,sev,kind,amount,summary)
            if not any(row[field]>0 for field in RULES) and a is not None and (a>0 or (p is not None and p>=.5)):
                cur=db.execute("INSERT INTO anomaly_reviews VALUES (?,?,?,?,?) ON CONFLICT (transaction_id) DO NOTHING",
                               (tid,a,p,now,"ML anomaly without a quantified rule discrepancy; review, not a loss."))
                review_count+=max(0,cur.rowcount)
            db.execute("INSERT INTO scans VALUES (?,?) ON CONFLICT (transaction_id) DO NOTHING",(tid,now))
        if run_id:
            db.execute("INSERT INTO model_monitor VALUES (?,?,?,?)",(run_id,now,len(rows),jsonstr(drift)))
        return {"scanned":len(rows),"created":created,"ml_only_reviews":review_count,"drift":drift}
