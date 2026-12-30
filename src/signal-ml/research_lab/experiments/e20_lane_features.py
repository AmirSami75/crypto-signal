#!/usr/bin/env python3
"""E20 feature lane: probe extra feature groups on 4h/6h/8h (and 1h optionally).

All extra features are computed from the existing E20 kline tree
(/var/cs/data/e20/klines/<tf>/<SYM>.parquet) and aligned to the E20 panel
rows by timestamp.  No label information and no future bars are used.

Groups:
  a_cross_section : cs_ret_z, cs_ret_rank, cs_rel_btc_24, cs_breadth_ema20,
                    cs_disp_1, cs_beta_btc_72
  b_1d_context    : d1_ema20_ratio, d1_ema50_ratio, d1_ema20_50_spread,
                    d1_atr_pct, d1_bb_pos, d1_rsi14  (closed 1d bars only)
  c_long_lookback : ret_168, ret_720, range_pos_168, range_pos_720, vol_720,
                    drawdown_720
  d_microstructure: micro_signed_vol_24, micro_clv_24, micro_wick_asym_24,
                    micro_vol_z_24, micro_gap, micro_ret_vol_corr_24
  combo_all       : union of a+b+c+d

Training protocol is IDENTICAL to e20_train_gbdt.py: load_tf_panels(),
equal per-symbol dev sample weights, LightGBM multiclass num_class=3 with the
E19/E15 model-D parameters, early stopping on reuse multi_logloss (patience
50, max 600 rounds), same splits and holdout book (p_TP >= (1+cost_atr)/3,
sequential non-overlap via exit_bar, day-block bootstrap LB95).  Only
num_threads is lowered (default 2) to respect the shared 8-core host.

The holdout vintage (2026-03 -> 2026-11) is the burned E20 exploratory
holdout; this probe is exploratory and does not tune on it.  One look per
candidate set.

Writes only /var/cs/exp/features/results.json (and mirrors per-run JSON there).
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
for candidate in (
    SCRIPT_DIR,
    Path("/var/cs/scripts"),
    Path("/var/cs/code"),
    Path("/var/cs/code/experiments"),
    Path("/var/cs/code/src"),
):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import e20_train_gbdt as g  # noqa: E402
import e20_build_panels as bp  # noqa: E402
from crypto_signal.features.indicators import (  # noqa: E402
    average_true_range,
    bollinger_z_score,
    relative_strength_index,
)

DAY_MS = 86_400_000

GROUPS: dict[str, list[str]] = {
    "a_cross_section": [
        "cs_ret_z",
        "cs_ret_rank",
        "cs_rel_btc_24",
        "cs_breadth_ema20",
        "cs_disp_1",
        "cs_beta_btc_72",
    ],
    "b_1d_context": [
        "d1_ema20_ratio",
        "d1_ema50_ratio",
        "d1_ema20_50_spread",
        "d1_atr_pct",
        "d1_bb_pos",
        "d1_rsi14",
    ],
    "c_long_lookback": [
        "ret_168",
        "ret_720",
        "range_pos_168",
        "range_pos_720",
        "vol_720",
        "drawdown_720",
    ],
    "d_microstructure": [
        "micro_signed_vol_24",
        "micro_clv_24",
        "micro_wick_asym_24",
        "micro_vol_z_24",
        "micro_gap",
        "micro_ret_vol_corr_24",
    ],
}
COMBO_NAME = "combo_all"
COMBO_COLS = [c for cols in GROUPS.values() for c in cols]
ALL_EXTRA_COLS = COMBO_COLS[:]

CANDIDATES: dict[str, list[str]] = {
    "base": [],
    **{k: list(v) for k, v in GROUPS.items()},
    COMBO_NAME: list(COMBO_COLS),
}


def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


def asof_daily(dts: np.ndarray, dvals: np.ndarray, ts: np.ndarray) -> np.ndarray:
    """Closed-daily map: use the daily bar whose open_time <= ts - 1 day.

    A daily bar opening at D closes at D + 1 day.  At a TF bar opening at ts,
    only daily bars with open_time + DAY_MS <= ts are closed and causal.
    """
    target = ts.astype(np.int64) - DAY_MS
    idx = np.searchsorted(dts, target, side="right") - 1
    out = np.full((len(ts), dvals.shape[1]), np.nan, dtype=np.float64)
    ok = idx >= 0
    if ok.any():
        out[ok] = dvals[idx[ok]]
    return out


def build_daily_cache(symbols: list[str], klines_dir: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per-symbol closed-1d features (6 cols) indexed by daily open_time."""
    cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for sym in symbols:
        path = klines_dir / "1d" / f"{sym}.parquet"
        if not path.is_file():
            cache[sym] = (np.zeros(0, dtype=np.int64), np.zeros((0, 6), dtype=np.float64))
            continue
        frame, _ = bp.load_source_frame(path, None)
        dts = frame["open_time"].to_numpy(dtype=np.int64)
        c = frame["close"].astype(float)
        ema20 = c.ewm(span=20, adjust=False).mean()
        ema50 = c.ewm(span=50, adjust=False).mean()
        atr = average_true_range(frame, window=14)
        rsi = relative_strength_index(c, 14) / 100.0
        bb = bollinger_z_score(c, 20)
        vals = np.column_stack(
            [
                (c / ema20 - 1.0).to_numpy(dtype=np.float64),
                (c / ema50 - 1.0).to_numpy(dtype=np.float64),
                (ema20 / ema50 - 1.0).to_numpy(dtype=np.float64),
                (atr / c).to_numpy(dtype=np.float64),
                np.asarray(bb, dtype=np.float64),
                rsi.to_numpy(dtype=np.float64),
            ]
        )
        vals[~np.isfinite(vals)] = np.nan
        cache[sym] = (dts, vals)
    return cache


