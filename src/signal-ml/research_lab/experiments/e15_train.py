#!/usr/bin/env python3
"""E15 — pooled multi-symbol fee-aware 5m GBDT training, validation and single holdout look.

Models:
  A: HGB on 32 deduped repo features, majors only (no MTF/vol block, no alts)
  B: pooled HGB on 45 features + symbol categorical
  C: pooled LightGBM on 45 features + symbol categorical
  D: pooled LightGBM on 45 features without symbol categorical

Fit on dev, early stop/validate on reuse, select the model + iteration count by reuse
log loss, then evaluate the one selected model (plus baseline A and take-all) on the
sealed holdout.  Ablations (B-A, C-B) are computed on reuse only.

Outputs (under src/signal-ml/research_lab/):
  experiments/e15_train.py (this file), experiments/E15_RESULT.md,
  experiments/E15_metrics.json, experiments/LEDGER.json + LEDGER.jsonl (append),
  artifacts/e15_selected_model.joblib + e15_selected_config.json if <= ~150 MB.
"""

from __future__ import annotations

import gc
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import f1_score

SIGNAL_ML = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
EXPERIMENTS_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
sys.path.insert(0, str(SIGNAL_ML / "src"))
sys.path.insert(0, str(EXPERIMENTS_DIR))
import e15_build_dataset as bd  # noqa: E402

FEATURES = list(bd.FEATURE_COLUMNS)
REPO32 = list(bd.REPO32_COLUMNS)
MAJOR_SYMBOLS = list(bd.MAJOR_SYMBOLS)
ALT_SYMBOLS = list(bd.ALT_SYMBOLS)
SYMBOL_ORDER = MAJOR_SYMBOLS + ALT_SYMBOLS
SYMBOL_INDEX = {s: i for i, s in enumerate(SYMBOL_ORDER)}
MAJOR_CODES = set(range(len(MAJOR_SYMBOLS)))
DIR_IDX = FEATURES.index("direction_sign")
assert len(FEATURES) == 45 and len(REPO32) == 32 and FEATURES[:32] == REPO32 and DIR_IDX == 44

MAJORS_PATH = ARTIFACTS_DIR / "e15_dataset_majors.parquet"
ALTS_PATH = ARTIFACTS_DIR / "e15_dataset_alts.parquet"
RESULT_PATH = EXPERIMENTS_DIR / "E15_RESULT.md"
METRICS_PATH = EXPERIMENTS_DIR / "E15_metrics.json"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"
MODEL_PATH = ARTIFACTS_DIR / "e15_selected_model.joblib"
CONFIG_PATH = ARTIFACTS_DIR / "e15_selected_config.json"

EXPECTED_ROWS = {"dev": 4_273_668, "reuse": 2_637_880, "holdout": 994_080}
DATA_COLS = FEATURES + ["symbol", "timestamp", "split", "label", "r_net", "exit_bar", "p_star"]
FEATURE_HASH = hashlib.sha256("\n".join(FEATURES).encode("utf-8")).hexdigest()
SEED = 20261227
BAR_NS = 5 * 60 * 1_000_000_000
DAY_NS = 86_400 * 1_000_000_000
N_BOOT = 2000
MIN_AVAIL_MB = 800.0
ARTIFACT_LIMIT_MB = 150.0
TP_CLASS = 2  # label -1,0,+1 -> class 0,1,2; TP = label +1 = class 2

MODEL_DESC = {
    "A": "baseline HGB, 32 deduped repo features, majors-only (no MTF/vol block, no alts)",
    "B": "pooled HGB, 45 features + symbol categorical, all 19 symbols",
    "C": "pooled LightGBM, 45 features + symbol categorical, all 19 symbols",
    "D": "pooled LightGBM, 45 features without symbol categorical, all 19 symbols",
}
LABEL_SPEC = (
    "fee_aware_labels.labelled_bars tp_atr=2.0 sl_atr=1.0 horizon=48 atr_window=14 cost_bps=14.0 "
    "delta=0.0 (next-bar-open entry, adverse-first ties, timeout marked to market); "
    "p_star=(1.0+cost_atr)/3.0; 3-class TP-first(+1)/SL-first(-1)/timeout(0)"
)


