"""Build the pooled 7-symbol 5m feature panel and its manifest.

For each major USDT 5m CSV in ``src/signal-ml/data`` this script:

1. Loads and validates the OHLCV candles with the repo loader.
2. Rebuilds the 38 candle-derived features with the repo's ``build_features``
   (atr_window=14, the value recorded in the served bundle metadata).
3. Appends the four barrier-feature columns the served 5m bundle expects, in
   the exact bundle order (``take_profit_atr``, ``stop_loss_atr``,
   ``risk_reward_ratio``, ``direction_sign``). These four are request
   parameters at serving/training-variant time rather than candle-derived, so
   the one-row-per-candle panel fixes them to the 5m baseline bracket from
   ``config_5m.toml`` / ``artifacts_5m/models/metadata.json``:
   TP=1.5 ATR, SL=1.0 ATR, RR=1.5, direction_sign=+1 (long). Downstream
   experiment code that samples barrier variants must overwrite them.
4. Keeps raw open/high/low/close and the builder's ATR alongside the features
   so labels can be computed later.
5. Drops warm-up rows (NaN features) and records the counts.
6. Writes ``research_lab/artifacts/panel_5m_7sym.parquet`` (float32 features)
   and ``docs/model/dataset_5m_manifest.md``.

Feature order authority: the served bundle's feature list stored in
``artifacts/models/_pooled_5m.metadata.json`` (read at runtime). If that file
is unavailable the script falls back to ``build_features`` column order plus
``labeling.BARRIER_FEATURE_COLUMNS`` and says so in the manifest.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

SIGNAL_ML = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(SIGNAL_ML / "src") not in sys.path:
    sys.path.insert(0, str(SIGNAL_ML / "src"))

from crypto_signal.data import load_ohlcv  # noqa: E402
from crypto_signal.features import WARMUP_COLUMNS, build_features  # noqa: E402
from crypto_signal.labeling import BARRIER_FEATURE_COLUMNS  # noqa: E402

DATA_DIR = SIGNAL_ML / "data"
BUNDLE_METADATA_PATH = SIGNAL_ML / "artifacts/models/_pooled_5m.metadata.json"
PANEL_PATH = SIGNAL_ML / "research_lab/artifacts/panel_5m_7sym.parquet"
MANIFEST_PATH = REPO_ROOT / "docs/model/dataset_5m_manifest.md"

MAJOR_SYMBOLS: tuple[str, ...] = (
    "ADAUSDT",
    "BNBUSDT",
    "BTCUSDT",
    "DOGEUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
)
INTERVAL = "5m"
ATR_WINDOW = 14

# Served 5m baseline bracket (config_5m.toml defaults / artifacts_5m metadata).
BASELINE_BARRIER_FEATURES: dict[str, float] = {
    "take_profit_atr": 1.5,
    "stop_loss_atr": 1.0,
    "risk_reward_ratio": 1.5,
    "direction_sign": 1.0,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_csv_rows(path: Path) -> int:
    """Physical data rows in the CSV (header excluded), for loader drop accounting."""
    with path.open("rb") as handle:
        return max(0, sum(1 for _ in handle) - 1)


def resolve_feature_order(base_columns: tuple[str, ...]) -> tuple[list[str], str]:
    """Confirm the served bundle's 42-column order, or fall back with an explicit note."""
    fallback = list(base_columns) + list(BARRIER_FEATURE_COLUMNS)
    if BUNDLE_METADATA_PATH.is_file():
        try:
            metadata = json.loads(BUNDLE_METADATA_PATH.read_text(encoding="utf-8"))
            bundle_columns = metadata.get("feature_columns")
            if isinstance(bundle_columns, list) and bundle_columns:
                bundle_columns = [str(c) for c in bundle_columns]
                if bundle_columns != fallback:
                    raise ValueError(
                        "bundle feature_columns disagree with build_features + BARRIER_FEATURE_COLUMNS: "
                        f"bundle={bundle_columns} vs rebuilt={fallback}"
                    )
                authority = (
                    f"bundle metadata `{BUNDLE_METADATA_PATH.relative_to(REPO_ROOT)}` "
                    f"(sha256 `{sha256_file(BUNDLE_METADATA_PATH)}`), confirmed equal to "
                    "`build_features` output + `labeling.BARRIER_FEATURE_COLUMNS`"
                )
                return bundle_columns, authority
        except Exception as error:  # noqa: BLE001 - documented fallback path
            authority = (
                f"bundle metadata unreadable ({error}); fell back to repo feature code "
                "(`build_features` + `labeling.BARRIER_FEATURE_COLUMNS`)"
            )
            return fallback, authority
    authority = (
        f"bundle metadata `{BUNDLE_METADATA_PATH.relative_to(REPO_ROOT)}` not found; "
        "fell back to repo feature code (`build_features` + `labeling.BARRIER_FEATURE_COLUMNS`)"
    )
    return fallback, authority


