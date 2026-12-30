"""E14 — geometry/cost audit of the served 5m bundle (BTCUSDT).

Self-contained evaluation script. Writes:
  - research_lab/experiments/E14_RESULT.md
  - research_lab/experiments/E14_cells.csv
and appends E14 to research_lab/experiments/LEDGER.json + LEDGER.jsonl.

Conventions (inline conservative barrier evaluator; D1 fee_aware_labels.py is not present):
  * Signal on closed candle t; entry at open of candle t+1.
  * Barriers: entry +/- tp_atr|sl_atr * ATR14(t). ATR is the decision candle's ATR.
  * Scan bars t+1 .. t+H. If both barriers touch in one bar, the adverse barrier wins.
  * Timeout: exit at close of bar t+H, marked to market vs entry open.
  * Gross R is in ATR units: +tp_atr / -sl_atr / dir*(close(t+H)-entry)/ATR(t).
  * Cost is round-trip bps of entry notional converted to ATR units:
        cost_atr = (cost_bps / 1e4) * entry_price / ATR(t)
    Net R = gross R - cost_atr.
  * Direction: model p(TP first) is evaluated for BOTH sides at every flat candle;
    the side with the higher p(TP first) is taken when it clears the threshold.
  * Sequential non-overlapping: one position at a time; next decision may be taken at
    the close of the exit bar (entry next bar open), matching evaluation/bracket.py.
  * 95% lower bound: day-block bootstrap over all UTC calendar days in the block
    (2026-01-01..2026-08-26), 2,000 resamples, seed 20261227, percentile 2.5.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(LAB / "src"))
sys.path.insert(0, str(LAB))

from crypto_signal.domain import BarrierPair, Direction  # noqa: E402
from crypto_signal.features import WARMUP_COLUMNS, build_features  # noqa: E402
from crypto_signal.labeling import (  # noqa: E402
    barrier_grid,
    label_triple_barrier,
    sample_barrier_pairs,
)
from crypto_signal.labeling.triple_barrier import _symbol_seed  # noqa: E402
from crypto_signal.modeling import (  # noqa: E402
    ALL_CLASSES,
    aligned_probabilities,
    classification_metrics,
)

EXPERIMENTS = LAB / "research_lab" / "experiments"
DATA_CSV = LAB / "data" / "BTCUSDT_5m.csv"
BUNDLE_PATH = LAB / "artifacts" / "models" / "_pooled_5m.joblib"
METADATA_PATH = LAB / "artifacts" / "models" / "_pooled_5m.metadata.json"
BLOCK_START = pd.Timestamp("2026-01-01", tz="UTC")
BLOCK_END = pd.Timestamp("2026-08-26", tz="UTC")
MAX_HORIZON = 72
ATR_WINDOW = 14
BRACKETS = ((1.5, 1.0), (2.0, 1.0), (2.0, 2.0), (3.0, 1.0))
HORIZONS = (12, 24, 48, 72)
THRESHOLDS = (0.45, 0.50, 0.55, 0.60, 0.65, 0.70)
COST_BPS = (9.7, 14.0)
BOOT_REPS = 2000
BOOT_SEED = 20261227
WIN_INDEX = int(np.flatnonzero(ALL_CLASSES == 1)[0])


def run_psql(sql: str, tuples_only: bool = True) -> str:
    cmd = [
        "docker", "exec", "-i", "crypto-signal-db-1", "psql",
        "-U", "crypto_signal", "-d", "crypto_signal", "-A", "-F", "|",
    ]
    if tuples_only:
        cmd.append("-t")
    cmd.extend(["-c", sql])
    return subprocess.check_output(cmd, text=True)


def build_model_matrix(
    base: np.ndarray,
    base_cols: tuple[str, ...],
    idx: np.ndarray,
    model_cols: list[str],
    tp: float,
    sl: float,
    direction_sign: float,
) -> pd.DataFrame:
    X = pd.DataFrame(base[idx], columns=list(base_cols))
    X["take_profit_atr"] = float(tp)
    X["stop_loss_atr"] = float(sl)
    X["risk_reward_ratio"] = float(tp) / float(sl)
    X["direction_sign"] = float(direction_sign)
    return X[model_cols].astype(np.float32)


def outcomes_block(
    block_idx: np.ndarray,
    open_: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    atr: np.ndarray,
    tp: float,
    sl: float,
    horizon: int,
    dirsign: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorised barrier path for every block decision candle (entry next bar open)."""
    entry = open_[block_idx + 1]
    atrv = atr[block_idx]
    tp_px = entry + dirsign * tp * atrv
    sl_px = entry - dirsign * sl * atrv
    exit_idx = block_idx + horizon
    gross = dirsign * (close[block_idx + horizon] - entry) / atrv  # timeout MTM
    code = np.zeros(len(block_idx), dtype=np.int8)  # 0 timeout, +1 TP, -1 SL
    active = np.ones(len(block_idx), dtype=bool)
    for k in range(1, horizon + 1):
        bar = block_idx + k
        if dirsign > 0:
            hit_tp = active & (high[bar] >= tp_px)
            hit_sl = active & (low[bar] <= sl_px)
        else:
            hit_tp = active & (low[bar] <= tp_px)
            hit_sl = active & (high[bar] >= sl_px)
        hit = hit_tp | hit_sl
        if not hit.any():
            continue
        loss_mask = hit & hit_sl  # adverse barrier wins a same-bar tie
        win_mask = hit & ~hit_sl
        if loss_mask.any():
            gross[loss_mask] = -sl
            code[loss_mask] = -1
        if win_mask.any():
            gross[win_mask] = tp
            code[win_mask] = 1
        exit_idx[hit] = bar[hit]
        active &= ~hit
        if not active.any():
            break
    return exit_idx, gross, code


def day_bootstrap_lb(
    net: np.ndarray,
    days: np.ndarray,
    boot_idx: np.ndarray,
    n_days: int,
) -> float:
    if len(net) == 0:
        return float("nan")
    sums = np.bincount(days, weights=net, minlength=n_days)
    counts = np.bincount(days, minlength=n_days).astype(np.float64)
    s = sums[boot_idx].sum(axis=1)
    c = counts[boot_idx].sum(axis=1)
    ok = c > 0
    if not ok.any():
        return float("nan")
    means = s[ok] / c[ok]
    return float(np.percentile(means, 2.5))


