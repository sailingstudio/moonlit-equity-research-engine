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


def example(*, with_log=True):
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
            challenger_path=root / "blend.json" if with_log else None,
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


def scenarios():
    """Exercise offline model selection and a controlled change in recurrence."""
    from copy import deepcopy
    from moonlit_sdk import load_demo
    from moonlit_sdk.verdict import interpret
    from src.path_evidence import stabilization

    base = load_demo("showcase")
    full, fallback = example(), example(with_log=False)
    cases = {name: b["brief"]["research_verdict"] for name, b in
             (("No local model", base), ("Both branches", full), ("Missing log branch", fallback))}
    # Use a separate interpreter input. These two cases are hypothetical state
    # histories, never exported as observations or as verified passports.
    e = deepcopy(base["evidence"])
    c = e["market"]["current"]
    c["lifecycle"].update(state="stable", timing_state="stabilizing", status="observed")
    for label, previous in (("First entry in window", [2, 2]), ("Repeat entry", [4, 5])):
        c["path_evidence"]["stabilization"] = stabilization([2]*61 + previous + [2, 5])
        cases[label] = interpret(deepcopy(e))
    return cases


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scenarios", action="store_true", help="Compare five fictional situations")
    print("Software demonstration only. All paths including XLK and SPY are fictional.")
    if cli.parse_args().scenarios:
        from src.path_evidence import matched_ranges
        print("Same $100 opens and closes, different daily ranges over 21 sessions")
        for spread in (1, 4):
            bars = pd.DataFrame(dict(Open=100, Close=100, Low=100-spread, High=100+spread), index=range(21))
            hl, oc = matched_ranges(bars)[21]
            print(f"  ${100-spread} to ${100+spread} · high-low {hl.iloc[-1]:.1%} · open-close {oc.iloc[-1]:.1%}")
        for label, verdict in scenarios().items():
            print(f"\n{label} · {verdict['summary']}")
            for line in verdict["lines"]:
                if line not in verdict["cautions"]:
                    print("  ", line)
    else:
        print(summarize(example()))
