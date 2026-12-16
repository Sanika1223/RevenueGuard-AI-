from datetime import timedelta
from zoneinfo import ZoneInfo
from backend.core.config import env
from backend.core.db import connect
from backend.core.util import utcnow,stamp,money
from automation.alerts.outbox import queue

def scheduled_jobs():
    now=utcnow(); local=now.astimezone(ZoneInfo(env("LOCAL_TIMEZONE","Asia/Kolkata")))
    with connect() as db:
        # Escalate only alert-enabled cases, not historical backfill.
        for c in db.rows("""SELECT c.* FROM cases c JOIN outbox a ON a.case_id=c.case_id AND a.kind='Instant'
                    WHERE c.status IN ('Open','Investigating','Confirmed') AND c.detected_at<=?""",
                    (stamp(now-timedelta(hours=int(env("ESCALATE_HOURS","48")))),)):
            queue(db,"escalation-"+c["case_id"],"Escalation",f"Overdue investigation | {c['case_id']}",
                f"Investigation remains unresolved. Potential leakage: {money(c['detected_paise'])}. Status: {c['status']}.",c["case_id"])
        if local.hour>=int(env("REPORT_HOUR","9")):
            day=local.date().isoformat()
            queue(db,"daily-"+day,"Daily summary",f"RevenueGuard daily snapshot | {day}",
                  "Attached cumulative portfolio snapshot, including estimated leakage, confirmed losses and recorded recoveries.",attachment=f"daily-{day}.pdf")
            if local.weekday()==0:
                week=local.date().isocalendar()
                key=f"{week.year}-W{week.week:02d}"
                queue(db,"weekly-"+key,"Weekly summary",f"RevenueGuard weekly snapshot | {key}",
                     "Attached cumulative weekly executive snapshot.",attachment=f"weekly-{key}.pdf")
