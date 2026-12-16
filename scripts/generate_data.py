"""Deterministic, entirely fictitious financial ledger. Amounts are integer paise."""
import argparse, csv, random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from backend.core.config import ROOT

FIELDS = {
 "transactions": ["transaction_id","ordered_at","region","channel","category","quantity","gross_paise","approved_discount_paise","approved_disbursement_paise"],
 "invoices": ["invoice_id","transaction_id","invoice_paise"],
 "discounts": ["discount_id","transaction_id","applied_discount_paise"],
 "payments": ["payment_id","transaction_id","payment_ref","event_type","amount_paise"],
 "refunds": ["refund_id","transaction_id","approved_refund_paise","paid_refund_paise"],
 "product_costs": ["cost_id","transaction_id","contract_cost_paise","actual_cost_paise"],
}
TYPES = ["Duplicate payment","Invoice mismatch","Excessive discount","Refund discrepancy","Margin loss"]

def generate(out, rows=120000, seed=42, prefix="H", start="2025-01-01", days=365, rate=.045, force_critical=False, truth_out=None):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed); start_dt = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    files = {k: (out/f"{k}.csv").open("w",newline="",encoding="utf-8") for k in FIELDS}
    writers = {k: csv.writer(f) for k,f in files.items()}
    truth_path = Path(truth_out) if truth_out else out/"ground_truth.csv"
    truth_path.parent.mkdir(parents=True,exist_ok=True)
    truth = truth_path.open("w",newline="",encoding="utf-8"); tw = csv.writer(truth)
    tw.writerow(["transaction_id","injected_type","injected_loss_paise"])
    try:
        for k, w in writers.items(): w.writerow(FIELDS[k])
        for n in range(1,rows+1):
            tid = f"{prefix}-{n:07d}"; qty = rng.choices([1,2,3,5,10,25,80],[45,25,15,8,4,2,1])[0]
            category = rng.choice(["Electronics","Home","Fashion","Beauty","Office","Appliances"])
            unit = rng.randint(500, 24000) if category in {"Electronics","Appliances"} else rng.randint(100,6000)
            gross = unit*qty*100
            approved = gross*rng.choice([0,5,10,15])//100
            authorized = gross-approved
            payout = max(100,authorized*rng.randint(1,5)//100)
            applied, invoice = approved, authorized
            refund_ok = authorized*rng.randint(5,35)//100 if rng.random()<.085 else 0
            refund = refund_ok
            contract = authorized*rng.randint(48,78)//100
            actual = contract-rng.randint(0,max(0,contract//50))
            label, loss = "None", 0
            if rng.random()<rate or (force_critical and n==1):
                label = rng.choice(TYPES)
                if force_critical and n==1:
                    label="Invoice mismatch"; gross=55000000; approved=0; authorized=gross; applied=0
                    payout=gross//50; refund_ok=refund=0; contract=33000000; actual=contract
                if label=="Duplicate payment": loss=payout
                elif label=="Invoice mismatch":
                    loss=authorized*rng.randint(5,28)//100; invoice=authorized-loss
                    if force_critical and n==1: loss=12500000; invoice=authorized-loss
                elif label=="Excessive discount":
                    loss=authorized*rng.randint(5,25)//100; applied=approved+loss; invoice=gross-applied
                elif label=="Refund discrepancy":
                    loss=authorized*rng.randint(4,23)//100; refund=refund_ok+loss
                else:
                    loss=authorized*rng.randint(3,30)//100; actual=contract+loss
            # Keep any refund within billed amount.
            refund_ok=min(refund_ok,invoice); refund=min(refund,invoice)
            if label=="Refund discrepancy": loss=refund-refund_ok
            when = start_dt+timedelta(seconds=rng.randrange(max(1,days*86400)))
            writers["transactions"].writerow([tid,when.isoformat(timespec="seconds"),rng.choice(["North","South","East","West","Central"]),rng.choice(["Web","App","Marketplace"]),category,qty,gross,approved,payout])
            writers["invoices"].writerow([f"I-{tid}",tid,invoice])
            writers["discounts"].writerow([f"D-{tid}",tid,applied])
            writers["payments"].writerow([f"P-{tid}-C",tid,f"CAP-{tid}","CAPTURE",invoice])
            writers["payments"].writerow([f"P-{tid}-D1",tid,f"OUT-{tid}","DISBURSEMENT",payout])
            if label=="Duplicate payment":
                writers["payments"].writerow([f"P-{tid}-D2",tid,f"OUT-{tid}","DISBURSEMENT",payout])
            writers["refunds"].writerow([f"R-{tid}",tid,refund_ok,refund])
            writers["product_costs"].writerow([f"C-{tid}",tid,contract,actual])
            tw.writerow([tid,label,loss])
    finally:
        for f in files.values(): f.close()
        truth.close()
    print(f"Generated {rows:,} orders and six ledgers in {out}")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--out",default=str(ROOT/"data/raw")); p.add_argument("--rows",type=int,default=120000)
    p.add_argument("--seed",type=int,default=42); p.add_argument("--prefix",default="H"); p.add_argument("--start",default="2025-01-01")
    p.add_argument("--days",type=int,default=365); p.add_argument("--rate",type=float,default=.045); p.add_argument("--critical",action="store_true")
    p.add_argument("--truth-out",default=str(ROOT/"data/reference/ground_truth.csv"))
    a=p.parse_args(); generate(a.out,a.rows,a.seed,a.prefix,a.start,a.days,a.rate,a.critical,a.truth_out)
