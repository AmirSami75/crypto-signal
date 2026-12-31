#!/usr/bin/env python3
"""E20 LightGBM tuning lane: hyperparams, sample weights, threshold margin.

For each timeframe (8h, 6h, 4h, optional others):
  * load full panels (no row caps) from /var/cs/data/e20/panels/TF;
  * reproduce the E20 GBDT baseline (equal per-symbol weights, model-D params,
    early stop on reuse multi_logloss, patience 50) and verify holdout LL;
  * random search over LightGBM params (num_leaves, min_data_in_leaf,
    feature_fraction, bagging_fraction, lambda_l1/l2, learning_rate, max_bin),
    early stopping on reuse multi_logloss. Selection metric = reuse LL ONLY
    (holdout is predicted once for the chosen config);
  * sample-weight variants (equal per-symbol = current, uniform, recency
    half-life 6/12 months, per-symbol x recency 6/12 months, inverse-sqrt
    class-frequency variant) with the best random-search params and baseline
    params; best (params, weights) combo chosen by reuse LL;
  * threshold margin m in {0, 0.005, 0.01, 0.02, 0.05} on p_TP >= p_star + m:
    reuse book (sequential non-overlap, day-block bootstrap LB95) used for
    selection, holdout book reported for the chosen margin (and m=0 of the
    same chosen model for reference);
  * writes per-TF and combined JSON under --out-dir.

Uses the exact reader/metrics/book code of e20_train_gbdt.py (same splits,
same book rule, same bootstrap seed 20261227) by importing it from
/var/cs/scripts.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np

sys.path.insert(0, "/var/cs/scripts")
import e20_train_gbdt as base  # noqa: E402

SEED = base.SEED
DAY_MS = base.DAY_MS
TP_CLASS = base.TP_CLASS
PANELS_DEFAULT = base.PANELS_DEFAULT
OUT_DEFAULT = "/var/cs/exp/tuning"
MARGINS = [0.0, 0.005, 0.01, 0.02, 0.05]
MAX_ROUNDS = 1000
WEIGHT_SCHEMES = [
    "equal_symbol",          # current E20 baseline
    "uniform",
    "recency_hl6",           # half-life 6 months
    "recency_hl12",          # half-life 12 months
    "symbol_x_recency_hl6",
    "symbol_x_recency_hl12",
    "equal_symbol_classsqrt",  # inverse sqrt class frequency x equal-symbol
]


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_weights(scheme: str, d: dict, n_symbols: int, reuse_start: int) -> np.ndarray:
    sym = d["symbol"]
    n = len(sym)
    if scheme == "uniform":
        return np.ones(n, dtype=np.float64)
    if scheme.startswith("equal_symbol") or scheme.startswith("symbol_x_recency"):
        w_sym = base.equal_symbol_weights(sym, n_symbols)
        w_sym = w_sym / w_sym.mean()
    else:
        w_sym = np.ones(n, dtype=np.float64)

    def recency(hl_months: float) -> np.ndarray:
        age_days = np.maximum((reuse_start - d["ts"]).astype(np.float64), 0.0) / DAY_MS
        return np.power(0.5, age_days / (hl_months * 30.4375))

    if scheme == "equal_symbol":
        w = w_sym
    elif scheme == "recency_hl6":
        w = recency(6.0)
    elif scheme == "recency_hl12":
        w = recency(12.0)
    elif scheme == "symbol_x_recency_hl6":
        w = w_sym * recency(6.0)
    elif scheme == "symbol_x_recency_hl12":
        w = w_sym * recency(12.0)
    elif scheme == "equal_symbol_classsqrt":
        counts = np.bincount(d["y"].astype(np.int64), minlength=3).astype(np.float64)
        cw = 1.0 / np.sqrt(np.maximum(counts, 1.0))
        w = w_sym * cw[d["y"].astype(np.int64)]
    else:
        raise ValueError(scheme)
    w = w / w.mean()
    return w.astype(np.float64)


def fit_model(dev: dict, reuse: dict, feature_names: list[str], params: dict,
              weight_scheme: str, reuse_start: int) -> dict:
    w = make_weights(weight_scheme, dev, dev["n_symbols"], reuse_start)
    dparams = {"max_bin": int(params.get("max_bin", 255)), "verbose": -1, "force_row_wise": True}
    dtrain = lgb.Dataset(dev["X"], label=dev["y"], weight=w, feature_name=feature_names, params=dparams)
    dvalid = lgb.Dataset(reuse["X"], label=reuse["y"], reference=dtrain, feature_name=feature_names, params=dparams)
    evals: dict = {}
    t0 = time.perf_counter()
    booster = lgb.train(
        params, dtrain, num_boost_round=MAX_ROUNDS,
        valid_sets=[dvalid], valid_names=["reuse"],
        callbacks=[lgb.record_evaluation(evals),
                   lgb.early_stopping(base.EARLY_STOPPING_ROUNDS, verbose=False)],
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
    return {"model": booster, "best_iter": best_iter, "fit_s": fit_s, "val_ll": val_ll}


def eval_reuse(reuse: dict, booster, best_iter: int, n_symbols: int) -> dict:
    proba = base.predict_chunked(booster, reuse["X"], best_iter)
    rm = base.row_metrics(proba, reuse["y"])
    p_tp = proba[:, TP_CLASS].astype(np.float32)
    del proba
    book = base.evaluate_book(reuse, p_tp, n_symbols, rm["ece15"])
    return {"row": rm, "book_m0": book}


def sample_params(rng: np.random.Generator) -> dict:
    num_leaves = int(round(math.exp(rng.uniform(math.log(15), math.log(127)))))
    num_leaves = max(15, min(127, num_leaves))
    min_leaf = int(round(math.exp(rng.uniform(math.log(50), math.log(2000)))))
    ff = round(float(rng.uniform(0.5, 1.0)), 3)
    bf = round(float(rng.uniform(0.5, 1.0)), 3)
    l1 = 0.0 if rng.random() < 0.3 else float(round(math.exp(rng.uniform(math.log(1e-3), math.log(10.0))), 4))
    l2 = 0.0 if rng.random() < 0.2 else float(round(math.exp(rng.uniform(math.log(1e-3), math.log(10.0))), 4))
    lr = float(round(math.exp(rng.uniform(math.log(0.02), math.log(0.1))), 4))
    max_bin = int(rng.choice([63, 127, 255, 511]))
    return {
        "objective": "multiclass",
        "num_class": 3,
        "metric": "multi_logloss",
        "learning_rate": lr,
        "num_leaves": num_leaves,
        "min_data_in_leaf": min_leaf,
        "lambda_l1": l1,
        "lambda_l2": l2,
        "feature_fraction": ff,
        "bagging_fraction": bf,
        "bagging_freq": 0 if bf >= 0.999 else 1,
        "max_bin": max_bin,
        "seed": SEED,
        "deterministic": True,
        "num_threads": 2,
        "verbosity": -1,
    }


def run_tf(tf: str, panels_dir: str, out_dir: str, meta: dict, n_configs: int,
           num_threads: int, margins: list[float]) -> dict:
    t_start = time.perf_counter()
    features = list(meta["features"])
    feature_names = features + ["direction"]
    cuts = meta["split"]["cuts_epoch_ms"]
    reuse_start = int(cuts["reuse_start"])
    holdout_start = int(cuts["holdout_start"])
    params_base = dict(base.LGBM_PARAMS)
    params_base["num_threads"] = int(num_threads)
    print(f"\n===== TUNE {tf} start {iso_now()} n_configs={n_configs} threads={num_threads} =====", flush=True)

    splits, symbols, n_symbols, full_rows = base.load_tf_panels(
        panels_dir, tf, features, reuse_start, holdout_start, caps={"dev": 0, "reuse": 0, "holdout": 0})
    dev, reuse, holdout = splits["dev"], splits["reuse"], splits["holdout"]
    base_ll = {}
    for name in base.SPLIT_NAMES:
        ent, rates = base.base_rate_logloss(splits[name]["y"])
        base_ll[name] = ent
    print(f"[base_rate {tf}] reuse={base_ll['reuse']:.6f} holdout={base_ll['holdout']:.6f}", flush=True)

    # ---- 0. baseline (identical protocol to e20_train_gbdt)
    res_b = fit_model(dev, reuse, feature_names, params_base, "equal_symbol", reuse_start)
    ev_b_r = eval_reuse(reuse, res_b["model"], res_b["best_iter"], n_symbols)
    proba_h = base.predict_chunked(res_b["model"], holdout["X"], res_b["best_iter"])
    rm_h = base.row_metrics(proba_h, holdout["y"])
    p_tp_h = proba_h[:, TP_CLASS].astype(np.float32)
    del proba_h
    book_b_h = base.evaluate_book(holdout, p_tp_h, n_symbols, rm_h["ece15"])
    del p_tp_h
    baseline = {
        "params": params_base,
        "weight_scheme": "equal_symbol",
        "best_iter": res_b["best_iter"],
        "fit_s": res_b["fit_s"],
        "reuse": ev_b_r,
        "holdout": {"row": rm_h, "book": book_b_h},
    }
    print(f"[baseline {tf}] reuse LL={ev_b_r['row']['log_loss']:.6f} holdout LL={rm_h['log_loss']:.6f} "
          f"holdout trades={book_b_h['trades']} meanR={book_b_h['mean_net_r']} PF={book_b_h['profit_factor']} "
          f"LB95={book_b_h['lb95']} iter={res_b['best_iter']} fit={res_b['fit_s']:.1f}s", flush=True)

    # ---- 1. random search (selection on reuse only)
    rng = np.random.default_rng([SEED, 7, len(tf), ord(tf[0])])
    candidates = []
    for i in range(n_configs):
        p = sample_params(rng)
        p["num_threads"] = int(num_threads)
        r = fit_model(dev, reuse, feature_names, p, "equal_symbol", reuse_start)
        ev = eval_reuse(reuse, r["model"], r["best_iter"], n_symbols)
        rec = {
            "id": f"rand_{i:02d}",
            "params": p,
            "weight_scheme": "equal_symbol",
            "best_iter": r["best_iter"],
            "fit_s": r["fit_s"],
            "reuse_ll": ev["row"]["log_loss"],
            "reuse_row": ev["row"],
            "reuse_book_m0": ev["book_m0"],
            "_booster": r["model"],
        }
        candidates.append(rec)
        print(f"[search {tf}] {rec['id']} LL={rec['reuse_ll']:.6f} iter={rec['best_iter']} "
              f"fit={rec['fit_s']:.1f}s leaves={p['num_leaves']} min_leaf={p['min_data_in_leaf']} "
              f"ff={p['feature_fraction']} bf={p['bagging_fraction']} l1={p['lambda_l1']} "
              f"l2={p['lambda_l2']} lr={p['learning_rate']} bins={p['max_bin']} "
              f"| book trades={ev['book_m0']['trades']} meanR={ev['book_m0']['mean_net_r']} "
              f"LB95={ev['book_m0']['lb95']}", flush=True)
    best_rand = min(candidates, key=lambda c: c["reuse_ll"])
    print(f"[search {tf}] best random {best_rand['id']} reuse_ll={best_rand['reuse_ll']:.6f}", flush=True)

    # ---- 2. weight schemes on best search params and baseline params
    weight_candidates = []
    for tag, p in (("best", best_rand["params"]), ("baseline", params_base)):
        for scheme in WEIGHT_SCHEMES:
            if scheme == "equal_symbol":
                continue  # already covered by best_rand / baseline
            r = fit_model(dev, reuse, feature_names, p, scheme, reuse_start)
            ev = eval_reuse(reuse, r["model"], r["best_iter"], n_symbols)
            rec = {
                "id": f"{tag}_{scheme}",
                "origin": tag,
                "params": p,
                "weight_scheme": scheme,
                "best_iter": r["best_iter"],
                "fit_s": r["fit_s"],
                "reuse_ll": ev["row"]["log_loss"],
                "reuse_row": ev["row"],
                "reuse_book_m0": ev["book_m0"],
                "_booster": r["model"],
            }
            weight_candidates.append(rec)
            print(f"[weights {tf}] {rec['id']} LL={ev['row']['log_loss']:.6f} iter={rec['best_iter']} "
                  f"book trades={ev['book_m0']['trades']} meanR={ev['book_m0']['mean_net_r']} "
                  f"LB95={ev['book_m0']['lb95']}", flush=True)

    # ---- 3. choose (params, weights) by reuse LL
    pool = list(candidates)
    pool.append({
        "id": "baseline_equal_symbol",
        "params": params_base,
        "weight_scheme": "equal_symbol",
        "best_iter": res_b["best_iter"],
        "fit_s": res_b["fit_s"],
        "reuse_ll": ev_b_r["row"]["log_loss"],
        "reuse_row": ev_b_r["row"],
        "reuse_book_m0": ev_b_r["book_m0"],
        "_booster": res_b["model"],
    })
    pool.extend(weight_candidates)
    # viability filter on reuse: a config must fire enough signals for the
    # book to be usable (>=200 reuse trades ~ >=300 holdout trades given the
    # split row ratios); fallback to smaller floors if none qualifies.
    trades_pool = [c["reuse_book_m0"]["trades"] for c in pool]
    max_pool_trades = max(trades_pool) if trades_pool else 0
    t_min = 200 if max_pool_trades >= 200 else (100 if max_pool_trades >= 100 else 1)
    viable = [c for c in pool if c["reuse_book_m0"]["trades"] >= t_min]
    if not viable:
        viable = pool
    chosen = min(viable, key=lambda c: c["reuse_ll"])
    best_unconstrained = min(pool, key=lambda c: c["reuse_ll"])
    print(f"[choose {tf}] {chosen['id']} reuse_ll={chosen['reuse_ll']:.6f} "
          f"weights={chosen['weight_scheme']} trades_m0={chosen['reuse_book_m0']['trades']} "
          f"t_min={t_min} (unconstrained best={best_unconstrained['id']} "
          f"ll={best_unconstrained['reuse_ll']:.6f} "
          f"trades={best_unconstrained['reuse_book_m0']['trades']})", flush=True)

    # ---- 4. threshold margin on reuse book; holdout reported for chosen
    booster = chosen["_booster"]
    best_iter = chosen["best_iter"]
    proba_r = base.predict_chunked(booster, reuse["X"], best_iter)
    p_tp_r = proba_r[:, TP_CLASS].astype(np.float32)
    rm_r = base.row_metrics(proba_r, reuse["y"])
    del proba_r
    margin_reuse = {}
    for m in margins:
        bk = base.evaluate_book(reuse, p_tp_r - np.float32(m), n_symbols, rm_r["ece15"])
        margin_reuse[str(m)] = bk
        print(f"[margin reuse {tf}] m={m} trades={bk['trades']} win={bk['win_rate']} "
              f"meanR={bk['mean_net_r']} PF={bk['profit_factor']} LB95={bk['lb95']}", flush=True)
    max_trades = max(v["trades"] for v in margin_reuse.values())
    floor = min(300, max_trades) if max_trades >= 50 else 1
    eligible = {k: v for k, v in margin_reuse.items() if v["trades"] >= floor}
    if not eligible:
        eligible = {k: v for k, v in margin_reuse.items() if v["trades"] > 0}
    if not eligible:
        eligible = {"0.0": margin_reuse["0.0"]}
    chosen_margin = max(eligible, key=lambda k: (eligible[k]["mean_net_r"] is not None,
                                                 eligible[k]["mean_net_r"] or -1e9,
                                                 eligible[k]["lb95"] if eligible[k]["lb95"] is not None else -1e9))
    m_chosen = float(chosen_margin)
    print(f"[margin choose {tf}] m={m_chosen} (floor_trades={floor})", flush=True)
    del p_tp_r
    gc.collect()

    proba_h = base.predict_chunked(booster, holdout["X"], best_iter)
    rm_h_c = base.row_metrics(proba_h, holdout["y"])
    p_tp_h = proba_h[:, TP_CLASS].astype(np.float32)
    del proba_h
    book_h_chosen = base.evaluate_book(holdout, p_tp_h - np.float32(m_chosen), n_symbols, rm_h_c["ece15"])
    book_h_m0 = base.evaluate_book(holdout, p_tp_h, n_symbols, rm_h_c["ece15"])
    del p_tp_h
    gate = {
        "lb95_gt_0": bool(book_h_chosen["lb95"] is not None and book_h_chosen["lb95"] > 0.0),
        "pf_ge_1_10": bool(isinstance(book_h_chosen.get("profit_factor"), (int, float))
                           and float(book_h_chosen["profit_factor"]) >= 1.10),
        "trades_ge_300": bool(int(book_h_chosen["trades"]) >= 300),
        "ece15_lt_0_02": bool(float(rm_h_c["ece15"]) < 0.02),
    }
    gate["pass_all"] = bool(all(gate.values()))
    print(f"[holdout {tf}] LL={rm_h_c['log_loss']:.6f} ECE15={rm_h_c['ece15']:.6f} "
          f"trades={book_h_chosen['trades']} meanR={book_h_chosen['mean_net_r']} "
          f"PF={book_h_chosen['profit_factor']} LB95={book_h_chosen['lb95']} gate={gate['pass_all']}", flush=True)

    def strip(rec: dict) -> dict:
        return {k: v for k, v in rec.items() if not k.startswith("_")}

    elapsed = time.perf_counter() - t_start
    out = {
        "tf": tf,
        "created_utc": iso_now(),
        "protocol": {
            "selection": "reuse multi_logloss for params+weights; reuse book for margin",
            "holdout": "reported once for chosen (params,weights,margin); baseline also reported",
            "n_configs_random": int(n_configs),
            "n_weight_variants": len(weight_candidates),
            "n_candidates_total": len(pool),
            "max_rounds": MAX_ROUNDS,
            "early_stopping_rounds": base.EARLY_STOPPING_ROUNDS,
            "early_stopping_metric": "reuse multi_logloss",
            "margins": margins,
            "margin_rule": f"max reuse mean_net_r with reuse trades >= {floor}",
            "candidate_viability": f"reuse book m=0 trades >= {t_min} (unconstrained LL best kept for reference)",
            "weights_schemes": WEIGHT_SCHEMES,
            "seed": SEED,
            "nboot": base.N_BOOT,
            "splits": {"reuse_start": reuse_start, "holdout_start": holdout_start},
            "rows": {n: int(splits[n]["n"]) for n in base.SPLIT_NAMES},
            "rows_full": full_rows,
        },
        "base_rate_ll": base_ll,
        "baseline": baseline,
        "unconstrained_best": strip(best_unconstrained),
        "search": {
            "n_configs": len(candidates),
            "configs": [strip(c) for c in candidates],
            "best_random": strip(best_rand),
        },
        "weights": [strip(c) for c in weight_candidates],
        "chosen": {
            "id": chosen["id"],
            "params": chosen["params"],
            "weight_scheme": chosen["weight_scheme"],
            "best_iter": chosen["best_iter"],
            "reuse_ll": chosen["reuse_ll"],
            "reuse_row": chosen["reuse_row"],
            "reuse_book_m0": chosen["reuse_book_m0"],
            "margin": m_chosen,
            "margin_reuse_selection": margin_reuse,
            "holdout": {
                "row": rm_h_c,
                "book_chosen_margin": book_h_chosen,
                "book_m0": book_h_m0,
            },
            "gate": gate,
        },
        "elapsed_s": elapsed,
    }
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{tf}_results.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=True)
        fh.write("\n")
    print(f"[done {tf}] elapsed={elapsed:.1f}s wrote {path}", flush=True)
    for c in pool:
        c.pop("_booster", None)
    del pool, candidates, weight_candidates, splits, dev, reuse, holdout
    gc.collect()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="8h,6h,4h")
    ap.add_argument("--n-configs", type=int, default=25)
    ap.add_argument("--num-threads", type=int, default=2)
    ap.add_argument("--panels-dir", default=PANELS_DEFAULT)
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    ap.add_argument("--margins", default="0,0.005,0.01,0.02,0.05")
    args = ap.parse_args()
    tf_list = [t.strip() for t in args.tf.split(",") if t.strip()]
    margins = [float(x) for x in args.margins.split(",")]
    meta_path = os.path.join(args.panels_dir, "feature_columns.json")
    with open(meta_path, encoding="utf-8") as fh:
        meta = json.load(fh)
    combined_path = os.path.join(args.out_dir, "results.json")
    combined = {}
    if os.path.exists(combined_path):
        try:
            with open(combined_path, encoding="utf-8") as fh:
                combined = json.load(fh)
        except Exception:
            combined = {}
    os.makedirs(args.out_dir, exist_ok=True)
    for tf in tf_list:
        out = run_tf(tf, args.panels_dir, args.out_dir, meta, args.n_configs,
                     args.num_threads, margins)
        combined[tf] = {"created_utc": out["created_utc"],
                        "chosen_id": out["chosen"]["id"],
                        "chosen": out["chosen"],
                        "baseline": out["baseline"],
                        "protocol": out["protocol"]}
        with open(combined_path, "w", encoding="utf-8") as fh:
            json.dump(combined, fh, indent=2, ensure_ascii=True)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
