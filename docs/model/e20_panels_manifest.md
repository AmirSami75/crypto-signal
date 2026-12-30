# E20 per-timeframe feature+label panels manifest

Generated (UTC): 2026-12-28T12:34:35Z

Server artifacts (target `<training-server>`):

- Panels: `/var/cs/data/e20/panels/<TF>/<SYMBOL>.npz` (12 timeframes)
- Metadata: `/var/cs/data/e20/panels/feature_columns.json`
- Build stats: `/var/cs/data/e20/panels/summary.json`
- Independent read-back verification: `/var/cs/data/e20/panels/verification.json`
- Builder script: `/var/cs/scripts/e20_build_panels.py` (repo copy `src/signal-ml/research_lab/experiments/e20_build_panels.py`)
- Build log: `/var/cs/logs/e20_panels.log`

`feature_columns.json` sha256: `d31eed4a42b6db11d0fa8ba807ce519ce5e9a5f4aee9abdd67ea0b7787788702`

## Summary

- 12 timeframes, 1,144 panel files (105 symbols for 1d/12h/8h/6h/4h/2h/1h/30m/15m/5m; 47 for 3m/1m), 141,220,796 saved rows, 16.67 GB.
- Bars after direct load / resampling before trimming (summed per symbol): 142,289,665.
- Rows dropped by leading warm-up: 805,244; dropped as interior non-finite feature rows (flat zero-volume bars where rolling std/range/volume-mean are zero): 263,625; saved rows = bars - warm-up - interior = 141,220,796 (matches 141,220,796).
- Values clipped to [-65000, 65000] before float16 cast: 0 (no feature exceeded the range; X has 0 NaN and 0 Inf).
- 71 zero-row panel files (1d 52, 12h 10, 8h 4, 6h 4, 4h 1): symbols whose history is shorter than the literal 720-bar `atr_pct_rank_720` warm-up. They carry the full schema with N=0 so file counts match the source symbol set.
- Independent read-back verification of every `.npz` on disk: ts strictly increasing; X shape (N,36) float16 and fully finite; labels subset {-2,-1,0,1}; exit_bar == -1 iff label == -2; resolved exit_bar strictly greater than signal index and inside [0,N); 0 Inf values; all key sets match the contract.

## Per-timeframe table

| tf | source / resample | horizon | files | empty | rows | warm-up dropped | interior NaN dropped | clipped | bytes | first ts (UTC) | last ts (UTC) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1d | 1d direct | 2 | 105 | 52 | 40,519 | 62,339 | 312 | 0 | 5,123,962 | 2023-11-20T00:00:00Z | 2026-11-30T00:00:00Z |
| 12h | 1h -> 12h | 4 | 105 | 10 | 132,520 | 73,139 | 638 | 0 | 15,980,080 | 2022-11-25T12:00:00Z | 2026-11-30T12:00:00Z |
| 8h | 1h -> 8h | 6 | 105 | 4 | 234,003 | 74,468 | 963 | 0 | 27,955,074 | 2022-07-28T16:00:00Z | 2026-11-30T16:00:00Z |
| 6h | 1h -> 6h | 8 | 105 | 4 | 336,009 | 74,946 | 1,606 | 0 | 39,991,782 | 2022-05-29T18:00:00Z | 2026-11-30T18:00:00Z |
| 4h | 1h -> 4h | 12 | 105 | 1 | 541,113 | 75,291 | 2,422 | 0 | 64,194,054 | 2022-03-30T20:00:00Z | 2026-11-30T20:00:00Z |
| 2h | 1h -> 2h | 24 | 105 | 0 | 1,156,940 | 75,495 | 5,178 | 0 | 136,861,640 | 2022-01-29T22:00:00Z | 2026-11-30T22:00:00Z |
| 1h | 1h direct | 24 | 105 | 0 | 2,389,302 | 75,495 | 10,397 | 0 | 282,280,356 | 2021-12-30T23:00:00Z | 2026-11-30T23:00:00Z |
| 30m | 5m -> 30m | 48 | 105 | 0 | 4,854,015 | 75,495 | 20,834 | 0 | 573,116,490 | 2021-12-15T23:30:00Z | 2026-11-30T23:30:00Z |
| 15m | 5m -> 15m | 96 | 105 | 0 | 9,783,463 | 75,495 | 41,709 | 0 | 1,154,791,354 | 2021-12-08T11:45:00Z | 2026-11-30T23:45:00Z |
| 5m | 5m direct | 288 | 105 | 0 | 29,501,227 | 75,495 | 125,277 | 0 | 3,481,487,506 | 2021-12-03T11:55:00Z | 2026-11-30T23:55:00Z |
| 3m | 1m -> 3m | 480 | 47 | 0 | 23,046,534 | 33,793 | 13,063 | 0 | 2,719,644,420 | 2021-12-02T11:57:00Z | 2026-11-30T23:57:00Z |
| 1m | 1m direct | 1440 | 47 | 0 | 69,205,151 | 33,793 | 41,226 | 0 | 8,166,361,226 | 2021-12-01T11:59:00Z | 2026-11-30T23:59:00Z |

