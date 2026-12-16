"""Publish an incoming batch only after all six ledgers have been written."""
import argparse, shutil
from datetime import date
from backend.core.config import ROOT
from backend.core.util import uid
from scripts.generate_data import FIELDS,generate
def main():
    p=argparse.ArgumentParser(); p.add_argument("--fresh",action="store_true",help="Generate new IDs to test alerts after previewing original batch."); a=p.parse_args()
    if a.fresh:
        tag="LIVE-"+uid()[:10].upper()
        target=ROOT/"data/incoming"/tag
        generate(target,rows=100,seed=87,prefix=tag,start=date.today().isoformat(),days=1,rate=.03,force_critical=True,
                 truth_out=ROOT/"data/processed"/f"{tag}-truth.csv")
    else:
        target=ROOT/"data/incoming/demo"
        target.mkdir(parents=True,exist_ok=True)
        if (target/"_READY").exists(): raise SystemExit("Demo already waiting for ingestion.")
        for source in FIELDS: shutil.copy2(ROOT/"data/demo_batch"/f"{source}.csv",target)
    (target/"_READY").touch()
    print("Demo submitted; the running worker will detect and create alerts after polling.")
if __name__=="__main__": main()
