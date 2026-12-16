"""Initialize, import historical data, train, and backfill without email."""
import argparse
from backend.core.config import ROOT
from backend.core.db import initialize
from backend.services.ingestion import ingest
from backend.services.detection import scan
from backend.services.reporting import summary_pdf
from ml.training.train import train

def main():
    p=argparse.ArgumentParser(); p.add_argument("--engine",choices=["auto","xgboost","sklearn"],default="auto"); p.add_argument("--skip-ml",action="store_true")
    a=p.parse_args(); initialize()
    print(ingest(ROOT/"data/raw"),flush=True)
    if not a.skip_ml: train(a.engine)
    print(scan(notify=False),flush=True)
    print("Historical initialization complete; no historical instant alerts were queued.")
    print(summary_pdf(ROOT/"reports/generated/initial_summary.pdf","Historical backfill snapshot"))
if __name__=="__main__": main()
