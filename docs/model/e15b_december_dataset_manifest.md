# E15b December 2026 fresh-vintage dataset manifest

- Generated at (UTC): `2026-12-27T14:35:13.333454+00:00`
- Script: `src/signal-ml/research_lab/experiments/e15b_december_vintage.py`
- Artifact: `research_lab/artifacts/e15b_dec_dataset.parquet`
- SHA-256: `7b5568afcb9d272b2f40ebf09b84b75bfa69778f32f49bdd7b486e59af924d46`
- Size: 42,676,452 bytes; rows: **282,720**; columns: **61** (same 61-column schema as `e15_dataset_*.parquet`; split field = `dec2026`)
- Date range: `2026-12-01` → `2026-12-26` (timestamps `2026-12-01T00:00:00+00:00` → `2026-12-26T19:55:00+00:00`)
- Symbols: 19 — 7 majors (ADAUSDT, BNBUSDT, BTCUSDT, DOGEUSDT, ETHUSDT, SOLUSDT, XRPUSDT) + 12 alts (XMRUSDT, BRUSDT, INITUSDT, SKYAIUSDT, HUSDT, SQDUSDT, ICNTUSDT, IDOLUSDT, TAGUSDT, AKEUSDT, BLESSUSDT, HANAUSDT)
- Sides: both — `direction_sign=+1` long then `direction_sign=-1` short per symbol, each ascending by timestamp
- Label config: `fee_aware_labels.labelled_bars` tp_atr=2.0, sl_atr=1.0, horizon=48, atr_window=14, cost_bps=14.0, delta=0.0; next-bar-open entry, adverse-first ties, timeout marked to market; `p_star = (1.0 + cost_atr) / 3.0`
- Feature config: identical to E15 — 32 deduped repo features + 5 closed-candle 1h MTF + 4 vol-regime + 4 barrier/request fields = 45 features
- Feature hash (sha256 of newline-joined 45 names): `a8ec4b228987cd4cdf2ae036c0c1b3e2ec9a19c7b588939fb86983e78e3b90f3`

## Data source and download coverage

- Source: Binance USD-M futures daily 5m klines, `https://data.binance.vision/data/futures/um/daily/klines/{SYMBOL}/5m/{SYMBOL}-5m-YYYY-MM-DD.zip`, probed 2026-12-01 → 2026-12-31, stopping each symbol at the first HTTP 404.
- Stored under `src/signal-ml/data/incoming_2026-12/5m_daily_dec/{SYMBOL}/{SYMBOL}-5m-YYYY-MM-DD.csv` (raw zips under `.../5m_daily_dec/zips/{SYMBOL}/`); download manifest: `src/signal-ml/data/incoming_2026-12/5m_daily_dec/sealed_download_manifest.json`.
- Total validated daily CSVs: **494** files = 142,272 bars (288 bars/file).
- Validation per file: 12 columns, 288 rows, timestamps 00:00..23:55 UTC at exact 5m spacing, close_time = timestamp + 299999 ms, finite positive OHLC, high >= max(open,close,low), low <= min(open,close,high), volume >= 0. All passed.
- The raw Binance daily zips use epoch-ms `open_time`/`count`/`taker_buy_volume` headers; each was normalized to the repo canonical 12-column schema (`timestamp`, `open`, `high`, `low`, `close`, `volume`, `close_time`, `quote_volume`, `trade_count`, `taker_buy_base_volume`, `taker_buy_quote_volume`, `ignore`) with ISO-8601 UTC timestamps before validation/storage.

### Days available per symbol

| Symbol | Group | Days available | First day | Last day | First 404 probe |
|---|---|---:|---|---|---|
| ADAUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| BNBUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| BTCUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| DOGEUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| ETHUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| SOLUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| XRPUSDT | majors | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| XMRUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| BRUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| INITUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| SKYAIUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| HUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| SQDUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| ICNTUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| IDOLUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| TAGUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| AKEUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| BLESSUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |
| HANAUSDT | alts | 26 | 2026-12-01 | 2026-12-26 | 2026-12-27 |

## Dataset composition — rows per symbol and side