def build_tf_extras(
    tf: str,
    symbols: list[str],
    klines_dir: Path,
    panels_dir: Path,
    daily_cache: dict[str, tuple[np.ndarray, np.ndarray]],
) -> dict[str, np.ndarray]:
    """Compute all extra columns per symbol on the exact E20 panel ts grid."""
    t0 = time.perf_counter()
    source_tf, rule = bp.TF_SOURCE[tf]
    frames: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        path = klines_dir / source_tf / f"{sym}.parquet"
        if not path.is_file():
            raise FileNotFoundError(f"missing kline source {path}")
        frame, _ = bp.load_source_frame(path, rule)
        frames[sym] = frame
    log(f"  [extras {tf}] loaded {len(frames)} source frames source_tf={source_tf} rule={rule} "
        f"t={time.perf_counter()-t0:.1f}s")

    ret1_series: dict[str, pd.Series] = {}
    ret24_series: dict[str, pd.Series] = {}
    above20_series: dict[str, pd.Series] = {}
    own: dict[str, pd.DataFrame] = {}

    for sym, f in frames.items():
        ts = f["open_time"].to_numpy(dtype=np.int64)
        o = pd.Series(f["open"].to_numpy(dtype=np.float64), index=ts)
        h = pd.Series(f["high"].to_numpy(dtype=np.float64), index=ts)
        l = pd.Series(f["low"].to_numpy(dtype=np.float64), index=ts)
        c = pd.Series(f["close"].to_numpy(dtype=np.float64), index=ts)
        v = pd.Series(f["volume"].to_numpy(dtype=np.float64), index=ts)
        logc = np.log(c.where(c > 0))
        lr1 = logc.diff()
        ema20 = c.ewm(span=20, adjust=False).mean()

        ret1_series[sym] = lr1
        ret24_series[sym] = logc.diff(24)
        above20_series[sym] = (c > ema20).astype(np.float64).where(ema20.notna())

        df = pd.DataFrame(index=ts)
        # ---- group c: longer lookbacks / range / realized vol
        df["ret_168"] = logc.diff(168)
        df["ret_720"] = logc.diff(720)
        lo168 = l.rolling(168, min_periods=168).min()
        hi168 = h.rolling(168, min_periods=168).max()
        df["range_pos_168"] = (c - lo168) / (hi168 - lo168).replace(0, np.nan) - 0.5
        lo720 = l.rolling(720, min_periods=720).min()
        hi720 = h.rolling(720, min_periods=720).max()
        df["range_pos_720"] = (c - lo720) / (hi720 - lo720).replace(0, np.nan) - 0.5
        df["vol_720"] = lr1.rolling(720, min_periods=720).std()
        df["drawdown_720"] = c / c.rolling(720, min_periods=720).max() - 1.0

        # ---- group d: OHLCV microstructure proxies
        rng = (h - l).replace(0, np.nan)
        signed_vol = np.sign(c - o) * v
        df["micro_signed_vol_24"] = (
            signed_vol.rolling(24, min_periods=24).sum()
            / v.rolling(24, min_periods=24).sum().replace(0, np.nan)
        )
        clv = (2.0 * c - h - l) / rng
        df["micro_clv_24"] = clv.rolling(24, min_periods=24).mean()
        hi_body = pd.concat([o, c], axis=1).max(axis=1)
        lo_body = pd.concat([o, c], axis=1).min(axis=1)
        wick_asym = (h - hi_body) - (lo_body - l)
        df["micro_wick_asym_24"] = wick_asym.rolling(24, min_periods=24).mean() / c
        vmean72 = v.rolling(72, min_periods=72).mean()
        df["micro_vol_z_24"] = (v / vmean72.replace(0, np.nan)) - 1.0
        df["micro_gap"] = o / c.shift(1) - 1.0
        logv = np.log1p(v)
        df["micro_ret_vol_corr_24"] = lr1.rolling(24, min_periods=24).corr(logv.diff())

        # ---- group b: closed 1d context
        dts, dvals = daily_cache.get(sym, (np.zeros(0, dtype=np.int64), np.zeros((0, 6))))
        b = asof_daily(dts, dvals, ts) if len(dts) > 0 else np.full((len(ts), 6), np.nan)
        for j, col in enumerate(GROUPS["b_1d_context"]):
            df[col] = b[:, j]

        own[sym] = df

    # ---- group a: cross-sectional breadth/rank/dispersion/relative/beta
    ret1_df = pd.DataFrame(ret1_series)
    ret24_df = pd.DataFrame(ret24_series)
    above_df = pd.DataFrame(above20_series)
    cs_mean = ret1_df.mean(axis=1, skipna=True)
    cs_std = ret1_df.std(axis=1, ddof=0, skipna=True)
    cs_z = ret1_df.sub(cs_mean, axis=0).div(cs_std.replace(0.0, np.nan), axis=0)
    cs_rank = ret1_df.rank(axis=1, pct=True)
    cs_breadth = above_df.mean(axis=1, skipna=True)
    cs_disp = cs_std
    btc = "BTCUSDT"
    if btc not in ret24_df.columns:
        raise RuntimeError(f"{tf}: BTCUSDT missing from panel universe")
    rel24 = ret24_df.sub(ret24_df[btc], axis=0)
    btc_ret1 = ret1_df[btc]

    z_arr = cs_z.to_numpy(dtype=np.float32)
    rank_arr = cs_rank.to_numpy(dtype=np.float32)
    rel_arr = rel24.to_numpy(dtype=np.float32)
    breadth_arr = cs_breadth.to_numpy(dtype=np.float32)
    disp_arr = cs_disp.to_numpy(dtype=np.float32)
    col_index = {c: j for j, c in enumerate(ret1_df.columns)}
    a_index = cs_z.index
    log(f"  [extras {tf}] cross-section built universe={len(col_index)} rows={len(a_index):,} "
        f"t={time.perf_counter()-t0:.1f}s")

    for sym, df in own.items():
        ts = df.index.to_numpy(dtype=np.int64)
        pos = a_index.get_indexer(ts)
        if (pos < 0).any():
            raise RuntimeError(f"{sym}/{tf}: {int((pos < 0).sum())} timestamps not in universe index")
        j = col_index[sym]
        df["cs_ret_z"] = z_arr[pos, j]
        df["cs_ret_rank"] = rank_arr[pos, j]
        df["cs_rel_btc_24"] = rel_arr[pos, j]
        df["cs_breadth_ema20"] = breadth_arr[pos]
        df["cs_disp_1"] = disp_arr[pos]
        sym_lr = ret1_series[sym]
        btc_al = btc_ret1.reindex(ts)
        beta = sym_lr.rolling(72, min_periods=72).cov(btc_al) / btc_al.rolling(
            72, min_periods=72
        ).var().replace(0.0, np.nan)
        df["cs_beta_btc_72"] = beta.to_numpy(dtype=np.float64)

    # ---- align every symbol to its panel ts grid
    aligned: dict[str, np.ndarray] = {}
    for sym, df in own.items():
        panel_ts = np.load(panels_dir / tf / f"{sym}.npz")["ts"].astype(np.int64)
        idx = df.index.get_indexer(panel_ts)
        if (idx < 0).any():
            raise RuntimeError(f"{sym}/{tf}: {int((idx < 0).sum())} panel ts not found in source frame")
        mat = df[ALL_EXTRA_COLS].to_numpy(dtype=np.float32)
        mat[~np.isfinite(mat)] = np.nan
        aligned[sym] = mat[idx]
    log(f"  [extras {tf}] aligned {len(aligned)} symbols to panel rows cols={len(ALL_EXTRA_COLS)} "
        f"t={time.perf_counter()-t0:.1f}s")
    return aligned


