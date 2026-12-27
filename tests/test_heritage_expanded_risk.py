"""Risk model checks — synthetic quotes; no network or market data."""

from pathlib import Path
import copy
import json
import io, os, hashlib

from unittest.mock import patch
from urllib.parse import urlsplit
from fastapi.testclient import TestClient
from scripts.build_moonlit_showcase import _fictional_prices
from server import agent_api as h, research_evidence_service as svc
from moonlit_sdk import read_security, invoke_tool


import numpy as np
import pandas as pd
import pytest
from src.range_risk import load_model, readout, attach_outlook, features, estimate, LOG6
from src.research_evidence import build_evidence
from scripts.build_moonlit_showcase import showcase_inputs, DATE
from moonlit_sdk.passport import verify_bundle, verify_source
from server.evidence_passport import attach_passport
from src.evidence_registry import registry
from src.research_evidence import brief, CONTEXTS

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def models(tmp_path):
    from scripts.fit_risk_models import build, example_bars
    import pandas as pd

    for name, raw in build(example_bars(), pd.Timestamp(DATE)).items():
        (tmp_path / name).write_bytes(raw)
    return tmp_path


@pytest.fixture
def local():
    from scripts.demo_range_risk import fictional_bars
    from src.market_hours import _calendar

    bars = fictional_bars()
    stock = bars[bars["sample"] == "check"].set_index("date").tail(300)
    stock.index = _calendar("XNYS").sessions_window(DATE, -300)
    stock.attrs["adjusted_close_source"] = "provider"
    spy = stock[["spy"]].rename(columns={"spy": "Close"})
    spy.attrs["price_kind"] = "adjusted_close"
    return stock, spy


def test_local_native_parity_and_blend(local, models):
    stock, spy = local
    m, sha = load_model((models / "level.json"))
    p = readout(
        (models / "level.json"),
        stock,
        spy,
        DATE,
        challenger_path=(models / "blend.json"),
    )
    assert (
        p["status"] == "estimated"
        and p["model_sha256"] == sha
        and p["historical_range"] is None
    )
    assert p["research_scope"]["training_names"] == 12
    assert p["training_end"] < "2026-12-24"
    c = p["challenger"]
    assert (
        c["status"] == "estimated"
        and c["level_model_sha256"] == sha
        and c["score_effect"] is False
    )
    x, _ = features(stock, spy.Close)
    assert p["annualized_volatility"] == pytest.approx(
        estimate(m, x.tail(1))[0], abs=1e-12
    )
    b = json.loads((models / "blend.json").read_text())["log6"]
    z = (
        (np.log(x[list(LOG6)].iloc[-1].to_numpy().clip(1e-6)) - b["center"])
        / b["scale"]
    ).clip(-6, 6)
    expected = np.exp(b["intercept"] + z @ b["coef"]) * b["multiplicative_calibration"]
    assert c["corrected_log6"] == pytest.approx(expected, abs=1e-12)
    assert c["annualized_volatility"] == pytest.approx(
        (c["corrected_log6"] + p["annualized_volatility"]) / 2, abs=1e-12
    )


def test_fail_closed_and_legacy_compatibility(local, tmp_path, models):
    stock, spy = local
    assert (
        readout(
            (models / "level.json"),
            stock,
            spy,
            "2024-12-31",
            challenger_path=(models / "blend.json"),
        )["status"]
        == "unavailable"
    )
    assert readout((models / "level.json"), stock, spy, DATE)["status"] == "estimated"
    assert "challenger" not in readout((models / "level.json"), stock, spy, DATE)
    bad = json.loads((models / "blend.json").read_text())
    bad["level_model_sha256"] = "0" * 64
    q = tmp_path / "bad.json"
    q.write_text(json.dumps(bad))
    p = readout((models / "level.json"), stock, spy, DATE, challenger_path=q)
    assert p["status"] == "estimated" and p["challenger"]["status"] == "withheld"
    assert (
        readout(
            (models / "level.json"),
            stock.drop(stock.index[-3]),
            spy,
            DATE,
            challenger_path=(models / "blend.json"),
        )["status"]
        == "unavailable"
    )