| Symbol | Group | History rows (→2026-11) | Dec days | Dec raw bars | Dec rows kept | Long rows | Short rows | First kept ts | Last kept ts |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| ADAUSDT | majors | 305,185 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| BNBUSDT | majors | 305,183 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| BTCUSDT | majors | 305,181 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| DOGEUSDT | majors | 305,186 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| ETHUSDT | majors | 305,182 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| SOLUSDT | majors | 305,183 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| XRPUSDT | majors | 305,184 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| XMRUSDT | alts | 201,312 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| BRUSDT | alts | 178,407 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| INITUSDT | alts | 170,994 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| SKYAIUSDT | alts | 163,179 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| HUSDT | alts | 150,798 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| SQDUSDT | alts | 154,791 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| ICNTUSDT | alts | 148,452 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| IDOLUSDT | alts | 148,209 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| TAGUSDT | alts | 142,137 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| AKEUSDT | alts | 123,978 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| BLESSUSDT | alts | 124,878 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| HANAUSDT | alts | 123,990 | 26 | 7,488 | 14,880 | 7,440 | 7,440 | 2026-12-01 00:00 UTC | 2026-12-26 19:55 UTC |
| **total** | — | 3,967,409 | 494 | 142,272 | 282,720 | 141,360 | 141,360 | — | — |

## Label rates and mean r_net — per symbol and side

