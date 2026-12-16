import os,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
from backend.core.db import connect,initialize
from automation.scheduler.jobs import scheduled_jobs
from automation.alerts.outbox import dispatch
class ScheduleTest(unittest.TestCase):
    def test_daily_weekly_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            with patch.dict(os.environ,{"DATABASE_URL":"sqlite:///"+str(base/"test.sqlite"),"DB_ENGINE":"","EMAIL_ENABLED":"false","LOCAL_TIMEZONE":"Asia/Kolkata","REPORT_HOUR":"9"}):
                initialize()
                monday=datetime(2026,12,14,5,0,tzinfo=timezone.utc)
                with patch("automation.scheduler.jobs.utcnow",return_value=monday):
                    scheduled_jobs(); scheduled_jobs()
                with connect() as db:
                    self.assertEqual(db.row("SELECT COUNT(*) AS n FROM outbox")["n"],2)
                    self.assertEqual({x["kind"] for x in db.rows("SELECT kind FROM outbox")},{"Daily summary","Weekly summary"})
                with patch("automation.alerts.outbox.ROOT",base),patch("backend.services.reporting.ROOT",base):
                    self.assertEqual(dispatch()["preview"],2)
                    self.assertEqual(dispatch()["preview"],0)
if __name__=="__main__": unittest.main()
