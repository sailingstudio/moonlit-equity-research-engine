"""Independent risk grade reconciliation, not a selection or forecast score.

VERSION retains the exact historical grade rubric namespace used by the
frozen risk cohort. The underlying arithmetic and thresholds are unchanged.
"""
from __future__ import annotations
from math import isfinite
from typing import Any
from src.entry_context import current_stock_evidence

VERSION="moonlit-independent-ratings-v2.1"

def _finite(x:Any)->bool:
    return isinstance(x,(float,int)) and not isinstance(x,bool) and isfinite(x)

def risk_grade_reconciliation(spine:dict|None,price:dict|None)->dict:
    result={"version":VERSION,"risk":{"grade":None}}
    price=price or {}
    if price.get("status")!="observed" or not current_stock_evidence(spine,price.get("as_of")):return result
    risk=price.get("price_risk") or {}
    loss=(risk.get("stock_drawdown") or {}).get("value");vol=risk.get("stock_downside_vol")
    if risk.get("sessions")==20 and _finite(loss) and -1<loss<=0 and _finite(vol) and vol>=0:
        loss=-loss;a=sum(loss>=x for x in (.05,.10,.20));b=sum(vol>=x for x in (.15,.30,.50));i=max(a,b)
        result["risk"]={"grade":f"R{i+1}","drawdown_band":a,"downside_vol_band":b}
    return result