class SplitData:
    __slots__ = (
        "name", "X", "y", "symbol", "timestamp", "r_net", "p_star", "exit_bar", "n",
        "label_counts", "mean_r_net",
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


def load_split(split: str) -> SplitData:
    expected = EXPECTED_ROWS[split]
    X = np.empty((expected, 46), dtype=np.float32)
    y = np.empty(expected, dtype=np.int8)
    sym = np.empty(expected, dtype=np.int8)
    ts = np.empty(expected, dtype=np.int64)
    r_net = np.empty(expected, dtype=np.float32)
    p_star = np.empty(expected, dtype=np.float32)
    exit_bar = np.empty(expected, dtype=np.int8)
    pos = 0
    t0 = time.perf_counter()
    for path in (MAJORS_PATH, ALTS_PATH):
        tbl = pq.read_table(path, columns=DATA_COLS, filters=[("split", "=", split)])
        m = tbl.num_rows
        end = pos + m
        for j, col in enumerate(FEATURES):
            X[pos:end, j] = tbl.column(col).to_numpy(zero_copy_only=False)
        enc = tbl.column("symbol").combine_chunks().dictionary_encode()
        lut = np.asarray([SYMBOL_INDEX[v] for v in enc.dictionary.to_pylist()], dtype=np.int8)
        codes = lut[enc.indices.to_numpy()]
        sym[pos:end] = codes
        X[pos:end, 45] = codes
        lab = tbl.column("label").to_numpy(zero_copy_only=False).astype(np.int8)
        y[pos:end] = lab + 1
        r_net[pos:end] = tbl.column("r_net").to_numpy(zero_copy_only=False)
        p_star[pos:end] = tbl.column("p_star").to_numpy(zero_copy_only=False)
        exit_bar[pos:end] = tbl.column("exit_bar").to_numpy(zero_copy_only=False)
        ts_np = tbl.column("timestamp").to_numpy(zero_copy_only=False)
        ts[pos:end] = ts_np.astype("datetime64[ns]").view("int64")
        pos = end
        del tbl, enc, codes, lut, lab, ts_np
        gc.collect()
    assert pos == expected, f"{split}: loaded {pos} != expected {expected}"
    d = SplitData()
    d.name = split
    d.X, d.y, d.symbol, d.timestamp = X, y, sym, ts
    d.r_net, d.p_star, d.exit_bar, d.n = r_net, p_star, exit_bar, expected
    counts = np.bincount(y, minlength=3)
    d.label_counts = {int(k - 1): int(counts[k]) for k in range(3)}
    d.mean_r_net = float(r_net.mean())
    print(f"[load {split}] rows={expected:,} symbols={len(np.unique(sym))} mean_r_net={d.mean_r_net:.6f} "
          f"t={time.perf_counter()-t0:.1f}s mem={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB", flush=True)
    return d


def equal_symbol_weights(symbol: np.ndarray, n_symbols: int) -> np.ndarray:
    counts = np.bincount(symbol, minlength=n_symbols).astype(np.float64)
    w = 1.0 / counts[symbol]
    w *= len(symbol) / w.sum()
    return w


def ece_equal_width(p: np.ndarray, y: np.ndarray, n_bins: int = 15) -> tuple[float, list[dict]]:
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = len(p)
    bins = np.minimum((p * n_bins).astype(np.int64), n_bins - 1)
    ece = 0.0
    table = []
    for k in range(n_bins):
        mask = bins == k
        cnt = int(mask.sum())
        if cnt:
            mp = float(p[mask].mean())
            ob = float(y[mask].mean())
            gap = abs(mp - ob)
            ece += cnt / n * gap
            lo, hi = k / n_bins, (k + 1) / n_bins
            table.append({"bin": k, "lo": lo, "hi": hi, "n": cnt, "mean_p": mp, "obs_rate": ob, "gap": gap})
    return float(ece), table


def decile_table(p: np.ndarray, y: np.ndarray) -> list[dict]:
    order = np.argsort(np.asarray(p), kind="mergesort")
    out = []
    for i, idx in enumerate(np.array_split(order, 10)):
        if len(idx) == 0:
            out.append({"decile": i + 1, "n": 0, "mean_p": None, "obs_rate": None, "gap": None})
            continue
        mp = float(np.asarray(p)[idx].mean())
        ob = float(np.asarray(y)[idx].mean())
        out.append({"decile": i + 1, "n": int(len(idx)), "mean_p": mp, "obs_rate": ob, "gap": mp - ob})
    return out


def row_metrics(proba: np.ndarray, y: np.ndarray, detailed: bool = False) -> dict:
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
    ece, bins = ece_equal_width(p_tp, y_tp, 15)
    pred = np.argmax(proba, axis=1)
    out = {
        "n": int(n), "log_loss": ll, "ece15": ece, "brier_tp": brier_tp,
        "brier_multi": brier_multi, "macro_f1": float(f1_score(y, pred, average="macro")),
    }
    if detailed:
        out["deciles"] = decile_table(p_tp, y_tp)
        out["ece15_bins"] = bins
    return out


class BookIndex:
    __slots__ = ("groups",)

    def __init__(self):
        self.groups = []


def build_book(data: SplitData) -> BookIndex:
    book = BookIndex()
    t0 = time.perf_counter()
    for s in range(len(SYMBOL_ORDER)):
        idx = np.flatnonzero(data.symbol == s)
        if len(idx) == 0:
            book.groups.append(None)
            continue
        assert len(idx) % 2 == 0, f"symbol {s}: odd row count {len(idx)}"
        ts = data.timestamp[idx]
        dirs = data.X[idx, DIR_IDX]
        order = idx[np.lexsort((-dirs, ts))]
        pair = order.reshape(-1, 2)
        assert np.all(data.timestamp[pair[:, 0]] == data.timestamp[pair[:, 1]])
        assert np.all(data.X[pair[:, 0], DIR_IDX] == 1.0) and np.all(data.X[pair[:, 1], DIR_IDX] == -1.0)
        book.groups.append((pair.astype(np.int32), data.timestamp[pair[:, 0]]))
    print(f"[book {data.name}] groups={sum(len(g[1]) for g in book.groups if g is not None):,} "
          f"t={time.perf_counter()-t0:.1f}s", flush=True)
    return book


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


def run_book(data: SplitData, book: BookIndex, p_tp: np.ndarray | None = None, take_all: bool = False) -> dict:
    r_list: list[float] = []
    day_list: list[int] = []
    for grp in book.groups:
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
            ps0 = data.p_star[idx0]
            ps1 = data.p_star[idx1]
            fire0 = p0 >= ps0
            fire1 = p1 >= ps1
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
            r_list.append(float(data.r_net[row]))
            day_list.append(t // DAY_NS)
            blocked = t + int(data.exit_bar[row]) * BAR_NS
            pos = int(np.searchsorted(ts_ev, blocked, side="right"))
    day_min = int(data.timestamp.min() // DAY_NS)
    day_max = int(data.timestamp.max() // DAY_NS)
    return summarize_trades(np.asarray(r_list, dtype=np.float64), np.asarray(day_list, dtype=np.int64), day_min, day_max)


def is_mem_error(e: BaseException) -> bool:
    msg = str(e).lower()
    return isinstance(e, MemoryError) or "memory" in msg or "allocate" in msg


def halve_train(X, y, sym, version):
    sel = np.sort(np.random.default_rng(SEED + version).choice(len(y), size=len(y) // 2, replace=False))
    return X[sel], y[sel], sym[sel]


def train_hgb(name: str, Xtr, ytr, symtr, n_symbols: int, Xva, yva, cat_idx: int | None):
    factor = 1
    rows_total = len(ytr)
    Xcur, ycur, symcur = Xtr, ytr, symtr
    while True:
        try:
            if avail_mb() < MIN_AVAIL_MB:
                raise MemoryError(f"MemAvailable {avail_mb():.0f}MB < {MIN_AVAIL_MB:.0f}MB")
            w = equal_symbol_weights(symcur, n_symbols)
            cat = [cat_idx] if cat_idx is not None else None
            model = HistGradientBoostingClassifier(
                loss="log_loss", learning_rate=0.05, max_iter=300, max_leaf_nodes=31,
                min_samples_leaf=20, l2_regularization=0.0, max_bins=255,
                early_stopping=True, scoring="loss", n_iter_no_change=20, tol=1e-4,
                validation_fraction=None, random_state=SEED, verbose=0, categorical_features=cat,
            )
            t0 = time.perf_counter()
            model.fit(Xcur, ycur, sample_weight=w, X_val=Xva, y_val=yva)
            fit_s = time.perf_counter() - t0
            scores = np.asarray(model.validation_score_, dtype=np.float64)
            best_iter = int(np.argmax(scores))
            if best_iter < 1:
                best_iter = 1
            if len(model._predictors) > best_iter:
                model._predictors = model._predictors[:best_iter]
            print(f"[fit HGB {name}] rows={len(ycur):,} factor=1/{factor} trees={len(model._predictors)} "
                  f"fit={fit_s:.1f}s val_scores_ll={-scores[best_iter]:.6f} mem={mem_status_mb()[0]:.0f}MB "
                  f"avail={avail_mb():.0f}MB", flush=True)
            return {"model": model, "kind": "hgb", "best_iter": best_iter, "fit_s": fit_s,
                    "rows_used": len(ycur), "rows_total": rows_total, "subsample_factor": factor}
        except Exception as e:
            if not is_mem_error(e) or len(ycur) < 100_000:
                raise
            print(f"[fit HGB {name}] memory pressure: {e}; halving rows {len(ycur):,} -> {len(ycur)//2:,}", flush=True)
            Xcur, ycur, symcur = halve_train(Xcur, ycur, symcur, factor)
            factor *= 2
            gc.collect()


def train_lgbm(name: str, Xtr, ytr, symtr, n_symbols: int, Xva, yva, cat_idx: int | None, feature_names: list[str]):
    factor = 1
    rows_total = len(ytr)
    Xcur, ycur, symcur = Xtr, ytr, symtr
    while True:
        dtrain = dvalid = None
        try:
            if avail_mb() < MIN_AVAIL_MB:
                raise MemoryError(f"MemAvailable {avail_mb():.0f}MB < {MIN_AVAIL_MB:.0f}MB")
            w = equal_symbol_weights(symcur, n_symbols)
            params = {
                "objective": "multiclass", "num_class": 3, "metric": "multi_logloss",
                "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 20,
                "lambda_l2": 0.0, "feature_fraction": 1.0, "bagging_fraction": 1.0,
                "bagging_freq": 0, "max_bin": 255, "seed": SEED, "deterministic": True,
                "num_threads": 0, "verbosity": -1,
            }
            cat_feature = [cat_idx] if cat_idx is not None else []
            dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
            dtrain = lgb.Dataset(Xcur, label=ycur, weight=w, categorical_feature=cat_feature,
                                 feature_name=feature_names, params=dparams)
            dvalid = lgb.Dataset(Xva, label=yva, reference=dtrain, categorical_feature=cat_feature,
                                 feature_name=feature_names, params=dparams)
            evals: dict = {}
            t0 = time.perf_counter()
            booster = lgb.train(params, dtrain, num_boost_round=400, valid_sets=[dvalid],
                                valid_names=["reuse"],
                                callbacks=[lgb.record_evaluation(evals), lgb.early_stopping(30, verbose=False)])
            fit_s = time.perf_counter() - t0
            best_iter = int(booster.best_iteration or booster.current_iteration())
            try:
                booster.free_dataset()
            except Exception:
                pass
            del dtrain, dvalid
            dtrain = dvalid = None
            gc.collect()
            print(f"[fit LGBM {name}] rows={len(ycur):,} factor=1/{factor} trees={best_iter} "
                  f"fit={fit_s:.1f}s valid_ll={evals['reuse']['multi_logloss'][best_iter-1]:.6f} "
                  f"mem={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB", flush=True)
            return {"model": booster, "kind": "lgbm", "best_iter": best_iter, "fit_s": fit_s,
                    "rows_used": len(ycur), "rows_total": rows_total, "subsample_factor": factor}
        except Exception as e:
            for obj in (dtrain, dvalid):
                try:
                    del obj
                except Exception:
                    pass
            gc.collect()
            if not is_mem_error(e) or len(ycur) < 100_000:
                raise
            print(f"[fit LGBM {name}] memory pressure: {e}; halving rows {len(ycur):,} -> {len(ycur)//2:,}", flush=True)
            Xcur, ycur, symcur = halve_train(Xcur, ycur, symcur, factor)
            factor *= 2
            gc.collect()


def predict_proba_model(res: dict, X: np.ndarray) -> np.ndarray:
    if res["kind"] == "hgb":
        return res["model"].predict_proba(X)
    return res["model"].predict(X, num_iteration=res["best_iter"])


def eval_on_split(res: dict, X_eval: np.ndarray, data: SplitData, book: BookIndex, detailed: bool = False):
    proba = predict_proba_model(res, X_eval)
    rm = row_metrics(proba, data.y, detailed=detailed)
    p_tp = proba[:, TP_CLASS].astype(np.float32)
    del proba
    bm = run_book(data, book, p_tp=p_tp, take_all=False)
    del p_tp
    gc.collect()
    return rm, bm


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


def pf_pass(pf) -> bool:
    if isinstance(pf, str):
        return pf == "inf"
    return pf is not None and float(pf) >= 1.10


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


def append_ledger(entry: dict) -> bool:
    text = LEDGER_JSON_PATH.read_text(encoding="utf-8")
    try:
        existing = json.loads(text)
    except Exception:
        existing = []
    if any(str(e.get("experiment_id", "")).upper() == "E15" for e in existing if isinstance(e, dict)):
        print("[ledger] E15 already present; skipping append", flush=True)
        return False
    stripped = text.rstrip()
    assert stripped.endswith("]"), "LEDGER.json does not end with ']'"
    before = stripped[:-1].rstrip()
    block = json.dumps(entry, indent=2, ensure_ascii=True)
    block = "\n".join("  " + line for line in block.splitlines())
    sep = "\n" if before.endswith("[") else ",\n"
    new_text = before + sep + block + "\n]\n"
    LEDGER_JSON_PATH.write_text(new_text, encoding="utf-8")
    jsonl_text = LEDGER_JSONL_PATH.read_text(encoding="utf-8")
    with LEDGER_JSONL_PATH.open("a", encoding="utf-8") as fh:
        if jsonl_text and not jsonl_text.endswith("\n"):
            fh.write("\n")
        fh.write(json.dumps(entry, ensure_ascii=True) + "\n")
    print("[ledger] appended E15 to LEDGER.json and LEDGER.jsonl", flush=True)
    return True


def main() -> int:
    t_start = time.perf_counter()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[start] E15 {datetime.now(timezone.utc).isoformat()} avail={avail_mb():.0f}MB", flush=True)
    majors_sha = sha256_file(MAJORS_PATH)
    alts_sha = sha256_file(ALTS_PATH)
    print(f"[data] sha256 majors={majors_sha} alts={alts_sha}", flush=True)

    dev = load_split("dev")
    reuse = load_split("reuse")
    book_reuse = build_book(reuse)
    print(f"[mem after load] rss={mem_status_mb()[0]:.0f}MB peak={mem_status_mb()[1]:.0f}MB avail={avail_mb():.0f}MB", flush=True)

    results: dict[str, dict] = {}

    # ---- Model A: baseline HGB, 32 repo features, majors-only dev ----
    maj_mask = dev.symbol < len(MAJOR_SYMBOLS)
    Xtr_A = np.ascontiguousarray(dev.X[maj_mask, :32])
    ytr_A = dev.y[maj_mask].copy()
    symtr_A = dev.symbol[maj_mask].copy()
    Xva_A = np.ascontiguousarray(reuse.X[:, :32])
    resA = train_hgb("A", Xtr_A, ytr_A, symtr_A, len(MAJOR_SYMBOLS), Xva_A, reuse.y, cat_idx=None)
    rmA, bmA = eval_on_split(resA, Xva_A, reuse, book_reuse)
    results["A"] = {**resA, "reuse_row": rmA, "reuse_book": bmA}
    del Xtr_A, ytr_A, symtr_A, Xva_A
    gc.collect()

    # ---- Model B: pooled HGB, 45 features + symbol categorical ----
    resB = train_hgb("B", dev.X, dev.y, dev.symbol, len(SYMBOL_ORDER), reuse.X, reuse.y, cat_idx=45)
    rmB, bmB = eval_on_split(resB, reuse.X, reuse, book_reuse)
    results["B"] = {**resB, "reuse_row": rmB, "reuse_book": bmB}

    # ---- Model C: pooled LightGBM, 45 features + symbol categorical ----
    names_C = FEATURES + ["symbol_cat"]
    resC = train_lgbm("C", dev.X, dev.y, dev.symbol, len(SYMBOL_ORDER), reuse.X, reuse.y,
                      cat_idx=45, feature_names=names_C)
    rmC, bmC = eval_on_split(resC, reuse.X, reuse, book_reuse)
    results["C"] = {**resC, "reuse_row": rmC, "reuse_book": bmC}

    # ---- Model D: pooled LightGBM, 45 features without symbol categorical ----
    resD = train_lgbm("D", dev.X[:, :45], dev.y, dev.symbol, len(SYMBOL_ORDER),
                      reuse.X[:, :45], reuse.y, cat_idx=None, feature_names=FEATURES)
    rmD, bmD = eval_on_split(resD, reuse.X[:, :45], reuse, book_reuse)
    results["D"] = {**resD, "reuse_row": rmD, "reuse_book": bmD}

    # selection by reuse log loss across A-D; iteration already chosen per model on reuse
    selected_id = min(["A", "B", "C", "D"], key=lambda k: results[k]["reuse_row"]["log_loss"])
    selected = results[selected_id]
    print(f"[select] selected={selected_id} reuse_ll={selected['reuse_row']['log_loss']:.6f} "
          f"iter={selected['best_iter']} | " +
          " ".join(f"{k}:{results[k]['reuse_row']['log_loss']:.6f}" for k in "ABCD"), flush=True)

    reuse_summary = {
        k: {
            "description": MODEL_DESC[k], "kind": results[k]["kind"], "best_iter": results[k]["best_iter"],
            "fit_s": results[k]["fit_s"], "rows_used": results[k]["rows_used"],
            "rows_total": results[k]["rows_total"], "subsample_factor": results[k]["subsample_factor"],
            "row": results[k]["reuse_row"], "book": results[k]["reuse_book"],
        } for k in "ABCD"
    }

    # free dev/reuse arrays before loading holdout; keep selected + baseline A models only
    for k in list(results):
        if k not in (selected_id, "A"):
            results[k]["model"] = None
    del dev, reuse, book_reuse
    gc.collect()
    print(f"[mem before holdout] rss={mem_status_mb()[0]:.0f}MB peak={mem_status_mb()[1]:.0f}MB avail={avail_mb():.0f}MB", flush=True)

    # ---- Single sealed holdout look: selected + baseline A + take-all ----
    ho = load_split("holdout")
    book_ho = build_book(ho)
    sel_res = results[selected_id]
    if selected_id == "A":
        Xsel = ho.X[:, :32]
    elif selected_id == "D":
        Xsel = ho.X[:, :45]
    else:
        Xsel = ho.X
    rm_sel, bm_sel = eval_on_split(sel_res, Xsel, ho, book_ho, detailed=(selected_id == selected_id))
    rm_A_ho, bm_A_ho = eval_on_split(results["A"], ho.X[:, :32], ho, book_ho, detailed=False)
    day_min_ho = int(ho.timestamp.min() // DAY_NS)
    day_max_ho = int(ho.timestamp.max() // DAY_NS)
    row_takeall = summarize_trades(
        ho.r_net.astype(np.float64), ho.timestamp // DAY_NS, day_min_ho, day_max_ho
    )
    seq_takeall = run_book(ho, book_ho, p_tp=None, take_all=True)

    # ---- Gate + verdict ----
    gates = {
        "net_expectancy_gt_0": bool(bm_sel["mean_net_r"] is not None and bm_sel["mean_net_r"] > 0),
        "boot_lb95_gt_0": bool(bm_sel["lb95"] is not None and bm_sel["lb95"] > 0),
        "profit_factor_ge_1_10": bool(pf_pass(bm_sel["profit_factor"])),
        "trades_ge_300": bool(bm_sel["trades"] >= 300),
        "ece_lt_0_02": bool(rm_sel["ece15"] < 0.02),
    }
    gate_results = {
        "criterion": "net expectancy > 0 with 95% day-block LB > 0 AND PF >= 1.10 AND trades >= 300 AND ECE15 < 0.02 on the single sealed holdout",
        **gates,
    }
    if bm_sel["trades"] < 300:
        verdict = "INCONCLUSIVE"
    elif all(gates.values()):
        verdict = "PASS"
    else:
        verdict = "REJECT"
    gate_results["all_pass"] = bool(verdict == "PASS")
    if verdict == "PASS":
        failure_reason = "none — all holdout gates passed"
    else:
        failed = [k for k, v in gates.items() if not v]
        failure_reason = f"{verdict}: failed gates {', '.join(failed)}; holdout trades={bm_sel['trades']}, mean_net_r={fmt(bm_sel['mean_net_r'],6)}, lb95={fmt(bm_sel['lb95'],6)}, PF={fmt(bm_sel['profit_factor'],4)}, ECE15={fmt(rm_sel['ece15'],6)}"
        if verdict == "INCONCLUSIVE":
            failure_reason = "INCONCLUSIVE: holdout trade count " + str(bm_sel["trades"]) + " < 300; " + failure_reason.split("; ", 1)[1]
    print(f"[holdout] verdict={verdict} trades={bm_sel['trades']} mean={bm_sel['mean_net_r']} "
          f"lb95={bm_sel['lb95']} pf={bm_sel['profit_factor']} ece={rm_sel['ece15']}", flush=True)

    # ---- Ablations on reuse only ----
    abl = {}
    for left, right in (("B", "A"), ("C", "B"), ("C", "D")):
        abl[f"{left}-{right}"] = {
            "delta_log_loss": reuse_summary[left]["row"]["log_loss"] - reuse_summary[right]["row"]["log_loss"],
            "delta_mean_net_r": reuse_summary[left]["book"]["mean_net_r"] - reuse_summary[right]["book"]["mean_net_r"],
            "delta_ece15": reuse_summary[left]["row"]["ece15"] - reuse_summary[right]["row"]["ece15"],
        }

    # ---- Artifact (selected model + config) ----
    artifact_saved = False
    artifact_size_mb = None
    config_size_mb = None
    config = {
        "experiment_id": "E15", "selected_model": selected_id, "description": MODEL_DESC[selected_id],
        "model_kind": sel_res["kind"], "feature_columns": FEATURES,
        "uses_symbol_categorical": selected_id in ("B", "C"), "feature_hash": FEATURE_HASH,
        "best_iteration": sel_res["best_iter"], "class_index_tp": TP_CLASS,
        "class_encoding": {"0": "-1 SL first", "1": "0 timeout", "2": "+1 TP first"},
        "decision_rule": "p_TP >= row p_star (EV >= 0 at 2.0/1.0 ATR bracket with own cost)",
        "sample_weight": "equal per-symbol weights (normalized mean 1)",
        "seed": SEED, "training_split": "dev", "validation_split": "reuse",
        "rows_used": sel_res["rows_used"], "rows_total": sel_res["rows_total"],
        "subsample_factor": sel_res["subsample_factor"],
        "reuse_row_metrics": reuse_summary[selected_id]["row"],
        "reuse_book_metrics": reuse_summary[selected_id]["book"],
        "holdout_row_metrics": {k: v for k, v in rm_sel.items() if k not in ("deciles", "ece15_bins")},
        "holdout_book_metrics": bm_sel, "gate_results": gate_results, "verdict": verdict,
    }
    model_payload = {
        "model": sel_res["model"], "kind": sel_res["kind"], "best_iteration": sel_res["best_iter"],
        "selected_model": selected_id, "feature_columns": FEATURES, "uses_symbol_categorical": selected_id in ("B", "C"),
        "config": config,
    }
    try:
        joblib.dump(model_payload, MODEL_PATH, compress=0)
        size_mb = MODEL_PATH.stat().st_size / (1024 * 1024)
        if size_mb <= ARTIFACT_LIMIT_MB - 1.0:
            CONFIG_PATH.write_text(json.dumps(to_jsonable(config), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
            artifact_saved = True
            artifact_size_mb = size_mb
            config_size_mb = CONFIG_PATH.stat().st_size / (1024 * 1024)
            print(f"[artifact] saved {MODEL_PATH.name} {size_mb:.2f}MB + {CONFIG_PATH.name} {config_size_mb:.4f}MB", flush=True)
        else:
            MODEL_PATH.unlink(missing_ok=True)
            artifact_size_mb = size_mb
            print(f"[artifact] skipped: model joblib {size_mb:.1f}MB exceeds ~{ARTIFACT_LIMIT_MB:.0f}MB limit", flush=True)
    except Exception as e:
        artifact_saved = False
        MODEL_PATH.unlink(missing_ok=True)
        print(f"[artifact] failed/skipped: {e}", flush=True)

    # ---- Metrics payload / result markdown / ledger ----
    peak_mb = mem_status_mb()[1]
    data_vintage = (
        "E15 pooled 5m panel 7,905,628 rows = majors 4,261,830 + alts 3,643,798 (19 symbols, both sides, "
        "45 features + 8 label/outcome fields); dev 4,273,668 (<2026-01-01), reuse 2,637,880 "
        "(2026-01-01..2026-08-31), holdout 994,080 (2026-09-01..2026-11-30); "
        f"majors sha256 {majors_sha}; alts sha256 {alts_sha}"
    )
    split_scheme = (
        "dev <2026-01-01 (fit); reuse 2026-01-01..2026-08-31 (early stopping/validation + ablations only); "
        "sealed holdout 2026-09-01..2026-11-30 (single look)"
    )
    holdout_table = {
        "selected_model": selected_id,
        "selected": {"row": rm_sel, "book": bm_sel},
        "baseline_A": {"row": rm_A_ho, "book": bm_A_ho},
        "take_all_sequential": seq_takeall,
        "take_all_all_rows": row_takeall,
    }
    metrics_payload = {
        "experiment_id": "E15", "date": date_str, "family_id": "5m-pooled-gbdt-1",
        "feature_hash": FEATURE_HASH, "feature_count": len(FEATURES), "seed": SEED,
        "data": {
            "files": [
                {"path": str(MAJORS_PATH.relative_to(SIGNAL_ML)), "sha256": majors_sha, "bytes": MAJORS_PATH.stat().st_size, "rows": 4_261_830},
                {"path": str(ALTS_PATH.relative_to(SIGNAL_ML)), "sha256": alts_sha, "bytes": ALTS_PATH.stat().st_size, "rows": 3_643_798},
            ],
            "rows": {"dev": EXPECTED_ROWS["dev"], "reuse": EXPECTED_ROWS["reuse"], "holdout": EXPECTED_ROWS["holdout"]},
            "symbols": SYMBOL_ORDER, "major_symbols": MAJOR_SYMBOLS, "alt_symbols": ALT_SYMBOLS,
            "label_spec": LABEL_SPEC, "cost_tier": "14 bps round-trip (fee+slippage)",
        },
        "models": reuse_summary, "selected_model": selected_id,
        "selection_reason": f"lowest reuse log loss ({reuse_summary[selected_id]['row']['log_loss']:.6f}) among A-D; iteration count {selected['best_iter']} chosen by reuse early stopping / log loss",
        "ablations_reuse_only": abl, "holdout_single_look": holdout_table,
        "gate_results": gate_results, "verdict": verdict, "failure_reason": failure_reason,
        "fit_times_s": {k: reuse_summary[k]["fit_s"] for k in "ABCD"},
        "peak_rss_mb": peak_mb, "elapsed_s": time.perf_counter() - t_start,
        "artifact": {"saved": artifact_saved, "model_path": "research_lab/artifacts/e15_selected_model.joblib" if artifact_saved else None,
                     "config_path": "research_lab/artifacts/e15_selected_config.json" if artifact_saved else None,
                     "model_mb": artifact_size_mb, "config_mb": config_size_mb,
                     "note": "saved (well below ~150MB)" if artifact_saved else "skipped due to ~150MB artifact budget or error"},
    }
    METRICS_PATH.write_text(json.dumps(to_jsonable(metrics_payload), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Result markdown
    lines: list[str] = []
    lines.append("# E15 — Pooled multi-symbol fee-aware 5m GBDT (core model rebuild)")
    lines.append("")
    lines.append(f"**Date:** {date_str} · **Status:** DONE · **Family:** 5m-pooled-gbdt-1")
    lines.append("**Question:** Does a pooled 7-major + 12-alt fee-aware 5m GBDT (deduped repo features, reparameterised windows, closed-candle 1h MTF, compact vol-regime block, symbol categorical, equal per-symbol weights) beat the majors-only HGB on log-loss and reach a net-positive economic cell?")
    lines.append("")
    lines.append("## Dataset / split / feature banner")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| Dataset | E15 pooled 5m parquet panel, 7,905,628 rows (majors 4,261,830 + alts 3,643,798) |")
    lines.append(f"| Symbols | 7 majors: {', '.join(MAJOR_SYMBOLS)}; 12 alts: {', '.join(ALT_SYMBOLS)} |")
    lines.append(f"| Files | `research_lab/artifacts/e15_dataset_majors.parquet` sha256 `{majors_sha}`; `e15_dataset_alts.parquet` sha256 `{alts_sha}` |")
    lines.append(f"| Split rows | dev **{EXPECTED_ROWS['dev']:,}** (<2026-01-01) · reuse **{EXPECTED_ROWS['reuse']:,}** (2026-01-01..2026-08-31) · holdout **{EXPECTED_ROWS['holdout']:,}** (2026-09-01..2026-11-30) |")
    lines.append(f"| Labels | `fee_aware_labels.labelled_bars` tp_atr=2.0 sl_atr=1.0 horizon=48 atr_window=14 cost_bps=14.0 delta=0.0; 3-class TP-first(+1)/SL-first(-1)/timeout(0); p_star=(1+cost_atr)/3.0 |")
    lines.append(f"| Features | 45: 32 deduped repo features + 5 closed-candle 1h MTF + 4 vol-regime + 4 barrier/request fields; SHA-256 of newline-joined feature names = `{FEATURE_HASH}` |")
    lines.append("| Sample weighting | Equal per-symbol weights (normalized mean 1), dev rows only |")
    lines.append("| Validation | Fit on dev; early-stopping/validation and iteration count on reuse; select by reuse log loss |")
    lines.append("| Decision rule | Trade row if `p_TP(side) >= p_star` (row's own fee-aware threshold); sequential non-overlapping per-symbol book |")
    lines.append("")
    lines.append("## Models and reuse validation metrics")
    lines.append("")
    lines.append("| ID | Model | Features / symbols | Best iter | Dev rows used | Fit s | Reuse LL | Reuse ECE15 | Reuse macro-F1 | Reuse trades | Reuse mean net R | Reuse PF |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k in "ABCD":
        r = reuse_summary[k]
        desc = {
            "A": "HGB baseline (majors only, 32 repo feats)",
            "B": "HGB pooled (45 feats + symbol cat)",
            "C": "LightGBM pooled (45 feats + symbol cat)",
            "D": "LightGBM pooled (45 feats, no symbol cat)",
        }[k]
        lines.append(
            f"| {k} | {desc} | {len(REPO32) if k == 'A' else 45} feats; {'7 majors' if k == 'A' else '19 symbols'} | "
            f"{r['best_iter']} | {r['rows_used']:,} | {r['fit_s']:.1f} | {r['row']['log_loss']:.6f} | "
            f"{r['row']['ece15']:.6f} | {r['row']['macro_f1']:.4f} | {r['book']['trades']:,} | "
            f"{fmt(r['book']['mean_net_r'],6)} | {fmt(r['book']['profit_factor'],4)} |"
        )
    lines.append("")
    lines.append(f"**Selected model:** **{selected_id}** — {MODEL_DESC[selected_id]}. Selected because it had the lowest reuse log loss "
                 f"({reuse_summary[selected_id]['row']['log_loss']:.6f}); chosen iteration count **{selected['best_iter']}** trees by reuse early stopping. "
                 f"Rows used for fit: {selected['rows_used']:,}/{selected['rows_total']:,} (subsample factor 1/{selected['subsample_factor']}).")
    lines.append("")
    lines.append("## Ablations — reuse only (holdout not touched for ablations)")
    lines.append("")
    lines.append("| Comparison | Δ log loss (left − right) | Δ mean net R (left − right) | Δ ECE15 |")
    lines.append("|---|---:|---:|---:|")
    for key in ("B-A", "C-B", "C-D"):
        a = abl[key]
        label = {"B-A": "B − A (pooling + extra features + symbol cat vs baseline)", "C-B": "C − B (LightGBM vs HGB, same features/symbol cat)", "C-D": "C − D (symbol categorical effect, diagnostic)"}[key]
        lines.append(f"| {label} | {a['delta_log_loss']:+.6f} | {a['delta_mean_net_r']:+.6f} | {a['delta_ece15']:+.6f} |")
    lines.append("")
    lines.append("## Holdout — single sealed look (2026-09-01 → 2026-11-30)")
    lines.append("")
    lines.append("Economic rows are the pre-registered sequential non-overlapping book per symbol (one position per symbol at a time; rows of that symbol skipped until the exit bar has passed; same-timestamp long/short ties choose higher p_TP, baseline/take-all long first). LL/ECE/Brier are over all holdout rows for the row-level probability model.")
    lines.append("")
    lines.append("| Row | Trades | Win rate | Mean net R | PF | 95% day-block LB | Log loss | ECE15 | Brier(p_TP) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    lines.append(f"| Selected model {selected_id} — economic book | {bm_sel['trades']:,} | {fmt_pct(bm_sel['win_rate'])} | {fmt(bm_sel['mean_net_r'],6)} | {fmt(bm_sel['profit_factor'],4)} | {fmt(bm_sel['lb95'],6)} | {rm_sel['log_loss']:.6f} | {rm_sel['ece15']:.6f} | {rm_sel['brier_tp']:.6f} |")
    lines.append(f"| Baseline HGB A — economic book | {bm_A_ho['trades']:,} | {fmt_pct(bm_A_ho['win_rate'])} | {fmt(bm_A_ho['mean_net_r'],6)} | {fmt(bm_A_ho['profit_factor'],4)} | {fmt(bm_A_ho['lb95'],6)} | {rm_A_ho['log_loss']:.6f} | {rm_A_ho['ece15']:.6f} | {rm_A_ho['brier_tp']:.6f} |")
    lines.append(f"| Take-all — sequential book (long-first) | {seq_takeall['trades']:,} | {fmt_pct(seq_takeall['win_rate'])} | {fmt(seq_takeall['mean_net_r'],6)} | {fmt(seq_takeall['profit_factor'],4)} | {fmt(seq_takeall['lb95'],6)} | n/a | n/a | n/a |")
    lines.append(f"| Take-all — all candidate rows (reference only, non-sequential) | {row_takeall['trades']:,} | {fmt_pct(row_takeall['win_rate'])} | {fmt(row_takeall['mean_net_r'],6)} | {fmt(row_takeall['profit_factor'],4)} | {fmt(row_takeall['lb95'],6)} | n/a | n/a | n/a |")
    lines.append("")
    lines.append("## Gate components — selected model on holdout")
    lines.append("")
    lines.append("| Gate | Value | Threshold | Pass |")
    lines.append("|---|---:|---|---|")
    lines.append(f"| Net expectancy (mean net R) | {fmt(bm_sel['mean_net_r'],6)} | > 0 | {'PASS' if gates['net_expectancy_gt_0'] else 'FAIL'} |")
    lines.append(f"| 95% day-block bootstrap lower bound | {fmt(bm_sel['lb95'],6)} | > 0 | {'PASS' if gates['boot_lb95_gt_0'] else 'FAIL'} |")
    lines.append(f"| Profit factor | {fmt(bm_sel['profit_factor'],4)} | >= 1.10 | {'PASS' if gates['profit_factor_ge_1_10'] else 'FAIL'} |")
    lines.append(f"| Sequential trades | {bm_sel['trades']:,} | >= 300 | {'PASS' if gates['trades_ge_300'] else 'FAIL'} |")
    lines.append(f"| ECE (p_TP vs label==1, 15 equal-width bins) | {rm_sel['ece15']:.6f} | < 0.02 | {'PASS' if gates['ece_lt_0_02'] else 'FAIL'} |")
    lines.append("")
    lines.append(f"Verdict: {verdict}")
    lines.append("")
    lines.append(f"Failure reason / gate note: {failure_reason}")
    lines.append("")
    lines.append("## Calibration decile table — selected model on holdout (p_TP vs label==1)")
    lines.append("")
    lines.append("| Decile (equal-frequency by p_TP) | N | Mean p_TP | Observed TP rate | Gap (mean p − observed) |")
    lines.append("|---:|---:|---:|---:|---:|")
    for row in rm_sel["deciles"]:
        lines.append(f"| {row['decile']} | {row['n']:,} | {fmt(row['mean_p'],6)} | {fmt(row['obs_rate'],6)} | {fmt(row['gap'],6)} |")
    lines.append("")
    lines.append("## Memory, fit times, artifacts and notes")
    lines.append("")
    lines.append(f"- Peak process RSS (VmHWM): **{peak_mb:.0f} MB**; wall elapsed **{time.perf_counter()-t_start:.1f} s**; fit times: " + ", ".join(f"{k}={reuse_summary[k]['fit_s']:.1f}s" for k in "ABCD") + ".")
    lines.append(f"- Subsample factors: " + ", ".join(f"{k}=1/{reuse_summary[k]['subsample_factor']}" for k in "ABCD") + " (no memory-pressure halving unless factor > 1).")
    if artifact_saved:
        lines.append(f"- Selected model artifact saved: `research_lab/artifacts/e15_selected_model.joblib` ({artifact_size_mb:.2f} MB) + `e15_selected_config.json` ({config_size_mb:.4f} MB); combined well below ~150 MB.")
    else:
        lines.append(f"- Selected model artifact NOT saved: model joblib `{MODEL_PATH.name}` exceeded the ~150 MB budget or failed (size {fmt(artifact_size_mb,2)} MB); config also skipped. See E15_metrics.json/ledger.")
    lines.append("- Evaluation book rule: per symbol rows processed by timestamp; first row with `p_TP >= p_star` opens at most one virtual position; all rows of that symbol skipped until `exit_bar` bars after entry has passed (next eligible timestamp > entry timestamp + exit_bar*5m); then next signal allowed. At a shared long/short timestamp among firing rows, the higher p_TP wins (tie → long). Count trades and sum row `r_net` from the dataset labels.")
    lines.append("- 95% LB is the 2.5th percentile of 2,000 day-block bootstrap resamples (seed 20261227) over all UTC calendar days in the split; row-level take-all is reported only as a reference and is not sequential.")
    lines.append("- Holdout was touched once for the selected model, baseline A, and take-all; no holdout ablations. Reuse block is the previously scored dev-gate block and is not promoted as a holdout.")
    lines.append("- Environment: Python 3.14 venv, scikit-learn 1.9.0 HistGradientBoostingClassifier, LightGBM 4.7.0, no CatBoost; no Docker/container training; no git writes.")
    lines.append("")
    RESULT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[write] {RESULT_PATH} and {METRICS_PATH}", flush=True)

    # ---- Ledger entry ----
    artifacts = [
        "research_lab/experiments/E15_RESULT.md",
        "research_lab/experiments/E15_metrics.json",
        "research_lab/experiments/e15_train.py",
    ]
    if artifact_saved:
        artifacts += ["research_lab/artifacts/e15_selected_model.joblib", "research_lab/artifacts/e15_selected_config.json"]
    entry = {
        "experiment_id": "E15",
        "date": date_str,
        "family_id": "5m-pooled-gbdt-1",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": "A pooled 7-major + 12-alt fee-aware 5m GBDT with deduped repo features, reparameterised windows, closed-candle 1h MTF, compact vol-regime block, symbol categorical and equal per-symbol weights beats the majors-only 32-feature HGB on log-loss and reaches a net-positive fee-aware economic cell.",
        "data_vintage": data_vintage,
        "feature_hash": FEATURE_HASH,
        "label_spec": LABEL_SPEC,
        "cost_tier": "14 bps round-trip (fee+slippage)",
        "split_scheme": split_scheme,
        "holdout_id": "fresh-2026-09..2026-11",
        "holdout_looks_used": 1,
        "metrics": to_jsonable({
            "n_rows": {"dev": EXPECTED_ROWS["dev"], "reuse": EXPECTED_ROWS["reuse"], "holdout": EXPECTED_ROWS["holdout"]},
            "feature_count": len(FEATURES),
            "selected_model": selected_id,
            "selected_model_description": MODEL_DESC[selected_id],
            "selection_rule": "lowest reuse log loss among A-D; per-model iteration count chosen on reuse early stopping",
            "models": reuse_summary,
            "ablations_reuse_only": abl,
            "holdout_selected": {"row": rm_sel, "book": bm_sel},
            "holdout_baseline_A": {"row": rm_A_ho, "book": bm_A_ho},
            "holdout_take_all_sequential": seq_takeall,
            "holdout_take_all_rows": row_takeall,
            "fit_times_s": {k: reuse_summary[k]["fit_s"] for k in "ABCD"},
            "peak_rss_mb": peak_mb,
            "artifact": metrics_payload["artifact"],
        }),
        "gate_results": gate_results,
        "verdict": verdict,
        "failure_reason": failure_reason,
        "artifacts": artifacts,
    }
    append_ledger(entry)
    print(f"[done] total {time.perf_counter()-t_start:.1f}s peak={peak_mb:.0f}MB verdict={verdict}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
