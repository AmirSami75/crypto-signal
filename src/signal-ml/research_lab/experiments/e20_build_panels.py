#!/usr/bin/env python3
"""E20 per-timeframe feature + fee-aware label panel builder.

Builds dense per-symbol panels for 12 timeframes from the E20 kline tree
(/var/cs/data/e20/klines/<TF>/<SYM>.parquet):

* direct:  1d, 1h, 5m, 1m
* derived: 12h, 8h, 6h, 4h, 2h  <- 1h   (resample);
           30m, 15m              <- 5m;
           3m                    <- 1m.
  Resample rule: UTC DatetimeIndex, ``resample(freq, label='left',
  closed='left', origin='epoch')`` with open=first, high=max, low=min,
  close=last, volume=sum; empty buckets are dropped, NO completeness filter is
  applied (partial buckets are kept as-is).

Features (F=36) per bar, in exact order:
  crypto_signal.features.build_features(frame, atr_window=14) -> 38 columns;
  drop the six momentum_* exact duplicates (= REPO32_COLUMNS from E15);
  append E15's four vol-regime columns (vol_ratio_24_288, atr_pct_rank_720,
  semivar_skew_24, volnorm_ret_24) at the SAME literal bar counts (24/288/720)
  for every timeframe.

Sanitisation: +-inf -> NaN, slice off the leading rows until all 36 features are
finite per symbol, drop any remaining interior rows that are still non-finite
(flat zero-volume bars with zero rolling std/range), then clip to [-65000,
65000] before the float16 cast (clip count recorded).  Symbols whose entire
history is inside the warm-up yield a valid zero-row panel (N=0) rather than
being silently dropped.

Labels: fee_aware_labels.labelled_bars(frame[['open','high','low','close',
'volume']], tp_atr=2.0, sl_atr=1.0, horizon=H(tf), atr_window=14,
cost_bps=14.0, delta=0.0, side='both'), aligned on the trimmed bar index.
label values 1 TP, -1 SL, 0 timeout, -2 unresolved; exit_bar is the absolute
bar index of the exit inside this symbol's trimmed array (-1 unresolved).

Outputs:
  <out-root>/<TF>/<SYM>.npz  with ts int64[N], X float16[N,36],
      close/atr/cost_atr float32[N], label_long/label_short int8[N],
      r_gross_long/short float32[N], r_net_long/short float32[N],
      exit_bar_long/short int32[N].
  <out-root>/feature_columns.json
  <out-root>/summary.json   (incremental build stats)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
_SIGNAL_ML = SCRIPT_DIR.parents[1]
for candidate in (
    SCRIPT_DIR,
    _SIGNAL_ML / "src",
    Path("/var/cs/code"),
    Path("/var/cs/code/experiments"),
):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from crypto_signal.features import build_features  # noqa: E402
import e15_build_dataset as bd  # noqa: E402
import fee_aware_labels  # noqa: E402

ATR_WINDOW = 14
TP_ATR = 2.0
SL_ATR = 1.0
COST_BPS = 14.0
DELTA = 0.0
CLIP_LIMIT = 65000.0

#: Repo's 42-column bundle order minus the 4 barrier params; build_features
#: returns these 38 in this exact order.
BARRIER_PARAM_COLUMNS = ("take_profit_atr", "stop_loss_atr", "risk_reward_ratio", "direction_sign")
EXPECTED_38: tuple[str, ...] = tuple(c for c in bd.BUNDLE_42 if c not in BARRIER_PARAM_COLUMNS)
FEATURE_COLUMNS: tuple[str, ...] = (*bd.REPO32_COLUMNS, *bd.VOL_REGIME_COLUMNS)
assert len(bd.REPO32_COLUMNS) == 32 and len(bd.VOL_REGIME_COLUMNS) == 4
assert len(FEATURE_COLUMNS) == 36

#: tf -> (source tf folder, resample rule or None)
TF_SOURCE: dict[str, tuple[str, str | None]] = {
    "1d": ("1d", None),
    "12h": ("1h", "12h"),
    "8h": ("1h", "8h"),
    "6h": ("1h", "6h"),
    "4h": ("1h", "4h"),
    "2h": ("1h", "2h"),
    "1h": ("1h", None),
    "30m": ("5m", "30min"),
    "15m": ("5m", "15min"),
    "5m": ("5m", None),
    "3m": ("1m", "3min"),
    "1m": ("1m", None),
}

ORDER: tuple[str, ...] = (
    "1d", "12h", "8h", "6h", "4h", "2h", "1h", "30m", "15m", "5m", "3m", "1m",
)

HORIZON_BY_TF: dict[str, int] = {
    "1m": 1440,
    "3m": 480,
    "5m": 288,
    "15m": 96,
    "30m": 48,
    "1h": 24,
    "2h": 24,
    "4h": 12,
    "6h": 8,
    "8h": 6,
    "12h": 4,
    "1d": 2,
}

SPLIT_CUT_REUSE = pd.Timestamp("2025-07-01T00:00:00Z")
SPLIT_CUT_HOLDOUT = pd.Timestamp("2026-03-01T00:00:00Z")


def _epoch_ms(ts: pd.Timestamp) -> int:
    delta = pd.Timestamp(ts).tz_convert("UTC") - pd.Timestamp("1970-01-01", tz="UTC")
    return int(delta // pd.Timedelta(milliseconds=1))


def build_feature_columns_doc() -> dict:
    return {
        "features": list(FEATURE_COLUMNS),
        "feature_count": len(FEATURE_COLUMNS),
        "horizon_by_tf": {tf: HORIZON_BY_TF[tf] for tf in ORDER},
        "split": {
            "cuts_utc": {
                "reuse_start": SPLIT_CUT_REUSE.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "holdout_start": SPLIT_CUT_HOLDOUT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            "cuts_epoch_ms": {
                "reuse_start": _epoch_ms(SPLIT_CUT_REUSE),
                "holdout_start": _epoch_ms(SPLIT_CUT_HOLDOUT),
            },
            "definition": {
                "dev": "ts < reuse_start",
                "reuse": "reuse_start <= ts < holdout_start",
                "holdout": "ts >= holdout_start",
            },
            "ts_units": "open_time epoch milliseconds (UTC)",
        },
        "label_spec": {
            "function": "fee_aware_labels.labelled_bars",
            "tp_atr": TP_ATR,
            "sl_atr": SL_ATR,
            "atr_window": ATR_WINDOW,
            "cost_bps": COST_BPS,
            "delta": DELTA,
            "side": "both",
            "entry": "open of bar t+1; first-touch scan over t+1..t+horizon",
            "tie_rule": "adverse (stop-loss) barrier wins a same-bar tie for both sides",
            "timeout": "exit at close of bar t+horizon",
            "label_values": {
                "1": "take-profit first",
                "-1": "stop-loss first",
                "0": "timeout",
                "-2": "unresolved (last horizon bars, no complete forward window)",
            },
            "exit_bar": "absolute bar index of exit within this symbol's saved panel array; -1 unresolved",
            "r_gross": "direction * (exit_price - entry_price) / atr",
            "r_net": "r_gross - cost_atr; NaN unresolved",
            "cost_atr": "(cost_bps/10000) * entry_price / atr",
        },
        "panel_arrays": {
            "ts": "int64[N] open_time ms UTC",
            "X": "float16[N,36] features in `features` order, clipped to [-65000,65000]",
            "close": "float32[N]",
            "atr": "float32[N] signal-bar Wilder ATR(14) in price units",
            "cost_atr": "float32[N]",
            "label_long": "int8[N]",
            "label_short": "int8[N]",
            "r_gross_long": "float32[N]",
            "r_gross_short": "float32[N]",
            "r_net_long": "float32[N]",
            "r_net_short": "float32[N]",
            "exit_bar_long": "int32[N] exit bar index in this array; -1 unresolved",
            "exit_bar_short": "int32[N] exit bar index in this array; -1 unresolved",
        },
        "notes": [
            "Features: build_features(atr_window=14), six momentum_* duplicates dropped (= REPO32_COLUMNS, 32 cols), plus E15 vol-regime 4 cols (vol_ratio_24_288, atr_pct_rank_720, semivar_skew_24, volnorm_ret_24) with literal bar counts 24/288/720 at every timeframe (not rescaled per tf).",
            "Direct timeframes 1d/1h/5m/1m use klines directly. Derived timeframes are resampled per symbol: UTC index, resample(freq, label='left', closed='left', origin='epoch'), open=first high=max low=min close=last volume=sum, empty buckets dropped, NO completeness filter (partial buckets kept).",
            "No look-ahead: all features use bars <= t; labels enter at open of t+1 and scan t+1..t+horizon.",
            "Sanitise: +-inf -> NaN; drop leading warm-up rows until all 36 features are finite per symbol; interior rows that are still non-finite (flat zero-volume bars with zero rolling std/range) are also dropped (counted as nonfinite_after_trim in summary.json), with labels/arrays aligned to the saved rows; clip to [-65000, 65000] before float16 cast; clip counts recorded in summary.json.",
            "exit_bar is the index of the exit bar in the saved panel array. Raw-bar exit offsets are mapped through the saved-row index (leading warm-up and interior non-finite rows removed); if the exit bar itself was dropped the next saved bar at or after it is recorded.",
            "Symbols shorter than the 720-bar atr_pct_rank warm-up (mostly new 1d/12h listings) produce a valid zero-row panel file (N=0) so file counts still match the source symbol set.",
            "Verification of completed timeframes reads the label/r_net arrays back from disk; per-tf stats are also in summary.json.",
        ],
    }


def load_source_frame(path: Path, rule: str | None) -> tuple[pd.DataFrame, int]:
    """Load one symbol's parquet, optionally resample it. Returns frame + raw rows."""
    df = pd.read_parquet(path, columns=["open_time", "open", "high", "low", "close", "volume"])
    raw_rows = len(df)
    df = df.sort_values("open_time", kind="stable").reset_index(drop=True)
    ts = pd.to_datetime(df["open_time"].to_numpy(dtype=np.int64), unit="ms", utc=True)
    df["timestamp"] = ts
    if rule is not None:
        indexed = df.set_index("timestamp")[["open", "high", "low", "close", "volume"]]
        resampler = indexed.resample(rule, label="left", closed="left", origin="epoch")
        counts = resampler["close"].count()
        agg = resampler.agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        )
        # Drop empty buckets only — no completeness filter.
        agg = agg.loc[counts > 0].copy()
        ts_idx = pd.DatetimeIndex(agg.index).tz_convert("UTC")
        out = pd.DataFrame(
            {
                "timestamp": ts_idx,
                "open_time": ts_idx.as_unit("ms").asi8.astype(np.int64),
                "open": agg["open"].to_numpy(dtype=np.float64),
                "high": agg["high"].to_numpy(dtype=np.float64),
                "low": agg["low"].to_numpy(dtype=np.float64),
                "close": agg["close"].to_numpy(dtype=np.float64),
                "volume": agg["volume"].to_numpy(dtype=np.float64),
            }
        )
        return out, raw_rows
    out = df[["timestamp", "open_time", "open", "high", "low", "close", "volume"]].copy()
    for col in ("open", "high", "low", "close", "volume"):
        out[col] = out[col].astype(np.float64)
    out["open_time"] = out["open_time"].astype(np.int64)
    return out, raw_rows


