"""E22: which coins beat the others over the next week, instead of "will this coin rise".

Every earlier experiment timed one symbol at a time with a 2/1 ATR bracket. Here each day ranks the liquid
perps against each other, buys the best fifth, shorts the worst fifth and holds seven days, so the market's own
direction mostly cancels and costs are paid on a weekly move rather than a 5m one.

Fixed before the first run, not tuned afterwards:
  universe  top 100 by trailing 30d median quote volume, listed >= 60 days, known at the decision
  label     rank of the 7d open-to-open return, entered at the next day's open
  books     lgbm and ridge (walk-forward, refit every 90d, 7d purge), plus three no-fit rules as yardsticks
  cost      7 bps per unit traded; 14 bps is the stress case
  PASS      a model's net Sharpe >= 1 at 7 bps, its 95% block-bootstrap lower bound > 0, still > 0 at 14 bps,
            positive in most calendar years, and better than the best yardstick

Run from src/signal-ml:  python -m research_lab.experiments.e22_cross_section [DAILY_DIR]
DAILY_DIR holds SYMBOL.parquet (date, open, high, low, close, quote_volume, funding). Without it the local 1h
CSVs are used: ~45 coins picked with hindsight and almost no funding, a pipeline check and not evidence.
"""
from __future__ import annotations

import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HOLD, TOP_N, MIN_AGE, REFIT, QUANTILE = 7, 100, 60, 90, 0.2
MIN_NAMES, MIN_TRAIN_DAYS = 20, 180
COST = 7e-4
NOT_COINS = {"DEMOUSDT", "UUSDT", "USDCUSDT", "BUSDUSDT", "FDUSDUSDT", "TUSDUSDT", "XAUTUSDT", "PAXGUSDT"}
LGBM = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=500, feature_fraction=0.6,
            bagging_fraction=0.7, bagging_freq=1, lambda_l2=10.0, seed=42, verbose=-1, num_threads=8)

Wide = dict[str, pd.DataFrame]


def load_local(root: Path) -> Wide:
    frames = {}
    for path in sorted(root.glob("*_1h.csv")):
        symbol = path.name.removesuffix("_1h.csv")
        raw = pd.read_csv(path, usecols=["timestamp", "open", "high", "low", "close", "quote_volume"])
        raw.index = pd.to_datetime(raw.pop("timestamp"), utc=True, format="mixed")
        day = raw.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last", "quote_volume": "sum"})
        day["funding"] = np.nan
        funding = root / f"{symbol}_funding.csv"
        if funding.exists():
            f = pd.read_csv(funding)
            f.index = pd.to_datetime(f.funding_time, utc=True, format="mixed")
            day["funding"] = f.funding_rate.resample("1D").sum()
        frames[symbol] = day[raw.close.resample("1D").size() == 24]  # a part day is not a daily bar
    return widen(frames)


def load_daily(root: Path) -> Wide:
    return widen({p.stem: pd.read_parquet(p).set_index("date") for p in sorted(root.glob("*.parquet"))})


def widen(frames: dict[str, pd.DataFrame]) -> Wide:
    frames = {s: f[f.quote_volume > 0] for s, f in frames.items() if s not in NOT_COINS}  # settled contracts print flat bars
    days = pd.date_range(min(f.index[0] for f in frames.values() if len(f)), max(f.index[-1] for f in frames.values() if len(f)))
    return {c: pd.DataFrame({s: f[c] for s, f in frames.items()}).reindex(days)
            for c in ("open", "high", "low", "close", "quote_volume", "funding")}


def universe(w: Wide) -> pd.DataFrame:
    liquid = w["quote_volume"].rolling(30, min_periods=30).median()
    liquid = liquid.where(w["close"].notna() & (w["close"].notna().cumsum() >= MIN_AGE))
    return liquid.rank(axis=1, ascending=False) <= TOP_N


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
    member = universe(w)
    return {k: v.where(member).rank(axis=1, pct=True) - 0.5 for k, v in out.items()}  # compared within the day only


def daily_returns(w: Wide) -> pd.DataFrame:
    """Return of holding from this day's open to the next; a delisted coin's last day ends at its close."""
    return (w["open"].shift(-1).fillna(w["close"]) / w["open"] - 1).where(w["open"].notna())


def label(w: Wide, member: pd.DataFrame) -> pd.DataFrame:
    grown = np.log1p(daily_returns(w)).fillna(0).cumsum()
    forward = (grown.shift(-HOLD) - grown).where(member)  # days t+1 .. t+HOLD
    forward.iloc[-HOLD - 1:] = np.nan
    return forward.rank(axis=1, pct=True) - 0.5


