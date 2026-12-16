"""Durable outbox: stable IDs prevent repeat queueing. Dry-run produces real .eml previews."""
import smtplib, ssl
from email.message import EmailMessage
from pathlib import Path
from datetime import timedelta
from backend.core.config import ROOT,env,flag
from backend.core.db import connect
from backend.core.util import stamp,utcnow,money

def queue(db,alert_id,kind,subject,body,case_id=None,attachment=None):
    now=stamp()
    db.execute("""INSERT INTO outbox (alert_id,case_id,kind,subject,body,attachment,status,created_at,next_attempt)
                  VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (alert_id) DO NOTHING""",
                  (alert_id,case_id,kind,subject,body,attachment,"Pending",now,now))

def queue_case(db,case_id,sev,kind,amount,summary):
    queue(db,"instant-"+case_id,"Instant",f"{sev} revenue leakage detected | {case_id}",
          f"RevenueGuard AI\n\n{sev} estimated loss: {money(amount)}\nPattern: {kind}\nInvestigation: {case_id}\n\n{summary}\n\nReview and confirm before any corrective action. Synthetic demonstration.",
          case_id,f"{case_id}.pdf" if sev=="Critical" else None)

def queue_recovery(db,c,recovered):
    queue(db,f"recovery-{c['case_id']}-{recovered}","Recovery",f"Recovery recorded | {c['case_id']}",
          f"Authorized recovery recorded: {money(recovered)} cumulative.\nCase: {c['case_id']}",c["case_id"])

def message_for(item):
    from backend.services.reporting import case_pdf, summary_pdf
    msg=EmailMessage()
    msg["From"]=env("SMTP_USER") or "revenueguard@example.invalid"
    msg["To"]=env("ALERT_TO") or "finance@example.invalid"
    msg["Subject"]=item["subject"]
    msg["Message-ID"]=f"<{item['alert_id']}@revenueguard.local>"
    msg.set_content(item["body"])
    if item["attachment"]:
        filename=Path(item["attachment"]).name
        path=ROOT/"reports/generated"/filename
        if item["case_id"]: case_pdf(item["case_id"], path)
        else: summary_pdf(path,item["kind"])
        msg.add_attachment(path.read_bytes(),maintype="application",subtype="pdf",filename=filename)
    return msg

def finish(alert_id,status,error=None,delay=0):
    now=utcnow()
    with connect() as db:
        db.execute("UPDATE outbox SET status=?,last_error=?,next_attempt=?,sent_at=? WHERE alert_id=?",
                   (status,error,stamp(now+timedelta(seconds=delay)),stamp(now) if status in {"Sent","Preview"} else None,alert_id))

def dispatch(limit=100):
    # Pending rows claimed with a compare-and-set. A crash during send is ambiguous;
    # stale Sending rows become Uncertain, not automatically resent.
    with connect() as db:
        db.execute("UPDATE outbox SET status='Uncertain',last_error='Worker stopped during send; verify mailbox before retry' WHERE status='Sending' AND next_attempt<?",
                   (stamp(utcnow()-timedelta(minutes=15)),))
        items=db.rows("SELECT * FROM outbox WHERE status='Pending' AND next_attempt<=? ORDER BY created_at,alert_id LIMIT ?",(stamp(),limit))
    sent=0; preview=0; failed=0
    for item in items:
        with connect() as db:
            claim=db.execute("UPDATE outbox SET status='Sending',attempts=attempts+1,next_attempt=? WHERE alert_id=? AND status='Pending'",(stamp(),item["alert_id"]))
            if claim.rowcount!=1: continue
        sending=False
        try:
            msg=message_for(item)
            if not flag("EMAIL_ENABLED"):
                path=ROOT/"reports/generated/email_previews"/f"{item['alert_id']}.eml"
                path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(msg.as_bytes())
                finish(item["alert_id"],"Preview"); preview+=1; continue
            if env("EMAIL_TRANSPORT") == "gmail_api":
                from automation.alerts.gmail_api import get_gmail_service, send_email
                service = get_gmail_service()
                sending = True
                send_email(service, msg)
            else:
                if not all(env(k) for k in ("SMTP_USER","SMTP_PASSWORD","ALERT_TO")):
                    raise ValueError("Email configuration incomplete")
                with smtplib.SMTP(env("SMTP_HOST","smtp.gmail.com"),int(env("SMTP_PORT","587")),timeout=25) as server:
                    server.ehlo()
                    server.starttls(context=ssl.create_default_context())
                    server.ehlo()
                    server.login(env("SMTP_USER"),env("SMTP_PASSWORD"))
                    sending=True
                    refused=server.send_message(msg)
                    if refused:
                        raise RuntimeError("One or more recipients refused")
            finish(item["alert_id"],"Sent"); sent+=1
        except Exception as ex:
            # Never include SMTP credentials or full server response in logs.
            attempts=item["attempts"]+1
            status="Uncertain" if sending else ("Pending" if attempts<3 else "Failed")
            finish(item["alert_id"],status,type(ex).__name__,min(900,60*2**attempts))
            failed+=1
    return {"sent":sent,"preview":preview,"failed_or_uncertain":failed}
