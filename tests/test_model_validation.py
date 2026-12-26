"""Local synthetic validation receipt tests: no trained private data or downloads."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from scripts.demo_range_risk import fictional_bars
from scripts.train_range_risk import final_model, panel, summarize, walk_forward
from src.model_validation import MAX_BYTES, file_sha256, load_validation_report, make_validation_report, validate_report


@pytest.fixture(scope="module")
def frozen():
    bars = fictional_bars()
    data = panel(bars)
    folds = walk_forward(data, 2023)
    model = final_model(data, folds, bars.date.max())
    digest = hashlib.sha256(json.dumps(model, indent=2, allow_nan=False).encode()).hexdigest()
    report = make_validation_report(model=model, model_sha256=digest, dataset_sha256="a" * 64,
        data_start=str(bars.date.min().date()), data_end=str(bars.date.max().date()), first_test_year=2023,
        training_signal_start=None, folds=folds, scores=summarize(folds))
    return bars, model, folds, report


def _load(path, report, *, model_digest=None, training_end=None, as_of="2027-01-01"):
    path.write_text(json.dumps(report))
    return load_validation_report(path, model_digest or report["model_sha256"], training_end=training_end or report["model_training_end"], as_of=as_of)


def test_training_report_round_trip_and_exact_binding(tmp_path, frozen):
    bars, model, folds, report = frozen
    report_path = tmp_path / "report.json"
    loaded = _load(report_path, report)
    assert loaded["status"] == "available" and loaded["report_sha256"] == file_sha256(report_path)
    assert loaded["model_sha256"] == report["model_sha256"] and loaded["dataset_sha256"] == report["dataset_sha256"]
    for cohort in report["cohorts"]:
        group = folds[folds["sample"] == cohort["sample"]]
        scores = summarize(group)
        assert cohort["stocks"] == group.ticker.nunique()
        assert cohort["rows"] == len(group) and cohort["dates"] == group.date.nunique()
        assert cohort["scores"] == [{k:v for k,v in x.items() if k not in ("sample", "rows", "dates")} for x in scores]
    assert set(x["sample"] for x in report["cohorts"]) == {"train", "check"}
    assert _load(report_path, report, model_digest="0" * 64)["status"] == "unavailable"
    assert _load(report_path, report, training_end="2026-01-01")["status"] == "unavailable"
    assert _load(report_path, report, as_of=report["model_training_end"])["status"] == "unavailable"
    assert load_validation_report(report_path, report["model_sha256"], training_end=model["trained_through"])["status"] == "unavailable"
    assert load_validation_report(None, report["model_sha256"], training_end=model["trained_through"], as_of="2027-01-01")["status"] == "unavailable"


def test_missing_or_untrusted_local_report_is_withheld(tmp_path, frozen):
    report = frozen[3]
    p = tmp_path / "private-filename.json"
    args = (p, report["model_sha256"])
    kwargs = {"training_end": report["model_training_end"], "as_of": "2027-01-01"}
    for raw in (None, b"{}", b"{\"version\":\"x\",\"version\":\"y\"}", b"x" * (MAX_BYTES + 1), b"[" * 3000):
        if raw is not None:
            p.write_bytes(raw)
        result = load_validation_report(*args, **kwargs)
        assert result["status"] == "unavailable" and "private-filename" not in result["reason"]


@pytest.mark.parametrize("alter", [
    lambda r: r.update(dataset_sha256="unknown"),
    lambda r: r.update(model_observations=True),
    lambda r: r.update(horizon=21.0),
    lambda r: r.update(raw_rows=[]),
    lambda r: r.update(data_end="2024-12-29"),
    lambda r: r["cohorts"][0].update(rows=-1),
    lambda r: r["cohorts"][0]["scores"][0].update(rmse=float("nan")),
    lambda r: r["cohorts"][0]["scores"][0].update(mae=999),
    lambda r: r["cohorts"][0]["scores"][0].update(gain=.99),
    lambda r: r["cohorts"][0]["scores"][0].update(interval_63=[.5, -.5]),
    lambda r: r["cohorts"][0]["scores"][0].update(coverage=.3),
    lambda r: r["cohorts"][0]["scores"][-1].update(coverage=1.1),
    lambda r: r["cohorts"][0]["scores"][-1].update(extra="payload"),
    lambda r: r["cohorts"][0]["scores"].pop(),
    lambda r: r["cohorts"].append(deepcopy(r["cohorts"][0])),
])
def test_invalid_aggregate_schema_is_withheld(tmp_path, frozen, alter):
    report = deepcopy(frozen[3]); alter(report)
    with pytest.raises(ValueError):
        validate_report(report)
    assert _load(tmp_path / "invalid.json", report)["status"] == "unavailable"


def test_later_data_is_withheld_even_if_model_training_cutoff_is_valid(tmp_path, frozen):
    report = deepcopy(frozen[3]); report["data_end"] = "2027-01-02"
    assert _load(tmp_path / "later.json", report, as_of="2027-01-01")["status"] == "unavailable"


def test_report_maker_requires_chronological_folds(frozen):
    bars, model, folds, report = frozen
    bad = folds.copy(); bad.loc[bad.index[0], "trained_through"] = pd.Timestamp("2024-01-01")
    with pytest.raises(ValueError):
        make_validation_report(model=model, model_sha256=report["model_sha256"], dataset_sha256=report["dataset_sha256"],
            data_start=report["data_start"], data_end=report["data_end"], first_test_year=2023,
            training_signal_start=None, folds=bad, scores=summarize(folds))


def test_cli_emits_matching_private_report(tmp_path, frozen):
    bars, *_ = frozen
    csv = tmp_path / "synthetic.csv"; bars.to_csv(csv, index=False)
    out = tmp_path / "model.json"; report_path = tmp_path / "validation.json"
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable,"-m","scripts.train_range_risk",str(csv),"--first-year","2023","--output",str(out),"--validation-report",str(report_path)],cwd=root,check=True,capture_output=True,text=True)
    model = json.loads(out.read_bytes()); report = json.loads(report_path.read_bytes())
    assert report["dataset_digest_kind"] == "csv_file"
    assert report["dataset_sha256"] == file_sha256(csv) and report["model_sha256"] == file_sha256(out)
    assert load_validation_report(report_path, file_sha256(out), training_end=model["trained_through"], as_of="2027-01-01")["status"] == "available"


def test_local_api_matches_configured_model_and_never_exposes_unrelated_report(tmp_path, monkeypatch, frozen):
    from fastapi.testclient import TestClient
    from server import moonlit_main, agent_api

    _, model, _, report = frozen
    model_path = tmp_path / "private-local-model.json"
    report_path = tmp_path / "private-local-validation.json"
    model_path.write_bytes(json.dumps(model, indent=2, allow_nan=False).encode())
    assert file_sha256(model_path) == report["model_sha256"]
    report_path.write_text(json.dumps(report))
    c = TestClient(moonlit_main.app, base_url="http://127.0.0.1:8765")
    path = "/api/model-validation"
    params = {"model_sha256": report["model_sha256"], "training_end": model["trained_through"], "as_of": "2027-01-01"}
    monkeypatch.delenv("MOONLIT_RISK_MODEL", raising=False)
    monkeypatch.delenv("MOONLIT_RISK_VALIDATION", raising=False)
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS", raising=False)
    assert c.get(path, params=params).json()["status"] == "unavailable"
    monkeypatch.setenv("MOONLIT_RISK_MODEL", str(model_path))
    monkeypatch.setenv("MOONLIT_RISK_VALIDATION", str(report_path))
    response = c.get(path, params=params)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == "available" and response.json()["report_sha256"] == file_sha256(report_path)
    assert "private-local-" not in response.text
    for overrides in ({"model_sha256": "0" * 64}, {"training_end": "2026-01-01"}, {"as_of": model["trained_through"]}):
        rejected = c.get(path, params={**params, **overrides})
        assert rejected.status_code == 200 and rejected.json()["status"] == "unavailable" and "cohorts" not in rejected.json()
    for overrides in ({"model_sha256": "wrong"}, {"as_of": "2027-1-1"}, {"training_end": "not-a-date"}):
        assert c.get(path, params={**params, **overrides}).status_code == 400
    # The report can never substitute for the configured model.
    report_path.write_text(json.dumps({**report, "model_sha256": "0" * 64}))
    assert c.get(path, params=params).json()["status"] == "unavailable"
    for malformed in ("{broken-json", "[" * 3000):
        model_path.write_text(malformed)
        assert c.get(path, params=params).json()["status"] == "unavailable"
    assert c.get(path, params=params, headers={"Origin": "https://evil.invalid"}).status_code == 403
    agent = TestClient(agent_api.app, base_url="http://127.0.0.1:8765")
    assert agent.get(path, params=params).status_code == 404
