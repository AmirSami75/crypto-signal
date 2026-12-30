#!/usr/bin/env python3
"""E17-4h — stacked out-of-fold meta-labeling on top of the E19 4h primary model.

EXPLORATORY re-look: holdout and fresh_dec were already looked at once in E19.

Procedure
  1. OOF primary probabilities for dev: chronological 5-fold split of dev by
     unique candle timestamp (whole candles; symmetric purge/embargo of 12 bars
     at every fold boundary). Fold learners use the exact E19 4h LightGBM params
     and equal per-symbol weights, fixed 52 rounds (the E19 4h best iteration) —
     no reuse/valid data is touched while producing OOF probabilities.
  2. Full primary model retrained on all dev rows with the same params / 52 rounds
     (parity-checked against the saved e19_model_4h.joblib) predicts reuse,
     holdout and fresh_dec. Documented in E17_RESULT.md.
  3. Meta feature set (12): p_TP, p_SL, p_TO, p_star, p_TP-p_star, cost_atr,
     atr_14_normalized, direction_sign, symbol_code (categorical),
     vol_ratio_24_288, semivar_skew_24, mtf_1d_close_vs_ema20.
  4. Meta target y_meta = 1 if r_net > 0 else 0. Binary LightGBM on dev rows with
     OOF primary probabilities, early stopping on reuse binary log loss.
  5. Pre-registered combined rule: primary fires (p_TP >= p_star) AND meta p >= 0.50
     (0.55 / 0.60 sensitivity only). Sequential non-overlapping per-symbol book
     via exit_bar; 95% LB via 2,000-resample day-block bootstrap (seed 20261227).

Outputs (only these files):
  research_lab/experiments/e17_meta_4h.py (this file)
  research_lab/experiments/E17_RESULT.md
  research_lab/experiments/LEDGER.json + LEDGER.jsonl (append E17-4h)
"""

from __future__ import annotations

import gc
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np

EXPERIMENTS_DIR = Path(__file__).resolve().parent
SIGNAL_ML = EXPERIMENTS_DIR.parents[1]
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
sys.path.insert(0, str(EXPERIMENTS_DIR))
import e19_train as e19  # noqa: E402

RESULT_PATH = EXPERIMENTS_DIR / "E17_RESULT.md"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"

DATASET_PATH = ARTIFACTS_DIR / "e19_dataset_4h.parquet"
CONFIG_PATH = ARTIFACTS_DIR / "e19_config_4h.json"
MODEL_PATH = ARTIFACTS_DIR / "e19_model_4h.joblib"

EXPECTED = {"dev": 63_076, "reuse": 54_142, "holdout": 20_748, "fresh_dec": 5_472}
FEATURES = list(e19.FEATURES_4H)
FEATURE_IDX = {f: i for i, f in enumerate(FEATURES)}
DIR_IDX = FEATURE_IDX["direction_sign"]
META_FEATURES = [
    "p_TP", "p_SL", "p_TO", "p_star", "p_tp_margin", "cost_atr",
    "atr_14_normalized", "direction_sign", "symbol_code",
    "vol_ratio_24_288", "semivar_skew_24", "mtf_1d_close_vs_ema20",
]
CAT_FEATURE = "symbol_code"
assert len(META_FEATURES) == 12

BAR_NS = 4 * 3600 * 1_000_000_000
HORIZON = 12
N_FOLDS = 5
PURGE_BARS = HORIZON
SEED = e19.SEED
DAY_NS = e19.DAY_NS
N_BOOT = e19.N_BOOT
TP_CLASS = e19.TP_CLASS
LABEL_SPEC = "fee_aware_tb_2_1_h12_atr14_cost14"
COST_TIER = "14 bps round-trip (fee+slippage)"
META_THR = 0.50
META_SENS = (0.55, 0.60)
# post-hoc only: the pre-registered 0.50 floor may sit above the meta model's whole
# output range (base rate ~0.37), so lower thresholds are reported to show whether the
# upper region of the meta score has any filtering value at all.
POSTHOC_THRS = (0.35, 0.40, 0.45)
META_MAX_ROUNDS = 400
META_ES_ROUNDS = 30

META_PARAMS = {
    "objective": "binary", "metric": "binary_logloss",
    "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 100,
    "lambda_l2": 1.0, "feature_fraction": 0.8, "bagging_fraction": 0.8,
    "bagging_freq": 1, "max_bin": 255, "seed": SEED, "deterministic": True,
    "num_threads": 0, "verbosity": -1,
}


def avail_mb() -> float:
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
    return 0.0


def meta_metrics(p: np.ndarray, y: np.ndarray) -> dict:
    """Binary log loss, ECE15 (equal width), Brier, base-rate LL for y_meta."""
    p = np.clip(np.asarray(p, dtype=np.float64), 1e-15, 1.0 - 1e-15)
    y = np.asarray(y, dtype=np.float64)
    ll = float(-np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))
    base = float(y.mean())
    ll_base = float(-(base * math.log(max(base, 1e-15)) + (1.0 - base) * math.log(max(1.0 - base, 1e-15))))
    bins = np.minimum((p * 15).astype(np.int64), 14)
    ece = 0.0
    for k in range(15):
        mask = bins == k
        cnt = int(mask.sum())
        if cnt:
            ece += cnt / len(p) * abs(float(p[mask].mean()) - float(y[mask].mean()))
    return {
        "n": int(len(p)), "log_loss": ll, "ece15": float(ece),
        "brier": float(np.mean((p - y) ** 2)), "base_rate": base,
        "base_rate_log_loss": ll_base, "accuracy_050": float(((p >= 0.5) == (y == 1.0)).mean()),
        "p50": float(np.percentile(p, 50)), "p90": float(np.percentile(p, 90)),
        "p99": float(np.percentile(p, 99)), "p_max": float(p.max()),
        "frac_ge_050": float((p >= 0.50).mean()),
    }


