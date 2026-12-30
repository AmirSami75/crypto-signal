#!/usr/bin/env python3
"""E16-pilot — exploratory pre-registered gate screen on the frozen E15 rule.

This is an EXPLORATORY screen only: E15 already looked at the 2026-09..11
holdout once (and rejected the base rule), so this second holdout read is not
confirmatory and makes no promotion claim.  The reuse block is the prior
validation block, not a fresh holdout.

Base book (unchanged E15 model D): freeze the saved LightGBM booster (45
features in saved order, no symbol categorical, 91 trees), predict p_TP =
P(label==+1 | x), and take the pre-registered sequential non-overlapping
per-symbol book where entry fires if p_TP >= p_star.

Twelve pre-registered gate cells, each an AND condition on the base rule:
  a  EV margin 0.01        p_TP - p_star >= 0.01
  b  EV margin 0.02        p_TP - p_star >= 0.02
  c  EV margin 0.05        p_TP - p_star >= 0.05
  d  US session            13 <= UTC hour < 20
  e  funding-proximity skip exclude entries <15 min from 00/08/16 UTC
  f  cost_atr <= 0.25
  g  cost_atr <= 0.15
  h  long side only        direction_sign == +1
  i  short side only       direction_sign == -1
  j  vol regime            atr_pct_rank_720 >= 0.2
  k,l  top two non-redundant pairwise AND combinations of a-j chosen on
       REUSE ONLY (highest reuse mean net R with >=300 reuse trades; nested
       pairs a&b, a&c, b&c, f&g excluded because they collapse to one gate).
Holdout is not inspected until the 12 cells are fixed.

Outputs (only these files + ledger entries):
  research_lab/experiments/e16_gate_screen.py
  research_lab/experiments/E16_RESULT.md
  research_lab/experiments/E16_cells.csv
  research_lab/experiments/LEDGER.json + LEDGER.jsonl (append one entry)
"""

from __future__ import annotations

import csv
import gc
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pyarrow.parquet as pq

EXPERIMENTS_DIR = Path(__file__).resolve().parent
SIGNAL_ML = Path(__file__).resolve().parents[2]
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"

MAJORS_PATH = ARTIFACTS_DIR / "e15_dataset_majors.parquet"
ALTS_PATH = ARTIFACTS_DIR / "e15_dataset_alts.parquet"
MODEL_PATH = ARTIFACTS_DIR / "e15_selected_model.joblib"
CONFIG_PATH = ARTIFACTS_DIR / "e15_selected_config.json"
RESULT_PATH = EXPERIMENTS_DIR / "E16_RESULT.md"
CELLS_CSV_PATH = EXPERIMENTS_DIR / "E16_cells.csv"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"

EXPECTED_ROWS = {"reuse": 2_637_880, "holdout": 994_080}
SPLITS = ("reuse", "holdout")
SEED = 20261227
N_BOOT = 2000
BAR_NS = 5 * 60 * 1_000_000_000
DAY_NS = 86_400 * 1_000_000_000
HOUR_NS = 3600 * 1_000_000_000
MINUTE_NS = 60 * 1_000_000_000
CHUNK = 200_000
TP_CLASS = 2
MIN_COMBO_TRADES = 300
FUNDING_PROXIMITY_MIN = 15
SINGLE_IDS = tuple("abcdefghij")
NESTED_PAIRS = {("a", "b"), ("a", "c"), ("b", "c"), ("f", "g")}

MODEL_CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
FEATURES = list(MODEL_CONFIG["feature_columns"])
assert len(FEATURES) == 45, f"expected 45 features, got {len(FEATURES)}"
assert FEATURES[-1] == "direction_sign"
assert "atr_pct_rank_720" in FEATURES
DIR_IDX = FEATURES.index("direction_sign")
ATR_RANK_IDX = FEATURES.index("atr_pct_rank_720")
FEATURE_HASH = hashlib.sha256("\n".join(FEATURES).encode("utf-8")).hexdigest()
assert FEATURE_HASH == MODEL_CONFIG["feature_hash"]

CELL_NAMES = {
    "a": ("ev_margin_0.01", "p_TP - p_star >= 0.01"),
    "b": ("ev_margin_0.02", "p_TP - p_star >= 0.02"),
    "c": ("ev_margin_0.05", "p_TP - p_star >= 0.05"),
    "d": ("us_session_13_20", "13 <= UTC hour < 20"),
    "e": ("funding_prox_skip_15m", "exclude entry dist < 15m from 00/08/16 UTC"),
    "f": ("cost_atr_le_0.25", "cost_atr <= 0.25"),
    "g": ("cost_atr_le_0.15", "cost_atr <= 0.15"),
    "h": ("long_only", "direction_sign == +1"),
    "i": ("short_only", "direction_sign == -1"),
    "j": ("vol_regime_atr_rank_ge_0.2", "atr_pct_rank_720 >= 0.2"),
}


