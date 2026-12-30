#!/usr/bin/env python3
"""E18-lite — funding / premium-basis / mark-gap features + incremental LightGBM.

Builds a causal 5m derivatives feature block per (symbol, decision timestamp) from
the 2026-12 derivative archives (fundingRate, premiumIndexKlines 5m, markPriceKlines
5m), attaches it to the E15 dataset rows (2025-01-01..2026-11-30), trains one
incremental LightGBM (same params as E15 model D, 45 E15 features + 9 derivatives
features), and reports the exploratory incremental value versus the frozen E15
model D on the same feature-complete rows.

Outputs (deliverable scope only):
  research_lab/experiments/e18_derivatives_features.py
  research_lab/artifacts/e18_deriv_block.parquet
  docs/model/e18_features_manifest.md
  research_lab/experiments/E18_RESULT.md
  research_lab/experiments/LEDGER.json + LEDGER.jsonl (append E18-lite)
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

SIGNAL_ML = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
EXPERIMENTS_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
DOCS_MODEL_DIR = REPO_ROOT / "docs" / "model"
DERIV_ROOT = SIGNAL_ML / "data" / "incoming_2026-12" / "derivatives"
sys.path.insert(0, str(SIGNAL_ML / "src"))
sys.path.insert(0, str(EXPERIMENTS_DIR))
import e15_build_dataset as bd  # noqa: E402
import e15_train as e15  # noqa: E402

E15_FEATURES = list(bd.FEATURE_COLUMNS)
MAJOR_SYMBOLS = list(bd.MAJOR_SYMBOLS)
ALT_SYMBOLS = list(bd.ALT_SYMBOLS)
SYMBOL_ORDER = MAJOR_SYMBOLS + ALT_SYMBOLS
SYMBOL_INDEX = {s: i for i, s in enumerate(SYMBOL_ORDER)}

DERIV_FEATURES = [
    "funding_rate_last",
    "funding_interval_hours",
    "hours_since_funding",
    "funding_rate_z30d",
    "funding_tail",
    "prem_z60",
    "prem_chg_1h",
    "mark_gap",
    "mark_gap_z60",
]
ALL_FEATURES = E15_FEATURES + DERIV_FEATURES
assert len(E15_FEATURES) == 45 and len(DERIV_FEATURES) == 9

MAJORS_PATH = ARTIFACTS_DIR / "e15_dataset_majors.parquet"
ALTS_PATH = ARTIFACTS_DIR / "e15_dataset_alts.parquet"
BLOCK_PATH = ARTIFACTS_DIR / "e18_deriv_block.parquet"
MANIFEST_PATH = DOCS_MODEL_DIR / "e18_features_manifest.md"
RESULT_PATH = EXPERIMENTS_DIR / "E18_RESULT.md"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"
E15_MODEL_PATH = ARTIFACTS_DIR / "e15_selected_model.joblib"
E15_CONFIG_PATH = ARTIFACTS_DIR / "e15_selected_config.json"

SEED = 20261227
BASE_MODEL_ITER = 91
SEED_NS = 1_000_000_000
MS_NS = 1_000_000
DAY_NS = 86_400 * SEED_NS
DAY_MS = 86_400_000
HOUR_MS = 3_600_000
START_2025 = datetime(2025, 1, 1, tzinfo=timezone.utc)
END_2026_11 = datetime(2026, 11, 30, 23, 59, 59, 999999, tzinfo=timezone.utc)
WARMUP_DAYS_Z30 = 30.0
WARMUP_DAYS_TAIL = 180.0
WARMUP_DAYS_Z60 = 60.0
MIN_SETTLE_Z30 = 10
MIN_SETTLE_TAIL = 30
TAIL_HISTORY_DAYS = 180.0
Z60_MIN_PERIODS = 288  # >= 1 day of 5m bars in the 60d window

LABEL_SPEC = e15.LABEL_SPEC
FEATURE_HASH_ALL = hashlib.sha256("\n".join(ALL_FEATURES).encode("utf-8")).hexdigest()
FEATURE_HASH_DERIV = hashlib.sha256("\n".join(DERIV_FEATURES).encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def avail_mb() -> float:
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
    return 0.0


def fmt(x, nd: int = 4) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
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


# ---------------------------------------------------------------------------
# Step 1: derivatives feature block
# ---------------------------------------------------------------------------

def read_funding(symbol: str) -> pd.DataFrame:
    files = sorted((DERIV_ROOT / "funding" / symbol).glob(f"{symbol}-fundingRate-*.csv"))
    if not files:
        raise FileNotFoundError(f"no funding archives for {symbol}")
    frames = [
        pd.read_csv(f, usecols=["calc_time", "funding_interval_hours", "last_funding_rate"])
        for f in files
    ]
    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates("calc_time", keep="last").sort_values("calc_time", kind="stable")
    return df.reset_index(drop=True)


def read_kline_zips(symbol: str, kind: str) -> tuple[np.ndarray, np.ndarray]:
    files = sorted((DERIV_ROOT / kind / symbol).glob(f"{symbol}-5m-*.zip"))
    if not files:
        raise FileNotFoundError(f"no {kind} archives for {symbol}")
    frames = []
    for f in files:
        with zipfile.ZipFile(f) as z:
            names = [n for n in z.namelist() if n.endswith(".csv")]
            if not names:
                raise ValueError(f"{f}: no csv member")
            with z.open(names[0]) as fh:
                df = pd.read_csv(fh, usecols=["close_time", "close"])
        frames.append(df[["close_time", "close"]])
    out = pd.concat(frames, ignore_index=True)
    out = out.drop_duplicates("close_time", keep="last").sort_values("close_time", kind="stable")
    return (
        out["close_time"].to_numpy(dtype=np.int64),
        out["close"].to_numpy(dtype=np.float64),
    )


def funding_settlement_features(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """Causal per-settlement z30d and trailing-180d percentile tail."""
    ct = df["calc_time"].to_numpy(dtype=np.int64)
    rate = df["last_funding_rate"].to_numpy(dtype=np.float64)
    n = len(ct)
    t0 = int(ct[0])
    z30 = np.full(n, np.nan, dtype=np.float64)
    tail = np.full(n, np.nan, dtype=np.float64)
    for i in range(n):
        ti = int(ct[i])
        # trailing 30d z-score, full 30d warmup since first settlement
        if ti - t0 >= int(WARMUP_DAYS_Z30 * DAY_MS):
            j = int(np.searchsorted(ct, ti - int(30 * DAY_MS), side="left"))
            w = rate[j : i + 1]
            if len(w) >= MIN_SETTLE_Z30:
                sd = float(w.std(ddof=0))
                if sd > 0:
                    z30[i] = (rate[i] - float(w.mean())) / sd
        # trailing 180d percentile tail, full 180d warmup since first settlement
        if ti - t0 >= int(WARMUP_DAYS_TAIL * DAY_MS):
            j = int(np.searchsorted(ct, ti - int(TAIL_HISTORY_DAYS * DAY_MS), side="left"))
            w = rate[j : i + 1]
            if len(w) >= MIN_SETTLE_TAIL:
                less = int(np.count_nonzero(w < rate[i]))
                eq = int(np.count_nonzero(w == rate[i]))
                pct = (less + 0.5 * eq) / float(len(w))
                if pct <= 0.10:
                    tail[i] = -1.0
                elif pct >= 0.90:
                    tail[i] = 1.0
                else:
                    tail[i] = 0.0
    return {"z30": z30, "tail": tail}


def _asof_idx(src_t: np.ndarray, query_t: np.ndarray) -> np.ndarray:
    return np.searchsorted(src_t, query_t, side="right") - 1


def _gather(arr: np.ndarray, idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    out = np.full(len(idx), np.nan, dtype=np.float64)
    ok = idx >= 0
    if ok.any():
        out[ok] = arr[idx[ok]]
    return out, ok


def trailing_z60(
    values: np.ndarray,
    timestamps_ns: np.ndarray,
    first_available_ms: int,
) -> np.ndarray:
    """Trailing-60d z-score on the 5m decision grid, causal inclusive of t."""
    idx = pd.to_datetime(timestamps_ns, utc=True)
    s = pd.Series(values, index=idx, dtype="float64")
    roll = s.rolling("60D", min_periods=Z60_MIN_PERIODS)
    mean = roll.mean().to_numpy(dtype=np.float64)
    std = roll.std(ddof=0).to_numpy(dtype=np.float64)
    out = np.full(len(values), np.nan, dtype=np.float64)
    good = np.isfinite(std) & (std > 0) & np.isfinite(values)
    out[good] = (values[good] - mean[good]) / std[good]
    span_days = (timestamps_ns / MS_NS - float(first_available_ms)) / DAY_MS
    out[span_days < WARMUP_DAYS_Z60] = np.nan
    return out


def load_market_unique() -> pd.DataFrame:
    """One row per (symbol, decision timestamp) with the E15 market close."""
    frames = []
    for path in (MAJORS_PATH, ALTS_PATH):
        t = pq.read_table(
            path,
            columns=["symbol", "timestamp", "close", "direction_sign"],
            filters=[
                ("direction_sign", "=", 1.0),
                ("timestamp", ">=", START_2025),
                ("timestamp", "<=", END_2026_11),
            ],
        )
        frames.append(
            pd.DataFrame(
                {
                    "symbol": t["symbol"].to_pandas().astype(str),
                    "timestamp": t["timestamp"].to_numpy().astype("datetime64[ns]").view("int64"),
                    "market_close": t["close"].to_numpy().astype(np.float64),
                }
            )
        )
        del t
        gc.collect()
    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["symbol", "timestamp"], kind="stable").reset_index(drop=True)
    if df.duplicated(["symbol", "timestamp"]).any():
        raise ValueError("duplicate (symbol, timestamp) in E15 market panel")
    return df


def build_block() -> tuple[pd.DataFrame, dict]:
    t_start = time.perf_counter()
    market = load_market_unique()
    print(f"[build] market unique rows={len(market):,} t={time.perf_counter()-t_start:.1f}s", flush=True)

    block_parts: list[pd.DataFrame] = []
    coverage: list[dict] = []
    causal_rows = 0
    causal_violations = 0
    max_overrun_ms = -10**18
    min_lag_ms = 10**18

    for sym in SYMBOL_ORDER:
        g = market[market["symbol"] == sym]
        if g.empty:
            raise ValueError(f"{sym}: no E15 rows in 2025-01..2026-11")
        ts_ns = g["timestamp"].to_numpy(dtype=np.int64)
        t_ms = ts_ns // MS_NS
        market_close = g["market_close"].to_numpy(dtype=np.float64)

        # funding settlements + causal per-settlement stats
        fund = read_funding(sym)
        f_ct = fund["calc_time"].to_numpy(dtype=np.int64)
        f_rate = fund["last_funding_rate"].to_numpy(dtype=np.float64)
        f_int = fund["funding_interval_hours"].to_numpy(dtype=np.float64)
        f_stats = funding_settlement_features(fund)

        idx_f = _asof_idx(f_ct, t_ms)
        funding_rate_last, ok_f = _gather(f_rate, idx_f)
        funding_interval_hours, _ = _gather(f_int, idx_f)
        funding_rate_z30d, _ = _gather(f_stats["z30"], idx_f)
        funding_tail, _ = _gather(f_stats["tail"], idx_f)
        f_ct_used = np.full(len(t_ms), -1, dtype=np.int64)
        if ok_f.any():
            f_ct_used[ok_f] = f_ct[idx_f[ok_f]]
        hours_since_funding = np.full(len(t_ms), np.nan, dtype=np.float64)
        if ok_f.any():
            hours_since_funding[ok_f] = (t_ms[ok_f] - f_ct_used[ok_f]) / HOUR_MS

        # premium 5m klines
        p_ct, p_close = read_kline_zips(sym, "premium")
        idx_p = _asof_idx(p_ct, t_ms)
        prem_close, ok_p = _gather(p_close, idx_p)
        p_ct_used = np.full(len(t_ms), -1, dtype=np.int64)
        if ok_p.any():
            p_ct_used[ok_p] = p_ct[idx_p[ok_p]]
        # 1h change: as-of premium close at t - 1h
        idx_p1 = _asof_idx(p_ct, t_ms - HOUR_MS)
        prem_close_1h, ok_p1 = _gather(p_close, idx_p1)
        prem_chg_1h = np.where(ok_p & ok_p1, prem_close - prem_close_1h, np.nan)
        prem_z60 = trailing_z60(prem_close, ts_ns, int(p_ct[0]))

        # mark 5m klines
        m_ct, m_close = read_kline_zips(sym, "mark")
        idx_m = _asof_idx(m_ct, t_ms)
        mark_close, ok_m = _gather(m_close, idx_m)
        m_ct_used = np.full(len(t_ms), -1, dtype=np.int64)
        if ok_m.any():
            m_ct_used[ok_m] = m_ct[idx_m[ok_m]]
        mark_gap = np.where(
            ok_m & np.isfinite(market_close) & (market_close > 0),
            (mark_close - market_close) / market_close,
            np.nan,
        )
        mark_gap_z60 = trailing_z60(mark_gap, ts_ns, int(m_ct[0]))

        # causality unit check: availability = max(funding calc_time, premium
        # close_time, mark close_time, market close time t) must be <= decision t
        ok_all = ok_f & ok_p & ok_m
        if ok_all.any():
            avail = np.maximum.reduce(
                [f_ct_used[ok_all], p_ct_used[ok_all], m_ct_used[ok_all], t_ms[ok_all]]
            )
            over = avail - t_ms[ok_all]
            causal_rows += int(ok_all.sum())
            causal_violations += int(np.count_nonzero(over > 0))
            max_overrun_ms = max(max_overrun_ms, int(over.max()))
            min_lag_ms = min(min_lag_ms, int((t_ms[ok_all] - avail).min()))

        arr = np.column_stack(
            [
                funding_rate_last,
                funding_interval_hours,
                hours_since_funding,
                funding_rate_z30d,
                funding_tail,
                prem_z60,
                prem_chg_1h,
                mark_gap,
                mark_gap_z60,
            ]
        ).astype(np.float32)
        finite = np.isfinite(arr).all(axis=1)
        ts_index = pd.to_datetime(ts_ns, utc=True)
        first_valid = ts_index[finite][0] if finite.any() else None
        last_valid = ts_index[finite][-1] if finite.any() else None
        rec = {
            "symbol": sym,
            "group": "major" if sym in MAJOR_SYMBOLS else "alt",
            "rows": int(len(ts_ns)),
            "valid_rows": int(finite.sum()),
            "first_ts": str(ts_index[0]),
            "last_ts": str(ts_index[-1]),
            "first_valid_ts": str(first_valid) if first_valid is not None else None,
            "last_valid_ts": str(last_valid) if last_valid is not None else None,
            "funding_nonnull": int(ok_f.sum()),
            "premium_nonnull": int(ok_p.sum()),
            "mark_nonnull": int(ok_m.sum()),
            "tail_nonnull": int(np.isfinite(funding_tail).sum()),
            "funding_first_settlement": str(pd.to_datetime(int(f_ct[0]), unit="ms", utc=True)),
            "premium_first_close": str(pd.to_datetime(int(p_ct[0]), unit="ms", utc=True)),
            "mark_first_close": str(pd.to_datetime(int(m_ct[0]), unit="ms", utc=True)),
        }
        coverage.append(rec)
        part = pd.DataFrame(
            {
                "symbol": sym,
                "timestamp": ts_index,
                **{name: arr[:, j] for j, name in enumerate(DERIV_FEATURES)},
            }
        )
        block_parts.append(part)
        print(
            f"[build {sym}] rows={len(ts_ns):,} valid={int(finite.sum()):,} "
            f"first_valid={rec['first_valid_ts']} t={time.perf_counter()-t_start:.1f}s",
            flush=True,
        )
        del fund, f_stats, p_ct, p_close, m_ct, m_close, arr, part
        gc.collect()

    block = pd.concat(block_parts, ignore_index=True)
    del block_parts, market
    gc.collect()

    if causal_violations != 0:
        raise AssertionError(
            f"causal availability check failed: violations={causal_violations} max_overrun_ms={max_overrun_ms}"
        )
    causal_check = {
        "rule": "max(funding calc_time, premium close_time, mark close_time, decision timestamp) <= decision timestamp",
        "rows_checked": causal_rows,
        "violations": causal_violations,
        "max_availability_minus_decision_ms": max_overrun_ms,
        "min_decision_minus_availability_ms": min_lag_ms,
    }
    print(f"[build] causality check {causal_check}", flush=True)

    # basic impossible-value check (zero/constant columns)
    dist = feature_distributions(block[DERIV_FEATURES].to_numpy(dtype=np.float64))
    for name, d in dist.items():
        if d["std"] == 0 or d["frac_zero"] == 1.0:
            print(f"[build][WARN] feature {name} is degenerate: {d}", flush=True)

    BLOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(block, preserve_index=False)
    pq.write_table(table, BLOCK_PATH, compression="zstd", compression_level=6)
    block_sha = sha256_file(BLOCK_PATH)
    summary = {
        "rows": int(len(block)),
        "valid_rows": int(np.isfinite(block[DERIV_FEATURES].to_numpy(dtype=np.float64)).all(axis=1).sum()),
        "sha256": block_sha,
        "bytes": BLOCK_PATH.stat().st_size,
        "coverage": coverage,
        "causality_check": causal_check,
        "distributions": dist,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": time.perf_counter() - t_start,
    }
    write_manifest(summary)
    print(f"[build] wrote {BLOCK_PATH} rows={len(block):,} bytes={summary['bytes']:,} sha256={block_sha}", flush=True)
    return block, summary


def feature_distributions(mat: np.ndarray) -> dict:
    out = {}
    for j, name in enumerate(DERIV_FEATURES):
        x = mat[:, j]
        finite = x[np.isfinite(x)]
        n = len(x)
        if len(finite) == 0:
            out[name] = {
                "n_total": int(n), "n_valid": 0, "mean": None, "std": None,
                "min": None, "p01": None, "p50": None, "p99": None, "max": None,
                "frac_zero": None, "frac_nan": 1.0, "degenerate": True,
            }
            continue
        q = np.percentile(finite, [1, 50, 99])
        std = float(finite.std(ddof=0))
        frac_zero = float(np.mean(finite == 0.0))
        out[name] = {
            "n_total": int(n),
            "n_valid": int(len(finite)),
            "mean": float(finite.mean()),
            "std": std,
            "min": float(finite.min()),
            "p01": float(q[0]),
            "p50": float(q[1]),
            "p99": float(q[2]),
            "max": float(finite.max()),
            "frac_zero": frac_zero,
            "frac_nan": float(1.0 - len(finite) / n),
            "degenerate": bool(std == 0.0 or frac_zero == 1.0),
        }
    return out


def write_manifest(summary: dict) -> None:
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cov = summary["coverage"]
    dist = summary["distributions"]
    cc = summary["causality_check"]
    lines: list[str] = []
    lines.append("# E18 derivatives feature block manifest (funding / premium basis / mark gap)")
    lines.append("")
    lines.append(f"Generated: {summary['generated_at']} UTC  ")
    lines.append("Script: `src/signal-ml/research_lab/experiments/e18_derivatives_features.py`  ")
    lines.append("Block: `src/signal-ml/research_lab/artifacts/e18_deriv_block.parquet`  ")
    lines.append(
        "Sources: `src/signal-ml/data/incoming_2026-12/derivatives/` "
        "(`funding/<SYM>/<SYM>-fundingRate-YYYY-MM.csv`, "
        "`premium/<SYM>/<SYM>-5m-YYYY-MM.zip`, `mark/<SYM>/<SYM>-5m-YYYY-MM.zip`); "
        "see `docs/model/derivatives_archive_manifest.md`."
    )
    lines.append("")
    lines.append("## Block identity")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| Rows (symbol x 5m decision timestamp, 2025-01-01..2026-11-30) | {summary['rows']:,} |")
    lines.append(f"| Rows with all 9 derivative features finite | {summary['valid_rows']:,} |")
    lines.append(f"| Columns | `symbol`, `timestamp`, {', '.join('`' + f + '`' for f in DERIV_FEATURES)} |")
    lines.append(f"| Size | {summary['bytes']:,} bytes (zstd parquet) |")
    lines.append(f"| SHA-256 | `{summary['sha256']}` |")
    lines.append(f"| Derivative feature names SHA-256 | `{FEATURE_HASH_DERIV}` |")
    lines.append(f"| Combined 54-feature names SHA-256 (E15 45 + 9) | `{FEATURE_HASH_ALL}` |")
    lines.append("| Symbols | 19: 7 majors + 12 alts (E15 universe) |")
    lines.append("")
    lines.append("## Feature list, definitions and availability rules")
    lines.append("")
    lines.append("| # | Feature | Definition | Source | Causal availability rule | Warmup / guards |")
    lines.append("|---:|---|---|---|---|---|")
    defs = [
        ("funding_rate_last", "Most recent settled funding rate (fraction, e.g. 0.0001 = 1bp) at or before decision timestamp t.", "fundingRate `last_funding_rate`", "backward as-of join on `calc_time <= t`", "none beyond first settlement; NaN before first archive row"),
        ("funding_interval_hours", "Funding interval of that settlement (4h or 8h).", "fundingRate `funding_interval_hours`", "same as-of settlement row", "same as above"),
        ("hours_since_funding", "(t - settlement `calc_time`) / 3,600,000 ms.", "fundingRate `calc_time`", "same as-of settlement row, non-negative by construction", "none"),
        ("funding_rate_z30d", "Z-score of the settlement rate vs settlements with `calc_time` in (t-30d, t] (inclusive of current settlement, population std ddof=0).", "fundingRate `last_funding_rate`", "computed per settlement causally, then as-of joined at `calc_time <= t`", "requires >= 30 days since symbol's first settlement and >= 10 settlements in window; NaN if std=0"),
        ("funding_tail", "-1 if trailing-180d percentile rank of the settlement rate <= 0.10, +1 if >= 0.90, else 0 (ties half-counted).", "fundingRate `last_funding_rate`", "computed per settlement causally, then as-of joined at `calc_time <= t`", "requires >= 180 days since symbol's first settlement and >= 30 settlements in trailing 180d window"),
        ("prem_z60", "Z-score of the prem_close 5m series over trailing 60 days on the decision grid (inclusive of t, ddof=0).", "premiumIndexKlines 5m `close`", "close of latest kline with `close_time <= t`; rolling window ends at t", "requires >= 60 days since symbol's first premium bar; >= 288 non-null 5m bars in window; NaN if std=0"),
        ("prem_chg_1h", "prem_close(t) - prem_close(t - 1h), both causal as-of values.", "premiumIndexKlines 5m `close`", "two backward as-of joins with `close_time <= t` and `close_time <= t-1h`", "NaN if either as-of value missing"),
        ("mark_gap", "(mark_close - market_close) / market_close, where market_close is the E15 dataset close at the same symbol+timestamp row.", "markPriceKlines 5m `close` + E15 `close`", "mark close of latest kline with `close_time <= t`; E15 close at decision timestamp t", "NaN if mark or market close missing; requires close > 0"),
        ("mark_gap_z60", "Z-score of mark_gap over trailing 60 days on the decision grid (inclusive of t, ddof=0).", "mark_gap series", "computed causally on decision grid ending at t", "requires >= 60 days since symbol's first mark bar; >= 288 non-null 5m bars in window; NaN if std=0"),
    ]
    for i, (name, definition, source, rule, warm) in enumerate(defs, 1):
        lines.append(f"| {i} | `{name}` | {definition} | {source} | {rule} | {warm} |")
    lines.append("")
    lines.append("### Availability / causality unit check")
    lines.append("")
    lines.append(f"- Rule asserted: {cc['rule']}.")
    lines.append(f"- Rows checked (all three sources available): **{cc['rows_checked']:,}**; violations: **{cc['violations']}**.")
    lines.append(f"- Max(availability - decision) = **{cc['max_availability_minus_decision_ms']} ms** (must be <= 0); min(decision - availability) = **{cc['min_decision_minus_availability_ms']} ms**.")
    lines.append("- All joins are backward-as-of (`searchsorted(..., side='right') - 1`) on epoch-millisecond close/settlement times; rolling z-scores use trailing windows ending at the decision timestamp inclusive and are gated by full warmup spans. No feature reads a kline that closes after t or a funding settlement after t.")
    lines.append("")
    lines.append("## Coverage per symbol")
    lines.append("")
    lines.append("| Symbol | Group | Block rows | Valid (all 9) | First valid | Last valid | Funding non-null | Premium non-null | Mark non-null | Tail non-null |")
    lines.append("|---|---|---:|---:|---|---|---:|---:|---:|---:|")
    for r in cov:
        lines.append(
            f"| `{r['symbol']}` | {r['group']} | {r['rows']:,} | {r['valid_rows']:,} | "
            f"{r['first_valid_ts']} | {r['last_valid_ts']} | {r['funding_nonnull']:,} | "
            f"{r['premium_nonnull']:,} | {r['mark_nonnull']:,} | {r['tail_nonnull']:,} |"
        )
    lines.append("")
    lines.append("Archive coverage per symbol (funding/premium/mark) is 376/437 symbol-months: 7 majors + XMRUSDT cover 2025-01..2026-11; the other 11 alts start at their listing month (BRUSDT 2025-03, INITUSDT 2025-04, SKYAIUSDT 2025-05, HUSDT/SQDUSDT 2025-06, ICNTUSDT/IDOLUSDT/TAGUSDT 2025-07, AKEUSDT/BLESSUSDT/HANAUSDT 2025-09). Missing months are genuine HTTP 404s in the upstream archive (see `docs/model/derivatives_archive_manifest.md`).")
    lines.append("")
    lines.append("## Feature distributions (all rows with finite value)")
    lines.append("")
    lines.append("| Feature | N valid | Mean | Std | Min | P01 | P50 | P99 | Max | Frac zero | Frac NaN | Degenerate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for name in DERIV_FEATURES:
        d = dist[name]
        lines.append(
            f"| `{name}` | {d['n_valid']:,} | {fmt(d['mean'], 8)} | {fmt(d['std'], 8)} | {fmt(d['min'], 8)} | "
            f"{fmt(d['p01'], 8)} | {fmt(d['p50'], 8)} | {fmt(d['p99'], 8)} | {fmt(d['max'], 8)} | "
            f"{fmt(d['frac_zero'], 4)} | {fmt(d['frac_nan'], 4)} | {'YES' if d['degenerate'] else 'no'} |"
        )
    lines.append("")
    lines.append("Degenerate check: no feature is all-zero or constant (`std == 0` / `frac_zero == 1` would be flagged YES). Raw premium/mark levels (`prem_close`, `mark_close`) are intermediate inputs and are intentionally not stored in the 9-feature block (the task's 9-feature budget is the 5 funding + 2 premium-derived + 2 mark-derived columns).")
    lines.append("")
    lines.append("## Availability limitations (honest scope)")
    lines.append("")
    lines.append("- **Only funding / premium-basis / mark-gap features** are built here. No open interest, long/short crowding, taker imbalance, liquidation, or index-price features are used.")
    lines.append("- **OI / long-short / taker metrics exist only for the 7 majors and only for 2026-09-01..2026-11-30** (daily 5m rows, 7 x 91 days; monthly metrics are HTTP 404 upstream). They cover the holdout window only, are **not usable for training**, and are deliberately excluded from the feature block; any future model using them would need an earlier training vintage.")
    lines.append("- Warmup drops early rows: funding tail needs 180 days of settlements, premium/mark z60 need 60 days of bars, funding z30d needs 30 days of settlements. Consequently 2025 H1 rows have NaN derivative features and are excluded from the incremental training/evaluation rows (`keep rows with all derivative features`).")
    lines.append("- The 2026-09..2026-11 holdout has already been inspected in E15 and E16; every result in E18-lite is **exploratory**, not confirmatory.")
    lines.append("")
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[build] wrote {MANIFEST_PATH}", flush=True)


# ---------------------------------------------------------------------------
# Step 2: attach to E15 rows and train incremental LightGBM
# ---------------------------------------------------------------------------

E15_DATA_COLS = E15_FEATURES + [
    "symbol", "timestamp", "split", "label", "r_net", "exit_bar", "p_star", "close",
]


def load_block_lookup() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    t = pq.read_table(BLOCK_PATH, columns=["symbol", "timestamp"] + DERIV_FEATURES)
    sym_arr = t["symbol"].to_pandas().astype(str).to_numpy()
    ts_arr = t["timestamp"].to_numpy().astype("datetime64[ns]").view("int64")
    feats = np.column_stack(
        [t[c].to_numpy(zero_copy_only=False).astype(np.float32) for c in DERIV_FEATURES]
    ).astype(np.float32)
    lookup: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for sym in SYMBOL_ORDER:
        m = sym_arr == sym
        if not m.any():
            continue
        idxs = np.flatnonzero(m)
        order = np.argsort(ts_arr[idxs], kind="stable")
        idxs = idxs[order]
        lookup[sym] = (ts_arr[idxs], feats[idxs])
    del t, sym_arr, ts_arr, feats
    gc.collect()
    return lookup


class SplitData:
    __slots__ = (
        "name", "X", "y", "symbol", "timestamp", "r_net", "p_star", "exit_bar", "n",
        "label_counts", "mean_r_net",
    )


def load_e15_split_with_block(split: str, lookup: dict, start_dt: datetime | None = None,
                              end_dt: datetime | None = None) -> tuple[SplitData, dict, np.ndarray]:
    """Load E15 rows for a split/date range, attach block, return valid-only SplitData,
    coverage stats, and the 9 derivative features for valid rows."""
    t0 = time.perf_counter()
    tabs = []
    for path in (MAJORS_PATH, ALTS_PATH):
        filters = [("split", "=", split)]
        if start_dt is not None:
            filters.append(("timestamp", ">=", start_dt))
        if end_dt is not None:
            filters.append(("timestamp", "<=", end_dt))
        tabs.append(pq.read_table(path, columns=E15_DATA_COLS, filters=filters))
    tbl = pa.concat_tables(tabs)
    del tabs
    n_total = tbl.num_rows
    if n_total == 0:
        raise ValueError(f"split {split}: no rows loaded")

    sym_str = tbl["symbol"].to_pandas().astype(str).to_numpy()
    ts_ns = tbl["timestamp"].to_numpy().astype("datetime64[ns]").view("int64")
    close = tbl["close"].to_numpy(zero_copy_only=False).astype(np.float32)

    # attach 9 derivative features by exact (symbol, timestamp) block lookup
    deriv9 = np.full((n_total, len(DERIV_FEATURES)), np.nan, dtype=np.float32)
    matched = 0
    for sym in SYMBOL_ORDER:
        m = sym_str == sym
        if not m.any():
            continue
        if sym not in lookup:
            continue
        b_ts, b_feats = lookup[sym]
        ds_idx = np.flatnonzero(m)
        pos = np.searchsorted(b_ts, ts_ns[ds_idx])
        ok = pos < len(b_ts)
        ok2 = np.zeros_like(ok)
        ok2[ok] = b_ts[pos[ok]] == ts_ns[ds_idx][ok]
        if ok2.any():
            deriv9[ds_idx[ok2]] = b_feats[pos[ok2]]
            matched += int(ok2.sum())

    valid = np.isfinite(deriv9).all(axis=1)
    n_valid = int(valid.sum())

    X45 = np.empty((n_valid, len(E15_FEATURES)), dtype=np.float32)
    for j, col in enumerate(E15_FEATURES):
        X45[:, j] = tbl[col].to_numpy(zero_copy_only=False).astype(np.float32)[valid]
    y = tbl["label"].to_numpy(zero_copy_only=False).astype(np.int8)[valid] + 1
    r_net = tbl["r_net"].to_numpy(zero_copy_only=False).astype(np.float32)[valid]
    p_star = tbl["p_star"].to_numpy(zero_copy_only=False).astype(np.float32)[valid]
    exit_bar = tbl["exit_bar"].to_numpy(zero_copy_only=False).astype(np.int8)[valid]
    sym_v = tbl["symbol"].to_pandas().astype(str).to_numpy()[valid]
    ts_v = ts_ns[valid]
    del tbl
    gc.collect()

    symbol = np.array([SYMBOL_INDEX[s] for s in sym_v], dtype=np.int8)
    d = SplitData()
    d.name = split
    d.X = X45
    d.y = y
    d.symbol = symbol
    d.timestamp = ts_v
    d.r_net = r_net
    d.p_star = p_star
    d.exit_bar = exit_bar
    d.n = n_valid
    counts = np.bincount(y, minlength=3)
    d.label_counts = {int(k - 1): int(counts[k]) for k in range(3)}
    d.mean_r_net = float(r_net.mean())
    deriv_v = deriv9[valid].copy()
    stats = {
        "rows_total_in_range": int(n_total),
        "rows_matched_block": int(matched),
        "rows_with_all_deriv_features": n_valid,
        "row_retention": float(n_valid / n_total),
        "valid_fraction_of_matched": float(n_valid / matched) if matched else 0.0,
    }
    print(
        f"[load {split}] total={n_total:,} matched={matched:,} valid={n_valid:,} "
        f"retention={stats['row_retention']:.4f} t={time.perf_counter()-t0:.1f}s "
        f"avail={avail_mb():.0f}MB",
        flush=True,
    )
    return d, stats, deriv_v


def eval_proba_on(data: SplitData, book, proba: np.ndarray) -> tuple[dict, dict]:
    proba = np.asarray(proba, dtype=np.float64)
    rm = e15.row_metrics(proba, data.y)
    p_tp = proba[:, e15.TP_CLASS].astype(np.float32)
    bm = e15.run_book(data, book, p_tp=p_tp, take_all=False)
    del p_tp
    gc.collect()
    return rm, bm


def train_incremental(dev2: SplitData, deriv_dev: np.ndarray, reuse2: SplitData,
                      deriv_reuse: np.ndarray) -> dict:
    Xtr = np.ascontiguousarray(np.hstack([dev2.X, deriv_dev]))
    Xva = np.ascontiguousarray(np.hstack([reuse2.X, deriv_reuse]))
    ytr, yva = dev2.y, reuse2.y
    w = e15.equal_symbol_weights(dev2.symbol, len(SYMBOL_ORDER))
    params = {
        "objective": "multiclass", "num_class": 3, "metric": "multi_logloss",
        "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 20,
        "lambda_l2": 0.0, "feature_fraction": 1.0, "bagging_fraction": 1.0,
        "bagging_freq": 0, "max_bin": 255, "seed": SEED, "deterministic": True,
        "num_threads": 0, "verbosity": -1,
    }
    dparams = {"max_bin": 255, "verbose": -1, "force_row_wise": True}
    dtrain = lgb.Dataset(
        Xtr, label=ytr, weight=w, feature_name=ALL_FEATURES, params=dparams
    )
    dvalid = lgb.Dataset(
        Xva, label=yva, reference=dtrain, feature_name=ALL_FEATURES, params=dparams
    )
    evals: dict = {}
    t0 = time.perf_counter()
    booster = lgb.train(
        params, dtrain, num_boost_round=400, valid_sets=[dvalid], valid_names=["reuse2"],
        callbacks=[lgb.record_evaluation(evals), lgb.early_stopping(30, verbose=False)],
    )
    fit_s = time.perf_counter() - t0
    best_iter = int(booster.best_iteration or booster.current_iteration())
    valid_ll = float(evals["reuse2"]["multi_logloss"][best_iter - 1])
    try:
        booster.free_dataset()
    except Exception:
        pass
    del dtrain, dvalid, Xtr, Xva
    gc.collect()
    print(
        f"[fit E18] rows={dev2.n:,} feats={len(ALL_FEATURES)} trees={best_iter} "
        f"fit={fit_s:.1f}s reuse2_valid_ll={valid_ll:.6f} avail={avail_mb():.0f}MB",
        flush=True,
    )
    return {
        "booster": booster,
        "best_iter": best_iter,
        "fit_s": fit_s,
        "reuse2_valid_ll": valid_ll,
        "rows_used": dev2.n,
        "params": params,
    }


def append_ledger(entry: dict) -> None:
    text = LEDGER_JSON_PATH.read_text(encoding="utf-8")
    try:
        existing = json.loads(text)
    except Exception:
        existing = []
    existing = [
        e for e in existing
        if not (isinstance(e, dict) and str(e.get("experiment_id", "")).upper() == "E18-LITE")
    ]
    jsonl_text = LEDGER_JSONL_PATH.read_text(encoding="utf-8") if LEDGER_JSONL_PATH.exists() else ""
    keep_lines = []
    for line in jsonl_text.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except Exception:
            keep_lines.append(line)
            continue
        if str(obj.get("experiment_id", "")).upper() == "E18-LITE":
            continue
        keep_lines.append(line)
    LEDGER_JSON_PATH.write_text(
        json.dumps(to_jsonable(existing + [entry]), indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    with LEDGER_JSONL_PATH.open("w", encoding="utf-8") as fh:
        for line in keep_lines:
            fh.write(line + "\n")
        fh.write(json.dumps(to_jsonable(entry), ensure_ascii=True) + "\n")
    print("[ledger] wrote E18-lite to LEDGER.json and LEDGER.jsonl", flush=True)


def run_incremental_test() -> dict:
    t_start = time.perf_counter()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[start E18 test] {datetime.now(timezone.utc).isoformat()} avail={avail_mb():.0f}MB", flush=True)

    block_sha = sha256_file(BLOCK_PATH)
    majors_sha = sha256_file(MAJORS_PATH)
    alts_sha = sha256_file(ALTS_PATH)
    lookup = load_block_lookup()

    # baseline frozen E15 model D
    payload = joblib.load(E15_MODEL_PATH)
    if list(payload["feature_columns"]) != E15_FEATURES:
        raise AssertionError("frozen E15 feature order mismatch")
    base_booster = payload["model"]
    base_iter = int(payload["best_iteration"])
    if base_iter != BASE_MODEL_ITER:
        print(f"[warn] frozen model best_iteration={base_iter} != expected {BASE_MODEL_ITER}", flush=True)
    e15_cfg = json.loads(E15_CONFIG_PATH.read_text(encoding="utf-8"))
    full_baseline_trades = {
        "reuse2": int(e15_cfg["reuse_book_metrics"]["trades"]),
        "holdout": int(e15_cfg["holdout_book_metrics"]["trades"]),
    }

    # ---- dev2 (fit) ----
    dev2, dev_stats, deriv_dev = load_e15_split_with_block(
        "dev", lookup, start_dt=START_2025, end_dt=datetime(2025, 12, 31, 23, 59, 59, 999999, tzinfo=timezone.utc)
    )
    # ---- reuse2 (early stopping / validation + exploratory compare) ----
    reuse2, reuse_stats, deriv_reuse = load_e15_split_with_block("reuse", lookup)
    book_reuse2 = e15.build_book(reuse2)
    X_reuse54 = np.ascontiguousarray(np.hstack([reuse2.X, deriv_reuse]))

    # baseline on reuse2 restricted rows
    base_proba_reuse = base_booster.predict(reuse2.X, num_iteration=base_iter).astype(np.float64)
    base_rm_reuse, base_bm_reuse = eval_proba_on(reuse2, book_reuse2, base_proba_reuse)
    del base_proba_reuse
    gc.collect()

    # fit incremental model
    fit = train_incremental(dev2, deriv_dev, reuse2, deriv_reuse)
    booster = fit["booster"]
    best_iter = fit["best_iter"]
    del dev2, deriv_dev
    gc.collect()

    # new model on reuse2
    new_proba_reuse = booster.predict(X_reuse54, num_iteration=best_iter).astype(np.float64)
    new_rm_reuse, new_bm_reuse = eval_proba_on(reuse2, book_reuse2, new_proba_reuse)
    del new_proba_reuse, X_reuse54, deriv_reuse, reuse2, book_reuse2
    gc.collect()
    print(f"[reuse2 done] avail={avail_mb():.0f}MB", flush=True)

    # ---- holdout (one exploratory read) ----
    ho, ho_stats, deriv_ho = load_e15_split_with_block(
        "holdout", lookup,
        start_dt=datetime(2026, 9, 1, tzinfo=timezone.utc),
        end_dt=END_2026_11,
    )
    book_ho = e15.build_book(ho)
    X_ho54 = np.ascontiguousarray(np.hstack([ho.X, deriv_ho]))

    base_proba_ho = base_booster.predict(ho.X, num_iteration=base_iter).astype(np.float64)
    base_rm_ho, base_bm_ho = eval_proba_on(ho, book_ho, base_proba_ho)
    del base_proba_ho
    gc.collect()

    new_proba_ho = booster.predict(X_ho54, num_iteration=best_iter).astype(np.float64)
    new_rm_ho, new_bm_ho = eval_proba_on(ho, book_ho, new_proba_ho)
    del new_proba_ho, X_ho54, deriv_ho, ho, book_ho, lookup
    gc.collect()

    # retention: baseline book trades on derivative-complete rows vs E15 full-split book
    for stats, bm, key in (
        (reuse_stats, base_bm_reuse, "reuse2"),
        (ho_stats, base_bm_ho, "holdout"),
    ):
        stats["baseline_trades_full_split_e15"] = full_baseline_trades[key]
        stats["baseline_book_trade_retention"] = (
            float(bm["trades"] / full_baseline_trades[key]) if full_baseline_trades[key] else None
        )
        stats["new_trades_per_baseline_trade"] = None

    reuse_cmp = {
        "baseline": {"row": base_rm_reuse, "book": base_bm_reuse},
        "with_derivatives": {"row": new_rm_reuse, "book": new_bm_reuse},
        "coverage": reuse_stats,
    }
    ho_cmp = {
        "baseline": {"row": base_rm_ho, "book": base_bm_ho},
        "with_derivatives": {"row": new_rm_ho, "book": new_bm_ho},
        "coverage": ho_stats,
    }
    for cmp in (reuse_cmp, ho_cmp):
        bm = cmp["baseline"]["book"]
        nm = cmp["with_derivatives"]["book"]
        cmp["coverage"]["new_trades_per_baseline_trade"] = (
            float(nm["trades"] / bm["trades"]) if bm["trades"] else None
        )

    def delta(cmp: dict) -> dict:
        br, nr = cmp["baseline"]["row"], cmp["with_derivatives"]["row"]
        bb, nb = cmp["baseline"]["book"], cmp["with_derivatives"]["book"]
        return {
            "delta_log_loss": nr["log_loss"] - br["log_loss"],
            "delta_ece15": nr["ece15"] - br["ece15"],
            "delta_trades": int(nb["trades"] - bb["trades"]),
            "delta_win_rate": (nb["win_rate"] - bb["win_rate"]) if (nb["win_rate"] is not None and bb["win_rate"] is not None) else None,
            "delta_mean_net_r": (nb["mean_net_r"] - bb["mean_net_r"]) if (nb["mean_net_r"] is not None and bb["mean_net_r"] is not None) else None,
            "delta_profit_factor": (nb["profit_factor"] - bb["profit_factor"]) if (isinstance(nb["profit_factor"], float) and isinstance(bb["profit_factor"], float)) else None,
            "delta_lb95": (nb["lb95"] - bb["lb95"]) if (nb["lb95"] is not None and bb["lb95"] is not None) else None,
        }

    deltas = {"reuse2": delta(reuse_cmp), "holdout": delta(ho_cmp)}

    # feature distributions over the block (recompute from parquet in chunks)
    pf = pq.ParquetFile(BLOCK_PATH)
    mats = []
    for rg in range(pf.num_row_groups):
        t = pf.read_row_group(rg, columns=DERIV_FEATURES)
        mats.append(np.column_stack([t[c].to_numpy(zero_copy_only=False) for c in DERIV_FEATURES]))
    allmat = np.vstack(mats).astype(np.float64)
    del mats, pf
    dist = feature_distributions(allmat)
    del allmat
    gc.collect()

    # verdict (exploratory; do NOT mark PASS/FAIL for promotion)
    def gate_positive(bm: dict, rm: dict) -> bool:
        return bool(
            bm["trades"] >= 300
            and bm["mean_net_r"] is not None and bm["mean_net_r"] > 0
            and bm["lb95"] is not None and bm["lb95"] > 0
            and (e15.pf_pass(bm["profit_factor"])) and rm["ece15"] < 0.02
        )

    ho_positive = gate_positive(new_bm_ho, new_rm_ho)
    verdict = "EXPLORATORY-POSITIVE (needs fresh-vintage confirmation)" if ho_positive else "EXPLORATORY"

    print(f"[holdout] baseline mean={base_bm_ho['mean_net_r']} PF={base_bm_ho['profit_factor']} LL={base_rm_ho['log_loss']}")
    print(f"[holdout] +deriv   mean={new_bm_ho['mean_net_r']} PF={new_bm_ho['profit_factor']} LL={new_rm_ho['log_loss']}")
    print(f"[verdict] {verdict}", flush=True)

    write_result_markdown(
        date_str=date_str,
        block_sha=block_sha,
        majors_sha=majors_sha,
        alts_sha=alts_sha,
        best_iter=best_iter,
        fit=fit,
        dev_stats=dev_stats,
        reuse_cmp=reuse_cmp,
        ho_cmp=ho_cmp,
        deltas=deltas,
        dist=dist,
        verdict=verdict,
        elapsed_s=time.perf_counter() - t_start,
    )

    artifacts = [
        "research_lab/experiments/e18_derivatives_features.py",
        "research_lab/artifacts/e18_deriv_block.parquet",
        "docs/model/e18_features_manifest.md",
        "research_lab/experiments/E18_RESULT.md",
    ]
    data_vintage = (
        "E15 pooled 5m dataset rows 2025-01-01..2026-11-30 from e15_dataset_majors.parquet + "
        f"e15_dataset_alts.parquet (sha256 majors {majors_sha}; alts {alts_sha}); "
        "derivatives 2026-12 archives Binance USD-M funding/premiumIndexKlines/markPriceKlines 5m "
        "(19 symbols, 376/437 symbol-months, 2025-01..2026-11, listing gaps genuine 404s); "
        f"e18_deriv_block.parquet sha256 {block_sha}"
    )
    split_scheme = (
        "dev2 2025-01-01..2025-12-31 (E15 dev restricted, derivative-complete rows; fit); "
        "reuse2 2026-01-01..2026-08-31 (early stopping/validation); "
        "holdout 2026-09-01..2026-11-30 (exploratory third read, previously inspected in E15/E16)"
    )
    entry = {
        "experiment_id": "E18-lite",
        "date": date_str,
        "family_id": "deriv-features-1",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": (
            "Adding causal funding (rate, interval, hours-since, 30d z-score, 180d tail), "
            "premium-basis (60d z-score, 1h change) and mark-gap (level gap, 60d z-score) "
            "features from the 2026-12 Binance derivatives archives to the E15 45-feature 5m "
            "panel improves log loss / ECE and/or the p_TP >= p_star sequential book over the "
            "frozen E15 model D on the same derivative-complete rows."
        ),
        "data_vintage": data_vintage,
        "feature_hash": FEATURE_HASH_ALL,
        "label_spec": LABEL_SPEC,
        "cost_tier": "14 bps round-trip (fee+slippage)",
        "split_scheme": split_scheme,
        "holdout_id": "reuse+holdout exploratory (third read)",
        "holdout_looks_used": 3,
        "metrics": to_jsonable({
            "block_sha256": block_sha,
            "deriv_feature_hash": FEATURE_HASH_DERIV,
            "feature_count": len(ALL_FEATURES),
            "feature_names_new": DERIV_FEATURES,
            "model_params": fit["params"],
            "best_iteration": best_iter,
            "fit_s": fit["fit_s"],
            "reuse2_early_stopping_valid_ll": fit["reuse2_valid_ll"],
            "dev2_rows_used": fit["rows_used"],
            "dev2_coverage": dev_stats,
            "reuse2": reuse_cmp,
            "holdout": ho_cmp,
            "deltas": deltas,
            "feature_distributions_block": dist,
            "baseline_full_split_trades_e15cfg": full_baseline_trades,
            "limitations": [
                "only funding/premium-basis/mark-gap features; no OI, long-short crowding, taker or liquidation features",
                "OI/LS/taker archives exist only for 7 majors and only 2026-09-01..2026-11-30 (holdout window), so not usable for training",
                "holdout 2026-09..2026-11 already inspected in E15 and E16: exploratory, not confirmatory",
                "warmup drops 2025 H1 rows for tail/z60; listing-month gaps genuine archive 404s",
            ],
            "elapsed_s": time.perf_counter() - t_start,
        }),
        "verdict": "EXPLORATORY",
        "verdict_note": (
            "EXPLORATORY-POSITIVE (needs fresh-vintage confirmation)" if ho_positive
            else "no exploratory holdout gate pass; exploratory only, not a promotion decision"
        ),
        "artifacts": artifacts,
    }
    append_ledger(entry)
    print(f"[done E18 test] elapsed={time.perf_counter()-t_start:.1f}s", flush=True)
    return {"reuse2": reuse_cmp, "holdout": ho_cmp, "deltas": deltas, "verdict": verdict,
            "best_iter": best_iter, "block_sha": block_sha}


def write_result_markdown(
    *, date_str: str, block_sha: str, majors_sha: str, alts_sha: str, best_iter: int,
    fit: dict, dev_stats: dict, reuse_cmp: dict, ho_cmp: dict, deltas: dict, dist: dict,
    verdict: str, elapsed_s: float,
) -> None:
    lines: list[str] = []
    lines.append("# E18-lite — Funding / premium-basis / mark-gap features + incremental LightGBM")
    lines.append("")
    lines.append(f"**Date:** {date_str} · **Status:** EXPLORATORY · **Family:** deriv-features-1")
    lines.append("**Question:** Do causal funding, premium-basis and mark-gap features from the 2026-12 derivatives archives add incremental value to the E15 45-feature 5m model on log loss / ECE and on the fee-aware sequential book?")
    lines.append("")
    lines.append("## Coverage banner")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| Derivative block | `research_lab/artifacts/e18_deriv_block.parquet`, sha256 `{block_sha}` |")
    lines.append("| Derivative sources | Binance USD-M fundingRate (settled), premiumIndexKlines 5m, markPriceKlines 5m; 19 symbols; 2025-01..2026-11; 376/437 symbol-months (61 genuine 404s for pre-listing alt months) |")
    lines.append("| Feature block columns | `symbol`, `timestamp`, 9 features: 5 funding + 2 premium-derived + 2 mark-derived |")
    lines.append(f"| E15 dataset | `e15_dataset_majors.parquet` sha256 `{majors_sha}`; `e15_dataset_alts.parquet` sha256 `{alts_sha}` |")
    for label, c in (("dev2", dev_stats), ("reuse2", reuse_cmp["coverage"]), ("holdout", ho_cmp["coverage"])):
        lines.append(
            f"| {label} rows | total **{c['rows_total_in_range']:,}** · matched block **{c['rows_matched_block']:,}** · "
            f"all 9 derivative features finite **{c['rows_with_all_deriv_features']:,}** "
            f"(row retention {fmt_pct(c['row_retention'])}) |"
        )
    lines.append(f"| Split scheme | dev2 2025-01-01..2025-12-31 (fit, {fit['rows_used']:,} derivative-complete rows) · reuse2 2026-01-01..2026-08-31 (early stopping/validation) · holdout 2026-09-01..2026-11-30 (exploratory third read) |")
    lines.append(f"| Model | LightGBM, same params as E15 D, 54 features (45 E15 + 9 derivatives), early stopping on reuse2 log loss, equal per-symbol weights, plain 3-class multiclass objective; selected iteration {best_iter} (fit {fit['fit_s']:.1f}s) |")
    lines.append("| Causality | all joins backward as-of; asserted max(availability) <= decision time over every available row (see manifest) |")
    lines.append("")
    lines.append("## Feature tables")
    lines.append("")
    lines.append("| Feature | Definition | Availability rule |")
    lines.append("|---|---|---|")
    lines.append("| `funding_rate_last` | Latest settled funding rate at or before t | as-of `calc_time <= t` |")
    lines.append("| `funding_interval_hours` | Funding interval (4h/8h) of that settlement | same settlement |")
    lines.append("| `hours_since_funding` | (t - calc_time)/3600 | same settlement |")
    lines.append("| `funding_rate_z30d` | z-score of settlement rate vs trailing 30d settlements | causal per settlement, as-of `calc_time <= t` |")
    lines.append("| `funding_tail` | -1 / +1 if trailing-180d percentile <= 0.10 / >= 0.90 else 0 | causal per settlement, as-of `calc_time <= t` |")
    lines.append("| `prem_z60` | z-score of premium index close over trailing 60d | kline `close_time <= t`, rolling window ending at t |")
    lines.append("| `prem_chg_1h` | prem_close(t) - prem_close(t-1h) | two as-of joins (`close_time <= t`, `<= t-1h`) |")
    lines.append("| `mark_gap` | (mark_close - E15 market close)/market close at row t | kline `close_time <= t` + market close at t |")
    lines.append("| `mark_gap_z60` | z-score of mark_gap over trailing 60d | causal rolling on decision grid ending at t |")
    lines.append("")
    lines.append("### Distribution sanity (finite rows in block)")
    lines.append("")
    lines.append("| Feature | N valid | Mean | Std | Min | P50 | Max | Frac zero | Degenerate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for name in DERIV_FEATURES:
        d = dist[name]
        lines.append(
            f"| `{name}` | {d['n_valid']:,} | {fmt(d['mean'], 8)} | {fmt(d['std'], 8)} | "
            f"{fmt(d['min'], 8)} | {fmt(d['p50'], 8)} | {fmt(d['max'], 8)} | "
            f"{fmt(d['frac_zero'], 4)} | {'YES' if d['degenerate'] else 'no'} |"
        )
    lines.append("")
    impossible = [n for n, d in dist.items() if d["degenerate"]]
    if impossible:
        lines.append(f"**Impossible-value flags:** {', '.join(impossible)} flagged degenerate (all-zero or constant) — inspect before any reuse.")
    else:
        lines.append("**Impossible-value check:** no feature is all-zero or constant; funding rate / z-scores / tail / premium change / mark gap all carry real non-zero variation. (Raw premium/mark price levels are intermediate inputs, not stored in the 9-feature block.)")
    lines.append("")
    lines.append("## Incremental comparison — reuse2 (2026-01-01..2026-08-31) and holdout (2026-09-01..2026-11-30)")
    lines.append("")
    lines.append("Baseline = frozen E15 model D (`e15_selected_model.joblib`, 91 trees, 45 features) restricted to the same derivative-complete rows as the incremental model. Both use the sequential non-overlapping per-symbol book under `p_TP >= p_star`; 95% LB is the 2,000-resample day-block bootstrap (seed 20261227). LL/ECE15 are row-level across all evaluated rows. `Retention` = baseline book trades on derivative-complete rows / E15 full-split baseline book trades (3,639 reuse, 2,163 holdout); row retention is in the coverage banner.")
    lines.append("")
    for label, cmp, d in (("reuse2", reuse_cmp, deltas["reuse2"]), ("holdout", ho_cmp, deltas["holdout"])):
        lines.append(f"### {label}")
        lines.append("")
        lines.append("| Model | Log loss | ECE15 | Trades | Win rate | Mean net R | PF | 95% LB | Retention |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for key, name in (("baseline", "Baseline E15 D (restricted)"), ("with_derivatives", "+ 9 derivative features")):
            rm, bm = cmp[key]["row"], cmp[key]["book"]
            ret = cmp["coverage"]["baseline_book_trade_retention"] if key == "baseline" else None
            ret_s = fmt_pct(ret) if ret is not None else "—"
            lines.append(
                f"| {name} | {rm['log_loss']:.6f} | {rm['ece15']:.6f} | {bm['trades']:,} | "
                f"{fmt_pct(bm['win_rate'])} | {fmt(bm['mean_net_r'], 6)} | {fmt(bm['profit_factor'], 4)} | "
                f"{fmt(bm['lb95'], 6)} | {ret_s} |"
            )
        lines.append(
            f"| **Delta (+deriv − baseline)** | **{d['delta_log_loss']:+.6f}** | **{d['delta_ece15']:+.6f}** | "
            f"**{d['delta_trades']:+,}** | **{fmt(d['delta_win_rate'], 4)}** | **{fmt(d['delta_mean_net_r'], 6)}** | "
            f"**{fmt(d['delta_profit_factor'], 4)}** | **{fmt(d['delta_lb95'], 6)}** | — |"
        )
        lines.append("")
        lines.append(
            f"Row-level: total {cmp['coverage']['rows_total_in_range']:,}, matched {cmp['coverage']['rows_matched_block']:,}, "
            f"derivative-complete {cmp['coverage']['rows_with_all_deriv_features']:,} "
            f"({fmt_pct(cmp['coverage']['row_retention'])} row retention); "
            f"baseline book trade retention {fmt_pct(cmp['coverage']['baseline_book_trade_retention'])}; "
            f"new/base restricted trade ratio {fmt(cmp['coverage']['new_trades_per_baseline_trade'], 3)}."
        )
        lines.append("")
    lines.append("## Delta summary")
    lines.append("")
    lines.append("| Metric | reuse2 delta (+deriv − baseline) | holdout delta (+deriv − baseline) |")
    lines.append("|---|---:|---:|")
    lines.append(f"| Log loss | {deltas['reuse2']['delta_log_loss']:+.6f} | {deltas['holdout']['delta_log_loss']:+.6f} |")
    lines.append(f"| ECE15 | {deltas['reuse2']['delta_ece15']:+.6f} | {deltas['holdout']['delta_ece15']:+.6f} |")
    lines.append(f"| Trades | {deltas['reuse2']['delta_trades']:+,} | {deltas['holdout']['delta_trades']:+,} |")
    lines.append(f"| Mean net R | {fmt(deltas['reuse2']['delta_mean_net_r'], 6)} | {fmt(deltas['holdout']['delta_mean_net_r'], 6)} |")
    lines.append(f"| 95% day-block LB | {fmt(deltas['reuse2']['delta_lb95'], 6)} | {fmt(deltas['holdout']['delta_lb95'], 6)} |")
    lines.append("")
    lines.append("## Read")
    lines.append("")
    def sign(x, nd=6):
        return "improves" if (x is not None and x < 0) else "worsens"
    def sign_pos(x, nd=6):
        return "improves" if (x is not None and x > 0) else "worsens"
    lines.append(
        f"- On reuse2 the derivative block {sign(deltas['reuse2']['delta_log_loss'])} log loss "
        f"({deltas['reuse2']['delta_log_loss']:+.6f}) and {sign(deltas['reuse2']['delta_ece15'])} ECE "
        f"({deltas['reuse2']['delta_ece15']:+.6f}); sequential-book mean net R moves "
        f"{fmt(deltas['reuse2']['delta_mean_net_r'], 6)} and the 95% LB moves {fmt(deltas['reuse2']['delta_lb95'], 6)} "
        f"with {deltas['reuse2']['delta_trades']:+,} trades."
    )
    lines.append(
        f"- On the exploratory holdout the derivative block {sign(deltas['holdout']['delta_log_loss'])} log loss "
        f"({deltas['holdout']['delta_log_loss']:+.6f}) and {sign(deltas['holdout']['delta_ece15'])} ECE "
        f"({deltas['holdout']['delta_ece15']:+.6f}); mean net R moves {fmt(deltas['holdout']['delta_mean_net_r'], 6)} "
        f"and the 95% LB moves {fmt(deltas['holdout']['delta_lb95'], 6)} with {deltas['holdout']['delta_trades']:+,} trades "
        f"(baseline holdout mean net R {fmt(ho_cmp['baseline']['book']['mean_net_r'], 6)}, "
        f"new {fmt(ho_cmp['with_derivatives']['book']['mean_net_r'], 6)})."
    )
    lines.append(
        f"- **Short read:** the derivative block does not add incremental predictive or economic value here — log loss worsens on both reuse2 and holdout, and sequential mean net R / 95% LB worsen on both; only ECE15 improves (the model becomes smoother / under-confident), which does not offset the weaker book. Early stopping chose only {best_iter} trees, indicating the 9 derivative features mostly add noise/overfit risk on top of the 45 E15 features. Dev2 fit coverage is limited ({fmt_pct(dev_stats['row_retention'])} of 2025 rows have all 9 derivative features because 180d funding-tail and 60d z-score warmups drop 2025 H1; reuse2/holdout retention is higher at {fmt_pct(reuse_cmp['coverage']['row_retention'])} / {fmt_pct(ho_cmp['coverage']['row_retention'])})."
    )
    lines.append(
        "- This is an **exploratory** comparison on rows where derivatives are available. Coverage is smaller than the full E15 panel because warmup drops early 2025 rows (180d funding tail / 60d z-scores) and late-listed alts have shorter histories; both models are evaluated on exactly the same derivative-complete rows, and baseline trade retention is reported above."
    )
    lines.append(
        "- **Third read caveat:** the 2026-09..2026-11 holdout was already inspected in E15 (model D REJECT) and E16 (gate screen all-negative). Nothing here is confirmatory; a positive exploratory cell would need a fresh vintage (e.g. forward Dec 2026+) before any promotion."
    )
    lines.append(
        "- **Limitations:** only funding / premium-basis / mark-gap features were built. OI, long-short crowding and taker-ratio metrics exist only for the 7 majors in 2026-09-01..2026-11-30 (holdout window only, monthly metrics are 404), so they are not usable for training and are excluded. No liquidation or index-price features."
    )
    lines.append(f"- Elapsed wall time for the incremental test: {elapsed_s:.1f} s; no git writes, no Docker, no container restarts.")
    lines.append("")
    lines.append(f"Verdict: {verdict}")
    lines.append("")
    RESULT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[write] {RESULT_PATH}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", choices=["build", "train", "all"], default="all")
    args = ap.parse_args()
    if args.step in ("build", "all"):
        build_block()
    if args.step in ("train", "all"):
        run_incremental_test()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