def _empty_panel_payload() -> dict[str, np.ndarray]:
    n = 0
    return {
        "ts": np.zeros(n, dtype=np.int64),
        "X": np.zeros((n, len(FEATURE_COLUMNS)), dtype=np.float16),
        "close": np.zeros(n, dtype=np.float32),
        "atr": np.zeros(n, dtype=np.float32),
        "cost_atr": np.zeros(n, dtype=np.float32),
        "label_long": np.zeros(n, dtype=np.int8),
        "label_short": np.zeros(n, dtype=np.int8),
        "r_gross_long": np.zeros(n, dtype=np.float32),
        "r_gross_short": np.zeros(n, dtype=np.float32),
        "r_net_long": np.zeros(n, dtype=np.float32),
        "r_net_short": np.zeros(n, dtype=np.float32),
        "exit_bar_long": np.zeros(n, dtype=np.int32),
        "exit_bar_short": np.zeros(n, dtype=np.int32),
    }


def _save_panel(path: Path, payload: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(tmp, **payload)
    os.replace(tmp, path)


def _side_labels(label_float: np.ndarray) -> np.ndarray:
    out = np.full(label_float.shape[0], -2, dtype=np.int8)
    resolved = np.isfinite(label_float)
    if resolved.any():
        vals = label_float[resolved]
        if not np.all(np.isin(vals, (-1.0, 0.0, 1.0))):
            raise ValueError(f"unexpected label values: {np.unique(vals)}")
        out[resolved] = vals.astype(np.int8)
    return out


def _side_exit_bar(offsets: np.ndarray, orig_idx: np.ndarray) -> np.ndarray:
    """Absolute exit bar index inside the saved panel array (-1 unresolved).

    ``offsets`` are forward offsets in raw bars from the signal bar; the exit
    bar's original position is ``orig_idx + offset``.  Array positions are the
    rows actually saved (after dropping leading warm-up and interior
    non-finite rows); if the exit bar itself was dropped, the next saved bar
    at or after it is recorded (clamped to the last saved bar).
    """
    n = offsets.shape[0]
    out = np.full(n, -1, dtype=np.int32)
    if n == 0:
        return out
    ok = np.isfinite(offsets)
    if ok.any():
        rounded = np.rint(offsets[ok])
        if not np.all(np.equal(rounded, offsets[ok])):
            raise ValueError("non-integer exit_bar offsets")
        exit_orig = orig_idx[ok] + rounded.astype(np.int64)
        pos = np.searchsorted(orig_idx, exit_orig, side="left")
        pos = np.clip(pos, 0, n - 1)
        out[ok] = pos.astype(np.int32)
    return out


def process_symbol(task: tuple[str, str, str, str]) -> dict:
    tf, symbol, klines_root, out_root = task
    started = time.perf_counter()
    source_tf, rule = TF_SOURCE[tf]
    horizon = HORIZON_BY_TF[tf]
    src_path = Path(klines_root) / source_tf / f"{symbol}.parquet"
    out_path = Path(out_root) / tf / f"{symbol}.npz"

    frame, raw_rows = load_source_frame(src_path, rule)
    n_bars = len(frame)

    feats = build_features(frame, atr_window=ATR_WINDOW)
    base_columns = tuple(feats.columns)
    if base_columns != EXPECTED_38:
        raise ValueError(f"{symbol}/{tf}: build_features columns mismatch: {base_columns}")
    base_frame = feats.frame
    atr_full = feats.atr.to_numpy(dtype=np.float64)

    repo32 = base_frame[list(bd.REPO32_COLUMNS)].to_numpy(dtype=np.float64)
    vol = bd.build_vol_regime_features(
        frame["close"].to_numpy(dtype=np.float64),
        base_frame["atr_14_normalized"].to_numpy(dtype=np.float64),
    )
    features = np.column_stack([repo32, vol])  # (n_bars, 36)
    if features.shape[1] != len(FEATURE_COLUMNS):
        raise AssertionError("feature width mismatch")
    features[~np.isfinite(features)] = np.nan

    finite_rows = np.isfinite(features).all(axis=1)
    if not finite_rows.any():
        payload = _empty_panel_payload()
        _save_panel(out_path, payload)
        gc.collect()
        return {
            "symbol": symbol,
            "tf": tf,
            "raw_rows": raw_rows,
            "bars": n_bars,
            "rows": 0,
            "warmup_dropped": n_bars,
            "nonfinite_after_trim": 0,
            "clipped_values": 0,
            "bytes": out_path.stat().st_size,
            "empty_reason": "no_finite_feature_rows_after_warmup",
            "first_ts": None,
            "last_ts": None,
            "n_nan_X": 0,
            "n_nan_cost_atr": 0,
            "label_long_counts": {"tp": 0, "sl": 0, "timeout": 0, "unresolved": 0},
            "label_short_counts": {"tp": 0, "sl": 0, "timeout": 0, "unresolved": 0},
            "resolved_long": 0,
            "resolved_short": 0,
            "r_net_sum_long": 0.0,
            "r_net_sum_short": 0.0,
            "r_net_nan_long": 0,
            "r_net_nan_short": 0,
            "elapsed_s": time.perf_counter() - started,
        }

    trim = int(np.argmax(finite_rows))
    # Leading warm-up rows end at the first all-finite row.  Interior rows can
    # still be non-finite when a symbol has flat, zero-volume bars (zero
    # rolling std / range): those bars carry no signal and are dropped from the
    # panel, with all label arrays aligned to the remaining rows.
    keep = finite_rows[trim:].copy()
    orig_idx = np.arange(trim, n_bars, dtype=np.int64)[keep]
    interior_dropped = int((~keep).sum())

    # Fee-aware triple-barrier labels on the full series, then aligned on trim.
    labelled = fee_aware_labels.labelled_bars(
        frame[["open", "high", "low", "close", "volume"]],
        tp_atr=TP_ATR,
        sl_atr=SL_ATR,
        horizon=horizon,
        atr_window=ATR_WINDOW,
        cost_bps=COST_BPS,
        delta=DELTA,
        side="both",
    )
    long = labelled["long"]
    short = labelled["short"]
    if not np.array_equal(long["atr"], atr_full, equal_nan=True):
        raise ValueError(f"{symbol}/{tf}: label ATR differs from feature ATR")
    if not np.array_equal(short["atr"], atr_full, equal_nan=True):
        raise ValueError(f"{symbol}/{tf}: short-label ATR differs from feature ATR")

    x64 = features[trim:][keep]
    out_of_range = (x64 < -CLIP_LIMIT) | (x64 > CLIP_LIMIT)
    clipped_values = int(out_of_range.sum())
    x16 = np.clip(x64, -CLIP_LIMIT, CLIP_LIMIT).astype(np.float16)
    x16 = np.ascontiguousarray(x16)

    n = x16.shape[0]
    ts = frame["open_time"].to_numpy(dtype=np.int64)[trim:][keep]
    close = frame["close"].to_numpy(dtype=np.float64)[trim:][keep].astype(np.float32)
    atr = atr_full[trim:][keep].astype(np.float32)
    cost_atr = np.asarray(long["cost_atr"], dtype=np.float64)[trim:][keep].astype(np.float32)
    label_long = _side_labels(np.asarray(long["label"], dtype=np.float64)[trim:][keep])
    label_short = _side_labels(np.asarray(short["label"], dtype=np.float64)[trim:][keep])
    r_gross_long = np.asarray(long["r_gross"], dtype=np.float64)[trim:][keep].astype(np.float32)
    r_gross_short = np.asarray(short["r_gross"], dtype=np.float64)[trim:][keep].astype(np.float32)
    r_net_long_f64 = np.asarray(long["r_net"], dtype=np.float64)[trim:][keep]
    r_net_short_f64 = np.asarray(short["r_net"], dtype=np.float64)[trim:][keep]
    r_net_long = r_net_long_f64.astype(np.float32)
    r_net_short = r_net_short_f64.astype(np.float32)
    exit_bar_long = _side_exit_bar(
        np.asarray(long["exit_bar"], dtype=np.float64)[trim:][keep], orig_idx
    )
    exit_bar_short = _side_exit_bar(
        np.asarray(short["exit_bar"], dtype=np.float64)[trim:][keep], orig_idx
    )

    payload = {
        "ts": ts,
        "X": x16,
        "close": close,
        "atr": atr,
        "cost_atr": cost_atr,
        "label_long": label_long,
        "label_short": label_short,
        "r_gross_long": r_gross_long,
        "r_gross_short": r_gross_short,
        "r_net_long": r_net_long,
        "r_net_short": r_net_short,
        "exit_bar_long": exit_bar_long,
        "exit_bar_short": exit_bar_short,
    }
    _save_panel(out_path, payload)

    def _counts(lbl: np.ndarray) -> dict:
        return {
            "tp": int((lbl == 1).sum()),
            "sl": int((lbl == -1).sum()),
            "timeout": int((lbl == 0).sum()),
            "unresolved": int((lbl == -2).sum()),
        }

    res_long = np.isfinite(r_net_long_f64)
    res_short = np.isfinite(r_net_short_f64)
    stats = {
        "symbol": symbol,
        "tf": tf,
        "raw_rows": raw_rows,
        "bars": n_bars,
        "rows": int(n),
        "warmup_dropped": trim,
        "nonfinite_after_trim": interior_dropped,
        "clipped_values": clipped_values,
        "bytes": out_path.stat().st_size,
        "empty_reason": None,
        "first_ts": int(ts[0]),
        "last_ts": int(ts[-1]),
        "n_nan_X": int(np.isnan(x16).sum()),
        "n_nan_cost_atr": int(np.isnan(cost_atr).sum()),
        "label_long_counts": _counts(label_long),
        "label_short_counts": _counts(label_short),
        "resolved_long": int(res_long.sum()),
        "resolved_short": int(res_short.sum()),
        "r_net_sum_long": float(r_net_long_f64[res_long].sum()),
        "r_net_sum_short": float(r_net_short_f64[res_short].sum()),
        "r_net_nan_long": int((~res_long).sum()),
        "r_net_nan_short": int((~res_short).sum()),
        "elapsed_s": time.perf_counter() - started,
    }
    del feats, base_frame, repo32, vol, features, labelled, long, short, payload
    gc.collect()
    return stats


def _log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


def _aggregate_tf(tf: str, symbol_stats: list[dict], elapsed_s: float) -> dict:
    rows = sum(s["rows"] for s in symbol_stats)
    warmup = sum(s["warmup_dropped"] for s in symbol_stats)
    interior_nan = sum(s["nonfinite_after_trim"] for s in symbol_stats)
    clipped = sum(s["clipped_values"] for s in symbol_stats)
    total_bytes = sum(s["bytes"] for s in symbol_stats)
    nonempty = [s for s in symbol_stats if s["rows"] > 0]
    label_long = {k: sum(s["label_long_counts"][k] for s in symbol_stats) for k in ("tp", "sl", "timeout", "unresolved")}
    label_short = {k: sum(s["label_short_counts"][k] for s in symbol_stats) for k in ("tp", "sl", "timeout", "unresolved")}
    resolved_long = sum(s["resolved_long"] for s in symbol_stats)
    resolved_short = sum(s["resolved_short"] for s in symbol_stats)
    sum_long = sum(s["r_net_sum_long"] for s in symbol_stats)
    sum_short = sum(s["r_net_sum_short"] for s in symbol_stats)
    nan_x = sum(s["n_nan_X"] for s in symbol_stats)
    nan_cost = sum(s["n_nan_cost_atr"] for s in symbol_stats)
    nan_rn_l = sum(s["r_net_nan_long"] for s in symbol_stats)
    nan_rn_s = sum(s["r_net_nan_short"] for s in symbol_stats)
    first_ts = min((s["first_ts"] for s in nonempty), default=None)
    last_ts = max((s["last_ts"] for s in nonempty), default=None)
    return {
        "status": "done",
        "timeframe": tf,
        "source_tf": TF_SOURCE[tf][0],
        "resample_rule": TF_SOURCE[tf][1],
        "horizon": HORIZON_BY_TF[tf],
        "symbols": len(symbol_stats),
        "empty_symbols": len(symbol_stats) - len(nonempty),
        "empty_symbol_names": sorted(s["symbol"] for s in symbol_stats if s["rows"] == 0),
        "rows": int(rows),
        "raw_rows": int(sum(s["raw_rows"] for s in symbol_stats)),
        "warmup_dropped": int(warmup),
        "nonfinite_after_trim": int(interior_nan),
        "clipped_values": int(clipped),
        "bytes": int(total_bytes),
        "first_ts": first_ts,
        "last_ts": last_ts,
        "label_long_counts": label_long,
        "label_short_counts": label_short,
        "resolved_long": int(resolved_long),
        "resolved_short": int(resolved_short),
        "mean_r_net_long": (sum_long / resolved_long) if resolved_long else None,
        "mean_r_net_short": (sum_short / resolved_short) if resolved_short else None,
        "nan_counts": {
            "X": int(nan_x),
            "cost_atr": int(nan_cost),
            "r_net_long": int(nan_rn_l),
            "r_net_short": int(nan_rn_s),
        },
        "nan_fractions": {
            "X": (nan_x / (rows * len(FEATURE_COLUMNS))) if rows else 0.0,
            "cost_atr": (nan_cost / rows) if rows else 0.0,
            "r_net_long": (nan_rn_l / rows) if rows else 0.0,
            "r_net_short": (nan_rn_s / rows) if rows else 0.0,
        },
        "elapsed_s": round(elapsed_s, 2),
        "per_symbol": symbol_stats,
    }


def _write_json_atomic(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=False), encoding="utf-8")
    os.replace(tmp, path)