| Symbol | Side | Rows | +1 count | +1 rate | -1 count | -1 rate | 0 count | 0 rate | Mean r_net | Mean r_gross |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSDT | long | 7,440 | 2,406 | 32.34% | 4,996 | 67.15% | 38 | 0.51% | -0.446584 | -0.022863 |
| ADAUSDT | short | 7,440 | 2,505 | 33.67% | 4,919 | 66.12% | 16 | 0.22% | -0.410649 | 0.013073 |
| BNBUSDT | long | 7,440 | 2,547 | 34.23% | 4,867 | 65.42% | 26 | 0.35% | -0.607626 | 0.032197 |
| BNBUSDT | short | 7,440 | 2,478 | 33.31% | 4,929 | 66.25% | 33 | 0.44% | -0.634839 | 0.004984 |
| BTCUSDT | long | 7,440 | 2,545 | 34.21% | 4,870 | 65.46% | 25 | 0.34% | -0.491926 | 0.031349 |
| BTCUSDT | short | 7,440 | 2,475 | 33.27% | 4,938 | 66.37% | 27 | 0.36% | -0.520212 | 0.003063 |
| DOGEUSDT | long | 7,440 | 2,530 | 34.01% | 4,887 | 65.69% | 23 | 0.31% | -0.467375 | 0.024551 |
| DOGEUSDT | short | 7,440 | 2,466 | 33.15% | 4,961 | 66.68% | 13 | 0.17% | -0.495077 | -0.003152 |
| ETHUSDT | long | 7,440 | 2,604 | 35.00% | 4,806 | 64.60% | 30 | 0.40% | -0.453318 | 0.055637 |
| ETHUSDT | short | 7,440 | 2,452 | 32.96% | 4,961 | 66.68% | 27 | 0.36% | -0.514899 | -0.005944 |
| SOLUSDT | long | 7,440 | 2,408 | 32.37% | 5,003 | 67.24% | 29 | 0.39% | -0.496874 | -0.021589 |
| SOLUSDT | short | 7,440 | 2,511 | 33.75% | 4,904 | 65.91% | 25 | 0.34% | -0.457939 | 0.017346 |
| XRPUSDT | long | 7,440 | 2,480 | 33.33% | 4,940 | 66.40% | 20 | 0.27% | -0.545001 | 0.002958 |
| XRPUSDT | short | 7,440 | 2,516 | 33.82% | 4,899 | 65.85% | 25 | 0.34% | -0.529212 | 0.018747 |
| XMRUSDT | long | 7,440 | 2,556 | 34.35% | 4,873 | 65.50% | 11 | 0.15% | -0.262078 | 0.032937 |
| XMRUSDT | short | 7,440 | 2,376 | 31.94% | 5,052 | 67.90% | 12 | 0.16% | -0.334970 | -0.039955 |
| BRUSDT | long | 7,440 | 2,601 | 34.96% | 4,806 | 64.60% | 33 | 0.44% | -0.223807 | 0.054618 |
| BRUSDT | short | 7,440 | 2,385 | 32.06% | 5,027 | 67.57% | 28 | 0.38% | -0.310182 | -0.031756 |
| INITUSDT | long | 7,440 | 2,663 | 35.79% | 4,722 | 63.47% | 55 | 0.74% | -0.044712 | 0.085659 |
| INITUSDT | short | 7,440 | 2,172 | 29.19% | 5,218 | 70.13% | 50 | 0.67% | -0.246659 | -0.116288 |
| SKYAIUSDT | long | 7,440 | 2,583 | 34.72% | 4,705 | 63.24% | 152 | 2.04% | -0.089460 | 0.063902 |
| SKYAIUSDT | short | 7,440 | 2,208 | 29.68% | 5,049 | 67.86% | 183 | 2.46% | -0.223217 | -0.069855 |
| HUSDT | long | 7,440 | 2,568 | 34.52% | 4,840 | 65.05% | 32 | 0.43% | -0.160988 | 0.042181 |
| HUSDT | short | 7,440 | 2,502 | 33.63% | 4,910 | 65.99% | 28 | 0.38% | -0.188701 | 0.014468 |
| SQDUSDT | long | 7,440 | 2,469 | 33.19% | 4,860 | 65.32% | 111 | 1.49% | -0.252668 | 0.016656 |
| SQDUSDT | short | 7,440 | 2,302 | 30.94% | 5,049 | 67.86% | 89 | 1.20% | -0.325843 | -0.056519 |
| ICNTUSDT | long | 7,440 | 2,256 | 30.32% | 5,059 | 68.00% | 125 | 1.68% | -0.254403 | -0.065053 |
| ICNTUSDT | short | 7,440 | 2,603 | 34.99% | 4,746 | 63.79% | 91 | 1.22% | -0.120823 | 0.068527 |
| IDOLUSDT | long | 7,440 | 2,726 | 36.64% | 4,612 | 61.99% | 102 | 1.37% | -0.098009 | 0.117538 |
| IDOLUSDT | short | 7,440 | 2,093 | 28.13% | 5,229 | 70.28% | 118 | 1.59% | -0.346560 | -0.131012 |
| TAGUSDT | long | 7,440 | 2,582 | 34.70% | 4,784 | 64.30% | 74 | 0.99% | -0.220106 | 0.055664 |
| TAGUSDT | short | 7,440 | 2,215 | 29.77% | 5,138 | 69.06% | 87 | 1.17% | -0.365185 | -0.089415 |
| AKEUSDT | long | 7,440 | 2,308 | 31.02% | 5,087 | 68.37% | 45 | 0.60% | -0.235149 | -0.061998 |
| AKEUSDT | short | 7,440 | 2,544 | 34.19% | 4,831 | 64.93% | 65 | 0.87% | -0.133147 | 0.040003 |
| BLESSUSDT | long | 7,440 | 2,449 | 32.92% | 4,913 | 66.03% | 78 | 1.05% | -0.167053 | 0.000918 |
| BLESSUSDT | short | 7,440 | 2,522 | 33.90% | 4,856 | 65.27% | 62 | 0.83% | -0.139320 | 0.028651 |
| HANAUSDT | long | 7,440 | 2,779 | 37.35% | 4,642 | 62.39% | 19 | 0.26% | -0.129740 | 0.124695 |
| HANAUSDT | short | 7,440 | 2,397 | 32.22% | 5,036 | 67.69% | 7 | 0.09% | -0.285993 | -0.031558 |

### Pooled label distribution

| Class | Count | Rate |
|---|---:|---:|
| +1 TP first | 93,782 | 33.17% |
| -1 SL first | 186,924 | 66.12% |
| 0 timeout | 2,014 | 0.71% |
| **Total** | **282,720** | 100.00% |

- Pooled mean r_net: **-0.321850**; pooled mean r_gross: 0.005352; mean exit bar: 6.862.

## Gaps and continuity