def split_extras(
    splits: dict[str, dict],
    symbols: list[str],
    aligned: dict[str, np.ndarray],
    panels_dir: Path,
    tf: str,
) -> dict[str, np.ndarray]:
    """Return per-split [n_rows, n_extra] feature matrices aligned by (symbol, ts)."""
    out: dict[str, np.ndarray] = {}
    panel_ts: dict[str, np.ndarray] = {}
    for sym in symbols:
        panel_ts[sym] = np.load(panels_dir / tf / f"{sym}.npz")["ts"].astype(np.int64)
    n_extra = aligned[symbols[0]].shape[1]
    for name in ("dev", "reuse", "holdout"):
        d = splits[name]
        arr = np.full((d["n"], n_extra), np.nan, dtype=np.float32)
        sym_all = d["symbol"]
        ts_all = d["ts"]
        for si, sym in enumerate(symbols):
            rows = np.flatnonzero(sym_all == si)
            if len(rows) == 0:
                continue
            pts = panel_ts[sym]
            pos = np.searchsorted(pts, ts_all[rows])
            pos = np.clip(pos, 0, len(pts) - 1)
            bad = pts[pos] != ts_all[rows]
            if bad.any():
                raise RuntimeError(f"{tf}/{name}/{sym}: {int(bad.sum())} split rows unmatched in panel")
            arr[rows] = aligned[sym][pos]
        out[name] = arr
    return out


