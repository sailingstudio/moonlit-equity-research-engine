"""Synthetic, offline regression tests. No vendor data or private watchlists."""
from copy import deepcopy
from html import escape
import pytest
from src.business_model import (
    business_model_context,live_reference,latest_primary_filing,peer_members,BLK_CIK,GFS_CIK,VERSION
)
from src.relative_evidence import reference_for
from src.valuation_reference import group_for,compare_valuation
from server import business_model_service,relative_service,valuation_service

DAY="2026-12-24"
A="0000000001-26-000001"
B="0000000001-26-000002"

def snapshot(t="BLK", industry="Asset Management", **kw):
    p={"ticker":t,"industry":industry,"sector":"Financial Services","fetched_at":"2026-12-25T01:00:00Z",
       "quote_currency":"USD","instrument_scope":"full_equity",
       "data_spine":{"market_status":"current","completed_market_date":DAY,"expected_completed_date":DAY,"history_integrity":{"status":"verified"}},
       "financial_health":{"financial_currency":"USD"},"valuation_target":{"ticker":t,"status":"available","quote_session":DAY,
            "financial_currency":"USD","trailing_eps":10.,"forward_eps":12.}}
    return {**p,**kw}

def row(start,end,value, *, filed="2026-11-04",form="10-Q",accn=A):
    d={"end":end,"filed":filed,"form":form,"accn":accn,"val":value}
    if start:d["start"]=start
    return d

def data(cik,ns,rs):
    return {"cik":str(cik).zfill(10),"facts":{ns:{tag:{"units":{unit:vals}} for tag,unit,vals in rs}}}

def gaap(cik=BLK_CIK):
    q=lambda val,rowyear=2026:row(f"{rowyear}-07-01",f"{rowyear}-09-30",val)
    t="RevenueFromContractWithCustomerExcludingAssessedTax" if cik==BLK_CIK else "Revenues"
    return data(cik,"us-gaap",[(t,"USD",[q(120),q(100,2025)]), ("OperatingIncomeLoss","USD",[q(36),q(25,2025)]),
                                ("EarningsPerShareDiluted","USD/shares",[q(7),q(5,2025)])])

def ifrs():
    def yr(val,year=2025,start=True,**kw):return row(f"{year}-01-01" if start else None,f"{year}-12-31",val,filed="2026-02-27",form="20-F",**kw)
    return data(GFS_CIK,"ifrs-full",[("Revenue","USD",[yr(110),yr(100,2024)]),("ProfitLossFromOperatingActivities","USD",[yr(22)]),
        ("CashFlowsFromUsedInOperatingActivities","USD",[yr(30)]),("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities","USD",[yr(10)]),
        ("Assets","USD",[yr(200,start=False)]),("Liabilities","USD",[yr(60,start=False)]),
        ("DilutedEarningsLossPerShare","USD/shares",[yr(1.59)])])

def filing(*,end="2026-09-30",form="10-Q",filed="2026-11-04",accn=A):
    return {"cik":BLK_CIK,"period_end":end,"filing_date":filed,"accession":accn,"form":form,
            "source":f"https://www.sec.gov/Archives/edgar/data/{BLK_CIK}/{accn.replace('-','')}/blk-report.htm"}

def doc(*,mid="September 30, 2026", form="10-Q", cik="0002012383", unit="(in millions)",bad_sum=False, duplicate=False):
    fields=f'<span name="dei:EntityCentralIndexKey">{cik}</span><span name="dei:DocumentType">{form}</span><span name="dei:DocumentPeriodEndDate">{mid}</span>'
    def tr(cells):return "<tr>"+"".join(f"<td>{escape(str(c))}</td>" for c in cells)+"</tr>"
    table_rows=[['AUM and Net Inflows (Outflows) by Product Type'],['AUM','Net inflows (outflows)'],
        ['September 30,','June 30,','December 31,','September 30,','Three Months EndedSeptember 30,','Nine Months EndedSeptember 30,','Twelve Months EndedSeptember 30,'],
        [unit,'2026','2026','2025','2025','2026','2026','2026'],
        ['Long-term',900,880,800,700,25,100,150],['Cash management',100,120,100,100,'(5',')','(3',')','(10',')'],
        ['Total','$',1001 if bad_sum else 1000,'$',1000,'$',900,'$',800,'$',20,'$',97,'$',140],
        # An independently titled subsequent table sometimes lives inside the
        # same HTML element, and must not create ambiguous duplicate Total rows.
        ['AUM and Net Inflows (Outflows) by Client Type and Product Type'],['Total',200,200,200,200,0,0,0]]
    html="<html><body>"+fields+"<table>"+"".join(tr(r) for r in table_rows)+"</table>"
    if duplicate:html+="<table>"+"".join(tr(r) for r in table_rows)+"</table>"
    return (html+"</body></html>").encode()

def metrics(result):return {r["id"]:r for r in result["metrics"]}