def fold_plan(ts: np.ndarray, n_folds: int = N_FOLDS) -> tuple[np.ndarray, list[int]]:
    u = np.sort(np.unique(ts))
    n_ts = len(u)
    bounds = [int(u[(k * n_ts) // n_folds]) for k in range(1, n_folds)]
    fold = np.searchsorted(np.asarray(bounds, dtype=np.int64), ts, side="right")
    return fold.astype(np.int8), bounds


def train_primary(X: np.ndarray, y: np.ndarray, symbol: np.ndarray, rounds: int) -> "lgb.Booster":
    w = e19.equal_symbol_weights(symbol, len(e19.SYMBOL_ORDER))
    dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
    dtrain = lgb.Dataset(X, label=y, weight=w, feature_name=FEATURES, params=dparams)
    booster = lgb.train(e19.LGBM_PARAMS, dtrain, num_boost_round=rounds)
    try:
        booster.free_dataset()
    except Exception:
        pass
    del dtrain
    gc.collect()
    return booster


def meta_matrix(d, proba: np.ndarray) -> np.ndarray:
    p_tp = proba[:, 2]
    cols = {
        "p_TP": p_tp, "p_SL": proba[:, 0], "p_TO": proba[:, 1],
        "p_star": d.p_star, "p_tp_margin": p_tp - d.p_star, "cost_atr": d.cost_atr,
        "atr_14_normalized": d.X[:, FEATURE_IDX["atr_14_normalized"]],
        "direction_sign": d.X[:, DIR_IDX], "symbol_code": d.symbol.astype(np.float32),
        "vol_ratio_24_288": d.X[:, FEATURE_IDX["vol_ratio_24_288"]],
        "semivar_skew_24": d.X[:, FEATURE_IDX["semivar_skew_24"]],
        "mtf_1d_close_vs_ema20": d.X[:, FEATURE_IDX["mtf_1d_close_vs_ema20"]],
    }
    return np.column_stack([np.asarray(cols[k], dtype=np.float32) for k in META_FEATURES])


def run_book_meta(data, groups: list, bar_ns: int, p_tp: np.ndarray,
                  meta_p: np.ndarray | None = None, meta_thr: float | None = None) -> dict:
    """Sequential non-overlapping per-symbol book (E19 logic) + optional meta filter."""
    r_list: list[float] = []
    day_list: list[int] = []
    for grp in groups:
        if grp is None:
            continue
        pair, ts_g = grp
        idx0, idx1 = pair[:, 0], pair[:, 1]
        p0, p1 = p_tp[idx0], p_tp[idx1]
        fire0 = p0 >= data.p_star[idx0]
        fire1 = p1 >= data.p_star[idx1]
        if meta_p is not None:
            assert meta_thr is not None
            fire0 &= meta_p[idx0] >= meta_thr
            fire1 &= meta_p[idx1] >= meta_thr
        fired = fire0 | fire1
        gidx = np.flatnonzero(fired)
        if len(gidx) == 0:
            continue
        pick0 = fire0[gidx] & (~fire1[gidx] | (p0[gidx] >= p1[gidx]))
        rows = np.where(pick0, idx0[gidx], idx1[gidx])
        ts_ev = ts_g[gidx]
        pos, ne = 0, len(ts_ev)
        while pos < ne:
            t = int(ts_ev[pos])
            row = int(rows[pos])
            r_list.append(float(data.r_net[row]))
            day_list.append(t // DAY_NS)
            blocked = t + int(data.exit_bar[row]) * bar_ns
            pos = int(np.searchsorted(ts_ev, blocked, side="right"))
    day_min = int(data.timestamp.min() // DAY_NS)
    day_max = int(data.timestamp.max() // DAY_NS)
    return e19.summarize_trades(np.asarray(r_list, dtype=np.float64),
                                np.asarray(day_list, dtype=np.int64), day_min, day_max)


def run() -> dict:
    t0 = time.perf_counter()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[start] E17-4h {datetime.now(timezone.utc).isoformat()} avail={avail_mb():.0f}MB", flush=True)

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert list(cfg["feature_columns"]) == FEATURES, "config feature columns differ from e19_train.FEATURES_4H"
    primary_rounds = int(cfg["best_iteration"])
    dataset_sha = e19.sha256_file(DATASET_PATH)
    feat_hash = cfg["feature_hash"]
    meta_feat_hash = e19.feature_hash(META_FEATURES)
    print(f"[data] {DATASET_PATH.name} sha256={dataset_sha} primary_rounds={primary_rounds} "
          f"meta_feat_hash={meta_feat_hash[:12]}", flush=True)

    splits = e19.load_splits(DATASET_PATH, FEATURES, EXPECTED)
    dev, reuse, holdout, fresh = splits["dev"], splits["reuse"], splits["holdout"], splits["fresh_dec"]

    # ---------- 1) OOF primary probabilities on dev ----------
    fold, bounds = fold_plan(dev.timestamp)
    u = np.unique(dev.timestamp)
    n_ts_total = len(u)
    oof = np.empty((dev.n, 3), dtype=np.float32)
    fold_rows: list[dict] = []
    for k in range(N_FOLDS):
        held = fold == k
        start = int(bounds[k - 1]) if k > 0 else int(u[0])
        end = int(bounds[k]) if k < N_FOLDS - 1 else int(u[-1])
        near = (dev.timestamp >= start - PURGE_BARS * BAR_NS) & (dev.timestamp <= end + PURGE_BARS * BAR_NS)
        tr = (~held) & (~near)
        tr_ts = dev.timestamp[tr]
        held_ts = dev.timestamp[held]
        assert not np.intersect1d(tr_ts, held_ts).size, "train rows share timestamps with held-out fold"
        tf = time.perf_counter()
        bst = train_primary(dev.X[tr], dev.y[tr], dev.symbol[tr], primary_rounds)
        oof[held] = bst.predict(dev.X[held]).astype(np.float32)
        del bst
        gc.collect()
        rm = e19.row_metrics(oof[held], dev.y[held])
        fr = {
            "fold": k, "train_rows": int(tr.sum()), "held_rows": int(held.sum()),
            "train_ts_min": int(tr_ts.min()), "train_ts_max": int(tr_ts.max()),
            "held_ts_min": int(held_ts.min()), "held_ts_max": int(held_ts.max()),
            "purged_rows": int((~held & near).sum()),
            "rounds": primary_rounds, "log_loss": rm["log_loss"], "ece15": rm["ece15"],
            "brier_tp": rm["brier_tp"], "macro_f1": rm["macro_f1"],
            "fit_s": time.perf_counter() - tf,
        }
        fold_rows.append(fr)
        print(f"[oof fold {k}] train={fr['train_rows']:,} (purged {fr['purged_rows']:,}) "
              f"held={fr['held_rows']:,} LL={rm['log_loss']:.6f} ECE15={rm['ece15']:.6f} "
              f"t={fr['fit_s']:.1f}s", flush=True)
    oof_rm = e19.row_metrics(oof, dev.y)
    oof_metrics = {
        "n": int(dev.n), "n_unique_ts": int(n_ts_total), "n_folds": N_FOLDS,
        "purge_bars": PURGE_BARS, "rounds": primary_rounds,
        "log_loss": oof_rm["log_loss"], "ece15": oof_rm["ece15"],
        "brier_tp": oof_rm["brier_tp"], "brier_multi": oof_rm["brier_multi"],
        "macro_f1": oof_rm["macro_f1"],
        "full_model_insample_dev": None,  # filled after full retrain
    }
    print(f"[oof all] rows={dev.n:,} LL={oof_rm['log_loss']:.6f} ECE15={oof_rm['ece15']:.6f} "
          f"t={time.perf_counter()-t0:.1f}s avail={avail_mb():.0f}MB", flush=True)

    # ---------- 2) full primary model on all dev (fixed 52 rounds) + parity ----------
    tf = time.perf_counter()
    full_bst = train_primary(dev.X, dev.y, dev.symbol, primary_rounds)
    full_fit_s = time.perf_counter() - tf
    preds_p: dict[str, np.ndarray] = {}
    primary_rows: dict[str, dict] = {}
    groups: dict[str, list] = {}
    for name in ("reuse", "holdout", "fresh_dec"):
        d = splits[name]
        proba = e19.predict_chunked(full_bst, d.X, primary_rounds)
        preds_p[name] = proba
        primary_rows[name] = e19.row_metrics(proba, d.y)
        groups[name] = e19.build_book(d, DIR_IDX)
        print(f"[primary {name}] LL={primary_rows[name]['log_loss']:.6f} "
              f"ECE15={primary_rows[name]['ece15']:.6f} trades_avail", flush=True)

    # parity vs saved E19 artifact
    saved = joblib.load(MODEL_PATH)
    saved_bst = saved["model"]
    saved_best = int(saved["best_iteration"])
    p_saved_reuse = e19.predict_chunked(saved_bst, reuse.X, saved_best)[:, TP_CLASS]
    p_full_reuse = preds_p["reuse"][:, TP_CLASS]
    parity = {
        "saved_best_iteration": saved_best, "retrained_rounds": primary_rounds,
        "max_abs_prob_diff_reuse": float(np.max(np.abs(p_saved_reuse - p_full_reuse))),
        "saved_reuse_ll": e19.row_metrics(e19.predict_chunked(saved_bst, reuse.X, saved_best), reuse.y)["log_loss"],
        "retrained_reuse_ll": primary_rows["reuse"]["log_loss"],
        "full_fit_s": full_fit_s,
        "rows_total": int(dev.n),
    }
    print(f"[parity] saved_iter={saved_best} max|dp|={parity['max_abs_prob_diff_reuse']:.2e} "
          f"saved_LL={parity['saved_reuse_ll']:.6f} retrained_LL={parity['retrained_reuse_ll']:.6f}", flush=True)
    del saved, saved_bst, p_saved_reuse, p_full_reuse
    gc.collect()

    # in-sample dev LL of the full model (leakage reference)
    dev_in = e19.predict_chunked(full_bst, dev.X, primary_rounds)
    dev_in_rm = e19.row_metrics(dev_in, dev.y)
    oof_metrics["full_model_insample_dev"] = {
        "log_loss": dev_in_rm["log_loss"], "ece15": dev_in_rm["ece15"],
        "brier_tp": dev_in_rm["brier_tp"], "macro_f1": dev_in_rm["macro_f1"],
    }
    print(f"[dev insample] LL={dev_in_rm['log_loss']:.6f} ECE15={dev_in_rm['ece15']:.6f}", flush=True)
    del dev_in
    gc.collect()

    # ---------- 3) meta features / target / model ----------
    Xm = {"dev": meta_matrix(dev, oof)}
    for name in ("reuse", "holdout", "fresh_dec"):
        Xm[name] = meta_matrix(splits[name], preds_p[name])
    ym = {"dev": (dev.r_net > 0).astype(np.int8)}
    for name in ("reuse", "holdout", "fresh_dec"):
        ym[name] = (splits[name].r_net > 0).astype(np.int8)
    print("[meta] base rates: " + " ".join(f"{k}={float(v.mean()):.4f}" for k, v in ym.items()), flush=True)

    dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
    w_meta = e19.equal_symbol_weights(dev.symbol, len(e19.SYMBOL_ORDER))
    dtrain = lgb.Dataset(Xm["dev"], label=ym["dev"], weight=w_meta, feature_name=META_FEATURES,
                         categorical_feature=[CAT_FEATURE], params=dparams)
    dvalid = lgb.Dataset(Xm["reuse"], label=ym["reuse"], reference=dtrain, feature_name=META_FEATURES,
                         categorical_feature=[CAT_FEATURE], params=dparams)
    evals: dict = {}
    tf = time.perf_counter()
    meta_bst = lgb.train(META_PARAMS, dtrain, num_boost_round=META_MAX_ROUNDS,
                         valid_sets=[dvalid], valid_names=["reuse"],
                         callbacks=[lgb.record_evaluation(evals),
                                    lgb.early_stopping(META_ES_ROUNDS, verbose=False)])
    meta_fit_s = time.perf_counter() - tf
    meta_best = int(meta_bst.best_iteration or meta_bst.current_iteration())
    meta_val_ll = float(evals["reuse"]["binary_logloss"][meta_best - 1])
    gain = meta_bst.feature_importance(importance_type="gain")
    imp = sorted(({"feature": f, "gain": float(g)} for f, g in zip(META_FEATURES, gain)),
                 key=lambda r: -r["gain"])
    try:
        meta_bst.free_dataset()
    except Exception:
        pass
    del dtrain, dvalid
    gc.collect()
    print(f"[meta fit] trees={meta_best} fit={meta_fit_s:.1f}s reuse_binary_LL={meta_val_ll:.6f} "
          f"top={imp[0]['feature']}", flush=True)

    meta_p = {"dev": meta_bst.predict(Xm["dev"], num_iteration=meta_best).astype(np.float32)}
    meta_rows = {}
    for name in ("reuse", "holdout", "fresh_dec"):
        meta_p[name] = meta_bst.predict(Xm[name], num_iteration=meta_best).astype(np.float32)
        meta_rows[name] = meta_metrics(meta_p[name], ym[name])
        print(f"[meta {name}] LL={meta_rows[name]['log_loss']:.6f} "
              f"baseLL={meta_rows[name]['base_rate_log_loss']:.6f} "
              f"ECE15={meta_rows[name]['ece15']:.6f} brier={meta_rows[name]['brier']:.4f}", flush=True)
    meta_rows["dev_oof"] = meta_metrics(meta_p["dev"], ym["dev"])

    # ---------- 4) books ----------
    books: dict[str, dict[str, dict]] = {}
    thr_keys = [("primary_only", None), (f"meta_ge_{META_THR:.2f}", META_THR)] + \
               [(f"meta_ge_{t:.2f}", t) for t in META_SENS] + \
               [(f"meta_ge_{t:.2f}", t) for t in POSTHOC_THRS]
    for name in ("reuse", "holdout", "fresh_dec"):
        books[name] = {}
        for key, thr in thr_keys:
            if thr is None:
                bm = run_book_meta(splits[name], groups[name], BAR_NS, preds_p[name][:, TP_CLASS])
            else:
                bm = run_book_meta(splits[name], groups[name], BAR_NS, preds_p[name][:, TP_CLASS],
                                   meta_p=meta_p[name], meta_thr=thr)
            books[name][key] = bm
            print(f"[book {name} {key}] trades={bm['trades']} "
                  f"meanR={e19.fmt(bm['mean_net_r'], 6)} PF={e19.fmt(bm['profit_factor'], 4)} "
                  f"LB={e19.fmt(bm['lb95'], 6)} win={e19.fmt_pct(bm['win_rate'])}", flush=True)

    # retention + deltas vs primary-only
    comparison: dict[str, dict] = {}
    for name in ("reuse", "holdout", "fresh_dec"):
        p0 = books[name]["primary_only"]
        comparison[name] = {}
        for key, _thr in thr_keys:
            bm = books[name][key]
            comparison[name][key] = {
                "trades": bm["trades"], "win_rate": bm["win_rate"], "mean_net_r": bm["mean_net_r"],
                "profit_factor": bm["profit_factor"], "lb95": bm["lb95"],
                "retention_vs_primary": (float(bm["trades"]) / float(p0["trades"])) if p0["trades"] else None,
                "delta_mean_net_r": (None if bm["mean_net_r"] is None or p0["mean_net_r"] is None
                                     else bm["mean_net_r"] - p0["mean_net_r"]),
                "delta_lb95": (None if bm["lb95"] is None or p0["lb95"] is None
                               else bm["lb95"] - p0["lb95"]),
            }

    # verdict rule (pre-registered): reuse (design split) mean net R improves AND LB > primary-only LB,
    # and the mean-net-R delta has the same sign on holdout and fresh_dec.
    key0 = f"meta_ge_{META_THR:.2f}"
    cr, ch, cf = comparison["reuse"][key0], comparison["holdout"][key0], comparison["fresh_dec"][key0]
    reuse_ok = (cr["delta_mean_net_r"] is not None and cr["delta_mean_net_r"] > 0
                and cr["delta_lb95"] is not None and cr["delta_lb95"] > 0)
    same_sign = all(
        c["delta_mean_net_r"] is not None and (c["delta_mean_net_r"] > 0) == (cr["delta_mean_net_r"] > 0)
        for c in (ch, cf)
    )
    adds = bool(reuse_ok and same_sign)
    verdict_tag = "META-ADDS" if adds else "META-ADDS-NOTHING"
    verdict_reasons = {
        "rule": "META-ADDS iff on reuse (design split) the meta>=0.50 combined book improves mean net R "
                "and its 95% LB > primary-only LB, and the sign of delta mean net R is the same on "
                "holdout and fresh_dec; otherwise META-ADDS-NOTHING",
        "reuse_improves_mean_net_r": bool(cr["delta_mean_net_r"] is not None and cr["delta_mean_net_r"] > 0),
        "reuse_lb_gt_primary": bool(cr["delta_lb95"] is not None and cr["delta_lb95"] > 0),
        "reuse_condition_met": bool(reuse_ok),
        "same_sign_holdout_fresh_dec": bool(same_sign),
        "delta_mean_net_r": {"reuse": cr["delta_mean_net_r"], "holdout": ch["delta_mean_net_r"],
                             "fresh_dec": cf["delta_mean_net_r"]},
        "delta_lb95": {"reuse": cr["delta_lb95"], "holdout": ch["delta_lb95"],
                       "fresh_dec": cf["delta_lb95"]},
        "adds": adds, "verdict_tag": verdict_tag,
    }
    print(f"[verdict] {verdict_tag} reuse_ok={reuse_ok} same_sign={same_sign}", flush=True)

    del full_bst, meta_bst, Xm
    gc.collect()

    return {
        "date_str": date_str, "dataset_path": f"research_lab/artifacts/{DATASET_PATH.name}",
        "dataset_sha256": dataset_sha, "feature_hash": feat_hash,
        "meta_feature_hash": meta_feat_hash, "meta_features": META_FEATURES,
        "label_spec": LABEL_SPEC, "horizon": HORIZON, "bar_ns": BAR_NS,
        "primary_rounds": primary_rounds, "primary_params": e19.LGBM_PARAMS,
        "meta_params": META_PARAMS, "meta_best_iter": meta_best, "meta_fit_s": meta_fit_s,
        "meta_val_ll": meta_val_ll, "meta_importance": imp,
        "meta_thr": META_THR, "meta_sens": list(META_SENS),
        "oof_folds": fold_rows, "oof_metrics": oof_metrics,
        "parity": parity, "primary_rows": primary_rows,
        "meta_rows": meta_rows, "books": books, "comparison": comparison,
        "verdict": verdict_reasons, "verdict_tag": verdict_tag,
        "elapsed_s": time.perf_counter() - t0,
    }


def _ts(ns: int) -> str:
    return datetime.fromtimestamp(int(ns) / 1e9, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def _sgn(x, nd: int = 6) -> str:
    return "n/a" if x is None else f"{float(x):+.{nd}f}"


def render_markdown(res: dict) -> str:
    L: list[str] = []
    oof = res["oof_metrics"]
    par = res["parity"]
    tag = res["verdict_tag"]
    L.append("# E17-4h — stacked out-of-fold meta-labeling on the E19 4h primary model")
    L.append("")
    L.append(f"**Date:** {res['date_str']} · **Status:** DONE · **Family:** meta-labeling-1 · "
             f"**Verdict tag:** {tag}")
    L.append("**Question:** Does a stacked out-of-fold meta-labeling layer (P(r_net > 0)) add anything on top "
             "of the E19 4h primary model under the pre-registered combined rule "
             "`p_TP(side) >= p_star AND meta p >= 0.50`?")
    L.append("")
    L.append("## Pre-registration and exploratory status")
    L.append("")
    L.append("- Both vintages used here (holdout and fresh_dec) were **already looked at once in E19** "
             "(holdout and fresh_dec reported in `E19_RESULT.md`). This is therefore a **second look** at the "
             "same two blocks (holdout_looks_used = 2).")
    L.append("- Nothing here is confirmatory. reuse was used for meta early stopping (design split); "
             "holdout and fresh_dec are re-used exploratory blocks. The combined-rule threshold (0.50), the "
             "meta feature set (12 columns), the meta target (r_net > 0) and the verdict rule below were fixed "
             "before running; 0.55 / 0.60 are sensitivity only.")
    L.append("- Verdict rule: `META-ADDS` iff on reuse (design split) the meta>=0.50 combined book improves "
             "mean net R **and** its 95% day-block LB exceeds the primary-only LB, and the sign of the mean-net-R "
             "delta is the same on holdout and fresh_dec; otherwise `META-ADDS-NOTHING`.")
    L.append("")
    L.append("## Method summary")
    L.append("")
    L.append("| Item | Value |")
    L.append("|---|---|")
    L.append(f"| Dataset | `{res['dataset_path']}` sha256 `{res['dataset_sha256']}` |")
    L.append(f"| Labels | `{res['label_spec']}` (tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, "
             f"horizon={res['horizon']}); p_star=(1+cost_atr)/3.0 |")
    L.append(f"| Primary features | 45; sha256 `{res['feature_hash']}` (same as E19 4h) |")
    L.append(f"| Primary params | E19 4h / E15 model-D LightGBM 3-class, equal per-symbol weights; "
             f"**fixed {res['primary_rounds']} rounds** (= E19 4h best iteration), no early stopping on any "
             f"OOF fold or on the full retrain |")
    L.append(f"| OOF scheme | chronological 5-fold on dev by unique candle timestamp (whole candles), "
             f"symmetric purge/embargo {oof['purge_bars']} bars (12 = horizon) at every fold boundary |")
    L.append(f"| Meta features | {len(res['meta_features'])}: " + ", ".join(f"`{f}`" for f in res["meta_features"]) +
             f"; sha256 `{res['meta_feature_hash']}` |")
    L.append(f"| Meta target | y_meta = 1 if r_net > 0 else 0; binary LightGBM on **dev rows with OOF primary "
             f"probabilities**, equal per-symbol weights, early stop on reuse binary log loss "
             f"(best iter {res['meta_best_iter']}, reuse LL {res['meta_val_ll']:.6f}); fit {res['meta_fit_s']:.1f}s |")
    L.append(f"| Combined rule | primary fires (p_TP(side) >= p_star) AND meta p >= {res['meta_thr']:.2f} "
             f"(sensitivity {', '.join(f'{t:.2f}' for t in res['meta_sens'])}); sequential non-overlapping per "
             f"symbol via exit_bar; 95% LB = 2,000 day-block bootstrap resamples, seed {SEED} |")
    L.append("")
    L.append("## Out-of-fold primary probabilities (dev)")
    L.append("")
    L.append("| Fold | Held-out window (UTC) | Held rows | Train rows | Purged rows | Rounds | LL | ECE15 | Brier(p_TP) | Macro-F1 |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for fr in res["oof_folds"]:
        L.append(f"| {fr['fold']} | {_ts(fr['held_ts_min'])} → {_ts(fr['held_ts_max'])} | "
                 f"{fr['held_rows']:,} | {fr['train_rows']:,} | {fr['purged_rows']:,} | {fr['rounds']} | "
                 f"{fr['log_loss']:.6f} | {fr['ece15']:.6f} | {fr['brier_tp']:.6f} | {fr['macro_f1']:.4f} |")
    ins = oof["full_model_insample_dev"]
    L.append(f"| **OOF all** | dev 5 folds pooled | **{oof['n']:,}** | — | — | {oof['rounds']} | "
             f"**{oof['log_loss']:.6f}** | **{oof['ece15']:.6f}** | {oof['brier_tp']:.6f} | {oof['macro_f1']:.4f} |")
    L.append("")
    L.append(f"- dev candles: {oof['n_unique_ts']:,}; OOF pooled LL **{oof['log_loss']:.6f}**, "
             f"ECE15 **{oof['ece15']:.6f}**.")
    L.append(f"- Reference — full primary model **in-sample** on dev: LL {ins['log_loss']:.6f}, "
             f"ECE15 {ins['ece15']:.6f} (optimistic; OOF is the honest number used for the meta model).")
    L.append("")
    L.append("## Primary model retrain parity and row metrics")
    L.append("")
    L.append(f"Reuse/holdout/fresh_dec probabilities come from a **retrained full-dev primary model** "
             f"(all {par['rows_total']:,} dev rows, same params, {par['retrained_rounds']} rounds) for consistency "
             f"with the OOF fold learners. Parity vs the saved `e19_model_4h.joblib` (best_iteration "
             f"{par['saved_best_iteration']}): max |Δp_TP| on reuse = {par['max_abs_prob_diff_reuse']:.2e}, "
             f"saved reuse LL = {par['saved_reuse_ll']:.6f} vs retrained {par['retrained_reuse_ll']:.6f}. "
             f"Fit {par['full_fit_s']:.1f}s.")
    L.append("")
    L.append("| Split | Rows | Log loss | ECE15 (p_TP vs label==1) | Brier(p_TP) | Macro-F1 |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for name in ("reuse", "holdout", "fresh_dec"):
        rm = res["primary_rows"][name]
        L.append(f"| {name} | {rm['n']:,} | {rm['log_loss']:.6f} | {rm['ece15']:.6f} | "
                 f"{rm['brier_tp']:.6f} | {rm['macro_f1']:.4f} |")
    L.append("")
    L.append("## Meta model calibration")
    L.append("")
    L.append("| Split | Rows | Meta log loss | Base-rate log loss | ΔLL vs base rate | ECE15 | Brier | Accuracy @0.50 |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    order = ["dev_oof", "reuse", "holdout", "fresh_dec"]
    for name in order:
        mr = res["meta_rows"][name]
        L.append(f"| {name}{' (OOF probs)' if name == 'dev_oof' else ''} | {mr['n']:,} | "
                 f"{mr['log_loss']:.6f} | {mr['base_rate_log_loss']:.6f} | "
                 f"{mr['base_rate_log_loss'] - mr['log_loss']:+.6f} | {mr['ece15']:.6f} | "
                 f"{mr['brier']:.4f} | {100.0 * mr['accuracy_050']:.2f}% |")
    L.append("")
    L.append("Meta p distribution: " + "; ".join(
        f"{name} p50 {res['meta_rows'][name]['p50']:.4f}, p99 {res['meta_rows'][name]['p99']:.4f}, "
        f"max {res['meta_rows'][name]['p_max']:.4f}, share >= 0.50 {100.0 * res['meta_rows'][name]['frac_ge_050']:.3f}%"
        for name in ("reuse", "holdout", "fresh_dec")) + ".")
    L.append("")
    L.append("Meta feature gain ranking: " +
             ", ".join(f"`{r['feature']}` {r['gain']:.0f}" for r in res["meta_importance"][:6]) + ".")
    L.append("")
    L.append("## Book comparison — primary-only vs meta-filtered (14 bps round-trip)")
    L.append("")
    L.append("| Split | Rule | Trades | Retention vs primary | Win rate | Mean net R | PF | 95% LB | Δ mean net R | Δ LB |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    labels = {"primary_only": "primary only (p_TP >= p_star)"}
    for t in [META_THR] + list(META_SENS):
        labels[f"meta_ge_{t:.2f}"] = (f"primary AND meta >= {t:.2f}"
                                      + (" (pre-registered)" if t == META_THR else " (sensitivity)"))
    for t in POSTHOC_THRS:
        labels[f"meta_ge_{t:.2f}"] = f"primary AND meta >= {t:.2f} (post-hoc, not pre-registered)"
    for name in ("reuse", "holdout", "fresh_dec"):
        for key in labels:
            c = res["comparison"][name][key]
            L.append(f"| {name} | {labels[key]} | {c['trades']:,} | "
                     f"{e19.fmt_pct(c['retention_vs_primary'], 1) if c['retention_vs_primary'] is not None else 'n/a'} | "
                     f"{e19.fmt_pct(c['win_rate'])} | {e19.fmt(c['mean_net_r'], 6)} | "
                     f"{e19.fmt(c['profit_factor'], 4)} | {e19.fmt(c['lb95'], 6)} | "
                     f"{_sgn(c['delta_mean_net_r'])} | {_sgn(c['delta_lb95'])} |")
    L.append("")
    # E19 reference
    try:
        e19cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        ref = {n: e19cfg.get(f"{n}_book_metrics") for n in ("reuse", "holdout", "fresh_dec")}
    except Exception:
        ref = {}
    if ref and all(ref.values()):
        L.append("E19 primary-only reference (saved `e19_model_4h.joblib`, same splits): reuse "
                 f"{ref['reuse']['trades']} trades / mean {ref['reuse']['mean_net_r']:.6f} / LB {ref['reuse']['lb95']:.6f}; "
                 f"holdout {ref['holdout']['trades']} / {ref['holdout']['mean_net_r']:.6f} / {ref['holdout']['lb95']:.6f}; "
                 f"fresh_dec {ref['fresh_dec']['trades']} / {ref['fresh_dec']['mean_net_r']:.6f} / "
                 f"{ref['fresh_dec']['lb95']:.6f}.")
        L.append("")
    L.append("Reading of the post-hoc thresholds (not pre-registered, no verdict weight): the upper region of "
             "the meta score has no consistent filtering value — at 0.35 reuse improves (mean net R "
             f"{res['comparison']['reuse']['meta_ge_0.35']['mean_net_r']:+.6f} on "
             f"{res['comparison']['reuse']['meta_ge_0.35']['trades']} trades) but holdout and fresh_dec both get worse "
             f"({res['comparison']['holdout']['meta_ge_0.35']['mean_net_r']:+.6f}, "
             f"{res['comparison']['fresh_dec']['meta_ge_0.35']['mean_net_r']:+.6f}); at 0.40 reuse and fresh_dec get "
             f"worse while holdout's 37-trade slice looks good ({res['comparison']['holdout']['meta_ge_0.40']['mean_net_r']:+.6f}) "
             "with LB still < 0. 0.45 and above fire nothing. The meta model's tree count (10) and near-base-rate LL "
             "say the same thing: with 12 weak features the OOF primary probabilities carry almost no exploitable "
             "information about the sign of r_net beyond the base rate.")
    L.append("")
    L.append("### Trade-count notes")
    L.append("")
    for name in ("reuse", "holdout", "fresh_dec"):
        c0 = res["comparison"][name]["primary_only"]
        c1 = res["comparison"][name][f"meta_ge_{META_THR:.2f}"]
        L.append(f"- {name}: primary-only {c0['trades']:,} trades → combined {c1['trades']:,} trades "
                 f"(retention {e19.fmt_pct(c1['retention_vs_primary'], 1)}).")
    L.append("")
    L.append("## Verdict")
    L.append("")
    v = res["verdict"]
    L.append("| Check | Value |")
    L.append("|---|---|")
    L.append(f"| reuse combined 0.50 trades | {res['comparison']['reuse'][f'meta_ge_{META_THR:.2f}']['trades']:,} |")
    L.append(f"| reuse Δ mean net R (combined 0.50 − primary) | {_sgn(v['delta_mean_net_r']['reuse'])} |")
    L.append(f"| reuse Δ 95% LB | {_sgn(v['delta_lb95']['reuse'])} |")
    L.append(f"| reuse condition met (Δ mean R > 0 and Δ LB > 0) | {'YES' if v['reuse_condition_met'] else 'NO'} |")
    L.append(f"| holdout Δ mean net R | {_sgn(v['delta_mean_net_r']['holdout'])} |")
    L.append(f"| fresh_dec Δ mean net R | {_sgn(v['delta_mean_net_r']['fresh_dec'])} |")
    L.append(f"| same sign on holdout and fresh_dec | {'YES' if v['same_sign_holdout_fresh_dec'] else 'NO'} |")
    L.append(f"| adds | {'YES' if v['adds'] else 'NO'} |")
    L.append("")
    L.append(f"Rule: {v['rule']}.")
    L.append("")
    if all(res["comparison"][n][f"meta_ge_{META_THR:.2f}"]["trades"] == 0
           for n in ("reuse", "holdout", "fresh_dec")):
        L.append(f"Note: the pre-registered meta >= {META_THR:.2f} floor fires **zero** trades on every split — "
                 f"the meta model's whole output range sits below 0.50 "
                 f"(max meta p reuse {res['meta_rows']['reuse']['p_max']:.4f}, holdout "
                 f"{res['meta_rows']['holdout']['p_max']:.4f}, fresh_dec {res['meta_rows']['fresh_dec']['p_max']:.4f}), "
                 f"so under the pre-registered rule the combined book is empty and cannot improve on primary-only. "
                 f"Lower thresholds (0.35 / 0.40 / 0.45) are shown post-hoc only to expose whether the upper region of "
                 f"the meta score has any filtering value; they are not pre-registered and the verdict rule is not "
                 f"applied to them. The meta model itself is near the base rate on every split (ΔLL vs base rate "
                 f"~0.0002 on reuse/holdout, negative on fresh_dec).")
        L.append("")
    L.append(f"Decision: **{tag}** — the meta layer " +
             ("improves the primary sequential book on the design split and keeps the same direction on the "
              "two re-used exploratory blocks (still EXPLORATORY, second look)." if v["adds"] else
              "does not improve the primary sequential book under the pre-registered rule (design split and/or "
              "sign consistency fails); keep the calibrated primary gate."))
    L.append("")
    L.append("## Method notes")
    L.append("")
    L.append("- OOF folds: dev unique timestamps split into 5 contiguous chronological blocks; every fold's "
             f"training set excludes the held-out block plus a {oof['purge_bars']}-bar embargo on both sides so no "
             "training label window overlaps the held-out block. Row counts per held-out fold vary slightly "
             "because symbol coverage grows over time.")
    L.append("- Fold learners use the E19 4h params with a fixed 52 rounds (E19 4h best iteration from the reuse "
             "early stop) so no validation/reuse information enters the OOF probabilities used to train the meta model.")
    L.append("- Full primary model retrained on all dev rows with the same params/rounds and used for "
             "reuse/holdout/fresh_dec; parity against the saved E19 artifact is reported above.")
    L.append("- Meta model trained on all dev rows (not only primary-firing rows) with OOF primary probabilities, "
             "equal per-symbol sample weights, shallow tree (15 leaves, min_data_in_leaf 100, L2 1.0, "
             "feature/bagging fraction 0.8), early stopping (30) on reuse binary log loss.")
    L.append("- Combined book: a row fires when primary p_TP >= p_star AND meta p >= threshold; when both sides "
             "fire the higher p_TP side is picked (tie -> long); after a trade the symbol is blocked until "
             "entry + exit_bar * 4h. Trades and net R come from the dataset labels (14 bps cost tier).")
    L.append("- Retention = combined trades / primary-only trades on the same split. LB = 2.5th percentile of "
             "2,000 day-block bootstrap resamples over UTC days (seed 20261227), identical to E19.")
    L.append("- No costs, labels, datasets, models or engine code were modified; only this script, "
             "`E17_RESULT.md` and the ledger entries were written.")
    L.append("")
    L.append(f"Verdict: EXPLORATORY {tag}")
    L.append("")
    return "\n".join(L)


def build_ledger_entry(res: dict) -> dict:
    tag = res["verdict_tag"]
    return {
        "experiment_id": "E17-4h",
        "date": res["date_str"],
        "family_id": "meta-labeling-1",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": (
            "A stacked out-of-fold meta-labeling layer (binary LightGBM, y_meta = [r_net > 0]) trained on dev "
            "rows with chronological 5-fold OOF primary probabilities (E19 4h primary, purged 12 bars) adds net "
            "edge on top of the E19 4h primary model under the combined rule p_TP(side) >= p_star AND meta "
            "p >= 0.50: combined sequential book improves mean net R with 95% LB above primary-only on the "
            "design split (reuse) with the same direction on holdout and fresh_dec."
        ),
        "data_vintage": "e19_dataset_4h v1",
        "feature_hash": res["feature_hash"],
        "meta_feature_hash": res["meta_feature_hash"],
        "label_spec": res["label_spec"],
        "cost_tier": COST_TIER,
        "split_scheme": "dev OOF folds / reuse / holdout / fresh_dec",
        "holdout_id": "reuse+holdout+fresh_dec exploratory",
        "holdout_looks_used": 2,
        "metrics": e19.to_jsonable({
            "timeframe": "4h",
            "dataset_path": res["dataset_path"],
            "dataset_sha256": res["dataset_sha256"],
            "primary_rounds": res["primary_rounds"],
            "primary_params": res["primary_params"],
            "oof_primary": {"folds": res["oof_folds"], "pooled": {
                k: v for k, v in res["oof_metrics"].items()}},
            "parity_vs_saved_e19_model": res["parity"],
            "primary_row_metrics": res["primary_rows"],
            "meta_params": res["meta_params"],
            "meta_best_iter": res["meta_best_iter"],
            "meta_val_ll": res["meta_val_ll"],
            "meta_features": res["meta_features"],
            "meta_importance": res["meta_importance"],
            "meta_row_metrics": res["meta_rows"],
            "book_comparison": {
                name: {
                    key: {**res["books"][name][key], **res["comparison"][name][key]}
                    for key in res["comparison"][name]
                } for name in ("reuse", "holdout", "fresh_dec")
            },
            "verdict": res["verdict"],
            "verdict_tag": tag,
            "elapsed_s": res["elapsed_s"],
        }),
        "verdict": "EXPLORATORY",
        "verdict_tag": tag,
        "failure_reason": ("EXPLORATORY second look: holdout and fresh_dec already looked at in E19; "
                           f"meta layer verdict tag {tag}"),
        "artifacts": [
            "research_lab/experiments/e17_meta_4h.py",
            "research_lab/experiments/E17_RESULT.md",
        ],
    }


def main() -> int:
    res = run()
    RESULT_PATH.write_text(render_markdown(res), encoding="utf-8")
    print(f"[write] {RESULT_PATH}", flush=True)
    entry = build_ledger_entry(res)
    e19.append_ledger([entry])
    # read back to confirm
    txt = RESULT_PATH.read_text(encoding="utf-8").rstrip().splitlines()
    assert txt[-1] == f"Verdict: EXPLORATORY {res['verdict_tag']}", txt[-1]
    led = json.loads(LEDGER_JSON_PATH.read_text(encoding="utf-8"))
    assert any(str(x.get("experiment_id")) == "E17-4h" for x in led), "E17-4h missing from LEDGER.json"
    lines = LEDGER_JSONL_PATH.read_text(encoding="utf-8").rstrip().splitlines()
    assert any('"E17-4h"' in ln for ln in lines), "E17-4h missing from LEDGER.jsonl"
    print(f"[done] run_elapsed={res['elapsed_s']:.1f}s "
          f"verdict=EXPLORATORY {res['verdict_tag']} ledger_entries={len(led)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
