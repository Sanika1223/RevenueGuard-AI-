"""Generate notebook source and optionally execute cells to embed genuine sample outputs."""
import argparse,base64,contextlib,io,json
from pathlib import Path
from backend.core.config import ROOT

SETUP="""from pathlib import Path
import sys
ROOT = Path.cwd()
if not (ROOT/'data/raw').exists(): ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from backend.core.db import connect
plt.style.use('seaborn-v0_8-whitegrid')
"""
BOOKS={
"01_data_quality_and_eda.ipynb":[
("md","# 01 — Financial ledger validation and EDA\nRevenueGuard AI | Entirely synthetic e-commerce data. Amount columns ending in _paise represent integer paise; divide by 100 for INR. The ground-truth dataset is for offline evaluation only."),
("code",SETUP),
("md","## 1. Inspect the six normalized data sources\nTransactions are the parent. Payment events are one-to-many; other ledgers are one-to-one."),
("code","""from scripts.generate_data import FIELDS
from backend.services.ingestion import read_batch
frames = {name: pd.read_csv(ROOT/'data/raw'/f'{name}.csv') for name in FIELDS}
quality = pd.DataFrame([{'table': k, 'rows': len(df), 'columns': len(df.columns), 'null_cells': int(df.isna().sum().sum()), 'duplicate_primary_keys': int(df.iloc[:,0].duplicated().sum()), 'orphan_rows': int((~df.transaction_id.isin(frames['transactions'].transaction_id)).sum())} for k,df in frames.items()])
print(quality.to_string(index=False))
quality.to_csv(ROOT/'data/reference/data_quality.csv',index=False)"""),
("code","""digest, validated = read_batch(ROOT/'data/raw')
print('Batch validation passed:', digest[:20])
print('Transaction rows:', len(validated['transactions']))
del validated"""),
("md","## 2. Orders by channel and category"),
("code","""tx=frames['transactions'].copy()
tx['gross_inr']=tx.gross_paise/100
print(tx.gross_inr.describe().round(2).to_string())
fig,axes=plt.subplots(1,2,figsize=(11,4))
tx.groupby('channel').size().sort_values().plot.barh(ax=axes[0],color='#167d74',title='Order volume by channel')
(tx.groupby('category').gross_inr.sum()/1e6).sort_values().plot.barh(ax=axes[1],color='#32698a',title='Gross order value by category')
axes[1].set_xlabel('INR millions')
plt.tight_layout(); plt.show()"""),
("md","## 3. Monthly gross order value"),
("code","""tx['month']=pd.to_datetime(tx.ordered_at,utc=True).dt.strftime('%Y-%m')
monthly=tx.groupby('month').gross_inr.sum()/1e6
fig,ax=plt.subplots(figsize=(10,4)); monthly.plot(ax=ax,marker='o',color='#167d74'); ax.set_title('Monthly gross order value (INR millions)'); ax.set_ylabel('INR millions'); plt.xticks(rotation=45); plt.tight_layout();plt.show()"""),
("md","## Conclusion\nStructural defects are rejected rather than silently repaired. Intentional business discrepancies remain in the ledgers for later reconciliation.")
],
"02_sql_reconciliation_and_financial_analysis.ipynb":[
("md","# 02 — SQL financial reconciliation\nRun bootstrap first. All results below use historical H- orders; the separate demo batch is excluded."),
("code",SETUP),
("md","## 1. Create a reconciled, single-row-per-order data frame using SQL\nThe payment ledger is aggregated before the joins to prevent double counting."),
("code","""from ml.features import RULES
with connect() as db:
    reconciled=pd.DataFrame(db.rows("SELECT * FROM reconciliation WHERE transaction_id LIKE 'H-%'"))
print('Reconciled rows:',len(reconciled))
print(reconciled[['transaction_id','gross_paise','invoice_paise','captured_paise','disbursed_paise']].head().to_string(index=False))
assert reconciled.transaction_id.is_unique"""),
("md","## 2. Measure the five non-overlapping injected patterns"),
("code","""for col in RULES: reconciled[col]=pd.to_numeric(reconciled[col])
summary=pd.DataFrame([{'pattern':name,'cases':int((reconciled[col]>0).sum()),'estimated_loss_inr':float(reconciled[col].sum()/100)} for col,name in RULES.items()]).sort_values('estimated_loss_inr',ascending=False)
print(summary.to_string(index=False,formatters={'estimated_loss_inr':lambda x:f'{x:,.2f}'}))
print('Total potential leakage: INR',f'{summary.estimated_loss_inr.sum():,.2f}')
fig,ax=plt.subplots(figsize=(9,4));ax.barh(summary.pattern[::-1],summary.estimated_loss_inr[::-1]/1e6,color='#167d74');ax.set_xlabel('INR millions');ax.set_title('Potential leakage by reconciliation pattern');plt.tight_layout();plt.show()"""),
("md","## 3. Verify detection against injected test ground truth\nLabels and amounts are never used in production reconciliation."),
("code","""truth=pd.read_csv(ROOT/'data/reference/ground_truth.csv',keep_default_na=False)
ev=reconciled[['transaction_id',*RULES]].merge(truth,on='transaction_id',validate='one_to_one')
ev['rule_loss']=ev[list(RULES)].sum(axis=1)
ev['rule_type']=np.select([ev[k]>0 for k in RULES],list(RULES.values()),default='None')
print('Type matches:',int((ev.rule_type==ev.injected_type).sum()),'/',len(ev))
print('Amount matches:',int((ev.rule_loss==ev.injected_loss_paise).sum()),'/',len(ev))
print(pd.crosstab(ev.injected_type,ev.rule_type).to_string())"""),
("md","## 4. Regional exposure and workflow\nAmounts are estimates until confirmed by a reviewer."),
("code","""reconciled['loss_inr']=reconciled[list(RULES)].sum(axis=1)/100
reg=reconciled.groupby('region').agg(orders=('transaction_id','size'),loss_inr=('loss_inr','sum')).sort_values('loss_inr',ascending=False)
print(reg.round(2).to_string())
with connect() as db:
    print(pd.DataFrame(db.rows("SELECT status,COUNT(*) AS cases FROM cases WHERE transaction_id LIKE 'H-%' GROUP BY status")).to_string(index=False))"""),
("md","## Conclusion\nThe project measures financial discrepancies using auditable ledger rules. No recovery is claimed until a human records confirmation and recovery.")
],
"03_ml_evaluation_and_explainability.ipynb":[
("md","# 03 — Model evaluation and explainability\nTrain with python -m ml.training.train. The validated baseline uses a scikit-learn gradient-boosting classifier and Isolation Forest. XGBoost and Tree SHAP are optional upgrades."),
("code",SETUP),
("md","## 1. Inspect the chronological holdout metrics"),
("code","""import json
metrics=json.loads((ROOT/'ml/saved_models/metrics.json').read_text())
print('Model:',metrics['model'])
print('Train rows:',metrics['train_rows'],'Holdout rows:',metrics['test_rows'])
print('Train ends:',metrics['train_end'],'Holdout begins:',metrics['test_start'])
print('ROC-AUC:',round(metrics['roc_auc'],5),'Average precision:',round(metrics['average_precision'],5))
print(pd.DataFrame({name:metrics[name]['1'] for name in ['classifier','isolation_forest','rules']}).round(4).to_string())"""),
("code","""cm=np.array(metrics['classifier_confusion_matrix'])
fig,ax=plt.subplots(figsize=(5,4)); im=ax.imshow(cm,cmap='Blues'); ax.set_xticks([0,1],['Normal','Leakage']);ax.set_yticks([0,1],['Normal','Leakage']);ax.set_xlabel('Predicted');ax.set_ylabel('Actual');ax.set_title('Chronological holdout confusion matrix')
for i in range(2):
    for j in range(2):ax.text(j,i,f'{cm[i,j]:,}',ha='center',va='center',color='white' if cm[i,j]>cm.max()/2 else '#10283a')
plt.tight_layout();plt.show()"""),
("md","## 2. Global model influence (permutation importance, not SHAP)"),
("code","""imp=pd.Series(metrics['permutation_importance']).sort_values()
fig,ax=plt.subplots(figsize=(9,5));imp.plot.barh(ax=ax,color='#167d74');ax.set_xlabel('Mean change in average precision');ax.set_title('Permutation importance on holdout sample');plt.tight_layout();plt.show()"""),
("md","## 3. Local explanation using a quantified case\nIf SHAP was not installed, the code truthfully reports that it is unavailable."),
("code","""from ml.explainability.explain import explain_row
with connect() as db:
    example=db.row("SELECT r.* FROM reconciliation r JOIN cases c ON r.transaction_id=c.transaction_id WHERE c.transaction_id LIKE 'H-%' ORDER BY c.detected_paise DESC LIMIT 1")
if example:
    print('Transaction:',example['transaction_id'])
    print(explain_row(example))
else: print('No case exists; execute bootstrap.')"""),
("md","## Limitations\nThe truthful labels were injected using known rule residuals. High holdout metrics are expected and cannot establish real-world performance. Isolation Forest identifies unusual transactions, not necessarily leakage. Model-only alerts are not booked as potential loss. PSI drift monitoring requests review; it does not automatically promote a replacement model.")
]}
def build(execute=False):
    for filename,cells in BOOKS.items():
        nb={"cells":[],"metadata":{"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},"language_info":{"name":"python","version":"3.x"}},"nbformat":4,"nbformat_minor":5}
        ns={}; count=0
        for i,(kind,source) in enumerate(cells):
            cell={"cell_type":"markdown" if kind=="md" else "code","id":f"cell-{i:02}","metadata":{},"source":source.splitlines(keepends=True)}
            if kind=="code":
                cell.update(execution_count=None,outputs=[])
                if execute:
                    import matplotlib
                    matplotlib.use("Agg")
                    import matplotlib.pyplot as plt
                    images=[]
                    original_show=plt.show
                    def show(*args,**kwargs):
                        for n in plt.get_fignums():
                            buf=io.BytesIO();plt.figure(n).savefig(buf,format="png",dpi=120,bbox_inches="tight")
                            images.append(base64.b64encode(buf.getvalue()).decode());plt.close(n)
                    plt.show=show
                    stream=io.StringIO()
                    try:
                        with contextlib.redirect_stdout(stream):exec(compile(source,filename,"exec"),ns)
                    finally:plt.show=original_show
                    count+=1;cell["execution_count"]=count
                    if stream.getvalue():cell["outputs"].append({"output_type":"stream","name":"stdout","text":stream.getvalue().splitlines(keepends=True)})
                    for img in images:cell["outputs"].append({"output_type":"display_data","data":{"image/png":img,"text/plain":["<Matplotlib figure>"]},"metadata":{}})
            nb["cells"].append(cell)
        (ROOT/"notebooks"/filename).write_text(json.dumps(nb,indent=1),encoding="utf-8")
        print("Created",filename)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--execute",action="store_true");build(p.parse_args().execute)
