import argparse, logging, time, json
from backend.core.config import ROOT,env
from automation.pipelines.run import run_once

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--once",action="store_true"); parser.add_argument("--no-schedules",action="store_true")
    a=parser.parse_args()
    (ROOT/"logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),logging.FileHandler(ROOT/"logs/worker.log",encoding="utf-8")])
    while True:
        result=run_once(not a.no_schedules); logging.info("%s",json.dumps(result,default=str))
        if a.once:
            return 1 if result["status"]!="Success" else 0
        time.sleep(max(5,int(env("POLL_SECONDS","30"))))
if __name__=="__main__": raise SystemExit(main())
