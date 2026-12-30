#!/usr/bin/env python3
"""E20 GBDT baseline (LightGBM) on the E20 panel npz files.

For each timeframe in --tf (default 1h,4h,1d; all = 12 TFs; or comma list):
  * load every /var/cs/data/e20/panels/<TF>/*.npz (both sides, 2 rows per bar);
    features = the 36 panel features + direction (+1 long / -1 short) as the
    37th feature; target = 3-class (SL=0, timeout=1, TP=2); label == -2 rows
    dropped; equal per-symbol sample weights on dev (mean 1). Optional
    --max-dev-rows / --max-reuse-rows / --max-holdout-rows caps subsample a
    split deterministically per symbol (proportional allocation, uniform
    random rows); 0 = no cap;
  * splits strictly by ts (epoch ms): dev < reuse_start, reuse in
    [reuse_start, holdout_start), holdout >= holdout_start;
  * LightGBM multiclass num_class=3 with E19/E15 model-D parameters,
    num_threads=8, early stopping on reuse multiclass log loss (patience 50);
  * row metrics (log loss, accuracy, ECE15 of p_TP, Brier, macro-F1) and
    empirical class base-rate log loss on reuse and holdout;
  * holdout book with p_TP(side) >= p_star = (1 + cost_atr) / 3, sequential
    non-overlapping per symbol via exit_bar, day-block bootstrap LB95
    (2,000 resamples, seed 20261227);
  * TensorBoard scalars + config.json + results.json under
    /var/cs/runs/e20_<tf>_lgbm (model.txt as well).

Only writes under the run directory.
"""
from __future__ import annotations

import argparse
import gc
import glob
import json
import math
import os
import time
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
from torch.utils.tensorboard import SummaryWriter

PANELS_DEFAULT = "/var/cs/data/e20/panels"
RUNS_DEFAULT = "/var/cs/runs"

SEED = 20261227
N_BOOT = 2000
TP_CLASS = 2
DAY_MS = 86_400_000
NUM_BOOST_ROUND = 600
EARLY_STOPPING_ROUNDS = 50

LGBM_PARAMS = {
    "objective": "multiclass",
    "num_class": 3,
    "metric": "multi_logloss",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 20,
    "lambda_l2": 0.0,
    "feature_fraction": 1.0,
    "bagging_fraction": 1.0,
    "bagging_freq": 0,
    "max_bin": 255,
    "seed": SEED,
    "deterministic": True,
    "num_threads": 8,
    "verbosity": -1,
}

SPLIT_NAMES = ("dev", "reuse", "holdout")


def mem_status_mb() -> tuple[float, float]:
    rss = peak = float("nan")
    with open("/proc/self/status", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("VmRSS:"):
                rss = int(line.split()[1]) / 1024.0
            elif line.startswith("VmHWM:"):
                peak = int(line.split()[1]) / 1024.0
    return rss, peak


def avail_mb() -> float:
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
    return 0.0


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def base_rate_logloss(y: np.ndarray) -> tuple[float, list[float]]:
    n = len(y)
    counts = np.bincount(y.astype(np.int64), minlength=3).astype(np.float64)
    rates = counts / max(n, 1)
    ent = float(-sum(p * math.log(p) for p in rates if p > 0.0))
    return ent, [float(p) for p in rates]


def ece_equal_width(p: np.ndarray, y: np.ndarray, n_bins: int = 15) -> float:
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = len(p)
    if n == 0:
        return float("nan")
    bins = np.minimum((p * n_bins).astype(np.int64), n_bins - 1)
    ece = 0.0
    for k in range(n_bins):
        mask = bins == k
        cnt = int(mask.sum())
        if cnt:
            ece += cnt / n * abs(float(p[mask].mean()) - float(y[mask].mean()))
    return float(ece)


def macro_f1(y_true: np.ndarray, y_pred: np.ndarray, n_classes: int = 3) -> float:
    f1s = []
    for c in range(n_classes):
        tp = int(np.sum((y_true == c) & (y_pred == c)))
        fp = int(np.sum((y_true != c) & (y_pred == c)))
        fn = int(np.sum((y_true == c) & (y_pred != c)))
        denom = 2 * tp + fp + fn
        f1s.append(2.0 * tp / denom if denom else 0.0)
    return float(sum(f1s) / n_classes)


def row_metrics(proba: np.ndarray, y: np.ndarray) -> dict:
    proba = np.asarray(proba, dtype=np.float64)
    y = np.asarray(y, dtype=np.int64)
    n = len(y)
    rows = np.arange(n)
    p_true = proba[rows, y]
    ll = float(-np.mean(np.log(np.clip(p_true, 1e-15, 1.0))))
    p_tp = proba[:, TP_CLASS].astype(np.float64)
    y_tp = (y == TP_CLASS).astype(np.float64)
    brier_tp = float(np.mean((p_tp - y_tp) ** 2))
    onehot = np.zeros_like(proba)
    onehot[rows, y] = 1.0
    brier_multi = float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))
    ece = ece_equal_width(p_tp, y_tp, 15)
    pred = np.argmax(proba, axis=1)
    return {
        "n": int(n),
        "log_loss": ll,
        "acc": float((pred == y).mean()),
        "ece15": ece,
        "brier_tp": brier_tp,
        "brier_multi": brier_multi,
        "macro_f1": macro_f1(y, pred, 3),
        "mean_p_tp": float(p_tp.mean()),
        "tp_rate": float(y_tp.mean()),
    }