| Symbol | Combined rows | Gap segments (full series) | Missing bars (full series) | Dec-only gap segments | Nov→Dec boundary 5m contiguous | Dec feature-invalid rows | Label-NaN dropped L/S |
|---|---:|---:|---:|---:|---|---:|---|
| ADAUSDT | 312,673 | 1 | 1,535 | 0 | YES | 0 | 48/48 |
| BNBUSDT | 312,671 | 1 | 1,537 | 0 | YES | 0 | 48/48 |
| BTCUSDT | 312,669 | 1 | 1,539 | 0 | YES | 0 | 48/48 |
| DOGEUSDT | 312,674 | 1 | 1,534 | 0 | YES | 0 | 48/48 |
| ETHUSDT | 312,670 | 1 | 1,538 | 0 | YES | 0 | 48/48 |
| SOLUSDT | 312,671 | 1 | 1,537 | 0 | YES | 0 | 48/48 |
| XRPUSDT | 312,672 | 1 | 1,536 | 0 | YES | 0 | 48/48 |
| XMRUSDT | 208,800 | 0 | 0 | 0 | YES | 0 | 48/48 |
| BRUSDT | 185,895 | 0 | 0 | 0 | YES | 0 | 48/48 |
| INITUSDT | 178,482 | 0 | 0 | 0 | YES | 0 | 48/48 |
| SKYAIUSDT | 170,667 | 0 | 0 | 0 | YES | 0 | 48/48 |
| HUSDT | 158,286 | 0 | 0 | 0 | YES | 0 | 48/48 |
| SQDUSDT | 162,279 | 0 | 0 | 0 | YES | 0 | 48/48 |
| ICNTUSDT | 155,940 | 0 | 0 | 0 | YES | 0 | 48/48 |
| IDOLUSDT | 155,697 | 0 | 0 | 0 | YES | 0 | 48/48 |
| TAGUSDT | 149,625 | 0 | 0 | 0 | YES | 0 | 48/48 |
| AKEUSDT | 131,466 | 0 | 0 | 0 | YES | 0 | 48/48 |
| BLESSUSDT | 132,366 | 0 | 0 | 0 | YES | 0 | 48/48 |
| HANAUSDT | 131,478 | 0 | 0 | 0 | YES | 0 | 48/48 |

- Full-series gap segments across the 19 concatenated history+December series: 7; missing bars: 10,756.
- December-only gap segments: **0**; December feature-invalid rows: 0; December label-NaN dropped rows (long+short): 1,824 (final 48 bars per symbol with no complete forward window, both sides).
- December raw bars vs kept rows: December days per symbol = 26 × 288 bars; the dropped rows are the unresolved last 48 bars per side (label-NaN: 1,824) plus any feature-invalid bars (0 bars); no warm-up drop is expected because the history precedes December. The kept-row funnel reconciles exactly per symbol.

### Gap detail (history + December concatenated series)

- ADAUSDT: 1 segment(s): 2026-08-26 16:00 UTC → 2026-09-01 00:00 UTC (1,535 missing bars)
- BNBUSDT: 1 segment(s): 2026-08-26 15:50 UTC → 2026-09-01 00:00 UTC (1,537 missing bars)
- BTCUSDT: 1 segment(s): 2026-08-26 15:40 UTC → 2026-09-01 00:00 UTC (1,539 missing bars)
- DOGEUSDT: 1 segment(s): 2026-08-26 16:05 UTC → 2026-09-01 00:00 UTC (1,534 missing bars)
- ETHUSDT: 1 segment(s): 2026-08-26 15:45 UTC → 2026-09-01 00:00 UTC (1,538 missing bars)
- SOLUSDT: 1 segment(s): 2026-08-26 15:50 UTC → 2026-09-01 00:00 UTC (1,537 missing bars)
- XRPUSDT: 1 segment(s): 2026-08-26 15:55 UTC → 2026-09-01 00:00 UTC (1,536 missing bars)

## Feature pipeline verification against stored E15 parquet

The rebuild recomputes features/labels on the extended series; because all features are causal, the November rows must equal the stored E15 dataset values exactly. Checked on a full week (2026-11-20 → 2026-11-27 23:55 UTC), both sides:

| Symbol | Rows compared | Features compared | Max abs feature diff | Outcome fields | Exact match |
|---|---:|---:|---:|---|---|
| BTCUSDT | 4,608 | 45 | 0.000e+00 | label, exit_reason, exit_bar, r_gross, r_net, cost_atr, p_star (max diff <= 1e-6) | PASS |
| XMRUSDT | 4,608 | 45 | 0.000e+00 | label, exit_reason, exit_bar, r_gross, r_net, cost_atr, p_star (max diff <= 1e-6) | PASS |

