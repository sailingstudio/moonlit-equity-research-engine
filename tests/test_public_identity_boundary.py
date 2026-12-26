"""Public-source identity verifies public methods, never private data artifacts."""
from copy import deepcopy
from pathlib import Path
import pytest
from moonlit_sdk import load_demo, verify_source
from moonlit_sdk.passport import build_passport, VerificationError
from moonlit_sdk.engine_sources import PUBLIC_ENGINE_FILES, PUBLIC_ENGINE_FILES_V1, PRIVATE_REFERENCE_FILES
from src.risk_intelligence import historical_reference

ROOT=Path(__file__).resolve().parents[1]

def _change_engine(bundle, engine):
    return {**bundle,"passport":build_passport(bundle["evidence"],bundle["evidence"],bundle["briefs"],bundle["factor_registry"],engine=engine,data_mode="synthetic_demo")}

def test_public_source_complete_and_private_reference_absent():
    demo=load_demo("entry")
    engine=demo["passport"]["manifest"]["engine"]
    assert set(engine["source_sha256"]) == set(PUBLIC_ENGINE_FILES)
    assert engine["historical_cohort_distribution"] == "not_included"
    result=verify_source(demo,ROOT)
    assert result["status"]=="selected_source_matches"
    assert result["historical_cohort_distribution"]=="not_included"
    assert all(not (ROOT/name).exists() for name in PRIVATE_REFERENCE_FILES)
    assert historical_reference(as_of="2026-12-24")["status"]=="unavailable"

def test_public_source_cannot_be_mislabeled_as_old_private_identity():
    demo=load_demo("entry")
    engine=deepcopy(demo["passport"]["manifest"]["engine"])
    engine.pop("source_identity_version")
    engine.pop("historical_cohort_distribution")
    # V2 includes additional paths not in a legacy private identity, so reject
    # the mislabeled manifest rather than silently compare against v1.
    with pytest.raises(VerificationError):
        verify_source(_change_engine(demo,engine),ROOT)
    engine["source_sha256"]={k:v for k,v in engine["source_sha256"].items() if k in PUBLIC_ENGINE_FILES_V1}
    result=verify_source(_change_engine(demo,engine),ROOT)
    assert result["status"]=="selected_source_differs"
    assert set(PRIVATE_REFERENCE_FILES) <= set(result["missing"])

def test_private_data_injected_into_public_source_manifest_is_rejected():
    demo=load_demo("entry")
    engine=deepcopy(demo["passport"]["manifest"]["engine"])
    engine["source_sha256"][PRIVATE_REFERENCE_FILES[0]]="0"*64
    with pytest.raises(VerificationError):
        verify_source(_change_engine(demo,engine),ROOT)

def test_missing_public_source_never_matches():
    demo=load_demo("entry")
    engine=deepcopy(demo["passport"]["manifest"]["engine"])
    name=PUBLIC_ENGINE_FILES[0]
    engine["source_sha256"].pop(name)
    result=verify_source(_change_engine(demo,engine),ROOT)
    assert result["status"]=="selected_source_differs"
    assert name in result["missing"]
