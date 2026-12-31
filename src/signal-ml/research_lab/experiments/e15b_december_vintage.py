#!/usr/bin/env python3
"""E15b — confirm/refute the frozen E15 model on a fresh December 2026 5m vintage.

Stages
------
download
    Resumable download of Binance USD-M daily 5m kline zips for the 19 E15
    symbols, 2026-12-01 until the first 404.  Each zip is validated (12 columns,
    288 bars, 00:00..23:55 UTC at 5m spacing, close_time = open + 299999 ms,
    sane OHLC) and stored in the repository's canonical 12-column CSV schema at
    ``data/incoming_2026-12/5m_daily_dec/{SYMBOL}/{SYMBOL}-5m-YYYY-MM-DD.csv``
    (raw zips kept under ``.../5m_daily_dec/zips/{SYMBOL}/``).

build
    For each symbol the full 5m history used by ``e15_build_dataset.py`` (base
    CSV + 2026-09..2026-11 extension for majors, all monthly files for alts) is
    concatenated with the December daily CSVs, the exact same v2 features (32
    deduped repo features + 5 closed-candle 1h MTF + 4 vol-regime + 4 barrier
    fields = 45) and fee-aware labels (tp_atr=2.0, sl_atr=1.0, horizon=48,
    atr_window=14, cost_bps=14.0, delta=0.0) are recomputed, and rows with
    timestamp >= 2026-12-01 and a valid label are kept for both sides.  Output
    has the same 61-column schema as ``e15_dataset_*.parquet`` (split label is
    ``dec2026``) and is written to ``research_lab/artifacts/e15b_dec_dataset.parquet``.
    A November slice of the rebuild is compared feature-by-feature against the
    stored E15 parquet to prove the pipeline did not drift.

eval
    Loads the frozen E15 selected model + config (read-only), checks the feature
    order equals the saved 45-column list exactly, scores December p_TP, applies
    the pre-registered rule (trade when p_TP >= row p_star) on the sequential
    non-overlapping per-symbol book, computes gate metrics, and writes
    ``research_lab/experiments/E15b_RESULT.md``, the dataset manifest
    ``docs/model/e15b_december_dataset_manifest.md`` and the ledger entries
    (LEDGER.json + LEDGER.jsonl).

Do not modify the E15 model, dataset or feature code; this script only reads them.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SIGNAL_ML = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
EXPERIMENTS_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
if str(SIGNAL_ML / "src") not in sys.path:
    sys.path.insert(0, str(SIGNAL_ML / "src"))
if str(EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_DIR))

from crypto_signal.data import load_ohlcv  # noqa: E402
from crypto_signal.features import build_features  # noqa: E402
import fee_aware_labels  # noqa: E402
import e15_build_dataset as bd  # noqa: E402
import e15_train as et  # noqa: E402

# ---------------------------------------------------------------- paths
DATA_DIR = SIGNAL_ML / "data"
DEC_ROOT = DATA_DIR / "incoming_2026-12" / "5m_daily_dec"
ZIP_DIR = DEC_ROOT / "zips"
SEALED_DOWNLOAD_MANIFEST = DEC_ROOT / "sealed_download_manifest.json"
DATASET_PATH = ARTIFACTS_DIR / "e15b_dec_dataset.parquet"
DATASET_MANIFEST_PATH = REPO_ROOT / "docs" / "model" / "e15b_december_dataset_manifest.md"
RESULT_PATH = EXPERIMENTS_DIR / "E15b_RESULT.md"
MODEL_PATH = ARTIFACTS_DIR / "e15_selected_model.joblib"
CONFIG_PATH = ARTIFACTS_DIR / "e15_selected_config.json"
LEDGER_JSON_PATH = EXPERIMENTS_DIR / "LEDGER.json"
LEDGER_JSONL_PATH = EXPERIMENTS_DIR / "LEDGER.jsonl"

# ---------------------------------------------------------------- constants
BASE_URL = "https://data.binance.vision"
DEFAULT_PROXY = "http://127.0.0.1:10808"
DOWNLOAD_START = date(2026, 12, 1)
DOWNLOAD_END = date(2026, 12, 31)
DEC_START = pd.Timestamp("2026-12-01T00:00:00Z")
DEC_END_EXCL = pd.Timestamp("2027-01-01T00:00:00Z")
SPLIT_NAME = "dec2026"
EXPECTED_BARS_PER_DAY = 288
INTERVAL_MS = 5 * 60 * 1000

VISION_COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore",
]
CANONICAL_COLUMNS = [
    "timestamp", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "trade_count", "taker_buy_base_volume",
    "taker_buy_quote_volume", "ignore",
]

GROUP_SPECS = (("majors", bd.MAJOR_SYMBOLS), ("alts", bd.ALT_SYMBOLS))
SYMBOL_GROUPS = {s: g for g, syms in GROUP_SPECS for s in syms}
ALL_SYMBOLS = tuple(bd.MAJOR_SYMBOLS) + tuple(bd.ALT_SYMBOLS)
assert len(ALL_SYMBOLS) == 19 and len(set(ALL_SYMBOLS)) == 19

VERIFY_SYMBOLS = (("BTCUSDT", "majors"), ("XMRUSDT", "alts"))
VERIFY_LO = pd.Timestamp("2026-11-20T00:00:00Z")
VERIFY_HI = pd.Timestamp("2026-11-27T23:55:00Z")

SEED = bd.DEFAULT_SEED
N_BOOT = et.N_BOOT
BAR_NS = et.BAR_NS
DAY_NS = et.DAY_NS
TP_CLASS = et.TP_CLASS

LEDGER_EXPERIMENT_ID = "E15b"


# ================================================================ utils
def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def roundtrip_proxy() -> str:
    for key in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
        value = os.environ.get(key)
        if value:
            return value
    return DEFAULT_PROXY


def fmt_num(value, nd: int = 6) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    v = float(value)
    if not math.isfinite(v):
        return str(v)
    return f"{v:.{nd}f}"


def fmt_pct(value, nd: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{100.0 * float(value):.{nd}f}%"


def fmt_ts(value) -> str:
    if value is None:
        return "n/a"
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts.tz_convert("UTC").strftime("%Y-%m-%d %H:%M UTC")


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
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    return obj


# ================================================================ download
def date_strings(start: date, end: date) -> list[str]:
    out = []
    cur = start
    while cur <= end:
        out.append(cur.isoformat())
        cur += timedelta(days=1)
    return out


def curl_fetch(url: str, dest: Path, timeout: int = 60, attempts: int = 3) -> int | str:
    """Download url to dest via curl through the proxy. Returns HTTP code or error string."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    last: int | str = "no_attempt"
    for attempt in range(attempts):
        tmp.unlink(missing_ok=True)
        cmd = [
            "curl", "-sS", "-L", "--max-time", str(timeout),
            "--proxy", roundtrip_proxy(),
            "-o", str(tmp), "-w", "%{http_code}", url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        code = proc.stdout.strip()[-3:] if proc.stdout.strip() else ""
        if proc.returncode == 0 and code.isdigit():
            http = int(code)
            if http == 200 and tmp.exists() and tmp.stat().st_size > 0:
                tmp.replace(dest)
                return 200
            tmp.unlink(missing_ok=True)
            if http in (403, 404):
                return http
            last = http
        else:
            tmp.unlink(missing_ok=True)
            last = proc.stderr.strip()[:200] or f"curl_exit_{proc.returncode}"
        time.sleep(1.5 * (attempt + 1))
    return last


def _validate_ohlc_frame(df: pd.DataFrame) -> None:
    required = ["open", "high", "low", "close", "volume"]
    for col in required:
        if col not in df.columns:
            raise ValueError(f"missing column {col}")
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if not np.isfinite(df[col].to_numpy(dtype=np.float64)).all():
            raise ValueError(f"column {col} has non-finite values")
    for col in ("open", "high", "low", "close"):
        if (df[col].to_numpy(dtype=np.float64) <= 0).any():
            raise ValueError(f"non-positive {col}")
    if (df["volume"].to_numpy(dtype=np.float64) < 0).any():
        raise ValueError("negative volume")
    hi = df["high"].to_numpy(dtype=np.float64)
    lo = df["low"].to_numpy(dtype=np.float64)
    op = df["open"].to_numpy(dtype=np.float64)
    cl = df["close"].to_numpy(dtype=np.float64)
    if (hi < np.maximum.reduce([op, cl, lo])).any():
        raise ValueError("high below open/close/low")
    if (lo > np.minimum.reduce([op, cl, hi])).any():
        raise ValueError("low above open/close/high")


def validate_daily_frame(df: pd.DataFrame, date_str: str) -> None:
    """Validate a normalized daily 5m frame: 288 rows, exact 5m day coverage."""
    if list(df.columns) != CANONICAL_COLUMNS:
        raise ValueError(f"columns mismatch: {list(df.columns)}")
    if len(df) != EXPECTED_BARS_PER_DAY:
        raise ValueError(f"expected {EXPECTED_BARS_PER_DAY} rows, got {len(df)}")
    ts = pd.to_datetime(df["timestamp"], format="mixed", utc=True)
    ct = pd.to_datetime(df["close_time"], format="mixed", utc=True)
    if ts.isna().any() or ct.isna().any():
        raise ValueError("unparseable timestamps")
    ts_i8 = pd.DatetimeIndex(ts).asi8.astype(np.int64)
    ct_i8 = pd.DatetimeIndex(ct).asi8.astype(np.int64)
    day0 = pd.Timestamp(f"{date_str}T00:00:00Z")
    expected_ts_i8 = day0.value + np.arange(EXPECTED_BARS_PER_DAY, dtype=np.int64) * INTERVAL_MS * 1_000_000
    if not np.array_equal(ts_i8, expected_ts_i8):
        raise ValueError("timestamps are not the exact 288 5m bars of the day")
    if not np.array_equal(ct_i8, ts_i8 + (INTERVAL_MS - 1) * 1_000_000):
        raise ValueError("close_time != timestamp + 299999 ms")
    _validate_ohlc_frame(df)


def normalize_daily_zip(zip_path: Path, date_str: str, out_csv: Path) -> dict:
    """Validate a Binance vision daily zip and write the canonical 12-column CSV."""
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv") and "__MACOSX" not in n]
        if len(names) != 1:
            raise ValueError(f"zip has {len(names)} csv members")
        raw = zf.read(names[0])
    df = pd.read_csv(io.BytesIO(raw))
    if len(df.columns) != 12:
        raise ValueError(f"expected 12 columns, got {len(df.columns)}: {list(df.columns)}")
    cols = list(df.columns)
    if cols == VISION_COLUMNS:
        open_ms = pd.to_numeric(df["open_time"], errors="coerce")
        close_ms = pd.to_numeric(df["close_time"], errors="coerce")
        if open_ms.isna().any() or close_ms.isna().any():
            raise ValueError("non-numeric open_time/close_time")
        ts = pd.to_datetime(open_ms.astype("int64"), unit="ms", utc=True)
        ct = pd.to_datetime(close_ms.astype("int64"), unit="ms", utc=True)
        canonical = pd.DataFrame({
            "timestamp": ts,
            "open": df["open"], "high": df["high"], "low": df["low"], "close": df["close"],
            "volume": df["volume"],
            "close_time": ct,
            "quote_volume": df["quote_volume"],
            "trade_count": df["count"],
            "taker_buy_base_volume": df["taker_buy_volume"],
            "taker_buy_quote_volume": df["taker_buy_quote_volume"],
            "ignore": 0,
        })
    elif cols == CANONICAL_COLUMNS:
        canonical = df.copy()
    else:
        raise ValueError(f"unrecognized 12-column header: {cols}")
    validate_daily_frame(canonical, date_str)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_csv.with_suffix(out_csv.suffix + ".tmp")
    canonical.to_csv(tmp, index=False)
    tmp.replace(out_csv)
    return {"rows": len(canonical), "first_ts": canonical["timestamp"].iloc[0].isoformat(),
            "last_ts": canonical["timestamp"].iloc[-1].isoformat()}


def validate_canonical_daily(path: Path, date_str: str) -> dict:
    df = pd.read_csv(path)
    validate_daily_frame(df, date_str)
    return {"rows": len(df)}


def stage_download() -> dict:
    started = time.perf_counter()
    dates = date_strings(DOWNLOAD_START, DOWNLOAD_END)
    today = utcnow().date()
    DEC_ROOT.mkdir(parents=True, exist_ok=True)
    per_symbol: dict[str, dict] = {}
    n_downloaded = 0
    n_skipped = 0
    for group, symbols in GROUP_SPECS:
        for symbol in symbols:
            sym_dir = DEC_ROOT / symbol
            sym_dir.mkdir(parents=True, exist_ok=True)
            available: list[str] = []
            missing_404: list[str] = []
            errors: list[dict] = []
            for date_str in dates:
                csv_path = sym_dir / f"{symbol}-5m-{date_str}.csv"
                zip_path = ZIP_DIR / symbol / f"{symbol}-5m-{date_str}.zip"
                if csv_path.exists():
                    try:
                        validate_canonical_daily(csv_path, date_str)
                        available.append(date_str)
                        n_skipped += 1
                        continue
                    except Exception as exc:  # stale/invalid CSV -> refetch
                        errors.append({"date": date_str, "kind": "stale_csv", "error": str(exc)})
                        csv_path.unlink(missing_ok=True)
                if zip_path.exists():
                    try:
                        normalize_daily_zip(zip_path, date_str, csv_path)
                        available.append(date_str)
                        n_skipped += 1
                        continue
                    except Exception as exc:
                        errors.append({"date": date_str, "kind": "bad_zip", "error": str(exc)})
                        zip_path.unlink(missing_ok=True)
                cur_date = date.fromisoformat(date_str)
                if cur_date > today:
                    break
                url = f"{BASE_URL}/data/futures/um/daily/klines/{symbol}/5m/{symbol}-5m-{date_str}.zip"
                status = curl_fetch(url, zip_path)
                if status == 404:
                    missing_404.append(date_str)
                    later_present = any(
                        (sym_dir / f"{symbol}-5m-{d}.csv").exists()
                        or (ZIP_DIR / symbol / f"{symbol}-5m-{d}.zip").exists()
                        for d in dates if d > date_str
                    )
                    if not later_present:
                        break  # first 404 ends availability for this symbol
                    continue
                if status != 200:
                    errors.append({"date": date_str, "kind": "http", "status": status})
                    raise RuntimeError(f"{symbol} {date_str}: download failed: {status}")
                try:
                    normalize_daily_zip(zip_path, date_str, csv_path)
                except Exception as exc:
                    zip_path.unlink(missing_ok=True)
                    errors.append({"date": date_str, "kind": "validation", "error": str(exc)})
                    raise RuntimeError(f"{symbol} {date_str}: daily CSV validation failed: {exc}") from exc
                available.append(date_str)
                n_downloaded += 1
            per_symbol[symbol] = {
                "group": group,
                "days_available": len(available),
                "first_day": available[0] if available else None,
                "last_day": available[-1] if available else None,
                "days": available,
                "days_404": missing_404,
                "errors": errors,
            }
            print(f"[download {symbol}] days={len(available)} first={available[0] if available else 'n/a'} "
                  f"last={available[-1] if available else 'n/a'} first404={missing_404[0] if missing_404 else 'n/a'}",
                  flush=True)
    manifest = {
        "generated_at": utcnow().isoformat(),
        "base_url": BASE_URL,
        "date_range_probed": [dates[0], dates[-1]],
        "symbols": list(ALL_SYMBOLS),
        "per_symbol": per_symbol,
        "total_csv_files": int(sum(v["days_available"] for v in per_symbol.values())),
        "total_rows": int(sum(v["days_available"] for v in per_symbol.values()) * EXPECTED_BARS_PER_DAY),
        "validation": "raw zip csv: 12 columns, 288 rows, 5m bars 00:00..23:55 UTC, "
                      "close_time=timestamp+299999ms, finite positive OHLC, high/low sane; "
                      "stored normalized to repo canonical 12-column schema (ISO UTC timestamps)",
        "new_downloads": n_downloaded,
        "cached_skipped": n_skipped,
        "elapsed_s": time.perf_counter() - started,
    }
    SEALED_DOWNLOAD_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[download] files={manifest['total_csv_files']} rows={manifest['total_rows']:,} "
          f"new={n_downloaded} cached={n_skipped} elapsed={manifest['elapsed_s']:.1f}s", flush=True)
    return manifest