## Label distribution and mean r_net (from disk read-back)

| tf | long TP | long SL | long timeout | long unresolved | short TP | short SL | short timeout | short unresolved | mean r_net long | mean r_net short |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1d | 5.47% | 22.72% | 71.55% | 0.26% | 4.50% | 21.92% | 73.32% | 0.26% | -0.0321 | -0.0002 |
| 12h | 11.86% | 39.23% | 48.62% | 0.28% | 10.94% | 36.06% | 52.71% | 0.28% | -0.0619 | -0.0009 |
| 8h | 16.83% | 47.98% | 34.93% | 0.26% | 16.43% | 44.88% | 38.44% | 0.26% | -0.0744 | -0.0074 |
| 6h | 20.58% | 54.07% | 25.11% | 0.24% | 20.83% | 50.72% | 28.20% | 0.24% | -0.0885 | -0.0131 |
| 4h | 24.99% | 60.38% | 14.40% | 0.23% | 26.59% | 56.87% | 16.31% | 0.23% | -0.1050 | -0.0156 |
| 2h | 29.94% | 66.33% | 3.52% | 0.22% | 32.87% | 62.96% | 3.95% | 0.22% | -0.1322 | -0.0343 |
| 1h | 30.20% | 66.29% | 3.40% | 0.11% | 32.78% | 63.46% | 3.65% | 0.11% | -0.1634 | -0.0809 |
| 30m | 31.75% | 67.70% | 0.45% | 0.10% | 34.15% | 65.26% | 0.49% | 0.10% | -0.2167 | -0.1437 |
| 15m | 32.08% | 67.75% | 0.06% | 0.10% | 34.23% | 65.60% | 0.07% | 0.10% | -0.2966 | -0.2318 |
| 5m | 32.62% | 67.27% | 0.00% | 0.10% | 34.29% | 65.60% | 0.00% | 0.10% | -0.5229 | -0.4727 |
| 3m | 32.92% | 66.98% | 0.00% | 0.10% | 34.24% | 65.66% | 0.00% | 0.10% | -0.6424 | -0.6027 |
| 1m | 33.70% | 66.20% | 0.00% | 0.10% | 34.54% | 65.36% | 0.00% | 0.10% | -1.2175 | -1.1921 |

Shares are of all saved rows; unresolved share equals `horizon / rows` (last `horizon` bars have no complete forward window). Mean r_net is over resolved rows only (NaN excluded).

NaN fractions: X = 0 in every timeframe; `cost_atr` has 1 NaN per non-empty symbol (last bar has no next-bar entry; 53 for 1d, 105 for 105-symbol tfs, 47 for 47-symbol tfs); `r_net` NaN count equals the unresolved count in every timeframe.

## Panel layout (`/var/cs/data/e20/panels/<TF>/<SYM>.npz`)

| array | dtype | shape | meaning |
|---|---|---|---|
| `ts` | int64 | [N] | open_time epoch ms (UTC) |
| `X` | float16 | [N,36] | features in the exact order below, clipped to [-65000,65000] |
| `close` | float32 | [N] | bar close |
| `atr` | float32 | [N] | signal-bar Wilder ATR(14) in price units (same yardstick as labeller) |
| `cost_atr` | float32 | [N] | (cost_bps/10000)*entry_price/atr; NaN on the final bar |
| `label_long` | int8 | [N] | 1 TP, -1 SL, 0 timeout, -2 unresolved |
| `label_short` | int8 | [N] | 1 TP, -1 SL, 0 timeout, -2 unresolved |
| `r_gross_long` | float32 | [N] | direction*(exit-entry)/atr; NaN unresolved |
| `r_gross_short` | float32 | [N] | direction*(exit-entry)/atr; NaN unresolved |
| `r_net_long` | float32 | [N] | r_gross - cost_atr; NaN unresolved |
| `r_net_short` | float32 | [N] | r_gross - cost_atr; NaN unresolved |
| `exit_bar_long` | int32 | [N] | exit bar index inside this symbol's saved array; -1 unresolved |
| `exit_bar_short` | int32 | [N] | exit bar index inside this symbol's saved array; -1 unresolved |

`exit_bar` is an absolute index in the saved panel array (0..N-1), not a raw offset. Raw-bar exit offsets are mapped through the saved rows (leading warm-up and interior non-finite rows removed); if the exit bar itself was one of the dropped interior rows, the next saved bar at or after it is recorded (clamped to the last saved bar).

