"""Tests for the canonical fee-aware triple-barrier label function.

All synthetic prices are chosen so the signal-bar ATR is exactly 1.0 (or 2.0
where stated), making every barrier distance and ATR-unit P&L hand-checkable.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_ML_ROOT = Path(__file__).resolve().parents[2] / "src" / "signal-ml"
if str(_ML_ROOT) not in sys.path:
    sys.path.insert(0, str(_ML_ROOT))
if str(_ML_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ML_ROOT / "src"))

from research_lab.experiments.fee_aware_labels import labelled_bars  # noqa: E402


def frame(rows: list[tuple[float, float, float, float]]) -> pd.DataFrame:
    """OHLCV frame from explicit (open, high, low, close) rows."""
    data = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    data["volume"] = 1.0
    return data


def signal_frame(future: list[tuple[float, float, float, float]]) -> pd.DataFrame:
    """A signal bar at 100 with ATR 1, followed by explicit future bars.

    The signal bar's range is 99.5-100.5, so its true range and Wilder ATR are
    exactly 1.0 (the first EWM value is the first true range).
    """
    return frame([(100.0, 100.5, 99.5, 100.0), *future])


def test_take_profit_first_long() -> None:
    df = signal_frame(
        [
            (100.0, 100.5, 99.5, 100.0),   # t+1: entry bar, no touch
            (100.0, 102.5, 99.8, 102.0),   # t+2: high >= 102 TP, low > 99 SL
            (102.0, 103.0, 101.0, 102.5),
            (102.0, 102.5, 101.5, 102.0),
            (102.0, 102.5, 101.5, 102.0),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0)

    assert out["atr"][0] == pytest.approx(1.0)
    assert out["entry_price"][0] == pytest.approx(100.0)
    assert out["exit_price"][0] == pytest.approx(102.0)
    assert out["exit_bar"][0] == pytest.approx(2.0)
    assert out["exit_reason"][0] == pytest.approx(1.0)
    assert out["r_gross"][0] == pytest.approx(2.0)
    assert out["cost_atr"][0] == pytest.approx(0.0)
    assert out["r_net"][0] == pytest.approx(2.0)
    assert out["label"][0] == pytest.approx(1.0)
    assert bool(out["meta_profitable"][0]) is True


def test_stop_loss_first_long() -> None:
    df = signal_frame(
        [
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.8, 98.5, 99.0),    # t+2: low <= 99 SL, high < 102 TP
            (99.0, 99.5, 98.0, 98.5),
            (98.5, 99.0, 98.0, 98.5),
            (98.5, 99.0, 98.0, 98.5),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0)

    assert out["exit_price"][0] == pytest.approx(99.0)
    assert out["exit_bar"][0] == pytest.approx(2.0)
    assert out["exit_reason"][0] == pytest.approx(-1.0)
    assert out["r_gross"][0] == pytest.approx(-1.0)
    assert out["r_net"][0] == pytest.approx(-1.0)
    assert out["label"][0] == pytest.approx(-1.0)
    assert bool(out["meta_profitable"][0]) is False


def test_timeout_is_marked_to_market_at_horizon_close() -> None:
    df = signal_frame(
        [
            (100.0, 100.8, 99.4, 100.2),
            (100.2, 101.2, 99.3, 100.4),
            (100.4, 101.5, 99.6, 100.6),   # t+3: horizon close
            (100.6, 100.9, 99.8, 100.7),
            (100.7, 101.0, 99.9, 100.8),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0)

    assert out["exit_reason"][0] == pytest.approx(0.0)
    assert out["exit_bar"][0] == pytest.approx(3.0)
    assert out["exit_price"][0] == pytest.approx(100.6)
    assert out["r_gross"][0] == pytest.approx(0.6)
    assert out["r_net"][0] == pytest.approx(0.6)
    # Timeout is its own primary class, but can still be meta-profitable.
    assert out["label"][0] == pytest.approx(0.0)
    assert bool(out["meta_profitable"][0]) is True


def test_ambiguous_same_bar_resolves_to_stop_for_long_and_short() -> None:
    df = signal_frame(
        [
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 103.0, 97.0, 100.0),   # t+2: touches long TP/SL and short TP/SL
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.5, 99.5, 100.0),
        ]
    )
    out = labelled_bars(
        df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0, side="both"
    )

    long = out["long"]
    assert long["exit_reason"][0] == pytest.approx(-1.0)
    assert long["exit_bar"][0] == pytest.approx(2.0)
    assert long["exit_price"][0] == pytest.approx(99.0)
    assert long["r_gross"][0] == pytest.approx(-1.0)
    assert long["label"][0] == pytest.approx(-1.0)

    short = out["short"]
    assert short["exit_reason"][0] == pytest.approx(-1.0)
    assert short["exit_bar"][0] == pytest.approx(2.0)
    assert short["exit_price"][0] == pytest.approx(101.0)
    assert short["r_gross"][0] == pytest.approx(-1.0)
    assert short["label"][0] == pytest.approx(-1.0)


def test_exact_cost_arithmetic_in_atr_units() -> None:
    # Signal bar true range = 111 - 109 = 2.0, so ATR = 2.0.
    df = frame(
        [
            (110.0, 111.0, 109.0, 110.0),
            (110.0, 114.0, 109.5, 113.0),   # TP = 110 + 2*2 = 114 touched at t+1
            (113.0, 114.5, 112.0, 114.0),
            (114.0, 114.5, 113.0, 114.0),
            (114.0, 114.5, 113.0, 114.0),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=14.0)

    assert out["atr"][0] == pytest.approx(2.0)
    assert out["entry_price"][0] == pytest.approx(110.0)
    assert out["exit_reason"][0] == pytest.approx(1.0)
    expected_cost = (14.0 / 10_000.0) * 110.0 / 2.0
    assert out["cost_atr"][0] == pytest.approx(expected_cost)
    assert out["r_gross"][0] == pytest.approx(2.0)
    assert out["r_net"][0] == pytest.approx(2.0 - expected_cost)
    assert out["label"][0] == pytest.approx(1.0)
    assert bool(out["meta_profitable"][0]) is True
    # Spot-check the exact requested formula against the returned arrays.
    np.testing.assert_allclose(
        out["cost_atr"][0],
        np.round((14.0 / 10_000.0) * out["entry_price"][0] / out["atr"][0], 12),
    )


def test_no_lookahead_entry_is_next_bar_open_not_signal_close() -> None:
    df = signal_frame(
        [
            (105.0, 106.0, 104.5, 105.5),   # t+1 open 105, gaps above prior close 100
            (105.5, 105.8, 103.8, 104.2),   # t+2 low 103.8 touches SL 104, not TP 107
            (104.2, 104.5, 103.0, 103.5),
            (103.5, 104.0, 102.5, 103.0),
            (103.0, 103.5, 102.0, 102.5),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0)

    assert out["atr"][0] == pytest.approx(1.0)
    assert out["entry_price"][0] == pytest.approx(105.0)
    assert out["entry_price"][0] != pytest.approx(df["close"].iloc[0])
    assert out["exit_reason"][0] == pytest.approx(-1.0)
    assert out["exit_bar"][0] == pytest.approx(2.0)
    assert out["exit_price"][0] == pytest.approx(104.0)
    assert out["r_gross"][0] == pytest.approx(-1.0)


def test_short_side_symmetry_and_adverse_tie() -> None:
    future = [
        (100.0, 100.9, 99.2, 100.2),
        (100.2, 101.4, 99.6, 101.0),    # short SL 101 touched at t+2
        (101.0, 101.5, 100.0, 100.5),
        (100.5, 101.0, 99.5, 100.0),
        (100.0, 100.5, 99.5, 100.0),
    ]
    base = signal_frame(future)
    out = labelled_bars(base, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=14.0, side="short")
    assert out["exit_reason"][0] == pytest.approx(-1.0)
    assert out["exit_price"][0] == pytest.approx(101.0)
    assert out["r_gross"][0] == pytest.approx(-1.0)
    assert out["label"][0] == pytest.approx(-1.0)

    # Price reflection around 100 maps a short on `base` into a long on
    # `mirrored`; every outcome must agree exactly.
    mirrored_rows = []
    for o, h, l, c in [(100.0, 100.5, 99.5, 100.0), *future]:
        mirrored_rows.append((200.0 - o, 200.0 - l, 200.0 - h, 200.0 - c))
    mirrored = frame(mirrored_rows)
    long_out = labelled_bars(
        mirrored, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=14.0, side="long"
    )
    usable = len(base) - 3
    np.testing.assert_allclose(out["exit_reason"][:usable], long_out["exit_reason"][:usable])
    np.testing.assert_allclose(out["exit_bar"][:usable], long_out["exit_bar"][:usable])
    np.testing.assert_allclose(out["r_gross"][:usable], long_out["r_gross"][:usable])
    np.testing.assert_allclose(out["label"][:usable], long_out["label"][:usable])
    # Costs are price-level dependent (entry/atr), so they are not invariant
    # under price reflection; each side must still satisfy r_net = r_gross - cost.
    for result in (out, long_out):
        np.testing.assert_allclose(
            result["r_net"][:usable],
            result["r_gross"][:usable] - result["cost_atr"][:usable],
        )

    # A same-bar touch of both short barriers also resolves to the stop.
    tie = signal_frame(
        [
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 103.0, 97.0, 100.0),
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.5, 99.5, 100.0),
        ]
    )
    tie_short = labelled_bars(tie, horizon=3, cost_bps=0.0, side=-1)
    assert tie_short["exit_reason"][0] == pytest.approx(-1.0)
    assert tie_short["exit_price"][0] == pytest.approx(101.0)


def test_short_take_profit_first() -> None:
    df = signal_frame(
        [
            (100.0, 100.5, 97.8, 98.2),    # t+1: low <= 98 short TP, high < 101 SL
            (98.2, 98.5, 97.5, 98.0),
            (98.0, 98.5, 97.5, 98.0),
            (98.0, 98.5, 97.5, 98.0),
            (98.0, 98.5, 97.5, 98.0),
        ]
    )
    out = labelled_bars(df, tp_atr=2.0, sl_atr=1.0, horizon=3, cost_bps=0.0, side="short")
    assert out["exit_reason"][0] == pytest.approx(1.0)
    assert out["exit_price"][0] == pytest.approx(98.0)
    assert out["exit_bar"][0] == pytest.approx(1.0)
    assert out["r_gross"][0] == pytest.approx(2.0)
    assert out["label"][0] == pytest.approx(1.0)


def test_final_horizon_rows_are_nan_labels() -> None:
    df = signal_frame([(100.0, 100.5, 99.5, 100.0)] * 7)
    out = labelled_bars(df, horizon=3, cost_bps=0.0)
    usable = len(df) - 3
    assert np.isfinite(out["label"][:usable]).all()
    assert np.isnan(out["label"][usable:]).all()
    assert np.isnan(out["exit_price"][usable:]).all()
    assert np.isnan(out["exit_reason"][usable:]).all()
    assert np.isnan(out["r_net"][usable:]).all()
    assert not out["meta_profitable"][usable:].any()


def test_smoke_on_btcusdt_5m_first_20k_rows() -> None:
    data_path = _ML_ROOT / "data" / "BTCUSDT_5m.csv"
    assert data_path.exists(), f"missing fixture CSV: {data_path}"
    df = pd.read_csv(data_path, nrows=20_000)
    assert len(df) == 20_000

    started = time.perf_counter()
    out = labelled_bars(df, side="both")
    elapsed = time.perf_counter() - started
    print(f"fee_aware_labels smoke (20k rows, both sides): {elapsed:.3f}s")

    assert elapsed < 10.0, f"20k rows took {elapsed:.2f}s, expected well under 10s"
    for side_name in ("long", "short"):
        side = out[side_name]
        usable = len(df) - 48
        labels = side["label"][:usable]
        assert np.isfinite(labels).mean() > 0.99
        values = set(np.unique(labels[np.isfinite(labels)]))
        assert values <= {-1.0, 0.0, 1.0}
        # A sane 5m distribution has resolved wins, losses, and timeouts.
        assert (labels == 1.0).mean() > 0.10
        assert (labels == -1.0).mean() > 0.10
        assert (labels == 0.0).mean() > 0.001
        assert 0.02 < float(side["meta_profitable"][:usable].mean()) < 0.95
        assert np.isfinite(side["r_net"][:usable]).mean() > 0.99
        cost = side["cost_atr"][:usable]
        assert np.isfinite(cost).all() and (cost > 0).all()