def test_live_finer_homebuilding_proxy_without_altering_frozen_map():
    p=snapshot("LEN","Residential Construction",sector="Consumer Cyclical")
    assert reference_for(p)=="XLY"
    d=live_reference(p)
    assert d["proxy"]=="ITB" and d["alternative"]=="XHB"
    assert "LEN" not in d["peers"] and "DHI" in d["peers"] and "NKE" not in d["peers"]
    assert group_for("LEN","Residential Construction") is None
    assert group_for("LEN","Residential Construction",business_aware=True)=="homebuilding"
    assert "LEN" not in live_reference(snapshot("LEN-B","Residential Construction"))["peers"]
    assert peer_members(("LEN","LEN.B","PHM","PHM"),"LEN-B")==("PHM",)


def test_asset_peers_and_valuation_peer_coverage_remain_explicit():
    d=live_reference(snapshot());assert d["proxy"]=="XLF" and "Broad" in d["proxy_scope"]
    assert "TROW" in d["peers"] and "AXP" not in d["peers"]
    def q(t,pe=10):return {"ticker":t,"status":"available","quote_currency":"USD","quote_session":DAY,"trailing":pe,"forward":pe}
    peers={t:q(t) for t in d["peers"]}
    r=compare_valuation(q("BLK"),peers,"asset_management",business_aware=True)
    assert r["status"]=="complete" and r["group"]["expected"]==len(d["peers"])
    assert r["comparisons"]["trailing"]["peer_median"]==10
    peers={k:peers[k] for k in tuple(peers)[:3]}
    assert compare_valuation(q("BLK"),peers,"asset_management",business_aware=True)["status"]=="unavailable"
    assert compare_valuation(q("BLK"),peers,"asset_management")["comparisons"]=={}


def test_ifrs_fiscal_year_metrics_and_horizon_separation():
    p=snapshot("GFS","Semiconductors",sector="Technology")
    x=business_model_context(p,ifrs()); m=metrics(x)
    assert x["version"]==VERSION and x["coverage"]=={"available":6,"required":8}
    assert m["annual_revenue_growth"]["value"]==pytest.approx(.10)
    assert m["annual_operating_margin"]["value"]==pytest.approx(.20)
    assert m["annual_ppe_cash_flow_margin"]["value"]==pytest.approx(20/110)
    assert m["annual_liabilities_assets"]["value"]==pytest.approx(.30)
    assert m["annual_statutory_eps"]["value"]==1.59
    assert m["annual_statutory_eps"]["period_end"]=="2025-12-31"
    assert m["eps_bridge_approx"]["value"] is None and x["accounting_basis"]["comparison_status"]=="not_reconciled"
    assert all(r["filed"]<DAY for m in x["metrics"] for r in m["receipts"])


def test_ifrs_duplicate_conflicting_latest_anchor_does_not_fall_back():
    d=ifrs(); rr=d["facts"]["ifrs-full"]["Revenue"]["units"]["USD"]
    rr.append({**rr[0],"val":222})
    x=business_model_context(snapshot("GFS","Semiconductors"),d)
    assert x["status"]=="unavailable"
    assert all(r["value"] is None for r in x["metrics"])


def test_ifrs_future_same_day_malformed_wrong_currency_or_unit_are_excluded():
    p=snapshot("GFS","Semiconductors");d=ifrs()
    unit=d["facts"]["ifrs-full"]["Revenue"]["units"]
    unit["USD"].append(row("2026-01-01","2026-09-30",9999,filed=DAY,form="20-F"))
    assert metrics(business_model_context(p,d))["annual_revenue"]["value"]==110
    # Unverified vendor units (and numeric strings/bools) are never coerced.
    del unit["USD"];unit["EUR"]=[row("2025-01-01","2025-12-31",False,form="20-F")]
    assert business_model_context(p,d)["status"]=="unavailable"
    assert business_model_context(p,{"cik":BLK_CIK, "facts":{}})["status"]=="unavailable"
    p["valuation_target"]["financial_currency"]="EUR"
    assert business_model_context(p,ifrs())["status"]=="unavailable"


def test_gaap_and_independent_asset_kpis_with_strict_arithmetic():
    r=business_model_context(snapshot(),gaap(),filing=filing(),document=doc())
    x=metrics(r)
    assert r["status"]=="partial" and r["coverage"]=={"available":11,"required":12}
    assert x["reported_operating_margin"]["value"]==pytest.approx(.30)
    assert x["reported_operating_margin_change"]["value"]==pytest.approx(.05)
    assert x["reported_diluted_eps"]["value"]==7
    assert x["aum"]["value"]==1e9
    assert x["net_flows_quarter"]["value"]==20e6
    assert x["net_flows_quarter_rate"]["value"]==pytest.approx(.02)
    assert x["aum_growth_12m"]["value"]==pytest.approx(.25)
    assert x["net_flows_12m_rate"]["value"]==pytest.approx(.175)
    assert x["organic_base_fee_growth"]["value"] is None
    assert x["aum"]["table_inputs"]["previous"]==1e9
    assert x["aum"]["source"].startswith("https://www.sec.gov/Archives/")


