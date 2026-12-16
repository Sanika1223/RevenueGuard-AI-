"""Generate finance reports from case evidence, with no personal information."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from backend.core.config import ROOT
from backend.core.db import connect
from backend.core.util import money,stamp

def pdf_document(path,title,subtitle,sections):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="RGTitle",fontSize=25,leading=30,textColor=colors.HexColor("#10263E"),spaceAfter=8))
    styles.add(ParagraphStyle(name="RGSub",fontSize=10,leading=14,textColor=colors.HexColor("#52677B"),spaceAfter=20))
    styles["Heading2"].textColor=colors.HexColor("#146F69")
    def p(x,style="BodyText"): return Paragraph(escape(str(x)),styles[style])
    story=[p("RevenueGuard AI","RGTitle"),p(title,"Heading2"),p(subtitle,"RGSub")]
    for heading,rows in sections:
        story.extend([p(heading,"Heading2"),Spacer(1,6)])
        if isinstance(rows,str): story.extend([p(rows),Spacer(1,14)]); continue
        cells=[[p(a),p(b)] for a,b in rows]
        table=Table(cells,colWidths=[145,347],hAlign="LEFT")
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(0,-1),colors.HexColor("#EDF5F7")),("VALIGN",(0,0),(-1,-1),"TOP"),
             ("LINEBELOW",(0,0),(-1,-1),.4,colors.HexColor("#CFDCE4")),("TOPPADDING",(0,0),(-1,-1),8),("BOTTOMPADDING",(0,0),(-1,-1),8)]))
        story.extend([table,Spacer(1,14)])
    story.append(p("Synthetic data demonstration. Estimated discrepancies are not confirmed losses. Recovery requires authorized human review.","RGSub"))
    def footer(canvas,doc):
        canvas.setFont("Helvetica",9); canvas.setFillColor(colors.HexColor("#52677B"))
        canvas.drawString(49,34,"RevenueGuard AI | Confidential demo"); canvas.drawRightString(548,34,f"Page {doc.page}")
    SimpleDocTemplate(str(path),pagesize=A4,leftMargin=49,rightMargin=49,topMargin=44,bottomMargin=52).build(story,onFirstPage=footer,onLaterPages=footer)
    return path

def case_pdf(case_id, path=None):
    from backend.services.cases import get_case
    c=get_case(case_id)
    if not c: raise KeyError(case_id)
    e=c["evidence"]
    return pdf_document(path or ROOT/"reports/generated"/f"{case_id}.pdf","Investigation report",f"{case_id} | Generated {stamp()}",
        [("Investigation overview",[("Transaction",c["transaction_id"]),("Leakage type",c["leakage_type"]),("Risk",c["severity"]),("Status",c["status"]),
          ("Estimated impact",money(c["detected_paise"])),("Recorded recovery",money(c["recovered_paise"])),("Region / channel",f"{c['region']} / {c['channel']}")]),
         ("Ledger evidence",[(e["expected_field"].replace("_paise","").replace("_"," ").title(),money(e["expected"])),
          (e["actual_field"].replace("_paise","").replace("_"," ").title(),money(e["actual"])),
          ("ML leakage probability",f"{c['ml_probability']:.1%}" if c["ml_probability"] is not None else "Not scored")]),
         ("Recommended next action",c["summary"])] +
         [("AI investigation advisory (unverified)", h["note"])
          for h in c["history"] if h["action"] == "AI investigation completed"][-1:])

def summary_data():
    with connect() as db:
        kpi=db.row("""SELECT COUNT(*) AS cases,COALESCE(SUM(detected_paise),0) AS potential_paise,
            COALESCE(SUM(CASE WHEN status IN ('Confirmed','Resolved') THEN detected_paise ELSE 0 END),0) AS confirmed_paise,
            COALESCE(SUM(recovered_paise),0) AS recovered_paise,
            COALESCE(SUM(CASE WHEN status IN ('Open','Investigating') THEN detected_paise ELSE 0 END),0) AS pending_review_paise,
            COALESCE(SUM(CASE WHEN status IN ('Confirmed','Resolved') THEN detected_paise-recovered_paise ELSE 0 END),0) AS confirmed_outstanding_paise
            FROM cases WHERE status!='Dismissed'""")
        kpi.update(db.row("SELECT COUNT(*) AS orders,COALESCE(SUM(gross_paise),0) AS gross_paise FROM transactions"))
        kpi["ml_only_reviews"]=db.row("SELECT COUNT(*) AS n FROM anomaly_reviews")["n"]
        kpi["recovery_rate"]=round(100*kpi["recovered_paise"]/kpi["confirmed_paise"],2) if kpi["confirmed_paise"] else 0
        by_type=db.rows("SELECT leakage_type,COUNT(*) AS cases,SUM(detected_paise) AS amount_paise FROM cases WHERE status!='Dismissed' GROUP BY leakage_type ORDER BY amount_paise DESC")
        by_status=db.rows("SELECT status,COUNT(*) AS cases FROM cases GROUP BY status ORDER BY cases DESC")
        trend=db.rows("""SELECT SUBSTR(t.ordered_at,1,7) AS month,SUM(c.detected_paise) AS amount_paise,COUNT(*) AS cases
              FROM cases c JOIN transactions t ON t.transaction_id=c.transaction_id WHERE c.status!='Dismissed'
              GROUP BY SUBSTR(t.ordered_at,1,7) ORDER BY month""")
        by_region=db.rows("""SELECT t.region,SUM(c.detected_paise) AS amount_paise,COUNT(*) AS cases FROM cases c
                JOIN transactions t ON c.transaction_id=t.transaction_id WHERE c.status!='Dismissed' GROUP BY t.region ORDER BY amount_paise DESC""")
        severity=db.rows("SELECT severity,COUNT(*) AS cases FROM cases WHERE status!='Dismissed' GROUP BY severity")
        alerts=db.rows("SELECT status,COUNT(*) AS alerts FROM outbox GROUP BY status")
    return {"kpi":kpi,"by_type":by_type,"by_status":by_status,"trend":trend,"by_region":by_region,"severity":severity,"alerts":alerts}

def summary_pdf(path, label="Portfolio snapshot"):
    s=summary_data(); k=s["kpi"]
    return pdf_document(path,"Financial monitoring summary",f"{label} | Generated {stamp()}",
        [("Financial overview",[("Orders reconciled (loaded)",f"{k['orders']:,}"),("Gross order value",money(k["gross_paise"])),
         ("Estimated leakage",money(k["potential_paise"])),("Confirmed loss",money(k["confirmed_paise"])),
         ("Recovered",money(k["recovered_paise"])),("Confirmed outstanding",money(k["confirmed_outstanding_paise"])),("Recovery rate",f"{k['recovery_rate']}%")]),
         ("Leakage by pattern",[(x["leakage_type"],f"{money(x['amount_paise'])} | {x['cases']:,} cases") for x in s["by_type"]] or [("No cases","No discrepancies detected")]),
         ("Controls","Reconcile discrepancies, investigate supporting records, confirm loss and record recovery only after authorized review.")])
