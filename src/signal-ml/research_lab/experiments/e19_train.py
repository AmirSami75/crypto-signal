#!/usr/bin/env python3
"""E19 — pooled 1h and 4h fee-aware LightGBM training, evaluation and cost sensitivity.

For each timeframe (1h, 4h) separately:
  * fit a pooled 3-class LightGBM (E15 model-D parameters, 45 features, no symbol
    categorical, equal per-symbol sample weights) on dev, early-stopping on
    reuse multiclass log loss;
  * row metrics (log loss, ECE15 of p_TP vs label==1, Brier) on reuse, holdout
    and fresh_dec;
  * pre-registered sequential non-overlapping per-symbol book (p_TP(side) >=
    p_star, skip until exit_bar bars after entry) with day-block bootstrap
    95% lower bound on reuse, holdout and fresh_dec + take-all baseline;
  * cost-tier sensitivity 14 / 8 / 4 bps round-trip on holdout and fresh_dec
    (rescale cost_atr, r_net, p_star; sensitivity only, not new candidates);
  * verdict on the fresh_dec vintage (primary) + 14 bps holdout context.

Outputs (only these files are written):
  research_lab/experiments/e19_train.py (this file)
  research_lab/experiments/E19_RESULT.md
  research_lab/experiments/LEDGER.json + LEDGER.jsonl (append E19-1h/E19-4h)
  research_lab/artifacts/e19_model_1h.joblib + e19_config_1h.json
  research_lab/artifacts/e19_model_4h.joblib + e19_config_4h.json
"""

from __future__ import annotations

import gc
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pyarrow.parquet as pq
from sklearn.metrics import f1_score

SIGNAL_ML = Path(__file__).resolve().parents[2]
EXPERIMENTS_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
RESULT_PATH = EXPERIMENTS_DIR / "E19_RESULT.md"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"

PATH_1H = ARTIFACTS_DIR / "e19_dataset_1h.parquet"
PATH_4H = ARTIFACTS_DIR / "e19_dataset_4h.parquet"

MAJOR_SYMBOLS = [
    "ADAUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT",
]
ALT_SYMBOLS = [
    "XMRUSDT", "BRUSDT", "INITUSDT", "SKYAIUSDT", "HUSDT", "SQDUSDT",
    "ICNTUSDT", "IDOLUSDT", "TAGUSDT", "AKEUSDT", "BLESSUSDT", "HANAUSDT",
]
SYMBOL_ORDER = MAJOR_SYMBOLS + ALT_SYMBOLS
SYMBOL_INDEX = {s: i for i, s in enumerate(SYMBOL_ORDER)}

REPO32 = [
    "log_return_1", "log_return_3", "log_return_6", "log_return_12",
    "log_return_24", "log_return_72", "volatility_6", "sma_ratio_6",
    "volatility_24", "sma_ratio_24", "volatility_72", "sma_ratio_72",
    "volatility_168", "sma_ratio_168", "ema_ratio_12", "ema_ratio_26",
    "macd_normalized", "rsi_14", "atr_14_normalized", "bollinger_z_20",
    "stochastic_14", "volume_log_change_1", "volume_ratio_24",
    "volume_ratio_168", "candle_body", "high_low_range", "upper_shadow",
    "lower_shadow", "hour_sin", "hour_cos", "weekday_sin", "weekday_cos",
]
MTF_4H = [
    "mtf_4h_ema_ratio", "mtf_4h_close_vs_ema20", "mtf_4h_atr_norm",
    "mtf_4h_bb_pos", "mtf_4h_rsi14",
]
MTF_1D = [
    "mtf_1d_ema_ratio", "mtf_1d_close_vs_ema20", "mtf_1d_atr_norm",
    "mtf_1d_bb_pos", "mtf_1d_rsi14",
]
VOL_REGIME = ["vol_ratio_24_288", "atr_pct_rank_720", "semivar_skew_24", "volnorm_ret_24"]
BARRIER_COLS = ["take_profit_atr", "stop_loss_atr", "risk_reward_ratio", "direction_sign"]

FEATURES_1H = REPO32 + MTF_4H + VOL_REGIME + BARRIER_COLS
FEATURES_4H = REPO32 + MTF_1D + VOL_REGIME + BARRIER_COLS
assert len(FEATURES_1H) == 45 and len(FEATURES_4H) == 45

SEED = 20261227
N_BOOT = 2000
TP_CLASS = 2  # label -1,0,+1 -> class 0,1,2; TP = label +1 = class 2
DAY_NS = 86_400 * 1_000_000_000
COST_BPS_BASE = 14.0
COST_TIERS = (14.0, 8.0, 4.0)
ARTIFACT_LIMIT_MB = 50.0

LGBM_PARAMS = {
    "objective": "multiclass", "num_class": 3, "metric": "multi_logloss",
    "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 20,
    "lambda_l2": 0.0, "feature_fraction": 1.0, "bagging_fraction": 1.0,
    "bagging_freq": 0, "max_bin": 255, "seed": SEED, "deterministic": True,
    "num_threads": 0, "verbosity": -1,
}

