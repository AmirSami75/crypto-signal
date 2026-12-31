"""From daily bars to the positions forty bots should hold. Pure functions, no network.

Two published effects, blended:
  momentum  market-neutral: long the strongest fifth of the 100 most traded coins, short the weakest (28 days)
  trend     long only: the 20 most traded coins, each held in proportion to how many of nine Donchian breakouts
            (5..360 days) are active, sized to 25% yearly volatility (Zarattini, Pagani, Barbon 2025)

Every row of a weight table is decided at that day's close and may be traded from the next open.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

Wide = dict[str, pd.DataFrame]

HOLD, TOP_N, MIN_AGE, QUANTILE, LOOKBACK = 7, 100, 60, 0.2, 28
TREND_COINS, TREND_WINDOWS = 20, (5, 10, 20, 30, 60, 90, 150, 250, 360)
SLEEVE_VOL, MAX_SCALE = 0.15, 2.0  # each half is scaled to 15% yearly volatility before blending
SLOTS = 40
RESIZE = 0.5  # a position is redone once its size is half again too big, or half too small
LONG_STOP, SHORT_STOP = 0.80, 1.00  # disaster only: a resize already trims a runaway position every day, and in E23
# closer stops (30%, 50%) lost more to whipsaw than they saved
NOT_COINS = {"DEMOUSDT", "UUSDT", "USDCUSDT", "BUSDUSDT", "FDUSDUSDT", "TUSDUSDT", "XAUTUSDT", "PAXGUSDT"}


def widen(frames: dict[str, pd.DataFrame]) -> Wide:
    """One table per field, days by coins. A day without volume is not a trading day."""
    kept = {s: f[f.quote_volume > 0] for s, f in frames.items() if s not in NOT_COINS}
    kept = {s: f for s, f in kept.items() if len(f)}
    days = pd.date_range(min(f.index[0] for f in kept.values()), max(f.index[-1] for f in kept.values()))
    return {c: pd.DataFrame({s: f[c] for s, f in kept.items()}).reindex(days)
            for c in ("open", "high", "low", "close", "quote_volume")}


def daily_volatility(w: Wide) -> pd.DataFrame:
    return np.log(w["close"]).diff().rolling(30, min_periods=20).std()


def liquidity_rank(w: Wide) -> pd.DataFrame:
    known = w["close"].notna()
    volume = w["quote_volume"].rolling(30, min_periods=30).median()
    return volume.where(known & (known.cumsum() >= MIN_AGE)).rank(axis=1, ascending=False)


def momentum(w: Wide) -> pd.DataFrame:
    vol = daily_volatility(w)
    score = (np.log(w["close"]).diff(LOOKBACK) / vol).where(liquidity_rank(w) <= TOP_N).rank(axis=1, pct=True)
    risk = 1 / vol.clip(lower=0.01)
    long, short = risk.where(score > 1 - QUANTILE), risk.where(score <= QUANTILE)
    target = (long.div(long.sum(axis=1), axis=0).fillna(0) - short.div(short.sum(axis=1), axis=0).fillna(0)) / 2
    return target.rolling(HOLD, min_periods=1).mean()


def breakouts(close: pd.DataFrame) -> pd.DataFrame:
    """Share of the Donchian windows that are long: in at an n-day high close, out below a rising mid-channel."""
    total = np.zeros(close.shape)
    prices = close.to_numpy()
    for n in TREND_WINDOWS:
        high = close.rolling(n, min_periods=n).max().to_numpy()
        middle = (high + close.rolling(n, min_periods=n).min().to_numpy()) / 2
        held, stop = np.zeros(close.shape[1], bool), np.full(close.shape[1], np.nan)
        for t in range(len(prices)):
            leaves = held & ~(prices[t] > stop)  # a missing price also leaves
            enters = ~held & (prices[t] >= high[t])
            held = (held & ~leaves) | enters
            stop = np.where(enters, middle[t], np.where(held, np.fmax(stop, middle[t]), np.nan))
            total[t] += held
    return pd.DataFrame(total / len(TREND_WINDOWS), close.index, close.columns)


def trend(w: Wide, active: pd.DataFrame | None = None) -> pd.DataFrame:
    """`active` is the breakout share when the caller has a longer past than `w`."""
    active = breakouts(w["close"]) if active is None else active
    yearly = np.log(w["close"]).diff().rolling(90, min_periods=60).std() * np.sqrt(365)
    size = (0.25 / yearly).clip(upper=2.0)
    return (active * size / TREND_COINS).where(liquidity_rank(w) <= TREND_COINS).fillna(0.0)


def daily_returns(w: Wide) -> pd.DataFrame:
    """From one open to the next; a delisted coin's last day ends at its close."""
    return (w["open"].shift(-1).fillna(w["close"]) / w["open"] - 1).where(w["open"].notna())


def scaled(weights: pd.DataFrame, w: Wide) -> pd.DataFrame:
    """Size a sleeve by the volatility it showed over the last 60 finished days."""
    earned = (weights.shift(1) * daily_returns(w)).sum(axis=1)
    vol = earned.shift(1).rolling(60, min_periods=30).std() * np.sqrt(365)  # the newest day is not over at its close
    return weights.mul((SLEEVE_VOL / vol).clip(upper=MAX_SCALE).fillna(0.0), axis=0)


def blend(w: Wide) -> pd.DataFrame:
    return ((scaled(momentum(w), w) + scaled(trend(w), w)) / 2).where(w["close"].notna(), 0.0)


def assign(held: dict[str, float], target: pd.Series, slots: int = SLOTS) -> dict[str, float]:
    """Coin to signed weight for the next day. `held` is what each coin is worth now as a share of capital.

    A position is left alone while the book wants its side at roughly its size, redone at the new weight otherwise,
    and dropped when the book no longer wants it. Free places go to the heaviest coins not held yet."""
    book = {}
    for symbol, size in held.items():
        wanted = float(target.get(symbol, 0.0))
        if wanted * size > 0:
            book[symbol] = size if abs(size - wanted) <= RESIZE * abs(wanted) else wanted
    for symbol in target.abs().sort_values(ascending=False, kind="stable").index:
        if len(book) >= slots or target[symbol] == 0:
            break
        book.setdefault(symbol, float(target[symbol]))
    return book
