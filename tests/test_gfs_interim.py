"""Issuer Inline XBRL adapters tested using synthetic document sets."""
from copy import deepcopy
import pytest
from src.gfs_interim import latest_gfs_interim,gfs_exhibit_url,gfs_interim_eps,CIK
from src.business_model import business_model_context
from test_business_model import snapshot,ifrs,metrics,DAY

ACC="0001709048-26-000261"
BASE="https://www.sec.gov/Archives/edgar/data/1709048/000170904826000261/"
PRIMARY=BASE+"gfs-20260930.htm";EXHIBIT=BASE+"gfs-20260930_d2.htm"
FILING={"cik":CIK,"period_end":"2026-09-30","filing_date":"2026-11-04","form":"6-K","accession":ACC,"source":PRIMARY}
NS='xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2025-03-27/ifrs-full" xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12"'
def primary(*,issuer="0001709048",link="gfs-20260930_d2.htm",unit="USD",segment=False):
    def context(k,a,b):
        seg="<xbrli:segment><x/></xbrli:segment>" if segment else ""
        return f'<xbrli:context id="{k}"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{issuer}</xbrli:identifier>{seg}</xbrli:entity><xbrli:period><xbrli:startDate>{a}</xbrli:startDate><xbrli:endDate>{b}</xbrli:endDate></xbrli:period></xbrli:context>'
    contexts=context("Q","2026-07-01","2026-09-30")+context("Y","2026-01-01","2026-09-30")+context("PY","2025-01-01","2025-09-30")
    return (f'<html {NS}><body><ix:nonNumeric name="dei:EntityCentralIndexKey">{issuer}</ix:nonNumeric><ix:nonNumeric name="dei:DocumentPeriodEndDate">9/30/2026</ix:nonNumeric><ix:nonNumeric name="dei:DocumentType">6-K</ix:nonNumeric>{contexts}<xbrli:unit id="U"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:{unit}</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit><a href="{link}">Exhibit 99.1</a></body></html>').encode()

def exhibit(*,dup=None):
    def fact(c,value,attrs=""):return f'<ix:nonFraction name="ifrs-full:DilutedEarningsLossPerShare" unitRef="U" contextRef="{c}" decimals="2" scale="0" {attrs}>{value}</ix:nonFraction>'
    body=fact("Q",".49", 'sign="-"').replace('>.49<','>0.49<')+fact("Y","—",'format="ixt:fixed-zero"')+fact("PY","1.23")
    if dup is not None:body+=fact("Y",dup)
    return f'<html {NS}><body>{body}</body></html>'.encode()
def parse(p=None,e=None,f=None,cutoff=DAY,url=EXHIBIT):
    return gfs_interim_eps(p if p is not None else primary(),e if e is not None else exhibit(),f or FILING,exhibit_url=url,cutoff=cutoff)

def test_interim_exact_signed_values_and_separate_approximation():
    r=parse();assert r["status"]=="observed"
    assert r["quarter"]["value"]==-.49
    assert r["current_ytd"]["value"]==0 and r["prior_ytd"]["value"]==1.23
    docs={"primary":primary(),"exhibit":exhibit(),"filing":FILING,"exhibit_url":EXHIBIT}
    b=business_model_context(snapshot("GFS","Semiconductors"),ifrs(),interim_documents=docs);m=metrics(b)
    assert b["status"]=="partial" and b["coverage"]=={"available":7,"required":8,"diagnostic":1}
    assert m["current_quarter_statutory_eps"]["status"]=="observed"
    assert m["eps_bridge_approx"]["value"]==pytest.approx(.36)
    assert m["eps_bridge_approx"]["status"]=="diagnostic" and m["eps_bridge_approx"]["diagnostic_only"]
    assert m["eps_bridge_approx"]["period_start"]=="2025-10-01"
    assert len(m["eps_bridge_approx"]["receipts"])==3
    assert b["accounting_basis"]["comparison_status"]=="not_reconciled"

def test_no_filing_same_day_or_unsafe_link_or_wrong_issuer():
    assert parse(cutoff="2026-11-04")["status"]=="unavailable"
    assert gfs_exhibit_url(primary(link="https://external.test/gfs-20260930_d2.htm"), FILING) is None
    assert parse(p=primary(issuer="0000000000"))["status"]=="unavailable"
    assert parse(url=None)["status"]=="unavailable"

def test_dimensions_currency_and_conflicting_duplicates_fail_closed():
    assert parse(p=primary(segment=True))["quarter"] is None
    assert parse(p=primary(unit="EUR"))["quarter"] is None
    assert parse(e=exhibit(dup="0"))["current_ytd"]["value"]==0
    assert parse(e=exhibit(dup="1"))["current_ytd"] is None
    assert parse(e=exhibit(dup="bad"))["current_ytd"] is None

def test_latest_interim_from_metadata_not_any_6k():
    docs=[("6-K","2026-09-30","2026-11-04",ACC,"gfs-20260930.htm"),
          ("6-K","2026-12-14","2026-12-14","0001709048-26-000275","acquisition.htm"),
          ("6-K","2027-03-31","2027-05-01","0001709048-27-000030","gfs-20270331.htm")]
    cols=("form","reportDate","filingDate","accessionNumber","primaryDocument")
    subs={"cik":CIK,"filings":{"recent":{k:[d[i] for d in docs] for i,k in enumerate(cols)}}}
    assert latest_gfs_interim(subs,DAY)["source"]==PRIMARY
    assert latest_gfs_interim(subs,"2026-11-04") is None
