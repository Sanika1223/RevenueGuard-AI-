"""Validate a complete immutable batch before any database write."""
import csv, hashlib
from collections import Counter
from pathlib import Path
from datetime import datetime
from backend.core.db import connect, insert_many
from backend.core.util import stamp
from scripts.generate_data import FIELDS

MAX_AMOUNT = 10**13
def read_batch(folder):
    folder = Path(folder)
    digest = hashlib.sha256()
    tables = {}
    for table, cols in FIELDS.items():
        file = folder / f"{table}.csv"
        raw = file.read_bytes()
        digest.update(table.encode()); digest.update(raw)
        with file.open(newline="",encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != cols: raise ValueError(f"{file.name}: unexpected columns; expected {cols}")
            records=[]; seen=set()
            for n,row in enumerate(reader,2):
                if None in row or any(v is None or not v.strip() for v in row.values()):
                    raise ValueError(f"{file.name}:{n}: blank, missing or extra field")
                values=[]
                for c in cols:
                    v=row[c].strip()
                    if c.endswith("_paise") or c=="quantity":
                        try: v=int(v)
                        except ValueError: raise ValueError(f"{file.name}:{n}: {c} must be integer")
                        if v<0 or v>MAX_AMOUNT or (c in {"quantity","gross_paise","amount_paise"} and v==0):
                            raise ValueError(f"{file.name}:{n}: invalid {c}")
                    elif c=="ordered_at":
                        dt=datetime.fromisoformat(v)
                        if dt.utcoffset() is None: raise ValueError(f"{file.name}:{n}: timestamp needs timezone")
                    elif len(v)>120: raise ValueError(f"{file.name}:{n}: field too long")
                    values.append(v)
                rec=dict(zip(cols,values))
                if values[0] in seen: raise ValueError(f"{file.name}:{n}: duplicate primary key {values[0]}")
                seen.add(values[0]); records.append(rec)
            tables[table]=records
    tx={r["transaction_id"]:r for r in tables["transactions"]}
    if not tx: raise ValueError("Empty transaction batch")
    for r in tx.values():
        if r["approved_discount_paise"]>=r["gross_paise"] or r["approved_disbursement_paise"]>r["gross_paise"]:
            raise ValueError(f"{r['transaction_id']}: invalid authorized financial values")
    for table,records in tables.items():
        if table=="transactions": continue
        cnt=Counter(r["transaction_id"] for r in records)
        if set(cnt)!=set(tx): raise ValueError(f"{table}: missing or orphan transaction references")
        if table!="payments" and any(v!=1 for v in cnt.values()): raise ValueError(f"{table}: require exactly one row per transaction")
    for r in tables["payments"]:
        if r["event_type"] not in {"CAPTURE","DISBURSEMENT"}: raise ValueError("Invalid payment event type")
    cap=Counter(r["transaction_id"] for r in tables["payments"] if r["event_type"]=="CAPTURE")
    dis=Counter(r["transaction_id"] for r in tables["payments"] if r["event_type"]=="DISBURSEMENT")
    if set(cap)!=set(tx) or any(v!=1 for v in cap.values()) or set(dis)!=set(tx): raise ValueError("Each transaction needs one capture and at least one disbursement")
    for r in tables["discounts"]:
        if r["applied_discount_paise"]>tx[r["transaction_id"]]["gross_paise"]: raise ValueError("Applied discount exceeds gross")
    return digest.hexdigest(),tables

def ingest(folder):
    digest,tables=read_batch(folder)
    batch_id="B-"+digest[:20]
    with connect() as db:
        existing=db.row("SELECT batch_id,row_count FROM batches WHERE digest=?", (digest,))
        if existing: return dict(existing, already_loaded=True)
        db.execute("INSERT INTO batches (batch_id,digest,received_at,row_count) VALUES (?,?,?,?)",
                   (batch_id,digest,stamp(),len(tables["transactions"])))
        for table,cols in FIELDS.items():
            if table=="transactions":
                insert_many(db,table,["batch_id",*cols],[(batch_id,*[r[c] for c in cols]) for r in tables[table]])
            else: insert_many(db,table,cols,[tuple(r[c] for c in cols) for r in tables[table]])
    return {"batch_id":batch_id,"row_count":len(tables["transactions"]),"already_loaded":False}
