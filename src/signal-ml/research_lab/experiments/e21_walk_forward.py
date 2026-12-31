"""E21 expanding walk-forward on E20 panels. Run in a new results directory."""
from pathlib import Path
import sys
import json

import numpy as np
import pandas as pd

DAY = 86400000
CUTS = [pd.Timestamp(d, tz="UTC").value // 10**6 for d in
        ("2026-03-01", "2026-06-01", "2026-09-01", "2026-12-01")]


def masks(ts, exits, start, end, gap=2 * DAY):
    """E20 timestamps denote bar opens. Purge exits, then leave a full horizon gap."""
    valid = start - 90 * DAY
    if gap < 0 or start >= end or np.any(exits <= ts):
        raise ValueError("invalid event times or gap")
    train = (ts < valid) & (exits < valid - gap)
    tune = (ts >= valid) & (ts < start) & (exits < start - gap)
    # Test membership uses signal time only. Carry the book over fold boundaries.
    return train, tune, (ts >= start) & (ts < end)


def book(rows):
    fired = rows[rows.p_tp >= (1 + rows.cost_atr) / 3]
    fired = fired.sort_values(["symbol", "ts", "p_tp", "side"],
                              ascending=[True, True, False, True])
    keep = []
    busy = {}
    for r in fired.itertuples():
        if r.ts > busy.get(r.symbol, -1):
            keep.append(r.Index)
            busy[r.symbol] = r.exit_ts
    return fired.loc[keep].sort_values("ts")


def run(tf, root=Path("/var/cs")):
    sys.path.insert(0, str(root / "exp/features"))
    import e20_lane_features as lane
    g = lane.g
    panels = root / "data/e20/panels"
    meta = json.loads((panels / "feature_columns.json").read_text())
    features = meta["features"]
    cuts = meta["split"]["cuts_epoch_ms"]
    splits, symbols, n, _ = g.load_tf_panels(
        str(panels), tf, features, cuts["reuse_start"], cuts["holdout_start"], None)
    klines = root / "data/e20/klines"
    daily = lane.build_daily_cache(symbols, klines)
    aligned = lane.build_tf_extras(tf, symbols, klines, panels, daily)
    extras = lane.split_extras(splits, symbols, aligned, panels, tf)
    keys = ["ts", "exit_ts", "symbol", "side", "cost_atr", "r_net", "y"]
    data = {k: np.concatenate([d[k] for d in splits.values()]) for k in keys}
    x = np.concatenate([d["X"] for d in splits.values()])
    extra = np.concatenate([extras[k] for k in splits])
    for candidate in ("base", "d_microstructure"):
        cols = [lane.ALL_EXTRA_COLS.index(c) for c in lane.CANDIDATES[candidate]]
        matrix, names = lane.make_candidate_split(
            {"X": x}, extra, cols, features, lane.ALL_EXTRA_COLS)
        predictions = []
        for fold, (start, end) in enumerate(zip(CUTS, CUTS[1:]), 1):
            train, tune, test = masks(data["ts"], data["exit_ts"], start, end)
            def subset(mask):
                return dict(X=matrix["X"][mask], y=data["y"][mask],
                            symbol=data["symbol"][mask], n_symbols=n, n=int(mask.sum()))
            result = g.train_model(subset(train), subset(tune), names, dict(g.LGBM_PARAMS))
            p = g.predict_chunked(result["model"], matrix["X"][test], result["best_iter"])
            frame = pd.DataFrame({k: data[k][test] for k in keys})
            frame["symbol"] = np.asarray(symbols)[frame.symbol]
            frame[["p_sl", "p_to", "p_tp"]] = p
            frame["fold"] = fold
            predictions.append(frame)
            print(tf, candidate, fold, train.sum(), tune.sum(), test.sum(), result["best_iter"])
        rows = pd.concat(predictions, ignore_index=True)
        rows.to_parquet(f"{tf}_{candidate}.parquet", index=False)
        trades = book(rows)
        print(tf, candidate, trades.groupby("fold").r_net.agg(["size", "mean"]))


if __name__ == "__main__":
    for timeframe in sys.argv[1:] or ["8h", "6h", "4h"]:
        run(timeframe)