## Feature list (F=36, exact X column order)

`crypto_signal.features.build_features(frame, atr_window=14)` returns 38 columns; the six `momentum_*` exact duplicates are dropped (= E15 `REPO32_COLUMNS`, 32 cols), then E15's four vol-regime columns are appended (= `VOL_REGIME_COLUMNS`):

1. `log_return_1`
2. `log_return_3`
3. `log_return_6`
4. `log_return_12`
5. `log_return_24`
6. `log_return_72`
7. `volatility_6`
8. `sma_ratio_6`
9. `volatility_24`
10. `sma_ratio_24`
11. `volatility_72`
12. `sma_ratio_72`
13. `volatility_168`
14. `sma_ratio_168`
15. `ema_ratio_12`
16. `ema_ratio_26`
17. `macd_normalized`
18. `rsi_14`
19. `atr_14_normalized`
20. `bollinger_z_20`
21. `stochastic_14`
22. `volume_log_change_1`
23. `volume_ratio_24`
24. `volume_ratio_168`
25. `candle_body`
26. `high_low_range`
27. `upper_shadow`
28. `lower_shadow`
29. `hour_sin`
30. `hour_cos`
31. `weekday_sin`
32. `weekday_cos`
33. `vol_ratio_24_288`
34. `atr_pct_rank_720`
35. `semivar_skew_24`
36. `volnorm_ret_24`

Vol-regime columns reuse `e15_build_dataset.build_vol_regime_features` / `causal_rolling_rank` unchanged with **literal bar counts 24 / 288 / 720 at every timeframe** (not rescaled per tf; e.g. on 1d these are 24d / 288d / 720d).

## Horizon table

| tf | horizon (bars) |
|---|---:|
| 1d | 2 |
| 12h | 4 |
| 8h | 6 |
| 6h | 8 |
| 4h | 12 |
| 2h | 24 |
| 1h | 24 |
| 30m | 48 |
| 15m | 96 |
| 5m | 288 |
| 3m | 480 |
| 1m | 1440 |

## Label specification

`fee_aware_labels.labelled_bars(frame[['open','high','low','close','volume']], tp_atr=2.0, sl_atr=1.0, horizon=H(tf), atr_window=14, cost_bps=14.0, delta=0.0, side='both')`, aligned on the trimmed bar index. Entry is the open of bar t+1; first-touch scan covers t+1..t+H; stop-loss wins a same-bar tie on both sides; timeout exits at the close of bar t+H.

- Labels: `1` TP, `-1` SL, `0` timeout, `-2` unresolved (last `horizon` bars).
- `r_gross = direction * (exit_price - entry_price) / atr`; `r_net = r_gross - cost_atr`; both NaN where unresolved.
- `cost_atr = (14/10000) * entry_price / atr` (same for long and short).

## Split definition

| split | ts range | epoch ms cuts (UTC) |
|---|---|---|
| dev | ts < 2025-07-01T00:00:00Z | ts < 1751328000000 |
| reuse | 2025-07-01T00:00:00Z <= ts < 2026-03-01T00:00:00Z | 1751328000000 <= ts < 1772323200000 |
| holdout | ts >= 2026-03-01T00:00:00Z | ts >= 1772323200000 |

`ts` is `open_time` in epoch milliseconds UTC.

## Resampling and trimming notes

- Direct timeframes `1d, 1h, 5m, 1m` read `/var/cs/data/e20/klines/<TF>/<SYM>.parquet` directly (sorted by `open_time`).
- Derived timeframes are resampled per symbol from the source timeframe: 12h, 8h, 6h, 4h, 2h from 1h; 30m, 15m from 5m; 3m from 1m. Rule: UTC DatetimeIndex, `resample(freq, label='left', closed='left', origin='epoch')`, open=first, high=max, low=min, close=last, volume=sum; empty buckets dropped; **no completeness filter** (partial buckets are kept as-is).
- Feature sanitisation: +inf/-inf replaced with NaN; leading rows dropped until all 36 features are finite per symbol; any remaining interior non-finite rows (flat zero-volume bars) dropped with labels aligned; then clip to [-65000, 65000] and cast to float16.
- Processing order was 1d, 12h, 8h, 6h, 4h, 2h, 1h, 30m, 15m, 5m, 3m, 1m with 4 worker processes per timeframe; all 12 timeframes finished in ~4 minutes wall clock.
- Build warnings: `fee_aware_labels` logged `RuntimeWarning: overflow encountered in divide` for `cost_atr` on some low-ATR bars; those rows resolve as unresolved (NaN r_net) and no Inf survives in saved arrays (verified inf_total = 0 everywhere).
