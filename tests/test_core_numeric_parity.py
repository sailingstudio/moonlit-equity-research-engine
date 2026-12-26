"""Parity against the previous release's frozen, fictional synthetic cases.

Fixture reductions contain exact old core fields and source receipt hashes;
no current implementation was used to generate the expected data.
"""
import json
from pathlib import Path
import pytest
from scripts.build_moonlit_demo import demo_payload
from src.research_evidence import build_evidence
from test_terminology_compatibility import COPY_SUBSTITUTIONS, prior_projection

CASES=json.loads((Path(__file__).parent/"fixtures"/"prior-core-numeric.json").read_text())

def compare(a,b):
    if isinstance(a,float):
        assert a==pytest.approx(b,abs=1e-12,rel=1e-10)
    elif isinstance(a,dict):
        assert a.keys()==b.keys()
        for key in a:compare(a[key],b[key])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):compare(x,y)
    else:
        assert a==(COPY_SUBSTITUTIONS.get(b,b) if isinstance(b,str) else b)

@pytest.mark.parametrize("case",sorted(CASES))
def test_unchanged_core_and_withheld_evidence(case):
    actual=build_evidence(demo_payload(case))
    for k,v in CASES[case]["expected"].items():
        compare(prior_projection(actual[k]),v)
    assert "recovery_analogs" not in actual
    assert "earnings" not in actual["relative"]
