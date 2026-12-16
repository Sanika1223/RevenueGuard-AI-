import sqlite3
from contextlib import contextmanager
from backend.core.config import ROOT, env

class DB:
    def __init__(self, conn, pg=False):
        self.conn, self.pg = conn, pg
    def sql(self, statement):
        return statement.replace("?", "%s") if self.pg else statement
    def execute(self, statement, params=()):
        return self.conn.execute(self.sql(statement), tuple(params))
    def many(self, statement, rows):
        with self.conn.cursor() as cursor:
            cursor.executemany(self.sql(statement), rows)
    def rows(self, statement, params=()):
        return [dict(x) for x in self.execute(statement, params).fetchall()]
    def row(self, statement, params=()):
        result = self.execute(statement, params).fetchone()
        return dict(result) if result is not None else None

@contextmanager
def connect():
    url = env("DATABASE_URL", "sqlite:///data/revenueguard.sqlite")
    pg = env("DB_ENGINE") == "postgresql" or url.startswith(("postgresql://","postgres://"))
    if pg:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(url if url.startswith(("postgresql://","postgres://")) and env("DB_ENGINE") != "postgresql" else "", row_factory=dict_row)
    else:
        if not url.startswith("sqlite:///"):
            raise ValueError("DATABASE_URL must be sqlite:/// or postgresql://")
        path = ROOT / url.removeprefix("sqlite:///")
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=60)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield DB(conn, pg)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def initialize():
    with connect() as db:
        for name in ("schema.sql", "reconciliation.sql"):
            script = (ROOT / "database" / name).read_text(encoding="utf-8")
            if db.pg:
                script = script.replace("CREATE VIEW IF NOT EXISTS", "CREATE OR REPLACE VIEW")
                for statement in script.split(";"):
                    if statement.strip(): db.execute(statement)
            else:
                db.conn.executescript(script)

def insert_many(db, table, columns, rows):
    if not rows: return
    q = ",".join("?" for _ in columns)
    stmt = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({q})"
    # sqlite cursors do not implement context manager
    if db.pg: db.many(stmt, rows)
    else: db.conn.executemany(stmt, rows)
