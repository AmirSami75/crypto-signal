"""Canonical fee-aware triple-barrier labels for the 5m model programme.

This module is deliberately self-contained in its output contract: every bar of
an OHLCV frame gets the signal-bar ATR, the next-bar-open entry, the barrier
outcome, gross/net P&L, and the fee-aware labels.  The ATR implementation is
imported from :mod:`crypto_signal.features.indicators` (Wilder smoothing over
true range), so it cannot drift from the production feature yardstick.

Conventions
-----------
* **No look-ahead.**  The decision is taken on signal bar ``t`` using the ATR
  of bar ``t``.  Entry is the *open* of bar ``t + 1``.  The first-touch scan
  covers bars ``t + 1 .. t + horizon`` inclusive; the signal bar itself can
  never fill or stop the trade.
* **Adverse barrier wins an ambiguous bar.**  If one bar's high and low touch
  both barriers, the stop-loss is deemed first for a long *and* for a short.
  OHLC data cannot reveal intrabar ordering; assuming the favourable touch is
  how a backtest invents profit.
* **Timeout is marked to market.**  If neither barrier is touched within the
  horizon, the exit is the close of bar ``t + horizon``, not a zero return.
* **Right edge is unresolved.**  The final ``horizon`` bars have no complete
  forward window.  Their outcome/label fields are NaN rather than a fabricated
  timeout.
* **Sign convention.**  ``r_gross`` is directional price P&L expressed in ATR
  units::

      r_gross = direction * (exit_price - entry_price) / atr

  where ``direction`` is +1 for a long and -1 for a short.  Thus a long's
  take-profit is ``+tp_atr`` and its stop is ``-sl_atr``; a short's take-profit
  is also ``+tp_atr`` and its stop is also ``-sl_atr``.  With the default
  ``sl_atr=1`` this coincides with the risk-multiple ``R``; for arbitrary
  ``sl_atr`` dividing ``r_gross`` by ``sl_atr`` converts to R multiples.
* **Costs.**  ``cost_atr = (cost_bps / 10_000) * entry_price / atr`` is the
  round-trip cost in the same ATR units, and ``r_net = r_gross - cost_atr``.
* **Labels.**  ``label`` is the canonical triple-barrier class on resolved
  rows: +1 take-profit first, -1 stop-loss first, 0 timeout (NaN where the
  forward window is incomplete).  ``meta_profitable`` is the fee-aware binary
  meta-label ``r_net > delta`` (False on unresolved rows).
* **Sides.**  ``side="long"`` (default) or ``side="short"`` returns one result
  mapping; ``side="both"`` returns ``{"long": result, "short": result}``.
  Integer +1/-1 and "buy"/"sell" aliases are accepted.
"""

from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd

from crypto_signal.features.indicators import average_true_range

__all__ = ["labelled_bars", "LABEL_KEYS"]

#: Keys present in every single-side result mapping.
LABEL_KEYS: Final[tuple[str, ...]] = (
    "atr",
    "entry_price",
    "exit_price",
    "exit_bar",
    "exit_reason",
    "r_gross",
    "cost_atr",
    "r_net",
    "label",
    "meta_profitable",
)

_OHLC: Final[tuple[str, ...]] = ("open", "high", "low", "close")


def _normalise_side(side: str | int) -> int | str:
    """Map user-facing side names to +1, -1 or the sentinel ``'both'``."""
    if isinstance(side, bool):
        raise ValueError("side must be 'long', 'short', 'both', +1 or -1; got a bool")
    if isinstance(side, (int, np.integer)):
        value = int(side)
        if value == 1:
            return 1
        if value == -1:
            return -1
        raise ValueError(f"integer side must be +1 or -1, got {side!r}")
    if isinstance(side, str):
        token = side.strip().lower()
        if token in {"long", "buy", "l", "+1", "1"}:
            return 1
        if token in {"short", "sell", "s", "-1"}:
            return -1
        if token in {"both", "all"}:
            return "both"
    raise ValueError(f"side must be 'long', 'short', 'both', +1 or -1; got {side!r}")