TIMEFRAMES = {
    "1h": {
        "path": PATH_1H,
        "features": FEATURES_1H,
        "bar_ns": 3600 * 1_000_000_000,
        "horizon": 24,
        "expected": {"dev": 331_088, "reuse": 219_816, "holdout": 82_992, "fresh_dec": 22_800},
        "label_spec": "fee_aware_tb_2_1_h24_atr14_cost14",
        "model_path": ARTIFACTS_DIR / "e19_model_1h.joblib",
        "config_path": ARTIFACTS_DIR / "e19_config_1h.json",
    },
    "4h": {
        "path": PATH_4H,
        "features": FEATURES_4H,
        "bar_ns": 4 * 3600 * 1_000_000_000,
        "horizon": 12,
        "expected": {"dev": 63_076, "reuse": 54_142, "holdout": 20_748, "fresh_dec": 5_472},
        "label_spec": "fee_aware_tb_2_1_h12_atr14_cost14",
        "model_path": ARTIFACTS_DIR / "e19_model_4h.joblib",
        "config_path": ARTIFACTS_DIR / "e19_config_4h.json",
    },
}


class SplitData:
    __slots__ = (
        "name", "X", "y", "symbol", "timestamp", "r_gross", "cost_atr", "r_net",
        "p_star", "exit_bar", "n", "mean_r_net",
    )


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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def feature_hash(features: list[str]) -> str:
    return hashlib.sha256("\n".join(features).encode("utf-8")).hexdigest()


def load_splits(path: Path, features: list[str], expected: dict[str, int]) -> dict[str, SplitData]:
    """Load only needed columns once, split into float32 SplitData blocks."""
    cols = features + [
        "symbol", "timestamp", "split", "label", "r_gross", "cost_atr",
        "r_net", "exit_bar", "p_star",
    ]
    t0 = time.perf_counter()
    tbl = pq.read_table(path, columns=cols)
    n_total = tbl.num_rows
    print(f"[load] {path.name} rows={n_total:,} t={time.perf_counter()-t0:.1f}s "
          f"mem={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB", flush=True)

    out: dict[str, SplitData] = {}
    labels = np.asarray(tbl.column("split").combine_chunks().to_pylist(), dtype=object)
    sym_col = tbl.column("symbol").combine_chunks().dictionary_encode()
    lut = np.asarray([SYMBOL_INDEX[v] for v in sym_col.dictionary.to_pylist()], dtype=np.int8)
    sym_all = lut[sym_col.indices.to_numpy()]
    ts_all = tbl.column("timestamp").combine_chunks().to_numpy(zero_copy_only=False)
    ts_all = ts_all.astype("datetime64[ns]").view("int64")
    lab_all = tbl.column("label").combine_chunks().to_numpy(zero_copy_only=False)
    rg_all = tbl.column("r_gross").combine_chunks().to_numpy(zero_copy_only=False)
    ca_all = tbl.column("cost_atr").combine_chunks().to_numpy(zero_copy_only=False)
    rn_all = tbl.column("r_net").combine_chunks().to_numpy(zero_copy_only=False)
    ps_all = tbl.column("p_star").combine_chunks().to_numpy(zero_copy_only=False)
    eb_all = tbl.column("exit_bar").combine_chunks().to_numpy(zero_copy_only=False)
    # feature matrix in float32, built column by column to avoid a huge promotion copy
    X_all = np.empty((n_total, len(features)), dtype=np.float32)
    for j, col in enumerate(features):
        X_all[:, j] = tbl.column(col).combine_chunks().to_numpy(zero_copy_only=False)
    del tbl, sym_col
    gc.collect()

    for name in ("dev", "reuse", "holdout", "fresh_dec"):
        mask = labels == name
        idx = np.flatnonzero(mask)
        assert len(idx) == expected[name], f"{path.name} {name}: {len(idx)} != {expected[name]}"
        d = SplitData()
        d.name = name
        d.X = np.ascontiguousarray(X_all[idx])
        d.y = lab_all[idx].astype(np.int8) + 1
        d.symbol = sym_all[idx]
        d.timestamp = ts_all[idx]
        d.r_gross = rg_all[idx].astype(np.float32)
        d.cost_atr = ca_all[idx].astype(np.float32)
        d.r_net = rn_all[idx].astype(np.float32)
        d.p_star = ps_all[idx].astype(np.float32)
        d.exit_bar = eb_all[idx].astype(np.int8)
        d.n = int(len(idx))
        d.mean_r_net = float(d.r_net.mean())
        out[name] = d
        print(f"  [split {name}] rows={d.n:,} mean_r_net={d.mean_r_net:.6f}", flush=True)
    del X_all, sym_all, ts_all, lab_all, rg_all, ca_all, rn_all, ps_all, eb_all, labels, mask, idx
    gc.collect()
    return out


def equal_symbol_weights(symbol: np.ndarray, n_symbols: int) -> np.ndarray:
    counts = np.bincount(symbol, minlength=n_symbols).astype(np.float64)
    w = 1.0 / counts[symbol]
    w *= len(symbol) / w.sum()
    return w


def ece_equal_width(p: np.ndarray, y: np.ndarray, n_bins: int = 15) -> float:
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = len(p)
    bins = np.minimum((p * n_bins).astype(np.int64), n_bins - 1)
    ece = 0.0
    for k in range(n_bins):
        mask = bins == k
        cnt = int(mask.sum())
        if cnt:
            ece += cnt / n * abs(float(p[mask].mean()) - float(y[mask].mean()))
    return float(ece)


def row_metrics(proba: np.ndarray, y: np.ndarray) -> dict:
    proba = np.asarray(proba, dtype=np.float64)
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
        "n": int(n), "log_loss": ll, "ece15": ece, "brier_tp": brier_tp,
        "brier_multi": brier_multi, "macro_f1": float(f1_score(y, pred, average="macro")),
    }


