import json
from datetime import datetime, timezone
from uuid import uuid4

def utcnow(): return datetime.now(timezone.utc)
def stamp(dt=None): return (dt or utcnow()).isoformat(timespec="seconds")
def uid(): return uuid4().hex
def jsonstr(value): return json.dumps(value, ensure_ascii=False, default=str)
def money(paise): return f"INR {paise / 100:,.2f}"