def _validate_inputs(
    df: pd.DataFrame,
    tp_atr: float,
    sl_atr: float,
    horizon: int,
    atr_window: int,
    cost_bps: float,
    delta: float,
) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df must be a pandas DataFrame")
    missing = [column for column in _OHLC if column not in df.columns]
    if missing:
        raise ValueError(f"df is missing required OHLC columns: {missing}")
    if horizon < 1:
        raise ValueError(f"horizon must be at least 1 bar, got {horizon!r}")
    if atr_window < 1:
        raise ValueError(f"atr_window must be at least 1, got {atr_window!r}")
    for name, value in (("tp_atr", tp_atr), ("sl_atr", sl_atr)):
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and > 0, got {value!r}")
    if not np.isfinite(cost_bps) or cost_bps < 0:
        raise ValueError(f"cost_bps must be finite and >= 0, got {cost_bps!r}")
    if not np.isfinite(delta):
        raise ValueError(f"delta must be finite, got {delta!r}")


def _resolve_side(
    *,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    entry: np.ndarray,
    atr: np.ndarray,
    cost_atr: np.ndarray,
    tp_atr: float,
    sl_atr: float,
    horizon: int,
    delta: float,
    direction: int,
) -> dict[str, np.ndarray]:
    """Resolve one side (``direction`` = +1 long, -1 short) over all bars."""
    total = high.shape[0]
    usable = max(total - horizon, 0)

    exit_price = np.full(total, np.nan, dtype=np.float64)
    exit_bar = np.full(total, np.nan, dtype=np.float64)
    exit_reason = np.full(total, np.nan, dtype=np.float64)
    r_gross = np.full(total, np.nan, dtype=np.float64)
    r_net = np.full(total, np.nan, dtype=np.float64)
    label = np.full(total, np.nan, dtype=np.float64)
    meta_profitable = np.zeros(total, dtype=bool)

    if usable == 0:
        return {
            "atr": atr,
            "entry_price": entry,
            "exit_price": exit_price,
            "exit_bar": exit_bar,
            "exit_reason": exit_reason,
            "r_gross": r_gross,
            "cost_atr": cost_atr,
            "r_net": r_net,
            "label": label,
            "meta_profitable": meta_profitable,
        }

    entry_u = entry[:usable]
    atr_u = atr[:usable]
    # Barrier prices are anchored to the realised next-bar open and the signal
    # bar's ATR.  Arithmetic with NaN entry/ATR is suppressed; those rows are
    # masked out below.
    with np.errstate(invalid="ignore"):
        tp_price = entry_u + direction * tp_atr * atr_u
        sl_price = entry_u - direction * sl_atr * atr_u

    # Row j of each window view is the forward window t=j+1 .. j+horizon, i.e.
    # the bar after decision t=j through the horizon bar inclusive.
    win_high = np.lib.stride_tricks.sliding_window_view(high, horizon)[1:]
    win_low = np.lib.stride_tricks.sliding_window_view(low, horizon)[1:]

    if direction > 0:
        reached_tp = win_high >= tp_price[:, None]
        reached_sl = win_low <= sl_price[:, None]
    else:
        reached_tp = win_low <= tp_price[:, None]
        reached_sl = win_high >= sl_price[:, None]

    sentinel = horizon + 1
    first_tp = np.where(reached_tp.any(axis=1), reached_tp.argmax(axis=1) + 1, sentinel)
    first_sl = np.where(reached_sl.any(axis=1), reached_sl.argmax(axis=1) + 1, sentinel)

    # Adverse barrier wins a same-bar tie for both directions.
    stop_wins = (first_sl <= horizon) & (first_sl <= first_tp)
    tp_wins = (first_tp <= horizon) & (first_tp < first_sl)
    timeout = (first_tp > horizon) & (first_sl > horizon)

    reason_u = np.where(stop_wins, -1.0, np.where(tp_wins, 1.0, 0.0))
    bars_u = np.where(stop_wins, first_sl, np.where(tp_wins, first_tp, horizon))
    timeout_close = close[horizon:]
    exit_u = np.where(stop_wins, sl_price, np.where(tp_wins, tp_price, timeout_close))

    with np.errstate(invalid="ignore", divide="ignore"):
        gross_u = direction * (exit_u - entry_u) / atr_u
        net_u = gross_u - cost_atr[:usable]

    # Rows are valid only with a finite, positive ATR and a finite entry/exit.
    valid = (
        np.isfinite(atr_u)
        & (atr_u > 0)
        & np.isfinite(entry_u)
        & np.isfinite(exit_u)
        & np.isfinite(gross_u)
        & np.isfinite(net_u)
    )

    exit_price[:usable] = np.where(valid, exit_u, np.nan)
    exit_bar[:usable] = np.where(valid, bars_u, np.nan)
    exit_reason[:usable] = np.where(valid, reason_u, np.nan)
    r_gross[:usable] = np.where(valid, gross_u, np.nan)
    r_net[:usable] = np.where(valid, net_u, np.nan)
    label[:usable] = np.where(valid, reason_u, np.nan)
    meta_profitable[:usable] = np.where(valid & (net_u > delta), True, False)

    return {
        "atr": atr,
        "entry_price": entry,
        "exit_price": exit_price,
        "exit_bar": exit_bar,
        "exit_reason": exit_reason,
        "r_gross": r_gross,
        "cost_atr": cost_atr,
        "r_net": r_net,
        "label": label,
        "meta_profitable": meta_profitable,
    }


