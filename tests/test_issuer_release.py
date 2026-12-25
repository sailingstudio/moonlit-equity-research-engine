"""Issuer furnished-release adapters: exact periods, rows, units, links."""
from html import escape
import pytest
from src.issuer_release import latest_results_release,release_exhibit_url,release_metrics,LEN,BLK
from src.business_model import business_model_context
from test_business_model import snapshot,gaap,doc,filing,metrics,DAY
ACC="0001628280-26-079770"
BASE="https://www.sec.gov/Archives/edgar/data/920760/000162828026079770/"
F={"cik":LEN,"report_date":"2026-12-16","filing_date":"2026-12-16","form":"8-K","accession":ACC,"source":BASE+"len-20261216.htm"}
E=BASE+"ex991-20261130x8kq4.htm"
BF={"cik":BLK,"report_date":"2026-10-14","filing_date":"2026-10-14","form":"8-K","accession":"0001193125-26-420979","source":"https://www.sec.gov/Archives/edgar/data/2012383/000119312526420979/blk-20261014.htm"}
BE="https://www.sec.gov/Archives/edgar/data/2012383/000119312526420979/blk-ex99_1.htm"

def cover(*,cik=LEN,link=None):
    if cik==LEN:d="December 16, 2026";label="Press Release issued by Lennar Corporation on "+d;link=link or "ex991-20261130x8kq4.htm"
    else:d="October 14, 2026";label="Earnings release dated "+d+" issued by the Company";link=link or "blk-ex99_1.htm"
    return f'<html><body><span name="dei:EntityCentralIndexKey">{cik:010d}</span><span name="dei:DocumentType">8-K</span><span name="dei:DocumentPeriodEndDate">{d}</span><a href="{link}">{label}</a></body></html>'.encode()
def table(rows,caption=""):
    def tr(cells):return "<tr>"+"".join(f"<td>{escape(str(x))}</td>" for x in cells)+"</tr>"
    return "<div>"+caption+"</div><div><table>"+"".join(tr(c) for c in rows)+"</table></div>"
def len_release(*,wrong_period=False,wrong_units=False,bad_orders=False,bad_debt=False,duplicate=False):
    txt='<html><body><p>Miami, December 16, 2026 -- Lennar Corporation (NYSE: LEN and LEN.B) today reported results for its fourth quarter and fiscal year ended '+('August 31, 2026' if wrong_period else 'November 30, 2026')+'.</p>'
    head=[["Three Months Ended","Years Ended"],["November 30,","November 30,"],["2026","2025","2026","2025"]]
    seg=table(head+[["Homebuilding revenues:"],["Sales of homes",100,200,300,400],["Homebuilding costs and expenses:"],["Costs of homes sold",80,160,250,300]],"(In millions)" if wrong_units else "(In thousands)")
    txt+=seg+seg if duplicate else seg
    txt+=table(head+[["Revenues:"],["Net earnings attributable to Lennar",1,2,3,4],["Basic and diluted earnings per share",0.06,1.93,3.44,7.98]],"(In thousands, except per share amounts)")
    txt+=table([["At November 30,","For the Three Months Ended November 30,"],["2026","2025"]*4,["New Orders:","Active Communities","Homes","Dollar Value","Average Sales Price"],
                ["East",1,1,6,10,5,5,5,5],["West",1,1,4,10,5,5,5,5],
                ["Total",2,2,100 if bad_orders else 10,20,10,10,5,5]])
    txt+=table([["November 30,"],["2026","2025"],["Homebuilding debt",20,10],["Stockholders' equity",80,90],
                ["Total capital",200 if bad_debt else 100,100],["Homebuilding debt to total capital","20","%","10","%"]],"(Dollars in thousands)")
    return (txt+"</body></html>").encode()

def blk_release(*,growth=11,period="September 30, 2026",ambiguous=False):
    return ('<html><body><p>New York, October 14, 2026 – BlackRock, Inc. (NYSE: BLK) today reported financial results for the three and nine months ended '+period+'.</p>'+
            f'<p>$123 billion of net inflows and {growth}% annualized organic base fee growth in the quarter reflect broad-based strength</p>'+
            ('<p>12% annualized organic base fee growth in the quarter</p>' if ambiguous else '')+
            '<p>10% organic base fee growth</p></body></html>').encode()

