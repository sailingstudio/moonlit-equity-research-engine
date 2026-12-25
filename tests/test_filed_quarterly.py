from copy import deepcopy
import pytest
from src.filed_quarterly import filed_period

def facts():
    gaap={}
    def flow(tag,current,prior,annual):
        def item(start,end,filed,acc,form,val):return dict(start=start,end=end,filed=filed,accn=acc,form=form,val=val)
        gaap[tag]={"units":{"USD":[item("2026-01-01","2026-09-30","2026-10-20","0000000001-26-000001","10-Q",current),
                       item("2025-01-01","2025-09-30","2026-10-20","0000000001-26-000001","10-Q",prior),
                       item("2025-01-01","2025-12-31","2026-02-20","0000000001-26-000002","10-K",annual)]}}
    flow("RevenueFromContractWithCustomerExcludingAssessedTax",90,70,100)
    flow("OperatingIncomeLoss",18,14,20)
    flow("NetIncomeLoss",15,10,14)
    flow("NetCashProvidedByUsedInOperatingActivities",22,14,20)
    flow("PaymentsToAcquirePropertyPlantAndEquipment",8,6,10)
    for tag,val in (("Assets",200),("Liabilities",80)):
        gaap[tag]={"units":{"USD":[dict(end="2026-09-30",filed="2026-10-20",accn="0000000001-26-000001",form="10-Q",val=val)]}}
    return {"facts":{"us-gaap":gaap}}

def call(d,cutoff="2026-12-24",currency="USD",scope="operating_company"):
    return filed_period(d,currency=currency,scope=scope,cutoff=cutoff)

def test_exact_ttm_bridge_and_receipts():
    f=call(facts())
    assert f["status"]=="observed"
    assert f["period_end"]=="2026-09-30"
    assert f["metrics"]["operating_margin"]==pytest.approx(24/120)
    assert f["metrics"]["fcf_margin"]==pytest.approx((28-12)/120)
    assert f["metrics"]["liabilities_assets"]==.4
    assert f["metrics"]["cash_earnings_assets"]==pytest.approx((28-19)/200)
    assert f["metrics"]["revenue_change"]==pytest.approx(90/70-1)
    assert all(r["filed"]<f["as_of"] for group in f["receipts"].values() for r in group)
    assert call(facts(),"2026-10-20")["period_end"]=="2025-12-31"

def test_future_excluded_no_unsupported_currency():
    d=facts()
    assert call(d,currency="TWD")["status"]=="not_applicable"
    assert call(d,scope="financial")["status"]=="not_applicable"
    assert call(d,"2026-01-01")["status"]=="unavailable"
    f=call(d);g=deepcopy(d);g["facts"]["us-gaap"]["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"].append(dict(start="2026-01-01",end="2026-09-30",filed="2027-01-02",accn="0000000001-27-000001",form="10-Q/A",val=999))
    assert call(g)==f

def test_incomplete_bridge_never_substitute_facts():
    d=facts();rev=d["facts"]["us-gaap"]["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"]
    rev.pop(1);assert call(d)["status"]=="unbridged_quarter"
    d=facts();d["facts"]["us-gaap"]["OperatingIncomeLoss"]["units"]["USD"].pop(1)
    f=call(d);assert f["status"]=="partial" and f["metrics"]["operating_margin"] is None
