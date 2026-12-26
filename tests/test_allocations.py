import pandas as pd
import pytest
from scripts.compare_allocations import compare


def test_costs_cover_entry_turnover_and_exit():
    x = pd.DataFrame(
        dict(
            date=["2020-01-31", "2020-02-28"],
            entry=["2020-02-03", "2020-03-02"],
            exit=["2020-03-02", "2020-04-01"],
            ticker=["A", "B"],
            risk=[0.2, 0.3],
            asset_return=[0.1, 0.0],
        )
    )
    r = compare(x, ["risk"], 100.0, 100.0)
    assert r.value.iloc[-1] == pytest.approx(110 * (0.99 / 1.01) ** 2)
    assert compare(x, ["risk"], 100.0, 0.0).value.iloc[-1] == pytest.approx(110.0)
    for bad in [
        x.assign(risk=0),
        x.assign(date=x.entry),
        x.assign(asset_return=float("nan")),
        pd.concat([x, x]),
    ]:
        with pytest.raises(ValueError):
            compare(bad, ["risk"])


def test_weights_drift_without_rebalancing_inside_period():
    x = pd.DataFrame(
        dict(
            date="2024-01-31",
            entry="2024-02-01",
            exit="2024-03-01",
            ticker=["A", "B"],
            risk=[0.1, 0.3],
            asset_return=[0.20, -0.20],
        )
    )
    result = compare(x, ["risk"], 100.0, 0.0)
    assert list(result.value) == pytest.approx([100, 110])