# ================================================================ build
def load_full_raw(symbol: str, group: str) -> tuple[pd.DataFrame, dict]:
    """History (through 2026-11) + December daily CSVs, deduped and continuity-checked."""
    hist, hist_info = bd.load_symbol_series(symbol, group)
    dec_files = sorted((DEC_ROOT / symbol).glob(f"{symbol}-5m-2026-12-*.csv"))
    if not dec_files:
        raise FileNotFoundError(f"{symbol}: no December daily CSVs under {DEC_ROOT / symbol}")
    parts = [hist]
    dec_rows = 0
    for path in dec_files:
        frame = load_ohlcv(path, bd.INTERVAL)
        frame = frame[["timestamp", "open", "high", "low", "close", "volume"]].copy()
        dec_rows += len(frame)
        parts.append(frame)
    combined = pd.concat(parts, ignore_index=True)
    dup = combined["timestamp"].duplicated(keep="last")
    dups_removed = int(dup.sum())
    if dups_removed:
        combined = combined.loc[~dup]
    combined = combined.sort_values("timestamp", kind="stable").reset_index(drop=True)
    if combined["timestamp"].duplicated().any():
        raise ValueError(f"{symbol}: duplicate timestamps remain after dedupe")

    ts = combined["timestamp"]
    deltas = ts.diff()
    bad = deltas.notna() & (deltas != bd.BAR_DELTA)
    gaps: list[tuple[pd.Timestamp, pd.Timestamp, int]] = []
    missing_bars = 0
    if bool(bad.any()):
        prev = ts.shift(1)
        for i in np.flatnonzero(bad.to_numpy()):
            left = prev.iloc[i]
            right = ts.iloc[i]
            delta = right - left
            if delta <= pd.Timedelta(0):
                raise ValueError(f"{symbol}: non-increasing timestamps at {right}")
            if delta > bd.BAR_DELTA:
                miss = int(delta // bd.BAR_DELTA) - 1
                missing_bars += miss
                gaps.append((pd.Timestamp(left), pd.Timestamp(right), miss))
            else:
                raise ValueError(f"{symbol}: unexpected sub-bar delta {delta} at {right}")

    # December-only gap check and boundary check.
    dec_mask = (ts >= DEC_START).to_numpy()
    dec_ts = ts.loc[dec_mask]
    dec_deltas = dec_ts.diff().dropna()
    dec_gaps = int((dec_deltas != bd.BAR_DELTA).sum())
    boundary_delta = dec_ts.iloc[0] - hist["timestamp"].iloc[-1]
    boundary_ok = bool(boundary_delta == bd.BAR_DELTA)

    info = {
        "symbol": symbol,
        "group": group,
        "source_file_count": hist_info["source_file_count"] + len(dec_files),
        "history_rows": hist_info["raw_rows"],
        "history_first_ts": hist_info["first_ts"],
        "history_last_ts": hist_info["last_ts"],
        "dec_file_count": len(dec_files),
        "dec_days": len(dec_files),
        "dec_first_day": dec_files[0].name.split("-5m-")[1][:10] if dec_files else None,
        "dec_last_day": dec_files[-1].name.split("-5m-")[1][:10] if dec_files else None,
        "dec_raw_rows": dec_rows,
        "combined_rows": len(combined),
        "cross_duplicates_removed": dups_removed,
        "gap_count": len(gaps),
        "missing_bars": missing_bars,
        "gaps": gaps,
        "dec_gap_count": dec_gaps,
        "boundary_delta_ok": boundary_ok,
        "first_ts": pd.Timestamp(ts.iloc[0]),
        "last_ts": pd.Timestamp(ts.iloc[-1]),
    }
    return combined, info


def compute_arrays(raw: pd.DataFrame, symbol: str) -> dict:
    """Exact E15 feature/label computation over the full (history + December) series."""
    n = len(raw)
    feats = build_features(raw, atr_window=bd.ATR_WINDOW)
    base_columns = tuple(feats.columns)
    expected_38 = tuple(c for c in bd.BUNDLE_42 if c not in bd.BARRIER_PARAM_COLUMNS)
    if base_columns != expected_38:
        raise ValueError(f"{symbol}: build_features columns mismatch expected bundle base-38")
    base_frame = feats.frame
    atr = feats.atr.to_numpy(dtype=np.float64)
    repo32 = base_frame[list(bd.REPO32_COLUMNS)].to_numpy(dtype=np.float64)
    mtf = bd.build_mtf_1h_features(raw)
    vol = bd.build_vol_regime_features(
        raw["close"].to_numpy(dtype=np.float64),
        base_frame["atr_14_normalized"].to_numpy(dtype=np.float64),
    )
    candle_features = np.column_stack([repo32, mtf, vol])
    if candle_features.shape[1] != len(bd.REPO32_COLUMNS) + len(bd.MTF_COLUMNS) + len(bd.VOL_REGIME_COLUMNS):
        raise AssertionError("feature block width mismatch")
    ohlc = raw[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    feature_ok = (
        bd.finite_mask(candle_features)
        & np.isfinite(atr)
        & (atr > 0.0)
        & np.isfinite(ohlc).all(axis=1)
    )
    labelled = fee_aware_labels.labelled_bars(
        raw,
        tp_atr=bd.TP_ATR,
        sl_atr=bd.SL_ATR,
        horizon=bd.HORIZON,
        atr_window=bd.ATR_WINDOW,
        cost_bps=bd.COST_BPS,
        delta=bd.DELTA,
        side="both",
    )

    def side_arrays(side: dict) -> dict[str, np.ndarray]:
        return {
            "label": np.asarray(side["label"], dtype=np.float64),
            "exit_reason": np.asarray(side["exit_reason"], dtype=np.float64),
            "exit_bar": np.asarray(side["exit_bar"], dtype=np.float64),
            "r_gross": np.asarray(side["r_gross"], dtype=np.float64),
            "r_net": np.asarray(side["r_net"], dtype=np.float64),
            "cost_atr": np.asarray(side["cost_atr"], dtype=np.float64),
            "atr_signal": np.asarray(side["atr"], dtype=np.float64),
        }

    long_arrays = side_arrays(labelled["long"])
    short_arrays = side_arrays(labelled["short"])
    if not np.array_equal(long_arrays["atr_signal"], atr, equal_nan=True):
        raise ValueError(f"{symbol}: label ATR differs from feature ATR")

    def label_ok(arrays: dict[str, np.ndarray]) -> np.ndarray:
        return (
            np.isfinite(arrays["label"])
            & np.isfinite(arrays["exit_reason"])
            & np.isfinite(arrays["exit_bar"])
            & np.isfinite(arrays["r_gross"])
            & np.isfinite(arrays["r_net"])
            & np.isfinite(arrays["cost_atr"])
            & np.isfinite(arrays["atr_signal"])
        )

    return {
        "n": n,
        "atr": atr,
        "candle_features": candle_features,
        "feature_ok": feature_ok,
        "long_arrays": long_arrays,
        "short_arrays": short_arrays,
        "long_ok": label_ok(long_arrays),
        "short_ok": label_ok(short_arrays),
    }


def verify_against_e15(symbol: str, group: str, raw: pd.DataFrame, arr: dict) -> dict:
    """Compare rebuilt November rows with the stored E15 parquet (must be identical)."""
    path = bd.MAJORS_PATH if group == "majors" else bd.ALTS_PATH
    cols = ["symbol", "timestamp", "direction_sign", "label", "exit_reason", "exit_bar",
            "r_gross", "r_net", "cost_atr", "p_star", "atr", "atr_signal", *bd.FEATURE_COLUMNS]
    cols = list(dict.fromkeys(cols))
    tbl = pq.read_table(
        path,
        columns=cols,
        filters=[
            ("symbol", "==", symbol),
            ("timestamp", ">=", VERIFY_LO.to_pydatetime()),
            ("timestamp", "<=", VERIFY_HI.to_pydatetime()),
        ],
    )
    stored = tbl.to_pandas()
    ts_ns = raw["timestamp"].astype("int64").to_numpy()
    window = (ts_ns >= VERIFY_LO.value) & (ts_ns <= VERIFY_HI.value)
    result = {"symbol": symbol, "rows_compared": 0, "max_abs_diff": {}}
    for side, sign, arrays, ok in (
        ("long", 1.0, arr["long_arrays"], arr["long_ok"]),
        ("short", -1.0, arr["short_arrays"], arr["short_ok"]),
    ):
        mask = window & arr["feature_ok"] & ok
        idx = np.flatnonzero(mask)
        exp_ts = pd.DatetimeIndex(raw["timestamp"].iloc[idx]).asi8
        sub = stored.loc[stored["direction_sign"] == sign].sort_values("timestamp")
        if len(sub) != len(idx):
            raise ValueError(f"{symbol}/{side}: verify row count {len(sub)} != rebuild {len(idx)}")
        if not np.array_equal(pd.DatetimeIndex(sub["timestamp"]).asi8, exp_ts):
            raise ValueError(f"{symbol}/{side}: verify timestamps mismatch")
        ours = np.column_stack([
            arr["candle_features"][idx].astype(np.float32),
            np.full(len(idx), bd.TP_ATR, dtype=np.float32),
            np.full(len(idx), bd.SL_ATR, dtype=np.float32),
            np.full(len(idx), bd.RR, dtype=np.float32),
            np.full(len(idx), sign, dtype=np.float32),
        ]).astype(np.float32)
        for j, name in enumerate(bd.FEATURE_COLUMNS):
            d = float(np.max(np.abs(ours[:, j].astype(np.float64) - sub[name].to_numpy(dtype=np.float64))))
            result["max_abs_diff"][f"{side}:{name}"] = d
            if d > 1e-6:
                raise ValueError(f"{symbol}/{side}: feature {name} drifted by {d}")
        for key in ("label", "exit_reason", "exit_bar"):
            if not np.array_equal(sub[key].to_numpy(), np.rint(arrays[key][idx]).astype(sub[key].dtype)):
                raise ValueError(f"{symbol}/{side}: {key} mismatch vs E15")
        side_pstar = (bd.SL_ATR + arrays["cost_atr"][idx]) / (bd.TP_ATR + bd.SL_ATR)
        for key, our_vals in (
            ("r_gross", arrays["r_gross"][idx]),
            ("r_net", arrays["r_net"][idx]),
            ("cost_atr", arrays["cost_atr"][idx]),
            ("p_star", side_pstar),
        ):
            d = float(np.max(np.abs(our_vals.astype(np.float32).astype(np.float64)
                                   - sub[key].to_numpy(dtype=np.float64))))
            result["max_abs_diff"][f"{side}:{key}"] = d
            if d > 1e-6:
                raise ValueError(f"{symbol}/{side}: {key} drifted by {d}")
        result["rows_compared"] += int(len(idx))
    result["features_compared"] = len(bd.FEATURE_COLUMNS)
    result["max_feature_abs_diff"] = max(
        v for k, v in result["max_abs_diff"].items() if k.split(":", 1)[1] in set(bd.FEATURE_COLUMNS)
    )
    result["match_exact"] = True
    return result


def assemble_table(symbol: str, raw: pd.DataFrame, arr: dict, keep_long: np.ndarray,
                   keep_short: np.ndarray) -> tuple[pa.Table, dict]:
    """Assemble the 61-column E15-schema table for the kept long/short rows of one symbol."""
    idx_long = np.flatnonzero(keep_long)
    idx_short = np.flatnonzero(keep_short)
    if len(idx_long) == 0 or len(idx_short) == 0:
        raise ValueError(f"{symbol}: no kept rows on one side (L={len(idx_long)}, S={len(idx_short)})")
    src = np.concatenate([idx_long, idx_short])
    is_long = np.concatenate(
        [np.ones(len(idx_long), dtype=bool), np.zeros(len(idx_short), dtype=bool)]
    )
    direction = np.where(is_long, 1.0, -1.0).astype(np.float64)
    m = len(src)
    split_arr = np.full(m, SPLIT_NAME, dtype=object)
    long_arrays, short_arrays = arr["long_arrays"], arr["short_arrays"]
    labels_float = np.where(is_long, long_arrays["label"][src], short_arrays["label"][src])
    reasons_float = np.where(is_long, long_arrays["exit_reason"][src], short_arrays["exit_reason"][src])
    bars_float = np.where(is_long, long_arrays["exit_bar"][src], short_arrays["exit_bar"][src])
    for name, vals in (("label", labels_float), ("exit_reason", reasons_float)):
        if not np.all(np.isin(vals, (-1.0, 0.0, 1.0))):
            raise ValueError(f"{symbol}: unexpected {name} values")
    if not np.all(np.equal(np.rint(bars_float), bars_float)):
        raise ValueError(f"{symbol}: non-integer exit_bar values")
    if bars_float.min() < 1 or bars_float.max() > bd.HORIZON:
        raise ValueError(f"{symbol}: exit_bar out of range")
    label_i8 = np.rint(labels_float).astype(np.int8)
    reason_i8 = np.rint(reasons_float).astype(np.int8)
    exit_bar_i8 = np.rint(bars_float).astype(np.int8)
    r_gross = np.where(is_long, long_arrays["r_gross"][src], short_arrays["r_gross"][src]).astype(np.float32)
    r_net = np.where(is_long, long_arrays["r_net"][src], short_arrays["r_net"][src]).astype(np.float32)
    cost_atr = np.where(is_long, long_arrays["cost_atr"][src], short_arrays["cost_atr"][src]).astype(np.float32)
    atr_signal = np.where(is_long, long_arrays["atr_signal"][src], short_arrays["atr_signal"][src]).astype(np.float32)
    p_star = ((bd.SL_ATR + cost_atr.astype(np.float64)) / (bd.TP_ATR + bd.SL_ATR)).astype(np.float32)
    atr = arr["atr"]

    features_out = arr["candle_features"][src].astype(np.float32)
    barrier_vals = {
        "take_profit_atr": np.full(m, bd.TP_ATR, dtype=np.float32),
        "stop_loss_atr": np.full(m, bd.SL_ATR, dtype=np.float32),
        "risk_reward_ratio": np.full(m, bd.RR, dtype=np.float32),
        "direction_sign": direction.astype(np.float32),
    }
    feature_matrix = np.column_stack([features_out, *barrier_vals.values()]).astype(np.float32, copy=False)
    if feature_matrix.shape[1] != len(bd.FEATURE_COLUMNS):
        raise AssertionError("full feature matrix width mismatch")
    if not np.isfinite(feature_matrix).all():
        raise ValueError(f"{symbol}: NaN/Inf remains in output features")
    for arr_name, values in (("r_gross", r_gross), ("r_net", r_net), ("cost_atr", cost_atr),
                             ("atr_signal", atr_signal), ("p_star", p_star)):
        if not np.isfinite(values).all():
            raise ValueError(f"{symbol}: NaN/Inf remains in {arr_name}")

    schema = bd.build_schema()
    columns: list[pa.Array] = []
    columns.append(pa.array(np.full(m, symbol, dtype=object), type=pa.string()))
    ts_series = pd.Series(pd.DatetimeIndex(raw["timestamp"].to_numpy()[src]))
    if ts_series.dt.tz is None:
        ts_series = ts_series.dt.tz_localize("UTC")
    columns.append(pa.array(ts_series, type=pa.timestamp("ns", tz="UTC")))
    columns.append(pa.array(split_arr.astype(str), type=pa.string()))
    for name in ("open", "high", "low", "close"):
        columns.append(pa.array(raw[name].to_numpy(dtype=np.float64)[src], type=pa.float64()))
    columns.append(pa.array(atr[src].astype(np.float64), type=pa.float64()))
    for j in range(len(bd.FEATURE_COLUMNS)):
        columns.append(pa.array(np.ascontiguousarray(feature_matrix[:, j]), type=pa.float32()))
    columns.append(pa.array(label_i8, type=pa.int8()))
    columns.append(pa.array(reason_i8, type=pa.int8()))
    columns.append(pa.array(exit_bar_i8, type=pa.int8()))
    columns.append(pa.array(r_gross, type=pa.float32()))
    columns.append(pa.array(r_net, type=pa.float32()))
    columns.append(pa.array(cost_atr, type=pa.float32()))
    columns.append(pa.array(atr_signal, type=pa.float32()))
    columns.append(pa.array(p_star, type=pa.float32()))
    table = pa.Table.from_arrays(columns, schema=schema)
    if table.column_names != list(bd.OUTPUT_COLUMNS):
        raise AssertionError("output schema mismatch")

    def side_stats(lo: int, hi: int) -> dict:
        labs = label_i8[lo:hi]
        rn = r_net[lo:hi].astype(np.float64)
        rg = r_gross[lo:hi].astype(np.float64)
        n_side = hi - lo
        return {
            "rows": int(n_side),
            "label_1": int((labs == 1).sum()),
            "label_m1": int((labs == -1).sum()),
            "label_0": int((labs == 0).sum()),
            "rate_1": float((labs == 1).mean()),
            "rate_m1": float((labs == -1).mean()),
            "rate_0": float((labs == 0).mean()),
            "mean_r_net": float(rn.mean()),
            "mean_r_gross": float(rg.mean()),
        }

    stats = {
        "long_rows": int(len(idx_long)),
        "short_rows": int(len(idx_short)),
        "rows": int(m),
        "side_stats": {"long": side_stats(0, len(idx_long)), "short": side_stats(len(idx_long), m)},
        "label_1": int((label_i8 == 1).sum()),
        "label_m1": int((label_i8 == -1).sum()),
        "label_0": int((label_i8 == 0).sum()),
        "rate_1": float((label_i8 == 1).mean()),
        "rate_m1": float((label_i8 == -1).mean()),
        "rate_0": float((label_i8 == 0).mean()),
        "mean_r_net": float(r_net.astype(np.float64).mean()),
        "mean_r_gross": float(r_gross.astype(np.float64).mean()),
        "exit_bar_mean": float(exit_bar_i8.mean()),
        "min_ts": pd.Timestamp(ts_series.min()),
        "max_ts": pd.Timestamp(ts_series.max()),
    }
    return table, stats


def stage_build() -> dict:
    started = time.perf_counter()
    if not SEALED_DOWNLOAD_MANIFEST.is_file():
        raise FileNotFoundError(f"run download stage first: {SEALED_DOWNLOAD_MANIFEST} missing")
    download_manifest = json.loads(SEALED_DOWNLOAD_MANIFEST.read_text(encoding="utf-8"))
    schema = bd.build_schema()
    if len(bd.OUTPUT_COLUMNS) != 61:
        raise ValueError(f"expected 61 output columns, got {len(bd.OUTPUT_COLUMNS)}")
    if DATASET_PATH.exists():
        DATASET_PATH.unlink()
    writer = pq.ParquetWriter(DATASET_PATH, schema, compression="snappy")
    symbol_infos: list[dict] = []
    verify_results: list[dict] = []
    total_rows = 0
    try:
        for group, symbols in GROUP_SPECS:
            for symbol in symbols:
                t0 = time.perf_counter()
                raw, info = load_full_raw(symbol, group)
                arr = compute_arrays(raw, symbol)
                ts = raw["timestamp"]
                dec_mask = ((ts >= DEC_START) & (ts < DEC_END_EXCL)).to_numpy()
                keep_long = dec_mask & arr["feature_ok"] & arr["long_ok"]
                keep_short = dec_mask & arr["feature_ok"] & arr["short_ok"]
                dec_rows = int(dec_mask.sum())
                warmup_dropped_dec = int((dec_mask & ~arr["feature_ok"]).sum())
                label_nan_long = int((dec_mask & arr["feature_ok"] & ~arr["long_ok"]).sum())
                label_nan_short = int((dec_mask & arr["feature_ok"] & ~arr["short_ok"]).sum())
                if symbol in dict(VERIFY_SYMBOLS):
                    vr = verify_against_e15(symbol, group, raw, arr)
                    verify_results.append(vr)
                    print(f"[verify {symbol}] rows={vr['rows_compared']:,} "
                          f"max_feature_abs_diff={vr['max_feature_abs_diff']:.3e} exact={vr['match_exact']}",
                          flush=True)
                table, stats = assemble_table(symbol, raw, arr, keep_long, keep_short)
                if table.num_rows != stats["rows"]:
                    raise AssertionError(f"{symbol}: table rows != stats rows")
                expected_kept = 2 * dec_rows - 2 * warmup_dropped_dec - label_nan_long - label_nan_short
                if stats["rows"] != expected_kept:
                    raise AssertionError(
                        f"{symbol}: kept rows {stats['rows']} != funnel expectation {expected_kept}"
                    )
                writer.write_table(table, row_group_size=100_000)
                total_rows += table.num_rows
                info.update(stats)
                info.update({
                    "dec_rows": dec_rows,
                    "dec_feature_invalid": warmup_dropped_dec,
                    "label_nan_dropped_long": label_nan_long,
                    "label_nan_dropped_short": label_nan_short,
                    "elapsed_s": time.perf_counter() - t0,
                })
                symbol_infos.append(info)
                print(f"[build {symbol}] dec_raw={dec_rows:,} rows={stats['rows']:,} "
                      f"(L={stats['long_rows']:,} S={stats['short_rows']:,}) "
                      f"labels +1={stats['rate_1']:.3f} -1={stats['rate_m1']:.3f} 0={stats['rate_0']:.3f} "
                      f"mean_r_net={stats['mean_r_net']:.5f} t={info['elapsed_s']:.1f}s", flush=True)
                del raw, arr, table
    finally:
        writer.close()

    # ---- readback verification ----
    pf = pq.ParquetFile(DATASET_PATH)
    meta_rows = pf.metadata.num_rows
    actual_schema = pf.schema_arrow
    if actual_schema.names != list(bd.OUTPUT_COLUMNS):
        raise ValueError("written schema names mismatch")
    for expected_field, actual_field in zip(schema, actual_schema):
        if expected_field.name == "timestamp":
            if not pa.types.is_timestamp(actual_field.type):
                raise ValueError("timestamp is not timestamp type")
        elif expected_field.type != actual_field.type:
            raise ValueError(f"column {expected_field.name}: type {actual_field.type} != {expected_field.type}")
    if meta_rows != total_rows:
        raise AssertionError(f"parquet rows {meta_rows} != written {total_rows}")

    rb_cols = ["symbol", "timestamp", "split", "direction_sign", "label", "exit_reason",
               "exit_bar", "r_gross", "r_net", "cost_atr", "p_star", "atr", "atr_signal"]
    df = pq.read_table(DATASET_PATH, columns=rb_cols).to_pandas()
    if len(df) != total_rows:
        raise AssertionError("readback rows mismatch")
    if not (df["split"] == SPLIT_NAME).all():
        raise ValueError("unexpected split labels in dataset")
    if not np.isin(df["label"].to_numpy(), (-1, 0, 1)).all():
        raise ValueError("unexpected label values")
    if not np.array_equal(df["label"].to_numpy(), df["exit_reason"].to_numpy()):
        raise ValueError("exit_reason != label")
    if not np.isfinite(df["r_net"].to_numpy(dtype=np.float64)).all():
        raise ValueError("non-finite r_net")
    if not np.isfinite(df["p_star"].to_numpy(dtype=np.float64)).all():
        raise ValueError("non-finite p_star")
    expected_pstar = (bd.SL_ATR + df["cost_atr"].to_numpy(dtype=np.float64)) / (bd.TP_ATR + bd.SL_ATR)
    if not np.allclose(df["p_star"].to_numpy(dtype=np.float64), expected_pstar, atol=5e-6):
        raise ValueError("p_star formula mismatch")
    if not np.allclose(df["atr_signal"].to_numpy(dtype=np.float64), df["atr"].to_numpy(dtype=np.float64),
                       rtol=1e-5, atol=1e-5):
        raise ValueError("atr_signal differs from atr")
    if not (df["timestamp"] >= DEC_START).all() or not (df["timestamp"] < DEC_END_EXCL).all():
        raise ValueError("dataset contains timestamps outside December 2026")
    if df.duplicated(subset=["symbol", "timestamp", "direction_sign"]).any():
        raise ValueError("duplicate (symbol, timestamp, direction_sign) rows")
    for sym, group in df.groupby("symbol", sort=False):
        dirs = group["direction_sign"].to_numpy()
        if dirs[0] != 1.0 or dirs[-1] != -1.0:
            raise ValueError(f"{sym}: expected long block then short block")
        if int(np.count_nonzero(dirs[1:] != dirs[:-1])) != 1:
            raise ValueError(f"{sym}: expected exactly one long->short transition")
        for sign, sub in group.groupby("direction_sign", sort=False):
            if not sub["timestamp"].is_monotonic_increasing:
                raise ValueError(f"{sym}/{sign}: timestamps not ascending within side")

    dataset_sha = sha256_file(DATASET_PATH)
    total_by_symbol = {i["symbol"]: i["rows"] for i in symbol_infos}
    if sum(total_by_symbol.values()) != total_rows:
        raise AssertionError("per-symbol rows do not sum to total")
    for sym, n_rows in df["symbol"].value_counts().to_dict().items():
        if int(n_rows) != total_by_symbol[sym]:
            raise AssertionError(f"{sym}: readback rows != built rows")

    feature_summary = []
    for name in bd.FEATURE_COLUMNS:
        vals = pq.read_table(DATASET_PATH, columns=[name]).column(0).to_numpy(zero_copy_only=False)
        if not np.isfinite(vals).all():
            raise ValueError(f"feature {name} contains NaN/Inf in stored file")
        feature_summary.append({
            "column": name, "min": float(vals.min()), "max": float(vals.max()),
            "mean": float(vals.mean()), "std": float(vals.std()),
        })
    severity = {
        "total_rows": int(total_rows),
        "sha256": dataset_sha,
        "bytes": DATASET_PATH.stat().st_size,
        "min_ts": df["timestamp"].min(),
        "max_ts": df["timestamp"].max(),
        "date_min": df["timestamp"].min().strftime("%Y-%m-%d"),
        "date_max": df["timestamp"].max().strftime("%Y-%m-%d"),
        "label_1": int((df["label"] == 1).sum()),
        "label_m1": int((df["label"] == -1).sum()),
        "label_0": int((df["label"] == 0).sum()),
        "rate_1": float((df["label"] == 1).mean()),
        "rate_m1": float((df["label"] == -1).mean()),
        "rate_0": float((df["label"] == 0).mean()),
        "mean_r_net": float(df["r_net"].astype(np.float64).mean()),
        "mean_r_gross": float(df["r_gross"].astype(np.float64).mean()),
        "long_rows": int((df["direction_sign"] == 1.0).sum()),
        "short_rows": int((df["direction_sign"] == -1.0).sum()),
        "n_symbols": int(df["symbol"].nunique()),
        "exit_bar_mean": float(df["exit_bar"].astype(np.float64).mean()),
    }
    if severity["long_rows"] != severity["short_rows"]:
        raise ValueError("long and short row counts differ")
    if severity["n_symbols"] != 19:
        raise ValueError("expected 19 symbols")

    summary = {
        "generated_at": utcnow().isoformat(),
        "artifact": "research_lab/artifacts/e15b_dec_dataset.parquet",
        "sha256": dataset_sha,
        "bytes": int(DATASET_PATH.stat().st_size),
        "rows": int(total_rows),
        "schema_columns": len(bd.OUTPUT_COLUMNS),
        "symbol_infos": symbol_infos,
        "verify_results": verify_results,
        "feature_summary": feature_summary,
        "severity": severity,
        "download_manifest": download_manifest,
        "elapsed_s": time.perf_counter() - started,
    }
    (SIGNAL_ML / "research_lab" / "artifacts").mkdir(parents=True, exist_ok=True)
    # Keep a machine-readable build summary next to the deliverable markdown only in memory;
    # all content is written into docs/model/e15b_december_dataset_manifest.md below.
    write_dataset_manifest(summary)
    print(f"[build] rows={total_rows:,} sha256={dataset_sha} bytes={summary['bytes']:,} "
          f"elapsed={summary['elapsed_s']:.1f}s", flush=True)
    return summary


# ================================================================ manifest markdown
def write_dataset_manifest(summary: dict) -> None:
    sev = summary["severity"]
    dm = summary["download_manifest"]
    infos = summary["symbol_infos"]
    verify = summary["verify_results"]
    lines: list[str] = []
    lines.append("# E15b December 2026 fresh-vintage dataset manifest")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{summary['generated_at']}`")
    lines.append("- Script: `src/signal-ml/research_lab/experiments/e15b_december_vintage.py`")
    lines.append("- Artifact: `research_lab/artifacts/e15b_dec_dataset.parquet`")
    lines.append(f"- SHA-256: `{summary['sha256']}`")
    lines.append(f"- Size: {summary['bytes']:,} bytes; rows: **{sev['total_rows']:,}**; columns: **{summary['schema_columns']}** "
                 "(same 61-column schema as `e15_dataset_*.parquet`; split field = `dec2026`)")
    lines.append(f"- Date range: `{sev['date_min']}` → `{sev['date_max']}` (timestamps `{sev['min_ts'].isoformat()}` → `{sev['max_ts'].isoformat()}`)")
    lines.append(f"- Symbols: 19 — 7 majors ({', '.join(bd.MAJOR_SYMBOLS)}) + 12 alts ({', '.join(bd.ALT_SYMBOLS)})")
    lines.append("- Sides: both — `direction_sign=+1` long then `direction_sign=-1` short per symbol, each ascending by timestamp")
    lines.append("- Label config: `fee_aware_labels.labelled_bars` tp_atr=2.0, sl_atr=1.0, horizon=48, atr_window=14, "
                 "cost_bps=14.0, delta=0.0; next-bar-open entry, adverse-first ties, timeout marked to market; "
                 "`p_star = (1.0 + cost_atr) / 3.0`")
    lines.append("- Feature config: identical to E15 — 32 deduped repo features + 5 closed-candle 1h MTF + 4 vol-regime "
                 "+ 4 barrier/request fields = 45 features")
    lines.append(f"- Feature hash (sha256 of newline-joined 45 names): `{et.FEATURE_HASH}`")
    lines.append("")
    lines.append("## Data source and download coverage")
    lines.append("")
    lines.append(
        f"- Source: Binance USD-M futures daily 5m klines, `{dm['base_url']}/data/futures/um/daily/klines/"
        "{SYMBOL}/5m/{SYMBOL}-5m-YYYY-MM-DD.zip`, probed "
        f"{dm['date_range_probed'][0]} → {dm['date_range_probed'][1]}, "
        "stopping each symbol at the first HTTP 404."
    )
    lines.append(f"- Stored under `src/signal-ml/data/incoming_2026-12/5m_daily_dec/{{SYMBOL}}/{{SYMBOL}}-5m-YYYY-MM-DD.csv` "
                 f"(raw zips under `.../5m_daily_dec/zips/{{SYMBOL}}/`); download manifest: "
                 "`src/signal-ml/data/incoming_2026-12/5m_daily_dec/sealed_download_manifest.json`.")
    lines.append(f"- Total validated daily CSVs: **{dm['total_csv_files']}** files = {dm['total_rows']:,} bars "
                 f"(288 bars/file).")
    lines.append(f"- Validation per file: 12 columns, 288 rows, timestamps 00:00..23:55 UTC at exact 5m spacing, "
                 "close_time = timestamp + 299999 ms, finite positive OHLC, high >= max(open,close,low), "
                 "low <= min(open,close,high), volume >= 0. All passed.")
    lines.append("- The raw Binance daily zips use epoch-ms `open_time`/`count`/`taker_buy_volume` headers; each was "
                 "normalized to the repo canonical 12-column schema (`timestamp`, `open`, `high`, `low`, `close`, "
                 "`volume`, `close_time`, `quote_volume`, `trade_count`, `taker_buy_base_volume`, "
                 "`taker_buy_quote_volume`, `ignore`) with ISO-8601 UTC timestamps before validation/storage.")
    lines.append("")
    lines.append("### Days available per symbol")
    lines.append("")
    lines.append("| Symbol | Group | Days available | First day | Last day | First 404 probe |")
    lines.append("|---|---|---:|---|---|---|")
    for symbol in ALL_SYMBOLS:
        st = dm["per_symbol"][symbol]
        lines.append(f"| {symbol} | {st['group']} | {st['days_available']} | {st['first_day']} | {st['last_day']} | "
                     f"{st['days_404'][0] if st['days_404'] else 'n/a'} |")
    lines.append("")
    lines.append("## Dataset composition — rows per symbol and side")
    lines.append("")
    lines.append("| Symbol | Group | History rows (→2026-11) | Dec days | Dec raw bars | Dec rows kept | Long rows | Short rows | "
                 "First kept ts | Last kept ts |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---|---|")
    for info in infos:
        lines.append(
            f"| {info['symbol']} | {info['group']} | {info['history_rows']:,} | {info['dec_days']} | "
            f"{info['dec_raw_rows']:,} | {info['rows']:,} | {info['long_rows']:,} | {info['short_rows']:,} | "
            f"{fmt_ts(info['min_ts'])} | {fmt_ts(info['max_ts'])} |"
        )
    lines.append(
        f"| **total** | — | {sum(i['history_rows'] for i in infos):,} | "
        f"{sum(i['dec_days'] for i in infos)} | {sum(i['dec_raw_rows'] for i in infos):,} | "
        f"{sev['total_rows']:,} | {sev['long_rows']:,} | {sev['short_rows']:,} | — | — |")
    lines.append("")
    lines.append("## Label rates and mean r_net — per symbol and side")
    lines.append("")
    lines.append("| Symbol | Side | Rows | +1 count | +1 rate | -1 count | -1 rate | 0 count | 0 rate | Mean r_net | Mean r_gross |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for info in infos:
        for side in ("long", "short"):
            st = info["side_stats"][side]
            lines.append(
                f"| {info['symbol']} | {side} | {st['rows']:,} | {st['label_1']:,} | {fmt_pct(st['rate_1'])} | "
                f"{st['label_m1']:,} | {fmt_pct(st['rate_m1'])} | {st['label_0']:,} | {fmt_pct(st['rate_0'])} | "
                f"{fmt_num(st['mean_r_net'])} | {fmt_num(st['mean_r_gross'])} |"
            )
    lines.append("")
    lines.append("### Pooled label distribution")
    lines.append("")
    lines.append("| Class | Count | Rate |")
    lines.append("|---|---:|---:|")
    lines.append(f"| +1 TP first | {sev['label_1']:,} | {fmt_pct(sev['rate_1'])} |")
    lines.append(f"| -1 SL first | {sev['label_m1']:,} | {fmt_pct(sev['rate_m1'])} |")
    lines.append(f"| 0 timeout | {sev['label_0']:,} | {fmt_pct(sev['rate_0'])} |")
    lines.append(f"| **Total** | **{sev['total_rows']:,}** | 100.00% |")
    lines.append("")
    lines.append(f"- Pooled mean r_net: **{fmt_num(sev['mean_r_net'])}**; pooled mean r_gross: {fmt_num(sev['mean_r_gross'])}; "
                 f"mean exit bar: {fmt_num(sev['exit_bar_mean'], 3)}.")
    lines.append("")
    lines.append("## Gaps and continuity")
    lines.append("")
    lines.append("| Symbol | Combined rows | Gap segments (full series) | Missing bars (full series) | Dec-only gap segments | "
                 "Nov→Dec boundary 5m contiguous | Dec feature-invalid rows | Label-NaN dropped L/S |")
    lines.append("|---|---:|---:|---:|---:|---|---:|---|")
    for info in infos:
        lines.append(
            f"| {info['symbol']} | {info['combined_rows']:,} | {info['gap_count']} | {info['missing_bars']:,} | "
            f"{info['dec_gap_count']} | {'YES' if info['boundary_delta_ok'] else 'NO'} | "
            f"{info['dec_feature_invalid']:,} | {info['label_nan_dropped_long']}/{info['label_nan_dropped_short']} |"
        )
    lines.append("")
    total_gap_segments = sum(i["gap_count"] for i in infos)
    total_dec_gaps = sum(i["dec_gap_count"] for i in infos)
    total_dec_invalid = sum(i["dec_feature_invalid"] for i in infos)
    total_label_nan = sum(i["label_nan_dropped_long"] for i in infos) + sum(i["label_nan_dropped_short"] for i in infos)
    lines.append(f"- Full-series gap segments across the 19 concatenated history+December series: {total_gap_segments}; "
                 f"missing bars: {sum(i['missing_bars'] for i in infos):,}.")
    lines.append(f"- December-only gap segments: **{total_dec_gaps}**; December feature-invalid rows: {total_dec_invalid:,}; "
                 f"December label-NaN dropped rows (long+short): {total_label_nan:,} (final 48 bars per symbol with no "
                 "complete forward window, both sides).")
    dec_days_min = min(i["dec_days"] for i in infos)
    dec_days_max = max(i["dec_days"] for i in infos)
    dec_days_text = str(dec_days_min) if dec_days_min == dec_days_max else f"{dec_days_min}..{dec_days_max}"
    lines.append(f"- December raw bars vs kept rows: December days per symbol = {dec_days_text} × 288 bars; "
                 f"the dropped rows are the unresolved last 48 bars per side (label-NaN: {total_label_nan:,}) plus any "
                 f"feature-invalid bars ({total_dec_invalid:,} bars); no warm-up drop is expected because the history "
                 "precedes December. The kept-row funnel reconciles exactly per symbol.")
    lines.append("")
    lines.append("### Gap detail (history + December concatenated series)")
    lines.append("")
    any_gap = False
    for info in infos:
        if info["gap_count"] == 0:
            continue
        any_gap = True
        segments = info["gaps"][:6]
        text = "; ".join(f"{fmt_ts(l)} → {fmt_ts(r)} ({m:,} missing bars)" for l, r, m in segments)
        extra = "" if len(info["gaps"]) <= 6 else f"; ... {len(info['gaps']) - 6} more"
        lines.append(f"- {info['symbol']}: {info['gap_count']} segment(s): {text}{extra}")
    if not any_gap:
        lines.append("- No gaps in any symbol.")
    lines.append("")
    lines.append("## Feature pipeline verification against stored E15 parquet")
    lines.append("")
    lines.append("The rebuild recomputes features/labels on the extended series; because all features are causal, the "
                 "November rows must equal the stored E15 dataset values exactly. Checked on a full week "
                 f"({VERIFY_LO.strftime('%Y-%m-%d')} → {VERIFY_HI.strftime('%Y-%m-%d %H:%M UTC')}), both sides:")
    lines.append("")
    lines.append("| Symbol | Rows compared | Features compared | Max abs feature diff | Outcome fields | Exact match |")
    lines.append("|---|---:|---:|---:|---|---|")
    for vr in verify:
        lines.append(
            f"| {vr['symbol']} | {vr['rows_compared']:,} | {vr['features_compared']} | "
            f"{vr['max_feature_abs_diff']:.3e} | label, exit_reason, exit_bar, r_gross, r_net, cost_atr, p_star "
            f"(max diff <= 1e-6) | {'PASS' if vr['match_exact'] else 'FAIL'} |"
        )
    lines.append("")
    lines.append("## Feature column order (same 45 columns as E15 `feature_columns`)")
    lines.append("")
    for i, name in enumerate(bd.FEATURE_COLUMNS, start=1):
        lines.append(f"{i}. `{name}`")
    lines.append("")
    lines.append("## Schema (61 columns, identical to `e15_dataset_*.parquet`)")
    lines.append("")
    lines.append("| # | Column | Dtype |")
    lines.append("|---:|---|---|")
    for idx, field in enumerate(schema_for_manifest(), start=1):
        lines.append(f"| {idx} | `{field[0]}` | `{field[1]}` |")
    lines.append("")
    lines.append("## Sanity checks asserted by the script")
    lines.append("")
    lines.append("- Output schema names/dtypes equal `e15_build_dataset.build_schema()` (61 columns): PASS")
    lines.append("- No duplicate (symbol, timestamp, direction_sign); long block then short block per symbol; "
                 "timestamps ascending within each side: PASS")
    lines.append("- No NaN/Inf in any of 45 stored features or label fields; label/exit_reason in {-1,0,1}; "
                 "exit_reason == label; exit_bar in [1,48]: PASS")
    lines.append("- p_star == (1.0 + cost_atr)/3.0 and atr_signal == stored atr: PASS")
    lines.append("- All timestamps within 2026-12-01..2026-12-31: PASS")
    lines.append("- Per-symbol readback row counts reconcile with built rows and total: PASS")
    lines.append(f"- Build elapsed seconds: {summary['elapsed_s']:.2f}")
    lines.append("")
    DATASET_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATASET_MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[manifest] wrote {DATASET_MANIFEST_PATH}", flush=True)


def schema_for_manifest() -> list[tuple[str, str]]:
    out = []
    for name in bd.OUTPUT_COLUMNS:
        if name == "symbol" or name == "split":
            dtype = "string"
        elif name == "timestamp":
            dtype = "timestamp[ns, tz=UTC]"
        elif name in ("label", "exit_reason", "exit_bar"):
            dtype = "int8"
        elif name in bd.FLOAT64_COLUMNS:
            dtype = "float64"
        else:
            dtype = "float32"
        out.append((name, dtype))
    return out


# ================================================================ evaluation
def load_frozen_model() -> tuple[dict, dict, list[str]]:
    if not MODEL_PATH.is_file() or not CONFIG_PATH.is_file():
        raise FileNotFoundError(f"frozen E15 model/config missing: {MODEL_PATH} / {CONFIG_PATH}")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload = joblib.load(MODEL_PATH)
    booster = payload["model"]
    if payload.get("kind") != "lgbm" or config.get("model_kind") != "lgbm":
        raise ValueError("frozen E15 model is not LightGBM")
    cfg_features = [str(c) for c in config["feature_columns"]]
    pay_features = [str(c) for c in payload["feature_columns"]]
    if cfg_features != list(bd.FEATURE_COLUMNS):
        raise ValueError("config feature_columns differ from E15 FEATURE_COLUMNS order")
    if pay_features != cfg_features:
        raise ValueError("payload feature_columns differ from config feature_columns")
    if len(cfg_features) != 45:
        raise ValueError(f"expected 45 features, got {len(cfg_features)}")
    if booster.num_feature() != 45:
        raise ValueError(f"booster num_feature {booster.num_feature()} != 45")
    names = booster.feature_name()
    if list(names) != cfg_features:
        raise ValueError(f"booster.feature_name() differs from config feature_columns: {names}")
    feature_hash = hashlib.sha256("\n".join(cfg_features).encode("utf-8")).hexdigest()
    if feature_hash != config.get("feature_hash"):
        raise ValueError("feature hash mismatch vs config")
    if payload.get("best_iteration") != config.get("best_iteration"):
        raise ValueError("best_iteration mismatch between payload and config")
    if payload.get("uses_symbol_categorical") or config.get("uses_symbol_categorical"):
        raise ValueError("selected E15 model should not use symbol categorical")
    return config, payload, cfg_features


def verify_evaluation_path_against_e15(config: dict, booster) -> dict:
    """Score the stored E15 holdout with this exact path; must reproduce E15's published metrics."""
    t0 = time.perf_counter()
    ho = et.load_split("holdout")
    Xho = ho.X[:, :45]
    proba = booster.predict(Xho, num_iteration=int(config["best_iteration"]))
    rm = et.row_metrics(proba, ho.y)
    p_tp = proba[:, TP_CLASS].astype(np.float32)
    del proba
    book = et.build_book(ho)
    bm = et.run_book(ho, book, p_tp=p_tp)
    exp_row = config["holdout_row_metrics"]
    exp_book = config["holdout_book_metrics"]
    for key in ("log_loss", "ece15", "brier_tp"):
        if not np.isclose(rm[key], exp_row[key], rtol=0.0, atol=1e-9):
            raise ValueError(f"E15 holdout row metric {key} mismatch: {rm[key]} vs {exp_row[key]}")
    for key in ("trades", "days_with_trades"):
        if int(bm[key]) != int(exp_book[key]):
            raise ValueError(f"E15 holdout book {key} mismatch: {bm[key]} vs {exp_book[key]}")
    for key in ("win_rate", "mean_net_r", "profit_factor", "lb95"):
        if not np.isclose(bm[key], exp_book[key], rtol=0.0, atol=1e-9):
            raise ValueError(f"E15 holdout book {key} mismatch: {bm[key]} vs {exp_book[key]}")
    out = {
        "holdout_rows": int(ho.n),
        "log_loss": float(rm["log_loss"]),
        "ece15": float(rm["ece15"]),
        "brier_tp": float(rm["brier_tp"]),
        "trades": int(bm["trades"]),
        "win_rate": float(bm["win_rate"]),
        "mean_net_r": float(bm["mean_net_r"]),
        "profit_factor": float(bm["profit_factor"]),
        "lb95": float(bm["lb95"]),
        "matches_e15_published": True,
        "elapsed_s": time.perf_counter() - t0,
    }
    print(f"[repro E15 holdout] rows={out['holdout_rows']:,} trades={out['trades']} "
          f"mean={out['mean_net_r']:.6f} matches_published=True t={out['elapsed_s']:.1f}s", flush=True)
    del ho, Xho, book
    return out


def stage_evaluate(build_summary: dict | None) -> dict:
    started = time.perf_counter()
    config, payload, feature_cols = load_frozen_model()
    booster = payload["model"]
    best_iter = int(config["best_iteration"])
    if int(booster.best_iteration or 0) != best_iter:
        raise ValueError(f"booster.best_iteration {booster.best_iteration} != config {best_iter}")
    print(f"[model] frozen E15 selected={config['selected_model']} kind={config['model_kind']} "
          f"features={len(feature_cols)} best_iter={best_iter} feature_order_verified=True", flush=True)
    e15_repro = verify_evaluation_path_against_e15(config, booster)

    if not DATASET_PATH.is_file():
        raise FileNotFoundError("build stage parquet missing; run build first")
    cols = ["symbol", "timestamp", "label", "r_net", "p_star", "exit_bar", *feature_cols]
    tbl = pq.read_table(DATASET_PATH, columns=cols)
    n = tbl.num_rows
    X = np.empty((n, len(feature_cols)), dtype=np.float32)
    for j, name in enumerate(feature_cols):
        X[:, j] = tbl.column(name).to_numpy(zero_copy_only=False).astype(np.float32, copy=False)
    # The exact saved feature order is used for scoring; direction_sign is the last saved feature.
    if feature_cols[-1] != "direction_sign":
        raise ValueError("frozen feature order does not end with direction_sign")
    label = tbl.column("label").to_numpy(zero_copy_only=False).astype(np.int8)
    r_net = tbl.column("r_net").to_numpy(zero_copy_only=False).astype(np.float32)
    p_star = tbl.column("p_star").to_numpy(zero_copy_only=False).astype(np.float32)
    exit_bar = tbl.column("exit_bar").to_numpy(zero_copy_only=False).astype(np.int8)
    ts_ns = tbl.column("timestamp").to_numpy(zero_copy_only=False).astype("datetime64[ns]").view("int64")
    sym_raw = tbl.column("symbol").to_pandas()
    sym_codes = np.array([et.SYMBOL_INDEX[str(s)] for s in sym_raw], dtype=np.int8)
    del tbl, sym_raw

    proba = booster.predict(X, num_iteration=best_iter)
    if proba.shape != (n, 3):
        raise ValueError(f"unexpected prediction shape {proba.shape}")
    if not np.isfinite(proba).all():
        raise ValueError("non-finite predicted probabilities")
    p_tp_f32 = proba[:, TP_CLASS].astype(np.float32)
    y = (label.astype(np.int16) + 1).astype(np.int8)
    rm = et.row_metrics(proba, y, detailed=True)

    data = type("E15bData", (), {})()
    data.name = SPLIT_NAME
    data.X = X
    data.y = y
    data.symbol = sym_codes
    data.timestamp = ts_ns
    data.r_net = r_net
    data.p_star = p_star
    data.exit_bar = exit_bar
    data.n = n
    data.label_counts = {int(k): int((label == k).sum()) for k in (-1, 0, 1)}
    data.mean_r_net = float(r_net.astype(np.float64).mean())

    book = et.build_book(data)
    bm = et.run_book(data, book, p_tp=p_tp_f32, take_all=False)
    seq_takeall = et.run_book(data, book, p_tp=None, take_all=True)
    day_min = int(ts_ns.min() // DAY_NS)
    day_max = int(ts_ns.max() // DAY_NS)
    row_takeall = et.summarize_trades(r_net.astype(np.float64), ts_ns // DAY_NS, day_min, day_max)

    gates = {
        "net_expectancy_gt_0": bool(bm["mean_net_r"] is not None and bm["mean_net_r"] > 0),
        "boot_lb95_gt_0": bool(bm["lb95"] is not None and bm["lb95"] > 0),
        "profit_factor_ge_1_10": bool(et.pf_pass(bm["profit_factor"])),
        "trades_ge_300": bool(bm["trades"] >= 300),
        "ece_lt_0_02": bool(rm["ece15"] < 0.02),
    }
    gate_results = {
        "criterion": "net expectancy > 0 with 95% day-block LB > 0 AND PF >= 1.10 AND trades >= 300 AND ECE15 < 0.02 on the single fresh-vintage look (dec-2026)",
        **gates,
    }
    if bm["trades"] < 300:
        verdict = "INCONCLUSIVE" if (bm["mean_net_r"] is not None and bm["mean_net_r"] > 0) else "REJECT"
    elif all(gates.values()):
        verdict = "PASS"
    else:
        verdict = "REJECT"
    gate_results["all_pass"] = bool(verdict == "PASS")
    if verdict == "PASS":
        failure_reason = "none — all fresh-vintage gates passed"
    elif verdict == "INCONCLUSIVE":
        failed = [k for k, v in gates.items() if not v]
        failure_reason = (f"INCONCLUSIVE: trades={bm['trades']} < 300 (positive sign, mean_net_r="
                          f"{fmt_num(bm['mean_net_r'])}); failed gates {', '.join(failed)}")
    else:
        failed = [k for k, v in gates.items() if not v]
        failure_reason = (f"REJECT: failed gates {', '.join(failed)}; dec-2026 trades={bm['trades']}, "
                          f"mean_net_r={fmt_num(bm['mean_net_r'])}, lb95={fmt_num(bm['lb95'])}, "
                          f"PF={fmt_num(bm['profit_factor'], 4)}, ECE15={fmt_num(rm['ece15'])}")
    print(f"[eval] trades={bm['trades']} win={bm['win_rate']:.4f} mean={bm['mean_net_r']:.6f} "
          f"pf={bm['profit_factor']} lb95={bm['lb95']} ll={rm['log_loss']:.6f} ece={rm['ece15']:.6f} "
          f"verdict={verdict}", flush=True)

    result = {
        "config": config,
        "feature_cols": feature_cols,
        "best_iter": best_iter,
        "row_metrics": rm,
        "book_metrics": bm,
        "take_all_sequential": seq_takeall,
        "take_all_rows": row_takeall,
        "gates": gates,
        "gate_results": gate_results,
        "verdict": verdict,
        "failure_reason": failure_reason,
        "e15_repro": e15_repro,
        "n_rows": int(n),
        "label_counts": data.label_counts,
        "mean_r_net": data.mean_r_net,
        "p_tp": p_tp_f32,
        "elapsed_s": time.perf_counter() - started,
    }
    return result


# ================================================================ result md + ledger
def write_result_md(eval_res: dict, build_summary: dict | None) -> None:
    date_str = utcnow().strftime("%Y-%m-%d")
    cfg = eval_res["config"]
    rm = eval_res["row_metrics"]
    bm = eval_res["book_metrics"]
    ta_seq = eval_res["take_all_sequential"]
    ta_all = eval_res["take_all_rows"]
    gates = eval_res["gates"]
    gate_results = eval_res["gate_results"]
    verdict = eval_res["verdict"]
    dataset_sha = build_summary["sha256"] if build_summary else sha256_file(DATASET_PATH)
    if build_summary:
        sev = build_summary["severity"]
        dm = build_summary["download_manifest"]
        verify = build_summary["verify_results"]
    else:
        sev = None
        dm = json.loads(SEALED_DOWNLOAD_MANIFEST.read_text(encoding="utf-8"))
        verify = []

    lines: list[str] = []
    lines.append("# E15b — Confirmation look at the frozen E15 model on a fresh December 2026 5m vintage")
    lines.append("")
    lines.append(f"**Date:** {date_str} · **Status:** DONE · **Family:** 5m-pooled-gbdt-1-confirm")
    lines.append("**Question:** Does the frozen E15 selected model (pooled LightGBM D: 45 features, 91 trees, no "
                 "symbol categorical, trained on dev and selected on reuse) keep a net-positive fee-aware economic "
                 "cell on a fresh, previously unseen December 2026 daily 5m vintage?")
    lines.append("")
    lines.append("## Dataset / split / feature banner")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append("| Dataset | E15b December 2026 chunk, `research_lab/artifacts/e15b_dec_dataset.parquet`, "
                 f"sha256 `{dataset_sha}`, **{eval_res['n_rows']:,} rows** |")
    lines.append(f"| Date range | 2026-12-01 → 2026-12-26 (latest Binance daily zip available; 2026-12-27 probed 404) |")
    lines.append("| Symbols | 19: 7 majors (" + ", ".join(bd.MAJOR_SYMBOLS) + ") + 12 alts (" + ", ".join(bd.ALT_SYMBOLS) + ") |")
    lines.append(f"| Download | {dm['total_csv_files']} validated daily 5m CSVs (19 symbols × 26 days, 288 bars each) under "
                 "`data/incoming_2026-12/5m_daily_dec/{SYMBOL}/`; 12 columns, exact 5m day coverage, OHLC sane — all PASS |")
    lines.append("| Feature set | 45 features in the frozen saved order: 32 deduped repo + 5 closed-candle 1h MTF + "
                 "4 vol-regime + 4 barrier/request fields; sha256 of newline-joined names "
                 f"`{cfg['feature_hash']}` — exact match verified |")
    lines.append("| Label spec | `fee_aware_labels.labelled_bars` tp_atr=2.0, sl_atr=1.0, horizon=48, atr_window=14, "
                 "cost_bps=14.0, delta=0.0; next-bar-open entry, adverse-first ties, timeout marked to market; "
                 "3-class +1 TP-first / -1 SL-first / 0 timeout; `p_star = (1.0 + cost_atr)/3.0` |")
    if sev is not None:
        lines.append(f"| Label distribution | +1 {sev['label_1']:,} ({fmt_pct(sev['rate_1'])}), -1 {sev['label_m1']:,} "
                     f"({fmt_pct(sev['rate_m1'])}), 0 {sev['label_0']:,} ({fmt_pct(sev['rate_0'])}); pooled mean r_net "
                     f"{fmt_num(sev['mean_r_net'])} |")
    lines.append("| Model | Frozen E15 selected model **D**: pooled LightGBM, 45 features, 91 trees, no symbol categorical "
                 "(read-only; never retrained or modified) |")
    lines.append("| Split scheme | Frozen model, fresh vintage |")
    lines.append(f"| Holdout | `dec-2026` (single look, holdout_looks_used=1); rows 2026-12-01..2026-12-26 |")
    lines.append("| Decision rule | Trade a candidate row when `p_TP(side) >= row p_star` (pre-registered, unchanged); "
                 "sequential non-overlapping per-symbol book |")
    lines.append("")
    lines.append("## Feature-order verification")
    lines.append("")
    lines.append("- Config `feature_columns` (45) == payload `feature_columns` == `e15_build_dataset.FEATURE_COLUMNS`: PASS")
    lines.append("- LightGBM `booster.feature_name()` == the saved 45-name order: PASS")
    lines.append("- `num_feature` == 45, `best_iteration` == 91, `uses_symbol_categorical` == false, feature hash matches: PASS")
    if verify:
        lines.append("- Rebuild vs stored E15 parquet on November week, both sides: " + "; ".join(
            f"{v['symbol']} {v['rows_compared']:,} rows max feature diff {v['max_feature_abs_diff']:.1e} exact={v['match_exact']}"
            for v in verify) + " — pipeline identical")
    lines.append("")
    lines.append("## Single-look result — December 2026 fresh vintage")
    lines.append("")
    lines.append("Economic rows are the pre-registered sequential non-overlapping book per symbol (one virtual position "
                 "per symbol at a time; its rows are skipped until `exit_bar` bars have passed; same-timestamp long/short "
                 "ties choose the higher p_TP). Log loss / ECE15 / Brier are over all December rows for the row-level "
                 "probability model (`p_TP` vs `label==1`).")
    lines.append("")
    lines.append("| Row | Trades | Win rate | Mean net R | PF | 95% day-block LB | Log loss | ECE15 | Brier(p_TP) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    lines.append(f"| Selected model D (frozen) — economic book | {bm['trades']:,} | {fmt_pct(bm['win_rate'])} | "
                 f"{fmt_num(bm['mean_net_r'])} | {fmt_num(bm['profit_factor'], 4)} | {fmt_num(bm['lb95'])} | "
                 f"{rm['log_loss']:.6f} | {rm['ece15']:.6f} | {rm['brier_tp']:.6f} |")
    lines.append(f"| Take-all — sequential book (long-first) | {ta_seq['trades']:,} | {fmt_pct(ta_seq['win_rate'])} | "
                 f"{fmt_num(ta_seq['mean_net_r'])} | {fmt_num(ta_seq['profit_factor'], 4)} | {fmt_num(ta_seq['lb95'])} | "
                 "n/a | n/a | n/a |")
    lines.append(f"| Take-all — all candidate rows (reference only, non-sequential) | {ta_all['trades']:,} | "
                 f"{fmt_pct(ta_all['win_rate'])} | {fmt_num(ta_all['mean_net_r'])} | "
                 f"{fmt_num(ta_all['profit_factor'], 4)} | {fmt_num(ta_all['lb95'])} | n/a | n/a | n/a |")
    lines.append("")
    lines.append("## Gate components — frozen E15 model on December 2026")
    lines.append("")
    lines.append("| Gate | Value | Threshold | Pass |")
    lines.append("|---|---:|---|---|")
    lines.append(f"| Net expectancy (mean net R) | {fmt_num(bm['mean_net_r'])} | > 0 | "
                 f"{'PASS' if gates['net_expectancy_gt_0'] else 'FAIL'} |")
    lines.append(f"| 95% day-block bootstrap lower bound | {fmt_num(bm['lb95'])} | > 0 | "
                 f"{'PASS' if gates['boot_lb95_gt_0'] else 'FAIL'} |")
    lines.append(f"| Profit factor | {fmt_num(bm['profit_factor'], 4)} | >= 1.10 | "
                 f"{'PASS' if gates['profit_factor_ge_1_10'] else 'FAIL'} |")
    lines.append(f"| Sequential trades | {bm['trades']:,} | >= 300 | "
                 f"{'PASS' if gates['trades_ge_300'] else 'FAIL'} |")
    lines.append(f"| ECE (p_TP vs label==1, 15 equal-width bins) | {rm['ece15']:.6f} | < 0.02 | "
                 f"{'PASS' if gates['ece_lt_0_02'] else 'FAIL'} |")
    lines.append("")
    lines.append(f"Failure reason / gate note: {eval_res['failure_reason']}")
    lines.append("")
    lines.append("## Calibration decile table — p_TP vs label==1 (all December rows)")
    lines.append("")
    lines.append("| Decile (equal-frequency by p_TP) | N | Mean p_TP | Observed TP rate | Gap (mean p - observed) |")
    lines.append("|---:|---:|---:|---:|---:|")
    for row in rm["deciles"]:
        lines.append(f"| {row['decile']} | {row['n']:,} | {fmt_num(row['mean_p'])} | {fmt_num(row['obs_rate'])} | "
                     f"{fmt_num(row['gap'])} |")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append(f"- Rows: {eval_res['n_rows']:,} (labels +1 {eval_res['label_counts'][1]:,}, "
                 f"-1 {eval_res['label_counts'][-1]:,}, 0 {eval_res['label_counts'][0]:,}; pooled mean r_net "
                 f"{fmt_num(eval_res['mean_r_net'])}).")
    lines.append(f"- Day-block bootstrap: 2,000 resamples (seed {SEED}) over all UTC calendar days in the vintage; "
                 "2.5th percentile of trade-weighted mean net R.")
    lines.append("- Features were recomputed from the full history through 2026-11 plus December daily bars; labels use "
                 "the same fee-aware contract. Rows with unresolved labels (last 48 bars per symbol) are excluded.")
    lines.append("- The E15 model, its config and the E15 dataset were read-only; no retraining, no threshold change, "
                 "no symbol selection, one look at dec-2026.")
    repro = eval_res.get("e15_repro")
    if repro:
        lines.append(f"- Evaluation-path sanity: re-scoring the stored E15 holdout (2026-09-01..2026-11-30, "
                     f"{repro['holdout_rows']:,} rows) with this exact code path reproduces E15's published metrics "
                     f"exactly — log loss {repro['log_loss']:.6f}, ECE15 {repro['ece15']:.6f}, Brier {repro['brier_tp']:.6f}, "
                     f"{repro['trades']:,} trades, win {fmt_pct(repro['win_rate'])}, mean net R {fmt_num(repro['mean_net_r'])}, "
                     f"PF {fmt_num(repro['profit_factor'], 4)}, 95% LB {fmt_num(repro['lb95'])}.")
    lines.append("- Full dataset detail: `docs/model/e15b_december_dataset_manifest.md`.")
    lines.append("")
    lines.append(f"Verdict: {verdict}")
    RESULT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[write] {RESULT_PATH}", flush=True)


def update_ledger(eval_res: dict, build_summary: dict | None) -> None:
    date_str = utcnow().strftime("%Y-%m-%d")
    cfg = eval_res["config"]
    rm = eval_res["row_metrics"]
    bm = eval_res["book_metrics"]
    rm_public = {k: v for k, v in rm.items() if k not in ("deciles", "ece15_bins")}
    dataset_sha = build_summary["sha256"] if build_summary else sha256_file(DATASET_PATH)
    dm = json.loads(SEALED_DOWNLOAD_MANIFEST.read_text(encoding="utf-8"))
    days_by_symbol = {s: dm["per_symbol"][s]["days_available"] for s in ALL_SYMBOLS}
    metrics = {
        "n_rows": eval_res["n_rows"],
        "date_range": ["2026-12-01", "2026-12-26"],
        "data_vintage_detail": (
            f"19 symbols, 2026-12-01..2026-12-26, {dm['total_csv_files']} validated Binance USD-M daily "
            f"5m CSVs ({dm['total_rows']:,} bars); rebuilt E15b December chunk {eval_res['n_rows']:,} rows, "
            f"sha256 {dataset_sha}"
        ),
        "download_days_per_symbol": days_by_symbol,
        "download_total_files": dm["total_csv_files"],
        "label_counts": {str(k): v for k, v in eval_res["label_counts"].items()},
        "mean_r_net_all_rows": eval_res["mean_r_net"],
        "row": rm_public,
        "book_selected": bm,
        "take_all_sequential": eval_res["take_all_sequential"],
        "take_all_all_rows": eval_res["take_all_rows"],
        "feature_order_verified": True,
        "feature_count": len(eval_res["feature_cols"]),
        "model_best_iteration": eval_res["best_iter"],
        "dataset_sha256": dataset_sha,
        "e15_holdout_repro": eval_res.get("e15_repro"),
    }
    if build_summary:
        metrics["verify_vs_e15"] = [
            {"symbol": v["symbol"], "rows_compared": v["rows_compared"],
             "max_feature_abs_diff": v["max_feature_abs_diff"], "match_exact": v["match_exact"]}
            for v in build_summary["verify_results"]
        ]
    entry = {
        "experiment_id": "E15b",
        "date": date_str,
        "family_id": "5m-pooled-gbdt-1-confirm",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": ("The frozen E15 selected model D (pooled LightGBM on 45 features, 91 trees, no symbol "
                       "categorical, fit on dev and selected on reuse) retains a net-positive fee-aware economic cell "
                       "on a fresh unseen December 2026 daily 5m vintage under the pre-registered p_TP >= p_star "
                       "decision rule and sequential non-overlapping per-symbol book."),
        "data_vintage": "dec-2026 daily 5m",
        "feature_hash": cfg.get("feature_hash"),
        "label_spec": et.LABEL_SPEC,
        "cost_tier": "14 bps round-trip (fee+slippage)",
        "split_scheme": "frozen model, fresh vintage",
        "holdout_id": "dec-2026",
        "holdout_looks_used": 1,
        "metrics": to_jsonable(metrics),
        "gate_results": to_jsonable(eval_res["gate_results"]),
        "verdict": eval_res["verdict"],
        "failure_reason": eval_res["failure_reason"],
        "artifacts": [
            "research_lab/experiments/E15b_RESULT.md",
            "research_lab/experiments/e15b_december_vintage.py",
            "research_lab/artifacts/e15b_dec_dataset.parquet",
            "docs/model/e15b_december_dataset_manifest.md",
        ],
    }

    # LEDGER.json: replace an existing E15b entry or append, preserving all other entries.
    ledger_text = LEDGER_JSON_PATH.read_text(encoding="utf-8")
    ledger = json.loads(ledger_text)
    replaced = False
    for i, item in enumerate(ledger):
        if isinstance(item, dict) and str(item.get("experiment_id", "")).upper() == LEDGER_EXPERIMENT_ID.upper():
            ledger[i] = entry
            replaced = True
            break
    if not replaced:
        ledger.append(entry)
    LEDGER_JSON_PATH.write_text(json.dumps(ledger, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    # LEDGER.jsonl: replace the E15b line if present, else append.
    jsonl_lines = LEDGER_JSONL_PATH.read_text(encoding="utf-8").splitlines()
    out_lines = []
    found = False
    for line in jsonl_lines:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except Exception:
            out_lines.append(line)
            continue
        if isinstance(item, dict) and str(item.get("experiment_id", "")).upper() == LEDGER_EXPERIMENT_ID.upper():
            if not found:
                out_lines.append(json.dumps(entry, ensure_ascii=True))
                found = True
            continue
        out_lines.append(line)
    if not found:
        out_lines.append(json.dumps(entry, ensure_ascii=True))
    LEDGER_JSONL_PATH.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"[ledger] {'updated' if replaced else 'appended'} {LEDGER_EXPERIMENT_ID} in LEDGER.json and LEDGER.jsonl",
          flush=True)


# ================================================================ main
def main() -> int:
    parser = argparse.ArgumentParser(description="E15b — December 2026 confirmation of the frozen E15 model")
    parser.add_argument("--stage", choices=("all", "download", "build", "eval"), default="all")
    args = parser.parse_args()
    t0 = time.perf_counter()

    if args.stage == "download":
        stage_download()
        print(f"[done download] {time.perf_counter() - t0:.1f}s", flush=True)
        return 0

    download_manifest = stage_download() if args.stage == "all" else json.loads(
        SEALED_DOWNLOAD_MANIFEST.read_text(encoding="utf-8"))
    if args.stage == "download":
        return 0

    build_summary = stage_build() if args.stage in ("all", "build") else None
    if args.stage == "build":
        print(f"[done build] {time.perf_counter() - t0:.1f}s", flush=True)
        return 0

    eval_res = stage_evaluate(build_summary)
    write_result_md(eval_res, build_summary)
    update_ledger(eval_res, build_summary)
    print(f"[done] total {time.perf_counter() - t0:.1f}s verdict={eval_res['verdict']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