def test_core_to_full_observations_and_passport(local, models):
    p, *_ = showcase_inputs()
    stock, spy = local
    a = build_evidence(p)
    attach_outlook(
        p["second_gate_market"],
        stock,
        spy,
        (models / "level.json"),
        challenger_path=(models / "blend.json"),
    )
    core = build_evidence(p)
    e = build_evidence(p, detail_requested=True)
    assert (
        e["market"]["current"]["risk"]["grade"]
        == a["market"]["current"]["risk"]["grade"]
    )
    b = {k: brief(e, k) for k in CONTEXTS}
    r = registry()
    for c in b.values():
        assert any(
            o["id"] == "challenger_review_v1" and "24+6" in o["text"]
            for o in c["observations"]
        )
    passport = attach_passport(e, core, b, r, data_mode="offline_replay")
    bundle = {
        "evidence": e,
        "briefs": b,
        "brief": b["entry"],
        "factor_registry": r,
        "passport": passport,
    }
    assert verify_bundle(bundle)["data_mode"] == "offline_replay"
    assert verify_source(bundle, ROOT)["status"] == "selected_source_matches"
    bad = copy.deepcopy(p)
    bad["risk_reconciliation"] = {}
    assert (
        build_evidence(bad)["market"]["current"]["risk"]["outlook"]["status"]
        == "unavailable"
    )


def test_primary_selects_blend_and_scope(local, tmp_path, models):
    stock, spy = local
    level = readout(
        (models / "level.json"),
        stock,
        spy,
        DATE,
        challenger_path=(models / "blend.json"),
    )
    primary = readout(
        (models / "level.json"),
        stock,
        spy,
        DATE,
        challenger_path=(models / "blend.json"),
        primary_blend=True,
    )
    c = primary["challenger"]
    assert primary["model_kind"] == "heritage-24plus6-primary-v1"
    assert primary["annualized_volatility"] == pytest.approx(c["annualized_volatility"])
    assert primary["model_sha256"] == c["challenger_sha256"] != level["model_sha256"]
    assert (
        primary["level_component"]["annualized_volatility"]
        == level["annualized_volatility"]
    )
    assert "intercept" not in primary and "contributions" not in primary
    assert primary["historical_range"] is None and primary["score_effect"] is False
    p = readout(
        (models / "level.json"),
        stock,
        spy,
        DATE,
        challenger_path=tmp_path / "missing",
        primary_blend=True,
    )
    assert p["model_kind"] == "heritage-expanded24-fallback-v1"
    assert (
        p["annualized_volatility"] == level["annualized_volatility"]
        and "instead" in p["fallback_reason"]
    )
    assert p["challenger"]["status"] == "withheld"
    assert (
        readout(
            (models / "level.json"),
            stock,
            spy,
            "2024-12-31",
            challenger_path=(models / "blend.json"),
            primary_blend=True,
        )["status"]
        == "unavailable"
    )


def test_primary_full_receipt_and_tamper(local, models):
    p, *_ = showcase_inputs()
    stock, spy = local
    original = build_evidence(p)
    attach_outlook(
        p["second_gate_market"],
        stock,
        spy,
        (models / "level.json"),
        challenger_path=(models / "blend.json"),
        primary_blend=True,
    )
    core = build_evidence(p)
    e = build_evidence(p, detail_requested=True)
    assert (
        e["market"]["current"]["risk"]["grade"]
        == original["market"]["current"]["risk"]["grade"]
    )
    b = {k: brief(e, k) for k in CONTEXTS}
    r = registry()
    for c in b.values():
        assert any(
            o["id"] == "model_review_v1" and "24+6 primary forecast" in o["text"]
            for o in c["observations"]
        )
        assert any(
            o["id"] == "challenger_review_v1" and "decomposition" in o["text"]
            for o in c["observations"]
        )
    passport = attach_passport(e, core, b, r, data_mode="offline_replay")
    bundle = {
        "evidence": e,
        "briefs": b,
        "brief": b["entry"],
        "factor_registry": r,
        "passport": passport,
    }
    assert verify_bundle(bundle)["data_mode"] == "offline_replay"
    assert verify_source(bundle, ROOT)["status"] == "selected_source_matches"

    assert (
        b["entry"]["research_verdict"]["total_21"]["annualized"]
        == e["market"]["current"]["risk"]["outlook"]["annualized_volatility"]
    )
    from moonlit_sdk.passport import VerificationError

    b["entry"]["research_verdict"]["total_21"]["annualized"] = 0.99
    with pytest.raises(VerificationError, match="Research verdict"):
        attach_passport(e, core, b, r, data_mode="offline_replay")


