"""Create a constrained Neon login and sanitized demo views; run locally only."""
import getpass
import secrets
from urllib.parse import urlsplit,urlunsplit,quote,parse_qs
import psycopg
from psycopg import sql

ROLE="revenueguard_portfolio"


def main():
    print("Create a dedicated read-only database login for the public dashboard.")
    url=getpass.getpass("Paste Neon DIRECT OWNER connection URL (hidden): ").strip()
    parts=urlsplit(url)
    if (parts.scheme not in ("postgresql","postgres") or not (parts.hostname or "").endswith(".neon.tech")
        or "-pooler." in parts.hostname or parse_qs(parts.query).get("sslmode",[""])[0] not in ("require","verify-ca","verify-full")):
        raise SystemExit("Use an encrypted, direct Neon PostgreSQL connection URL.")
    password=secrets.token_urlsafe(32)
    confirm=input("Type PUBLIC to create read-only access for your synthetic demo: ")
    if confirm.strip()!="PUBLIC":
        print("Cancelled.")
        return
    identifier=sql.Identifier(ROLE)
    with psycopg.connect(url,connect_timeout=20) as conn:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(ROLE,)).fetchone():
            raise SystemExit("Portfolio role already exists. No password changed; use the previously generated URL.")
        # No raw human notes, email bodies, error details or execution logs are exposed.
        conn.execute("""CREATE OR REPLACE VIEW public.portfolio_history AS
            SELECT event_id,case_id,occurred_at,action,
            CASE WHEN action IN ('Detected','AI investigation completed')
                 THEN LEFT(note,3500)
                 ELSE 'Private review note omitted from the demo.' END AS note
            FROM public.audit_log""")
        conn.execute("""CREATE OR REPLACE VIEW public.portfolio_alerts AS
            SELECT alert_id,case_id,kind,
              CASE WHEN kind IN ('Instant','AI Investigation','Recovery','Escalation','Daily summary','Weekly summary')
                   THEN subject ELSE 'Pipeline notification' END AS subject,
              status,attempts,created_at,sent_at FROM public.outbox""")
        conn.execute("""CREATE OR REPLACE VIEW public.portfolio_runs AS
            SELECT run_id,started_at,finished_at,status,
            CAST('Private execution logs omitted from portfolio.' AS TEXT) AS details FROM public.pipeline_runs""")
        conn.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(identifier,sql.Literal(password)))
        dbname=conn.info.dbname
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(dbname),identifier))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(identifier))
        conn.execute(sql.SQL("""GRANT SELECT ON public.cases,public.transactions,
            public.anomaly_reviews,public.model_monitor,public.portfolio_history,
            public.portfolio_alerts,public.portfolio_runs TO {}""").format(identifier))
        conn.execute(sql.SQL("GRANT SELECT(status) ON public.outbox TO {}").format(identifier))
        conn.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(identifier))
        # Fail closed if the new login has inherited unexpected object privileges.
        if conn.execute("SELECT has_schema_privilege(%s,'public','CREATE')",(ROLE,)).fetchone()[0]:
            raise RuntimeError("Unexpected schema CREATE grant")
        if conn.execute("""SELECT EXISTS(SELECT 1 FROM information_schema.tables
            WHERE table_schema='public' AND table_type='BASE TABLE'
            AND (has_table_privilege(%s,quote_ident(table_schema)||'.'||quote_ident(table_name),'INSERT')
            OR has_table_privilege(%s,quote_ident(table_schema)||'.'||quote_ident(table_name),'UPDATE')
            OR has_table_privilege(%s,quote_ident(table_schema)||'.'||quote_ident(table_name),'DELETE')
            OR has_table_privilege(%s,quote_ident(table_schema)||'.'||quote_ident(table_name),'TRUNCATE')))""",(ROLE,ROLE,ROLE,ROLE)).fetchone()[0]:
            raise RuntimeError("Unexpected database write privileges")
    # Never save or send this credential automatically. User copies directly to Render secret configuration.
    host=parts.hostname+(f":{parts.port}" if parts.port else "")
    ro_url=urlunsplit((parts.scheme,quote(ROLE,safe="")+":"+quote(password,safe="")+"@"+host,parts.path,parts.query,""))
    print("\nSave this privately in Render as DATABASE_URL (do NOT post or commit it):")
    print(ro_url)
    with psycopg.connect(ro_url,connect_timeout=20) as reader:
        n=reader.execute("SELECT COUNT(*) FROM public.transactions").fetchone()[0]
        reader.execute("SELECT status,COUNT(*) FROM public.outbox GROUP BY status").fetchall()
        reader.execute("SELECT * FROM public.portfolio_history LIMIT 1").fetchone()
        print(f"Read-only access verified: {n:,} transactions.")


if __name__=="__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:
        print("Setup failed:",type(error).__name__,"SQLSTATE:",getattr(error,"sqlstate",None))
        print("If the role was already committed, ask for recovery instructions. Never share connection strings.")
        raise SystemExit(1)
