import numpy as np
import pandas as pd

RULES = {
 "duplicate_payment_paise":"Duplicate payment",
 "invoice_mismatch_paise":"Invoice mismatch",
 "excessive_discount_paise":"Excessive discount",
 "refund_discrepancy_paise":"Refund discrepancy",
 "margin_loss_paise":"Margin loss",
}
FEATURES=["log_gross","quantity","approved_discount_rate","applied_discount_rate",
          "invoice_gap_rate","disbursement_gap_rate","refund_gap_rate","cost_gap_rate",
          "duplicate_ref_count","capture_variance_rate","cost_rate"]

def features(rows):
    d=pd.DataFrame(rows).copy()
    numeric = [c for c in d.columns if c.endswith("_paise")] + ["quantity","disbursement_count","disbursement_refs"]
    for c in numeric: d[c]=pd.to_numeric(d[c]).astype(float)
    gross=d["gross_paise"].astype(float).clip(lower=1)
    return pd.DataFrame({
        "log_gross":np.log1p(gross/100),
        "quantity":d["quantity"].astype(float),
        "approved_discount_rate":d["approved_discount_paise"]/gross,
        "applied_discount_rate":d["applied_discount_paise"]/gross,
        "invoice_gap_rate":(d["expected_invoice_paise"]-d["invoice_paise"])/gross,
        "disbursement_gap_rate":(d["disbursed_paise"]-d["approved_disbursement_paise"])/gross,
        "refund_gap_rate":(d["paid_refund_paise"]-d["approved_refund_paise"])/gross,
        "cost_gap_rate":(d["actual_cost_paise"]-d["contract_cost_paise"])/gross,
        "duplicate_ref_count":d["disbursement_count"]-d["disbursement_refs"],
        "capture_variance_rate":d["capture_variance_paise"]/gross,
        "cost_rate":d["actual_cost_paise"]/gross,
    })[FEATURES].astype(float)
