"""Isolated tests: temporary SQLite and mocked Ollama, never real emails."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from automation.agents import investigator as agent
from automation.alerts.outbox import dispatch, queue_case
from backend.core.db import connect, initialize
from backend.core.util import jsonstr
from backend.services.reporting import case_pdf


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        settings = patch.dict(os.environ, {
            "DATABASE_URL":"sqlite:///"+str(self.base/"test.sqlite"),
            "DB_ENGINE":"", "EMAIL_ENABLED":"false",
            "AI_AGENT_ENABLED":"true", "OLLAMA_ENABLED":"true"
        })
        settings.start()
        self.addCleanup(settings.stop)
        initialize()
        agent.activate()
        with connect() as db:
            db.execute("UPDATE ai_agent_settings SET value=? WHERE name='activated_at'",
                       ("2026-01-02T00:00:00+00:00",))

    def case(self, cid, created, risk="Critical", state="Open", alert="Sent"):
        evidence = {"expected_field":"expected_invoice_paise","actual_field":"invoice_paise",
                    "expected":20000000,"actual":5000000}
        with connect() as db:
            db.execute("INSERT INTO batches VALUES (?,?,?,?)",
                       ("B-"+cid,"digest-"+cid,created,1))
            db.execute("INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?,?,?)",
                       ("T-"+cid,"B-"+cid,created,"North","Web","Test",1,20000000,0,100))
            db.execute("""INSERT INTO cases
               (case_id,transaction_id,leakage_type,detected_paise,severity,evidence,ml_probability,status,
               detected_at,updated_at,summary) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
               (cid,"T-"+cid,"Invoice mismatch",15000000,risk,jsonstr(evidence),.99,
                state,created,created,"Investigate invoice mismatch."))
            if alert:
                queue_case(db,cid,risk,"Invoice mismatch",15000000,"Review mismatch")
                db.execute("UPDATE outbox SET created_at=?,status=? WHERE case_id=?",
                           (created,alert,cid))

    def test_new_case_audit_outbox_pdf_no_duplicate(self):
        self.case("old","2026-01-01T00:00:00+00:00")
        self.case("new","2026-01-03T00:00:00+00:00")
        self.case("medium","2026-01-03T00:00:00+00:00","Medium")
        self.case("historical","2026-01-03T00:00:00+00:00",alert=None)
        self.case("pending","2026-01-03T00:00:00+00:00",alert="Pending")
        self.case("closed","2026-01-03T00:00:00+00:00",state="Resolved")
        with patch.object(agent,"investigate",return_value={
            "source":"Ollama (unverified AI advisory)","text":"Verify invoice authorization."}) as mock:
            self.assertEqual(agent.run_one(),"completed")
            self.assertEqual(agent.run_one(),"idle")
            self.assertEqual(mock.call_count,1)
        with connect() as db:
            note = db.row("SELECT * FROM audit_log WHERE action=?",(agent.ACTION,))
            self.assertEqual(note["case_id"],"new")
            self.assertEqual(db.row("SELECT status FROM cases WHERE case_id='new'")["status"],"Open")
            self.assertEqual(db.row("SELECT COUNT(*) AS n FROM outbox WHERE kind='AI Investigation'")["n"],1)
            self.assertEqual(db.row("SELECT recovered_paise FROM cases WHERE case_id='new'")["recovered_paise"],0)
            db.execute("UPDATE outbox SET status='Sent' WHERE case_id='pending'")
        # Original pending alert is now marked Sent: only AI follow-up is pending.
        with patch("automation.alerts.outbox.ROOT",self.base),patch("backend.services.reporting.ROOT",self.base):
            self.assertEqual(dispatch()["preview"],1)
            self.assertEqual(dispatch()["preview"],0)
            pdf = case_pdf("new",self.base/"case.pdf")
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
            try:
                from pypdf import PdfReader
            except ImportError:
                pass
            else:
                extracted = " ".join(page.extract_text() for page in PdfReader(pdf).pages)
                self.assertIn("Verify invoice authorization.", extracted)
            preview = next((self.base/"reports/generated/email_previews").glob("*.eml"))
            self.assertIn("AI investigation ready",preview.read_text())

    def test_fallback_retries_then_fails_without_false_ai_email(self):
        self.case("new","2026-01-03T00:00:00+00:00")
        with patch.object(agent,"investigate",return_value={
              "source":"Evidence-based template","text":"Fallback"}):
            for expected in ("retry","retry","failed"):
                self.assertEqual(agent.run_one(),expected)
                with connect() as db:
                    db.execute("UPDATE ai_agent_jobs SET next_attempt=? WHERE case_id='new'",
                               ("2000-01-01T00:00:00+00:00",))
            self.assertEqual(agent.run_one(),"idle")
        with connect() as db:
            self.assertEqual(db.row("SELECT status FROM ai_agent_jobs")["status"],"Failed")
            self.assertEqual(db.row("SELECT COUNT(*) AS n FROM outbox WHERE kind='AI Investigation'")["n"],0)

    def test_disabled(self):
        with patch.dict(os.environ,{"AI_AGENT_ENABLED":"false"}):
            self.assertEqual(agent.run_one(),"disabled")


if __name__ == "__main__":
    unittest.main()