class SplitData:
    __slots__ = ("name", "X", "p_tp", "timestamp", "r_net", "p_star", "cost_atr",
                 "exit_bar", "symbol", "n")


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


def load_model() -> tuple[dict, object, int]:
    payload = joblib.load(MODEL_PATH)
    assert payload.get("kind") == "lgbm"
    assert payload.get("selected_model") == "D"
    assert not payload.get("uses_symbol_categorical", False)
    assert list(payload["feature_columns"]) == FEATURES
    booster = payload["model"]
    assert list(booster.feature_name()) == FEATURES
    best_iter = int(payload["best_iteration"])
    assert best_iter == int(MODEL_CONFIG["best_iteration"]) == 91
    return payload, booster, best_iter


def load_split(split: str) -> SplitData:
    expected = EXPECTED_ROWS[split]
    X = np.empty((expected, len(FEATURES)), dtype=np.float32)
    timestamp = np.empty(expected, dtype=np.int64)
    r_net = np.empty(expected, dtype=np.float32)
    p_star = np.empty(expected, dtype=np.float32)
    cost_atr = np.empty(expected, dtype=np.float32)
    exit_bar = np.empty(expected, dtype=np.int8)
    symbol = np.empty(expected, dtype=np.int16)
    sym_map: dict[str, int] = {}
    cols = FEATURES + ["symbol", "timestamp", "r_net", "exit_bar", "p_star", "cost_atr"]
    pos = 0
    t0 = time.perf_counter()
    for path in (MAJORS_PATH, ALTS_PATH):
        tbl = pq.read_table(path, columns=cols, filters=[("split", "=", split)])
        m = tbl.num_rows
        end = pos + m
        for j, col in enumerate(FEATURES):
            X[pos:end, j] = tbl.column(col).to_numpy(zero_copy_only=False)
        enc = tbl.column("symbol").combine_chunks().dictionary_encode()
        dic = enc.dictionary.to_pylist()
        lut = np.empty(len(dic), dtype=np.int16)
        for k, v in enumerate(dic):
            if v not in sym_map:
                sym_map[v] = len(sym_map)
            lut[k] = sym_map[v]
        symbol[pos:end] = lut[enc.indices.to_numpy()]
        ts_np = tbl.column("timestamp").to_numpy(zero_copy_only=False)
        timestamp[pos:end] = ts_np.astype("datetime64[ns]").view("int64")
        r_net[pos:end] = tbl.column("r_net").to_numpy(zero_copy_only=False)
        p_star[pos:end] = tbl.column("p_star").to_numpy(zero_copy_only=False)
        cost_atr[pos:end] = tbl.column("cost_atr").to_numpy(zero_copy_only=False)
        exit_bar[pos:end] = tbl.column("exit_bar").to_numpy(zero_copy_only=False).astype(np.int8)
        pos = end
        del tbl, enc, ts_np
        gc.collect()
    assert pos == expected, f"{split}: loaded {pos} != expected {expected}"
    d = SplitData()
    d.name, d.X, d.timestamp, d.r_net = split, X, timestamp, r_net
    d.p_star, d.cost_atr, d.exit_bar, d.symbol = p_star, cost_atr, exit_bar, symbol
    d.p_tp = np.empty(expected, dtype=np.float32)
    d.n = expected
    print(f"[load {split}] rows={expected:,} symbols={len(sym_map)} "
          f"t={time.perf_counter()-t0:.1f}s rss={mem_status_mb()[0]:.0f}MB avail={avail_mb():.0f}MB",
          flush=True)
    return d


def predict_p_tp(data: SplitData, booster: object, best_iter: int) -> None:
    t0 = time.perf_counter()
    out = data.p_tp
    for start in range(0, data.n, CHUNK):
        end = min(start + CHUNK, data.n)
        Xc = np.ascontiguousarray(data.X[start:end])
        proba = booster.predict(Xc, num_iteration=best_iter)
        assert proba.shape == (end - start, 3), f"unexpected proba shape {proba.shape}"
        out[start:end] = proba[:, TP_CLASS].astype(np.float32)
        del Xc, proba
    print(f"[predict {data.name}] rows={data.n:,} chunks={(data.n+CHUNK-1)//CHUNK} "
          f"t={time.perf_counter()-t0:.1f}s", flush=True)


def build_book(data: SplitData) -> list[tuple[np.ndarray, np.ndarray]]:
    groups = []
    t0 = time.perf_counter()
    n_sym = int(data.symbol.max()) + 1
    for s in range(n_sym):
        idx = np.flatnonzero(data.symbol == s)
        if len(idx) == 0:
            continue
        assert len(idx) % 2 == 0, f"symbol {s}: odd row count {len(idx)}"
        ts = data.timestamp[idx]
        dirs = data.X[idx, DIR_IDX]
        order = idx[np.lexsort((-dirs, ts))]
        pair = order.reshape(-1, 2)
        assert np.all(data.timestamp[pair[:, 0]] == data.timestamp[pair[:, 1]])
        assert np.all(data.X[pair[:, 0], DIR_IDX] == 1.0)
        assert np.all(data.X[pair[:, 1], DIR_IDX] == -1.0)
        groups.append((pair.astype(np.int32), data.timestamp[pair[:, 0]]))
    print(f"[book {data.name}] symbols={len(groups)} pairs={sum(len(g[1]) for g in groups):,} "
          f"t={time.perf_counter()-t0:.1f}s", flush=True)
    return groups