def test_transport(models):
    p, relative, valuation, filed, business = showcase_inputs()
    a, spy, industry = _fictional_prices()
    industry.attrs.update(ticker="SOXX", price_kind="adjusted_close")
    # Synthetic test symbol, not a real issuer represented as live.
    p["ticker"] = "TEST-LOCAL"
    attach_outlook(
        p["second_gate_market"],
        a,
        spy,
        models / "level.json",
        challenger_path=models / "blend.json",
        primary_blend=True,
    )
    from src.native_tracking import prepare_basis, readout, ENV, HASH_ENV
    from src.relative_evidence import industry_excess

    env = {
        "MOONLIT_ENABLE_PROVIDER_READS": "1",
        "MOONLIT_ENABLE_FULL_DETAIL": "1",
        ENV: str(models / "tracking.json"),
        HASH_ENV: hashlib.sha256((models / "tracking.json").read_bytes()).hexdigest(),
    }
    p["industry_tracking_basis"] = prepare_basis(p, a, spy)
    with patch.dict(os.environ, env):
        tr = readout(p, "SOXX", industry)
    assert tr["status"] == "estimated"
    relative = dict(
        ticker=p["ticker"],
        date=p["data_spine"]["completed_market_date"],
        status="observed",
        benchmark="SOXX",
        market=industry_excess(
            a["Adj Close"], industry, p["data_spine"]["completed_market_date"]
        ),
        data_spine=dict(research_prepared_at=p["fetched_at"], market_sources=[]),
        industry_tracking=tr,
    )
    with (
        patch.dict(os.environ, env),
        patch.object(svc, "research_payload", lambda ticker: p),
        patch.object(svc, "revalidate_market_date", lambda p: p),
        patch.object(svc, "relative_for_snapshot", lambda *a: relative),
        patch.object(svc, "valuation_for_snapshot", lambda *a: None),
        patch.object(svc, "_filed", lambda *a: None),
        patch.object(svc, "business_model_for_snapshot", lambda *a: None),
        TestClient(h.app, base_url="http://127.0.0.1") as http,
    ):
        for detail in ("core", "full"):
            url = f"/api/research/TEST-LOCAL/timing?context=entry&detail={detail}"
            response = http.get(url)
            assert response.status_code == 200, response.text
            packet = response.json()
            verify_bundle(packet)
            challenger = packet["evidence"]["market"]["current"]["risk"]["outlook"][
                "challenger"
            ]
            assert (
                challenger["status"] == "estimated"
                and packet["evidence"]["market"]["current"]["risk"]["outlook"][
                    "model_kind"
                ]
                == "heritage-24plus6-primary-v1"
            )
            assert (
                (packet["evidence"]["relative"].get("industry_tracking") == tr)
                if detail == "full"
                else ("industry_tracking" not in packet["evidence"]["relative"])
            )

            class Opener:
                def open(self, url, timeout):
                    q = urlsplit(url)
                    return io.BytesIO(http.get(q.path + "?" + q.query).content)

            with patch("moonlit_sdk.client.build_opener", return_value=Opener()):
                direct = read_security("TEST-LOCAL", detail=detail)
                dispatch = invoke_tool(
                    "moonlit_read_security",
                    {"ticker": "TEST-LOCAL", "detail": detail},
                    allow_provider_read=True,
                    allow_full_detail=True,
                )
            assert direct == packet and dispatch["passport_bundle"] == packet

            assert dispatch["research_verdict"] == packet["brief"]["research_verdict"]
            assert bool(dispatch["research_verdict"]["tracking_63"]) == (
                detail == "full"
            )