def _load_summary(path: Path) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"tfs": {}}


def main() -> int:
    parser = argparse.ArgumentParser(description="E20 per-timeframe panel builder")
    parser.add_argument("--klines-root", default="/var/cs/data/e20/klines")
    parser.add_argument("--out-root", default="/var/cs/data/e20/panels")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--tfs", default=",".join(ORDER))
    parser.add_argument("--symbols", default="", help="optional comma-separated symbol filter (smoke tests)")
    parser.add_argument("--force", action="store_true", help="rebuild tf even if summary says done")
    args = parser.parse_args()

    klines_root = Path(args.klines_root)
    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)

    meta_path = out_root / "feature_columns.json"
    _write_json_atomic(meta_path, build_feature_columns_doc())
    _log(f"wrote {meta_path}")

    summary_path = out_root / "summary.json"
    summary = _load_summary(summary_path)
    summary.setdefault("order", list(ORDER))
    summary.setdefault("tfs", {})
    summary["feature_count"] = len(FEATURE_COLUMNS)
    summary["workers"] = args.workers
    symbol_filter = [s.strip() for s in args.symbols.split(",") if s.strip()]

    tfs = [t.strip() for t in args.tfs.split(",") if t.strip()]
    for tf in tfs:
        if tf not in TF_SOURCE:
            raise ValueError(f"unknown timeframe {tf}")
        source_tf = TF_SOURCE[tf][0]
        src_dir = klines_root / source_tf
        symbols = sorted(p.stem for p in src_dir.glob("*.parquet"))
        if symbol_filter:
            symbols = [s for s in symbols if s in set(symbol_filter)]
        existing = summary["tfs"].get(tf)
        if (
            not args.force
            and not symbol_filter
            and existing
            and existing.get("status") == "done"
            and (out_root / tf).is_dir()
            and len(list((out_root / tf).glob("*.npz"))) == existing.get("symbols")
        ):
            _log(f"tf={tf} already done ({existing['symbols']} symbols, {existing['rows']:,} rows), skipping")
            continue
        if not symbols:
            raise FileNotFoundError(f"no source symbols for tf={tf} under {src_dir}")
        _log(f"tf={tf} start: {len(symbols)} symbols (source {source_tf}, rule={TF_SOURCE[tf][1]}, horizon={HORIZON_BY_TF[tf]})")

        tasks = [(tf, sym, str(klines_root), str(out_root)) for sym in symbols]
        symbol_stats: list[dict] = []
        started = time.perf_counter()
        done = 0
        with mp.Pool(processes=args.workers) as pool:
            for stats in pool.imap_unordered(process_symbol, tasks, chunksize=1):
                symbol_stats.append(stats)
                done += 1
                if done % 10 == 0 or done == len(tasks):
                    _log(
                        f"tf={tf} progress {done}/{len(tasks)} "
                        f"(last {stats['symbol']}: rows={stats['rows']:,}, "
                        f"elapsed={time.perf_counter() - started:.1f}s)"
                    )
        # Preserve symbol order in summary.
        symbol_stats.sort(key=lambda s: s["symbol"])
        agg = _aggregate_tf(tf, symbol_stats, time.perf_counter() - started)
        summary["tfs"][tf] = agg
        summary["updated_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _write_json_atomic(summary_path, summary)
        _log(
            f"tf={tf} done: symbols={agg['symbols']} empty={agg['empty_symbols']} "
            f"rows={agg['rows']:,} warmup_dropped={agg['warmup_dropped']:,} interior_nan_dropped={agg['nonfinite_after_trim']:,} "
            f"clipped={agg['clipped_values']} bytes={agg['bytes']:,} elapsed={agg['elapsed_s']}s"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