@pytest.mark.parametrize("d", [doc(mid="June 30, 2026"),doc(cik="0000000000"),doc(unit="(in thousands)"), doc(bad_sum=True).replace(b'1001',b'2000'),doc(duplicate=True),b"broken"])
def test_bad_issuer_html_withheld_independently_of_gaap(d):
    x=business_model_context(snapshot(),gaap(),filing=filing(),document=d)
    assert x["coverage"]["available"]==5
    assert metrics(x)["aum"]["value"] is None
    assert metrics(x)["reported_revenue"]["value"]==120


@pytest.mark.parametrize("f", [filing(filed=DAY),filing(accn=B),{**filing(),"source":"https://malicious.test"},filing(end="2026-06-30")])
def test_filing_time_or_source_or_generation_mismatch(f):
    x=business_model_context(snapshot(),gaap(),filing=f,document=doc())
    assert metrics(x)["aum"]["value"] is None


def test_no_relabeling_ytd_or_homebuilding_segment_data():
    p=snapshot("LEN","Residential Construction",sector="Consumer Cyclical")
    d=gaap(920760); arr=d["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    arr.append(row("2026-01-01","2026-09-30",300))
    x=business_model_context(p,d)
    assert metrics(x)["reported_revenue"]["value"]==120
    assert metrics(x)["home_sales_margin"]["value"] is None
    arr.append(row("2026-01-01","2026-10-31",500,filed="2026-11-30"))
    assert metrics(business_model_context(p,d))["reported_revenue"]["value"] is None


def test_issuer_registry_and_stale_scope_fail_closed():
    p=snapshot("TROW","Asset Management")
    x=business_model_context(p,gaap(),filing=filing(),document=doc());assert x["status"]=="unavailable"
    p=snapshot("TSM","Semiconductors");assert business_model_context(p,ifrs())["status"]=="not_applicable"
    p=snapshot();p["data_spine"]["market_status"]="stale"
    assert business_model_context(p,gaap())["metrics"]==[]
    p=snapshot();p["valuation_target"]["quote_session"]="2026-12-23"
    assert business_model_context(p,gaap())["accounting_basis"]["provider_trailing_eps"] is None


def test_latest_filing_selection_does_not_consume_future_data_and_rejects_bad_paths():
    def submissions(docs):
        fields=("form","reportDate","filingDate","accessionNumber","primaryDocument")
        return {"cik":"0002012383","filings":{"recent":{k:[r[i] for r in docs] for i,k in enumerate(fields)}}}
    base=("10-Q","2026-09-30","2026-11-04",A,"blk-20260930.htm")
    future=("10-K","2026-12-31","2027-02-22",B,"blk-20261231.htm")
    d=submissions([future,base]);s=latest_primary_filing(d,cik=BLK_CIK,cutoff=DAY)
    assert s["accession"]==A and s["period_end"]=="2026-09-30"
    assert latest_primary_filing(submissions([(*base[:-1],"../../evil.htm")]),cik=BLK_CIK,cutoff=DAY) is None
    assert latest_primary_filing(submissions([base,base]),cik=BLK_CIK,cutoff=DAY) is None
    # Amendments are not silently replaced by the original filing's table.
    amended=("10-Q/A","2026-09-30","2026-11-08",B,"amendment.htm")
    assert latest_primary_filing(submissions([base,amended]),cik=BLK_CIK,cutoff=DAY)["form"]=="10-Q/A"


def test_live_service_does_not_fetch_unsupported_or_stale(monkeypatch):
    def no(*a,**k):raise AssertionError("Unexpected source request")
    monkeypatch.setattr(business_model_service,"companyfacts",no)
    monkeypatch.setattr(business_model_service,"submissions",no)
    monkeypatch.setattr(business_model_service,"current_stock_evidence",lambda *a:True)
    r=business_model_service.business_model_for_snapshot("TROW",snapshot("TROW","Asset Management"))
    assert r["status"]=="unavailable" and r["model"]=="asset_management"
    monkeypatch.setattr(business_model_service,"current_stock_evidence",lambda *a:False)
    assert business_model_service.business_model_for_snapshot("BLK",snapshot())["status"]=="unavailable"


def test_live_service_joins_exact_anchor(monkeypatch):
    monkeypatch.setattr(business_model_service,"current_stock_evidence",lambda *a:True)
    monkeypatch.setattr(business_model_service,"companyfacts",lambda t:gaap())
    monkeypatch.setattr(business_model_service,"submissions",lambda c:{})
    monkeypatch.setattr(business_model_service,"latest_primary_filing",lambda *a,**k:filing())
    monkeypatch.setattr(business_model_service,"primary_filing_html",lambda u:(doc(),"2026-12-25T01:00:00Z"))
    result=business_model_service.business_model_for_snapshot("BLK",snapshot())
    assert result["coverage"]["available"]==11
    assert result["as_of"]==DAY and result["ticker"]=="BLK"
