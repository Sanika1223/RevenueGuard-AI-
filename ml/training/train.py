"""Train on historic labeled synthetic orders only; chronological holdout; no ground truth feature."""
import argparse, json, platform
import numpy as np
import pandas as pd
import sklearn, joblib
from sklearn.ensemble import IsolationForest, HistGradientBoostingClassifier
from sklearn.metrics import classification_report, average_precision_score, roc_auc_score, confusion_matrix
from sklearn.inspection import permutation_importance
from backend.core.config import ROOT
from backend.core.db import connect, initialize
from ml.features import FEATURES, RULES, features
from pathlib import Path

def train(engine="auto", truth_path=None, output_dir=None):
    with connect() as db:
        rows=db.rows("SELECT * FROM reconciliation ORDER BY ordered_at, transaction_id")
    t=pd.read_csv(truth_path or ROOT/"data/reference/ground_truth.csv",keep_default_na=False)
    d=pd.DataFrame(rows).merge(t,on="transaction_id",validate="one_to_one")
    if len(d)<300: raise ValueError("Need at least 300 labeled historic orders")
    d=d.sort_values(["ordered_at","transaction_id"]).reset_index(drop=True)
    X=features(d); y=(d.injected_type!="None").astype(int)
    split=int(len(d)*.8); Xtr,Xte=X.iloc[:split],X.iloc[split:]; ytr,yte=y.iloc[:split],y.iloc[split:]
    if ytr.nunique()!=2 or yte.nunique()!=2: raise ValueError("Both splits require both classes")
    model=None
    if engine in {"auto","xgboost"}:
        try:
            from xgboost import XGBClassifier
            model=XGBClassifier(n_estimators=130,max_depth=4,learning_rate=.08,subsample=.9,colsample_bytree=.9,
                                eval_metric="logloss",random_state=42,n_jobs=4,tree_method="hist")
        except ImportError:
            if engine=="xgboost": raise
    if model is None: model=HistGradientBoostingClassifier(max_iter=100,max_depth=5,random_state=42)
    model.fit(Xtr,ytr)
    iso=IsolationForest(n_estimators=100,contamination=.05,random_state=42,n_jobs=4)
    iso.fit(Xtr[ytr==0].sample(n=min(20000,int((ytr==0).sum())),random_state=42))
    p=model.predict_proba(Xte)[:,1]; pred=(p>=.5).astype(int)
    anomaly=(iso.predict(Xte)==-1).astype(int)
    rules=(d.iloc[split:][list(RULES)].sum(axis=1)>0).astype(int)
    metrics={"model":type(model).__name__,"train_rows":len(Xtr),"test_rows":len(Xte),
       "train_end":d.iloc[split-1].ordered_at,"test_start":d.iloc[split].ordered_at,
       "test_positive_rows":int(yte.sum()),"threshold":.5,"roc_auc":roc_auc_score(yte,p),
       "average_precision":average_precision_score(yte,p),
       "classifier":classification_report(yte,pred,output_dict=True,zero_division=0),
       "classifier_confusion_matrix":confusion_matrix(yte,pred,labels=[0,1]).tolist(),
       "isolation_forest":classification_report(yte,anomaly,output_dict=True,zero_division=0),
       "rules":classification_report(yte,rules,output_dict=True,zero_division=0),
       "synthetic_data_warning":"Injected patterns are defined from reconciliation gaps; these metrics do not demonstrate real-world generalization.",
       "python":platform.python_version(),"sklearn":sklearn.__version__}
    small=Xte.sample(n=min(2500,len(Xte)),random_state=42); small_y=yte.loc[small.index]
    imp=permutation_importance(model,small,small_y,n_repeats=3,random_state=42,scoring="average_precision")
    metrics["permutation_importance"]={name:float(val) for name,val in zip(FEATURES,imp.importances_mean)}
    baseline={}
    for f in FEATURES:
        x=Xtr[f].to_numpy()
        # Quantile bins plus tail bins. Duplicate edges collapsed.
        inner=np.unique(np.r_[np.quantile(x,np.linspace(.1,.9,9)), [0.,1e-12]] if np.mean(x==0)>.25 else np.quantile(x,np.linspace(.1,.9,9)))
        edges=np.r_[-np.inf,inner,np.inf]
        counts=np.histogram(x,bins=edges)[0]
        baseline[f]={"edges":edges.tolist(),"proportions":(counts/len(x)).tolist()}
    target=Path(output_dir) if output_dir else ROOT/"ml/saved_models"; target.mkdir(parents=True,exist_ok=True)
    joblib.dump({"classifier":model,"isolation":iso,"features":FEATURES,"baseline":baseline},target/"revenueguard.joblib")
    (target/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf-8")
    print(json.dumps({k:metrics[k] for k in ("model","train_rows","test_rows","roc_auc","average_precision","classifier_confusion_matrix")},indent=2))
    return metrics

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--engine",choices=["auto","xgboost","sklearn"],default="auto"); ap.add_argument("--truth",default=None); ap.add_argument("--output-dir",default=None); args=ap.parse_args()
    initialize(); train(args.engine,args.truth,args.output_dir)