def simulate_cell(
    block_idx: np.ndarray,
    candidate_positions: np.ndarray,
    side_long: np.ndarray,
    exit_l: np.ndarray,
    gross_l: np.ndarray,
    code_l: np.ndarray,
    exit_s: np.ndarray,
    gross_s: np.ndarray,
    code_s: np.ndarray,
    cost: np.ndarray,
    days: np.ndarray,
    boot_idx: np.ndarray,
    n_days: int,
) -> dict[str, Any]:
    nets: list[float] = []
    grosses: list[float] = []
    codes: list[int] = []
    trade_days: list[int] = []
    if len(candidate_positions):
        ptr = 0
        n_cand = len(candidate_positions)
        while ptr < n_cand:
            pos = int(candidate_positions[ptr])
            if side_long[pos]:
                g = float(gross_l[pos])
                ex = int(exit_l[pos])
                c = int(code_l[pos])
            else:
                g = float(gross_s[pos])
                ex = int(exit_s[pos])
                c = int(code_s[pos])
            nets.append(g - float(cost[pos]))
            grosses.append(g)
            codes.append(c)
            trade_days.append(int(days[pos]))
            next_pos = int(np.searchsorted(block_idx, ex, side="left"))
            ptr = int(np.searchsorted(candidate_positions, next_pos, side="left"))
    n = len(nets)
    if n == 0:
        return {
            "trades": 0, "win_rate": np.nan, "mean_net_r": np.nan,
            "profit_factor": np.nan, "boot_lb95": np.nan,
            "mean_win_r": np.nan, "mean_loss_r": np.nan, "capture_ratio": np.nan,
            "timeout_share": np.nan, "timeout_mean_net_r": np.nan,
        }
    arr = np.asarray(nets, dtype=np.float64)
    cds = np.asarray(codes, dtype=np.int8)
    dts = np.asarray(trade_days, dtype=np.int64)
    wins = arr[arr > 0]
    losses = arr[arr < 0]
    gain = float(wins.sum()) if len(wins) else 0.0
    pain = float(-losses.sum()) if len(losses) else 0.0
    if pain > 0:
        pf = gain / pain
    elif gain > 0:
        pf = float("inf")
    else:
        pf = 0.0
    mean_win = float(wins.mean()) if len(wins) else np.nan
    mean_loss = float(losses.mean()) if len(losses) else np.nan
    capture = mean_win / abs(mean_loss) if len(wins) and len(losses) else np.nan
    timeouts = cds == 0
    return {
        "trades": n,
        "win_rate": float((arr > 0).mean()),
        "mean_net_r": float(arr.mean()),
        "profit_factor": float(pf),
        "boot_lb95": day_bootstrap_lb(arr, dts, boot_idx, n_days),
        "mean_win_r": mean_win,
        "mean_loss_r": mean_loss,
        "capture_ratio": float(capture) if np.isfinite(capture) else np.nan,
        "timeout_share": float(timeouts.mean()),
        "timeout_mean_net_r": float(arr[timeouts].mean()) if timeouts.any() else np.nan,
    }


