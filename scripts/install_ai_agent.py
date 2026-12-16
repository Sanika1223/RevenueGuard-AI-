"""Add the AI advisory to existing case PDF output without replacing reporting code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "backend/services/reporting.py"
marker = "AI investigation advisory (unverified)"
old = '("Recommended next action",c["summary"])])'
new = '''("Recommended next action",c["summary"])] +
         [("AI investigation advisory (unverified)", h["note"])
          for h in c["history"] if h["action"] == "AI investigation completed"][-1:])'''
source = path.read_text(encoding="utf-8")
if marker in source:
    print("PDF integration already installed.")
elif source.count(old) != 1:
    raise SystemExit("Reporting code differs from expected version. No file changed. Ask for a compatible patch.")
else:
    updated = source.replace(old,new)
    compile(updated,str(path),"exec")
    path.write_text(updated,encoding="utf-8")
    print("PDF integration installed.")
print("Existing email transport, frontend and financial controls unchanged.")
