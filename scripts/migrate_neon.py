"""One-time migration from local RevenueGuard PostgreSQL to an empty Neon DB.

Run from project root: python -m scripts.migrate_neon
The destination URL is entered without echo and is never saved or printed.
Source uses the existing .env settings; cloud data is copied in one transaction.
"""
import getpass
from urllib.parse import urlsplit, parse_qs
from backend.core.config import ROOT
from backend.core.db import connect


TABLES = [
    "batches", "transactions", "invoices", "discounts", "payments",
    "refunds", "product_costs", "scans", "cases", "audit_log",
    "outbox", "pipeline_runs", "model_monitor", "anomaly_reviews",
]
OPTIONAL = ["ai_agent_settings", "ai_agent_jobs"]
AGENT_DDL = """
CREATE TABLE IF NOT EXISTS ai_agent_settings (
    name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ai_agent_jobs (
    case_id TEXT PRIMARY KEY REFERENCES cases(case_id),
    status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt TEXT NOT NULL, claim_token TEXT, lease_until TEXT,
    completed_at TEXT, last_error TEXT);
"""


class MigrationError(Exception):
    pass


def execute_ddl(conn, script):
    for statement in script.split(";"):
        if statement.strip():
            conn.execute(statement)


def names(conn):
    with conn.cursor() as cursor:
        cursor.execute("""SELECT table_name FROM information_schema.tables
            WHERE table_schema='public' AND table_type='BASE TABLE'""")
        return {row["table_name"] if isinstance(row, dict) else row[0]
                for row in cursor.fetchall()}


def columns(conn, table):
    with conn.cursor() as cursor:
        cursor.execute("""SELECT column_name FROM information_schema.columns
            WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position""",(table,))
        return [row["column_name"] if isinstance(row, dict) else row[0]
                for row in cursor.fetchall()]


def count(conn, table):
    from psycopg import sql
    with conn.cursor() as cursor:
        cursor.execute(sql.SQL("SELECT COUNT(*) AS n FROM public.{}").format(sql.Identifier(table)))
        row=cursor.fetchone()
        return row["n"] if isinstance(row,dict) else row[0]


def migrate():
    import psycopg
    from psycopg import sql

    print("RevenueGuard AI - local PostgreSQL to empty Neon database")
    target_url = getpass.getpass("Paste the Neon DIRECT connection string (hidden): ").strip()
    parsed = urlsplit(target_url)
    if parsed.scheme not in ("postgresql","postgres") or not (parsed.hostname or "").endswith(".neon.tech"):
        raise MigrationError("Destination must be a Neon PostgreSQL connection URL.")
    if "-pooler." in parsed.hostname:
        raise MigrationError("Use the direct connection string: disable Connection pooling in Neon.")
    params = parse_qs(parsed.query)
    if params.get("sslmode",[""])[0] not in ("require","verify-ca","verify-full"):
        raise MigrationError("Neon connection must use sslmode=require or stronger.")
    with connect() as source:
        if not source.pg:
            raise MigrationError("The existing .env must point to local PostgreSQL.")
        if source.conn.info.host not in ("127.0.0.1","localhost","::1",""):
            raise MigrationError("Source must be your local PostgreSQL database. Existing settings were not changed.")
        source.conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        size=source.row("SELECT pg_database_size(current_database()) AS bytes")
        print(f"Local database size: {size['bytes']/1024**2:.1f} MiB")
        if size["bytes"] > 800*1024**2:
            raise MigrationError("Local database is too large for this conservative free-plan migration limit.")
        available=names(source.conn)
        missing=set(TABLES)-available
        if missing:
            raise MigrationError("Missing local tables: "+", ".join(sorted(missing)))
        extra=[t for t in OPTIONAL if t in available]
        tables=TABLES+extra
        print("Local database:",source.conn.info.dbname)
        print("Destination database:",parsed.path.lstrip("/") or "(default)")
        print("Only a completely empty Neon database is accepted.")
        print("Copies ledger records, cases, audit notes, alert records and monitoring data.")
        print("No .env, Gmail token, credentials.json or model files are uploaded.")
        if input("Type MIGRATE to copy this synthetic dataset to Neon: ").strip() != "MIGRATE":
            print("Cancelled; no destination data written.")
            return
        with psycopg.connect(target_url,connect_timeout=20) as target:
            if names(target):
                raise MigrationError("Destination already contains tables. Nothing was changed; use a new empty database.")
            execute_ddl(target,(ROOT/"database/schema.sql").read_text(encoding="utf-8"))
            execute_ddl(target,(ROOT/"database/reconciliation_postgres.sql").read_text(encoding="utf-8"))
            if extra:
                execute_ddl(target,AGENT_DDL)
            for table in tables:
                src_cols=columns(source.conn,table)
                dst_cols=columns(target,table)
                if set(src_cols)!=set(dst_cols):
                    raise MigrationError("Column mismatch for "+table+"; all destination changes rolled back.")
                expected=count(source.conn,table)
                spec=sql.SQL("public.{} ({})").format(sql.Identifier(table),
                        sql.SQL(", ").join(map(sql.Identifier,src_cols)))
                out=sql.SQL("COPY {} TO STDOUT").format(spec)
                into=sql.SQL("COPY {} FROM STDIN").format(spec)
                with source.conn.cursor() as sc,target.cursor() as tc:
                    with sc.copy(out) as reader,tc.copy(into) as writer:
                        for data in reader:
                            writer.write(data)
                actual=count(target,table)
                if actual!=expected:
                    raise RuntimeError("Row count mismatch: "+table)
                print(f"{table}: {actual:,} rows verified",flush=True)
            # Build the public dashboard against a verified migrated dataset.
            local_total=count(source.conn,"transactions")
            remote_total=count(target,"transactions")
            if local_total!=remote_total:
                raise RuntimeError("Final transaction count mismatch.")
        print(f"Migration complete: {remote_total:,} transactions copied and verified.")
        print("Local database and .env are unchanged. No cloud email or AI worker was started.")


if __name__ == "__main__":
    try:
        migrate()
    except MigrationError as error:
        print("Migration stopped:",error)
        raise SystemExit(1)
    except Exception as error:
        # Avoid leaking target connection arguments or private records in error details.
        print("Migration failed:",type(error).__name__,
              "SQLSTATE:",getattr(error,"sqlstate",None))
        print("The destination transaction was rolled back if it had started.")
        raise SystemExit(1)
