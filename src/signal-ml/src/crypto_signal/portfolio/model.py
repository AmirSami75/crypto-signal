"""The learned ranker, E23's "ML lgbm": which coins beat the others over the next week.

It runs in the shadow of the rule book. In E23 it raised the blend's Sharpe by +0.50 [-0.02, +1.00]: promising, but
short of the bar set beforehand, so its book is recorded every day and followed by no bot.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from crypto_signal.portfolio.book import HOLD, QUANTILE, TOP_N, Wide, breakouts, daily_volatility, liquidity_rank


def features(w: Wide) -> Wide:
    """Everything here is known at the close of the row's own day."""
    close, volume = w["close"], w["quote_volume"]
    ret = np.log(close).diff()
    vol = ret.rolling(30, min_periods=20).std()
    btc = ret["BTCUSDT"]
    beta = ret.rolling(60, min_periods=30).cov(btc).div(btc.rolling(60, min_periods=30).var(), axis=0)
    residual = ret.sub(beta.shift(1).mul(btc, axis=0))
    out = {f"mom_{k}": np.log(close).diff(k) / vol for k in (1, 3, 7, 14, 28, 60)}
    out |= {f"resmom_{k}": residual.rolling(k).sum() / vol for k in (7, 28)}
    out |= {
        "vol_30": vol,
        "vol_ratio": ret.rolling(7).std() / vol,
        "beta": beta,
        "skew_30": ret.rolling(30, min_periods=20).skew(),
        "max_30": ret.rolling(30, min_periods=20).max(),
        "from_high_60": close / w["high"].rolling(60, min_periods=30).max(),
        "range_7": np.log(w["high"] / w["low"]).rolling(7).mean(),
        "size": volume.rolling(30, min_periods=20).median(),
        "volume_trend": volume.rolling(7).mean() / volume.rolling(60, min_periods=30).mean(),
        "illiquidity": (ret.abs() / volume).rolling(30, min_periods=20).mean(),
        "funding_3": w["funding"].rolling(3, min_periods=1).mean(),
        "funding_30": w["funding"].rolling(30, min_periods=10).mean(),
    }
    member = liquidity_rank(w) <= TOP_N
    return {k: v.where(member).rank(axis=1, pct=True) - 0.5 for k, v in out.items()}  # compared within the day only


def rows(w: Wide) -> pd.DataFrame:
    """The model's input: one row per day and ranked coin, columns in training order."""
    member = liquidity_rank(w) <= TOP_N
    tables = features(w)
    tables["breakouts"] = breakouts(w["close"]).where(member).rank(axis=1, pct=True) - 0.5
    x = pd.DataFrame({k: v.stack(future_stack=True) for k, v in tables.items()})
    return x[member.stack(future_stack=True).reindex(x.index).to_numpy()]


def shadow_weights(w: Wide, model_path: Path) -> pd.Series:
    """The last day's long/short weights if the model were followed, built like the momentum sleeve."""
    import lightgbm as lgb

    x = rows(w)
    x = x[x.index.get_level_values(0) >= w["close"].index[-HOLD]]
    score = pd.Series(lgb.Booster(model_file=str(model_path)).predict(x), x.index).unstack().rank(axis=1, pct=True)
    risk = (1 / daily_volatility(w).clip(lower=0.01)).reindex(index=score.index, columns=score.columns)
    long, short = risk.where(score > 1 - QUANTILE), risk.where(score <= QUANTILE)
    target = (long.div(long.sum(axis=1), axis=0).fillna(0) - short.div(short.sum(axis=1), axis=0).fillna(0)) / 2
    return target.mean()
