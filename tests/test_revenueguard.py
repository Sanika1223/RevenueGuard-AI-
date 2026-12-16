import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.core.db import initialize,connect
from backend.services.ingestion import ingest,read_batch
from backend.services.detection import scan
from backend.services.cases import update_case
from backend.services.reporting import summary_data,case_pdf
from automation.alerts.outbox import dispatch
from scripts.generate_data import generate
from backend.api.main import app

class RevenueGuardTest(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); sources=base/"batch"
            generate(sources,rows=600,seed=155,prefix="TEST",rate=.2,force_critical=True,truth_out=base/"truth.csv")
            with patch.dict(os.environ,{"DATABASE_URL":"sqlite:///"+str(base/"test.sqlite"),"DB_ENGINE":"","EMAIL_ENABLED":"false","ADMIN_TOKEN":""}):
                initialize()
                self.assertEqual(ingest(sources)["row_count"],600)
                self.assertTrue(ingest(sources)["already_loaded"])
                # No dependency on possibly incompatible trained artifacts.
                with patch("backend.services.detection.score",side_effect=lambda rows:([None]*len(rows),[None]*len(rows),{})):
                    r=scan(notify=True); self.assertEqual(r["scanned"],600)
                    self.assertGreater(r["created"],0)
                    self.assertEqual(scan(notify=True)["scanned"],0)
                with connect() as db:
                    c=db.row("SELECT * FROM cases WHERE transaction_id='TEST-0000001'")
                    self.assertEqual(c["detected_paise"],12500000)
                    self.assertEqual(c["severity"],"Critical")
                    self.assertEqual(db.row("SELECT COUNT(*) AS n FROM outbox WHERE case_id=?",(c["case_id"],))["n"],1)
                with self.assertRaises(ValueError): update_case(c["case_id"],"Resolved","Skip review",1)
                update_case(c["case_id"],"Investigating","Verified invoice evidence")
                update_case(c["case_id"],"Confirmed","Confirmed by reviewer")
                update_case(c["case_id"],"Resolved","Recovered amount approved",12500000)
                self.assertEqual(summary_data()["kpi"]["recovered_paise"],12500000)
                with patch("automation.alerts.outbox.ROOT",base),patch("backend.services.reporting.ROOT",base):
                    result=dispatch(); self.assertGreaterEqual(result["preview"],2)
                    self.assertEqual(dispatch()["preview"],0)
                    self.assertGreater(len(list((base/"reports/generated/email_previews").glob("*.eml"))),0)
                    p=case_pdf(c["case_id"],base/"case.pdf");self.assertTrue(p.read_bytes().startswith(b"%PDF"))
                with TestClient(app) as client:
                    self.assertEqual(client.get("/api/health").status_code,200)
                    self.assertEqual(client.get("/api/summary").json()["kpi"]["orders"],600)
                    self.assertEqual(client.get("/api/cases?severity=Critical").status_code,200)
                    self.assertEqual(client.get("/api/cases/"+c["case_id"]).json()["status"],"Resolved")
                    self.assertEqual(client.get("/api/alerts").status_code,200)
                    self.assertEqual(client.get("/api/anomalies").status_code,200)
                    self.assertEqual(client.get("/").status_code,200)
                    self.assertEqual(client.post("/api/cases/"+c["case_id"],json={"status":"Resolved","note":"Duplicate"}).status_code,400)
                # Validate schema rejection before database writes.
                f=sources/"discounts.csv";f.write_text(f.read_text().replace("applied_discount_paise","wrong_column",1))
                with self.assertRaises(ValueError):read_batch(sources)

if __name__=="__main__":unittest.main()
