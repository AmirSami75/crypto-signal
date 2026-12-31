"""The daily book: no look-ahead, the same momentum as the frozen record, sane slots, and safe files."""
import json

import numpy as np
import pandas as pd
import pytest

from crypto_signal.portfolio import book, sources, worker
from research_lab.experiments import e22_cross_section as e22


def market(days=520, coins=40, seed=5):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-07-20", periods=days, tz="UTC")
    names = ["BTCUSDT", *[f"C{i}USDT" for i in range(coins - 1)]]
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.04, (days, coins)), 0)), index, names)
    open_ = close.shift(1).fillna(100.0)
    return {"open": open_, "close": close, "high": np.maximum(open_, close) * 1.01, "low": np.minimum(open_, close) * 0.99,
            "quote_volume": pd.DataFrame(rng.uniform(1e6, 2e6, (days, coins)), index, names)}


def test_the_book_ignores_the_future():
    full = market()
    cut = {k: v.iloc[:450] for k, v in full.items()}
    pd.testing.assert_series_equal(book.blend(full).iloc[449], book.blend(cut).iloc[449])


def test_momentum_is_the_rule_being_recorded_forward():
    w = market()
    w["funding"] = w["close"] * np.nan
    pd.testing.assert_frame_equal(book.momentum(w), e22.targets(e22.features(w)["mom_28"], w), check_names=False)


def test_a_breakout_enters_at_the_high_and_leaves_below_the_middle():
    path = [10.0] * 5 + [11, 12, 13, 14, 15, 14, 12.4, 12, 11, 11, 11]
    got = book.breakouts(pd.DataFrame({"A": path}))["A"]
    five_days = got * len(book.TREND_WINDOWS)
    assert five_days.iloc[9] >= 1  # at the high
    assert five_days.iloc[-1] == 0  # fell through the middle of the channel


def test_slots_keep_resize_flip_and_fill():
    target = pd.Series({"KEEP": 0.02, "GREW": 0.02, "FLIP": -0.03, "NEW": 0.05, "TINY": 0.001})
    held = {"KEEP": 0.025, "GREW": 0.031, "FLIP": 0.03, "GONE": 0.02}
    assert book.assign(held, target, slots=4) == {"KEEP": 0.025, "GREW": 0.02, "NEW": 0.05, "FLIP": -0.03}


@pytest.fixture
def public_data(monkeypatch, tmp_path):
    w = market()
    frames = {s: pd.DataFrame({k: v[s] for k, v in w.items()}) for s in w["close"]}
    monkeypatch.setattr(worker, "BOOK_DIR", tmp_path)
    monkeypatch.setattr(sources, "trading_coins", lambda: list(frames))
    monkeypatch.setattr(sources, "daily_bars", lambda symbols, today, limit: {s: frames[s].iloc[-limit:] for s in symbols})
    monkeypatch.setattr(sources, "daily_funding", lambda start, end: w["close"] * 0.0)

    def down(*_):
        raise OSError("no answer")
    monkeypatch.setattr(sources, "recent_fees", lambda: {"C1": (300.0, 200.0)})
    monkeypatch.setattr(sources, "onchain", down)
    monkeypatch.setattr(sources, "stablecoin_supply", down)
    return w


def test_a_day_is_written_once_and_survives_a_dead_optional_source(public_data, tmp_path):
    now = public_data["close"].index[-1] + pd.Timedelta(days=1, minutes=20)
    assert worker.due(now) and not worker.due(now.floor("D") + pd.Timedelta(minutes=5))
    result = worker.decide(now)
    worker.write(result)
    saved = json.loads((tmp_path / "latest.json").read_text())
    assert not worker.due(now)
    want = book.blend(public_data).iloc[-1]
    assert {t["symbol"]: t["weight"] for t in saved["targets"]} == pytest.approx(want[want != 0].to_dict(), abs=1e-6)
    assert saved["fundamentals"]["coins"] == [{"coin": "C1", "fees30d": 300.0, "feeGrowth": 0.5}]
    assert saved["fundamentals"]["unavailable"] == ["Coin Metrics Community", "DefiLlama Stablecoins"]
    assert pd.Timestamp(saved["validUntil"]) > now


def test_yesterdays_bars_are_not_passed_off_as_todays(public_data):
    with pytest.raises(RuntimeError, match="newest finished day"):
        worker.decide(public_data["close"].index[-1] + pd.Timedelta(days=2, minutes=20))
