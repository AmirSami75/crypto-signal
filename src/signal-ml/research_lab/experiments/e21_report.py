"""Summarize six E21 books. No fitting or threshold selection."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research_lab.experiments.e21_walk_forward import CUTS, DAY, book


def intervals(trades, block=7, draws=20000):
    """Circular calendar blocks, same sampling across books, including idle days."""
    days = np.arange(CUTS[0] // DAY, CUTS[-1] // DAY)
    daily = trades.groupby(trades.ts // DAY).r_net.agg(["sum", "size"])
    daily = daily.reindex(days, fill_value=0)
    n = len(days)
    rng = np.random.default_rng(42)
    means = []
    for offset in range(0, draws, 500):
        batch = min(500, draws - offset)
        starts = rng.integers(n, size=(batch, (n + block - 1) // block, 1))
        idx = (starts + np.arange(block)).reshape(batch, -1)[:, :n] % n
        counts = daily["size"].values[idx].sum(1)
        totals = daily["sum"].values[idx].sum(1)
        means.extend(totals[counts > 0] / counts[counts > 0])
    if not means:
        return [np.nan] * 3
    return np.quantile(means, [.025, .975, .025 / 6])


def summary(path):
    rows = pd.read_parquet(path)
    if rows.duplicated(["symbol", "ts", "side"]).any():
        raise ValueError("duplicate event")
    if not rows.ts.between(CUTS[0], CUTS[-1], inclusive="left").all():
        raise ValueError("outside test period")
    trades = book(rows)
    trades.to_csv(path.with_suffix(".csv"), index=False)
    r = trades.r_net.astype(float)
    loss = -r[r < 0].sum()
    low, high, adjusted = intervals(trades)
    ll = -np.log(rows[["p_sl", "p_to", "p_tp"]].values[
        np.arange(len(rows)), rows.y.to_numpy()].clip(1e-12)).mean()
    errors = rows.p_tp.astype(float) - (rows.y == 2).astype(float)
    ece = errors.groupby((rows.p_tp.astype(float) * 15).astype(int).clip(upper=14)).sum().abs().sum() / len(rows)
    pf = r[r > 0].sum()/loss if loss else np.nan
    passed = len(r) >= 300 and pf >= 1.10 and low > 0 and ece < .02
    totals = trades.groupby("symbol").r_net.sum()
    best = totals.idxmax() if len(totals) else None
    return dict(model=path.stem, trades=len(r), mean=r.mean(),
                pf=pf, ece15=ece, passed=passed,
                low=low, high=high, low_six=adjusted, logloss=ll,
                **{f"fold{i}": r[trades.fold == i].mean() for i in (1, 2, 3)},
                top_symbol=best, ex_top=r[trades.symbol != best].mean(),
                short_share=(trades.side == 1).mean(),
                ex_oct=r[pd.to_datetime(trades.ts, unit="ms").dt.month != 10].mean())


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    table = pd.DataFrame([summary(folder / f"{tf}_{model}.parquet")
                          for tf in ("8h", "6h", "4h")
                          for model in ("base", "d_microstructure")])
    table.to_csv(folder / "summary.csv", index=False)
    print(table.round(5).to_string(index=False))
