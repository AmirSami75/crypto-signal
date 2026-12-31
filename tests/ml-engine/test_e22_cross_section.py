"""E22 must not see the future, must pay its costs, and must find an edge only where one exists."""
import numpy as np
import pandas as pd
import pytest

from research_lab.experiments import e22_cross_section as e22


def market(days=420, coins=30, drift=0.0, seed=1):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2024-01-01", periods=days, tz="UTC")
    names = ["BTCUSDT", *[f"C{i}USDT" for i in range(coins - 1)]]
    edge = np.linspace(-drift, drift, coins)
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(edge, 0.03, (days, coins)), 0)), index, names)
    open_ = close.shift(1).fillna(100.0)
    return {"open": open_, "close": close, "high": np.maximum(open_, close) * 1.01, "low": np.minimum(open_, close) * 0.99,
            "quote_volume": pd.DataFrame(rng.uniform(1e6, 2e6, (days, coins)), index, names),
            "funding": pd.DataFrame(np.nan, index, names)}


def test_features_and_universe_ignore_the_future():
    full = market()
    cut = {k: v.iloc[:300] for k, v in full.items()}
    a, b = e22.features(full), e22.features(cut)
    for name in a:
        pd.testing.assert_frame_equal(a[name].iloc[:300], b[name])


def test_label_covers_exactly_the_next_seven_opens():
    w = market(days=120)
    member = e22.universe(w)
    day = 80
    held = np.log(w["open"].iloc[day + 8] / w["open"].iloc[day + 1])
    expected = held.rank(pct=True) - 0.5
    pd.testing.assert_series_equal(e22.label(w, member).iloc[day], expected, check_names=False)


def test_book_trades_the_open_after_the_decision():
    w = market(days=120)
    score = pd.DataFrame(np.nan, w["close"].index, w["close"].columns)
    score.iloc[80] = np.arange(30.0)
    b = e22.book(score, w)
    assert b.index[0] == w["close"].index[81]
    assert b.turnover.iloc[0] == pytest.approx(1 / e22.HOLD)  # one of seven tranches, half long and half short


def test_a_delisted_coin_keeps_its_last_loss():
    w = market(days=120)
    for frame in w.values():
        frame.iloc[100:, 5] = np.nan
    w["close"].iloc[99, 5] = w["open"].iloc[99, 5] * 0.1
    ret = e22.daily_returns(w).iloc[:, 5]
    assert ret.iloc[99] == pytest.approx(-0.9)
    assert ret.iloc[100:].isna().all()


@pytest.mark.parametrize("drift, found", [(0.0, False), (0.01, True)])
def test_walk_forward_finds_an_edge_only_where_there_is_one(drift, found, monkeypatch):
    monkeypatch.setattr(e22, "load_daily", lambda _: market(drift=drift))
    table = e22.main("unused")
    assert (table.loc[["lgbm", "ridge"], "rank_ic"] > 0.1).all() == found
    assert abs(table.loc["placebo", "rank_ic"]) < 0.05