def release(p=None,e=None,f=None,u=None,cutoff=DAY):
    return release_metrics(p or cover(),e or len_release(),f or F,exhibit_url=u or E,cutoff=cutoff)

def test_len_release_exact_current_quarter_not_previous_or_annual():
    r=release();m=r["metrics"]
    assert r["period_end"]=="2026-11-30" and len(m)==4
    assert m["home_sales_margin"]["value"]==pytest.approx(.2)
    assert m["new_orders_growth"]["value"]==pytest.approx(-.5)
    assert m["homebuilding_debt_to_capital"]["value"]==pytest.approx(.2)
    assert m["release_quarter_eps"]["value"]==.06
    assert m["homebuilding_debt_to_capital"]["period_start"] is None
    assert m["release_quarter_eps"]["period_start"]=="2026-09-01"
    assert m["home_sales_margin"]["filing_date"]=="2026-12-16"
    assert "furnished" in m["release_quarter_eps"]["basis"]

def test_invalid_period_unit_arithmetic_duplicates_or_external_link():
    assert not release(e=len_release(wrong_period=True))["metrics"]
    assert "home_sales_margin" not in release(e=len_release(wrong_units=True))["metrics"]
    assert "new_orders_growth" not in release(e=len_release(bad_orders=True))["metrics"]
    assert "homebuilding_debt_to_capital" not in release(e=len_release(bad_debt=True))["metrics"]
    assert "home_sales_margin" not in release(e=len_release(duplicate=True))["metrics"]
    assert not release(p=cover(link="https://bad.example/ex991-20261130x8kq4.htm"))["metrics"]
    assert not release(cutoff="2026-12-16")["metrics"]

def test_len_furnished_metrics_append_without_replacing_formal_period():
    p=snapshot("LEN","Residential Construction")
    b=business_model_context(p,gaap(LEN),release_documents={"primary":cover(),"exhibit":len_release(),"filing":F,"exhibit_url":E})
    m=metrics(b)
    assert m["reported_diluted_eps"]["value"]==7 and m["reported_diluted_eps"]["period_end"]=="2026-09-30"
    assert m["release_quarter_eps"]["value"]==.06 and m["release_quarter_eps"]["period_end"]=="2026-11-30"
    assert m["release_quarter_eps"]["source_kind"]=="furnished_earnings_release"
    assert m["release_quarter_eps"]["cover_source"]==F["source"]

def test_blk_organic_base_fee_only_exact_annualized_quarter_phrase():
    p=cover(cik=BLK)
    r=release(p=p,e=blk_release(),f=BF,u=BE)
    assert r["metrics"]["organic_base_fee_growth"]["value"]==.11
    assert r["metrics"]["organic_base_fee_growth"]["period_end"]=="2026-09-30"
    assert not release(p=p,e=blk_release(ambiguous=True),f=BF,u=BE)["metrics"]
    assert not release(p=p,e=blk_release(period="September 29, 2026"),f=BF,u=BE)["metrics"]
    b=business_model_context(snapshot(),gaap(),document=doc(),filing=filing(),
        release_documents={"primary":p,"exhibit":blk_release(),"filing":BF,"exhibit_url":BE})
    assert b["coverage"]=={"available":12,"required":12}
    assert metrics(b)["organic_base_fee_growth"]["value"]==.11

def test_latest_item_202_only_and_filing_cutoff():
    rows=[("8-K","2026-12-16","2026-12-16",ACC,"len-20261216.htm","2.02,9.01"),
          ("8-K","2026-12-20","2026-12-20","0001628280-26-080000","other.htm","7.01,9.01"),
          ("8-K","2027-01-15","2027-01-15","0001628280-27-000003","future.htm","2.02,9.01")]
    cols=("form","reportDate","filingDate","accessionNumber","primaryDocument","items")
    s={"cik":LEN,"filings":{"recent":{k:[r[i] for r in rows] for i,k in enumerate(cols)}}}
    assert latest_results_release(s,cik=LEN,cutoff=DAY)["source"]==F["source"]
    assert latest_results_release(s,cik=LEN,cutoff="2026-12-16") is None
