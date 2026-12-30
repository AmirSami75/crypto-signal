"""Build the E15 pooled 5m modelling dataset (7 majors + 12 traded alts, both sides).

Per symbol, one 5m series is assembled from the repo CSVs (majors: base CSV plus the
2026-09..2026-11 monthly extension files in order; alts: all monthly files in order),
deduplicated and checked for timestamp continuity.  On that series we compute:

* the repo's 38 candle features via ``crypto_signal.features.build_features``
  (atr_window=14), then DROP the six ``momentum_*`` columns, which are exact
  monotone duplicates of ``log_return_*``;
* a v2 feature block, fully causal:
    - closed-candle 1h MTF block (5 cols), joined backward on the hourly bar's
      close time (``close_time <= 5m timestamp``, exact match allowed), using only
      hourly bars built from 12 complete 5m candles;
    - vol-regime block (4 cols), including an exact causal 720-bar rolling
      percentile rank;
* four request/bet barrier columns fixed for this experiment: take_profit_atr=2.0,
  stop_loss_atr=1.0, risk_reward_ratio=2.0 and direction_sign=+1 (long) / -1 (short);
* fee-aware triple-barrier labels from ``fee_aware_labels.labelled_bars`` for both
  sides (tp_atr=2.0, sl_atr=1.0, horizon=48, atr_window=14, cost_bps=14.0,
  delta=0.0), plus ``p_star = (sl_atr + cost_atr) / (tp_atr + sl_atr)``.

Warm-up rows (any NaN/Inf in the modelled features) and rows whose label is NaN
(the final ``horizon`` bars without a complete forward window) are dropped.

Rows are split by timestamp into ``dev`` (< 2026-01-01), ``reuse``
(2026-01-01 .. 2026-09-01, dev-gate only) and ``holdout`` (>= 2026-09-01, fresh
sealed vintage).  The pool is written as two float32-heavy parquet files (majors
and alts) because each is kept well below the ~2 GB budget, plus a markdown
manifest with sha256 checksums and reconciliation/sanity evidence.

Outputs:
  research_lab/artifacts/e15_dataset_majors.parquet
  research_lab/artifacts/e15_dataset_alts.parquet
  docs/model/e15_dataset_manifest.md
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SIGNAL_ML = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
EXPERIMENTS_DIR = Path(__file__).resolve().parent
if str(SIGNAL_ML / "src") not in sys.path:
    sys.path.insert(0, str(SIGNAL_ML / "src"))
if str(EXPERIMENTS_DIR) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_DIR))

from crypto_signal.data import load_ohlcv  # noqa: E402
from crypto_signal.features import build_features  # noqa: E402
from crypto_signal.features.indicators import (  # noqa: E402
    average_true_range,
    relative_strength_index,
)
from crypto_signal.labeling import BARRIER_FEATURE_COLUMNS  # noqa: E402
import fee_aware_labels  # noqa: E402

DATA_DIR = SIGNAL_ML / "data"
EXT_DIR = DATA_DIR / "incoming_2026-12" / "5m_ext"
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
MAJORS_PATH = ARTIFACTS_DIR / "e15_dataset_majors.parquet"
ALTS_PATH = ARTIFACTS_DIR / "e15_dataset_alts.parquet"
MANIFEST_PATH = REPO_ROOT / "docs" / "model" / "e15_dataset_manifest.md"
BUNDLE_METADATA_PATH = SIGNAL_ML / "artifacts" / "models" / "_pooled_5m.metadata.json"

MAJOR_SYMBOLS: tuple[str, ...] = (
    "ADAUSDT",
    "BNBUSDT",
    "BTCUSDT",
    "DOGEUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
)
ALT_SYMBOLS: tuple[str, ...] = (
    "XMRUSDT",
    "BRUSDT",
    "INITUSDT",
    "SKYAIUSDT",
    "HUSDT",
    "SQDUSDT",
    "ICNTUSDT",
    "IDOLUSDT",
    "TAGUSDT",
    "AKEUSDT",
    "BLESSUSDT",
    "HANAUSDT",
)
MAJOR_EXTENSION_MONTHS: tuple[str, ...] = ("2026-09", "2026-10", "2026-11")

INTERVAL = "5m"
BAR_DELTA = pd.Timedelta(INTERVAL)
ATR_WINDOW = 14
DEFAULT_SEED = 20261227

TP_ATR = 2.0
SL_ATR = 1.0
RR = 2.0
HORIZON = 48
COST_BPS = 14.0
DELTA = 0.0

SPLIT_CUT_REUSE = pd.Timestamp("2026-01-01T00:00:00Z")
SPLIT_CUT_HOLDOUT = pd.Timestamp("2026-09-01T00:00:00Z")
SPLITS: tuple[str, ...] = ("dev", "reuse", "holdout")

MOMENTUM_COLUMNS: tuple[str, ...] = (
    "momentum_1",
    "momentum_3",
    "momentum_6",
    "momentum_12",
    "momentum_24",
    "momentum_72",
)

# The 42-column served bundle order (authoritative list from the 5m bundle metadata).
BUNDLE_42: tuple[str, ...] = (
    "log_return_1", "momentum_1", "log_return_3", "momentum_3",
    "log_return_6", "momentum_6", "log_return_12", "momentum_12",
    "log_return_24", "momentum_24", "log_return_72", "momentum_72",
    "volatility_6", "sma_ratio_6", "volatility_24", "sma_ratio_24",
    "volatility_72", "sma_ratio_72", "volatility_168", "sma_ratio_168",
    "ema_ratio_12", "ema_ratio_26", "macd_normalized", "rsi_14",
    "atr_14_normalized", "bollinger_z_20", "stochastic_14",
    "volume_log_change_1", "volume_ratio_24", "volume_ratio_168",
    "candle_body", "high_low_range", "upper_shadow", "lower_shadow",
    "hour_sin", "hour_cos", "weekday_sin", "weekday_cos",
    "take_profit_atr", "stop_loss_atr", "risk_reward_ratio", "direction_sign",
)

REPO_BASE_COLUMNS: tuple[str, ...] = tuple(c for c in BUNDLE_42 if c not in MOMENTUM_COLUMNS)
REPO32_COLUMNS: tuple[str, ...] = tuple(c for c in REPO_BASE_COLUMNS if c not in BARRIER_FEATURE_COLUMNS)

MTF_COLUMNS: tuple[str, ...] = (
    "mtf_1h_ema_ratio",
    "mtf_1h_close_vs_ema20",
    "mtf_1h_atr_norm",
    "mtf_1h_bb_pos",
    "mtf_1h_rsi14",
)
VOL_REGIME_COLUMNS: tuple[str, ...] = (
    "vol_ratio_24_288",
    "atr_pct_rank_720",
    "semivar_skew_24",
    "volnorm_ret_24",
)
BARRIER_PARAM_COLUMNS: tuple[str, ...] = tuple(BARRIER_FEATURE_COLUMNS)
# All modelled feature columns in deterministic order: 32 deduped repo features,
# 5 MTF, 4 vol-regime, 4 barrier/request parameters = 45 columns.
FEATURE_COLUMNS: tuple[str, ...] = (
    *REPO32_COLUMNS,
    *MTF_COLUMNS,
    *VOL_REGIME_COLUMNS,
    *BARRIER_PARAM_COLUMNS,
)
LABEL_COLUMNS: tuple[str, ...] = (
    "label",
    "exit_reason",
    "exit_bar",
    "r_gross",
    "r_net",
    "cost_atr",
    "atr_signal",
    "p_star",
)
OUTPUT_COLUMNS: tuple[str, ...] = (
    "symbol",
    "timestamp",
    "split",
    "open",
    "high",
    "low",
    "close",
    "atr",
    *FEATURE_COLUMNS,
    *LABEL_COLUMNS,
)

FLOAT32_FEATURES: set[str] = set(FEATURE_COLUMNS)
FLOAT64_COLUMNS: set[str] = {"open", "high", "low", "close", "atr"}
INT8_COLUMNS: set[str] = {"label", "exit_reason", "exit_bar"}


def build_schema() -> pa.Schema:
    fields: list[pa.Field] = []
    for name in OUTPUT_COLUMNS:
        if name == "symbol":
            dtype = pa.string()
        elif name == "timestamp":
            dtype = pa.timestamp("ns", tz="UTC")
        elif name == "split":
            dtype = pa.string()
        elif name in FLOAT64_COLUMNS:
            dtype = pa.float64()
        elif name in FLOAT32_FEATURES:
            dtype = pa.float32()
        elif name in INT8_COLUMNS:
            dtype = pa.int8()
        elif name in {"r_gross", "r_net", "cost_atr", "atr_signal", "p_star"}:
            dtype = pa.float32()
        else:  # pragma: no cover - schema guard
            raise ValueError(f"unmapped output column: {name}")
        fields.append(pa.field(name, dtype))
    return pa.schema(fields)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_bundle_feature_order() -> str:
    """Confirm the 42-column order and return the authority description."""
    if BUNDLE_METADATA_PATH.is_file():
        metadata = json.loads(BUNDLE_METADATA_PATH.read_text(encoding="utf-8"))
        cols = metadata.get("feature_columns")
        if not isinstance(cols, list) or tuple(str(c) for c in cols) != BUNDLE_42:
            raise ValueError(
                f"bundle metadata feature_columns disagree with expected 42: {cols}"
            )
        return (
            f"`{BUNDLE_METADATA_PATH.relative_to(REPO_ROOT)}` feature_columns "
            "(confirmed equal to the expected 42-column order)"
        )
    return "hard-coded expected 42-column order (bundle metadata not found)"


def resolve_source_files(symbol: str, group: str) -> list[Path]:
    if group == "majors":
        base = DATA_DIR / f"{symbol}_{INTERVAL}.csv"
        files = [base]
        for month in MAJOR_EXTENSION_MONTHS:
            files.append(EXT_DIR / symbol / f"{symbol}-{INTERVAL}-{month}.csv")
    else:
        files = sorted((EXT_DIR / symbol).glob(f"{symbol}-{INTERVAL}-*.csv"))
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"{symbol}: missing source CSVs: {missing}")
    if not files:
        raise FileNotFoundError(f"{symbol}: no 5m source CSVs found under {EXT_DIR / symbol}")
    return files


def load_symbol_series(symbol: str, group: str) -> tuple[pd.DataFrame, dict]:
    """Load, concatenate, dedupe and continuity-check one symbol's 5m OHLCV."""
    files = resolve_source_files(symbol, group)
    parts: list[pd.DataFrame] = []
    file_rows: list[int] = []
    for path in files:
        frame = load_ohlcv(path, INTERVAL)
        frame = frame[["timestamp", "open", "high", "low", "close", "volume"]].copy()
        file_rows.append(len(frame))
        parts.append(frame)

    combined = pd.concat(parts, ignore_index=True)
    total_loaded = len(combined)
    dup_mask = combined["timestamp"].duplicated(keep="last")
    duplicates_removed = int(dup_mask.sum())
    if duplicates_removed:
        combined = combined.loc[~dup_mask]
    combined = combined.sort_values("timestamp", kind="stable").reset_index(drop=True)
    if combined["timestamp"].duplicated().any():
        raise ValueError(f"{symbol}: duplicate timestamps remain after dedupe")

    ts = combined["timestamp"]
    deltas = ts.diff()
    bad = deltas.notna() & (deltas != BAR_DELTA)
    gaps: list[tuple[pd.Timestamp, pd.Timestamp, int]] = []
    missing_bars = 0
    if bool(bad.any()):
        prev = ts.shift(1)
        idxs = np.flatnonzero(bad.to_numpy())
        for i in idxs:
            left = prev.iloc[i]
            right = ts.iloc[i]
            delta = right - left
            if delta <= pd.Timedelta(0):
                raise ValueError(f"{symbol}: non-increasing timestamps at {right}")
            if delta > BAR_DELTA:
                miss = int(delta // BAR_DELTA) - 1
                missing_bars += miss
                gaps.append((pd.Timestamp(left), pd.Timestamp(right), miss))
            else:
                raise ValueError(f"{symbol}: unexpected sub-bar delta {delta} at {right}")

    info = {
        "symbol": symbol,
        "group": group,
        "source_files": [p.relative_to(REPO_ROOT).as_posix() for p in files],
        "source_file_count": len(files),
        "source_file_rows": file_rows,
        "loaded_rows": total_loaded,
        "duplicates_removed": duplicates_removed,
        "raw_rows": len(combined),
        "first_ts": pd.Timestamp(ts.iloc[0]),
        "last_ts": pd.Timestamp(ts.iloc[-1]),
        "gap_count": len(gaps),
        "missing_bars": missing_bars,
        "gaps": gaps,
    }
    return combined, info


def causal_rolling_rank(values: np.ndarray, window: int = 720) -> np.ndarray:
    """Causal rolling percentile rank over the last ``window`` values (ties counted as <=)."""
    values = np.ascontiguousarray(values, dtype=np.float64)
    count = values.shape[0]
    out = np.full(count, np.nan, dtype=np.float64)
    if count < window:
        return out
    windows = np.lib.stride_tricks.sliding_window_view(values, window)
    block = 4096
    for start in range(0, windows.shape[0], block):
        chunk = windows[start : start + block]
        current = chunk[:, -1:]
        with np.errstate(invalid="ignore"):
            ranks = (chunk <= current).mean(axis=1)
        out[start + window - 1 : start + window - 1 + chunk.shape[0]] = ranks
    return out


def build_mtf_1h_features(raw: pd.DataFrame) -> np.ndarray:
    """Closed-candle 1h MTF block joined on hourly close_time <= 5m timestamp."""
    price = raw[["timestamp", "open", "high", "low", "close"]].copy()
    indexed = price.set_index(pd.DatetimeIndex(price["timestamp"], name="timestamp"))
    counts = indexed["close"].resample("1h", label="left", closed="left").count()
    hourly = indexed.resample("1h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    complete_hours = (counts == 12) & hourly["close"].notna()
    hourly = hourly.loc[complete_hours].copy()

    out = np.full((len(raw), len(MTF_COLUMNS)), np.nan, dtype=np.float64)
    if hourly.empty:
        return out

    close = hourly["close"].astype(float)
    ema20 = close.ewm(span=20, adjust=False, min_periods=20).mean()
    ema50 = close.ewm(span=50, adjust=False, min_periods=50).mean()
    atr_h = average_true_range(hourly, 14)
    sma20 = close.rolling(20, min_periods=20).mean()
    std20 = close.rolling(20, min_periods=20).std()
    rsi = relative_strength_index(close, 14) / 100.0

    right = pd.DataFrame(
        {
            "close_time": hourly.index + pd.Timedelta(hours=1),
            "mtf_1h_ema_ratio": (ema20 / ema50).to_numpy(dtype=np.float64),
            "mtf_1h_close_vs_ema20": (close / ema20 - 1.0).to_numpy(dtype=np.float64),
            "mtf_1h_atr_norm": (atr_h / close).to_numpy(dtype=np.float64),
            "mtf_1h_bb_pos": ((close - sma20) / (2.0 * std20)).to_numpy(dtype=np.float64),
            "mtf_1h_rsi14": rsi.to_numpy(dtype=np.float64),
        }
    ).replace([np.inf, -np.inf], np.nan)

    left = pd.DataFrame({"timestamp": raw["timestamp"].to_numpy()})
    if not left["timestamp"].is_monotonic_increasing:
        raise ValueError("raw timestamps must be sorted for merge_asof")
    if not right["close_time"].is_monotonic_increasing:
        raise ValueError("hourly close_time is not monotonic")

    merged = pd.merge_asof(
        left,
        right,
        left_on="timestamp",
        right_on="close_time",
        direction="backward",
        allow_exact_matches=True,
    )
    for j, name in enumerate(MTF_COLUMNS):
        out[:, j] = merged[name].to_numpy(dtype=np.float64)
    return out


def build_vol_regime_features(close: np.ndarray, atr_norm: np.ndarray) -> np.ndarray:
    """Causal vol-regime block on the 5m series."""
    close_s = pd.Series(close, dtype=np.float64)
    log_ret = np.log(close_s).diff()
    std24 = log_ret.rolling(24, min_periods=24).std()
    std288 = log_ret.rolling(288, min_periods=288).std()
    vol_ratio = std24 / std288

    atr_rank = causal_rolling_rank(atr_norm, 720)

    pos = log_ret.clip(lower=0.0) ** 2
    neg = (-log_ret.clip(upper=0.0)) ** 2
    rs_pos = pos.rolling(24, min_periods=24).sum()
    rs_neg = neg.rolling(24, min_periods=24).sum()
    semivar = (rs_pos - rs_neg) / (rs_pos + rs_neg).replace(0.0, np.nan)

    ret24 = log_ret.rolling(24, min_periods=24).sum()
    volnorm = ret24 / (std288 * np.sqrt(24.0))

    matrix = np.column_stack(
        [
            vol_ratio.to_numpy(dtype=np.float64),
            atr_rank,
            semivar.to_numpy(dtype=np.float64),
            volnorm.to_numpy(dtype=np.float64),
        ]
    )
    matrix[~np.isfinite(matrix)] = np.nan
    return matrix


def split_labels(timestamps: pd.Series) -> np.ndarray:
    ts = pd.DatetimeIndex(timestamps)
    split = np.full(len(ts), "dev", dtype=object)
    split[ts >= SPLIT_CUT_REUSE] = "reuse"
    split[ts >= SPLIT_CUT_HOLDOUT] = "holdout"
    return split


def finite_mask(arr: np.ndarray) -> np.ndarray:
    return np.isfinite(arr).all(axis=1)


def process_symbol(symbol: str, group: str) -> tuple[pa.Table, dict]:
    started = time.perf_counter()
    raw, info = load_symbol_series(symbol, group)
    n = len(raw)

    feats = build_features(raw, atr_window=ATR_WINDOW)
    base_columns = tuple(feats.columns)
    expected_38 = tuple(c for c in BUNDLE_42 if c not in BARRIER_PARAM_COLUMNS)
    if base_columns != expected_38:
        raise ValueError(
            f"{symbol}: build_features columns mismatch expected bundle base-38: "
            f"{base_columns} vs {expected_38}"
        )
    base_frame = feats.frame
    atr = feats.atr.to_numpy(dtype=np.float64)

    # 32 deduped repo candle features in bundle order.
    repo32 = base_frame[list(REPO32_COLUMNS)].to_numpy(dtype=np.float64)
    mtf = build_mtf_1h_features(raw)
    vol = build_vol_regime_features(
        raw["close"].to_numpy(dtype=np.float64),
        base_frame["atr_14_normalized"].to_numpy(dtype=np.float64),
    )
    candle_features = np.column_stack([repo32, mtf, vol])  # (n, 41)
    if candle_features.shape[1] != len(REPO32_COLUMNS) + len(MTF_COLUMNS) + len(VOL_REGIME_COLUMNS):
        raise AssertionError("feature block width mismatch")

    ohlc = raw[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    feature_ok = (
        finite_mask(candle_features)
        & np.isfinite(atr)
        & (atr > 0.0)
        & np.isfinite(ohlc).all(axis=1)
    )
    warmup_dropped = int(n - feature_ok.sum())

    # Fee-aware triple-barrier labels for both sides.
    labelled = fee_aware_labels.labelled_bars(
        raw,
        tp_atr=TP_ATR,
        sl_atr=SL_ATR,
        horizon=HORIZON,
        atr_window=ATR_WINDOW,
        cost_bps=COST_BPS,
        delta=DELTA,
        side="both",
    )
    long = labelled["long"]
    short = labelled["short"]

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

    long_arrays = side_arrays(long)
    short_arrays = side_arrays(short)

    # Label ATR must be the same yardstick as the feature ATR.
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

    valid_long = feature_ok & label_ok(long_arrays)
    valid_short = feature_ok & label_ok(short_arrays)
    label_nan_dropped_long = int((feature_ok & ~label_ok(long_arrays)).sum())
    label_nan_dropped_short = int((feature_ok & ~label_ok(short_arrays)).sum())
    idx_long = np.flatnonzero(valid_long)
    idx_short = np.flatnonzero(valid_short)
    if len(idx_long) == 0 or len(idx_short) == 0:
        raise ValueError(f"{symbol}: no valid labelled rows after warm-up/label filtering")

    src = np.concatenate([idx_long, idx_short])
    is_long = np.concatenate(
        [np.ones(len(idx_long), dtype=bool), np.zeros(len(idx_short), dtype=bool)]
    )
    direction = np.where(is_long, 1.0, -1.0).astype(np.float64)
    m = len(src)

    timestamp_pd = pd.Series(raw["timestamp"].to_numpy()[src])
    split_all = split_labels(raw["timestamp"])
    split_arr = split_all[src]

    def pick_side(key: str) -> np.ndarray:
        long_vals = long_arrays[key][src]
        short_vals = short_arrays[key][src]
        return np.where(is_long, long_vals, short_vals)

    labels_float = pick_side("label")
    reasons_float = pick_side("exit_reason")
    bars_float = pick_side("exit_bar")
    for name, vals in (("label", labels_float), ("exit_reason", reasons_float)):
        if not np.all(np.isin(vals, (-1.0, 0.0, 1.0))):
            raise ValueError(f"{symbol}: unexpected {name} values")
    if not np.all(np.equal(np.rint(bars_float), bars_float)):
        raise ValueError(f"{symbol}: non-integer exit_bar values")
    if bars_float.min() < 1 or bars_float.max() > HORIZON:
        raise ValueError(
            f"{symbol}: exit_bar out of range [{bars_float.min()}, {bars_float.max()}]"
        )
    label_i8 = np.rint(labels_float).astype(np.int8)
    reason_i8 = np.rint(reasons_float).astype(np.int8)
    exit_bar_i8 = np.rint(bars_float).astype(np.int8)

    r_gross = pick_side("r_gross").astype(np.float32)
    r_net = pick_side("r_net").astype(np.float32)
    cost_atr = pick_side("cost_atr").astype(np.float32)
    atr_signal = pick_side("atr_signal").astype(np.float32)
    p_star = ((SL_ATR + pick_side("cost_atr")) / (TP_ATR + SL_ATR)).astype(np.float32)

    features_out = candle_features[src].astype(np.float32)
    barrier_vals = {
        "take_profit_atr": np.full(m, TP_ATR, dtype=np.float32),
        "stop_loss_atr": np.full(m, SL_ATR, dtype=np.float32),
        "risk_reward_ratio": np.full(m, RR, dtype=np.float32),
        "direction_sign": direction.astype(np.float32),
    }
    feature_matrix_full = np.column_stack([features_out, *barrier_vals.values()]).astype(
        np.float32, copy=False
    )
    if feature_matrix_full.shape[1] != len(FEATURE_COLUMNS):
        raise AssertionError("full feature matrix width mismatch")
    if not np.isfinite(feature_matrix_full).all():
        raise ValueError(f"{symbol}: NaN/Inf remains in output features")
    for arr_name, arr in (
        ("r_gross", r_gross),
        ("r_net", r_net),
        ("cost_atr", cost_atr),
        ("atr_signal", atr_signal),
        ("p_star", p_star),
    ):
        if not np.isfinite(arr).all():
            raise ValueError(f"{symbol}: NaN/Inf remains in label field {arr_name}")

    # Build pyarrow table with explicit schema.
    schema = build_schema()
    columns: list[pa.Array] = []

    columns.append(pa.array(np.full(m, symbol, dtype=object), type=pa.string()))
    ts_values = raw["timestamp"].to_numpy()[src]
    ts_series = pd.Series(pd.DatetimeIndex(ts_values).tz_convert("UTC") if pd.DatetimeIndex(ts_values).tz is not None else pd.DatetimeIndex(ts_values).tz_localize("UTC"))
    columns.append(pa.array(ts_series, type=pa.timestamp("ns", tz="UTC")))
    columns.append(pa.array(split_arr.astype(str), type=pa.string()))

    for col, dtype in (("open", np.float64), ("high", np.float64), ("low", np.float64),
                       ("close", np.float64)):
        values = raw[col].to_numpy(dtype=dtype)[src]
        columns.append(pa.array(values, type=pa.float64()))
    columns.append(pa.array(atr[src].astype(np.float64), type=pa.float64()))

    for j, _ in enumerate(FEATURE_COLUMNS):
        columns.append(pa.array(np.ascontiguousarray(feature_matrix_full[:, j]), type=pa.float32()))

    columns.append(pa.array(label_i8, type=pa.int8()))
    columns.append(pa.array(reason_i8, type=pa.int8()))
    columns.append(pa.array(exit_bar_i8, type=pa.int8()))
    columns.append(pa.array(r_gross, type=pa.float32()))
    columns.append(pa.array(r_net, type=pa.float32()))
    columns.append(pa.array(cost_atr, type=pa.float32()))
    columns.append(pa.array(atr_signal, type=pa.float32()))
    columns.append(pa.array(p_star, type=pa.float32()))

    if [field.name for field in schema] != list(OUTPUT_COLUMNS):
        raise AssertionError("output schema mismatch")
    table = pa.Table.from_arrays(columns, schema=schema)

    # Per-symbol processing-side reconciliation stats (compared to parquet readback later).
    split_counts = {s: int((split_arr == s).sum()) for s in SPLITS}
    label_counts = {
        "1": int((label_i8 == 1).sum()),
        "-1": int((label_i8 == -1).sum()),
        "0": int((label_i8 == 0).sum()),
    }
    sum_r_net = float(r_net.astype(np.float64).sum())
    sum_r_gross = float(r_gross.astype(np.float64).sum())

    info.update(
        {
            "warmup_dropped": warmup_dropped,
            "label_nan_dropped_long": label_nan_dropped_long,
            "label_nan_dropped_short": label_nan_dropped_short,
            "long_rows": int(len(idx_long)),
            "short_rows": int(len(idx_short)),
            "rows": int(m),
            "split_rows": split_counts,
            "label_counts": label_counts,
            "sum_r_net": sum_r_net,
            "sum_r_gross": sum_r_gross,
            "first_kept_ts": pd.Timestamp(timestamp_pd.iloc[0]) if m else None,
            "last_kept_ts": pd.Timestamp(timestamp_pd.iloc[-1]) if m else None,
            "elapsed_s": time.perf_counter() - started,
        }
    )
    print(
        f"[{symbol}] raw={n:,} warmup_drop={warmup_dropped:,} "
        f"label_drop={label_nan_dropped_long}/{label_nan_dropped_short} "
        f"rows={m:,} (L={len(idx_long):,} S={len(idx_short):,}) "
        f"splits=dev:{split_counts['dev']:,}/reuse:{split_counts['reuse']:,}/holdout:{split_counts['holdout']:,} "
        f"labels +1:{label_counts['1']:,} -1:{label_counts['-1']:,} 0:{label_counts['0']:,} "
        f"mean_r_net={sum_r_net / m:.5f} elapsed={info['elapsed_s']:.2f}s",
        flush=True,
    )
    return table, info


def compute_feature_summary(paths: list[Path]) -> list[dict]:
    rows: list[dict] = []
    for name in FEATURE_COLUMNS:
        chunks = []
        for path in paths:
            table = pq.read_table(path, columns=[name])
            arr = table.column(0)
            chunks.append(arr.to_numpy(zero_copy_only=False))
        values = np.concatenate(chunks).astype(np.float64, copy=False)
        nan_count = int(np.isnan(values).sum())
        inf_count = int(np.isinf(values).sum())
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            raise ValueError(f"feature column {name} has no finite values")
        q01, q50, q99 = np.quantile(finite, [0.01, 0.50, 0.99])
        rows.append(
            {
                "column": name,
                "min": float(finite.min()),
                "p01": float(q01),
                "p50": float(q50),
                "p99": float(q99),
                "max": float(finite.max()),
                "mean": float(finite.mean()),
                "std": float(finite.std()),
                "nan": nan_count,
                "inf": inf_count,
            }
        )
    return rows


def readback_verify(path: Path, schema: pa.Schema) -> tuple[pd.DataFrame, dict]:
    """Independent readback checks for one output file."""
    pf = pq.ParquetFile(path)
    metadata_rows = pf.metadata.num_rows
    actual_schema = pf.schema_arrow
    if actual_schema.names != schema.names:
        raise ValueError(f"{path.name}: schema names differ from expected")
    for field_expected, field_actual in zip(schema, actual_schema):
        if field_expected.name == "timestamp":
            if not pa.types.is_timestamp(field_actual.type):
                raise ValueError(f"{path.name}: timestamp is not a timestamp type")
        elif field_expected.type != field_actual.type:
            raise ValueError(
                f"{path.name}: column {field_expected.name} type {field_actual.type} "
                f"!= {field_expected.type}"
            )

    columns = ["symbol", "timestamp", "split", "label", "exit_reason", "exit_bar",
               "r_net", "r_gross", "cost_atr", "p_star", "direction_sign", "atr", "atr_signal"]
    table = pq.read_table(path, columns=columns)
    # Dictionary-encode the string columns before pandas conversion to keep memory bounded.
    for str_col in ("symbol", "split"):
        idx = table.schema.get_field_index(str_col)
        encoded = table.column(idx).combine_chunks().dictionary_encode()
        field = table.schema.field(idx)
        new_field = pa.field(field.name, encoded.type, nullable=field.nullable, metadata=field.metadata)
        table = table.set_column(idx, new_field, encoded)
    df = table.to_pandas()
    del table
    if len(df) != metadata_rows:
        raise ValueError(f"{path.name}: readback rows {len(df)} != metadata rows {metadata_rows}")

    if df["timestamp"].isna().any():
        raise ValueError(f"{path.name}: NaT timestamps in stored data")
    if not set(np.unique(df["direction_sign"].to_numpy()).tolist()).issubset({-1.0, 1.0}):
        raise ValueError(f"{path.name}: direction_sign contains values other than -1/+1")
    for sym, group in df.groupby("symbol", sort=False):
        dirs = group["direction_sign"].to_numpy()
        if dirs[0] != 1.0 or dirs[-1] != -1.0:
            raise ValueError(f"{path.name}/{sym}: expected long block then short block ordering")
        if int(np.count_nonzero(dirs[1:] != dirs[:-1])) != 1:
            raise ValueError(f"{path.name}/{sym}: expected exactly one long->short block transition")
        if group.duplicated(subset=["timestamp", "direction_sign"]).any():
            raise ValueError(f"{path.name}/{sym}: duplicate (timestamp, direction_sign)")
        for sign, sub in group.groupby("direction_sign", sort=False):
            if not sub["timestamp"].is_monotonic_increasing:
                raise ValueError(
                    f"{path.name}/{sym}/{sign}: timestamps are not ascending within side block"
                )

    if df.duplicated(subset=["symbol", "timestamp", "direction_sign"]).any():
        raise ValueError(f"{path.name}: duplicate (symbol, timestamp, direction_sign) rows")

    if not np.isin(df["split"].to_numpy(), list(SPLITS)).all():
        raise ValueError(f"{path.name}: unexpected split values")
    if not np.isin(df["label"].to_numpy(), (-1, 0, 1)).all():
        raise ValueError(f"{path.name}: unexpected label values")
    if not np.isin(df["exit_reason"].to_numpy(), (-1, 0, 1)).all():
        raise ValueError(f"{path.name}: unexpected exit_reason values")
    if (df["exit_bar"].to_numpy() < 1).any() or (df["exit_bar"].to_numpy() > HORIZON).any():
        raise ValueError(f"{path.name}: exit_bar out of range")
    if not (df["exit_reason"].to_numpy() == df["label"].to_numpy()).all():
        raise ValueError(f"{path.name}: exit_reason != label")
    if not np.isfinite(df["r_net"].to_numpy(dtype=np.float64)).all():
        raise ValueError(f"{path.name}: non-finite r_net")
    if not np.isfinite(df["r_gross"].to_numpy(dtype=np.float64)).all():
        raise ValueError(f"{path.name}: non-finite r_gross")
    if not np.isfinite(df["p_star"].to_numpy(dtype=np.float64)).all():
        raise ValueError(f"{path.name}: non-finite p_star")
    expected_pstar = (SL_ATR + df["cost_atr"].to_numpy(dtype=np.float64)) / (TP_ATR + SL_ATR)
    if not np.allclose(df["p_star"].to_numpy(dtype=np.float64), expected_pstar, atol=5e-6):
        raise ValueError(f"{path.name}: p_star formula mismatch")
    if not np.allclose(
        df["atr_signal"].to_numpy(dtype=np.float64),
        df["atr"].to_numpy(dtype=np.float64),
        rtol=1e-5,
        atol=1e-5,
    ):
        raise ValueError(f"{path.name}: atr_signal differs from stored atr")

    ts = df["timestamp"]
    dev_bad = (df["split"].to_numpy() == "dev") & (ts >= SPLIT_CUT_REUSE).to_numpy()
    reuse_bad = (
        ((df["split"].to_numpy() == "reuse") & ((ts < SPLIT_CUT_REUSE) | (ts >= SPLIT_CUT_HOLDOUT)).to_numpy())
    )
    hold_bad = (df["split"].to_numpy() == "holdout") & (ts < SPLIT_CUT_HOLDOUT).to_numpy()
    if dev_bad.any() or reuse_bad.any() or hold_bad.any():
        raise ValueError(f"{path.name}: split boundary violation")

    summary = {
        "path": path,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "rows": int(len(df)),
        "metadata_rows": int(metadata_rows),
        "columns": len(schema),
        "splits": {s: int((df["split"].to_numpy() == s).sum()) for s in SPLITS},
        "min_ts": pd.Timestamp(ts.min()),
        "max_ts": pd.Timestamp(ts.max()),
        "symbols": sorted(df["symbol"].unique().tolist()),
        "split_ts": {
            s: (
                pd.Timestamp(ts[df["split"].to_numpy() == s].min()),
                pd.Timestamp(ts[df["split"].to_numpy() == s].max()),
                int((df["split"].to_numpy() == s).sum()),
            )
            for s in SPLITS
        },
    }
    return df, summary


def aggregate_stats(df: pd.DataFrame) -> dict:
    stats: dict = {}
    split_values = df["split"].to_numpy()
    for split in SPLITS:
        mask = split_values == split
        sub_label = df["label"].to_numpy()[mask]
        sub_r_net = df["r_net"].to_numpy(dtype=np.float64)[mask]
        sub_r_gross = df["r_gross"].to_numpy(dtype=np.float64)[mask]
        sub_dir = df["direction_sign"].to_numpy()[mask]
        n = int(mask.sum())
        stats[split] = {
            "rows": n,
            "long": int((sub_dir > 0).sum()),
            "short": int((sub_dir < 0).sum()),
            "label_1": int((sub_label == 1).sum()),
            "label_m1": int((sub_label == -1).sum()),
            "label_0": int((sub_label == 0).sum()),
            "rate_1": float((sub_label == 1).mean()) if n else 0.0,
            "rate_m1": float((sub_label == -1).mean()) if n else 0.0,
            "rate_0": float((sub_label == 0).mean()) if n else 0.0,
            "mean_r_net": float(sub_r_net.mean()) if n else 0.0,
            "sum_r_net": float(sub_r_net.sum()) if n else 0.0,
            "mean_r_gross": float(sub_r_gross.mean()) if n else 0.0,
            "sum_r_gross": float(sub_r_gross.sum()) if n else 0.0,
        }
    return stats


def aggregate_by_symbol(df: pd.DataFrame) -> dict[str, dict]:
    out: dict[str, dict] = {}
    symbol_values = df["symbol"].to_numpy()
    split_values = df["split"].to_numpy()
    label_values = df["label"].to_numpy()
    r_net_values = df["r_net"].to_numpy(dtype=np.float64)
    direction_values = df["direction_sign"].to_numpy()
    exit_bar_values = df["exit_bar"].to_numpy(dtype=np.float64)
    for sym in pd.unique(symbol_values):
        mask = symbol_values == sym
        n = int(mask.sum())
        labels = label_values[mask]
        splits = split_values[mask]
        out[str(sym)] = {
            "rows": n,
            "long": int((direction_values[mask] > 0).sum()),
            "short": int((direction_values[mask] < 0).sum()),
            "split_rows": {s: int((splits == s).sum()) for s in SPLITS},
            "label_1": int((labels == 1).sum()),
            "label_m1": int((labels == -1).sum()),
            "label_0": int((labels == 0).sum()),
            "rate_1": float((labels == 1).mean()) if n else 0.0,
            "rate_m1": float((labels == -1).mean()) if n else 0.0,
            "rate_0": float((labels == 0).mean()) if n else 0.0,
            "mean_r_net": float(r_net_values[mask].mean()) if n else 0.0,
            "exit_bar_mean": float(exit_bar_values[mask].mean()) if n else 0.0,
        }
    return out


def fmt_num(value: float) -> str:
    if value == 0.0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-4:
        return f"{value:.6e}"
    return f"{value:.6f}"


def fmt_ts(value: pd.Timestamp) -> str:
    return value.tz_convert("UTC").isoformat()


def fmt_pct(value: float) -> str:
    return f"{value * 100.0:.3f}%"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the E15 pooled 5m modelling dataset")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--artifacts-dir", type=Path, default=ARTIFACTS_DIR)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--compression", default="snappy")
    args = parser.parse_args()

    started = time.perf_counter()
    generated_at = datetime.now(timezone.utc)
    rng = np.random.default_rng(args.seed)  # deterministic seed; no stochastic steps below
    del rng

    artifacts_dir = args.artifacts_dir
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    majors_path = artifacts_dir / MAJORS_PATH.name
    alts_path = artifacts_dir / ALTS_PATH.name
    manifest_path = args.manifest

    authority = verify_bundle_feature_order()
    if len(FEATURE_COLUMNS) != 45:
        raise ValueError(f"expected 45 feature columns, got {len(FEATURE_COLUMNS)}")
    schema = build_schema()
    if len(schema) != len(OUTPUT_COLUMNS):
        raise AssertionError("schema column count mismatch")
    if len(OUTPUT_COLUMNS) != 61:
        raise ValueError(f"expected 61 output columns, got {len(OUTPUT_COLUMNS)}: {OUTPUT_COLUMNS}")

    group_specs = [
        ("majors", MAJOR_SYMBOLS, majors_path),
        ("alts", ALT_SYMBOLS, alts_path),
    ]
    symbol_infos: list[dict] = []
    file_summaries: list[dict] = []
    processed_totals: dict[str, int] = {}

    for group, symbols, out_path in group_specs:
        if out_path.exists():
            out_path.unlink()
        writer = pq.ParquetWriter(out_path, schema, compression=args.compression)
        group_started = time.perf_counter()
        group_rows = 0
        try:
            for symbol in symbols:
                table, info = process_symbol(symbol, group)
                if table.num_rows != info["rows"]:
                    raise AssertionError(f"{symbol}: table rows != info rows")
                writer.write_table(table, row_group_size=200_000)
                group_rows += table.num_rows
                symbol_infos.append(info)
                processed_totals[symbol] = info["rows"]
                del table
                gc.collect()
        finally:
            writer.close()
        meta = pq.ParquetFile(out_path).metadata
        if meta.num_rows != group_rows:
            raise AssertionError(
                f"{group}: parquet rows {meta.num_rows} != written rows {group_rows}"
            )
        print(
            f"[{group}] wrote {out_path.name} rows={group_rows:,} "
            f"bytes={out_path.stat().st_size:,} elapsed={time.perf_counter() - group_started:.1f}s",
            flush=True,
        )

    # Readback verification and stats from the stored parquet files (one file at a time).
    readback_stats: dict[str, dict] = {}
    by_symbol_all: dict[str, dict] = {}
    for group, symbols, out_path in group_specs:
        df, summary = readback_verify(out_path, schema)
        readback_stats[group] = aggregate_stats(df)
        group_by_symbol = aggregate_by_symbol(df)
        by_symbol_all.update(group_by_symbol)
        summary["group"] = group
        file_summaries.append(summary)
        expected = sum(processed_totals[s] for s in symbols)
        actual = int(len(df))
        if expected != actual:
            raise AssertionError(f"{group}: processed sum {expected} != readback {actual}")
        for s in symbols:
            if group_by_symbol[s]["rows"] != processed_totals[s]:
                raise AssertionError(f"{s}: readback rows != processed rows")
        del df, group_by_symbol
        gc.collect()
        print(
            f"[verify {group}] rows={summary['rows']:,} sha256={summary['sha256']} "
            f"splits={summary['splits']}",
            flush=True,
        )

    # Pooled stats merged from per-group readback (no whole-dataset concat needed).
    pooled_stats: dict = {}
    for split in SPLITS:
        rows = sum(readback_stats[g][split]["rows"] for g in ("majors", "alts"))
        label_1 = sum(readback_stats[g][split]["label_1"] for g in ("majors", "alts"))
        label_m1 = sum(readback_stats[g][split]["label_m1"] for g in ("majors", "alts"))
        label_0 = sum(readback_stats[g][split]["label_0"] for g in ("majors", "alts"))
        long_count = sum(readback_stats[g][split]["long"] for g in ("majors", "alts"))
        short_count = sum(readback_stats[g][split]["short"] for g in ("majors", "alts"))
        sum_r_net = sum(readback_stats[g][split]["sum_r_net"] for g in ("majors", "alts"))
        sum_r_gross = sum(readback_stats[g][split]["sum_r_gross"] for g in ("majors", "alts"))
        pooled_stats[split] = {
            "rows": rows,
            "long": long_count,
            "short": short_count,
            "label_1": label_1,
            "label_m1": label_m1,
            "label_0": label_0,
            "rate_1": (label_1 / rows) if rows else 0.0,
            "rate_m1": (label_m1 / rows) if rows else 0.0,
            "rate_0": (label_0 / rows) if rows else 0.0,
            "mean_r_net": (sum_r_net / rows) if rows else 0.0,
            "sum_r_net": sum_r_net,
            "mean_r_gross": (sum_r_gross / rows) if rows else 0.0,
        }
    group_stats = readback_stats
    for s in MAJOR_SYMBOLS + ALT_SYMBOLS:
        info = next(i for i in symbol_infos if i["symbol"] == s)
        stored = by_symbol_all[s]
        if stored["rows"] != info["rows"]:
            raise AssertionError(f"{s}: row count mismatch")
        if stored["split_rows"] != info["split_rows"]:
            raise AssertionError(f"{s}: split row counts mismatch")
        stored_counts = {
            "1": stored["label_1"],
            "-1": stored["label_m1"],
            "0": stored["label_0"],
        }
        if stored_counts != info["label_counts"]:
            raise AssertionError(f"{s}: label counts mismatch {stored_counts} vs {info['label_counts']}")
        if not np.isclose(
            stored["mean_r_net"] * stored["rows"],
            info["sum_r_net"],
            rtol=0.0,
            atol=1e-2,
        ):
            raise AssertionError(f"{s}: r_net sum mismatch")

    # Sanity: holdout contains both majors and alts, and every symbol has holdout rows.
    for group in ("majors", "alts"):
        if group_stats[group]["holdout"]["rows"] <= 0:
            raise ValueError(f"{group}: empty holdout split")
    empty_holdout = [s for s, st in by_symbol_all.items() if st["split_rows"]["holdout"] <= 0]
    if empty_holdout:
        raise ValueError(f"symbols with empty holdout split: {empty_holdout}")

    # Feature summary on stored float32 values across both files.
    feature_summary = compute_feature_summary([majors_path, alts_path])
    expected_barrier_constants = {
        "take_profit_atr": TP_ATR,
        "stop_loss_atr": SL_ATR,
        "risk_reward_ratio": RR,
    }
    for row in feature_summary:
        if row["nan"] != 0 or row["inf"] != 0:
            raise ValueError(f"feature {row['column']} contains NaN/Inf in stored file")
        if row["column"] in expected_barrier_constants:
            target = expected_barrier_constants[row["column"]]
            if row["min"] != target or row["max"] != target:
                raise ValueError(f"constant barrier feature {row['column']} is {row['min']}..{row['max']}")
        elif row["std"] == 0.0:
            raise ValueError(f"feature {row['column']} is frozen (std=0)")
    direction_row = next(r for r in feature_summary if r["column"] == "direction_sign")
    if direction_row["min"] != -1.0 or direction_row["max"] != 1.0:
        raise ValueError("direction_sign should span {-1, +1}")

    # Label distribution sanity per split.
    for split, stat in pooled_stats.items():
        if stat["rows"] <= 0:
            raise ValueError(f"split {split} has no rows")
        for key in ("label_1", "label_m1", "label_0"):
            if stat[key] <= 0:
                raise ValueError(f"split {split} missing label class {key}")
        if not (0.0 <= stat["rate_1"] <= 1.0 and 0.0 <= stat["rate_m1"] <= 1.0):
            raise ValueError(f"split {split} label rates out of range")
        if abs(stat["rate_1"] + stat["rate_m1"] + stat["rate_0"] - 1.0) > 1e-9:
            raise ValueError(f"split {split} label rates do not sum to 1")
        if not np.isfinite(stat["mean_r_net"]):
            raise ValueError(f"split {split} mean r_net non-finite")

    total_rows = sum(f["rows"] for f in file_summaries)
    if total_rows != sum(processed_totals.values()):
        raise AssertionError("pooled rows != sum per-symbol processed rows")
    if sum(pooled_stats[s]["rows"] for s in SPLITS) != total_rows:
        raise AssertionError("split rows do not sum to total rows")

    # ----------------------------- Manifest -----------------------------
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    lines.append("# E15 pooled 5m modelling dataset manifest")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{generated_at.isoformat()}`")
    lines.append(f"- Script: `{Path(__file__).resolve().relative_to(REPO_ROOT)}`")
    lines.append(f"- Deterministic seed: `{args.seed}` (no stochastic steps in the build)")
    lines.append(f"- Interval: `{INTERVAL}` | ATR window: `{ATR_WINDOW}`")
    lines.append(
        f"- Symbols: {len(MAJOR_SYMBOLS)} majors ({', '.join(f'`{s}`' for s in MAJOR_SYMBOLS)}) + "
        f"{len(ALT_SYMBOLS)} alts ({', '.join(f'`{s}`' for s in ALT_SYMBOLS)})"
    )
    lines.append(
        "- Sides per candle: both — `direction_sign=+1` (long) and `direction_sign=-1` (short)"
    )
    lines.append(
        f"- Barrier parameters: `take_profit_atr={TP_ATR}`, `stop_loss_atr={SL_ATR}`, "
        f"`risk_reward_ratio={RR}`"
    )
    lines.append(
        f"- Label config (`fee_aware_labels.labelled_bars`): `tp_atr={TP_ATR}`, `sl_atr={SL_ATR}`, "
        f"`horizon={HORIZON}`, `atr_window={ATR_WINDOW}`, `cost_bps={COST_BPS}`, `delta={DELTA}`, "
        "next-bar-open entry, adverse-first ties, timeout marked to market"
    )
    lines.append(
        "- `p_star = (sl_atr + cost_atr) / (tp_atr + sl_atr)` = `(1.0 + cost_atr) / 3.0`"
    )
    lines.append(
        "- Splits: `dev` = timestamp < 2026-01-01; `reuse` = 2026-01-01 <= timestamp < 2026-09-01 "
        "(previously scored block, dev-gate only); `holdout` = timestamp >= 2026-09-01 "
        "(fresh sealed vintage, not scored before)"
    )
    lines.append("")
    lines.append("## Output artifacts")
    lines.append("")
    lines.append(
        "Two files are written (majors, alts), so neither exceeds roughly 2 GB. "
        f"Pooled total is {total_rows:,} rows."
    )
    lines.append("")
    lines.append("| Group | Path | SHA-256 | Size (bytes) | Rows | Columns |")
    lines.append("|---|---|---|---:|---:|---:|")
    for summary in file_summaries:
        lines.append(
            f"| {summary['group']} | `{summary['path'].relative_to(REPO_ROOT).as_posix()}` | "
            f"`{summary['sha256']}` | {summary['bytes']:,} | {summary['rows']:,} | {summary['columns']} |"
        )
    lines.append("")
    lines.append("## Schema / columns and dtypes")
    lines.append("")
    lines.append(f"Total columns: **{len(OUTPUT_COLUMNS)}** (3 metadata + 5 raw OHLC/ATR + "
                 f"{len(FEATURE_COLUMNS)} features + {len(LABEL_COLUMNS)} label/outcome fields).")
    lines.append("")
    lines.append("| # | Column | Dtype | Group |")
    lines.append("|---:|---|---|---|")
    feature_set = set(FEATURE_COLUMNS)
    label_set = set(LABEL_COLUMNS)
    for idx, name in enumerate(OUTPUT_COLUMNS, start=1):
        if name in feature_set:
            dtype = "float32"
            grp = "feature (barrier param)" if name in BARRIER_PARAM_COLUMNS else "feature"
        elif name in label_set:
            if name in INT8_COLUMNS:
                dtype = "int8"
            else:
                dtype = "float32"
            grp = "label/outcome"
        elif name == "symbol":
            dtype = "string"
            grp = "metadata"
        elif name == "timestamp":
            dtype = "timestamp[ns, tz=UTC]"
            grp = "metadata"
        elif name == "split":
            dtype = "string"
            grp = "metadata"
        else:
            dtype = "float64"
            grp = "raw OHLC/ATR"
        lines.append(f"| {idx} | `{name}` | `{dtype}` | {grp} |")
    lines.append("")
    lines.append("## Feature configuration")
    lines.append("")
    lines.append(f"- Feature count: **{len(FEATURE_COLUMNS)}**")
    lines.append(
        f"- 42-column bundle order authority: {authority}"
    )
    lines.append(
        "- Dropped duplicate columns (exact monotone duplicates of `log_return_*`, L02): "
        + ", ".join(f"`{c}`" for c in MOMENTUM_COLUMNS)
    )
    lines.append(
        "- Repo-32 kept candle features: "
        + ", ".join(f"`{c}`" for c in REPO32_COLUMNS)
    )
    lines.append(
        "- Closed-candle 1h MTF block (5): resampled from the same 5m series using only hours "
        "with all 12 5m candles present (`count == 12`); hourly indicator values are joined "
        "backward with `close_time = hour_open + 1h <= 5m timestamp` "
        "(`merge_asof(direction='backward', allow_exact_matches=True)`). "
        "Columns: `mtf_1h_ema_ratio` = EMA20/EMA50 hourly close; "
        "`mtf_1h_close_vs_ema20` = close/EMA20 - 1; "
        "`mtf_1h_atr_norm` = ATR14/close; "
        "`mtf_1h_bb_pos` = (close - SMA20)/(2*std20); "
        "`mtf_1h_rsi14` = RSI14/100 (0-1 scale, matching repo `rsi_14`)."
    )
    lines.append(
        "- Vol-regime block (4): `vol_ratio_24_288` = std(log return, 24)/std(log return, 288); "
        "`atr_pct_rank_720` = causal rolling percentile rank (`<=` tie rule) of "
        "`atr_14_normalized` over the last 720 bars; "
        "`semivar_skew_24` = (RS+ - RS-)/(RS+ + RS-) over last 24 bars with "
        "RS+ = sum(max(r,0)^2), RS- = sum(max(-r,0)^2); "
        "`volnorm_ret_24` = sum(last 24 log returns)/(std(log return, 288)*sqrt(24))."
    )
    lines.append(
        "- Barrier/request columns (4): `take_profit_atr`=2.0, `stop_loss_atr`=1.0, "
        "`risk_reward_ratio`=2.0, `direction_sign`=+1 (long) / -1 (short)."
    )
    lines.append(
        "- Warm-up rule: any row with NaN/Inf in the modelled candle features (repo-32 + MTF + "
        "vol-regime) or non-finite/non-positive ATR is dropped; no NaNs remain in stored features."
    )
    lines.append(
        "- Row ordering: symbol-major in output order (majors: "
        + ", ".join(MAJOR_SYMBOLS)
        + "; alts: "
        + ", ".join(ALT_SYMBOLS)
        + "); within each symbol all long rows then all short rows, each sorted ascending by timestamp."
    )
    lines.append("")
    lines.append("## Pooled reconciliation")
    lines.append("")
    lines.append(f"- Total stored rows: **{total_rows:,}**")
    lines.append(
        f"- Sum of per-symbol processed candidate rows: {sum(processed_totals.values()):,} "
        f"(match: `{total_rows == sum(processed_totals.values())}`)"
    )
    lines.append(
        "- Sum of per-symbol long rows + per-symbol short rows: "
        f"{sum(i['long_rows'] for i in symbol_infos):,} + "
        f"{sum(i['short_rows'] for i in symbol_infos):,} = "
        f"{sum(i['long_rows'] + i['short_rows'] for i in symbol_infos):,}"
    )
    lines.append(
        "- Split row total check: "
        + " + ".join(f"{s}={pooled_stats[s]['rows']:,}" for s in SPLITS)
        + f" = {sum(pooled_stats[s]['rows'] for s in SPLITS):,} (match: "
        + f"`{sum(pooled_stats[s]['rows'] for s in SPLITS) == total_rows}`)"
    )
    lines.append(
        "- Per-file parquet metadata rows equal readback rows and processed sums: PASS "
        "(" + "; ".join(f"{s['group']}={s['rows']:,}" for s in file_summaries) + ")"
    )
    lines.append("")
    lines.append("## Split totals and label distribution (pooled both sides and groups)")
    lines.append("")
    lines.append(
        "| Split | Rows | Share | Long | Short | +1 count | +1 rate | -1 count | -1 rate | "
        "0 count | 0 rate | Mean r_gross | Mean r_net |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for split in SPLITS:
        st = pooled_stats[split]
        share = st["rows"] / total_rows if total_rows else 0.0
        lines.append(
            f"| {split} | {st['rows']:,} | {fmt_pct(share)} | {st['long']:,} | {st['short']:,} | "
            f"{st['label_1']:,} | {fmt_pct(st['rate_1'])} | {st['label_m1']:,} | "
            f"{fmt_pct(st['rate_m1'])} | {st['label_0']:,} | {fmt_pct(st['rate_0'])} | "
            f"{fmt_num(st['mean_r_gross'])} | {fmt_num(st['mean_r_net'])} |"
        )
    lines.append("")
    lines.append("### By group and split")
    lines.append("")
    lines.append(
        "| Group | Split | Rows | +1 rate | -1 rate | 0 rate | Mean r_net |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for group in ("majors", "alts"):
        for split in SPLITS:
            st = group_stats[group][split]
            lines.append(
                f"| {group} | {split} | {st['rows']:,} | {fmt_pct(st['rate_1'])} | "
                f"{fmt_pct(st['rate_m1'])} | {fmt_pct(st['rate_0'])} | {fmt_num(st['mean_r_net'])} |"
            )
    lines.append("")
    lines.append("## By symbol")
    lines.append("")
    lines.append(
        "| Symbol | Group | Rows | dev | reuse | holdout | +1 rate | -1 rate | 0 rate | "
        "Mean r_net | Exit bar mean |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    exit_bar_means = {sym: st["exit_bar_mean"] for sym, st in by_symbol_all.items()}
    for info in symbol_infos:
        sym = info["symbol"]
        st = by_symbol_all[sym]
        lines.append(
            f"| {sym} | {info['group']} | {st['rows']:,} | {st['split_rows']['dev']:,} | "
            f"{st['split_rows']['reuse']:,} | {st['split_rows']['holdout']:,} | "
            f"{fmt_pct(st['rate_1'])} | {fmt_pct(st['rate_m1'])} | {fmt_pct(st['rate_0'])} | "
            f"{fmt_num(st['mean_r_net'])} | {fmt_num(float(exit_bar_means[sym]))} |"
        )
    lines.append("")
    lines.append("## Fresh holdout coverage")
    lines.append("")
    for group in ("majors", "alts"):
        st = group_stats[group]["holdout"]
        lines.append(
            f"- {group}: holdout rows = **{st['rows']:,}** (long {st['long']:,} / short {st['short']:,}; "
            f"+1 {fmt_pct(st['rate_1'])}, -1 {fmt_pct(st['rate_m1'])}, 0 {fmt_pct(st['rate_0'])}, "
            f"mean r_net {fmt_num(st['mean_r_net'])})"
        )
    lines.append(
        "- Every symbol has holdout rows: PASS ("
        + ", ".join(f"{s}:{by_symbol_all[s]['split_rows']['holdout']:,}" for s in MAJOR_SYMBOLS + ALT_SYMBOLS)
        + ")"
    )
    holdout_mins = [s["split_ts"]["holdout"][0] for s in file_summaries if s["split_ts"]["holdout"][2] > 0]
    holdout_maxs = [s["split_ts"]["holdout"][1] for s in file_summaries if s["split_ts"]["holdout"][2] > 0]
    lines.append(
        f"- Holdout timestamp range: `{fmt_ts(min(holdout_mins))}` → `{fmt_ts(max(holdout_maxs))}`"
    )
    lines.append("")
    lines.append("## Per-symbol sources, continuity and row funnel")
    lines.append("")
    lines.append(
        "| Symbol | Group | Files | First raw ts | Last raw ts | Raw rows | Overlap deduped | "
        "Gaps | Missing bars | Warm-up dropped | Label-NaN dropped L/S | Long rows | Short rows | "
        "Candidate rows |"
    )
    lines.append("|---|---|---:|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|")
    for info in symbol_infos:
        lines.append(
            f"| {info['symbol']} | {info['group']} | {info['source_file_count']} | "
            f"`{fmt_ts(info['first_ts'])}` | `{fmt_ts(info['last_ts'])}` | {info['raw_rows']:,} | "
            f"{info['duplicates_removed']:,} | {info['gap_count']} | {info['missing_bars']:,} | "
            f"{info['warmup_dropped']:,} | {info['label_nan_dropped_long']}/{info['label_nan_dropped_short']} | "
            f"{info['long_rows']:,} | {info['short_rows']:,} | {info['rows']:,} |"
        )
    lines.append("")
    lines.append("### Timestamp continuity detail")
    lines.append("")
    total_gaps = sum(i["gap_count"] for i in symbol_infos)
    total_missing = sum(i["missing_bars"] for i in symbol_infos)
    lines.append(f"- Total timestamp gap segments across all 19 symbols: {total_gaps}; "
                 f"missing 5m bars: {total_missing:,}")
    lines.append("")
    for info in symbol_infos:
        if info["gap_count"] == 0:
            lines.append(f"- {info['symbol']}: no gaps (strictly 5m contiguous, no duplicate overlap).")
        else:
            segs = info["gaps"]
            shown = segs[:10]
            parts = [
                f"{fmt_ts(left)} → {fmt_ts(right)} ({miss:,} missing bars)"
                for left, right, miss in shown
            ]
            extra = "" if len(segs) <= 10 else f"; ... {len(segs) - 10} more segments"
            lines.append(
                f"- {info['symbol']}: {info['gap_count']} gap(s), {info['missing_bars']:,} missing bars: "
                + "; ".join(parts)
                + extra
            )
    lines.append("")
    lines.append("### Source files per symbol")
    lines.append("")
    for info in symbol_infos:
        lines.append(
            f"- {info['symbol']} ({info['group']}, {info['source_file_count']} files, "
            f"loaded rows {info['loaded_rows']:,}): "
            + ", ".join(f"`{Path(p).name}`" for p in info["source_files"])
        )
    lines.append("")
    lines.append("## Feature summary (stored values across both files)")
    lines.append("")
    lines.append("| Feature | Min | p01 | Median | p99 | Max | Mean | Std | NaN | Inf |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in feature_summary:
        lines.append(
            f"| `{row['column']}` | {fmt_num(row['min'])} | {fmt_num(row['p01'])} | "
            f"{fmt_num(row['p50'])} | {fmt_num(row['p99'])} | {fmt_num(row['max'])} | "
            f"{fmt_num(row['mean'])} | {fmt_num(row['std'])} | {row['nan']} | {row['inf']} |"
        )
    lines.append("")
    lines.append("## Sanity checks (asserted by script)")
    lines.append("")
    lines.append("- No duplicate timestamps within source CSVs; cross-file overlaps deduped keep-last: PASS")
    lines.append("- Every stored timestamp is strictly ascending within each symbol+direction block: PASS")
    lines.append("- No duplicate (symbol, timestamp, direction_sign) rows: PASS")
    lines.append("- No NaN/Inf in any of the 45 feature columns or label fields (stored): PASS")
    lines.append("- Only constant barrier features are constant; every other feature has std > 0: PASS")
    lines.append("- label, exit_reason in {-1, 0, 1}; exit_reason == label: PASS")
    lines.append(f"- exit_bar in [1, {HORIZON}]: PASS")
    lines.append("- p_star == (1.0 + cost_atr)/3.0 within float32 tolerance: PASS")
    lines.append("- atr_signal matches stored ATR: PASS")
    lines.append("- Split boundary checks (dev/reuse/holdout timestamp windows): PASS")
    lines.append("- Split row sums, per-symbol row sums, per-symbol split rows and label counts "
                 "reconcile against parquet readback: PASS")
    lines.append("- All three label classes present in every split with rates summing to 1: PASS")
    lines.append("- Holdout contains both majors and alts, and every one of the 19 symbols has holdout rows: PASS")
    lines.append("")
    lines.append("## Notes / known data limitations")
    lines.append("")
    lines.append(
        "- Majors' base CSV ends 2026-08-26 and the extension starts 2026-09-01; the resulting "
        "gap is reported above and is not bridged or fabricated. Features are computed on the "
        "concatenated series as-is, so windows spanning the gap see the jump; this affects only "
        "the first ~720 bars after the gap (inside holdout for majors)."
    )
    lines.append(
        "- Label horizon=48 bars (4h at 5m); the final 48 bars of each symbol are dropped as "
        "unresolved (label NaN), matching the fee-aware labeller's right-edge contract."
    )
    lines.append(
        "- Synthetic wicks/no-intrabar-ordering: adverse barrier wins on same-bar ties, per "
        "`fee_aware_labels` convention."
    )
    lines.append("")
    lines.append(f"- Build elapsed seconds: {time.perf_counter() - started:.2f}")
    lines.append("")
    manifest_path.write_text("\n".join(lines), encoding="utf-8")

    # ----------------------------- Stdout report -----------------------------
    print("", flush=True)
    print(f"Manifest written: {manifest_path}", flush=True)
    for summary in file_summaries:
        print(
            f"{summary['group']} parquet: {summary['path']} "
            f"rows={summary['rows']:,} bytes={summary['bytes']:,} sha256={summary['sha256']}",
            flush=True,
        )
    print(f"Pooled rows: {total_rows:,} | processed sum: {sum(processed_totals.values()):,} | "
          f"match={total_rows == sum(processed_totals.values())}", flush=True)
    print("Label distribution by split (both sides pooled):", flush=True)
    for split in SPLITS:
        st = pooled_stats[split]
        print(
            f"  {split:<8} rows={st['rows']:>12,} +1={st['rate_1']:.4f} "
            f"-1={st['rate_m1']:.4f} 0={st['rate_0']:.4f} mean_r_net={st['mean_r_net']:.6f}",
            flush=True,
        )
    print("Holdout rows:", flush=True)
    for group in ("majors", "alts"):
        print(f"  {group}: {group_stats[group]['holdout']['rows']:,}", flush=True)
    print("Feature quantiles (min / p01 / p50 / p99 / max):", flush=True)
    for row in feature_summary:
        print(
            f"  {row['column']:<24} {fmt_num(row['min']):>14} {fmt_num(row['p01']):>14} "
            f"{fmt_num(row['p50']):>14} {fmt_num(row['p99']):>14} {fmt_num(row['max']):>14}",
            flush=True,
        )
    print(f"Sanity checks: PASS | build time: {time.perf_counter() - started:.2f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