def sanity_symbol(
    symbol: str,
    raw: pd.DataFrame,
    panel_chunk: pd.DataFrame,
    feature_columns: list[str],
) -> None:
    """Per-symbol checks that fail loudly rather than producing a silent bad panel."""
    timestamps = pd.to_datetime(raw["timestamp"], utc=True)
    if timestamps.duplicated().any():
        raise ValueError(f"{symbol}: duplicate timestamps in raw candles")
    deltas = timestamps.diff().dropna()
    if not bool((deltas > pd.Timedelta(0)).all()):
        raise ValueError(f"{symbol}: timestamps are not strictly increasing")

    panel_ts = pd.to_datetime(panel_chunk["timestamp"], utc=True)
    if panel_ts.duplicated().any():
        raise ValueError(f"{symbol}: duplicate timestamps in panel rows")
    panel_deltas = panel_ts.diff().dropna()
    if not bool((panel_deltas > pd.Timedelta(0)).all()):
        raise ValueError(f"{symbol}: panel timestamps are not strictly increasing")

    tail = panel_chunk.iloc[-100:]
    tail_features = tail[feature_columns].to_numpy(dtype=np.float64)
    if not np.isfinite(tail_features).all():
        raise ValueError(f"{symbol}: non-finite feature values in last 100 panel rows")
    tail_prices = tail[["open", "high", "low", "close", "atr"]].to_numpy(dtype=np.float64)
    if not np.isfinite(tail_prices).all():
        raise ValueError(f"{symbol}: non-finite price/ATR values in last 100 panel rows")


def fmt_num(value: float) -> str:
    if value == 0.0:
        return "0"
    if abs(value) >= 1e5 or abs(value) < 1e-4:
        return f"{value:.6e}"
    return f"{value:.6f}"


def fmt_ts(value: pd.Timestamp) -> str:
    return value.tz_convert("UTC").isoformat()


