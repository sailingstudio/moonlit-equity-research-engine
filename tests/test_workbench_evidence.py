"""Price transport and compact store regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
import numpy as np
from server.research_service import _price_rows, research_evidence_row
from src.evidence_store import normalize_research_frame, save_research_evidence, load_latest_research_evidence, load_research_evidence_history
from src.model_identity import model_identity
from test_market_evidence import bars,make_payload

class WorkbenchTests(unittest.TestCase):
    def test_price_transport_missing_and_completed(self):
        dates=pd.bdate_range("2020-01-01",periods=30)
        f=pd.DataFrame({"Close":np.linspace(10,20,30),"Adj Close":np.linspace(8,16,30),
                        "Volume":100.0},index=dates);f.attrs["adjusted_close_source"]="provider"
        r=_price_rows(f,{"is_intraday_volume":True})
        self.assertIsNone(r[0]["adjusted_open"]);self.assertAlmostEqual(r[-1]["adjusted_close"],16.)
        self.assertFalse(r[-1]["completed"]);self.assertTrue(r[-2]["completed"])
        f.attrs["adjusted_close_source"]="close_fallback"
        self.assertIsNone(_price_rows(f)[-1]["adjusted_close"])
    def test_legacy_row_not_assigned_current_evidence(self):
        old=normalize_research_frame([{"Ticker":"TST","Starter":80,"Recovery":70}]).iloc[0]
        self.assertTrue(pd.isna(old.risk_grade))
        self.assertTrue(pd.isna(old.timing_state))
        self.assertNotIn("Starter",old)
        self.assertNotIn("Recovery",old)

def test_current_observation_remains_separate_in_store(bars,tmp_path):
    p=make_payload(bars)
    p.update(price=20.,quote_currency="EUR",model_identity=model_identity(period="5y",instrument_scope="full_equity"))
    row=research_evidence_row(p)
    assert row["Latest Price"]=="EUR 20.00"
    cur=p["second_gate_market"]["current"]
    assert row["risk_grade"]==cur["risk"]["grade"]
    assert row["timing_state"]==cur["lifecycle"]["timing_state"]
    assert row["return20"]==cur["return20"]
    assert save_research_evidence(tmp_path,normalize_research_frame([row]),retain_per_identity=90)
    latest=load_latest_research_evidence(tmp_path,["TEST"])
    assert latest.iloc[0]["return20"]==cur["return20"]
    assert load_research_evidence_history(tmp_path,"TEST")[0]["risk_grade"]==cur["risk"]["grade"]
    assert load_latest_research_evidence(tmp_path,[]).empty
