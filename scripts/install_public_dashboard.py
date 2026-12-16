"""Attach public-only UI mode; preserve normal local behaviour."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=root/"frontend/src/main.jsx"
source=p.read_text(encoding="utf-8")
line='import "./portfolio-mode.js";'
if line not in source:
    p.write_text(line+"\n"+source,encoding="utf-8")
    print("Portfolio mode connected to React frontend.")
else:
    print("Portfolio mode already connected.")
print("Local dashboard retains normal editing features.")