def predict_chunked(booster, X: np.ndarray, best_iter: int, chunk: int = 100_000) -> np.ndarray:
    n = X.shape[0]
    out = np.empty((n, 3), dtype=np.float32)
    for start in range(0, n, chunk):
        end = min(start + chunk, n)
        out[start:end] = booster.predict(X[start:end], num_iteration=best_iter).astype(np.float32)
    return out


def build_book(data: SplitData, dir_idx: int) -> list:
    groups = []
    t0 = time.perf_counter()
    for s in range(len(SYMBOL_ORDER)):
        idx = np.flatnonzero(data.symbol == s)
        if len(idx) == 0:
            groups.append(None)
            continue
        assert len(idx) % 2 == 0, f"symbol {s}: odd row count {len(idx)}"
        ts = data.timestamp[idx]
        dirs = data.X[idx, dir_idx]
        order = idx[np.lexsort((-dirs, ts))]
        pair = order.reshape(-1, 2)
        assert np.all(data.timestamp[pair[:, 0]] == data.timestamp[pair[:, 1]])
        assert np.all(data.X[pair[:, 0], dir_idx] == 1.0)
        assert np.all(data.X[pair[:, 1], dir_idx] == -1.0)
        groups.append((pair.astype(np.int32), data.timestamp[pair[:, 0]]))
    print(f"[book {data.name}] timestamps={sum(len(g[1]) for g in groups if g is not None):,} "
          f"t={time.perf_counter()-t0:.1f}s", flush=True)
    return groups


def summarize_trades(r: np.ndarray, trade_day: np.ndarray, day_min: int, day_max: int) -> dict:
    n = len(r)
    if n == 0:
        return {"trades": 0, "win_rate": None, "mean_net_r": None, "profit_factor": None,
                "total_net_r": 0.0, "lb95": None, "days_with_trades": 0}
    pos = float(r[r > 0].sum())
    neg = float(r[r < 0].sum())
    if neg < 0:
        pf = pos / abs(neg)
    else:
        pf = "inf" if pos > 0 else "n/a"
    n_days = int(day_max - day_min + 1)
    sums = np.zeros(n_days, dtype=np.float64)
    cnts = np.zeros(n_days, dtype=np.int64)
    di = trade_day - day_min
    np.add.at(sums, di, r)
    np.add.at(cnts, di, 1)
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, n_days, size=(N_BOOT, n_days))
    boot_sums = sums[pick].sum(axis=1)
    boot_cnts = cnts[pick].sum(axis=1)
    valid = boot_cnts > 0
    lb = float(np.percentile(boot_sums[valid] / boot_cnts[valid], 2.5)) if valid.any() else None
    return {
        "trades": int(n), "win_rate": float((r > 0).mean()), "mean_net_r": float(r.mean()),
        "profit_factor": (float(pf) if isinstance(pf, float) else pf), "total_net_r": float(r.sum()),
        "lb95": lb, "days_with_trades": int((cnts > 0).sum()),
    }


