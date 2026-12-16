"""SHAP is optional; never invent SHAP values when the dependency is unavailable."""
import numpy as np
from ml.features import features
from backend.core.config import ROOT
import joblib

def explain_row(row):
    path=ROOT/"ml/saved_models/revenueguard.joblib"
    if not path.exists(): return {"available":False,"reason":"Train the model first."}
    try:
        import shap
    except ImportError:
        return {"available":False,"reason":"Install requirements-ml.txt for SHAP."}
    bundle=joblib.load(path); X=features([row])
    try:
        explainer=shap.TreeExplainer(bundle["classifier"])
        result=explainer(X)
        vals=np.asarray(result.values)
        if vals.ndim==3: vals=vals[0,:,-1]
        else: vals=vals[0]
        return {"available":True,"method":"Tree SHAP (model output scale, not currency)",
                "contributions":sorted([{"feature":k,"value":float(v)} for k,v in zip(X.columns,vals)],key=lambda x:abs(x["value"]),reverse=True)}
    except Exception as exc:
        return {"available":False,"reason":f"SHAP unavailable for this model/runtime: {type(exc).__name__}"}