def build_single_masks(data: SplitData) -> dict[str, np.ndarray]:
    ts = data.timestamp
    hour = (ts // HOUR_NS) % 24
    mins_in_8h = (ts // MINUTE_NS) % 480
    dist_funding_min = np.minimum(mins_in_8h, 480 - mins_in_8h)
    p_ev = data.p_tp.astype(np.float64) - data.p_star.astype(np.float64)
    cost = data.cost_atr
    atr_rank = data.X[:, ATR_RANK_IDX]
    dirs = data.X[:, DIR_IDX]
    masks = {
        "a": p_ev >= 0.01,
        "b": p_ev >= 0.02,
        "c": p_ev >= 0.05,
        "d": (hour >= 13) & (hour < 20),
        "e": dist_funding_min >= FUNDING_PROXIMITY_MIN,  # skip dist < 15m
        "f": cost <= 0.25,
        "g": cost <= 0.15,
        "h": dirs > 0,
        "i": dirs < 0,
        "j": atr_rank >= 0.2,
    }
    return {k: np.asarray(v, dtype=bool) for k, v in masks.items()}


class DayBootstrap:
    def __init__(self, data: SplitData):
        self.day_min = int(data.timestamp.min() // DAY_NS)
        self.day_max = int(data.timestamp.max() // DAY_NS)
        self.n_days = self.day_max - self.day_min + 1
        rng = np.random.default_rng(SEED)
        self.pick = rng.integers(0, self.n_days, size=(N_BOOT, self.n_days))

    def summarize(self, r: np.ndarray, day: np.ndarray) -> dict:
        n = len(r)
        if n == 0:
            return {"trades": 0, "win_rate": None, "mean_net_r": None,
                    "profit_factor": None, "total_net_r": 0.0, "lb95": None,
                    "days_with_trades": 0}
        pos = float(r[r > 0].sum())
        neg = float(r[r < 0].sum())
        if neg < 0:
            pf: float | str = pos / abs(neg)
        else:
            pf = "inf" if pos > 0 else "n/a"
        sums = np.zeros(self.n_days, dtype=np.float64)
        cnts = np.zeros(self.n_days, dtype=np.int64)
        di = day - self.day_min
        np.add.at(sums, di, r)
        np.add.at(cnts, di, 1)
        boot_sums = sums[self.pick].sum(axis=1)
        boot_cnts = cnts[self.pick].sum(axis=1)
        valid = boot_cnts > 0
        lb = float(np.percentile(boot_sums[valid] / boot_cnts[valid], 2.5)) if valid.any() else None
        return {
            "trades": int(n),
            "win_rate": float((r > 0).mean()),
            "mean_net_r": float(r.mean()),
            "profit_factor": float(pf) if isinstance(pf, float) else pf,
            "total_net_r": float(r.sum()),
            "lb95": lb,
            "days_with_trades": int((cnts > 0).sum()),
        }


def run_book(data: SplitData, book: list[tuple[np.ndarray, np.ndarray]],
             gate_mask: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    r_list: list[float] = []
    day_list: list[int] = []
    p_tp = data.p_tp
    p_star = data.p_star
    r_net = data.r_net
    exit_bar = data.exit_bar
    for pair, ts_g in book:
        idx0, idx1 = pair[:, 0], pair[:, 1]
        p0 = p_tp[idx0]
        p1 = p_tp[idx1]
        fire0 = p0 >= p_star[idx0]
        fire1 = p1 >= p_star[idx1]
        if gate_mask is not None:
            fire0 &= gate_mask[idx0]
            fire1 &= gate_mask[idx1]
        fired = fire0 | fire1
        gidx = np.flatnonzero(fired)
        if len(gidx) == 0:
            continue
        pick0 = fire0[gidx] & (~fire1[gidx] | (p0[gidx] >= p1[gidx]))
        rows = np.where(pick0, idx0[gidx], idx1[gidx])
        ts_ev = ts_g[gidx]
        pos = 0
        ne = len(rows)
        while pos < ne:
            t = int(ts_ev[pos])
            row = int(rows[pos])
            r_list.append(float(r_net[row]))
            day_list.append(t // DAY_NS)
            blocked = t + int(exit_bar[row]) * BAR_NS
            pos = int(np.searchsorted(ts_ev, blocked, side="right"))
    return np.asarray(r_list, dtype=np.float64), np.asarray(day_list, dtype=np.int64)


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


def pf_rank(m: dict) -> float:
    pf = m["profit_factor"]
    if isinstance(pf, str):
        return float("inf") if pf == "inf" else -1e9
    return float(pf) if pf is not None else -1e9


def to_jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        v = float(obj)
        return v if math.isfinite(v) else str(v)
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else str(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def append_ledger(entry: dict) -> None:
    text = LEDGER_JSON_PATH.read_text(encoding="utf-8")
    try:
        existing = json.loads(text)
    except Exception:
        existing = []
    target = entry["experiment_id"]
    if any(str(e.get("experiment_id", "")) == target for e in existing if isinstance(e, dict)):
        print(f"[ledger] {target} already present; skipping append", flush=True)
        return
    stripped = text.rstrip()
    assert stripped.endswith("]"), "LEDGER.json does not end with ']'"
    before = stripped[:-1].rstrip()
    block = json.dumps(to_jsonable(entry), indent=2, ensure_ascii=True)
    block = "\n".join("  " + line for line in block.splitlines())
    sep = "\n" if before.endswith("[") else ",\n"
    LEDGER_JSON_PATH.write_text(before + sep + block + "\n]\n", encoding="utf-8")
    jsonl_text = LEDGER_JSONL_PATH.read_text(encoding="utf-8") if LEDGER_JSONL_PATH.exists() else ""
    with LEDGER_JSONL_PATH.open("a", encoding="utf-8") as fh:
        if jsonl_text and not jsonl_text.endswith("\n"):
            fh.write("\n")
        fh.write(json.dumps(to_jsonable(entry), ensure_ascii=True) + "\n")
    print(f"[ledger] appended {target} to LEDGER.json and LEDGER.jsonl", flush=True)


def cell_row(cid: str, name: str, gate: str, m: dict, base: dict) -> dict:
    bt = base["trades"]
    ret = (m["trades"] / bt) if bt else None
    return {
        "cell_id": cid, "name": name, "gate": gate,
        "trades": m["trades"], "retention": ret,
        "win_rate": m["win_rate"], "mean_net_r": m["mean_net_r"],
        "profit_factor": m["profit_factor"], "lb95": m["lb95"],
        "total_net_r": m["total_net_r"], "days_with_trades": m["days_with_trades"],
    }


def fmt_metric_row(row: dict) -> str:
    return (f"| {row['cell_id']} | {row['name']} | {row['gate']} | {row['trades']:,} | "
            f"{fmt(row['retention'], 4)} | {fmt_pct(row['win_rate'])} | "
            f"{fmt(row['mean_net_r'], 6)} | {fmt(row['profit_factor'], 4)} | "
            f"{fmt(row['lb95'], 6)} |")


def main() -> int:
    t_start = time.perf_counter()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[start] E16-pilot {datetime.now(timezone.utc).isoformat()} avail={avail_mb():.0f}MB",
          flush=True)
    payload, booster, best_iter = load_model()
    majors_sha = sha256_file(MAJORS_PATH)
    alts_sha = sha256_file(ALTS_PATH)
    print(f"[model] selected={payload['selected_model']} kind={payload['kind']} "
          f"best_iter={best_iter} features={len(FEATURES)} feature_hash={FEATURE_HASH}", flush=True)
    print(f"[data] sha256 majors={majors_sha} alts={alts_sha}", flush=True)

    # ---------------- reuse block: base + singles + combo selection ----------------
    reuse = load_split("reuse")
    predict_p_tp(reuse, booster, best_iter)
    book_reuse = build_book(reuse)
    boot_reuse = DayBootstrap(reuse)
    base_reuse = boot_reuse.summarize(*run_book(reuse, book_reuse))
    print(f"[base reuse] trades={base_reuse['trades']:,} mean={base_reuse['mean_net_r']:.6f} "
          f"pf={base_reuse['profit_factor']:.4f} lb95={base_reuse['lb95']:.6f}", flush=True)
    assert base_reuse["trades"] == 3639, base_reuse
    assert abs(base_reuse["mean_net_r"] - (-0.07575392957795211)) < 1e-5, base_reuse
    assert abs(base_reuse["profit_factor"] - 0.8926794811935183) < 1e-4, base_reuse
    assert abs(base_reuse["lb95"] - (-0.12336357314711675)) < 1e-5, base_reuse

    masks_reuse = build_single_masks(reuse)
    reuse_metrics: dict[str, dict] = {}
    for cid in SINGLE_IDS:
        reuse_metrics[cid] = boot_reuse.summarize(*run_book(reuse, book_reuse, masks_reuse[cid]))
        print(f"[reuse {cid}] trades={reuse_metrics[cid]['trades']:,} "
              f"mean={fmt(reuse_metrics[cid]['mean_net_r'], 6)} "
              f"ret={reuse_metrics[cid]['trades']/base_reuse['trades']:.4f}", flush=True)

    pair_metrics: dict[tuple[str, str], dict] = {}
    pair_elig = 0
    for i, ci in enumerate(SINGLE_IDS):
        for cj in SINGLE_IDS[i + 1:]:
            if (ci, cj) in NESTED_PAIRS:
                continue
            pair_elig += 1
            pmask = masks_reuse[ci] & masks_reuse[cj]
            pair_metrics[(ci, cj)] = boot_reuse.summarize(*run_book(reuse, book_reuse, pmask))
    assert pair_elig == 41, pair_elig
    eligible = [(pair, m) for pair, m in pair_metrics.items()
                if m["trades"] >= MIN_COMBO_TRADES and m["mean_net_r"] is not None]
    assert len(eligible) >= 2, f"only {len(eligible)} combo pairs with >= {MIN_COMBO_TRADES} trades"
    eligible.sort(key=lambda x: (-x[1]["mean_net_r"], -pf_rank(x[1]), -x[1]["trades"], x[0]))
    top2 = eligible[:2]
    print(f"[combo select reuse-only] eligible={len(eligible)}/{pair_elig} "
          f"top={[(p, round(m['mean_net_r'], 6), m['trades']) for p, m in top2]}", flush=True)

    cell_defs = [
        {"cell_id": cid, "name": CELL_NAMES[cid][0], "gate": CELL_NAMES[cid][1], "pair": None}
        for cid in SINGLE_IDS
    ]
    for idx, (pair, _m) in enumerate(top2):
        cid = "k" if idx == 0 else "l"
        ci, cj = pair
        cell_defs.append({
            "cell_id": cid,
            "name": f"combo_{ci}_{cj}",
            "gate": f"({ci} {CELL_NAMES[ci][1]}) AND ({cj} {CELL_NAMES[cj][1]})",
            "pair": pair,
        })
        reuse_metrics[cid] = _m
    assert len(cell_defs) == 12

    del reuse, book_reuse, boot_reuse, masks_reuse
    gc.collect()

    # ---------------- holdout block: evaluate fixed 12 cells once (exploratory) ----------------
    hold = load_split("holdout")
    predict_p_tp(hold, booster, best_iter)
    book_hold = build_book(hold)
    boot_hold = DayBootstrap(hold)
    base_hold = boot_hold.summarize(*run_book(hold, book_hold))
    print(f"[base holdout] trades={base_hold['trades']:,} mean={base_hold['mean_net_r']:.6f} "
          f"pf={base_hold['profit_factor']:.4f} lb95={base_hold['lb95']:.6f}", flush=True)
    assert base_hold["trades"] == 2163, base_hold
    assert abs(base_hold["mean_net_r"] - (-0.1003938489399809)) < 1e-5, base_hold
    assert abs(base_hold["profit_factor"] - 0.8590037002726953) < 1e-4, base_hold
    assert abs(base_hold["lb95"] - (-0.15673422227204614)) < 1e-5, base_hold

    masks_hold = build_single_masks(hold)
    hold_metrics: dict[str, dict] = {}
    for cell in cell_defs:
        cid = cell["cell_id"]
        pair = cell["pair"]
        if pair is None:
            gmask = masks_hold[cid]
        else:
            gmask = masks_hold[pair[0]] & masks_hold[pair[1]]
        hold_metrics[cid] = boot_hold.summarize(*run_book(hold, book_hold, gmask))
        print(f"[holdout {cid}] trades={hold_metrics[cid]['trades']:,} "
              f"mean={fmt(hold_metrics[cid]['mean_net_r'], 6)} "
              f"ret={hold_metrics[cid]['trades']/base_hold['trades']:.4f}", flush=True)

    del hold, book_hold, boot_hold, masks_hold
    gc.collect()

    # ---------------- build tables ----------------
    base_rows = {
        "reuse": cell_row("base", "base E15 rule", "p_TP >= p_star (sequential book)",
                          base_reuse, base_reuse),
        "holdout": cell_row("base", "base E15 rule", "p_TP >= p_star (sequential book)",
                            base_hold, base_hold),
    }
    rows_by_block: dict[str, list[dict]] = {}
    for block, metrics, base in (("reuse", reuse_metrics, base_reuse),
                                 ("holdout", hold_metrics, base_hold)):
        rows = []
        for cell in cell_defs:
            cid = cell["cell_id"]
            rows.append(cell_row(cid, cell["name"], cell["gate"], metrics[cid], base))
        rows_by_block[block] = rows

    # Compact CSV: base + 12 cells per block.
    with CELLS_CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cell_id", "name", "gate", "block", "trades", "retention", "win_rate",
                    "mean_net_r", "profit_factor", "lb95", "total_net_r", "days_with_trades"])
        for block in SPLITS:
            for row in [base_rows[block]] + rows_by_block[block]:
                w.writerow([
                    row["cell_id"], row["name"], row["gate"], block, row["trades"],
                    "" if row["retention"] is None else f"{row['retention']:.4f}",
                    "" if row["win_rate"] is None else f"{row['win_rate']:.6f}",
                    "" if row["mean_net_r"] is None else f"{row['mean_net_r']:.6f}",
                    row["profit_factor"] if isinstance(row["profit_factor"], str)
                    else ("" if row["profit_factor"] is None else f"{row['profit_factor']:.4f}"),
                    "" if row["lb95"] is None else f"{row['lb95']:.6f}",
                    f"{row['total_net_r']:.4f}",
                    row["days_with_trades"],
                ])
    print(f"[write] {CELLS_CSV_PATH}", flush=True)

    # ---------------- markdown ----------------
    lines: list[str] = []
    lines.append("# E16-pilot — Exploratory pre-registered execution-gate screen on the E15 rule")
    lines.append("")
    lines.append(f"**Date:** {date_str} · **Status:** EXPLORATORY · **Family:** exec-gates-1")
    lines.append("**Question:** On top of the frozen E15 model D selection rule (`p_TP >= p_star`, "
                 "sequential non-overlapping per-symbol book), do 12 pre-registered execution-gate "
                 "cells improve trade quality on reuse and on the already-burned holdout?")
    lines.append("")
    lines.append("## Pre-registration note (exploratory only)")
    lines.append("")
    lines.append("- **12 cells pre-registered before evaluating holdout:** `a`–`j` are singles; `k` and `l` are the "
                 "two most promising non-redundant pairwise AND combinations of `a`–`j` chosen on **reuse only** "
                 f"(highest reuse mean net R with at least {MIN_COMBO_TRADES} reuse trades; nested pairs "
                 "`a&b`, `a&c`, `b&c`, `f&g` excluded because they collapse to a single gate). "
                 f"{pair_elig} pairwise combinations were eligible for selection.")
    lines.append("- **No confirmatory claim:** the 2026-09..11 holdout was already looked at once in E15 and "
                 "rejected there, so this second read is burned for confirmation. The reuse block is a prior "
                 "validation block, not a fresh holdout. **Treat every number below as exploratory.**")
    lines.append("- **Base book (unchanged):** frozen `research_lab/artifacts/e15_selected_model.joblib` "
                 "(LightGBM, 91 trees, 45 features in saved order, no symbol categorical); predict `p_TP` = "
                 "class +1 probability; entry fires iff `p_TP >= p_star`; at a shared long/short timestamp "
                 "the higher `p_TP` wins (tie -> long); after entry all rows of that symbol are skipped until "
                 "the entry timestamp plus `exit_bar` 5m bars has passed (next eligible timestamp strictly after). "
                 "Each gate cell is an AND filter on the entry row before the same sequential book logic.")
    lines.append("- **Gates:** "
                 + "; ".join(f"`{cid}` {CELL_NAMES[cid][0]}: {CELL_NAMES[cid][1]}" for cid in SINGLE_IDS)
                 + f". Funding proximity excludes entry timestamps strictly within {FUNDING_PROXIMITY_MIN} minutes "
                 "of 00:00, 08:00, or 16:00 UTC (`dist >= 15m` kept).")
    lines.append("- **Metrics:** win rate = share of trades with `r_net > 0`; mean net R = average `r_net`; "
                 "PF = sum positive `r_net` / |sum negative `r_net`|; 95% LB = 2.5th percentile of "
                 f"{N_BOOT:,} UTC day-block bootstrap resamples (seed {SEED}); retention = cell trades / base "
                 "book trades in the same block.")
    lines.append("- **No model/dataset/feature change and no new training.** The frozen E15 artifact and parquet "
                 "datasets are read only.")
    lines.append("")
    lines.append("## Base E15 rule — sanity check on both blocks")
    lines.append("")
    lines.append("| Block | Trades | Win rate | Mean net R | PF | 95% day-block LB |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for block, bm in (("reuse", base_reuse), ("holdout", base_hold)):
        lines.append(f"| {block} | {bm['trades']:,} | {fmt_pct(bm['win_rate'])} | "
                     f"{fmt(bm['mean_net_r'], 6)} | {fmt(bm['profit_factor'], 4)} | {fmt(bm['lb95'], 6)} |")
    lines.append("")
    lines.append("Matches E15's reported base book (holdout 2,163 trades / -0.100394 mean net R / PF 0.8590; "
                 "reuse 3,639 / -0.075754 / 0.8927), confirming the frozen model predictions and book logic.")
    lines.append("")
    lines.append("## Reuse block — all 12 pre-registered cells (exploratory)")
    lines.append("")
    lines.append("| Cell | Name | Gate | Trades | Retention | Win rate | Mean net R | PF | 95% LB |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
    lines.append(fmt_metric_row(base_rows["reuse"]))
    for row in rows_by_block["reuse"]:
        lines.append(fmt_metric_row(row))
    lines.append("")
    lines.append("## Holdout block — all 12 pre-registered cells (second look, exploratory only)")
    lines.append("")
    lines.append("| Cell | Name | Gate | Trades | Retention | Win rate | Mean net R | PF | 95% LB |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
    lines.append(fmt_metric_row(base_rows["holdout"]))
    for row in rows_by_block["holdout"]:
        lines.append(fmt_metric_row(row))
    lines.append("")
    lines.append("## Retention and short read")
    lines.append("")
    lines.append("Retention is shown in the tables as cell trades divided by the base trades in the same block "
                 f"(reuse base {base_reuse['trades']:,}; holdout base {base_hold['trades']:,}).")
    lines.append("")
    # help/hurt deltas vs base, reuse sorted then holdout sorted
    reuse_rows = rows_by_block["reuse"]
    hold_rows = rows_by_block["holdout"]
    reuse_sorted = sorted(reuse_rows, key=lambda r: (-(r["mean_net_r"] if r["mean_net_r"] is not None else -1e9),
                                                      r["cell_id"]))
    hold_sorted = sorted(hold_rows, key=lambda r: (-(r["mean_net_r"] if r["mean_net_r"] is not None else -1e9),
                                                    r["cell_id"]))
    def dstr(m, b):
        if m["mean_net_r"] is None or b["mean_net_r"] is None:
            return "n/a"
        return f"{m['mean_net_r'] - b['mean_net_r']:+.6f}"
    lines.append("- **Combos chosen on reuse only:** "
                 + "; ".join(f"`{c['cell_id']}` = {c['gate']}" for c in cell_defs if c["pair"] is not None)
                 + ".")
    better_reuse = [r for r in reuse_rows if r["mean_net_r"] is not None and r["mean_net_r"] > base_reuse["mean_net_r"]]
    better_hold = [r for r in hold_rows if r["mean_net_r"] is not None and r["mean_net_r"] > base_hold["mean_net_r"]]
    lines.append(f"- **Reuse vs base ({base_reuse['mean_net_r']:.6f}):** "
                 f"{len(better_reuse)}/12 cells improve mean net R. "
                 + ("Improvers: " + ", ".join(f"`{r['cell_id']}` ({dstr(r, base_reuse)}, ret {fmt(r['retention'], 3)})"
                                              for r in better_reuse) + ". " if better_reuse else "No cell improves it. ")
                 + "All cells by mean net R Δ vs base: "
                 + ", ".join(f"`{r['cell_id']}` {dstr(r, base_reuse)}" for r in reuse_sorted) + ".")
    lines.append(f"- **Holdout vs base ({base_hold['mean_net_r']:.6f}):** "
                 f"{len(better_hold)}/12 cells improve mean net R. "
                 + ("Improvers: " + ", ".join(f"`{r['cell_id']}` ({dstr(r, base_hold)}, ret {fmt(r['retention'], 3)})"
                                              for r in better_hold) + ". " if better_hold else "No cell improves it. ")
                 + "All cells by mean net R Δ vs base: "
                 + ", ".join(f"`{r['cell_id']}` {dstr(r, base_hold)}" for r in hold_sorted) + ".")
    best_r = reuse_sorted[0] if reuse_sorted else None
    best_h = hold_sorted[0] if hold_sorted else None
    if best_r is not None and best_r["mean_net_r"] is not None:
        lines.append(f"- **Best reuse cell:** `{best_r['cell_id']}` {best_r['name']} — "
                     f"{best_r['trades']:,} trades (retention {fmt(best_r['retention'], 4)}), "
                     f"mean net R {fmt(best_r['mean_net_r'], 6)}, PF {fmt(best_r['profit_factor'], 4)}, "
                     f"LB {fmt(best_r['lb95'], 6)}; its holdout is "
                     + (f"{hold_metrics[best_r['cell_id']]['trades']:,} trades, mean "
                        f"{fmt(hold_metrics[best_r['cell_id']]['mean_net_r'], 6)}, PF "
                        f"{fmt(hold_metrics[best_r['cell_id']]['profit_factor'], 4)}."
                        if best_r["cell_id"] in hold_metrics else "n/a (base row)."))
    if best_h is not None and best_h["mean_net_r"] is not None:
        lines.append(f"- **Best holdout cell (exploratory):** `{best_h['cell_id']}` {best_h['name']} — "
                     f"{best_h['trades']:,} trades (retention {fmt(best_h['retention'], 4)}), "
                     f"mean net R {fmt(best_h['mean_net_r'], 6)}, PF {fmt(best_h['profit_factor'], 4)}, "
                     f"LB {fmt(best_h['lb95'], 6)}; its reuse is "
                     + (f"{reuse_metrics[best_h['cell_id']]['trades']:,} trades, mean "
                        f"{fmt(reuse_metrics[best_h['cell_id']]['mean_net_r'], 6)}, PF "
                        f"{fmt(reuse_metrics[best_h['cell_id']]['profit_factor'], 4)}."
                        if best_h["cell_id"] in reuse_metrics else "n/a (base row)."))
    lines.append("- **Read:** margins, session, funding skip, cost caps, side filters and vol regime trade fewer "
                 "rows; any mean-net-R lift must be weighed against retention loss and day-block LB. "
                 "The holdout was already used once in E15, so none of these lifts is a confirmation or "
                 "promotion signal. Cells are capped at 12 and were fixed before the holdout read; `k`/`l` "
                 "were selected on reuse only.")
    lines.append("")
    lines.append("## Artifacts and method notes")
    lines.append("")
    lines.append("- Script: `research_lab/experiments/e16_gate_screen.py`; cells CSV: "
                 "`research_lab/experiments/E16_cells.csv`; ledger entries appended for `E16-pilot` in "
                 "`research_lab/experiments/LEDGER.json` and `LEDGER.jsonl`.")
    lines.append(f"- Frozen model: `research_lab/artifacts/e15_selected_model.joblib` (sha not modified); config "
                 f"feature hash `{FEATURE_HASH}`; dataset sha256 majors `{majors_sha}`, alts `{alts_sha}`.")
    lines.append(f"- Peak process RSS: {mem_status_mb()[1]:.0f} MB; elapsed: {time.perf_counter()-t_start:.1f} s.")
    lines.append("- Reads/reports only; no model, dataset, or feature files were modified, and no new model was trained.")
    lines.append("")
    lines.append("Verdict: EXPLORATORY")
    RESULT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[write] {RESULT_PATH}", flush=True)

    # ---------------- ledger ----------------
    cells_payload = {}
    for cell in cell_defs:
        cid = cell["cell_id"]
        rrow = cell_row(cid, cell["name"], cell["gate"], reuse_metrics[cid], base_reuse)
        hrow = cell_row(cid, cell["name"], cell["gate"], hold_metrics[cid], base_hold)
        cells_payload[cid] = {"name": cell["name"], "gate": cell["gate"],
                              "reuse": rrow, "holdout": hrow}
    entry = {
        "experiment_id": "E16-pilot",
        "date": date_str,
        "family_id": "exec-gates-1",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": "gate screen on E15 rule",
        "data_vintage": (
            "E15 pooled 5m panel 7,905,628 rows (majors 4,261,830 + alts 3,643,798); "
            f"reuse {EXPECTED_ROWS['reuse']:,} (2026-01-01..2026-08-31), "
            f"holdout {EXPECTED_ROWS['holdout']:,} (2026-09-01..2026-11-30); "
            f"majors sha256 {majors_sha}; alts sha256 {alts_sha}"
        ),
        "feature_hash": FEATURE_HASH,
        "label_spec": ("fee_aware_labels.labelled_bars tp_atr=2.0 sl_atr=1.0 horizon=48 atr_window=14 "
                       "cost_bps=14.0 delta=0.0; p_star=(1.0+cost_atr)/3.0; 3-class TP-first(+1)/SL-first(-1)/timeout(0)"),
        "cost_tier": "14 bps round-trip (fee+slippage)",
        "split_scheme": ("reuse 2026-01-01..2026-08-31 (prior validation block, used for combo selection); "
                         "holdout 2026-09-01..2026-11-30 (already looked at once in E15; exploratory second read)"),
        "holdout_id": "reuse+holdout (exploratory)",
        "holdout_looks_used": 2,
        "metrics": {
            "n_rows": {"reuse": EXPECTED_ROWS["reuse"], "holdout": EXPECTED_ROWS["holdout"]},
            "feature_count": len(FEATURES),
            "frozen_model": {"selected_model": "D", "kind": "lgbm", "best_iteration": best_iter,
                             "uses_symbol_categorical": False},
            "base_rule": "p_TP >= p_star, sequential non-overlapping per-symbol book (E15 rule)",
            "base": {"reuse": base_rows["reuse"], "holdout": base_rows["holdout"]},
            "pre_registered_cells": 12,
            "cells": cells_payload,
            "combo_selection": {
                "source": "reuse only",
                "rule": ("highest reuse mean net R among 41 non-redundant pairwise ANDs of a-j with "
                         f"at least {MIN_COMBO_TRADES} reuse trades; nested pairs a&b, a&c, b&c, f&g excluded"),
                "selected": [{"cell_id": c["cell_id"], "pair": " AND ".join(c["pair"]),
                              "gate": c["gate"]} for c in cell_defs if c["pair"] is not None],
            },
            "bootstrap": {"n_boot": N_BOOT, "seed": SEED, "lb_percentile": 2.5,
                          "method": "UTC day-block resampling over all calendar days in split"},
            "holdout_note": ("E15 already used holdout_looks_used=1; this is a second exploratory read, "
                             "not confirmatory and not a promotion claim"),
        },
        "gate_results": {
            "criterion": "none — exploratory 12-cell screen only; no PASS/FAIL promotion gate applied",
            "gate_cells_screened": 12,
            "verdict": "EXPLORATORY",
        },
        "verdict": "EXPLORATORY",
        "failure_reason": "n/a — exploratory screen only; no promotion decision",
        "artifacts": [
            "research_lab/experiments/e16_gate_screen.py",
            "research_lab/experiments/E16_RESULT.md",
            "research_lab/experiments/E16_cells.csv",
        ],
    }
    append_ledger(entry)
    print(f"[done] elapsed={time.perf_counter()-t_start:.1f}s peak={mem_status_mb()[1]:.0f}MB "
          f"verdict=EXPLORATORY", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