## Feature column order (same 45 columns as E15 `feature_columns`)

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
33. `mtf_1h_ema_ratio`
34. `mtf_1h_close_vs_ema20`
35. `mtf_1h_atr_norm`
36. `mtf_1h_bb_pos`
37. `mtf_1h_rsi14`
38. `vol_ratio_24_288`
39. `atr_pct_rank_720`
40. `semivar_skew_24`
41. `volnorm_ret_24`
42. `take_profit_atr`
43. `stop_loss_atr`
44. `risk_reward_ratio`
45. `direction_sign`

## Schema (61 columns, identical to `e15_dataset_*.parquet`)

| # | Column | Dtype |
|---:|---|---|
| 1 | `symbol` | `string` |
| 2 | `timestamp` | `timestamp[ns, tz=UTC]` |
| 3 | `split` | `string` |
| 4 | `open` | `float64` |
| 5 | `high` | `float64` |
| 6 | `low` | `float64` |
| 7 | `close` | `float64` |
| 8 | `atr` | `float64` |
| 9 | `log_return_1` | `float32` |
| 10 | `log_return_3` | `float32` |
| 11 | `log_return_6` | `float32` |
| 12 | `log_return_12` | `float32` |
| 13 | `log_return_24` | `float32` |
| 14 | `log_return_72` | `float32` |
| 15 | `volatility_6` | `float32` |
| 16 | `sma_ratio_6` | `float32` |
| 17 | `volatility_24` | `float32` |
| 18 | `sma_ratio_24` | `float32` |
| 19 | `volatility_72` | `float32` |
| 20 | `sma_ratio_72` | `float32` |
| 21 | `volatility_168` | `float32` |
| 22 | `sma_ratio_168` | `float32` |
| 23 | `ema_ratio_12` | `float32` |
| 24 | `ema_ratio_26` | `float32` |
| 25 | `macd_normalized` | `float32` |
| 26 | `rsi_14` | `float32` |
| 27 | `atr_14_normalized` | `float32` |
| 28 | `bollinger_z_20` | `float32` |
| 29 | `stochastic_14` | `float32` |
| 30 | `volume_log_change_1` | `float32` |
| 31 | `volume_ratio_24` | `float32` |
| 32 | `volume_ratio_168` | `float32` |
| 33 | `candle_body` | `float32` |
| 34 | `high_low_range` | `float32` |
| 35 | `upper_shadow` | `float32` |
| 36 | `lower_shadow` | `float32` |
| 37 | `hour_sin` | `float32` |
| 38 | `hour_cos` | `float32` |
| 39 | `weekday_sin` | `float32` |
| 40 | `weekday_cos` | `float32` |
| 41 | `mtf_1h_ema_ratio` | `float32` |
| 42 | `mtf_1h_close_vs_ema20` | `float32` |
| 43 | `mtf_1h_atr_norm` | `float32` |
| 44 | `mtf_1h_bb_pos` | `float32` |
| 45 | `mtf_1h_rsi14` | `float32` |
| 46 | `vol_ratio_24_288` | `float32` |
| 47 | `atr_pct_rank_720` | `float32` |
| 48 | `semivar_skew_24` | `float32` |
| 49 | `volnorm_ret_24` | `float32` |
| 50 | `take_profit_atr` | `float32` |
| 51 | `stop_loss_atr` | `float32` |
| 52 | `risk_reward_ratio` | `float32` |
| 53 | `direction_sign` | `float32` |
| 54 | `label` | `int8` |
| 55 | `exit_reason` | `int8` |
| 56 | `exit_bar` | `int8` |
| 57 | `r_gross` | `float32` |
| 58 | `r_net` | `float32` |
| 59 | `cost_atr` | `float32` |
| 60 | `atr_signal` | `float32` |
| 61 | `p_star` | `float32` |

## Sanity checks asserted by the script

- Output schema names/dtypes equal `e15_build_dataset.build_schema()` (61 columns): PASS
- No duplicate (symbol, timestamp, direction_sign); long block then short block per symbol; timestamps ascending within each side: PASS
- No NaN/Inf in any of 45 stored features or label fields; label/exit_reason in {-1,0,1}; exit_reason == label; exit_bar in [1,48]: PASS
- p_star == (1.0 + cost_atr)/3.0 and atr_signal == stored atr: PASS
- All timestamps within 2026-12-01..2026-12-31: PASS
- Per-symbol readback row counts reconcile with built rows and total: PASS
- Build elapsed seconds: 36.01

