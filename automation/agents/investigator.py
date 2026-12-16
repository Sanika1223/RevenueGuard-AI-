"""Bounded, restart-safe investigation agent. Never changes financial decisions."""
import argparse
import logging
import time
from datetime import timedelta

from automation.alerts.outbox import queue
from backend.core.config import env, flag
from backend.core.db import connect, initialize
from backend.core.util import money, stamp, uid, utcnow
from backend.services.ai import investigate
from backend.services.cases import get_case

log = logging.getLogger("revenueguard.investigator")
ACTION = "AI investigation completed"
MAX_ATTEMPTS = 3


def activate():
    """Record the first activation time, excluding historical alerts."""
    initialize()
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS ai_agent_settings (
            name TEXT PRIMARY KEY, value TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS ai_agent_jobs (
            case_id TEXT PRIMARY KEY REFERENCES cases(case_id),
            status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt TEXT NOT NULL, claim_token TEXT,
            lease_until TEXT, completed_at TEXT, last_error TEXT)""")
        db.execute("""INSERT INTO ai_agent_settings (name,value)
            VALUES ('activated_at',?) ON CONFLICT (name) DO NOTHING""", (stamp(),))
        return db.row("SELECT value FROM ai_agent_settings WHERE name='activated_at'")["value"]


def claim_one():
    """Prioritize critical cases; release abandoned read-only work."""
    now = stamp()
    token = uid()
    with connect() as db:
        db.execute("""UPDATE ai_agent_jobs
            SET status=CASE WHEN attempts>=? THEN 'Failed' ELSE 'Pending' END,
                claim_token=NULL, lease_until=NULL, last_error='Expired claim'
            WHERE status='Running' AND lease_until<=?""", (MAX_ATTEMPTS, now))
        start = db.row("SELECT value FROM ai_agent_settings WHERE name='activated_at'")["value"]
        db.execute("""INSERT INTO ai_agent_jobs (case_id,status,next_attempt)
            SELECT DISTINCT c.case_id,'Pending',?
            FROM cases c JOIN outbox o ON o.case_id=c.case_id
            WHERE o.kind='Instant' AND o.created_at>=?
              AND o.status IN ('Sent','Preview')
              AND c.severity IN ('High','Critical')
              AND c.status IN ('Open','Investigating','Confirmed')
            ON CONFLICT (case_id) DO NOTHING""", (now,start))
        db.execute("""UPDATE ai_agent_jobs SET status='Skipped'
            WHERE status='Pending' AND case_id IN
            (SELECT case_id FROM cases WHERE status IN ('Resolved','Dismissed'))""")
        item = db.row("""SELECT j.case_id,j.attempts FROM ai_agent_jobs j
            JOIN cases c ON c.case_id=j.case_id
            WHERE j.status='Pending' AND j.next_attempt<=? AND j.attempts<?
            ORDER BY CASE WHEN c.severity='Critical' THEN 0 ELSE 1 END,
                     j.next_attempt,j.case_id LIMIT 1""", (now,MAX_ATTEMPTS))
        if not item:
            return None
        cur = db.execute("""UPDATE ai_agent_jobs SET status='Running',
            attempts=attempts+1,claim_token=?,lease_until=?
            WHERE case_id=? AND status='Pending' AND next_attempt<=?""",
            (token,stamp(utcnow()+timedelta(minutes=5)),item["case_id"],now))
        if cur.rowcount != 1:
            return None
        return dict(item,token=token,attempts=item["attempts"]+1)


def fail_job(item, reason):
    final = item["attempts"] >= MAX_ATTEMPTS
    with connect() as db:
        changed = db.execute("""UPDATE ai_agent_jobs SET status=?,next_attempt=?,
            claim_token=NULL,lease_until=NULL,last_error=?
            WHERE case_id=? AND status='Running' AND claim_token=?""",
            ("Failed" if final else "Pending",
             stamp(utcnow()+timedelta(seconds=60*2**(item["attempts"]-1))),
             reason,item["case_id"],item["token"]))
        if changed.rowcount and final:
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                (uid(),item["case_id"],stamp(),"AI investigation unavailable",
                 "Ollama did not return an AI advisory after three attempts. "
                 "The original evidence and instant alert remain valid. Manual investigation required."))
    return "failed" if final else "retry"


def run_one():
    if not flag("AI_AGENT_ENABLED") or not flag("OLLAMA_ENABLED"):
        return "disabled"
    item = claim_one()
    if item is None:
        return "idle"
    case_id = item["case_id"]
    try:
        case = get_case(case_id)
        if not case:
            return fail_job(item, "Case not found")
        result = investigate(case_id)
        source = str(result.get("source", ""))
        text = str(result.get("text", "")).strip()
        # Deterministic fallback must never be labelled as an LLM investigation.
        if not source.startswith("Ollama") or not text:
            return fail_job(item, "Ollama advisory unavailable")
        note = "Ollama AI advisory (unverified; human approval required)\n\n" + text[:3500]
        body = (
            "RevenueGuard AI - automated investigation follow-up\n\n"
            f"Case: {case_id}\nRisk: {case['severity']}\n"
            f"Estimated exposure: {money(case['detected_paise'])}\n"
            f"Pattern: {case['leakage_type']}\n\n"
            f"{note}\n\n"
            "Review ledger evidence before confirmation or any financial correction. "
            "This is not a confirmed loss or recovered revenue."
        )
        # Record completion, audit note, and outbox entry in one transaction.
        with connect() as db:
            # Close the race with a human resolution while Ollama was running.
            q = "SELECT status FROM cases WHERE case_id=?"
            if db.pg:
                q += " FOR UPDATE"
            current = db.row(q,(case_id,))
            if not current or current["status"] in ("Resolved","Dismissed"):
                db.execute("""UPDATE ai_agent_jobs SET status='Skipped',claim_token=NULL,
                    lease_until=NULL WHERE case_id=? AND claim_token=?""",(case_id,item["token"]))
                return "skipped"
            changed = db.execute("""UPDATE ai_agent_jobs SET status='Completed',
                completed_at=?,claim_token=NULL,lease_until=NULL,last_error=NULL
                WHERE case_id=? AND status='Running' AND claim_token=?""",
                (stamp(),case_id,item["token"]))
            if changed.rowcount != 1:
                return "claim_lost"
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                (uid(),case_id,stamp(),ACTION,note))
            queue(db,"ai-investigation-"+case_id,"AI Investigation",
                f"AI investigation ready | {case_id}",body,case_id,
                f"{case_id}-ai-investigation.pdf")
        return "completed"
    except Exception as exc:
        log.warning("Investigation %s failed: %s",case_id,type(exc).__name__)
        return fail_job(item,type(exc).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    if not flag("AI_AGENT_ENABLED") or not flag("OLLAMA_ENABLED"):
        log.error("Enable AI_AGENT_ENABLED=true and OLLAMA_ENABLED=true in .env.")
        return 1
    start = activate()
    log.info("Agent active since %s; only new instant alerts are eligible.",start)
    if args.status:
        with connect() as db:
            print(db.rows("SELECT status,COUNT(*) AS count FROM ai_agent_jobs GROUP BY status"))
        return 0
    interval = max(5,int(env("AI_AGENT_POLL_SECONDS","15")))
    while True:
        try:
            outcome = run_one()
            log.info("Agent result: %s",outcome)
            if args.once:
                return 1 if outcome in ("failed","retry") else 0
        except Exception as exc:
            log.error("Agent cycle failed: %s",type(exc).__name__)
            if args.once:
                return 1
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())