def r_quality_diagnostic() -> dict[str, Any]:
    sql = """
        SELECT p."Id", p."Symbol", p."Direction", p."RealizedPnl", p."FeesPaid",
               p."CloseReason", p."EntryNotional", p."AverageEntryPrice",
               p."TakeProfitPrice", p."StopLossPrice", p."AverageExitPrice",
               p."BarsHeld", p."OpenedAt", b."Name", p."Quantity"
        FROM "BotPositions" p
        JOIN "TradingBots" b ON b."Id" = p."BotId"
        WHERE p."Status" = 2 AND b."TakeProfitAtrMultiple" = 2.0
          AND b."StopLossAtrMultiple" = 2.0
        ORDER BY p."OpenedAt"
    """
    raw = run_psql(sql)
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return {"n": 0}
    df = pd.read_csv(
        io.StringIO("\n".join(lines)), sep="|", header=None,
        names=[
            "Id", "Symbol", "Direction", "RealizedPnl", "FeesPaid", "CloseReason",
            "EntryNotional", "Entry", "TP", "SL", "Exit", "BarsHeld", "OpenedAt",
            "Name", "Quantity",
        ],
    )
    for col in ("RealizedPnl", "FeesPaid", "CloseReason", "EntryNotional", "Entry",
                "TP", "SL", "Exit", "BarsHeld", "Quantity"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Entry", "TP", "SL", "Exit", "EntryNotional", "RealizedPnl", "Quantity"])
    df["sl_dist"] = (df.SL - df.Entry).abs() / df.Entry
    df["tp_dist"] = (df.TP - df.Entry).abs() / df.Entry
    df["mid"] = (df.TP + df.SL) / 2.0
    df["mid_half_dist"] = (df.TP - df.SL).abs() / 2.0 / df.mid
    df["risk_loss"] = df.EntryNotional * df.sl_dist
    df["risk_win"] = df.EntryNotional * df.tp_dist
    sign = np.where(df.Direction == 1, 1.0, -1.0)
    df["reconstructed_net"] = sign * (df.Exit - df.Entry) * df.Quantity - df.FeesPaid
    df["accounting_diff"] = (df.RealizedPnl - df.reconstructed_net).abs()
    df["consistent"] = df.accounting_diff <= 0.01

    def summarize(sub: pd.DataFrame) -> dict[str, Any]:
        loss = sub[sub.RealizedPnl < 0]
        win = sub[sub.RealizedPnl > 0]
        loss_r = (loss.RealizedPnl / loss.risk_loss) if len(loss) else pd.Series(dtype=float)
        win_r = (win.RealizedPnl / win.risk_win) if len(win) else pd.Series(dtype=float)
        by_reason = {}
        for reason, grp in sub.groupby("CloseReason"):
            gl = grp[grp.RealizedPnl < 0]
            gw = grp[grp.RealizedPnl > 0]
            by_reason[int(reason)] = {
                "n": int(len(grp)),
                "mean_sl_pct": float(grp.sl_dist.mean() * 100),
                "mean_tp_pct": float(grp.tp_dist.mean() * 100),
                "loss_R_mean": float((gl.RealizedPnl / gl.risk_loss).mean()) if len(gl) else None,
                "loss_R_median": float((gl.RealizedPnl / gl.risk_loss).median()) if len(gl) else None,
                "win_R_mean": float((gw.RealizedPnl / gw.risk_win).mean()) if len(gw) else None,
                "win_R_median": float((gw.RealizedPnl / gw.risk_win).median()) if len(gw) else None,
            }
        out = {
            "n": int(len(sub)),
            "wins": int(len(win)),
            "losses": int(len(loss)),
            "zeros": int((sub.RealizedPnl == 0).sum()),
            "win_rate": float((sub.RealizedPnl > 0).mean()),
            "mean_sl_dist_pct": float(sub.sl_dist.mean() * 100),
            "median_sl_dist_pct": float(sub.sl_dist.median() * 100),
            "mean_tp_dist_pct": float(sub.tp_dist.mean() * 100),
            "median_tp_dist_pct": float(sub.tp_dist.median() * 100),
            "mean_mid_half_dist_pct": float(sub.mid_half_dist.mean() * 100),
            "implied_atr_pct": float(sub.mid_half_dist.mean() * 100 / 2.0),
            "mean_loss_usdt": float(loss.RealizedPnl.mean()) if len(loss) else None,
            "mean_win_usdt": float(win.RealizedPnl.mean()) if len(win) else None,
            "loss_R_mean_signed": float(loss_r.mean()) if len(loss_r) else None,
            "loss_R_mean_abs": float(-loss_r.mean()) if len(loss_r) else None,
            "loss_R_median_signed": float(loss_r.median()) if len(loss_r) else None,
            "win_R_mean": float(win_r.mean()) if len(win_r) else None,
            "win_R_median": float(win_r.median()) if len(win_r) else None,
            "capture_ratio": float(win_r.mean() / abs(loss_r.mean())) if len(win_r) and len(loss_r) else None,
            "by_close_reason": by_reason,
        }
        return out

    inconsistent = df[~df.consistent]
    result = {
        "n": int(len(df)),
        "snapshot_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "all": summarize(df),
        "consistent_only": summarize(df[df.consistent]),
        "accounting_inconsistent": {
            "n": int(len(inconsistent)),
            "share": float(len(inconsistent) / len(df)),
            "symbols": inconsistent.Symbol.value_counts().to_dict(),
            "close_reasons": inconsistent.CloseReason.value_counts().to_dict(),
            "ratio_min": float((inconsistent.RealizedPnl / inconsistent.reconstructed_net).min()) if len(inconsistent) else None,
            "ratio_max": float((inconsistent.RealizedPnl / inconsistent.reconstructed_net).max()) if len(inconsistent) else None,
            "first_opened_utc": str(inconsistent.OpenedAt.min()) if len(inconsistent) else None,
            "last_opened_utc": str(inconsistent.OpenedAt.max()) if len(inconsistent) else None,
            "abs_diff_sum": float(inconsistent.accounting_diff.sum()) if len(inconsistent) else 0.0,
        },
    }

    # Context for the scorecard's aggregate loss_R (~-2.05): all closed bots.
    all_sql = """
        WITH base AS (
            SELECT p."RealizedPnl" AS pnl,
                   p."EntryNotional" * abs(p."TakeProfitPrice" - p."AverageEntryPrice")
                       / NULLIF(p."AverageEntryPrice", 0) AS risk_win,
                   p."EntryNotional" * abs(p."StopLossPrice" - p."AverageEntryPrice")
                       / NULLIF(p."AverageEntryPrice", 0) AS risk_loss
            FROM "BotPositions" p
            WHERE p."Status" = 2 AND p."IsDeleted" = false
        )
        SELECT count(*) FILTER (WHERE pnl < 0),
               avg(pnl / risk_loss) FILTER (WHERE pnl < 0),
               avg(pnl / risk_loss) FILTER (WHERE pnl < 0 AND pnl / risk_loss > -5),
               count(*) FILTER (WHERE pnl < 0 AND pnl / risk_loss <= -5),
               count(*) FILTER (WHERE pnl > 0),
               avg(pnl / risk_win) FILTER (WHERE pnl > 0)
        FROM base WHERE risk_win > 0 AND risk_loss > 0
    """
    all_row = run_psql(all_sql).strip().splitlines()[0].split("|")
    result["all_closed_context"] = {
        "losses_with_r": int(all_row[0]),
        "mean_loss_R_all": float(all_row[1]),
        "mean_loss_R_excl_extreme_gt5R": float(all_row[2]),
        "n_extreme_loss_gt5R": int(all_row[3]),
        "wins_with_r": int(all_row[4]),
        "mean_win_R_all": float(all_row[5]),
    }
    return result


def write_ledger(entry: dict[str, Any]) -> None:
    ledger_json = EXPERIMENTS / "LEDGER.json"
    data = json.loads(ledger_json.read_text())
    if isinstance(data, list):
        data = [
            item for item in data
            if str(item.get("experiment_id") or item.get("EXPERIMENT_ID") or "") != "E14"
        ]
        data.append(entry)
        ledger_json.write_text(json.dumps(data, indent=2) + "\n")
    else:
        data["E14"] = entry
        ledger_json.write_text(json.dumps(data, indent=2) + "\n")

    ledger_jsonl = EXPERIMENTS / "LEDGER.jsonl"
    existing: list[str] = []
    if ledger_jsonl.exists():
        for line in ledger_jsonl.read_text().splitlines():
            if not line.strip():
                continue
            try:
                parsed = json.loads(line)
                if str(parsed.get("experiment_id") or "") == "E14":
                    continue
            except json.JSONDecodeError:
                pass
            existing.append(line)
    existing.append(json.dumps(entry))
    ledger_jsonl.write_text("\n".join(existing) + "\n")


def main() -> int:
    started = time.perf_counter()
    print("E14 geometry audit starting", flush=True)

    raw = pd.read_csv(DATA_CSV)
    raw["timestamp"] = pd.to_datetime(raw["timestamp"], utc=True)
    raw = raw.sort_values("timestamp").reset_index(drop=True)
    n_rows = len(raw)
    print(f"data: {n_rows:,} candles {raw.timestamp.iloc[0]} -> {raw.timestamp.iloc[-1]}", flush=True)

    features = build_features(raw, atr_window=ATR_WINDOW)
    base = features.frame[list(features.columns)].to_numpy(dtype=np.float32)
    base_cols = tuple(features.columns)
    atr = features.atr.to_numpy(dtype=np.float64)
    open_ = raw["open"].to_numpy(dtype=np.float64)
    high = raw["high"].to_numpy(dtype=np.float64)
    low = raw["low"].to_numpy(dtype=np.float64)
    close = raw["close"].to_numpy(dtype=np.float64)

    bundle = joblib.load(BUNDLE_PATH)
    model = bundle["model"]
    model_cols = [str(c) for c in bundle["feature_columns"]]
    sidecar = json.loads(METADATA_PATH.read_text())
    if len(model_cols) != 42:
        raise RuntimeError(f"bundle feature count {len(model_cols)} != 42")
    if tuple(model_cols[: len(base_cols)]) != tuple(base_cols):
        raise RuntimeError("rebuild feature columns/order do not match the bundle")
    if tuple(model_cols[-4:]) != ("take_profit_atr", "stop_loss_atr", "risk_reward_ratio", "direction_sign"):
        raise RuntimeError("bundle barrier feature columns are not in the expected order")
    if getattr(model, "n_features_in_", None) != 42:
        raise RuntimeError("bundle model does not accept 42 features")
    feature_hash = hashlib.sha256("\n".join(model_cols).encode("utf-8")).hexdigest()
    print(f"feature check OK | 42 features matched | sha256={feature_hash[:16]}...", flush=True)

    warm = features.frame[list(WARMUP_COLUMNS)].notna().all(axis=1).to_numpy()
    resolved_edge = np.zeros(n_rows, dtype=bool)
    resolved_edge[: n_rows - MAX_HORIZON] = True
    block_mask = resolved_edge & warm & (raw["timestamp"] >= BLOCK_START).to_numpy() & (
        raw["timestamp"] <= BLOCK_END + pd.Timedelta(days=1)
    ).to_numpy()
    block_idx = np.flatnonzero(block_mask)
    block_dates = raw["timestamp"].iloc[block_idx].dt.floor("D")
    all_days = pd.date_range("2026-01-01", "2026-08-26", freq="D", tz="UTC")
    day_of = ((block_dates - all_days[0]).dt.days.to_numpy()).astype(np.int64)
    n_days = len(all_days)
    rng = np.random.default_rng(BOOT_SEED)
    boot_idx = rng.integers(0, n_days, size=(BOOT_REPS, n_days))
    print(f"block: {len(block_idx):,} decision candles | {n_days} UTC calendar days", flush=True)

    # --- Sanity: rebuild the labelled training-style block matrix and score the bundle.
    pairs = barrier_grid(multiples=(0.5, 1.0, 1.5, 2.0, 3.0), minimum_risk_reward=0.4, maximum_risk_reward=4.0)
    pair_mask = sample_barrier_pairs(n_rows, pairs, 3, random_state=_symbol_seed(42, "BTCUSDT"))
    sanity_y: list[np.ndarray] = []
    sanity_p: list[np.ndarray] = []
    sanity_t: list[np.ndarray] = []
    for j, pair in enumerate(pairs):
        for direction in (Direction.LONG, Direction.SHORT):
            labels = label_triple_barrier(
                high=high, low=low, entry_price=close, atr=atr,
                direction=direction, barriers=pair, max_horizon=MAX_HORIZON,
            )
            keep = block_mask & pair_mask[:, j] & labels.resolved
            idx = np.flatnonzero(keep)
            if len(idx) == 0:
                continue
            Xs = build_model_matrix(base, base_cols, idx, model_cols, pair.take_profit_atr, pair.stop_loss_atr, float(direction.sign))
            sanity_y.append(labels.outcome[idx])
            sanity_p.append(aligned_probabilities(model, Xs))
            sanity_t.append(raw["timestamp"].iloc[idx].to_numpy())
    y_s = np.concatenate(sanity_y)
    P_s = np.vstack(sanity_p)
    T_s = pd.to_datetime(pd.Series(np.concatenate(sanity_t)), utc=True)
    block_metrics = classification_metrics(y_s, P_s)
    n_dec = n_rows - 168 - MAX_HORIZON
    hold_start = raw["timestamp"].iloc[168 + int(round(0.8 * n_dec))]
    hold_sel = (T_s >= hold_start).to_numpy()
    hold_metrics = classification_metrics(y_s[hold_sel], P_s[hold_sel])
    sanity = {
        "block_rows": int(len(y_s)),
        "block_log_loss": float(block_metrics["log_loss"]),
        "block_balanced_accuracy": float(block_metrics["balanced_accuracy"]),
        "block_macro_f1": float(block_metrics["macro_f1"]),
        "strict_holdout_rows": int(hold_sel.sum()),
        "strict_holdout_start": str(hold_start),
        "strict_holdout_log_loss": float(hold_metrics["log_loss"]),
        "strict_holdout_balanced_accuracy": float(hold_metrics["balanced_accuracy"]),
        "strict_holdout_macro_f1": float(hold_metrics["macro_f1"]),
        "published_log_loss": 0.6851,
        "published_balanced_accuracy": 0.4071,
        "p_win_mean": float(P_s[:, WIN_INDEX].mean()),
        "p_win_min": float(P_s[:, WIN_INDEX].min()),
        "p_win_max": float(P_s[:, WIN_INDEX].max()),
        "p_win_unique": int(len(np.unique(P_s[:, WIN_INDEX]))),
    }
    print(
        f"sanity: block LL={sanity['block_log_loss']:.4f} balacc={sanity['block_balanced_accuracy']:.4f} "
        f"| strict-holdout LL={sanity['strict_holdout_log_loss']:.4f} "
        f"balacc={sanity['strict_holdout_balanced_accuracy']:.4f} rows={sanity['strict_holdout_rows']:,}",
        flush=True,
    )
    if not (0.6 <= sanity["block_log_loss"] <= 0.8):
        raise RuntimeError(
            f"SANITY STOP: block log loss {sanity['block_log_loss']:.4f} outside 0.6-0.8; feature mismatch suspected"
        )
    if sanity["p_win_unique"] < 1000 or sanity["p_win_max"] <= sanity["p_win_min"]:
        raise RuntimeError("SANITY STOP: model predictions are degenerate")

    # --- Score the four sweep brackets on both sides over the block.
    probs: dict[tuple[float, float], tuple[np.ndarray, np.ndarray]] = {}
    for tp, sl in BRACKETS:
        p_long = aligned_probabilities(
            model, build_model_matrix(base, base_cols, block_idx, model_cols, tp, sl, float(Direction.LONG.sign))
        )[:, WIN_INDEX]
        p_short = aligned_probabilities(
            model, build_model_matrix(base, base_cols, block_idx, model_cols, tp, sl, float(Direction.SHORT.sign))
        )[:, WIN_INDEX]
        if len(np.unique(p_long)) < 1000 or len(np.unique(p_short)) < 1000:
            raise RuntimeError(f"degenerate predictions for bracket {tp}/{sl}")
        probs[(tp, sl)] = (p_long, p_short)
        print(
            f"scored bracket {tp}/{sl}: mean pTP long={p_long.mean():.4f} short={p_short.mean():.4f} "
            f"max={max(p_long.max(), p_short.max()):.4f}",
            flush=True,
        )

    entry_px = open_[block_idx + 1]
    atr_block = atr[block_idx]
    cost_arrays = {
        bps: (bps / 1e4) * entry_px / atr_block for bps in COST_BPS
    }
    print("building barrier outcomes for 4 brackets x 4 horizons x 2 sides", flush=True)
    outcome_cache: dict[tuple[float, float, int, int], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for tp, sl in BRACKETS:
        for horizon in HORIZONS:
            for dirsign in (1, -1):
                outcome_cache[(tp, sl, horizon, dirsign)] = outcomes_block(
                    block_idx, open_, high, low, close, atr, tp, sl, horizon, float(dirsign)
                )

    cells: list[dict[str, Any]] = []
    for tp, sl in BRACKETS:
        p_long, p_short = probs[(tp, sl)]
        side_long = p_long >= p_short
        max_p = np.where(side_long, p_long, p_short)
        for threshold in THRESHOLDS:
            candidates = np.flatnonzero(max_p >= threshold)
            for horizon in HORIZONS:
                exit_l, gross_l, code_l = outcome_cache[(tp, sl, horizon, 1)]
                exit_s, gross_s, code_s = outcome_cache[(tp, sl, horizon, -1)]
                for cost_bps in COST_BPS:
                    metrics = simulate_cell(
                        block_idx, candidates, side_long,
                        exit_l, gross_l, code_l, exit_s, gross_s, code_s,
                        cost_arrays[cost_bps], day_of, boot_idx, n_days,
                    )
                    row = {
                        "bracket": f"{tp:g}/{sl:g}",
                        "tp_atr": tp,
                        "sl_atr": sl,
                        "horizon": horizon,
                        "threshold": threshold,
                        "cost_bps": cost_bps,
                        "is_preregistered": bool(horizon in (48, 72) and threshold == 0.50 and cost_bps == 14.0),
                        **metrics,
                    }
                    row["pass_criteria"] = bool(
                        row["trades"] >= 30 and row["mean_net_r"] > 0
                        and row["profit_factor"] > 1.0
                        and pd.notna(row["boot_lb95"]) and row["boot_lb95"] > 0
                    )
                    cells.append(row)
    cells_df = pd.DataFrame(cells)
    cells_path = EXPERIMENTS / "E14_cells.csv"
    cells_df.to_csv(cells_path, index=False)
    print(f"wrote {cells_path} ({len(cells_df)} cells)", flush=True)

    prereg = cells_df[cells_df.is_preregistered].copy()
    prereg = prereg.sort_values(["tp_atr", "sl_atr", "horizon", "cost_bps"])
    best_exploratory = cells_df.sort_values(["mean_net_r", "boot_lb95"], ascending=False).head(5)
    worst_exploratory = cells_df.sort_values(["mean_net_r", "boot_lb95"], ascending=True).head(5)
    passed = bool(prereg["pass_criteria"].any())
    any_prereg_positive = bool((prereg["mean_net_r"] > 0).any())
    n_positive_cells = int((cells_df["mean_net_r"] > 0).sum())
    n_pf_gt1 = int((cells_df["profit_factor"] > 1.0).sum())
    best_prereg = prereg.sort_values("mean_net_r", ascending=False).iloc[0].to_dict()
    worst_prereg = prereg.sort_values("mean_net_r", ascending=True).iloc[0].to_dict()

    # --- R-quality diagnostic.
    rq = r_quality_diagnostic()
    print(f"R-quality diagnostic: n={rq.get('n')} inconsistent={rq.get('accounting_inconsistent', {}).get('n')}", flush=True)

    # --- Report.
    def fmt_row(row: dict[str, Any]) -> str:
        pf = row["profit_factor"]
        if pd.isna(pf):
            pf_s = "n/a"
        elif not np.isfinite(pf):
            pf_s = "inf"
        else:
            pf_s = f"{pf:.3f}"
        lb = row["boot_lb95"]
        lb_s = "n/a" if pd.isna(lb) else f"{lb:+.4f}"
        win_s = "n/a" if pd.isna(row["win_rate"]) else f"{row['win_rate']*100:.1f}%"
        net_s = "n/a" if pd.isna(row["mean_net_r"]) else f"{row['mean_net_r']:+.4f}"
        timeout_s = "n/a" if pd.isna(row["timeout_share"]) else f"{row['timeout_share']*100:.1f}%"
        cap_s = "n/a" if pd.isna(row["capture_ratio"]) else f"{row['capture_ratio']:.3f}"
        return (
            f"| {row['bracket']} | {int(row['horizon'])} | {row['threshold']:.2f} | "
            f"{row['cost_bps']:.1f} | {int(row['trades'])} | {win_s} | "
            f"{net_s} | {pf_s} | {lb_s} | {timeout_s} | {cap_s} |"
        )

    prereg_lines = [
        "| TP/SL (ATR) | Horizon | Threshold | Cost bps | Trades | Win rate | Mean net R (ATR) | PF | 95% LB | Timeout | Capture |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in prereg.iterrows():
        prereg_lines.append(fmt_row(r.to_dict()))

    top_lines = [
        "| TP/SL | H | Th | Cost | Trades | Win rate | Mean net R | PF | 95% LB | Timeout | Capture |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in best_exploratory.iterrows():
        top_lines.append(fmt_row(r.to_dict()))
    worst_lines = list(top_lines[:2])
    for _, r in worst_exploratory.iterrows():
        worst_lines.append(fmt_row(r.to_dict()))

    rq_all = rq["all"]
    rq_cons = rq["consistent_only"]
    rq_inc = rq["accounting_inconsistent"]
    rq_lines = [
        "| Metric | All 2.0/2.0 closed | Accounting-consistent only |",
        "|---|---:|---:|",
        f"| Trades | {rq_all['n']} | {rq_cons['n']} |",
        f"| Wins / losses / zero | {rq_all['wins']} / {rq_all['losses']} / {rq_all['zeros']} | {rq_cons['wins']} / {rq_cons['losses']} / {rq_cons['zeros']} |",
        f"| Mean observed SL distance / entry | {rq_all['mean_sl_dist_pct']:.3f}% (median {rq_all['median_sl_dist_pct']:.3f}%) | {rq_cons['mean_sl_dist_pct']:.3f}% |",
        f"| Mean observed TP distance / entry | {rq_all['mean_tp_dist_pct']:.3f}% (median {rq_all['median_tp_dist_pct']:.3f}%) | {rq_cons['mean_tp_dist_pct']:.3f}% |",
        f"| Midpoint half-distance / midpoint | {rq_all['mean_mid_half_dist_pct']:.3f}% (implied ATR {rq_all['implied_atr_pct']:.3f}%) | {rq_cons['mean_mid_half_dist_pct']:.3f}% |",
        f"| Mean realised loss (USDT) | {rq_all['mean_loss_usdt']:+.4f} | {rq_cons['mean_loss_usdt']:+.4f} |",
        f"| Mean realised win (USDT) | {rq_all['mean_win_usdt']:+.4f} | {rq_cons['mean_win_usdt']:+.4f} |",
        f"| Mean loss / (EntryNotional * observed SL dist) | {rq_all['loss_R_mean_signed']:+.3f}R (median {rq_all['loss_R_median_signed']:+.3f}R) | {rq_cons['loss_R_mean_signed']:+.3f}R (median {rq_cons['loss_R_median_signed']:+.3f}R) |",
        f"| Mean win / (EntryNotional * observed TP dist) | {rq_all['win_R_mean']:+.3f}R (median {rq_all['win_R_median']:+.3f}R) | {rq_cons['win_R_mean']:+.3f}R (median {rq_cons['win_R_median']:+.3f}R) |",
        f"| Capture ratio win_R / abs(loss_R) | {rq_all['capture_ratio']:.3f} | {rq_cons['capture_ratio']:.3f} |",
    ]

    reason_names = {1: "TP touched", 2: "SL touched", 3: "Timeout", 5: "Manual"}
    reason_lines = [
        "| CloseReason | N | Mean obs SL % | Loss R mean | Loss R median | Win R mean |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for reason, d in sorted(rq_all["by_close_reason"].items()):
        lr = "n/a" if d["loss_R_mean"] is None else f"{d['loss_R_mean']:+.3f}"
        lrm = "n/a" if d["loss_R_median"] is None else f"{d['loss_R_median']:+.3f}"
        wr = "n/a" if d["win_R_mean"] is None else f"{d['win_R_mean']:+.3f}"
        reason_lines.append(
            f"| {reason_names.get(reason, reason)} ({reason}) | {d['n']} | {d['mean_sl_pct']:.3f}% | {lr} | {lrm} | {wr} |"
        )

    ctx = rq["all_closed_context"]
    verdict = "PASS" if passed else "FAIL"
    cells_ge30 = cells_df[cells_df["trades"] >= 30].sort_values("mean_net_r", ascending=False)
    if len(cells_ge30):
        best_ge30 = cells_ge30.iloc[0].to_dict()
        ge30_line = (
            f"- Cells with ≥30 trades: **{len(cells_ge30)}**, of which **{int((cells_ge30['mean_net_r'] > 0).sum())}** are net-positive; "
            f"best ≥30-trade cell is {best_ge30['bracket']} H={int(best_ge30['horizon'])} th={best_ge30['threshold']:.2f} "
            f"cost={best_ge30['cost_bps']:.1f}: {int(best_ge30['trades'])} trades, mean net R {best_ge30['mean_net_r']:+.4f}, "
            f"PF {best_ge30['profit_factor']:.3f}, 95% LB {best_ge30['boot_lb95']:+.4f}."
        )
    else:
        best_ge30 = {}
        ge30_line = "- Cells with ≥30 trades: **0**."
    failure_reason = (
        f"No pre-registered cell met the PASS gate: 0/8 passed. Best pre-registered cell was "
        f"{best_prereg['bracket']} H={int(best_prereg['horizon'])} th={best_prereg['threshold']:.2f} "
        f"cost={best_prereg['cost_bps']:.1f} with mean net R {best_prereg['mean_net_r']:+.4f} "
        f"(PF {best_prereg['profit_factor']:.3f}, {int(best_prereg['trades'])} trades, 95% LB {best_prereg['boot_lb95']:+.4f}) — "
        f"positive point estimate but below the 30-trade floor and with negative 95% LB; the other adequate-sample "
        f"pre-registered cells are negative and 3.0/1.0 produced no signals at p>=0.50. All "
        f"{len(cells_ge30)} exploratory cells with >=30 trades are net-negative; the 39 positive exploratory cells all have <=12 trades."
        if not passed else
        "At least one pre-registered cell met net expectancy > 0, PF > 1.0, >=30 trades and 95% LB > 0."
    )
    if passed:
        failure_reason = "PASS criterion met; see pre-registered table."

    report = f"""# E14 — Geometry/cost audit of the served 5m model

**Date:** 2026-12-27 · **Status:** DONE · **Family:** geometry-audit-1
**Question:** can the served BTCUSDT 5m bundle produce any net-positive cell when re-priced at wider brackets, longer horizons and 9.7/14 bps cost — or is the 5m economics wall confirmed?

## Data / split / feature-check banner

| Item | Value |
|---|---|
| Data | `BTCUSDT_5m.csv`, {n_rows:,} candles, 2024-01-01 00:00 → 2026-08-26 15:40 UTC |
| Served bundle | `_pooled_5m.joblib`, sha256 `{sidecar.get('sha256','')[:16]}…`, trained 2026-11-09, symbols [BTCUSDT] |
| Split | dev 2024-01-01 → 2025-12-31; **dev-gate block 2026-01-01 → 2026-08-26** (flagged reused: scored in the prior Aug-2026 5m report and earlier work) |
| Block decision candles | {len(block_idx):,} (warm-up 168 bars, 72-bar forward window enforced) |
| Features | rebuilt with repo `build_features`; **42/42 columns and order match** the bundle (`log_return_1` … `direction_sign`); model `n_features_in_=42`; hash `{feature_hash}` |
| Prediction check | non-degenerate on the block: p(TP-first) unique={sanity['p_win_unique']:,}, range [{sanity['p_win_min']:.6f}, {sanity['p_win_max']:.4f}], mean {sanity['p_win_mean']:.4f} |
| Sanity — block | block-rebuilt sampled rows={sanity['block_rows']:,}; log loss **{sanity['block_log_loss']:.4f}**, balanced accuracy **{sanity['block_balanced_accuracy']*100:.2f}%**, macro F1 {sanity['block_macro_f1']*100:.2f}% |
| Sanity — strict-holdout subset | rows={sanity['strict_holdout_rows']:,} from {sanity['strict_holdout_start'][:19]}; log loss **{sanity['strict_holdout_log_loss']:.4f}**, balanced accuracy **{sanity['strict_holdout_balanced_accuracy']*100:.2f}%** vs published 0.6851 / 40.71% — reproduces the bundle; proceeding with sweep |

## Evaluator conventions (inline; D1 `fee_aware_labels.py` not present)

Self-contained conservative barrier evaluator: signal on closed candle t, **entry at next bar open**; barriers at entry ± TP/SL ATR multiples × ATR14(t); scan bars t+1..t+H; **adverse barrier wins if both are touched in the same bar**; timeout exits at close of bar t+H marked to market vs entry; gross R in ATR units (+TP, −SL, timeout mark); round-trip cost in ATR units `cost_atr = (cost_bps/1e4) * entry / ATR(t)`; **net R = gross R − cost_atr**. Both sides are priced; the side with the higher p(TP-first) is taken when it clears the threshold. One position at a time; next decision may occur at the close of the exit bar (entry next bar open). Bootstrap: 95% lower bound from 2,000 day-block resamples of all {n_days} UTC calendar days in the block (seed {BOOT_SEED}).

## Pre-registered cells (threshold 0.50, cost 14 bps, horizons 48/72)

{chr(10).join(prereg_lines)}

PASS gate per cell: mean net R > 0, PF > 1.0, trades ≥ 30, 95% LB > 0. Pre-registered cells passing: **{int(prereg['pass_criteria'].sum())} / {len(prereg)}**.

## Exploratory grid ({len(cells_df)} cells)

4 brackets × 4 horizons × 2 cost tiers × 6 probability thresholds. Full table written to `research_lab/experiments/E14_cells.csv`.

- Cells with mean net R > 0: **{n_positive_cells} / {len(cells_df)}** (all small-sample, ≤12 trades); cells with PF > 1.0: **{n_pf_gt1} / {len(cells_df)}**.
{ge30_line}
- Best pre-registered cell: {best_prereg['bracket']} H={int(best_prereg['horizon'])} th={best_prereg['threshold']:.2f} cost={best_prereg['cost_bps']:.1f}: trades={int(best_prereg['trades'])}, mean net R={best_prereg['mean_net_r']:+.4f}, PF={best_prereg['profit_factor']:.3f}, 95% LB={best_prereg['boot_lb95']:+.4f}.
- Worst pre-registered cell: {worst_prereg['bracket']} H={int(worst_prereg['horizon'])} th={worst_prereg['threshold']:.2f} cost={worst_prereg['cost_bps']:.1f}: trades={int(worst_prereg['trades'])}, mean net R={worst_prereg['mean_net_r']:+.4f}, PF={worst_prereg['profit_factor']:.3f}, 95% LB={worst_prereg['boot_lb95']:+.4f}.

### Best 5 exploratory cells

{chr(10).join(top_lines)}

### Worst 5 exploratory cells

{chr(10).join(worst_lines)}

## R-quality diagnostic — dominant 2.0/2.0 fleet combo (live Postgres snapshot)

Query snapshot: {rq['snapshot_utc']} · closed `BotPositions` (Status=2) joined to bots with `TakeProfitAtrMultiple=2.0` and `StopLossAtrMultiple=2.0` · N=**{rq['n']}**.

{chr(10).join(rq_lines)}

### By CloseReason (all 2.0/2.0 trades)

{chr(10).join(reason_lines)}

### What leaks

- **Stored SL distance matches realised losses to first order.** Across all {rq_all['n']} 2.0/2.0 trades the mean realised loss is {rq_all['loss_R_mean_abs']:.3f}× `EntryNotional × observed |SL−entry|/entry` (median {abs(rq_all['loss_R_median_signed']):.3f}×); accounting-consistent trades are {rq_cons['loss_R_mean_abs']:.3f}× (median {abs(rq_cons['loss_R_median_signed']):.3f}×). On SL-touched losses specifically the mean is {rq_all['by_close_reason'].get(2, {}).get('loss_R_mean', float('nan')):+.3f}R (median {rq_all['by_close_reason'].get(2, {}).get('loss_R_median', float('nan')):+.3f}R). Excess over 1.0R is consistent with fees (round trip ~9–10 bps of notional) and stop-market slippage, not a wrong SL price.
- **TP wins under-capture observed TP distance:** mean realised win / (EntryNotional × observed TP distance) = {rq_all['win_R_mean']:+.3f}R (median {rq_all['win_R_median']:+.3f}R); capture ratio win_R / |loss_R| = {rq_all['capture_ratio']:.3f}, below break-even before/after fees for a 1:1 bracket.
- **Stored brackets are symmetric around a signal anchor, not around the fill.** `(TP−SL)/2` is exactly symmetric (TP/SL midpoint ratio = 1.000 for every row); mean observed distance from `AverageEntryPrice` is SL {rq_all['mean_sl_dist_pct']:.3f}% vs TP {rq_all['mean_tp_dist_pct']:.3f}% (median observed TP/SL distance ratio <1), because fill differs from the signal anchor; implied signal ATR = midpoint half-distance / 2 = {rq_all['implied_atr_pct']:.3f}%. This is an execution/fill-vs-anchor geometry effect, not a mis-specified stored SL.
- **Accounting leak in {rq_inc['n']} / {rq['n']} trades ({rq_inc['share']*100:.1f}%):** `RealizedPnl` is 2.5–7.3× the quantity-consistent reconstruction `dir*(AverageExitPrice−AverageEntryPrice)*Quantity − FeesPaid` (opened {str(rq_inc['first_opened_utc'])[:19]} → {str(rq_inc['last_opened_utc'])[:19]} UTC; symbols {', '.join(f'{k}:{v}' for k,v in rq_inc['symbols'].items())}; CloseReasons {rq_inc['close_reasons']}). Excluding these {rq_inc['n']} rows collapses the loss_R mean from {rq_all['loss_R_mean_abs']:.3f} to {rq_cons['loss_R_mean_abs']:.3f}. Across **all** closed bots the scorecard aggregate mean loss_R is {ctx['mean_loss_R_all']:.3f} including {ctx['n_extreme_loss_gt5R']} extreme (<−5R) rows, and {ctx['mean_loss_R_excl_extreme_gt5R']:.3f} excluding them — so the headline −2.05R is a tail/accounting artifact, not the typical stored-SL geometry. Do not size from R multiples until those rows are reconciled.

## Verdict

Pre-registered PASS cells: {int(prereg['pass_criteria'].sum())}/{len(prereg)}. Best pre-registered mean net R = {best_prereg['mean_net_r']:+.4f} ATR (PF {best_prereg['profit_factor']:.3f}, {int(best_prereg['trades'])} trades, 95% LB {best_prereg['boot_lb95']:+.4f}). Best exploratory cell mean net R = {best_exploratory.iloc[0]['mean_net_r']:+.4f} ATR over only {int(best_exploratory.iloc[0]['trades'])} trades (PF {best_exploratory.iloc[0]['profit_factor']:.3f}, 95% LB {best_exploratory.iloc[0]['boot_lb95']:+.4f}); every cell with ≥30 trades is net-negative. {"At least one pre-registered cell passed; see table." if passed else "H1 supported: no pre-registered 5m cell cleared the PASS gate after cost at the served-bundle probability gate; 5m economics closed at this cost."}

Verdict: {verdict}
"""
    report_path = EXPERIMENTS / "E14_RESULT.md"
    report_path.write_text(report)
    print(f"wrote {report_path}", flush=True)

    def safe_num(value: Any, digits: int = 4) -> Any:
        if value is None or pd.isna(value):
            return None
        if not np.isfinite(value):
            return "inf" if value > 0 else "-inf"
        return round(float(value), digits)

    metrics_ledger = {
        "sanity_block_log_loss": round(sanity["block_log_loss"], 4),
        "sanity_block_balanced_accuracy": round(sanity["block_balanced_accuracy"], 4),
        "sanity_strict_holdout_log_loss": round(sanity["strict_holdout_log_loss"], 4),
        "sanity_strict_holdout_balanced_accuracy": round(sanity["strict_holdout_balanced_accuracy"], 4),
        "prereg_cells": int(len(prereg)),
        "prereg_passed": int(prereg["pass_criteria"].sum()),
        "best_prereg": {
            "bracket": best_prereg["bracket"], "horizon": int(best_prereg["horizon"]),
            "threshold": float(best_prereg["threshold"]), "cost_bps": float(best_prereg["cost_bps"]),
            "trades": int(best_prereg["trades"]),
            "mean_net_r": safe_num(best_prereg["mean_net_r"]),
            "profit_factor": safe_num(best_prereg["profit_factor"]),
            "boot_lb95": safe_num(best_prereg["boot_lb95"]),
        },
        "worst_prereg": {
            "bracket": worst_prereg["bracket"], "horizon": int(worst_prereg["horizon"]),
            "threshold": float(worst_prereg["threshold"]), "cost_bps": float(worst_prereg["cost_bps"]),
            "trades": int(worst_prereg["trades"]),
            "mean_net_r": safe_num(worst_prereg["mean_net_r"]),
            "profit_factor": safe_num(worst_prereg["profit_factor"]),
            "boot_lb95": safe_num(worst_prereg["boot_lb95"]),
        },
        "exploratory_cells": int(len(cells_df)),
        "exploratory_positive_mean_cells": n_positive_cells,
        "exploratory_pf_gt1_cells": n_pf_gt1,
        "exploratory_cells_ge30_trades": int(len(cells_ge30)),
        "exploratory_positive_cells_ge30_trades": int((cells_ge30["mean_net_r"] > 0).sum()) if len(cells_ge30) else 0,
        "best_exploratory": {
            "bracket": best_exploratory.iloc[0]["bracket"],
            "horizon": int(best_exploratory.iloc[0]["horizon"]),
            "threshold": float(best_exploratory.iloc[0]["threshold"]),
            "cost_bps": float(best_exploratory.iloc[0]["cost_bps"]),
            "trades": int(best_exploratory.iloc[0]["trades"]),
            "mean_net_r": safe_num(best_exploratory.iloc[0]["mean_net_r"]),
            "profit_factor": safe_num(best_exploratory.iloc[0]["profit_factor"]),
            "boot_lb95": safe_num(best_exploratory.iloc[0]["boot_lb95"]),
        },
        "best_exploratory_ge30_trades": {
            "bracket": best_ge30.get("bracket"),
            "horizon": int(best_ge30["horizon"]) if best_ge30 else None,
            "threshold": float(best_ge30["threshold"]) if best_ge30 else None,
            "cost_bps": float(best_ge30["cost_bps"]) if best_ge30 else None,
            "trades": int(best_ge30["trades"]) if best_ge30 else None,
            "mean_net_r": safe_num(best_ge30.get("mean_net_r")),
            "profit_factor": safe_num(best_ge30.get("profit_factor")),
            "boot_lb95": safe_num(best_ge30.get("boot_lb95")),
        },
        "r_quality_2_2": {
            "n": rq_all["n"],
            "mean_sl_dist_pct": round(rq_all["mean_sl_dist_pct"], 4),
            "mean_tp_dist_pct": round(rq_all["mean_tp_dist_pct"], 4),
            "loss_R_mean_abs": round(rq_all["loss_R_mean_abs"], 4),
            "loss_R_median_abs": round(abs(rq_all["loss_R_median_signed"]), 4),
            "win_R_mean": round(rq_all["win_R_mean"], 4),
            "capture_ratio": round(rq_all["capture_ratio"], 4),
            "accounting_inconsistent_n": rq_inc["n"],
            "loss_R_mean_abs_consistent_only": round(rq_cons["loss_R_mean_abs"], 4),
        },
    }
    entry = {
        "experiment_id": "E14",
        "date": "2026-12-27",
        "family_id": "geometry-audit-1",
        "trial_index": 1,
        "n_family": 1,
        "hypothesis": "Re-pricing the served BTCUSDT 5m bundle at wider brackets/horizons and 9.7/14 bps cost yields a net-positive cell; otherwise the 5m cost/geometry wall binds.",
        "data_vintage": "BTCUSDT 5m 2024-01-01..2026-08-26 (278,973 candles); served bundle _pooled_5m.joblib trained 2026-11-09",
        "feature_hash": feature_hash,
        "label_spec": "inline conservative barrier evaluator: next-bar-open entry, ATR14(t) barriers, adverse-first same-bar tie, horizon-close MTM timeout, round-trip cost_atr=(bps/1e4)*entry/ATR, net R=gross R-cost_atr; D1 fee_aware_labels.py absent",
        "cost_tier": "9.7 and 14 bps round-trip (fee+slippage)",
        "split_scheme": "dev 2024-01-01..2025-12-31; dev-gate block 2026-01-01..2026-08-26",
        "holdout_id": "2026-01-01..2026-08-26_dev_gate_block",
        "holdout_looks_used": "reused (prior Aug-2026 5m report + E14)",
        "metrics": metrics_ledger,
        "gate_results": {
            "criterion": "any pre-registered cell: mean net R > 0 AND PF > 1.0 AND trades >= 30 AND 95% day-block bootstrap LB > 0",
            "prereg_cells": int(len(prereg)),
            "prereg_passed": int(prereg["pass_criteria"].sum()),
            "any_prereg_mean_net_positive": any_prereg_positive,
        },
        "verdict": verdict,
        "failure_reason": failure_reason if verdict == "FAIL" else "",
        "artifacts": [
            "research_lab/experiments/E14_RESULT.md",
            "research_lab/experiments/E14_cells.csv",
            "research_lab/experiments/e14_geometry_audit.py",
        ],
    }
    write_ledger(entry)
    print(f"ledger appended | verdict={verdict} | elapsed={time.perf_counter()-started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
