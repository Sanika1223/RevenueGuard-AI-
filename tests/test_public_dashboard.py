"""Isolated portfolio API tests, with no Neon connection or real email."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.core.db import connect, initialize
from backend.api.public import app


class PublicApiTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.dict(os.environ,{"DB_ENGINE":"","DATABASE_URL":"sqlite:///"+str(Path(folder.name)/"test.sqlite")})
        env.start()
        self.addCleanup(env.stop)
        initialize()
        date="2026-12-16T10:00:00+00:00"
        with connect() as db:
            db.execute("INSERT INTO batches VALUES (?,?,?,?)",("B1","test",date,1))
            db.execute("INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("T1","B1",date,"North","Web","Test",1,20000000,0,1000))
            db.execute("""INSERT INTO cases
                (case_id,transaction_id,leakage_type,detected_paise,severity,evidence,status,detected_at,updated_at,summary)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                ("RG-DEMO","T1","Invoice mismatch",12000000,"Critical",json.dumps({"expected":20000000,"actual":8000000}),"Open",date,date,"Review invoice"))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",("e1","RG-DEMO",date,"Human decision","SECRET-NOTE"))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",("e2","RG-DEMO",date,"AI investigation completed","Verify invoice reconciliation."))
            db.execute("""CREATE VIEW portfolio_history AS SELECT event_id,case_id,occurred_at,action,
                CASE WHEN action IN ('Detected','AI investigation completed') THEN note ELSE 'Private note omitted' END AS note FROM audit_log""")
            db.execute("CREATE VIEW portfolio_alerts AS SELECT alert_id,case_id,kind,subject,status,attempts,created_at,sent_at FROM outbox")
            db.execute("CREATE VIEW portfolio_runs AS SELECT run_id,started_at,finished_at,status,'Private logs omitted' AS details FROM pipeline_runs")
        # Test request handlers without production lifespan (which correctly requires a real Neon reader).
        self.client=TestClient(app)
        self.addCleanup(self.client.close)

    def test_read_endpoints(self):
        self.assertEqual(self.client.get("/api/summary").json()["kpi"]["orders"],1)
        self.assertEqual(self.client.get("/api/cases?severity=Critical").json()["total"],1)
        result=self.client.get("/api/cases/RG-DEMO").json()
        self.assertIn("Verify invoice reconciliation.",str(result))
        self.assertNotIn("SECRET-NOTE",str(result))
        for endpoint in ("/api/alerts","/api/model","/api/runs","/api/anomalies"):
            self.assertEqual(self.client.get(endpoint).status_code,200)

    def test_reports(self):
        for endpoint in ("/api/report","/api/cases/RG-DEMO/pdf"):
            answer=self.client.get(endpoint)
            self.assertEqual(answer.status_code,200)
            self.assertTrue(answer.content.startswith(b"%PDF"))

    def test_public_cannot_change_cases_or_investigate(self):
        for endpoint in ("/api/cases/RG-DEMO","/api/cases/RG-DEMO/investigate"):
            self.assertIn(self.client.post(endpoint,json={"status":"Confirmed"}).status_code,(404,405))
        self.assertEqual(self.client.get("/api/cases/RG-DEMO").json()["status"],"Open")


if __name__=="__main__":
    unittest.main()