def equal_symbol_weights(symbol: np.ndarray, n_symbols: int) -> np.ndarray:
    counts = np.bincount(symbol.astype(np.int64), minlength=n_symbols).astype(np.float64)
    with np.errstate(divide="ignore"):
        w = 1.0 / counts[symbol]
    w *= len(symbol) / w.sum()
    return w


def predict_chunked(booster, X: np.ndarray, best_iter: int, chunk: int = 100_000) -> np.ndarray:
    n = X.shape[0]
    out = np.empty((n, 3), dtype=np.float32)
    for start in range(0, n, chunk):
        end = min(start + chunk, n)
        out[start:end] = booster.predict(X[start:end], num_iteration=best_iter).astype(np.float32)
    return out


def summarize_trades(r: np.ndarray, trade_day: np.ndarray, day_min: int, day_max: int) -> dict:
    n = len(r)
    if n == 0:
        return {"trades": 0, "win_rate": None, "mean_net_r": None, "profit_factor": None,
                "total_net_r": 0.0, "lb95": None, "days_with_trades": 0, "n_days": int(day_max - day_min + 1)}
    pos = float(r[r > 0].sum())
    neg = float(r[r < 0].sum())
    if neg < 0:
        pf = pos / abs(neg)
    else:
        pf = "inf" if pos > 0 else "n/a"
    n_days = int(day_max - day_min + 1)
    if n_days <= 0:
        n_days = 1
    sums = np.zeros(n_days, dtype=np.float64)
    cnts = np.zeros(n_days, dtype=np.int64)
    di = np.clip(trade_day - day_min, 0, n_days - 1)
    np.add.at(sums, di, r)
    np.add.at(cnts, di, 1)
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, n_days, size=(N_BOOT, n_days))
    boot_sums = sums[pick].sum(axis=1)
    boot_cnts = cnts[pick].sum(axis=1)
    valid = boot_cnts > 0
    lb = float(np.percentile(boot_sums[valid] / boot_cnts[valid], 2.5)) if valid.any() else None
    return {
        "trades": int(n),
        "win_rate": float((r > 0).mean()),
        "mean_net_r": float(r.mean()),
        "profit_factor": (float(pf) if isinstance(pf, float) else pf),
        "total_net_r": float(r.sum()),
        "lb95": lb,
        "days_with_trades": int((cnts > 0).sum()),
        "n_days": n_days,
    }