def main() -> int:
    started = time.perf_counter()
    generated_at = datetime.now(timezone.utc)

    missing = [s for s in MAJOR_SYMBOLS if not (DATA_DIR / f"{s}_{INTERVAL}.csv").is_file()]
    if missing:
        raise FileNotFoundError(f"Missing 5m CSV files for symbols: {missing}")

    feature_columns: list[str] | None = None
    feature_authority = ""
    base_columns: tuple[str, ...] | None = None
    per_symbol: list[dict] = []
    chunks: list[pd.DataFrame] = []
    timestamp_arrays: dict[str, np.ndarray] = {}

    for symbol in MAJOR_SYMBOLS:
        sym_started = time.perf_counter()
        csv_path = DATA_DIR / f"{symbol}_{INTERVAL}.csv"
        csv_sha = sha256_file(csv_path)
        physical_rows = source_csv_rows(csv_path)

        raw = load_ohlcv(csv_path, INTERVAL)
        raw_rows = len(raw)
        if raw_rows != physical_rows:
            # load_ohlcv drops duplicate timestamps before validation; surface it.
            if raw["timestamp"].duplicated().any():
                raise ValueError(f"{symbol}: duplicate timestamps remain after loading")
        raw_first_ts = pd.Timestamp(raw["timestamp"].iloc[0])
        raw_last_ts = pd.Timestamp(raw["timestamp"].iloc[-1])

        feats = build_features(raw, atr_window=ATR_WINDOW)
        current_base = tuple(feats.columns)
        if base_columns is None:
            base_columns = current_base
            feature_columns, feature_authority = resolve_feature_order(base_columns)
        elif current_base != base_columns:
            raise ValueError(
                f"{symbol}: build_features column set differs from first symbol: "
                f"{current_base} vs {base_columns}"
            )

        assert feature_columns is not None
        base_38 = feature_columns[:-len(BARRIER_FEATURE_COLUMNS)]
        if tuple(base_38) != current_base:
            raise ValueError(
                f"{symbol}: base feature order mismatch: {base_38} vs {list(current_base)}"
            )

        for name, value in BASELINE_BARRIER_FEATURES.items():
            feats.frame[name] = np.float64(value)

        frame = feats.frame[feature_columns].copy()
        attrs = pd.DataFrame(
            {
                "symbol": symbol,
                "timestamp": pd.to_datetime(raw["timestamp"], utc=True),
                "open": raw["open"].astype(np.float64),
                "high": raw["high"].astype(np.float64),
                "low": raw["low"].astype(np.float64),
                "close": raw["close"].astype(np.float64),
                "atr": feats.atr.to_numpy(dtype=np.float64),
            }
        )
        chunk = pd.concat([attrs, frame], axis=1)

        warm_mask = feats.frame[list(WARMUP_COLUMNS)].notna().all(axis=1).to_numpy()
        feature_valid = np.isfinite(frame.to_numpy(dtype=np.float64)).all(axis=1)
        atr_valid = np.isfinite(attrs["atr"].to_numpy(dtype=np.float64)) & (
            attrs["atr"].to_numpy(dtype=np.float64) > 0
        )
        keep_mask = feature_valid & atr_valid
        dropped_warmup = int((~warm_mask).sum())
        dropped_non_warmup = int((warm_mask & ~keep_mask).sum())
        chunk = chunk.loc[keep_mask].reset_index(drop=True)

        # Convert features to float32 for storage; verify conversion did not create NaN.
        for column in feature_columns:
            chunk[column] = chunk[column].astype(np.float32)
        if not np.isfinite(chunk[feature_columns].to_numpy(dtype=np.float64)).all():
            raise ValueError(f"{symbol}: NaN/inf feature values after float32 conversion")

        sanity_symbol(symbol, raw, chunk, feature_columns)

        kept_rows = len(chunk)
        if kept_rows != int(keep_mask.sum()):
            raise AssertionError(f"{symbol}: kept row count mismatch")

        per_symbol.append(
            {
                "symbol": symbol,
                "csv_file": csv_path.name,
                "csv_sha256": csv_sha,
                "csv_rows": raw_rows,
                "physical_csv_rows": physical_rows,
                "rows": kept_rows,
                "dropped_warmup": dropped_warmup,
                "dropped_non_warmup_nan": dropped_non_warmup,
                "raw_first_ts": raw_first_ts,
                "raw_last_ts": raw_last_ts,
                "first_ts": pd.Timestamp(chunk["timestamp"].iloc[0]),
                "last_ts": pd.Timestamp(chunk["timestamp"].iloc[-1]),
                "elapsed_s": time.perf_counter() - sym_started,
            }
        )
        timestamp_arrays[symbol] = chunk["timestamp"].to_numpy(dtype="datetime64[ns]").astype(np.int64)
        chunks.append(chunk)
        print(
            f"[{symbol}] rows={raw_rows:,} kept={kept_rows:,} warmup_dropped={dropped_warmup:,} "
            f"nonwarmup_dropped={dropped_non_warmup:,} features={len(feature_columns)} "
            f"elapsed={time.perf_counter() - sym_started:.2f}s",
            flush=True,
        )

    assert feature_columns is not None and base_columns is not None
    if len(feature_columns) != 42:
        raise ValueError(f"Expected 42 feature columns for served 5m bundle, got {len(feature_columns)}")
    if not np.array_equal(
        np.array(feature_columns[-len(BARRIER_FEATURE_COLUMNS):]),
        np.array(BARRIER_FEATURE_COLUMNS),
    ):
        raise ValueError("Barrier feature columns are not in the expected trailing order")

    panel = pd.concat(chunks, axis=0, ignore_index=True)
    panel = panel.sort_values(["timestamp", "symbol"], kind="stable").reset_index(drop=True)

    # Final pooled invariants.
    total_kept = sum(item["rows"] for item in per_symbol)
    if len(panel) != total_kept:
        raise AssertionError(
            f"Pooled rows {len(panel):,} != sum of per-symbol kept rows {total_kept:,}"
        )
    if panel["timestamp"].isna().any():
        raise ValueError("Pooled panel contains NaT timestamps")
    feature_nan = panel[feature_columns].isna().sum()
    if int(feature_nan.sum()) != 0:
        bad = feature_nan[feature_nan > 0].to_dict()
        raise ValueError(f"Pooled panel contains NaN features: {bad}")
    price_nan = panel[["open", "high", "low", "close", "atr"]].isna().sum()
    if int(price_nan.sum()) != 0:
        raise ValueError(f"Pooled panel contains NaN prices/ATR: {price_nan.to_dict()}")

    # Common timestamps across all 7 symbols.
    common_ts = timestamp_arrays[MAJOR_SYMBOLS[0]]
    for symbol in MAJOR_SYMBOLS[1:]:
        common_ts = np.intersect1d(common_ts, timestamp_arrays[symbol], assume_unique=True)
    common_start = pd.Timestamp(int(common_ts[0]), unit="ns", tz="UTC") if len(common_ts) else None
    common_end = pd.Timestamp(int(common_ts[-1]), unit="ns", tz="UTC") if len(common_ts) else None

    # Feature summary stats (on stored float32 values).
    stats_rows: list[dict] = []
    for column in feature_columns:
        values = panel[column].to_numpy(dtype=np.float64)
        stats_rows.append(
            {
                "column": column,
                "min": float(np.min(values)),
                "p01": float(np.quantile(values, 0.01)),
                "p50": float(np.quantile(values, 0.50)),
                "p99": float(np.quantile(values, 0.99)),
                "max": float(np.max(values)),
                "mean": float(np.mean(values)),
                "std": float(np.std(values)),
                "nan": int(np.isnan(values).sum()),
                "unique": int(pd.Series(values).nunique()),
            }
        )

    PANEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(PANEL_PATH, index=False, compression="snappy")
    panel_sha = sha256_file(PANEL_PATH)
    panel_bytes = PANEL_PATH.stat().st_size

    elapsed = time.perf_counter() - started

    # Manifest.
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    lines.append("# 5m pooled 7-symbol dataset manifest")
    lines.append("")
    lines.append(f"- Generated at (UTC): `{generated_at.isoformat()}`")
    lines.append(f"- Script: `{Path(__file__).resolve().relative_to(REPO_ROOT)}`")
    lines.append(f"- Interval: `{INTERVAL}`")
    lines.append(f"- ATR window: `{ATR_WINDOW}`")
    lines.append(f"- Symbols ({len(MAJOR_SYMBOLS)}): {', '.join(f'`{s}`' for s in MAJOR_SYMBOLS)}")
    lines.append("")
    lines.append("## Panel artifact")
    lines.append("")
    lines.append(f"- Path: `{PANEL_PATH.relative_to(REPO_ROOT)}`")
    lines.append(f"- SHA-256: `{panel_sha}`")
    lines.append(f"- Size: {panel_bytes:,} bytes")
    lines.append(f"- Format: Apache Parquet (snappy), feature columns float32, raw OHLC/ATR float64")
    lines.append(f"- Rows: {len(panel):,}")
    lines.append(f"- Columns: {len(panel.columns):,} (symbol, timestamp, open, high, low, close, atr + 42 features)")
    lines.append(f"- Feature count: `{len(feature_columns)}`")
    lines.append(f"- Feature order authority: {feature_authority}")
    lines.append("")
    lines.append(
        "The four trailing barrier columns (`take_profit_atr`, `stop_loss_atr`, "
        "`risk_reward_ratio`, `direction_sign`) are request/bet parameters in the served "
        "bundle rather than candle-derived features. Because this panel is one row per "
        "candle, they are fixed to the 5m baseline bracket from `config_5m.toml` and "
        "`artifacts_5m/models/metadata.json`: take_profit_atr=1.5, stop_loss_atr=1.0, "
        "risk_reward_ratio=1.5, direction_sign=+1.0 (long). Experiment code that samples "
        "barrier variants must overwrite these columns."
    )
    lines.append("")
    lines.append("## Pooled totals")
    lines.append("")
    total_csv_rows = sum(item["csv_rows"] for item in per_symbol)
    total_warmup_dropped = sum(item["dropped_warmup"] for item in per_symbol)
    total_nonwarmup_dropped = sum(item["dropped_non_warmup_nan"] for item in per_symbol)
    lines.append(f"- Source CSV rows (all 7 symbols): {total_csv_rows:,}")
    lines.append(f"- Panel rows kept: {total_kept:,}")
    lines.append(f"- Warm-up rows dropped (NaN features): {total_warmup_dropped:,}")
    lines.append(f"- Additional non-warm-up NaN rows dropped: {total_nonwarmup_dropped:,}")
    lines.append(f"- Pooled row count equals sum of per-symbol kept rows: `{len(panel) == total_kept}`")
    lines.append(f"- First timestamp: `{fmt_ts(pd.Timestamp(panel['timestamp'].iloc[0]))}`")
    lines.append(f"- Last timestamp: `{fmt_ts(pd.Timestamp(panel['timestamp'].iloc[-1]))}`")
    lines.append("")
    lines.append("## Feature columns")
    lines.append("")
    lines.append(f"Feature count: **{len(feature_columns)}**")
    lines.append("")
    for index, column in enumerate(feature_columns, start=1):
        lines.append(f"{index}. `{column}`")
    lines.append("")
    lines.append("## Per-symbol sources")
    lines.append("")
    lines.append("| Symbol | Source CSV | SHA-256 | CSV rows | Panel rows | Warm-up dropped | Additional NaN dropped | First panel timestamp | Last panel timestamp |")
    lines.append("|---|---|---|---:|---:|---:|---:|---|---|")
    for item in per_symbol:
        lines.append(
            f"| {item['symbol']} | `{item['csv_file']}` | `{item['csv_sha256']}` | "
            f"{item['csv_rows']:,} | {item['rows']:,} | {item['dropped_warmup']:,} | "
            f"{item['dropped_non_warmup_nan']:,} | `{fmt_ts(item['first_ts'])}` | "
            f"`{fmt_ts(item['last_ts'])}` |"
        )
    lines.append("")
    lines.append("## Per-symbol timestamp coverage (common timestamps across all 7 symbols)")
    lines.append("")
    lines.append(f"- Common timestamps present in all {len(MAJOR_SYMBOLS)} symbols: {len(common_ts):,}")
    if common_start is not None and common_end is not None:
        lines.append(f"- Common timestamp range: `{fmt_ts(common_start)}` → `{fmt_ts(common_end)}`")
    lines.append("")
    lines.append("| Symbol | Panel rows | Common timestamps | Non-common rows | Coverage share |")
    lines.append("|---|---:|---:|---:|---:|")
    for item in per_symbol:
        common_count = len(common_ts)
        non_common = item["rows"] - common_count
        share = (common_count / item["rows"] * 100.0) if item["rows"] else 0.0
        lines.append(
            f"| {item['symbol']} | {item['rows']:,} | {common_count:,} | {non_common:,} | {share:.4f}% |"
        )
    lines.append("")
    lines.append("## Sanity checks (enforced by script)")
    lines.append("")
    lines.append("- Timestamps strictly increasing per symbol: PASS")
    lines.append("- No duplicate timestamps per symbol: PASS")
    lines.append("- No NaN/Inf in last 100 rows of each symbol: PASS")
    lines.append(f"- Pooled rows equals sum of per-symbol kept rows: PASS ({len(panel):,} = {total_kept:,})")
    lines.append("- No NaN feature values anywhere in pooled panel: PASS")
    lines.append("")
    lines.append("## Feature summary (stored float32 values)")
    lines.append("")
    lines.append("| Feature | Min | p01 | Median | p99 | Max | Mean | Std | NaN | Unique |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in stats_rows:
        lines.append(
            f"| `{row['column']}` | {fmt_num(row['min'])} | {fmt_num(row['p01'])} | "
            f"{fmt_num(row['p50'])} | {fmt_num(row['p99'])} | {fmt_num(row['max'])} | "
            f"{fmt_num(row['mean'])} | {fmt_num(row['std'])} | {row['nan']} | {row['unique']:,} |"
        )
    lines.append("")
    lines.append(f"- Build elapsed seconds: {elapsed:.2f}")
    lines.append("")
    MANIFEST_PATH.write_text("\n".join(lines), encoding="utf-8")

    # Concise final summary + per-feature ranges/quantiles.
    print("", flush=True)
    print(
        f"Panel written: {PANEL_PATH} ({panel_bytes:,} bytes, sha256={panel_sha})",
        flush=True,
    )
    print(
        f"Manifest written: {MANIFEST_PATH}",
        flush=True,
    )
    print(
        f"Rows: pooled={len(panel):,} sum_kept={total_kept:,} match={len(panel) == total_kept} | "
        f"warmup_dropped={total_warmup_dropped:,} nonwarmup_dropped={total_nonwarmup_dropped:,}",
        flush=True,
    )
    print(
        f"Columns: {len(panel.columns)} total | features={len(feature_columns)} | "
        f"common_timestamps={len(common_ts):,}",
        flush=True,
    )
    print("Feature quantiles (min / p01 / p50 / p99 / max):", flush=True)
    for row in stats_rows:
        print(
            f"  {row['column']:<22} "
            f"{fmt_num(row['min']):>14} {fmt_num(row['p01']):>14} "
            f"{fmt_num(row['p50']):>14} {fmt_num(row['p99']):>14} {fmt_num(row['max']):>14}",
            flush=True,
        )
    print(f"Sanity checks: PASS | build time: {elapsed:.2f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