def make_candidate_split(base_d: dict, extra_arr: np.ndarray, col_idx: list[int],
                         base_names: list[str], extra_names: list[str]) -> tuple[dict, list[str]]:
    if not col_idx:
        return base_d, list(base_names) + ["direction"]
    baseX = base_d["X"]
    n = baseX.shape[0]
    n_base = len(base_names)
    # baseX layout from e20_train_gbdt.load_tf_panels: [base features..., direction]
    Xnew = np.empty((n, n_base + len(col_idx) + 1), dtype=np.float32)
    Xnew[:, :n_base] = baseX[:, :n_base]
    Xnew[:, n_base:n_base + len(col_idx)] = extra_arr[:, col_idx]
    Xnew[:, -1] = baseX[:, n_base]
    d = dict(base_d)
    d["X"] = Xnew
    names = list(base_names) + [extra_names[j] for j in col_idx] + ["direction"]
    return d, names


def evaluate_candidate(
    tf: str,
    cand: str,
    col_idx: list[int],
    base_names: list[str],
    extra_names: list[str],
    splits: dict[str, dict],
    extra_by_split: dict[str, np.ndarray],
    n_symbols: int,
    base_ll: dict[str, float],
    params: dict,
) -> dict:
    t0 = time.perf_counter()
    dev, dev_names = make_candidate_split(splits["dev"], extra_by_split["dev"], col_idx, base_names, extra_names)
    reuse, _ = make_candidate_split(splits["reuse"], extra_by_split["reuse"], col_idx, base_names, extra_names)
    holdout, _ = make_candidate_split(splits["holdout"], extra_by_split["holdout"], col_idx, base_names, extra_names)

    res = g.train_model(dev, reuse, dev_names, params)
    booster = res["model"]
    best_iter = int(res["best_iter"])

    evals: dict[str, dict] = {}
    for name in ("reuse", "holdout"):
        d = reuse if name == "reuse" else holdout
        proba = g.predict_chunked(booster, d["X"], best_iter)
        rm = g.row_metrics(proba, d["y"])
        p_tp = proba[:, g.TP_CLASS].astype(np.float32)
        del proba
        entry = {"row": rm, "base_rate_ll": base_ll[name]}
        if name == "holdout":
            entry["book"] = g.evaluate_book(d, p_tp, n_symbols, rm["ece15"])
        evals[name] = entry
        del p_tp
        gc.collect()

    bk = evals["holdout"]["book"]
    rmr = evals["reuse"]["row"]
    rmh = evals["holdout"]["row"]
    out = {
        "tf": tf,
        "candidate": cand,
        "n_extra": len(col_idx),
        "n_features": int(len(base_names) + len(col_idx) + 1),
        "extra_features": [extra_names[j] for j in col_idx],
        "best_iteration": best_iter,
        "fit_s": float(res["fit_s"]),
        "eval_s": float(time.perf_counter() - t0 - res["fit_s"]),
        "runtime_s": float(time.perf_counter() - t0),
        "reuse": {
            "log_loss": rmr["log_loss"],
            "base_rate_ll": base_ll["reuse"],
            "margin": base_ll["reuse"] - rmr["log_loss"],
            "acc": rmr["acc"],
            "ece15": rmr["ece15"],
            "n": rmr["n"],
        },
        "holdout": {
            "log_loss": rmh["log_loss"],
            "base_rate_ll": base_ll["holdout"],
            "margin": base_ll["holdout"] - rmh["log_loss"],
            "acc": rmh["acc"],
            "ece15": rmh["ece15"],
            "n": rmh["n"],
            "book": bk,
        },
        "gate": {
            "lb95_gt_0": bool(bk["lb95"] is not None and bk["lb95"] > 0.0),
            "pf_ge_1_10": bool(isinstance(bk.get("profit_factor"), (int, float))
                               and float(bk["profit_factor"]) >= 1.10),
            "trades_ge_300": bool(int(bk["trades"]) >= 300),
            "ece15_lt_0_02": bool(float(rmh["ece15"]) < 0.02),
        },
    }
    out["gate"]["pass_all"] = bool(all(out["gate"].values()))
    log(f"[{tf} {cand}] LL reuse={rmr['log_loss']:.6f} holdout={rmh['log_loss']:.6f} "
        f"ECE={rmh['ece15']:.6f} trades={bk['trades']} meanR={bk['mean_net_r']} PF={bk['profit_factor']} "
        f"LB95={bk['lb95']} best_iter={best_iter} fit={res['fit_s']:.1f}s")
    del dev, reuse, holdout, booster
    gc.collect()
    return out


