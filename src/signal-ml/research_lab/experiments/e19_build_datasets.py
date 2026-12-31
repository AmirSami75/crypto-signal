"""E19 — build the 1h and 4h fee-aware modelling datasets for the 19 E15 symbols.

For every symbol the full 5m OHLCV series is assembled from the three E15b
sources in chronological order (base CSV + monthly extension for majors, all
monthly extension files for alts, plus the December 2026 daily CSVs for all 19),
deduplicated keep-last and continuity-checked.  On that 5m series we build
complete-only resampled frames:

* ``1h``: ``resample('1h', label='left', closed='left', origin='epoch')`` with
  exactly 12 five-minute bars per bucket (OHLCV: first/max/min/last/sum).
* ``4h``: same rule with exactly 48 five-minute bars per bucket.
* ``1d``: same rule with exactly 288 five-minute bars per bucket, used only as
  the closed-candle higher-timeframe source for the 4h dataset's MTF block.

Partial/empty buckets are dropped and counted.

On each modelling frame the repo feature vector is built with
``crypto_signal.features.build_features`` (``atr_window=14``), the six
``momentum_*`` exact-duplicate columns are dropped, and the v2 blocks are added:

* 1h dataset: closed-candle 4h MTF block (5 cols) joined backward on
  ``close_time = 4h_bucket_open + 4h <= timestamp``;
* 4h dataset: closed-candle 1d MTF block (5 cols) joined backward on
  ``close_time = day_open + 1d <= timestamp`` (only when at least 60 complete
  daily bars exist);
* vol-regime block (4 cols) with the SAME definitions and bar counts as E15
  (24/288/720 bars), meaning 24h/12d/30d at 1h and 4d/48d/120d at 4h.

Both sides (+1 long / -1 short) are emitted with barrier parameters
take_profit_atr=2.0, stop_loss_atr=1.0, risk_reward_ratio=2.0.  Fee-aware
triple-barrier labels come from ``fee_aware_labels.labelled_bars`` with
tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, delta=0.0 and
horizon=24 (1h) or horizon=12 (4h).  ``p_star = (1 + cost_atr) / 3``.

Splits: ``dev`` (< 2026-01-01), ``reuse`` (2026-01-01..2026-08-31),
``holdout`` (2026-09-01..2026-11-30), ``fresh_dec`` (>= 2026-12-01).

Outputs (only these files are written):
  research_lab/artifacts/e19_dataset_1h.parquet
  research_lab/artifacts/e19_dataset_4h.parquet
  docs/model/e19_datasets_manifest.md
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
import hashlib
import sys
import time
from pathlib import Path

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
import e15_build_dataset as bd  # noqa: E402
import fee_aware_labels  # noqa: E402

DATA_DIR = SIGNAL_ML / "data"
DEC_ROOT = DATA_DIR / "incoming_2026-12" / "5m_daily_dec"
ARTIFACTS_DIR = SIGNAL_ML / "research_lab" / "artifacts"
PATH_1H = ARTIFACTS_DIR / "e19_dataset_1h.parquet"
PATH_4H = ARTIFACTS_DIR / "e19_dataset_4h.parquet"
MANIFEST_PATH = REPO_ROOT / "docs" / "model" / "e19_datasets_manifest.md"

MAJOR_SYMBOLS = bd.MAJOR_SYMBOLS
ALT_SYMBOLS = bd.ALT_SYMBOLS
ALL_SYMBOLS = MAJOR_SYMBOLS + ALT_SYMBOLS
SYMBOL_GROUPS = {s: "majors" for s in MAJOR_SYMBOLS}
SYMBOL_GROUPS.update({s: "alts" for s in ALT_SYMBOLS})

INTERVAL = "5m"
ATR_WINDOW = 14
TP_ATR = 2.0
SL_ATR = 1.0
RR = 2.0
COST_BPS = 14.0
DELTA = 0.0
HORIZON_1H = 24
HORIZON_4H = 12

SPLIT_CUT_REUSE = pd.Timestamp("2026-01-01T00:00:00Z")
SPLIT_CUT_HOLDOUT = pd.Timestamp("2026-09-01T00:00:00Z")
SPLIT_CUT_FRESH = pd.Timestamp("2026-12-01T00:00:00Z")
SPLITS = ("dev", "reuse", "holdout", "fresh_dec")

MTF_4H_COLUMNS = (
    "mtf_4h_ema_ratio",
    "mtf_4h_close_vs_ema20",
    "mtf_4h_atr_norm",
    "mtf_4h_bb_pos",
    "mtf_4h_rsi14",
)
MTF_1D_COLUMNS = (
    "mtf_1d_ema_ratio",
    "mtf_1d_close_vs_ema20",
    "mtf_1d_atr_norm",
    "mtf_1d_bb_pos",
    "mtf_1d_rsi14",
)
VOL_REGIME_COLUMNS = bd.VOL_REGIME_COLUMNS
BARRIER_PARAM_COLUMNS = bd.BARRIER_PARAM_COLUMNS
REPO32_COLUMNS = bd.REPO32_COLUMNS
MOMENTUM_COLUMNS = bd.MOMENTUM_COLUMNS

FEATURE_1H = (*REPO32_COLUMNS, *MTF_4H_COLUMNS, *VOL_REGIME_COLUMNS, *BARRIER_PARAM_COLUMNS)
FEATURE_4H = (*REPO32_COLUMNS, *MTF_1D_COLUMNS, *VOL_REGIME_COLUMNS, *BARRIER_PARAM_COLUMNS)

META_COLUMNS = (
    "symbol",
    "timestamp",
    "split",
    "close",
    "atr",
    "entry_price",
    "r_gross",
    "cost_atr",
    "r_net",
    "label",
    "exit_bar",
    "p_star",
)


def output_columns(feature_columns: tuple[str, ...]) -> tuple[str, ...]:
    return (*META_COLUMNS, *feature_columns)


def build_schema(feature_columns: tuple[str, ...]) -> pa.Schema:
    fields: list[pa.Field] = []
    for name in output_columns(feature_columns):
        if name in {"symbol", "split"}:
            dtype = pa.string()
        elif name == "timestamp":
            dtype = pa.timestamp("ns", tz="UTC")
        elif name in {"close", "atr", "entry_price"}:
            dtype = pa.float64()
        elif name in {"label", "exit_bar"}:
            dtype = pa.int8()
        else:
            dtype = pa.float32()
        fields.append(pa.field(name, dtype))
    return pa.schema(fields)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------- data assembly
def resolve_history_files(symbol: str, group: str) -> list[Path]:
    if group == "majors":
        base = DATA_DIR / f"{symbol}_{INTERVAL}.csv"
        files = [base]
        for month in bd.MAJOR_EXTENSION_MONTHS:
            files.append(bd.EXT_DIR / symbol / f"{symbol}-{INTERVAL}-{month}.csv")
    else:
        files = sorted((bd.EXT_DIR / symbol).glob(f"{symbol}-{INTERVAL}-*.csv"))
    missing = [str(p) for p in files if not p.is_file()]
    if missing or not files:
        raise FileNotFoundError(f"{symbol}: missing/empty 5m source CSVs: {missing}")
    return files


def load_full_series(symbol: str, group: str) -> tuple[pd.DataFrame, dict]:
    """Assemble the three 5m sources chronologically, dedupe keep-last, find gaps."""
    hist_files = resolve_history_files(symbol, group)
    dec_files = sorted((DEC_ROOT / symbol).glob(f"{symbol}-{INTERVAL}-2026-12-*.csv"))
    if not dec_files:
        raise FileNotFoundError(f"{symbol}: no December daily CSVs under {DEC_ROOT / symbol}")

    parts: list[pd.DataFrame] = []
    rows_per_file: list[int] = []
    for path in [*hist_files, *dec_files]:
        frame = load_ohlcv(path, INTERVAL)
        frame = frame[["timestamp", "open", "high", "low", "close", "volume"]].copy()
        rows_per_file.append(len(frame))
        parts.append(frame)

    combined = pd.concat(parts, ignore_index=True)
    loaded_rows = len(combined)
    dup_mask = combined["timestamp"].duplicated(keep="last")
    duplicates_removed = int(dup_mask.sum())
    if duplicates_removed:
        combined = combined.loc[~dup_mask]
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

    dec_mask = (ts >= SPLIT_CUT_FRESH).to_numpy()
    dec_positions = np.flatnonzero(dec_mask)
    if len(dec_positions) == 0 or dec_positions[0] == 0:
        boundary_ok = False
    else:
        first_dec_idx = int(dec_positions[0])
        boundary_ok = bool(ts.iloc[first_dec_idx] - ts.iloc[first_dec_idx - 1] == bd.BAR_DELTA)

    info = {
        "symbol": symbol,
        "group": group,
        "history_file_count": len(hist_files),
        "dec_file_count": len(dec_files),
        "source_file_count": len(hist_files) + len(dec_files),
        "source_file_rows": rows_per_file,
        "loaded_rows": loaded_rows,
        "raw_rows": len(combined),
        "duplicates_removed": duplicates_removed,
        "first_ts": pd.Timestamp(ts.iloc[0]),
        "last_ts": pd.Timestamp(ts.iloc[-1]),
        "gap_count": len(gaps),
        "missing_bars": missing_bars,
        "gaps": gaps,
        "nov_dec_boundary_5m_contiguous": boundary_ok,
    }
    return combined, info


# ---------------------------------------------------------------- resampling
def resample_complete(raw5: pd.DataFrame, rule: str, bars_per_bucket: int) -> tuple[pd.DataFrame, dict]:
    indexed = raw5[["timestamp", "open", "high", "low", "close", "volume"]].set_index(
        pd.DatetimeIndex(raw5["timestamp"], name="timestamp")
    )
    resampler = indexed.resample(rule, label="left", closed="left", origin="epoch")
    counts = resampler["close"].count()
    agg = resampler.agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    complete = (counts == bars_per_bucket) & agg["close"].notna()
    kept = agg.loc[complete].copy()
    dropped = int((~complete).sum())
    partial_nonempty = int(((~complete) & (counts > 0)).sum())
    empty = int((counts == 0).sum())
    frame = kept.reset_index()
    frame = frame[["timestamp", "open", "high", "low", "close", "volume"]]
    for col in ("open", "high", "low", "close", "volume"):
        frame[col] = frame[col].astype(np.float64)
    frame = frame.sort_values("timestamp", kind="stable").reset_index(drop=True)
    info = {
        "rule": rule,
        "bars_per_bucket": bars_per_bucket,
        "total_buckets": int(len(counts)),
        "complete_kept": int(complete.sum()),
        "dropped_partial_or_empty": dropped,
        "dropped_partial_nonempty": partial_nonempty,
        "dropped_empty": empty,
    }
    return frame, info


# ---------------------------------------------------------------- MTF block
def build_mtf_features(
    base_frame: pd.DataFrame,
    higher: pd.DataFrame,
    higher_delta: pd.Timedelta,
    columns: tuple[str, ...],
    min_higher_bars: int = 1,
) -> tuple[np.ndarray, bool]:
    out = np.full((len(base_frame), len(columns)), np.nan, dtype=np.float64)
    if higher.empty or len(higher) < min_higher_bars:
        return out, False
    close = higher["close"].astype(float)
    ema20 = close.ewm(span=20, adjust=False, min_periods=20).mean()
    ema50 = close.ewm(span=50, adjust=False, min_periods=50).mean()
    atr_h = average_true_range(higher, 14)
    sma20 = close.rolling(20, min_periods=20).mean()
    std20 = close.rolling(20, min_periods=20).std()
    rsi = relative_strength_index(close, 14) / 100.0
    right = pd.DataFrame(
        {
            "close_time": pd.DatetimeIndex(higher["timestamp"]) + higher_delta,
            columns[0]: (ema20 / ema50).to_numpy(dtype=np.float64),
            columns[1]: (close / ema20 - 1.0).to_numpy(dtype=np.float64),
            columns[2]: (atr_h / close).to_numpy(dtype=np.float64),
            columns[3]: ((close - sma20) / (2.0 * std20)).to_numpy(dtype=np.float64),
            columns[4]: rsi.to_numpy(dtype=np.float64),
        }
    ).replace([np.inf, -np.inf], np.nan)
    left = pd.DataFrame({"timestamp": base_frame["timestamp"].to_numpy()})
    if not left["timestamp"].is_monotonic_increasing:
        raise ValueError("base timestamps must be sorted for merge_asof")
    if not right["close_time"].is_monotonic_increasing:
        raise ValueError("higher-timeframe close_time is not monotonic")
    merged = pd.merge_asof(
        left,
        right,
        left_on="timestamp",
        right_on="close_time",
        direction="backward",
        allow_exact_matches=True,
    )
    for j, name in enumerate(columns):
        out[:, j] = merged[name].to_numpy(dtype=np.float64)
    out[~np.isfinite(out)] = np.nan
    return out, True


# ---------------------------------------------------------------- features+labels
def split_labels(timestamps: pd.Series) -> np.ndarray:
    ts = pd.DatetimeIndex(timestamps)
    split = np.full(len(ts), "dev", dtype=object)
    split[ts >= SPLIT_CUT_REUSE] = "reuse"
    split[ts >= SPLIT_CUT_HOLDOUT] = "holdout"
    split[ts >= SPLIT_CUT_FRESH] = "fresh_dec"
    return split


def compute_dataset_rows(
    symbol: str,
    raw: pd.DataFrame,
    mtf: np.ndarray,
    mtf_columns: tuple[str, ...],
    feature_columns: tuple[str, ...],
    horizon: int,
) -> tuple[dict, dict]:
    n = len(raw)
    feats = build_features(raw, atr_window=ATR_WINDOW)
    expected_38 = tuple(c for c in bd.BUNDLE_42 if c not in bd.BARRIER_PARAM_COLUMNS)
    if tuple(feats.columns) != expected_38:
        raise ValueError(f"{symbol}: build_features columns mismatch expected bundle base-38")
    base_frame = feats.frame
    atr = feats.atr.to_numpy(dtype=np.float64)
    repo32 = base_frame[list(REPO32_COLUMNS)].to_numpy(dtype=np.float64)
    vol = bd.build_vol_regime_features(
        raw["close"].to_numpy(dtype=np.float64),
        base_frame["atr_14_normalized"].to_numpy(dtype=np.float64),
    )
    candle_features = np.column_stack([repo32, mtf, vol])
    if candle_features.shape[1] != len(feature_columns) - len(BARRIER_PARAM_COLUMNS):
        raise AssertionError("feature block width mismatch")
    ohlc = raw[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    feature_ok = (
        bd.finite_mask(candle_features)
        & np.isfinite(atr)
        & (atr > 0.0)
        & np.isfinite(ohlc).all(axis=1)
    )
    warmup_dropped = int(n - feature_ok.sum())

    labelled = fee_aware_labels.labelled_bars(
        raw,
        tp_atr=TP_ATR,
        sl_atr=SL_ATR,
        horizon=horizon,
        atr_window=ATR_WINDOW,
        cost_bps=COST_BPS,
        delta=DELTA,
        side="both",
    )
    long_side = labelled["long"]
    short_side = labelled["short"]

    def side_arrays(side: dict) -> dict[str, np.ndarray]:
        return {
            "label": np.asarray(side["label"], dtype=np.float64),
            "exit_reason": np.asarray(side["exit_reason"], dtype=np.float64),
            "exit_bar": np.asarray(side["exit_bar"], dtype=np.float64),
            "r_gross": np.asarray(side["r_gross"], dtype=np.float64),
            "r_net": np.asarray(side["r_net"], dtype=np.float64),
            "cost_atr": np.asarray(side["cost_atr"], dtype=np.float64),
            "atr_signal": np.asarray(side["atr"], dtype=np.float64),
            "entry_price": np.asarray(side["entry_price"], dtype=np.float64),
        }

    long_arrays = side_arrays(long_side)
    short_arrays = side_arrays(short_side)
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
            & np.isfinite(arrays["entry_price"])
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
    split_all = split_labels(raw["timestamp"])
    split_arr = split_all[src]

    def pick_side(key: str) -> np.ndarray:
        return np.where(is_long, long_arrays[key][src], short_arrays[key][src])

    labels_float = pick_side("label")
    reasons_float = pick_side("exit_reason")
    bars_float = pick_side("exit_bar")
    for name, vals in (("label", labels_float), ("exit_reason", reasons_float)):
        if not np.all(np.isin(vals, (-1.0, 0.0, 1.0))):
            raise ValueError(f"{symbol}: unexpected {name} values")
    if not np.all(np.equal(np.rint(bars_float), bars_float)):
        raise ValueError(f"{symbol}: non-integer exit_bar values")
    if bars_float.min() < 1 or bars_float.max() > horizon:
        raise ValueError(f"{symbol}: exit_bar out of range [{bars_float.min()}, {bars_float.max()}]")
    label_i8 = np.rint(labels_float).astype(np.int8)
    reason_i8 = np.rint(reasons_float).astype(np.int8)
    exit_bar_i8 = np.rint(bars_float).astype(np.int8)

    r_gross = pick_side("r_gross").astype(np.float32)
    r_net = pick_side("r_net").astype(np.float32)
    cost_atr = pick_side("cost_atr").astype(np.float32)
    entry_price = pick_side("entry_price")
    p_star = ((SL_ATR + pick_side("cost_atr")) / (TP_ATR + SL_ATR)).astype(np.float32)

    features_out = candle_features[src].astype(np.float32)
    barrier_vals = {
        "take_profit_atr": np.full(m, TP_ATR, dtype=np.float32),
        "stop_loss_atr": np.full(m, SL_ATR, dtype=np.float32),
        "risk_reward_ratio": np.full(m, RR, dtype=np.float32),
        "direction_sign": direction.astype(np.float32),
    }
    feature_matrix = np.column_stack([features_out, *barrier_vals.values()]).astype(
        np.float32, copy=False
    )
    if feature_matrix.shape[1] != len(feature_columns):
        raise AssertionError("full feature matrix width mismatch")
    if not np.isfinite(feature_matrix).all():
        raise ValueError(f"{symbol}: NaN/Inf remains in output features")
    for arr_name, arr in (
        ("r_gross", r_gross),
        ("r_net", r_net),
        ("cost_atr", cost_atr),
        ("entry_price", entry_price),
        ("p_star", p_star),
    ):
        if not np.isfinite(arr).all():
            raise ValueError(f"{symbol}: NaN/Inf remains in label field {arr_name}")

    ts_values = raw["timestamp"].to_numpy()[src]
    split_counts = {s: int((split_arr == s).sum()) for s in SPLITS}
    label_counts = {
        "1": int((label_i8 == 1).sum()),
        "-1": int((label_i8 == -1).sum()),
        "0": int((label_i8 == 0).sum()),
    }
    arrs = {
        "symbol": np.full(m, symbol, dtype=object),
        "timestamp": pd.DatetimeIndex(ts_values),
        "split": split_arr,
        "close": raw["close"].to_numpy(dtype=np.float64)[src],
        "atr": atr[src],
        "entry_price": entry_price,
        "r_gross": r_gross,
        "cost_atr": cost_atr,
        "r_net": r_net,
        "label": label_i8,
        "exit_bar": exit_bar_i8,
        "p_star": p_star,
        "feature_matrix": feature_matrix,
        "reason_i8": reason_i8,
    }
    stats = {
        "interval_rows": n,
        "warmup_dropped": warmup_dropped,
        "label_nan_dropped_long": label_nan_dropped_long,
        "label_nan_dropped_short": label_nan_dropped_short,
        "long_rows": int(len(idx_long)),
        "short_rows": int(len(idx_short)),
        "rows": int(m),
        "split_rows": split_counts,
        "label_counts": label_counts,
        "sum_r_net": float(r_net.astype(np.float64).sum()),
        "mean_r_net": float(r_net.astype(np.float64).mean()),
        "horizon": horizon,
    }
    return arrs, stats


def table_from_arrays(
    arrs: dict, feature_columns: tuple[str, ...], schema: pa.Schema
) -> pa.Table:
    columns: list[pa.Array] = []
    columns.append(pa.array(arrs["symbol"], type=pa.string()))
    ts = arrs["timestamp"]
    ts_series = pd.Series(ts)
    if ts_series.dt.tz is None:
        ts_series = ts_series.dt.tz_localize("UTC")
    columns.append(pa.array(ts_series, type=pa.timestamp("ns", tz="UTC")))
    columns.append(pa.array(arrs["split"].astype(str), type=pa.string()))
    columns.append(pa.array(arrs["close"], type=pa.float64()))
    columns.append(pa.array(arrs["atr"], type=pa.float64()))
    columns.append(pa.array(arrs["entry_price"], type=pa.float64()))
    columns.append(pa.array(arrs["r_gross"], type=pa.float32()))
    columns.append(pa.array(arrs["cost_atr"], type=pa.float32()))
    columns.append(pa.array(arrs["r_net"], type=pa.float32()))
    columns.append(pa.array(arrs["label"], type=pa.int8()))
    columns.append(pa.array(arrs["exit_bar"], type=pa.int8()))
    columns.append(pa.array(arrs["p_star"], type=pa.float32()))
    fm = arrs["feature_matrix"]
    for j in range(len(feature_columns)):
        columns.append(pa.array(np.ascontiguousarray(fm[:, j]), type=pa.float32()))
    if [f.name for f in schema] != list(output_columns(feature_columns)):
        raise AssertionError("schema mismatch")
    table = pa.Table.from_arrays(columns, schema=schema)
    if table.column_names != list(output_columns(feature_columns)):
        raise AssertionError("table column order mismatch")
    return table


# ---------------------------------------------------------------- verification
def readback_verify(path: Path, feature_columns: tuple[str, ...], horizon: int) -> dict:
    pf = pq.ParquetFile(path)
    metadata_rows = pf.metadata.num_rows
    actual_schema = pf.schema_arrow
    expected_names = list(output_columns(feature_columns))
    if actual_schema.names != expected_names:
        raise ValueError(f"{path.name}: schema names differ from expected")
    cols = [
        "symbol", "timestamp", "split", "label", "exit_bar", "r_net", "r_gross",
        "cost_atr", "p_star", "atr", "entry_price", "direction_sign",
    ]
    table = pq.read_table(path, columns=cols)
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
        raise ValueError(f"{path.name}: NaT timestamps")
    if not np.isin(df["split"].to_numpy(), list(SPLITS)).all():
        raise ValueError(f"{path.name}: unexpected split values")
    if not np.isin(df["label"].to_numpy(), (-1, 0, 1)).all():
        raise ValueError(f"{path.name}: unexpected label values")
    if (df["exit_bar"].to_numpy() < 1).any() or (df["exit_bar"].to_numpy() > horizon).any():
        raise ValueError(f"{path.name}: exit_bar out of range [1, {horizon}]")
    for name in ("r_net", "r_gross", "cost_atr", "p_star", "atr", "entry_price"):
        if not np.isfinite(df[name].to_numpy(dtype=np.float64)).all():
            raise ValueError(f"{path.name}: non-finite {name}")
    expected_pstar = (SL_ATR + df["cost_atr"].to_numpy(dtype=np.float64)) / (TP_ATR + SL_ATR)
    if not np.allclose(df["p_star"].to_numpy(dtype=np.float64), expected_pstar, atol=5e-6):
        raise ValueError(f"{path.name}: p_star formula mismatch")
    if not np.isin(df["direction_sign"].to_numpy(), (-1.0, 1.0)).all():
        raise ValueError(f"{path.name}: direction_sign values not in {-1, +1}")
    if df.duplicated(subset=["symbol", "timestamp", "direction_sign"]).any():
        raise ValueError(f"{path.name}: duplicate (symbol, timestamp, direction_sign) rows")
    for sym, group in df.groupby("symbol", sort=False):
        dirs = group["direction_sign"].to_numpy()
        if dirs[0] != 1.0 or dirs[-1] != -1.0:
            raise ValueError(f"{path.name}/{sym}: expected long block then short block")
        if int(np.count_nonzero(dirs[1:] != dirs[:-1])) != 1:
            raise ValueError(f"{path.name}/{sym}: expected exactly one long->short transition")
        for sign, sub in group.groupby("direction_sign", sort=False):
            if not sub["timestamp"].is_monotonic_increasing:
                raise ValueError(f"{path.name}/{sym}/{sign}: timestamps not ascending")

    ts = df["timestamp"]
    sp = df["split"].to_numpy()
    if ((sp == "dev") & (ts >= SPLIT_CUT_REUSE).to_numpy()).any():
        raise ValueError(f"{path.name}: dev split boundary violation")
    if ((sp == "reuse") & ((ts < SPLIT_CUT_REUSE) | (ts >= SPLIT_CUT_HOLDOUT)).to_numpy()).any():
        raise ValueError(f"{path.name}: reuse split boundary violation")
    if ((sp == "holdout") & ((ts < SPLIT_CUT_HOLDOUT) | (ts >= SPLIT_CUT_FRESH)).to_numpy()).any():
        raise ValueError(f"{path.name}: holdout split boundary violation")
    if ((sp == "fresh_dec") & (ts < SPLIT_CUT_FRESH).to_numpy()).any():
        raise ValueError(f"{path.name}: fresh_dec split boundary violation")

    summary = {
        "path": path,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "rows": int(len(df)),
        "metadata_rows": int(metadata_rows),
        "columns": len(expected_names),
        "splits": {s: int((sp == s).sum()) for s in SPLITS},
        "symbols": sorted(df["symbol"].unique().tolist()),
        "min_ts": pd.Timestamp(ts.min()),
        "max_ts": pd.Timestamp(ts.max()),
    }
    return summary, df


def aggregate_stats(df: pd.DataFrame, horizon: int) -> dict:
    stats: dict = {}
    split_values = df["split"].to_numpy()
    labels_all = df["label"].to_numpy()
    r_net_all = df["r_net"].to_numpy(dtype=np.float64)
    r_gross_all = df["r_gross"].to_numpy(dtype=np.float64)
    dir_all = df["direction_sign"].to_numpy()
    exit_all = df["exit_bar"].to_numpy(dtype=np.float64)
    for split in SPLITS:
        mask = split_values == split
        n = int(mask.sum())
        labs = labels_all[mask]
        stats[split] = {
            "rows": n,
            "long": int((dir_all[mask] > 0).sum()),
            "short": int((dir_all[mask] < 0).sum()),
            "label_1": int((labs == 1).sum()),
            "label_m1": int((labs == -1).sum()),
            "label_0": int((labs == 0).sum()),
            "rate_1": float((labs == 1).mean()) if n else 0.0,
            "rate_m1": float((labs == -1).mean()) if n else 0.0,
            "rate_0": float((labs == 0).mean()) if n else 0.0,
            "mean_r_net": float(r_net_all[mask].mean()) if n else 0.0,
            "mean_r_gross": float(r_gross_all[mask].mean()) if n else 0.0,
            "exit_bar_mean": float(exit_all[mask].mean()) if n else 0.0,
        }
    return stats


def aggregate_by_symbol(df: pd.DataFrame) -> dict[str, dict]:
    out: dict[str, dict] = {}
    symbol_values = df["symbol"].to_numpy()
    split_values = df["split"].to_numpy()
    label_values = df["label"].to_numpy()
    r_net_values = df["r_net"].to_numpy(dtype=np.float64)
    direction_values = df["direction_sign"].to_numpy()
    exit_values = df["exit_bar"].to_numpy(dtype=np.float64)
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
            "exit_bar_mean": float(exit_values[mask].mean()) if n else 0.0,
        }
    return out


# ---------------------------------------------------------------- formatting
def fmt_num(value: float) -> str:
    if value == 0.0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-4:
        return f"{value:.6e}"
    return f"{value:.6f}"


def fmt_ts(value: pd.Timestamp) -> str:
    return pd.Timestamp(value).tz_convert("UTC").isoformat()


def fmt_pct(value: float) -> str:
    return f"{value * 100.0:.3f}%"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the E19 1h and 4h fee-aware modelling datasets")
    parser.add_argument("--compression", default="snappy")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    args = parser.parse_args()

    started = time.perf_counter()
    generated_at = datetime.now(timezone.utc)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    for path in (PATH_1H, PATH_4H):
        if path.exists():
            path.unlink()

    schema_1h = build_schema(FEATURE_1H)
    schema_4h = build_schema(FEATURE_4H)
    if len(FEATURE_1H) != 45 or len(FEATURE_4H) != 45:
        raise ValueError(f"expected 45 features, got {len(FEATURE_1H)}/{len(FEATURE_4H)}")

    writer_1h = pq.ParquetWriter(PATH_1H, schema_1h, compression=args.compression)
    writer_4h = pq.ParquetWriter(PATH_4H, schema_4h, compression=args.compression)
    symbol_infos: list[dict] = []
    written_1h = 0
    written_4h = 0
    try:
        for symbol in ALL_SYMBOLS:
            t0 = time.perf_counter()
            group = SYMBOL_GROUPS[symbol]
            raw5, info5 = load_full_series(symbol, group)
            h1, info1 = resample_complete(raw5, "1h", 12)
            h4, info4 = resample_complete(raw5, "4h", 48)
            d1, info_d = resample_complete(raw5, "1D", 288)

            mtf_1h, mtf4_ok = build_mtf_features(
                h1, h4, pd.Timedelta(hours=4), MTF_4H_COLUMNS, min_higher_bars=1
            )
            mtf_4h, mtf1d_ok = build_mtf_features(
                h4, d1, pd.Timedelta(days=1), MTF_1D_COLUMNS, min_higher_bars=60
            )

            arrs_1h, stats_1h = compute_dataset_rows(
                symbol, h1, mtf_1h, MTF_4H_COLUMNS, FEATURE_1H, HORIZON_1H
            )
            arrs_4h, stats_4h = compute_dataset_rows(
                symbol, h4, mtf_4h, MTF_1D_COLUMNS, FEATURE_4H, HORIZON_4H
            )

            table_1h = table_from_arrays(arrs_1h, FEATURE_1H, schema_1h)
            table_4h = table_from_arrays(arrs_4h, FEATURE_4H, schema_4h)
            writer_1h.write_table(table_1h, row_group_size=150_000)
            writer_4h.write_table(table_4h, row_group_size=50_000)
            written_1h += table_1h.num_rows
            written_4h += table_4h.num_rows

            info = {
                **info5,
                "five_min_rows": len(raw5),
                "resample_1h": info1,
                "resample_4h": info4,
                "resample_1d": info_d,
                "mtf_4h_available": mtf4_ok,
                "mtf_1d_available": mtf1d_ok,
                "mtf_1d_bars": len(d1),
                "stats_1h": stats_1h,
                "stats_4h": stats_4h,
                "elapsed_s": time.perf_counter() - t0,
            }
            symbol_infos.append(info)
            print(
                f"[{symbol}] 5m={len(raw5):,} 1h={len(h1):,} (5m/12={len(raw5)/12:,.1f}) "
                f"4h={len(h4):,} (5m/48={len(raw5)/48:,.1f}) "
                f"drop1h={info1['dropped_partial_or_empty']} drop4h={info4['dropped_partial_or_empty']} "
                f"rows1h={stats_1h['rows']:,} rows4h={stats_4h['rows']:,} "
                f"fresh1h={stats_1h['split_rows']['fresh_dec']:,} fresh4h={stats_4h['split_rows']['fresh_dec']:,} "
                f"t={info['elapsed_s']:.1f}s",
                flush=True,
            )
            del raw5, h1, h4, d1, mtf_1h, mtf_4h, arrs_1h, arrs_4h, table_1h, table_4h
            gc.collect()
    finally:
        writer_1h.close()
        writer_4h.close()

    for label, path, expected_rows in (("1h", PATH_1H, written_1h), ("4h", PATH_4H, written_4h)):
        meta = pq.ParquetFile(path).metadata
        if meta.num_rows != expected_rows:
            raise AssertionError(f"{label}: parquet rows {meta.num_rows} != written {expected_rows}")

    # Readback verification, one dataset at a time.
    summaries: dict[str, dict] = {}
    pooled: dict[str, dict] = {}
    by_symbol: dict[str, dict] = {}
    for label, path, feature_columns, horizon in (
        ("1h", PATH_1H, FEATURE_1H, HORIZON_1H),
        ("4h", PATH_4H, FEATURE_4H, HORIZON_4H),
    ):
        summary, df = readback_verify(path, feature_columns, horizon)
        summaries[label] = summary
        pooled[label] = aggregate_stats(df, horizon)
        by_symbol[label] = aggregate_by_symbol(df)
        del df
        for info in symbol_infos:
            sym = info["symbol"]
            stats = info["stats_1h"] if label == "1h" else info["stats_4h"]
            stored = by_symbol[label][sym]
            if stored["rows"] != stats["rows"]:
                raise AssertionError(f"{label}/{sym}: readback rows != built rows")
            if stored["split_rows"] != stats["split_rows"]:
                raise AssertionError(f"{label}/{sym}: split rows mismatch")
            stored_counts = {
                "1": stored["label_1"],
                "-1": stored["label_m1"],
                "0": stored["label_0"],
            }
            if stored_counts != stats["label_counts"]:
                raise AssertionError(f"{label}/{sym}: label counts mismatch")
            if not np.isclose(stored["mean_r_net"] * stored["rows"], stats["sum_r_net"], atol=1e-2):
                raise AssertionError(f"{label}/{sym}: r_net sum mismatch")
        print(
            f"[verify {label}] rows={summary['rows']:,} columns={summary['columns']} "
            f"bytes={summary['bytes']:,} sha256={summary['sha256']} splits={summary['splits']}",
            flush=True,
        )

    # Dataset-level sanity.
    for label, feature_columns, horizon in (
        ("1h", FEATURE_1H, HORIZON_1H),
        ("4h", FEATURE_4H, HORIZON_4H),
    ):
        total = summaries[label]["rows"]
        for split in SPLITS:
            if pooled[label][split]["rows"] <= 0:
                raise ValueError(f"{label}: split {split} has no rows")
            for key in ("label_1", "label_m1", "label_0"):
                if pooled[label][split][key] <= 0:
                    raise ValueError(f"{label}: split {split} missing {key}")
        if sum(pooled[label][s]["rows"] for s in SPLITS) != total:
            raise AssertionError(f"{label}: split rows do not sum to total")
        if len(summaries[label]["symbols"]) != 19:
            raise ValueError(f"{label}: expected 19 symbols, got {len(summaries[label]['symbols'])}")
        if summaries[label]["splits"]["fresh_dec"] <= 0:
            raise ValueError(f"{label}: empty fresh_dec split")
        for sym in ALL_SYMBOLS:
            if by_symbol[label][sym]["split_rows"]["fresh_dec"] <= 0:
                raise ValueError(f"{label}/{sym}: no fresh_dec rows")
        # Feature finiteness and non-constancy (barrier constants excepted) from stored file.
        feat_table = pq.read_table(summaries[label]["path"], columns=list(feature_columns))
        for i, name in enumerate(feature_columns):
            vals = feat_table.column(i).to_numpy(zero_copy_only=False).astype(np.float64)
            if not np.isfinite(vals).all():
                raise ValueError(f"{label}: feature {name} contains NaN/Inf in stored file")
            if name in ("take_profit_atr", "stop_loss_atr", "risk_reward_ratio", "direction_sign"):
                continue
            if float(vals.std()) == 0.0:
                raise ValueError(f"{label}: feature {name} is frozen (std=0)")
        del feat_table

    # Fresh December coverage check.
    fresh_missing = [
        label
        for label in ("1h", "4h")
        for sym in ALL_SYMBOLS
        if by_symbol[label][sym]["split_rows"]["fresh_dec"] <= 0
    ]
    if fresh_missing:
        raise ValueError(f"fresh_dec missing for: {fresh_missing}")

    # Reconciliation: candle counts vs 5m/12 and 5m/48.
    recon_rows = []
    for info in symbol_infos:
        n5 = info["five_min_rows"]
        c1 = info["resample_1h"]["complete_kept"]
        c4 = info["resample_4h"]["complete_kept"]
        recon_rows.append(
            {
                "symbol": info["symbol"],
                "group": info["group"],
                "five_min_rows": n5,
                "one_h_candles": c1,
                "expected_1h_floor": n5 // 12,
                "one_h_dropped_buckets": info["resample_1h"]["dropped_partial_or_empty"],
                "four_h_candles": c4,
                "expected_4h_floor": n5 // 48,
                "four_h_dropped_buckets": info["resample_4h"]["dropped_partial_or_empty"],
                "gap_count": info["gap_count"],
                "missing_5m_bars": info["missing_bars"],
                "first_ts": info["first_ts"],
                "last_ts": info["last_ts"],
            }
        )
        if c1 > n5 // 12 or c4 > n5 // 48:
            raise AssertionError(f"{info['symbol']}: complete buckets exceed 5m/bar count")

    total_rows = {label: summaries[label]["rows"] for label in ("1h", "4h")}
    elapsed = time.perf_counter() - started

    # ----------------------------- Manifest -----------------------------
    manifest_path = args.manifest
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    lines.append("# E19 1h and 4h fee-aware modelling datasets manifest")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{generated_at.isoformat()}`")
    lines.append("- Script: `src/signal-ml/research_lab/experiments/e19_build_datasets.py`")
    lines.append(
        "- Symbols: 19 — 7 majors ("
        + ", ".join(f"`{s}`" for s in MAJOR_SYMBOLS)
        + ") + 12 alts ("
        + ", ".join(f"`{s}`" for s in ALT_SYMBOLS)
        + ")"
    )
    lines.append(
        "- 5m sources per symbol: base CSV (`data/{SYMBOL}_5m.csv`) for majors + monthly extension "
        "`data/incoming_2026-12/5m_ext/{SYMBOL}/{SYMBOL}-5m-YYYY-MM.csv` (majors 2026-09..11; alts all "
        "listed 2025-01..2026-11) + December daily CSVs "
        "`data/incoming_2026-12/5m_daily_dec/{SYMBOL}/{SYMBOL}-5m-2026-12-DD.csv` (2026-12-01..26, all 19). "
        "Concatenated chronologically, overlaps deduped keep-last, gaps reported below."
    )
    lines.append(
        "- Resampling: 1h = 12 five-minute bars per bucket, 4h = 48 bars, 1d (MTF source only) = 288 bars; "
        "`resample(..., label='left', closed='left', origin='epoch')`; open=first, high=max, low=min, "
        "close=last, volume=sum; only buckets with exactly the required 5m bar count are kept, partial/empty "
        "buckets are dropped and counted."
    )
    lines.append(
        "- Features per dataset: 32 deduped repo candle features (`build_features`, atr_window=14, six "
        "`momentum_*` duplicates dropped) + 5 closed-candle MTF cols + 4 vol-regime cols + 4 barrier/request "
        "cols = **45** features (same count as E15; `direction_sign` is the last feature column)."
    )
    lines.append(
        "- 1h dataset MTF block (`mtf_4h_*`): computed on complete 4h bars (48/48 5m bars) from the same 5m "
        "series and joined backward on `close_time = 4h bar open + 4h <= timestamp`; cols "
        "`mtf_4h_ema_ratio`=EMA20/EMA50 of 4h close, `mtf_4h_close_vs_ema20`=close/EMA20-1, "
        "`mtf_4h_atr_norm`=ATR14(4h)/close, `mtf_4h_bb_pos`=(close-SMA20)/(2*std20), "
        "`mtf_4h_rsi14`=RSI14(4h)/100."
    )
    lines.append(
        "- 4h dataset MTF block (`mtf_1d_*`): same 5 definitions computed on complete daily bars (288/288 5m "
        "bars), joined backward on `close_time = day open + 1d <= timestamp`, used only when at least 60 "
        "complete daily bars exist (all 19 symbols qualify; daily complete-bar counts are listed below)."
    )
    lines.append(
        "- Vol-regime block (4) uses the SAME definitions and BAR COUNTS as E15: `vol_ratio_24_288` = "
        "std(log return, 24)/std(log return, 288); `atr_pct_rank_720` = causal rolling percentile rank "
        "(`<=` tie rule) of `atr_14_normalized` over the last 720 bars; `semivar_skew_24` = "
        "(RS+ - RS-)/(RS+ + RS-) over 24 bars; `volnorm_ret_24` = sum(last 24 log returns)/(std(log return, "
        "288)*sqrt(24)). The counts are bars, not wall-clock: at 1h 24/288/720 bars = 24h/12d/30d, while at "
        "4h they = 4d/48d/120d."
    )
    lines.append(
        "- Barrier/request columns (4): `take_profit_atr`=2.0, `stop_loss_atr`=1.0, `risk_reward_ratio`=2.0, "
        "`direction_sign`=+1 long / -1 short; both sides emitted per candle (long block then short block per symbol)."
    )
    lines.append(
        "- Labels (`fee_aware_labels.labelled_bars`): tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, "
        "delta=0.0; next-bar-open entry, adverse-first same-bar ties, timeout marked to market; "
        "`p_star = (1.0 + cost_atr)/3.0`; entry_price is the next bar's open returned by the labeller; "
        "warm-up rows with NaN/Inf features and rows with NaN labels (last `horizon` bars) are dropped."
    )
    lines.append(
        f"- Label horizons: 1h dataset horizon=**{HORIZON_1H}** bars (24h max hold); 4h dataset "
        f"horizon=**{HORIZON_4H}** bars (48h max hold)."
    )
    lines.append(
        "- Splits by timestamp: `dev` < 2026-01-01; `reuse` 2026-01-01..2026-08-31; `holdout` "
        "2026-09-01..2026-11-30; `fresh_dec` >= 2026-12-01 (December 2026 fresh vintage)."
    )
    lines.append("")
    lines.append("## Output artifacts")
    lines.append("")
    lines.append("| Dataset | Path | SHA-256 | Size (bytes) | Rows | Columns |")
    lines.append("|---|---|---|---:|---:|---:|")
    for label in ("1h", "4h"):
        s = summaries[label]
        lines.append(
            f"| {label} | `{s['path'].relative_to(REPO_ROOT).as_posix()}` | `{s['sha256']}` | "
            f"{s['bytes']:,} | {s['rows']:,} | {s['columns']} |"
        )
    lines.append("")
    lines.append("## Schema")
    lines.append("")
    lines.append(
        "Columns per file: `symbol`, `timestamp` (timestamp[ns, UTC]), `split`, `close`/`atr`/`entry_price` "
        "(float64), `r_gross`/`cost_atr`/`r_net`/`p_star` (float32), `label`/`exit_bar` (int8), followed by "
        "the 45 feature columns (float32)."
    )
    lines.append("")
    lines.append("## Feature columns (45)")
    lines.append("")
    lines.append("### 1h dataset features")
    lines.append("")
    lines.append(", ".join(f"`{c}`" for c in FEATURE_1H))
    lines.append("")
    lines.append("### 4h dataset features")
    lines.append("")
    lines.append(", ".join(f"`{c}`" for c in FEATURE_4H))
    lines.append("")

    for label, feature_columns in (("1h", FEATURE_1H), ("4h", FEATURE_4H)):
        horizon = HORIZON_1H if label == "1h" else HORIZON_4H
        s = summaries[label]
        lines.append(f"## Dataset {label}: split totals and label distribution")
        lines.append("")
        lines.append(f"- Date range: `{fmt_ts(s['min_ts'])}` → `{fmt_ts(s['max_ts'])}`; rows: **{s['rows']:,}**")
        lines.append("")
        lines.append(
            "| Split | Rows | Share | Long | Short | +1 count | +1 rate | -1 count | -1 rate | "
            "0 count | 0 rate | Mean r_gross | Mean r_net | Mean exit_bar |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for split in SPLITS:
            st = pooled[label][split]
            share = st["rows"] / s["rows"] if s["rows"] else 0.0
            lines.append(
                f"| {split} | {st['rows']:,} | {fmt_pct(share)} | {st['long']:,} | {st['short']:,} | "
                f"{st['label_1']:,} | {fmt_pct(st['rate_1'])} | {st['label_m1']:,} | "
                f"{fmt_pct(st['rate_m1'])} | {st['label_0']:,} | {fmt_pct(st['rate_0'])} | "
                f"{fmt_num(st['mean_r_gross'])} | {fmt_num(st['mean_r_net'])} | "
                f"{fmt_num(st['exit_bar_mean'])} |"
            )
        lines.append("")
        lines.append(f"### Dataset {label}: rows per symbol and split, label rates, mean r_net")
        lines.append("")
        lines.append(
            "| Symbol | Group | Rows | dev | reuse | holdout | fresh_dec | +1 rate | -1 rate | 0 rate | "
            "Mean r_net | Mean exit_bar |"
        )
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for sym in ALL_SYMBOLS:
            st = by_symbol[label][sym]
            lines.append(
                f"| {sym} | {SYMBOL_GROUPS[sym]} | {st['rows']:,} | {st['split_rows']['dev']:,} | "
                f"{st['split_rows']['reuse']:,} | {st['split_rows']['holdout']:,} | "
                f"{st['split_rows']['fresh_dec']:,} | {fmt_pct(st['rate_1'])} | {fmt_pct(st['rate_m1'])} | "
                f"{fmt_pct(st['rate_0'])} | {fmt_num(st['mean_r_net'])} | "
                f"{fmt_num(st['exit_bar_mean'])} |"
            )
        lines.append("")

    lines.append("## Candle-count reconciliation (5m vs 1h/4h) and dropped buckets")
    lines.append("")
    lines.append(
        "| Symbol | Group | 5m rows | 1h candles | 5m/12 | 1h buckets dropped | 4h candles | 5m/48 | "
        "4h buckets dropped | 1d complete bars | Gaps | Missing 5m bars |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for info in symbol_infos:
        n5 = info["five_min_rows"]
        lines.append(
            f"| {info['symbol']} | {info['group']} | {n5:,} | "
            f"{info['resample_1h']['complete_kept']:,} | {n5 / 12:,.1f} | "
            f"{info['resample_1h']['dropped_partial_or_empty']:,} | "
            f"{info['resample_4h']['complete_kept']:,} | {n5 / 48:,.1f} | "
            f"{info['resample_4h']['dropped_partial_or_empty']:,} | "
            f"{info['resample_1d']['complete_kept']:,} | {info['gap_count']} | {info['missing_bars']:,} |"
        )
    lines.append(
        "| **total** | — | "
        + f"{sum(i['five_min_rows'] for i in symbol_infos):,} | "
        + f"{sum(i['resample_1h']['complete_kept'] for i in symbol_infos):,} | "
        + f"{sum(i['five_min_rows'] for i in symbol_infos) / 12:,.1f} | "
        + f"{sum(i['resample_1h']['dropped_partial_or_empty'] for i in symbol_infos):,} | "
        + f"{sum(i['resample_4h']['complete_kept'] for i in symbol_infos):,} | "
        + f"{sum(i['five_min_rows'] for i in symbol_infos) / 48:,.1f} | "
        + f"{sum(i['resample_4h']['dropped_partial_or_empty'] for i in symbol_infos):,} | "
        + f"{sum(i['resample_1d']['complete_kept'] for i in symbol_infos):,} | "
        + f"{sum(i['gap_count'] for i in symbol_infos)} | "
        + f"{sum(i['missing_bars'] for i in symbol_infos):,} |"
    )
    lines.append("")
    lines.append(
        f"- 1h dataset: complete buckets kept = {sum(i['resample_1h']['complete_kept'] for i in symbol_infos):,}; "
        f"partial/empty buckets dropped = {sum(i['resample_1h']['dropped_partial_or_empty'] for i in symbol_infos):,} "
        f"(of which non-empty partial = {sum(i['resample_1h']['dropped_partial_nonempty'] for i in symbol_infos):,})."
    )
    lines.append(
        f"- 4h dataset: complete buckets kept = {sum(i['resample_4h']['complete_kept'] for i in symbol_infos):,}; "
        f"partial/empty buckets dropped = {sum(i['resample_4h']['dropped_partial_or_empty'] for i in symbol_infos):,} "
        f"(of which non-empty partial = {sum(i['resample_4h']['dropped_partial_nonempty'] for i in symbol_infos):,})."
    )
    lines.append("")

    lines.append("## Per-symbol 5m funnel and gaps")
    lines.append("")
    lines.append(
        "| Symbol | Group | Files | 5m raw rows | Deduped overlaps | First 5m ts | Last 5m ts | "
        "Gap segments | Missing 5m bars | Warm-up dropped 1h/4h | Label-NaN dropped 1h L/S | "
        "Label-NaN dropped 4h L/S |"
    )
    lines.append("|---|---|---:|---:|---:|---|---|---:|---:|---|---|---|")
    for info in symbol_infos:
        s1, s4 = info["stats_1h"], info["stats_4h"]
        lines.append(
            f"| {info['symbol']} | {info['group']} | {info['source_file_count']} | "
            f"{info['raw_rows']:,} | {info['duplicates_removed']:,} | `{fmt_ts(info['first_ts'])}` | "
            f"`{fmt_ts(info['last_ts'])}` | {info['gap_count']} | {info['missing_bars']:,} | "
            f"{s1['warmup_dropped']:,}/{s4['warmup_dropped']:,} | "
            f"{s1['label_nan_dropped_long']:,}/{s1['label_nan_dropped_short']:,} | "
            f"{s4['label_nan_dropped_long']:,}/{s4['label_nan_dropped_short']:,} |"
        )
    lines.append("")
    lines.append("### Gap detail (5m series, all three sources concatenated)")
    lines.append("")
    for info in symbol_infos:
        if info["gap_count"] == 0:
            lines.append(
                f"- {info['symbol']}: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous="
                f"{info['nov_dec_boundary_5m_contiguous']})."
            )
        else:
            segs = info["gaps"]
            shown = segs[:10]
            parts = [
                f"{fmt_ts(left)} → {fmt_ts(right)} ({miss:,} missing 5m bars)"
                for left, right, miss in shown
            ]
            extra = "" if len(segs) <= 10 else f"; ... {len(segs) - 10} more segments"
            lines.append(
                f"- {info['symbol']}: {info['gap_count']} gap(s), {info['missing_bars']:,} missing 5m bars: "
                + "; ".join(parts)
                + extra
                + f" (Nov→Dec boundary contiguous={info['nov_dec_boundary_5m_contiguous']})."
            )
    lines.append("")
    lines.append("## Fresh December 2026 coverage")
    lines.append("")
    for label in ("1h", "4h"):
        total_fresh = pooled[label]["fresh_dec"]["rows"]
        lines.append(
            f"- {label}: fresh_dec rows = **{total_fresh:,}** across 19 symbols; per-symbol: "
            + ", ".join(f"{sym}:{by_symbol[label][sym]['split_rows']['fresh_dec']:,}" for sym in ALL_SYMBOLS)
        )
    lines.append(
        "- Every symbol has fresh_dec rows in both datasets: PASS"
    )
    lines.append("")
    lines.append("## Sanity checks (asserted by script)")
    lines.append("")
    lines.append("- Source 5m series deduplicated (keep-last), sorted, gaps reported: PASS")
    lines.append("- Resampled buckets kept only when exact 12/48/288 5m-bar count; partial/empty counted: PASS")
    lines.append("- Output schema, dtypes, timestamp UTC, no NaT: PASS")
    lines.append("- No duplicate (symbol, timestamp, direction_sign); long block then short block; timestamps ascending: PASS")
    lines.append("- No NaN/Inf in any of the 45 features or stored outcome fields: PASS")
    lines.append("- label in {-1,0,1}; exit_bar in [1, horizon]; p_star == (1+cost_atr)/3; entry_price finite: PASS")
    lines.append("- Split boundary checks (dev/reuse/holdout/fresh_dec timestamp windows): PASS")
    lines.append("- Per-symbol rows, split rows and label counts reconcile against parquet readback: PASS")
    lines.append("- All four splits populated; every symbol has fresh_dec rows in both datasets: PASS")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append(
        "- Majors' 5m history has a gap 2026-08-26 → 2026-09-01 (base CSV ends before extension); complete "
        "resampled buckets are only built from buckets with the exact bar count, so partial buckets around "
        "the gap are among the dropped buckets above. No data is bridged or fabricated."
    )
    lines.append(
        "- Label right edge: the final horizon bars (24 at 1h, 12 at 4h) per symbol have NaN labels and are "
        "dropped (counted above), matching the fee-aware labeller contract."
    )
    lines.append(
        "- Row ordering: symbol-major (majors then alts), within each symbol all long rows then all short "
        "rows, each ascending by timestamp."
    )
    lines.append(
        "- Vol-regime bar counts 24/288/720 represent different wall-clock durations at 1h vs 4h (see above)."
    )
    lines.append("")
    lines.append(f"- Build elapsed seconds: {elapsed:.2f}")
    lines.append("")
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ----------------------------- Stdout report -----------------------------
    print("", flush=True)
    print(f"Manifest written: {manifest_path}", flush=True)
    for label in ("1h", "4h"):
        s = summaries[label]
        print(
            f"{label} parquet: {s['path']} rows={s['rows']:,} bytes={s['bytes']:,} "
            f"sha256={s['sha256']} elapsed={elapsed:.2f}s",
            flush=True,
        )
    print("Per-symbol candle reconciliation (5m rows -> 1h vs 5m/12, 4h vs 5m/48):", flush=True)
    for row in recon_rows:
        print(
            f"  {row['symbol']:<10} 5m={row['five_min_rows']:>8,} | 1h={row['one_h_candles']:>7,} "
            f"(5m/12={row['expected_1h_floor']:>7,}, dropped_buckets={row['one_h_dropped_buckets']:>3}) | "
            f"4h={row['four_h_candles']:>6,} (5m/48={row['expected_4h_floor']:>6,}, "
            f"dropped_buckets={row['four_h_dropped_buckets']:>3}) | gaps={row['gap_count']} "
            f"missing5m={row['missing_5m_bars']:,}",
            flush=True,
        )
    for label in ("1h", "4h"):
        print(f"{label} label distribution by split (both sides pooled):", flush=True)
        for split in SPLITS:
            st = pooled[label][split]
            print(
                f"  {split:<9} rows={st['rows']:>9,} +1={st['rate_1']:.4f} -1={st['rate_m1']:.4f} "
                f"0={st['rate_0']:.4f} mean_r_net={st['mean_r_net']:.6f} "
                f"mean_exit_bar={st['exit_bar_mean']:.3f}",
                flush=True,
            )
        print(
            f"  fresh_dec per symbol: "
            + ", ".join(f"{sym}:{by_symbol[label][sym]['split_rows']['fresh_dec']:,}" for sym in ALL_SYMBOLS),
            flush=True,
        )
    print(f"All checks PASS | total runtime {elapsed:.2f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