def labelled_bars(
    df: pd.DataFrame,
    tp_atr: float = 2.0,
    sl_atr: float = 1.0,
    horizon: int = 48,
    atr_window: int = 14,
    cost_bps: float = 14.0,
    delta: float = 0.0,
    side: str | int = "long",
) -> dict[str, np.ndarray] | dict[str, dict[str, np.ndarray]]:
    """Label every 5m OHLCV signal bar with fee-aware triple-barrier outcomes.

    Parameters
    ----------
    df:
        Chronological OHLCV DataFrame with at least ``open, high, low, close``
        (``volume`` is accepted and ignored).  Index is ignored; outputs align
        positionally with rows.
    tp_atr, sl_atr:
        Take-profit and stop-loss distances in ATR multiples.
    horizon:
        Maximum holding period in bars.  Entry is the next bar's open and the
        forward scan covers exactly ``horizon`` bars (``t+1 .. t+horizon``).
    atr_window:
        Wilder ATR smoothing window (production default 14).
    cost_bps:
        Round-trip transaction cost in basis points, converted to ATR units via
        ``(cost_bps / 10000) * entry_price / atr``.
    delta:
        Net-return neutral band / profitability threshold in ATR units.
    side:
        ``"long"`` (default), ``"short"``, or ``"both"`` (also accepts +1, -1).

    Returns
    -------
    dict
        For one side, a mapping with the keys in :data:`LABEL_KEYS`: per-bar
        NumPy arrays ``atr, entry_price, exit_price, exit_bar, exit_reason,
        r_gross, cost_atr, r_net, label, meta_profitable``.  ``exit_reason`` is
        +1 take-profit first, -1 stop-loss first, 0 timeout.  ``exit_bar`` is
        the offset from the signal bar (1 = next bar, up to ``horizon``).
        Unresolved rows (the last ``horizon`` bars, or rows with unusable ATR /
        price) carry NaN for outcome fields and label.  For ``side="both"``,
        returns ``{"long": result_long, "short": result_short}``.
    """
    _validate_inputs(df, tp_atr, sl_atr, horizon, atr_window, cost_bps, delta)
    resolved_side = _normalise_side(side)

    high = df["high"].to_numpy(dtype=np.float64, copy=False)
    low = df["low"].to_numpy(dtype=np.float64, copy=False)
    close = df["close"].to_numpy(dtype=np.float64, copy=False)
    open_ = df["open"].to_numpy(dtype=np.float64, copy=False)
    total = high.shape[0]

    # Wild-er ATR from the production indicator module: value t uses bars <= t.
    atr_series = average_true_range(df, window=atr_window)
    atr = atr_series.to_numpy(dtype=np.float64, copy=False)

    # Entry is the NEXT bar's open; the final bar has no next open.
    entry = np.full(total, np.nan, dtype=np.float64)
    if total > 1:
        entry[:-1] = open_[1:]

    # Cost uses only information available at entry (next open + signal ATR).
    with np.errstate(invalid="ignore", divide="ignore"):
        safe_atr = np.where(np.isfinite(atr) & (atr > 0), atr, np.nan)
        cost_atr = (float(cost_bps) / 10_000.0) * entry / safe_atr

    common = dict(
        high=high,
        low=low,
        close=close,
        entry=entry,
        atr=atr,
        cost_atr=cost_atr,
        tp_atr=float(tp_atr),
        sl_atr=float(sl_atr),
        horizon=int(horizon),
        delta=float(delta),
    )

    if resolved_side == "both":
        return {
            "long": _resolve_side(direction=1, **common),
            "short": _resolve_side(direction=-1, **common),
        }
    return _resolve_side(direction=int(resolved_side), **common)