def walk_forward(x: pd.DataFrame, y: pd.Series, days: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """Refit every REFIT days on labels that had fully resolved before the block starts."""
    when = x.index.get_level_values(0)
    filled = x.fillna(0.0)
    scores: dict[str, list[pd.Series]] = {"lgbm": [], "ridge": []}
    for start in range(MIN_TRAIN_DAYS, len(days), REFIT):
        block = when.isin(days[start:start + REFIT])
        past = (when < days[start] - pd.DateOffset(days=HOLD + 1)) & y.notna().values
        model = lgb.train(LGBM, lgb.Dataset(x[past], y[past]), 200)
        scores["lgbm"].append(pd.Series(model.predict(x[block]), x.index[block]))
        a = filled[past].to_numpy()
        coef = np.linalg.solve(a.T @ a + 0.01 * len(a) * np.eye(a.shape[1]), a.T @ y[past].to_numpy())
        scores["ridge"].append(pd.Series(filled[block].to_numpy() @ coef, x.index[block]))
    return {k: pd.concat(v) for k, v in scores.items()}


def targets(score: pd.DataFrame, w: Wide) -> pd.DataFrame:
    """Weights decided at each close: a dollar-neutral book of HOLD overlapping daily tranches."""
    rank = score.rank(axis=1, pct=True)
    risk = 1 / np.log(w["close"]).diff().rolling(30, min_periods=20).std().clip(lower=0.01)
    long, short = risk.where(rank > 1 - QUANTILE), risk.where(rank <= QUANTILE)
    target = (long.div(long.sum(axis=1), axis=0).fillna(0) - short.div(short.sum(axis=1), axis=0).fillna(0)) / 2
    return target.rolling(HOLD, min_periods=1).mean()


def book(score: pd.DataFrame, w: Wide) -> pd.DataFrame:
    """Daily gross, turnover and funding of holding those weights."""
    held = targets(score, w).shift(1).fillna(0)  # decided at a close, traded at the next open
    ret = daily_returns(w)
    held = held.where(ret.notna(), 0.0)
    out = pd.DataFrame({"gross": (held * ret.fillna(0)).sum(axis=1), "turnover": held.diff().abs().sum(axis=1),
                        "funding": -(held * w["funding"].fillna(0)).sum(axis=1), "btc": ret["BTCUSDT"]})
    return out[score.notna().any(axis=1).shift(1, fill_value=False)]


def sharpe(x: np.ndarray) -> float:
    return float(np.mean(x) / np.std(x) * np.sqrt(365)) if np.std(x) > 0 else 0.0


def report(name: str, b: pd.DataFrame, ic: pd.Series) -> dict:
    net = b.gross + b.funding - COST * b.turnover
    rng, n, size = np.random.default_rng(42), len(net), 20
    picks = (rng.integers(n, size=(4000, n // size + 1, 1)) + np.arange(size)).reshape(4000, -1)[:, :n] % n
    draws = net.to_numpy()[picks]
    low, high = np.quantile(draws.mean(1) / draws.std(1) * np.sqrt(365), [0.025, 0.975])
    equity = (1 + net).cumprod()
    return {"book": name, "days": n, "rank_ic": ic.mean(), "gross_sh": sharpe(b.gross), "net_sh": sharpe(net),
            "low": low, "high": high, "stress_sh": sharpe(net - COST * b.turnover), "ann_net": net.mean() * 365,
            "max_dd": (equity / equity.cummax() - 1).min(), "turnover": b.turnover.mean(),
            "btc_beta": np.cov(net, b.btc.fillna(0))[0, 1] / b.btc.var(),
            "years": " ".join(f"{y}:{sharpe(v):+.1f}" for y, v in net.groupby(net.index.year))}


def main(root: str | None = None) -> pd.DataFrame:
    w = load_daily(Path(root)) if root else load_local(Path("data"))
    member = universe(w)
    days = w["close"].index[member.sum(axis=1) >= MIN_NAMES]
    feats = features(w)
    y_wide = label(w, member)
    x = pd.DataFrame({k: v.loc[days].where(member.loc[days]).stack(future_stack=True) for k, v in feats.items()})
    x = x[member.loc[days].stack(future_stack=True).reindex(x.index).to_numpy()]
    y = y_wide.loc[days].stack(future_stack=True).reindex(x.index)
    print(f"{w['close'].shape[1]} coins, {days[0].date()}..{days[-1].date()}, "
          f"{member.loc[days].sum(axis=1).median():.0f} ranked per day, {len(x):,} rows, funding on {x.funding_3.notna().mean():.0%}")

    scores = walk_forward(x, y, days)
    tested = scores["lgbm"].index
    scores |= {"rule: momentum 28d": x.mom_28[tested], "rule: reversal 7d": -x.mom_7[tested], "rule: low vol": -x.vol_30[tested],
               "placebo": pd.Series(np.random.default_rng(0).random(len(tested)), tested)}
    if x.funding_30.notna().mean() > 0.5:
        scores["rule: low funding"] = -x.funding_30[tested]
    rows = []
    for name, s in scores.items():
        wide = s.unstack().reindex(index=w["close"].index, columns=w["close"].columns)
        rows.append(report(name, book(wide, w), wide.corrwith(y_wide, axis=1, method="spearman").dropna()))
    table = pd.DataFrame(rows).set_index("book")
    print(table.to_string(float_format=lambda v: f"{v:.3f}"))
    return table


if __name__ == "__main__":
    main(*sys.argv[1:2])