def evaluate_book(d: dict, p_tp: np.ndarray, n_symbols: int, ece15: float) -> dict:
    """Sequential non-overlapping per-symbol book on a split.

    A row fires when p_TP(side) >= p_star = (1 + cost_atr) / 3. When both
    sides fire on the same bar, the higher p_TP wins (ties -> long). After a
    trade opens at bar t, skip events with ts <= ts[exit_bar] (the exit index
    must have passed).
    """
    r_list: list[float] = []
    day_list: list[int] = []
    long_cnt = 0
    short_cnt = 0
    side_all = d["side"]
    ts_all = d["ts"]
    r_net_all = d["r_net"]
    cost_all = d["cost_atr"]
    exit_ts_all = d["exit_ts"]
    sym_all = d["symbol"]
    p_star_all = ((1.0 + cost_all) / 3.0).astype(np.float32)
    fire_all = p_tp >= p_star_all
    for s in range(n_symbols):
        idx = np.flatnonzero(sym_all == s)
        if len(idx) == 0:
            continue
        f = idx[fire_all[idx]]
        if len(f) == 0:
            continue
        ts_f = ts_all[f]
        p_f = p_tp[f]
        side_f = side_all[f]
        order = np.lexsort((side_f, -p_f, ts_f))
        f = f[order]
        ts_f = ts_f[order]
        keep = np.concatenate(([True], ts_f[1:] != ts_f[:-1]))
        f = f[keep]
        ts_u = ts_f[keep]
        pos = 0
        ne = len(f)
        while pos < ne:
            row = int(f[pos])
            r = float(r_net_all[row])
            if not math.isfinite(r):
                raise ValueError(f"non-finite r_net for trade row {row}")
            r_list.append(r)
            day_list.append(int(ts_u[pos] // DAY_MS))
            if side_all[row] == 0:
                long_cnt += 1
            else:
                short_cnt += 1
            exit_ts = int(exit_ts_all[row])
            pos = int(np.searchsorted(ts_u, exit_ts, side="right"))
    r_arr = np.asarray(r_list, dtype=np.float64)
    day_arr = np.asarray(day_list, dtype=np.int64)
    day_min = int(ts_all.min() // DAY_MS)
    day_max = int(ts_all.max() // DAY_MS)
    res = summarize_trades(r_arr, day_arr, day_min, day_max)
    res.update({
        "long_trades": int(long_cnt),
        "short_trades": int(short_cnt),
        "ece15": float(ece15),
        "day_min": int(day_min),
        "day_max": int(day_max),
    })
    return res


def allocate_rows(counts: np.ndarray, cap: int) -> np.ndarray:
    """Allocate a row cap across symbols proportionally (largest remainder)."""
    counts = np.asarray(counts, dtype=np.int64)
    total = int(counts.sum())
    if cap <= 0 or total <= cap:
        return counts.copy()
    raw = counts.astype(np.float64) * (float(cap) / float(total))
    keep = np.floor(raw).astype(np.int64)
    rem = int(cap - int(keep.sum()))
    if rem > 0:
        frac = raw - keep
        for idx in np.argsort(-frac, kind="stable"):
            if rem <= 0:
                break
            if keep[idx] < counts[idx]:
                keep[idx] += 1
                rem -= 1
    return keep


def load_tf_panels(panels_dir: str, tf: str, features: list[str],
                   reuse_start: int, holdout_start: int,
                   caps: dict | None = None):
    """Load panels, optionally subsampling each split to its row cap.

    Pass 1 reads only ts/labels to count resolved rows per symbol/split.
    Pass 2 reads features and keeps a deterministic per-symbol random subset
    (seeded by SEED, split, symbol) sized by proportional allocation of the
    cap. Rows keep their original (symbol, side, time) order; when a split is
    under its cap the arrays are identical to the uncapped loader.
    """
    caps = caps or {}
    cap_by_split = {name: int(caps.get(name, 0) or 0) for name in SPLIT_NAMES}
    t0 = time.perf_counter()
    panel_dir = os.path.join(panels_dir, tf)
    files = sorted(glob.glob(os.path.join(panel_dir, "*.npz")))
    if not files:
        raise FileNotFoundError(f"no panels in {panel_dir}")
    n_feat = len(features)
    n_files = len(files)

    # ---- pass 1: counts per symbol/split from labels + ts only
    symbols: list[str] = []
    entries: list[tuple[str, int]] = []
    full_counts = {name: [] for name in SPLIT_NAMES}
    for path in files:
        sym = os.path.splitext(os.path.basename(path))[0]
        with np.load(path, allow_pickle=False) as z:
            ts = z["ts"].astype(np.int64)
            n_bar = len(ts)
            if n_bar == 0:
                continue
            sym_idx = len(symbols)
            symbols.append(sym)
            entries.append((path, sym_idx))
            c_split = {name: 0 for name in SPLIT_NAMES}
            for lab_key in ("label_long", "label_short"):
                lab = z[lab_key].astype(np.int8)
                mask = lab != -2
                if not mask.any():
                    continue
                ts_s = ts[mask]
                c_split["dev"] += int(np.count_nonzero(ts_s < reuse_start))
                c_split["reuse"] += int(np.count_nonzero((ts_s >= reuse_start) & (ts_s < holdout_start)))
                c_split["holdout"] += int(np.count_nonzero(ts_s >= holdout_start))
            for name in SPLIT_NAMES:
                full_counts[name].append(c_split[name])
    print(f"  [count {tf}] symbols={len(symbols)} files={n_files} "
          f"full_rows dev/reuse/holdout="
          f"{sum(full_counts['dev']):,}/{sum(full_counts['reuse']):,}/{sum(full_counts['holdout']):,} "
          f"t={time.perf_counter()-t0:.1f}s", flush=True)

    keep = {name: allocate_rows(np.asarray(full_counts[name], dtype=np.int64), cap_by_split[name])
            for name in SPLIT_NAMES}
    for name in SPLIT_NAMES:
        print(f"  [cap {tf} {name}] full={sum(full_counts[name]):,} kept={int(keep[name].sum()):,} "
              f"cap={cap_by_split[name]}", flush=True)

    # ---- pass 2: load features/labels for the selected rows
    acc = {name: {k: [] for k in ("X", "y", "symbol", "ts", "side", "r_net", "cost_atr", "exit_ts")}
           for name in SPLIT_NAMES}
    for fi, (path, sym_idx) in enumerate(entries, 1):
        if not any(int(keep[name][sym_idx]) > 0 for name in SPLIT_NAMES):
            continue
        with np.load(path, allow_pickle=False) as z:
            ts = z["ts"].astype(np.int64)
            n_bar = len(ts)
            Xbar = z["X"]
            cost = z["cost_atr"].astype(np.float32)
            sides = []
            for side, lab_key, r_key, ex_key in (
                (0, "label_long", "r_net_long", "exit_bar_long"),
                (1, "label_short", "r_net_short", "exit_bar_short"),
            ):
                lab = z[lab_key].astype(np.int8)
                mask = lab != -2
                if not mask.any():
                    sides.append(None)
                    continue
                pos_res = np.flatnonzero(mask)
                ts_res = ts[mask]
                split_pos = {
                    "dev": np.flatnonzero(ts_res < reuse_start),
                    "reuse": np.flatnonzero((ts_res >= reuse_start) & (ts_res < holdout_start)),
                    "holdout": np.flatnonzero(ts_res >= holdout_start),
                }
                sides.append({
                    "side": side,
                    "pos_res": pos_res,
                    "ts_res": ts_res,
                    "y_res": (lab[mask].astype(np.int8) + 1).astype(np.int8),
                    "rnet_res": z[r_key].astype(np.float32)[mask],
                    "cost_res": cost[mask],
                    "exbar_res": z[ex_key].astype(np.int64)[mask],
                    "split_pos": split_pos,
                })
            for split_idx, name in enumerate(SPLIT_NAMES):
                k = int(keep[name][sym_idx])
                if k <= 0:
                    continue
                side_arrays = []
                lens = []
                for sd in sides:
                    if sd is None:
                        side_arrays.append(None)
                        lens.append(0)
                    else:
                        loc = sd["split_pos"][name]
                        side_arrays.append(loc)
                        lens.append(len(loc))
                total_cand = int(sum(lens))
                if total_cand == 0:
                    continue
                if k >= total_cand:
                    sel = np.arange(total_cand, dtype=np.int64)
                else:
                    rng = np.random.default_rng([SEED, split_idx, sym_idx])
                    sel = rng.choice(total_cand, size=k, replace=False)
                    sel.sort()
                cnt = int(len(sel))
                bounds = np.cumsum([0] + lens)
                chunks = []
                for si in range(2):
                    if side_arrays[si] is None or lens[si] == 0:
                        continue
                    msk = (sel >= bounds[si]) & (sel < bounds[si + 1])
                    if msk.any():
                        chunks.append((si, sel[msk] - bounds[si]))
                Xs = np.empty((cnt, n_feat + 1), dtype=np.float32)
                y_out = np.empty(cnt, dtype=np.int8)
                ts_out = np.empty(cnt, dtype=np.int64)
                side_out = np.empty(cnt, dtype=np.int8)
                rnet_out = np.empty(cnt, dtype=np.float32)
                cost_out = np.empty(cnt, dtype=np.float32)
                exit_ts_out = np.empty(cnt, dtype=np.int64)
                cursor = 0
                for si, loc_idx in chunks:
                    sd = sides[si]
                    n = len(loc_idx)
                    res_idx = side_arrays[si][loc_idx]
                    pos_full = sd["pos_res"][res_idx]
                    ex = sd["exbar_res"][res_idx]
                    if np.any((ex < 0) | (ex >= n_bar)):
                        raise ValueError(f"{path} side={si}: exit_bar out of range")
                    rnet = sd["rnet_res"][res_idx]
                    if not np.all(np.isfinite(rnet)):
                        raise ValueError(f"{path} side={si}: non-finite r_net on resolved labels")
                    sl = slice(cursor, cursor + n)
                    Xs[sl, :n_feat] = Xbar[pos_full].astype(np.float32)
                    Xs[sl, n_feat] = 1.0 if si == 0 else -1.0
                    y_out[sl] = sd["y_res"][res_idx]
                    ts_out[sl] = sd["ts_res"][res_idx]
                    side_out[sl] = si
                    rnet_out[sl] = rnet
                    cost_out[sl] = sd["cost_res"][res_idx]
                    exit_ts_out[sl] = ts[ex]
                    cursor += n
                a = acc[name]
                a["X"].append(Xs)
                a["y"].append(y_out)
                a["symbol"].append(np.full(cnt, sym_idx, dtype=np.int16))
                a["ts"].append(ts_out)
                a["side"].append(side_out)
                a["r_net"].append(rnet_out)
                a["cost_atr"].append(cost_out)
                a["exit_ts"].append(exit_ts_out)
        if fi % 25 == 0 or fi == len(entries):
            print(f"  [load {tf}] {fi}/{len(entries)} files symbols={len(symbols)} "
                  f"t={time.perf_counter()-t0:.1f}s", flush=True)

    splits: dict[str, dict] = {}
    for name in SPLIT_NAMES:
        a = acc[name]
        if not a["X"]:
            raise RuntimeError(f"{tf} {name}: no rows")
        d = {
            "X": np.ascontiguousarray(np.concatenate(a["X"], axis=0)),
            "y": np.concatenate(a["y"]),
            "symbol": np.concatenate(a["symbol"]),
            "ts": np.concatenate(a["ts"]),
            "side": np.concatenate(a["side"]),
            "r_net": np.concatenate(a["r_net"]),
            "cost_atr": np.concatenate(a["cost_atr"]),
            "exit_ts": np.concatenate(a["exit_ts"]),
        }
        d["n"] = int(len(d["y"]))
        splits[name] = d
        print(f"  [split {tf} {name}] rows={d['n']:,} classes={np.bincount(d['y'].astype(np.int64), minlength=3).tolist()}",
              flush=True)
    n_symbols = len(symbols)
    for name in SPLIT_NAMES:
        splits[name]["n_symbols"] = n_symbols
    full_rows = {name: int(sum(full_counts[name])) for name in SPLIT_NAMES}
    print(f"[data {tf}] symbols={n_symbols} files={n_files} "
          f"rows dev/reuse/holdout={splits['dev']['n']:,}/{splits['reuse']['n']:,}/{splits['holdout']['n']:,} "
          f"(full {full_rows['dev']:,}/{full_rows['reuse']:,}/{full_rows['holdout']:,}) "
          f"load_t={time.perf_counter()-t0:.1f}s mem={mem_status_mb()[0]:.0f}MB", flush=True)
    return splits, symbols, n_symbols, full_rows


def train_model(dev: dict, reuse: dict, feature_names: list[str], params: dict) -> dict:
    w = equal_symbol_weights(dev["symbol"], dev["n_symbols"])
    dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
    dtrain = lgb.Dataset(dev["X"], label=dev["y"], weight=w, feature_name=feature_names, params=dparams)
    dvalid = lgb.Dataset(reuse["X"], label=reuse["y"], reference=dtrain, feature_name=feature_names, params=dparams)
    evals: dict = {}
    t0 = time.perf_counter()
    booster = lgb.train(
        params, dtrain, num_boost_round=NUM_BOOST_ROUND,
        valid_sets=[dvalid], valid_names=["reuse"],
        callbacks=[lgb.record_evaluation(evals), lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=True),
                   lgb.log_evaluation(25)],
    )
    fit_s = time.perf_counter() - t0
    best_iter = int(booster.best_iteration or booster.current_iteration())
    val_curve = [float(v) for v in evals["reuse"]["multi_logloss"]]
    val_ll = val_curve[best_iter - 1]
    try:
        booster.free_dataset()
    except Exception:
        pass
    del dtrain, dvalid, w
    gc.collect()
    print(f"[fit] dev_rows={dev['n']:,} trees={best_iter} fit={fit_s:.1f}s reuse_ll={val_ll:.6f} "
          f"mem={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB", flush=True)
    return {"model": booster, "best_iter": best_iter, "fit_s": fit_s, "val_ll": val_ll,
            "val_curve": val_curve, "rows_used": int(dev["n"])}


def run_timeframe(tf: str, panels_dir: str, runs_dir: str, meta: dict, meta_path: str,
                  caps: dict | None = None, num_threads: int = 8) -> dict:
    t_start = time.perf_counter()
    features = list(meta["features"])
    feature_names = features + ["direction"]
    cuts = meta["split"]["cuts_epoch_ms"]
    reuse_start = int(cuts["reuse_start"])
    holdout_start = int(cuts["holdout_start"])
    horizon = int(meta["horizon_by_tf"][tf])
    params = dict(LGBM_PARAMS)
    params["num_threads"] = int(num_threads)
    caps = caps or {"dev": 0, "reuse": 0, "holdout": 0}
    run_name = f"e20_{tf}_lgbm"
    run_dir = os.path.join(runs_dir, run_name)
    os.makedirs(run_dir, exist_ok=True)
    print(f"\n===== E20 GBDT {tf} start {iso_now()} run={run_name} threads={num_threads} "
          f"caps={caps} avail={avail_mb():.0f}MB =====", flush=True)

    splits, symbols, n_symbols, full_rows = load_tf_panels(panels_dir, tf, features, reuse_start, holdout_start, caps)
    dev, reuse, holdout = splits["dev"], splits["reuse"], splits["holdout"]

    base_ll: dict[str, float] = {}
    base_rates: dict[str, list[float]] = {}
    for name in SPLIT_NAMES:
        ent, rates = base_rate_logloss(splits[name]["y"])
        base_ll[name] = ent
        base_rates[name] = rates
        print(f"[base_rate {tf} {name}] ll={ent:.6f} rates={[round(x, 5) for x in rates]}", flush=True)

    res = train_model(dev, reuse, feature_names, params)
    booster = res["model"]
    best_iter = res["best_iter"]

    eval_results: dict[str, dict] = {}
    for name in ("reuse", "holdout"):
        d = splits[name]
        proba = predict_chunked(booster, d["X"], best_iter)
        rm = row_metrics(proba, d["y"])
        p_tp = proba[:, TP_CLASS].astype(np.float32)
        del proba
        entry = {"row": rm, "base_rate_ll": base_ll[name], "class_rates": base_rates[name]}
        if name == "holdout":
            book = evaluate_book(d, p_tp, n_symbols, rm["ece15"])
            entry["book"] = book
            print(f"[eval {tf} holdout] LL={rm['log_loss']:.6f} baseLL={base_ll[name]:.6f} "
                  f"acc={rm['acc']:.4f} ECE15={rm['ece15']:.6f} trades={book['trades']} "
                  f"win={book['win_rate']} meanR={book['mean_net_r']} PF={book['profit_factor']} "
                  f"LB95={book['lb95']}", flush=True)
        else:
            print(f"[eval {tf} reuse] LL={rm['log_loss']:.6f} baseLL={base_ll[name]:.6f} "
                  f"acc={rm['acc']:.4f} ECE15={rm['ece15']:.6f}", flush=True)
        eval_results[name] = entry
        del p_tp
        gc.collect()

    # Drop split matrices now that evaluation is done (keep metadata/rows counts)
    rows_counts = {name: int(splits[name]["n"]) for name in SPLIT_NAMES}
    class_counts = {name: [int(x) for x in np.bincount(splits[name]["y"].astype(np.int64), minlength=3)]
                    for name in SPLIT_NAMES}
    del splits, dev, reuse, holdout
    gc.collect()

    elapsed = time.perf_counter() - t_start
    rss, peak = mem_status_mb()
    config = {
        "experiment_id": f"E20-{tf}-lgbm",
        "tf": tf,
        "run_name": run_name,
        "model_kind": "lightgbm_multiclass",
        "feature_columns": feature_names,
        "n_features": len(feature_names),
        "direction_feature": "+1 long / -1 short (37th feature)",
        "model_params": params,
        "num_boost_round_max": NUM_BOOST_ROUND,
        "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
        "early_stopping_metric": "reuse multi_logloss",
        "best_iteration": best_iter,
        "class_encoding": {"0": "-1 SL first", "1": "0 timeout", "2": "+1 TP first"},
        "label_spec": meta.get("label_spec"),
        "horizon_bars": horizon,
        "split_cuts_epoch_ms": {"reuse_start": reuse_start, "holdout_start": holdout_start},
        "split_definition": meta.get("split", {}).get("definition"),
        "sample_weight": "equal per-symbol weights, normalized mean 1, dev rows only",
        "decision_rule": "p_TP(side) >= p_star = (1 + cost_atr)/3; sequential non-overlapping per symbol via exit_bar",
        "seed": SEED,
        "nboot": N_BOOT,
        "num_threads": params["num_threads"],
        "row_caps": {name: int(caps.get(name, 0) or 0) for name in SPLIT_NAMES},
        "rows_full": full_rows,
        "subsampled": {name: bool(rows_counts[name] < full_rows[name]) for name in SPLIT_NAMES},
        "subsampling": ("if a split exceeds its cap, deterministic per-symbol uniform random row "
                        "subset (rng seeded [SEED, split_idx, sym_idx]) with proportional allocation "
                        "of the cap by resolved rows; rows keep original order; holdout book/eval "
                        "metrics are computed on the sampled rows"),
        "evaluation_subset": ("validated exit_bar range and finite r_net on selected rows only "
                              "when subsampled"),
        "panels_dir": panels_dir,
        "metadata_path": meta_path,
        "symbols": len(symbols),
        "symbol_names": symbols,
        "rows": rows_counts,
        "class_counts": class_counts,
        "base_rate_ll": base_ll,
        "base_class_rates": base_rates,
    }
    results = {
        "experiment_id": f"E20-{tf}-lgbm",
        "tf": tf,
        "run_name": run_name,
        "created_utc": iso_now(),
        "symbols": len(symbols),
        "rows": rows_counts,
        "class_counts": class_counts,
        "base_rate_ll": base_ll,
        "base_class_rates": base_rates,
        "model": {
            "best_iteration": best_iter,
            "fit_s": res["fit_s"],
            "rows_used": res["rows_used"],
            "val_ll_reuse": res["val_ll"],
            "params": params,
            "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
        },
        "rows_full": full_rows,
        "row_caps": {name: int(caps.get(name, 0) or 0) for name in SPLIT_NAMES},
        "subsampled": {name: bool(rows_counts[name] < full_rows[name]) for name in SPLIT_NAMES},
        "reuse": eval_results["reuse"],
        "holdout": eval_results["holdout"],
        "runtime_s": elapsed,
        "peak_mem_mb": peak,
        "rss_end_mb": rss,
    }
    bk_g = eval_results["holdout"]["book"]
    ece_h = eval_results["holdout"]["row"]["ece15"]
    gate = {
        "lb95_gt_0": bool(bk_g["lb95"] is not None and bk_g["lb95"] > 0.0),
        "pf_ge_1_10": bool(isinstance(bk_g.get("profit_factor"), (int, float))
                           and float(bk_g["profit_factor"]) >= 1.10),
        "trades_ge_300": bool(int(bk_g["trades"]) >= 300),
        "ece15_lt_0_02": bool(float(ece_h) < 0.02),
    }
    gate["pass_all"] = bool(all(gate.values()))
    results["gate"] = gate

    with open(os.path.join(run_dir, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=True)
        fh.write("\n")
    with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, ensure_ascii=True)
        fh.write("\n")
    try:
        booster.save_model(os.path.join(run_dir, "model.txt"))
    except Exception as e:
        print(f"[warn] model save failed: {e}", flush=True)

    writer = SummaryWriter(run_dir)
    writer.add_text("config", json.dumps(config, indent=1), 0)
    writer.add_text("results", json.dumps(results, indent=1), 0)
    for step, v in enumerate(res["val_curve"], 1):
        writer.add_scalar("logloss/reuse_iter", v, step)
    rm_r = eval_results["reuse"]["row"]
    rm_h = eval_results["holdout"]["row"]
    bk = eval_results["holdout"]["book"]
    scalars = {
        "logloss/reuse": rm_r["log_loss"],
        "logloss/holdout": rm_h["log_loss"],
        "logloss/reuse_base_rate": base_ll["reuse"],
        "logloss/holdout_base_rate": base_ll["holdout"],
        "logloss/reuse_margin": base_ll["reuse"] - rm_r["log_loss"],
        "logloss/holdout_margin": base_ll["holdout"] - rm_h["log_loss"],
        "accuracy/reuse": rm_r["acc"],
        "accuracy/holdout": rm_h["acc"],
        "ece15/reuse": rm_r["ece15"],
        "ece15/holdout": rm_h["ece15"],
        "model/best_iteration": best_iter,
        "model/fit_s": res["fit_s"],
        "data/rows_dev": rows_counts["dev"],
        "data/rows_reuse": rows_counts["reuse"],
        "data/rows_holdout": rows_counts["holdout"],
        "book/holdout_trades": bk["trades"],
        "book/holdout_win_rate": bk["win_rate"],
        "book/holdout_mean_net_r": bk["mean_net_r"],
        "book/holdout_lb95": bk["lb95"],
        "book/holdout_total_net_r": bk["total_net_r"],
        "book/holdout_ece15": bk["ece15"],
    }
    if isinstance(bk.get("profit_factor"), (int, float)):
        scalars["book/holdout_profit_factor"] = bk["profit_factor"]
    for k, v in scalars.items():
        if v is None or (isinstance(v, float) and not math.isfinite(v)):
            continue
        writer.add_scalar(k, float(v), 0)
    for k, v in bk.items():
        if k.startswith("gate_"):
            writer.add_scalar(f"book/holdout_{k}", float(bool(v)), 0)
    for k, v in results.get("gate", {}).items():
        writer.add_scalar(f"gate/{k}", float(bool(v)), 0)
    writer.flush()
    writer.close()
    print(f"[done {tf}] run={run_name} best_iter={best_iter} fit={res['fit_s']:.1f}s "
          f"elapsed={elapsed:.1f}s peak={peak:.0f}MB avail={avail_mb():.0f}MB", flush=True)
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="1h,4h,1d",
                    help="comma-separated timeframes (e.g. 2h,6h,8h,12h,30m,15m,5m,3m,1m) "
                         "or all = 1h,4h,1d,2h,6h,8h,12h,30m,15m,5m,3m,1m")
    ap.add_argument("--max-dev-rows", type=int, default=0,
                    help="cap on dev rows (0 = no cap); per-symbol uniform subsample if exceeded")
    ap.add_argument("--max-reuse-rows", type=int, default=0,
                    help="cap on reuse rows (0 = no cap)")
    ap.add_argument("--max-holdout-rows", type=int, default=0,
                    help="cap on holdout rows (0 = no cap)")
    ap.add_argument("--num-threads", type=int, default=8)
    ap.add_argument("--panels-dir", default=PANELS_DEFAULT)
    ap.add_argument("--runs-dir", default=RUNS_DEFAULT)
    args = ap.parse_args()
    all_tfs = ["1h", "4h", "1d", "2h", "6h", "8h", "12h", "30m", "15m", "5m", "3m", "1m"]
    if args.tf.strip().lower() == "all":
        tf_list = list(all_tfs)
    else:
        tf_list = [t.strip() for t in args.tf.split(",") if t.strip()]
        bad = [t for t in tf_list if t not in all_tfs]
        if bad:
            ap.error(f"unknown timeframe(s): {bad}")
    caps = {
        "dev": int(args.max_dev_rows),
        "reuse": int(args.max_reuse_rows),
        "holdout": int(args.max_holdout_rows),
    }
    meta_path = os.path.join(args.panels_dir, "feature_columns.json")
    with open(meta_path, encoding="utf-8") as fh:
        meta = json.load(fh)
    for tf in tf_list:
        run_timeframe(tf, args.panels_dir, args.runs_dir, meta, meta_path,
                      caps=caps, num_threads=args.num_threads)
        gc.collect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
