"""Offline forecast and interpretation on generated inputs. No provider access."""

from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from moonlit_sdk import summarize, verify_bundle
from scripts.build_moonlit_showcase import DATE, _fictional_prices, showcase_inputs
from scripts.fit_risk_models import build, example_bars
from server.evidence_passport import attach_passport
from src.evidence_registry import registry
from src.native_tracking import ENV, HASH_ENV, prepare_basis, readout
from src.range_risk import attach_outlook
from src.research_evidence import CONTEXTS, brief, build_evidence


def example():
    p, relative, valuation, filed, business = showcase_inputs()
    prices, spy, industry = _fictional_prices()
    artifacts = build(example_bars(), pd.Timestamp(DATE))
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name, raw in artifacts.items():
            (root / name).write_bytes(raw)
        attach_outlook(
            p["second_gate_market"],
            prices,
            spy,
            root / "level.json",
            challenger_path=root / "blend.json",
            primary_blend=True,
        )
        p["industry_tracking_basis"] = prepare_basis(p, prices, spy)
        # Exercise the supported proxy contract with a simulated rather than real ETF path.
        relative["benchmark"] = "XLK"
        relative["data_spine"]["market_sources"][1]["ticker"] = "XLK"
        industry.attrs.update(ticker="XLK", price_kind="adjusted_close")
        with patch.dict(
            os.environ,
            {
                ENV: str(root / "tracking.json"),
                HASH_ENV: sha256(artifacts["tracking.json"]).hexdigest(),
            },
        ):
            relative["industry_tracking"] = readout(p, "XLK", industry)
    core = build_evidence(p)
    evidence = build_evidence(
        p,
        relative=relative,
        valuation=valuation,
        filed=filed,
        business_model=business,
        detail_requested=True,
    )
    factors = registry()
    briefs = {key: brief(evidence, key) for key in CONTEXTS}
    passport = attach_passport(
        evidence, core, briefs, factors, data_mode="synthetic_demo"
    )
    bundle = dict(
        evidence=evidence,
        brief=briefs["entry"],
        briefs=briefs,
        factor_registry=factors,
        passport=passport,
    )
    verify_bundle(bundle)
    return bundle


if __name__ == "__main__":
    print("Software demonstration only. All paths including XLK and SPY are fictional.")
    print(summarize(example()))
