import pandas as pd
import pytest
from scripts.factor_screen import screen


def test_removing_group_means_and_constant_columns():
    x = pd.DataFrame(
        dict(
            date="2020-01-31",
            ticker=list("ABCD"),
            group=list("XXYY"),
            feature=[1, 2, 3, 4],
            group_only=[0, 0, 1, 1],
            missing=[None] * 4,
        )
    )
    y = x[["date", "ticker"]].assign(
        entry="2020-02-03", exit="2020-03-02", reward=[2, 1, 4, 3]
    )
    table = screen(x, y, minimum=4).set_index("factor")
    assert table.loc["feature", "ic1"] == pytest.approx(-1)
    assert table.loc["group_only", "months"] == table.loc["missing", "months"] == 0
    assert pd.isna(table.loc["feature", "ic0"])
    with pytest.raises(ValueError):
        screen(x, y.assign(entry=x.date))
    with pytest.raises(ValueError):
        screen(pd.concat([x, x]), y)
    with pytest.raises(ValueError):
        screen(x, y.assign(exit=["2020-02-28"] + ["2020-03-02"] * 3))
