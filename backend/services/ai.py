import json
import httpx
from backend.core.config import env,flag
from backend.services.cases import get_case

def investigate(case_id):
    c=get_case(case_id)
    if not c: raise KeyError(case_id)
    fallback={"source":"Evidence-based template","text":c["summary"]+" Human verification is required."}
    if not flag("OLLAMA_ENABLED"): return fallback
    facts={k:c[k] for k in ("case_id","leakage_type","detected_paise","severity","evidence")}
    prompt=("You are a finance operations assistant. All amounts are integer INR paise. Use only the provided ledger evidence. "
            "State estimated impact in INR, explain what the variance indicates, list 3 verification steps and require human approval. "
            "Do not invent data or claim recovery. Return concise plain text. Evidence: "+json.dumps(facts))
    try:
        response=httpx.post(env("OLLAMA_URL","http://127.0.0.1:11434").rstrip("/")+"/api/generate",
                   json={"model":env("OLLAMA_MODEL","llama3.2"),"prompt":prompt,"stream":False},timeout=75)
        response.raise_for_status()
        return {"source":"Ollama (unverified AI advisory)","text":response.json()["response"]}
    except Exception:
        return dict(fallback,warning="Ollama unavailable; deterministic evidence returned.")
