"""Tries to break the 28d momentum yardstick that beat both E22 models. Exploratory: it was one of four rules
seen on this data, so nothing here can confirm it; it can only show that it is fragile.

Run from src/signal-ml:  python -m research_lab.experiments.e22_momentum_check data/e22_daily
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.experiments import e22_cross_section as e22


def main(root: str) -> None:
    w = e22.load_daily(Path(root))
    log, start = np.log(w["close"]), "2020-10-10"
    vol = log.diff().rolling(30, min_periods=20).std()

    def net(k=28, hold=7, top=100, late=0, scale=True, cost=e22.COST, quantile=0.2, data=w):
        e22.HOLD, e22.TOP_N, e22.QUANTILE = hold, top, quantile
        score = (log.diff(k) / vol if scale else log.diff(k)).where(e22.universe(w)).shift(late)
        b = e22.book(score.loc[start:].reindex(log.index), data)
        return b.gross + b.funding - cost * b.turnover

    def show(name, x):
        eq = (1 + x).cumprod()
        print(f"{name:34s} {e22.sharpe(x):6.2f} ann {x.mean() * 365:6.1%} dd {(eq / eq.cummax() - 1).min():6.1%}  since 2022 {e22.sharpe(x['2022':]):5.2f}")

    base = net()
    show("base", base)
    for k in (7, 14, 21, 35, 42, 60, 90):
        show(f"lookback {k}d", net(k=k))
    for h in (1, 3, 14, 28):
        show(f"hold {h}d", net(hold=h))
    for n in (30, 50, 200):
        show(f"top {n} coins", net(top=n))
    show("best/worst tenth", net(quantile=0.1))
    show("not divided by volatility", net(scale=False))
    show("one day late", net(late=1))
    show("30 bps cost", net(cost=30e-4))
    show("without funding", net(data=w | {"funding": w["funding"] * 0}))
    show("without its 10 best days", base.drop(base.nlargest(10).index))

    e22.HOLD, e22.TOP_N, e22.QUANTILE = 7, 100, 0.2
    score = (log.diff(28) / vol).where(e22.universe(w)).loc[start:]
    rank, ret = score.rank(axis=1, pct=True), e22.daily_returns(w).loc[start:]
    risk = 1 / vol.clip(lower=0.01).loc[start:]
    every = risk.where(rank.notna())
    held = lambda r: (r.div(r.sum(axis=1), axis=0).fillna(0).rolling(7, min_periods=1).mean().shift(1) * ret.fillna(0)).sum(axis=1)
    show("winners minus all coins", held(risk.where(rank > 0.8)) - held(every))
    show("all coins minus losers", held(every) - held(risk.where(rank <= 0.2)))
    show("winners only, long", held(risk.where(rank > 0.8)))
    print("mean 7d return by momentum fifth, %:", {
        int(q): round(float(v) * 100, 2) for q, v in
        (np.exp((np.log1p(ret).fillna(0).cumsum().shift(-7) - np.log1p(ret).fillna(0).cumsum())) - 1)
        .where(rank.notna()).iloc[:-8].stack().groupby(np.ceil(rank * 5).stack()).mean().items()})

    # What the best of k worthless rules would show over the same number of days.
    rng, n = np.random.default_rng(0), len(base)
    null = rng.normal(0, np.sqrt(365 / n), (100_000, 7))
    print(f"chance that the best of 4 / 7 worthless rules reaches {e22.sharpe(base):.2f}:",
          [round(float((null[:, :k].max(1) >= e22.sharpe(base)).mean()), 3) for k in (4, 7)])


if __name__ == "__main__":
    main(sys.argv[1])