def run_book(
    data: SplitData,
    groups: list,
    bar_ns: int,
    p_tp: np.ndarray | None = None,
    take_all: bool = False,
    r_net_override: np.ndarray | None = None,
    p_star_override: np.ndarray | None = None,
) -> dict:
    r_net = data.r_net if r_net_override is None else r_net_override
    p_star = data.p_star if p_star_override is None else p_star_override
    r_list: list[float] = []
    day_list: list[int] = []
    for grp in groups:
        if grp is None:
            continue
        pair, ts_g = grp
        idx0, idx1 = pair[:, 0], pair[:, 1]
        if take_all:
            rows = idx0
            ts_ev = ts_g
        else:
            p0 = p_tp[idx0]
            p1 = p_tp[idx1]
            fire0 = p0 >= p_star[idx0]
            fire1 = p1 >= p_star[idx1]
            fired = fire0 | fire1
            gidx = np.flatnonzero(fired)
            if len(gidx) == 0:
                continue
            pick0 = fire0[gidx] & (~fire1[gidx] | (p0[gidx] >= p1[gidx]))
            rows = np.where(pick0, idx0[gidx], idx1[gidx])
            ts_ev = ts_g[gidx]
        pos = 0
        ne = len(ts_ev)
        while pos < ne:
            t = int(ts_ev[pos])
            row = int(rows[pos])
            r_list.append(float(r_net[row]))
            day_list.append(t // DAY_NS)
            blocked = t + int(data.exit_bar[row]) * bar_ns
            pos = int(np.searchsorted(ts_ev, blocked, side="right"))
    day_min = int(data.timestamp.min() // DAY_NS)
    day_max = int(data.timestamp.max() // DAY_NS)
    return summarize_trades(np.asarray(r_list, dtype=np.float64),
                            np.asarray(day_list, dtype=np.int64), day_min, day_max)


def train_model(dev: SplitData, reuse: SplitData, features: list[str]) -> dict:
    w = equal_symbol_weights(dev.symbol, len(SYMBOL_ORDER))
    dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
    dtrain = lgb.Dataset(dev.X, label=dev.y, weight=w, feature_name=features, params=dparams)
    dvalid = lgb.Dataset(reuse.X, label=reuse.y, reference=dtrain, feature_name=features, params=dparams)
    evals: dict = {}
    t0 = time.perf_counter()
    booster = lgb.train(
        LGBM_PARAMS, dtrain, num_boost_round=400, valid_sets=[dvalid], valid_names=["reuse"],
        callbacks=[lgb.record_evaluation(evals), lgb.early_stopping(30, verbose=False)],
    )
    fit_s = time.perf_counter() - t0
    best_iter = int(booster.best_iteration or booster.current_iteration())
    try:
        booster.free_dataset()
    except Exception:
        pass
    del dtrain, dvalid
    gc.collect()
    val_ll = float(evals["reuse"]["multi_logloss"][best_iter - 1])
    print(f"[fit] rows={len(dev.y):,} trees={best_iter} fit={fit_s:.1f}s reuse_ll={val_ll:.6f} "
          f"mem={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB", flush=True)
    return {"model": booster, "kind": "lgbm", "best_iter": best_iter, "fit_s": fit_s,
            "rows_used": int(len(dev.y)), "rows_total": int(len(dev.y)), "val_ll": val_ll}


def _pf_pass(pf) -> bool:
    if isinstance(pf, str):
        return pf == "inf"
    return pf is not None and float(pf) >= 1.10


def verdict_for(book: dict, row: dict) -> tuple[str, dict, str]:
    gates = {
        "net_expectancy_gt_0": bool(book["mean_net_r"] is not None and book["mean_net_r"] > 0),
        "boot_lb95_gt_0": bool(book["lb95"] is not None and book["lb95"] > 0),
        "profit_factor_ge_1_10": bool(_pf_pass(book["profit_factor"])),
        "trades_ge_300": bool(book["trades"] >= 300),
        "ece_lt_0_02": bool(row["ece15"] < 0.02),
    }
    gate_results = {
        "criterion": "net expectancy > 0 with 95% day-block LB > 0 AND PF >= 1.10 AND trades >= 300 AND ECE15 < 0.02 on the fresh_dec vintage",
        **gates,
    }
    if all(gates.values()):
        verdict = "PASS"
    elif book["trades"] >= 100:
        verdict = "REJECT"
    else:
        verdict = "INCONCLUSIVE"
    gate_results["all_pass"] = bool(verdict == "PASS")
    if verdict == "PASS":
        failure_reason = "none — all fresh_dec gates passed"
    else:
        failed = [k for k, v in gates.items() if not v]
        prefix = "INCONCLUSIVE" if verdict == "INCONCLUSIVE" else "REJECT"
        failure_reason = (
            f"{prefix}: failed gates {', '.join(failed)}; fresh_dec trades={book['trades']}, "
            f"mean_net_r={fmt(book['mean_net_r'], 6)}, lb95={fmt(book['lb95'], 6)}, "
            f"PF={fmt(book['profit_factor'], 4)}, ECE15={fmt(row['ece15'], 6)}"
        )
        if verdict == "INCONCLUSIVE":
            failure_reason = (f"INCONCLUSIVE: fresh_dec trade count {book['trades']} < 100/300; "
                              + failure_reason.split("; ", 1)[1])
    return verdict, gate_results, failure_reason


def fmt(x, nd: int = 4) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    if isinstance(x, str):
        return x
    if isinstance(x, (int, np.integer)):
        return f"{int(x):,}"
    return f"{float(x):.{nd}f}"


def fmt_pct(x, nd: int = 2) -> str:
    return "n/a" if x is None else f"{100.0 * float(x):.{nd}f}%"


def to_jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return v if math.isfinite(v) else str(v)
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else str(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def append_ledger(entries: list[dict]) -> int:
    text = LEDGER_JSON_PATH.read_text(encoding="utf-8")
    try:
        existing = json.loads(text)
    except Exception:
        existing = []
    have = {str(e.get("experiment_id", "")) for e in existing if isinstance(e, dict)}
    todo = [e for e in entries if e["experiment_id"] not in have]
    if not todo:
        print("[ledger] E19 entries already present; skipping append", flush=True)
        return 0
    stripped = text.rstrip()
    assert stripped.endswith("]"), "LEDGER.json does not end with ']'"
    before = stripped[:-1].rstrip()
    blocks = []
    for entry in todo:
        block = json.dumps(entry, indent=2, ensure_ascii=True)
        blocks.append("\n".join("  " + line for line in block.splitlines()))
    sep = "\n" if before.endswith("[") else ",\n"
    new_text = before + sep + ",\n".join(blocks) + "\n]\n"
    LEDGER_JSON_PATH.write_text(new_text, encoding="utf-8")
    jsonl_text = LEDGER_JSONL_PATH.read_text(encoding="utf-8")
    with LEDGER_JSONL_PATH.open("a", encoding="utf-8") as fh:
        if jsonl_text and not jsonl_text.endswith("\n"):
            fh.write("\n")
        for entry in todo:
            fh.write(json.dumps(entry, ensure_ascii=True) + "\n")
    print(f"[ledger] appended {[e['experiment_id'] for e in todo]} to LEDGER.json and LEDGER.jsonl",
          flush=True)
    return len(todo)


def run_timeframe(tf: str, cfg: dict, date_str: str) -> dict:
    t0 = time.perf_counter()
    features = cfg["features"]
    feats_hash = feature_hash(features)
    dir_idx = features.index("direction_sign")
    bar_ns = cfg["bar_ns"]
    path = cfg["path"]
    print(f"\n===== E19 {tf} start {datetime.now(timezone.utc).isoformat()} "
          f"avail={avail_mb():.0f}MB =====", flush=True)
    file_sha = sha256_file(path)
    print(f"[data] {path.name} sha256={file_sha}", flush=True)

    splits = load_splits(path, features, cfg["expected"])
    dev, reuse, holdout, fresh = splits["dev"], splits["reuse"], splits["holdout"], splits["fresh_dec"]

    res = train_model(dev, reuse, features)
    booster = res["model"]
    best_iter = res["best_iter"]

    split_results: dict[str, dict] = {}
    books_p = {}
    for name in ("reuse", "holdout", "fresh_dec"):
        d = splits[name]
        proba = predict_chunked(booster, d.X, best_iter)
        rm = row_metrics(proba, d.y)
        p_tp = proba[:, TP_CLASS].astype(np.float32)
        del proba
        groups = build_book(d, dir_idx)
        books_p[name] = p_tp
        bm = run_book(d, groups, bar_ns, p_tp=p_tp, take_all=False)
        day_min = int(d.timestamp.min() // DAY_NS)
        day_max = int(d.timestamp.max() // DAY_NS)
        take_all_rows = summarize_trades(d.r_net.astype(np.float64),
                                         d.timestamp // DAY_NS, day_min, day_max)
        take_all_seq = run_book(d, groups, bar_ns, p_tp=None, take_all=True)
        split_results[name] = {
            "row": rm, "book": bm, "take_all_rows_mean_r_net": float(d.r_net.mean()),
            "take_all_rows": take_all_rows, "take_all_sequential": take_all_seq,
            "groups": groups, "mean_r_net_rows": float(d.r_net.mean()),
        }
        print(f"[eval {tf} {name}] LL={rm['log_loss']:.6f} ECE15={rm['ece15']:.6f} "
              f"BrierTP={rm['brier_tp']:.6f} trades={bm['trades']} meanR={fmt(bm['mean_net_r'],6)} "
              f"PF={fmt(bm['profit_factor'],4)} LB={fmt(bm['lb95'],6)}", flush=True)
        gc.collect()

    # cost-tier sensitivity on holdout and fresh_dec (14 is base, 8 and 4 rescale cost)
    sensitivity: dict[str, dict[str, dict]] = {}
    for tier in COST_TIERS:
        tier_key = f"{int(tier)}bps"
        sensitivity[tier_key] = {}
        scale = tier / COST_BPS_BASE
        for name in ("holdout", "fresh_dec"):
            d = splits[name]
            if tier == COST_BPS_BASE:
                bm = split_results[name]["book"]
            else:
                cost2 = (d.cost_atr.astype(np.float32) * np.float32(scale))
                rnet2 = (d.r_gross - cost2).astype(np.float32)
                pstar2 = ((1.0 + cost2) / 3.0).astype(np.float32)
                bm = run_book(d, split_results[name]["groups"], bar_ns,
                              p_tp=books_p[name], r_net_override=rnet2, p_star_override=pstar2)
            sensitivity[tier_key][name] = bm
            print(f"[sensitivity {tf} {tier_key} {name}] trades={bm['trades']} "
                  f"meanR={fmt(bm['mean_net_r'],6)} PF={fmt(bm['profit_factor'],4)} "
                  f"LB={fmt(bm['lb95'],6)}", flush=True)

    # verdicts: primary fresh_dec (14 bps), context holdout (14 bps)
    gate_results, failure_reason = None, None
    verdict, gate_results, failure_reason = verdict_for(
        split_results["fresh_dec"]["book"], split_results["fresh_dec"]["row"])
    holdout_verdict, holdout_gates, holdout_reason = verdict_for(
        split_results["holdout"]["book"], split_results["holdout"]["row"])
    print(f"[verdict {tf}] fresh_dec={verdict} holdout={holdout_verdict}", flush=True)

    # artifact
    config = {
        "experiment_id": f"E19-{tf}", "timeframe": tf, "model_kind": "lgbm",
        "description": f"E15 model D parameters, pooled 3-class LightGBM, 45 features, no symbol categorical, {tf}",
        "feature_columns": features, "feature_hash": feats_hash,
        "uses_symbol_categorical": False, "model_params": LGBM_PARAMS,
        "num_boost_round_max": 400, "early_stopping_rounds": 30,
        "best_iteration": best_iter, "class_index_tp": TP_CLASS,
        "class_encoding": {"0": "-1 SL first", "1": "0 timeout", "2": "+1 TP first"},
        "decision_rule": "p_TP(side) >= row p_star; sequential non-overlapping per symbol via exit_bar",
        "sample_weight": "equal per-symbol weights (normalized mean 1), dev rows only",
        "seed": SEED, "training_split": "dev", "validation_split": "reuse",
        "rows_used": res["rows_used"], "rows_total": res["rows_total"],
        "label_spec": cfg["label_spec"], "cost_bps_base": COST_BPS_BASE,
        "horizon_bars": cfg["horizon"], "bar_ns": bar_ns,
        "dataset_path": f"research_lab/artifacts/{path.name}", "dataset_sha256": file_sha,
        "reuse_row_metrics": split_results["reuse"]["row"],
        "reuse_book_metrics": split_results["reuse"]["book"],
        "holdout_row_metrics": split_results["holdout"]["row"],
        "holdout_book_metrics": split_results["holdout"]["book"],
        "fresh_dec_row_metrics": split_results["fresh_dec"]["row"],
        "fresh_dec_book_metrics": split_results["fresh_dec"]["book"],
        "cost_sensitivity": sensitivity,
        "gate_results_fresh_dec": gate_results, "verdict_fresh_dec": verdict,
        "gate_results_holdout_14bps": holdout_gates, "verdict_holdout_14bps": holdout_verdict,
    }
    model_payload = {
        "model": booster, "kind": "lgbm", "best_iteration": best_iter,
        "feature_columns": features, "uses_symbol_categorical": False, "config": config,
    }
    artifact_saved = False
    artifact_mb = None
    try:
        joblib.dump(model_payload, cfg["model_path"], compress=0)
        size_mb = cfg["model_path"].stat().st_size / (1024 * 1024)
        if size_mb <= ARTIFACT_LIMIT_MB:
            cfg["config_path"].write_text(
                json.dumps(to_jsonable(config), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
            artifact_saved = True
            artifact_mb = size_mb
            print(f"[artifact {tf}] saved {cfg['model_path'].name} {size_mb:.2f}MB + "
                  f"{cfg['config_path'].name}", flush=True)
        else:
            cfg["model_path"].unlink(missing_ok=True)
            print(f"[artifact {tf}] skipped: {size_mb:.1f}MB > {ARTIFACT_LIMIT_MB}MB", flush=True)
    except Exception as e:
        cfg["model_path"].unlink(missing_ok=True)
        print(f"[artifact {tf}] failed/skipped: {e}", flush=True)

    result = {
        "timeframe": tf, "features": features, "feature_hash": feats_hash,
        "label_spec": cfg["label_spec"], "horizon": cfg["horizon"], "bar_ns": bar_ns,
        "dataset_path": f"research_lab/artifacts/{path.name}", "dataset_sha256": file_sha,
        "model": {k: v for k, v in res.items() if k != "model"},
        "splits": split_results, "sensitivity": sensitivity,
        "gate_results": gate_results, "verdict": verdict, "failure_reason": failure_reason,
        "holdout_gates_14bps": holdout_gates, "holdout_verdict_14bps": holdout_verdict,
        "holdout_reason_14bps": holdout_reason,
        "artifact_saved": artifact_saved, "artifact_mb": artifact_mb,
        "artifact_paths": ([f"research_lab/artifacts/{cfg['model_path'].name}",
                            f"research_lab/artifacts/{cfg['config_path'].name}"]
                           if artifact_saved else []),
        "elapsed_s": time.perf_counter() - t0,
    }
    # free split data and model (booster kept alive in payload until dumped above)
    del splits, dev, reuse, holdout, fresh, booster, model_payload, books_p
    gc.collect()
    print(f"[timeframe {tf}] done t={result['elapsed_s']:.1f}s peak={mem_status_mb()[1]:.0f}MB "
          f"avail={avail_mb():.0f}MB", flush=True)
    return result


def render_markdown(results: dict[str, dict], date_str: str) -> str:
    L: list[str] = []
    L.append("# E19 — Pooled 1h and 4h fee-aware LightGBM (19 symbols, fresh Dec vintage)")
    L.append("")
    L.append(f"**Date:** {date_str} · **Status:** DONE · **Family:** e19-mtf-1")
    L.append("**Question:** Does a pooled 3-class LightGBM trained on the new 1h and 4h fee-aware "
             "datasets (45 features, E15 model-D parameters, equal per-symbol weights) clear the "
             "pre-registered net-edge gates on the never-seen December 2026 vintage?")
    L.append("")
    L.append("## Combined summary")
    L.append("")
    L.append("| TF | Best iter | Fit s | LL reuse | LL holdout | LL fresh_dec | ECE15 holdout | ECE15 fresh_dec | Trades reuse / holdout / fresh | Fresh mean net R (14 bps) | Fresh PF | Fresh 95% LB | Fresh verdict | Holdout verdict (14 bps) |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---|")
    for tf in ("1h", "4h"):
        r = results[tf]
        sp = r["splits"]
        L.append(
            f"| {tf} | {r['model']['best_iter']} | {r['model']['fit_s']:.1f} | "
            f"{sp['reuse']['row']['log_loss']:.6f} | {sp['holdout']['row']['log_loss']:.6f} | "
            f"{sp['fresh_dec']['row']['log_loss']:.6f} | {sp['holdout']['row']['ece15']:.6f} | "
            f"{sp['fresh_dec']['row']['ece15']:.6f} | "
            f"{sp['reuse']['book']['trades']:,} / {sp['holdout']['book']['trades']:,} / {sp['fresh_dec']['book']['trades']:,} | "
            f"{fmt(sp['fresh_dec']['book']['mean_net_r'], 6)} | {fmt(sp['fresh_dec']['book']['profit_factor'], 4)} | "
            f"{fmt(sp['fresh_dec']['book']['lb95'], 6)} | {r['verdict']} | {r['holdout_verdict_14bps']} |"
        )
    L.append("")

    for tf in ("1h", "4h"):
        r = results[tf]
        sp = r["splits"]
        L.append(f"## {tf} timeframe")
        L.append("")
        L.append("| Item | Value |")
        L.append("|---|---|")
        L.append(f"| Dataset | `{r['dataset_path']}` sha256 `{r['dataset_sha256']}` |")
        L.append(f"| Rows | dev {r['model']['rows_used']:,} · reuse {sp['reuse']['row']['n']:,} · "
                 f"holdout {sp['holdout']['row']['n']:,} · fresh_dec {sp['fresh_dec']['row']['n']:,} |")
        L.append(f"| Labels | `{r['label_spec']}` (tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, "
                 f"horizon={r['horizon']}); p_star=(1+cost_atr)/3.0 |")
        L.append(f"| Features | 45; sha256 `{r['feature_hash']}` |")
        L.append(f"| Model | E15 model-D params, LightGBM 3-class unweighted, no symbol categorical, "
                 f"equal per-symbol weights; best iter {r['model']['best_iter']} (reuse LL "
                 f"{r['model']['val_ll']:.6f}); fit {r['model']['fit_s']:.1f}s |")
        L.append(f"| Decision rule | `p_TP(side) >= p_star`; sequential non-overlapping per symbol via `exit_bar`; "
                 f"day-block bootstrap 2,000 resamples seed {SEED} |")
        L.append("")
        L.append("### Row metrics")
        L.append("")
        L.append("| Split | Rows | Log loss | ECE15 (p_TP vs label==1) | Brier(p_TP) | Brier(3-class) | Macro-F1 |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        for name in ("reuse", "holdout", "fresh_dec"):
            rm = sp[name]["row"]
            L.append(f"| {name} | {rm['n']:,} | {rm['log_loss']:.6f} | {rm['ece15']:.6f} | "
                     f"{rm['brier_tp']:.6f} | {rm['brier_multi']:.6f} | {rm['macro_f1']:.4f} |")
        L.append("")
        L.append("### Book (14 bps round-trip) and take-all baseline")
        L.append("")
        L.append("| Split | Trades | Win rate | Mean net R | PF | 95% day-block LB | Take-all row mean r_net | Take-all sequential mean R |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for name in ("reuse", "holdout", "fresh_dec"):
            bm = sp[name]["book"]
            ta = sp[name]["take_all_rows_mean_r_net"]
            seq = sp[name]["take_all_sequential"]["mean_net_r"]
            L.append(f"| {name} | {bm['trades']:,} | {fmt_pct(bm['win_rate'])} | "
                     f"{fmt(bm['mean_net_r'], 6)} | {fmt(bm['profit_factor'], 4)} | "
                     f"{fmt(bm['lb95'], 6)} | {ta:.6f} | {fmt(seq, 6)} |")
        L.append("")
        L.append("### Cost-tier sensitivity (14 / 8 / 4 bps round-trip; sensitivity only, not separate candidates)")
        L.append("")
        L.append("| Tier | Split | Trades | Win rate | Mean net R | PF | 95% day-block LB |")
        L.append("|---|---|---:|---:|---:|---:|---:|")
        for tier in COST_TIERS:
            tk = f"{int(tier)}bps"
            for name in ("holdout", "fresh_dec"):
                bm = r["sensitivity"][tk][name]
                L.append(f"| {tk} | {name} | {bm['trades']:,} | {fmt_pct(bm['win_rate'])} | "
                         f"{fmt(bm['mean_net_r'], 6)} | {fmt(bm['profit_factor'], 4)} | {fmt(bm['lb95'], 6)} |")
        L.append("")
        L.append(f"### Verdict — {tf}")
        L.append("")
        f = sp["fresh_dec"]["book"]
        fr = sp["fresh_dec"]["row"]
        L.append("| Gate (fresh_dec primary) | Value | Threshold | Pass |")
        L.append("|---|---:|---|---|")
        g = r["gate_results"]
        L.append(f"| Net expectancy (mean net R) | {fmt(f['mean_net_r'], 6)} | > 0 | {'PASS' if g['net_expectancy_gt_0'] else 'FAIL'} |")
        L.append(f"| 95% day-block bootstrap LB | {fmt(f['lb95'], 6)} | > 0 | {'PASS' if g['boot_lb95_gt_0'] else 'FAIL'} |")
        L.append(f"| Profit factor | {fmt(f['profit_factor'], 4)} | >= 1.10 | {'PASS' if g['profit_factor_ge_1_10'] else 'FAIL'} |")
        L.append(f"| Sequential trades | {f['trades']:,} | >= 300 | {'PASS' if g['trades_ge_300'] else 'FAIL'} |")
        L.append(f"| ECE15 (p_TP vs label==1) | {fr['ece15']:.6f} | < 0.02 | {'PASS' if g['ece_lt_0_02'] else 'FAIL'} |")
        L.append("")
        L.append(f"Verdict ({tf}, fresh_dec): {r['verdict']}")
        L.append("")
        L.append(f"Failure reason / gate note: {r['failure_reason']}")
        L.append("")
        h = sp["holdout"]["book"]
        hr = sp["holdout"]["row"]
        hg = r["holdout_gates_14bps"]
        L.append(f"Context — 14 bps holdout verdict: {r['holdout_verdict_14bps']} "
                 f"(trades={h['trades']:,}, mean net R={fmt(h['mean_net_r'], 6)}, "
                 f"LB={fmt(h['lb95'], 6)}, PF={fmt(h['profit_factor'], 4)}, "
                 f"ECE15={hr['ece15']:.6f}; failed gates: "
                 f"{', '.join(k for k, v in hg.items() if k not in ('criterion', 'all_pass') and not v) or 'none'}).")
        L.append("")
        if r["artifact_saved"]:
            L.append(f"Artifact: `{r['artifact_paths'][0]}` ({r['artifact_mb']:.2f} MB) + "
                     f"`{r['artifact_paths'][1]}`.")
        else:
            L.append("Artifact: NOT saved (exceeded ~50 MB limit or failed).")
        L.append(f"Elapsed: {r['elapsed_s']:.1f} s.")
        L.append("")

    L.append("## Method notes")
    L.append("")
    L.append("- Fit on dev only (equal per-symbol sample weights); early stopping and iteration count on reuse "
             "multiclass log loss; holdout untouched during fitting; fresh_dec is the primary out-of-vintage gate.")
    L.append("- Book: per symbol, at each timestamp the long/short rows fire if `p_TP(side) >= p_star`; when both "
             "fire the higher p_TP is picked (tie -> long); after a trade all rows of that symbol are skipped until "
             "`entry timestamp + exit_bar * bar` has passed. Trades and net R come from the dataset labels.")
    L.append("- 95% LB is the 2.5th percentile of 2,000 day-block bootstrap resamples (seed 20261227) over UTC days.")
    L.append("- Cost sensitivity rescales `cost_atr' = cost_atr * bps/14`, `r_net' = r_gross - cost_atr'`, "
             "`p_star' = (1 + cost_atr') / 3.0`; model probabilities and labels are unchanged. Reported only as "
             "sensitivity, not as separate candidates.")
    L.append("- Verdict rule: PASS iff net expectancy > 0 and 95% LB > 0 and PF >= 1.10 and trades >= 300 and "
             "ECE15 < 0.02 on fresh_dec; REJECT if the gate fails with >= 100 trades; INCONCLUSIVE if fewer than "
             "100 trades (fewer than 300 trades and sign positive/undecided).")
    L.append("")
    return "\n".join(L) + "\n"


def main() -> int:
    t_start = time.perf_counter()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[start] E19 {datetime.now(timezone.utc).isoformat()} avail={avail_mb():.0f}MB", flush=True)

    results: dict[str, dict] = {}
    for tf in ("1h", "4h"):
        results[tf] = run_timeframe(tf, TIMEFRAMES[tf], date_str)

    RESULT_PATH.write_text(render_markdown(results, date_str), encoding="utf-8")
    print(f"[write] {RESULT_PATH}", flush=True)

    # Ledger entries
    entries = []
    for tf in ("1h", "4h"):
        r = results[tf]
        sp = r["splits"]
        artifacts = [
            "research_lab/experiments/e19_train.py",
            "research_lab/experiments/E19_RESULT.md",
        ] + r["artifact_paths"]
        entry = {
            "experiment_id": f"E19-{tf}",
            "date": date_str,
            "family_id": "e19-mtf-1",
            "trial_index": 1 if tf == "1h" else 2,
            "n_family": 2,
            "hypothesis": (
                f"A pooled 3-class LightGBM (E15 model-D parameters, 45 features, no symbol categorical, "
                f"equal per-symbol weights) trained on the new {tf} fee-aware dataset (19 symbols, "
                f"tp_atr=2.0 sl_atr=1.0 horizon={r['horizon']} atr_window=14 cost_bps=14) achieves positive "
                f"net expectancy with a positive 95% day-block LB, PF >= 1.10, >= 300 sequential trades and "
                f"ECE15 < 0.02 under the p_TP >= p_star rule on the never-seen December 2026 vintage."
            ),
            "data_vintage": f"e19_dataset_{tf} v1",
            "feature_hash": r["feature_hash"],
            "label_spec": r["label_spec"],
            "cost_tier": "14 bps round-trip (fee+slippage); sensitivity 8/4 bps reported separately",
            "split_scheme": "dev/reuse/holdout + fresh_dec",
            "holdout_id": "fresh_dec-2026",
            "holdout_looks_used": 1,
            "metrics": to_jsonable({
                "timeframe": tf,
                "dataset_path": r["dataset_path"],
                "dataset_sha256": r["dataset_sha256"],
                "feature_count": len(r["features"]),
                "model": r["model"],
                "reuse": {"row": sp["reuse"]["row"], "book": sp["reuse"]["book"],
                          "take_all_rows_mean_r_net": sp["reuse"]["take_all_rows_mean_r_net"],
                          "take_all_sequential": sp["reuse"]["take_all_sequential"]},
                "holdout": {"row": sp["holdout"]["row"], "book": sp["holdout"]["book"],
                            "take_all_rows_mean_r_net": sp["holdout"]["take_all_rows_mean_r_net"],
                            "take_all_sequential": sp["holdout"]["take_all_sequential"]},
                "fresh_dec": {"row": sp["fresh_dec"]["row"], "book": sp["fresh_dec"]["book"],
                              "take_all_rows_mean_r_net": sp["fresh_dec"]["take_all_rows_mean_r_net"],
                              "take_all_sequential": sp["fresh_dec"]["take_all_sequential"]},
                "cost_sensitivity_bps": r["sensitivity"],
                "holdout_14bps_verdict": r["holdout_verdict_14bps"],
                "holdout_14bps_gates": r["holdout_gates_14bps"],
                "model_params": LGBM_PARAMS,
                "artifact_saved": r["artifact_saved"],
                "artifact_mb": r["artifact_mb"],
                "elapsed_s": r["elapsed_s"],
                "peak_rss_mb": mem_status_mb()[1],
            }),
            "gate_results": r["gate_results"],
            "verdict": r["verdict"],
            "failure_reason": r["failure_reason"],
            "artifacts": artifacts,
        }
        entries.append(entry)
    append_ledger(entries)

    for tf in ("1h", "4h"):
        r = results[tf]
        print(f"[summary {tf}] fresh_dec trades={r['splits']['fresh_dec']['book']['trades']} "
              f"meanR={fmt(r['splits']['fresh_dec']['book']['mean_net_r'],6)} "
              f"LB={fmt(r['splits']['fresh_dec']['book']['lb95'],6)} "
              f"PF={fmt(r['splits']['fresh_dec']['book']['profit_factor'],4)} "
              f"ECE={r['splits']['fresh_dec']['row']['ece15']:.6f} verdict={r['verdict']} "
              f"holdout_verdict={r['holdout_verdict_14bps']}", flush=True)
    print(f"[done] total {time.perf_counter()-t_start:.1f}s peak={mem_status_mb()[1]:.0f}MB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