def reference_for(tf: str) -> dict | None:
    path = Path("/var/cs/runs") / f"e20_{tf}_lgbm" / "results.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        h = data["holdout"]
        return {
            "log_loss": h["row"]["log_loss"],
            "ece15": h["row"]["ece15"],
            "book": {
                "trades": h["book"]["trades"],
                "mean_net_r": h["book"]["mean_net_r"],
                "profit_factor": h["book"]["profit_factor"],
                "lb95": h["book"]["lb95"],
            },
        }
    except Exception as exc:  # pragma: no cover
        log(f"[warn] could not read reference {path}: {exc}")
        return None


def run_tf(tf: str, panels_dir: Path, klines_dir: Path, num_threads: int,
           candidates: list[str], daily_cache: dict, meta: dict) -> dict:
    t_start = time.perf_counter()
    cuts = meta["split"]["cuts_epoch_ms"]
    reuse_start = int(cuts["reuse_start"])
    holdout_start = int(cuts["holdout_start"])
    base_features = list(meta["features"])
    if len(base_features) != 36:
        raise RuntimeError(f"expected 36 panel features, got {len(base_features)}")

    # symbol order must match e20_train_gbdt.load_tf_panels: sorted panel files,
    # skipping N==0 panels.
    files = sorted((panels_dir / tf).glob("*.npz"))
    symbols: list[str] = []
    for path in files:
        with np.load(path, allow_pickle=False) as z:
            if len(z["ts"]) > 0:
                symbols.append(path.stem)
    log(f"===== E20 feature lane {tf} symbols={len(symbols)} candidates={candidates} "
        f"threads={num_threads} =====")

    log(f"[load {tf}] base panels")
    splits, loader_symbols, n_symbols, full_rows = g.load_tf_panels(
        str(panels_dir), tf, base_features, reuse_start, holdout_start, None
    )
    if loader_symbols != symbols:
        raise RuntimeError(f"{tf}: symbol order mismatch between extras and loader")

    base_ll: dict[str, float] = {}
    for name in ("dev", "reuse", "holdout"):
        ent, _ = g.base_rate_logloss(splits[name]["y"])
        base_ll[name] = ent
        log(f"[base_rate {tf} {name}] ll={ent:.6f}")

    aligned = build_tf_extras(tf, symbols, klines_dir, panels_dir, daily_cache)
    extra_by_split = split_extras(splits, symbols, aligned, panels_dir, tf)
    log(f"[extras {tf}] per-split rows={', '.join(f'{k}:{v.shape[0]}x{v.shape[1]}' for k,v in extra_by_split.items())}")

    params = dict(g.LGBM_PARAMS)
    params["num_threads"] = int(num_threads)
    results: dict[str, dict] = {}
    base_result = None
    for cand in candidates:
        if cand not in CANDIDATES:
            raise ValueError(f"unknown candidate {cand}")
        col_names = CANDIDATES[cand]
        col_idx = [ALL_EXTRA_COLS.index(c) for c in col_names]
        res = evaluate_candidate(
            tf, cand, col_idx, base_features, ALL_EXTRA_COLS,
            splits, extra_by_split, n_symbols, base_ll, params,
        )
        results[cand] = res
        if cand == "base":
            base_result = res

    ref = reference_for(tf)
    repro = None
    if base_result is not None and ref is not None:
        hb = base_result["holdout"]["book"]
        repro = {
            "reference": ref,
            "measured": {
                "log_loss": base_result["holdout"]["log_loss"],
                "ece15": base_result["holdout"]["ece15"],
                "book": {
                    "trades": hb["trades"],
                    "mean_net_r": hb["mean_net_r"],
                    "profit_factor": hb["profit_factor"],
                    "lb95": hb["lb95"],
                },
            },
            "deltas": {
                "log_loss": base_result["holdout"]["log_loss"] - ref["log_loss"],
                "trades": hb["trades"] - ref["book"]["trades"],
                "mean_net_r": hb["mean_net_r"] - ref["book"]["mean_net_r"],
            },
            "reproduced": bool(
                abs(base_result["holdout"]["log_loss"] - ref["log_loss"]) < 1e-4
                and int(hb["trades"]) == int(ref["book"]["trades"])
                and abs(hb["mean_net_r"] - ref["book"]["mean_net_r"]) < 1e-4
            ),
        }
        log(f"[repro {tf}] {json.dumps(repro['deltas'])} reproduced={repro['reproduced']}")

    return {
        "tf": tf,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "symbols": len(symbols),
        "rows": {name: int(splits[name]["n"]) for name in ("dev", "reuse", "holdout")},
        "rows_full": full_rows,
        "base_rate_ll": base_ll,
        "candidates_evaluated": list(candidates),
        "n_candidate_sets": int(len([c for c in candidates if c != "base"])),
        "results": results,
        "baseline_reproduction": repro,
        "runtime_s": float(time.perf_counter() - t_start),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="4h,6h,8h", help="comma-separated timeframes")
    ap.add_argument("--candidates", default="base,a_cross_section,b_1d_context,c_long_lookback,d_microstructure,combo_all")
    ap.add_argument("--num-threads", type=int, default=2)
    ap.add_argument("--panels-dir", default="/var/cs/data/e20/panels")
    ap.add_argument("--klines-dir", default="/var/cs/data/e20/klines")
    ap.add_argument("--out", default="/var/cs/exp/features/results.json")
    args = ap.parse_args()

    panels_dir = Path(args.panels_dir)
    klines_dir = Path(args.klines_dir)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    meta = json.loads((panels_dir / "feature_columns.json").read_text(encoding="utf-8"))

    tfs = [t.strip() for t in args.tf.split(",") if t.strip()]
    candidates = [c.strip() for c in args.candidates.split(",") if c.strip()]

    # Build the daily (1d) feature cache once over the union of panel symbols.
    all_symbols = sorted({p.stem for tf in tfs for p in (panels_dir / tf).glob("*.npz")})
    t0 = time.perf_counter()
    daily_cache = build_daily_cache(all_symbols, klines_dir)
    log(f"daily cache ready symbols={len(daily_cache)} t={time.perf_counter()-t0:.1f}s")

    if out_path.is_file():
        try:
            doc = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:
            doc = {}
    else:
        doc = {}
    doc.setdefault("lane", "features")
    doc.setdefault("protocol", {
        "script": "e20_lane_features.py",
        "base_model": "e20_train_gbdt.py LightGBM multiclass 3-class, E19/E15 model-D params",
        "splits": meta["split"],
        "early_stopping": {"metric": "reuse multi_logloss", "patience": g.EARLY_STOPPING_ROUNDS,
                           "max_rounds": g.NUM_BOOST_ROUND},
        "book_rule": "p_TP(side) >= p_star = (1 + cost_atr)/3; sequential non-overlap via exit_bar; day-block bootstrap LB95",
        "holdout_note": "2026-03..2026-11 is the burned E20 exploratory holdout; no tuning on holdout",
        "groups": GROUPS,
    })
    doc["created_utc"] = datetime.now(timezone.utc).isoformat()
    doc.setdefault("results_by_tf", {})

    run_t0 = time.perf_counter()
    for tf in tfs:
        tf_doc = run_tf(tf, panels_dir, klines_dir, args.num_threads, candidates, daily_cache, meta)
        doc["results_by_tf"][tf] = tf_doc
        doc["runtime_s_total"] = float(time.perf_counter() - run_t0)
        tmp = out_path.with_name(out_path.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        os.replace(tmp, out_path)
        log(f"[write] {out_path} tf={tf} runtime={tf_doc['runtime_s']:.1f}s")
    log(f"[done] total runtime={time.perf_counter()-run_t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
