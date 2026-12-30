# E19 1h and 4h fee-aware modelling datasets manifest

- Generated at (UTC): `2026-12-27T15:03:17.066636+00:00`
- Script: `src/signal-ml/research_lab/experiments/e19_build_datasets.py`
- Symbols: 19 — 7 majors (`ADAUSDT`, `BNBUSDT`, `BTCUSDT`, `DOGEUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`) + 12 alts (`XMRUSDT`, `BRUSDT`, `INITUSDT`, `SKYAIUSDT`, `HUSDT`, `SQDUSDT`, `ICNTUSDT`, `IDOLUSDT`, `TAGUSDT`, `AKEUSDT`, `BLESSUSDT`, `HANAUSDT`)
- 5m sources per symbol: base CSV (`data/{SYMBOL}_5m.csv`) for majors + monthly extension `data/incoming_2026-12/5m_ext/{SYMBOL}/{SYMBOL}-5m-YYYY-MM.csv` (majors 2026-09..11; alts all listed 2025-01..2026-11) + December daily CSVs `data/incoming_2026-12/5m_daily_dec/{SYMBOL}/{SYMBOL}-5m-2026-12-DD.csv` (2026-12-01..26, all 19). Concatenated chronologically, overlaps deduped keep-last, gaps reported below.
- Resampling: 1h = 12 five-minute bars per bucket, 4h = 48 bars, 1d (MTF source only) = 288 bars; `resample(..., label='left', closed='left', origin='epoch')`; open=first, high=max, low=min, close=last, volume=sum; only buckets with exactly the required 5m bar count are kept, partial/empty buckets are dropped and counted.
- Features per dataset: 32 deduped repo candle features (`build_features`, atr_window=14, six `momentum_*` duplicates dropped) + 5 closed-candle MTF cols + 4 vol-regime cols + 4 barrier/request cols = **45** features (same count as E15; `direction_sign` is the last feature column).
- 1h dataset MTF block (`mtf_4h_*`): computed on complete 4h bars (48/48 5m bars) from the same 5m series and joined backward on `close_time = 4h bar open + 4h <= timestamp`; cols `mtf_4h_ema_ratio`=EMA20/EMA50 of 4h close, `mtf_4h_close_vs_ema20`=close/EMA20-1, `mtf_4h_atr_norm`=ATR14(4h)/close, `mtf_4h_bb_pos`=(close-SMA20)/(2*std20), `mtf_4h_rsi14`=RSI14(4h)/100.
- 4h dataset MTF block (`mtf_1d_*`): same 5 definitions computed on complete daily bars (288/288 5m bars), joined backward on `close_time = day open + 1d <= timestamp`, used only when at least 60 complete daily bars exist (all 19 symbols qualify; daily complete-bar counts are listed below).
- Vol-regime block (4) uses the SAME definitions and BAR COUNTS as E15: `vol_ratio_24_288` = std(log return, 24)/std(log return, 288); `atr_pct_rank_720` = causal rolling percentile rank (`<=` tie rule) of `atr_14_normalized` over the last 720 bars; `semivar_skew_24` = (RS+ - RS-)/(RS+ + RS-) over 24 bars; `volnorm_ret_24` = sum(last 24 log returns)/(std(log return, 288)*sqrt(24)). The counts are bars, not wall-clock: at 1h 24/288/720 bars = 24h/12d/30d, while at 4h they = 4d/48d/120d.
- Barrier/request columns (4): `take_profit_atr`=2.0, `stop_loss_atr`=1.0, `risk_reward_ratio`=2.0, `direction_sign`=+1 long / -1 short; both sides emitted per candle (long block then short block per symbol).
- Labels (`fee_aware_labels.labelled_bars`): tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, delta=0.0; next-bar-open entry, adverse-first same-bar ties, timeout marked to market; `p_star = (1.0 + cost_atr)/3.0`; entry_price is the next bar's open returned by the labeller; warm-up rows with NaN/Inf features and rows with NaN labels (last `horizon` bars) are dropped.
- Label horizons: 1h dataset horizon=**24** bars (24h max hold); 4h dataset horizon=**12** bars (48h max hold).
- Splits by timestamp: `dev` < 2026-01-01; `reuse` 2026-01-01..2026-08-31; `holdout` 2026-09-01..2026-11-30; `fresh_dec` >= 2026-12-01 (December 2026 fresh vintage).

## Output artifacts

| Dataset | Path | SHA-256 | Size (bytes) | Rows | Columns |
|---|---|---|---:|---:|---:|
| 1h | `src/signal-ml/research_lab/artifacts/e19_dataset_1h.parquet` | `114d1c3278a8fbb22671d350252182957cadd48dbc10f4c63129a21a0addcf7e` | 105,605,598 | 656,696 | 57 |
| 4h | `src/signal-ml/research_lab/artifacts/e19_dataset_4h.parquet` | `58593bdb68eb449744c3645fa9c885187c58672dad4ce258779f7e4d2b2fb6f0` | 21,422,840 | 143,438 | 57 |

## Schema

Columns per file: `symbol`, `timestamp` (timestamp[ns, UTC]), `split`, `close`/`atr`/`entry_price` (float64), `r_gross`/`cost_atr`/`r_net`/`p_star` (float32), `label`/`exit_bar` (int8), followed by the 45 feature columns (float32).

## Feature columns (45)

### 1h dataset features

`log_return_1`, `log_return_3`, `log_return_6`, `log_return_12`, `log_return_24`, `log_return_72`, `volatility_6`, `sma_ratio_6`, `volatility_24`, `sma_ratio_24`, `volatility_72`, `sma_ratio_72`, `volatility_168`, `sma_ratio_168`, `ema_ratio_12`, `ema_ratio_26`, `macd_normalized`, `rsi_14`, `atr_14_normalized`, `bollinger_z_20`, `stochastic_14`, `volume_log_change_1`, `volume_ratio_24`, `volume_ratio_168`, `candle_body`, `high_low_range`, `upper_shadow`, `lower_shadow`, `hour_sin`, `hour_cos`, `weekday_sin`, `weekday_cos`, `mtf_4h_ema_ratio`, `mtf_4h_close_vs_ema20`, `mtf_4h_atr_norm`, `mtf_4h_bb_pos`, `mtf_4h_rsi14`, `vol_ratio_24_288`, `atr_pct_rank_720`, `semivar_skew_24`, `volnorm_ret_24`, `take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio`, `direction_sign`

### 4h dataset features

`log_return_1`, `log_return_3`, `log_return_6`, `log_return_12`, `log_return_24`, `log_return_72`, `volatility_6`, `sma_ratio_6`, `volatility_24`, `sma_ratio_24`, `volatility_72`, `sma_ratio_72`, `volatility_168`, `sma_ratio_168`, `ema_ratio_12`, `ema_ratio_26`, `macd_normalized`, `rsi_14`, `atr_14_normalized`, `bollinger_z_20`, `stochastic_14`, `volume_log_change_1`, `volume_ratio_24`, `volume_ratio_168`, `candle_body`, `high_low_range`, `upper_shadow`, `lower_shadow`, `hour_sin`, `hour_cos`, `weekday_sin`, `weekday_cos`, `mtf_1d_ema_ratio`, `mtf_1d_close_vs_ema20`, `mtf_1d_atr_norm`, `mtf_1d_bb_pos`, `mtf_1d_rsi14`, `vol_ratio_24_288`, `atr_pct_rank_720`, `semivar_skew_24`, `volnorm_ret_24`, `take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio`, `direction_sign`

## Dataset 1h: split totals and label distribution

- Date range: `2024-01-30T23:00:00+00:00` → `2026-12-25T23:00:00+00:00`; rows: **656,696**

| Split | Rows | Share | Long | Short | +1 count | +1 rate | -1 count | -1 rate | 0 count | 0 rate | Mean r_gross | Mean r_net | Mean exit_bar |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dev | 331,088 | 50.417% | 165,544 | 165,544 | 103,820 | 31.357% | 213,440 | 64.466% | 13,828 | 4.177% | 0.001064 | -0.139028 | 6.753002 |
| reuse | 219,816 | 33.473% | 109,908 | 109,908 | 68,161 | 31.008% | 142,224 | 64.701% | 9,431 | 4.290% | -0.007046 | -0.128727 | 6.840585 |
| holdout | 82,992 | 12.638% | 41,496 | 41,496 | 25,889 | 31.195% | 53,167 | 64.063% | 3,936 | 4.743% | 0.003931 | -0.110310 | 6.957562 |
| fresh_dec | 22,800 | 3.472% | 11,400 | 11,400 | 7,121 | 31.232% | 14,755 | 64.715% | 924 | 4.053% | -0.003562 | -0.084758 | 6.782500 |

### Dataset 1h: rows per symbol and split, label rates, mean r_net

| Symbol | Group | Rows | dev | reuse | holdout | fresh_dec | +1 rate | -1 rate | 0 rate | Mean r_net | Mean exit_bar |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSDT | majors | 50,626 | 33,650 | 11,408 | 4,368 | 1,200 | 31.972% | 64.736% | 3.293% | -0.115954 | 6.520977 |
| BNBUSDT | majors | 50,624 | 33,650 | 11,406 | 4,368 | 1,200 | 32.502% | 64.592% | 2.906% | -0.202620 | 6.337093 |
| BTCUSDT | majors | 50,624 | 33,650 | 11,406 | 4,368 | 1,200 | 30.946% | 64.317% | 4.737% | -0.255441 | 6.813014 |
| DOGEUSDT | majors | 50,626 | 33,650 | 11,408 | 4,368 | 1,200 | 32.375% | 64.380% | 3.245% | -0.109579 | 6.527120 |
| ETHUSDT | majors | 50,624 | 33,650 | 11,406 | 4,368 | 1,200 | 31.766% | 64.319% | 3.915% | -0.162408 | 6.603034 |
| SOLUSDT | majors | 50,624 | 33,650 | 11,406 | 4,368 | 1,200 | 31.829% | 65.167% | 3.005% | -0.135502 | 6.409509 |
| XRPUSDT | majors | 50,626 | 33,650 | 11,408 | 4,368 | 1,200 | 31.701% | 64.192% | 4.107% | -0.148891 | 6.729744 |
| XMRUSDT | alts | 33,314 | 16,082 | 11,664 | 4,368 | 1,200 | 30.657% | 65.768% | 3.575% | -0.149963 | 6.625983 |
| BRUSDT | alts | 29,496 | 12,264 | 11,664 | 4,368 | 1,200 | 29.357% | 63.612% | 7.031% | -0.154632 | 7.654156 |
| INITUSDT | alts | 28,260 | 11,028 | 11,664 | 4,368 | 1,200 | 31.331% | 65.053% | 3.616% | -0.089125 | 6.641861 |
| SKYAIUSDT | alts | 26,958 | 9,726 | 11,664 | 4,368 | 1,200 | 31.660% | 63.250% | 5.089% | -0.039730 | 7.041398 |
| HUSDT | alts | 24,894 | 7,662 | 11,664 | 4,368 | 1,200 | 30.180% | 64.152% | 5.668% | -0.068804 | 7.292520 |
| SQDUSDT | alts | 25,560 | 8,328 | 11,664 | 4,368 | 1,200 | 31.248% | 64.844% | 3.908% | -0.082832 | 6.761698 |
| ICNTUSDT | alts | 24,504 | 7,272 | 11,664 | 4,368 | 1,200 | 30.301% | 65.381% | 4.318% | -0.095502 | 6.895731 |
| IDOLUSDT | alts | 24,462 | 7,230 | 11,664 | 4,368 | 1,200 | 29.904% | 64.128% | 5.968% | -0.095284 | 7.300098 |
| TAGUSDT | alts | 23,450 | 6,218 | 11,664 | 4,368 | 1,200 | 30.320% | 64.350% | 5.330% | -0.081192 | 7.150874 |
| AKEUSDT | alts | 20,424 | 3,192 | 11,664 | 4,368 | 1,200 | 29.563% | 63.822% | 6.615% | -0.065486 | 7.616627 |
| BLESSUSDT | alts | 20,574 | 3,342 | 11,664 | 4,368 | 1,200 | 30.558% | 64.198% | 5.244% | -0.059677 | 7.219403 |
| HANAUSDT | alts | 20,426 | 3,194 | 11,664 | 4,368 | 1,200 | 29.942% | 64.717% | 5.341% | -0.101399 | 7.251297 |

## Dataset 4h: split totals and label distribution

- Date range: `2024-04-29T20:00:00+00:00` → `2026-12-24T20:00:00+00:00`; rows: **143,438**

| Split | Rows | Share | Long | Short | +1 count | +1 rate | -1 count | -1 rate | 0 count | 0 rate | Mean r_gross | Mean r_net | Mean exit_bar |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dev | 63,076 | 43.974% | 31,538 | 31,538 | 16,506 | 26.168% | 37,093 | 58.807% | 9,477 | 15.025% | -0.001095 | -0.070254 | 5.607442 |
| reuse | 54,142 | 37.746% | 27,071 | 27,071 | 13,658 | 25.226% | 31,109 | 57.458% | 9,375 | 17.316% | 0.001296 | -0.055063 | 5.794282 |
| holdout | 20,748 | 14.465% | 10,374 | 10,374 | 5,478 | 26.403% | 11,893 | 57.321% | 3,377 | 16.276% | 0.020746 | -0.031040 | 5.724407 |
| fresh_dec | 5,472 | 3.815% | 2,736 | 2,736 | 1,390 | 25.402% | 3,038 | 55.519% | 1,044 | 19.079% | 0.035505 | -4.523799e-05 | 6.013706 |

### Dataset 4h: rows per symbol and split, label rates, mean r_net

| Symbol | Group | Rows | dev | reuse | holdout | fresh_dec | +1 rate | -1 rate | 0 rate | Mean r_net | Mean exit_bar |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSDT | majors | 11,566 | 7,334 | 2,852 | 1,092 | 288 | 26.517% | 59.251% | 14.231% | -0.055626 | 5.527581 |
| BNBUSDT | majors | 11,564 | 7,334 | 2,850 | 1,092 | 288 | 27.188% | 59.460% | 13.352% | -0.098398 | 5.437565 |
| BTCUSDT | majors | 11,564 | 7,334 | 2,850 | 1,092 | 288 | 27.352% | 59.728% | 12.919% | -0.109125 | 5.417330 |
| DOGEUSDT | majors | 11,566 | 7,334 | 2,852 | 1,092 | 288 | 26.561% | 59.156% | 14.283% | -0.057203 | 5.550061 |
| ETHUSDT | majors | 11,564 | 7,334 | 2,850 | 1,092 | 288 | 26.652% | 59.166% | 14.182% | -0.076414 | 5.506053 |
| SOLUSDT | majors | 11,564 | 7,334 | 2,850 | 1,092 | 288 | 27.975% | 60.455% | 11.570% | -0.055046 | 5.354808 |
| XRPUSDT | majors | 11,566 | 7,334 | 2,852 | 1,092 | 288 | 26.647% | 57.271% | 16.082% | -0.044966 | 5.673353 |
| XMRUSDT | alts | 7,238 | 2,942 | 2,916 | 1,092 | 288 | 24.606% | 58.483% | 16.911% | -0.073433 | 5.829373 |
| BRUSDT | alts | 6,282 | 1,986 | 2,916 | 1,092 | 288 | 22.588% | 55.174% | 22.238% | -0.064348 | 6.211716 |
| INITUSDT | alts | 5,974 | 1,678 | 2,916 | 1,092 | 288 | 24.791% | 57.817% | 17.392% | -0.048969 | 5.787077 |
| SKYAIUSDT | alts | 5,648 | 1,352 | 2,916 | 1,092 | 288 | 24.628% | 57.436% | 17.936% | -0.036343 | 5.859419 |
| HUSDT | alts | 5,132 | 836 | 2,916 | 1,092 | 288 | 24.552% | 54.540% | 20.908% | 0.000876 | 6.095674 |
| SQDUSDT | alts | 5,298 | 1,002 | 2,916 | 1,092 | 288 | 26.274% | 56.625% | 17.101% | 0.000609 | 5.867120 |
| ICNTUSDT | alts | 5,034 | 738 | 2,916 | 1,092 | 288 | 26.281% | 57.708% | 16.011% | -0.004033 | 5.713548 |
| IDOLUSDT | alts | 5,024 | 728 | 2,916 | 1,092 | 288 | 24.224% | 57.046% | 18.730% | -0.059453 | 5.964172 |
| TAGUSDT | alts | 4,772 | 476 | 2,916 | 1,092 | 288 | 23.512% | 56.412% | 20.075% | -0.046862 | 6.070201 |
| AKEUSDT | alts | 4,014 | 0 | 2,634 | 1,092 | 288 | 22.422% | 51.819% | 25.760% | -0.011795 | 6.463378 |
| BLESSUSDT | alts | 4,052 | 0 | 2,672 | 1,092 | 288 | 23.248% | 54.738% | 22.014% | -0.027572 | 6.110809 |
| HANAUSDT | alts | 4,016 | 0 | 2,636 | 1,092 | 288 | 23.879% | 55.802% | 20.319% | -0.045875 | 6.119771 |

## Candle-count reconciliation (5m vs 1h/4h) and dropped buckets

| Symbol | Group | 5m rows | 1h candles | 5m/12 | 1h buckets dropped | 4h candles | 5m/48 | 4h buckets dropped | 1d complete bars | Gaps | Missing 5m bars |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSDT | majors | 312,673 | 26,056 | 26,056.1 | 128 | 6,514 | 6,514.0 | 32 | 1,085 | 1 | 1,535 |
| BNBUSDT | majors | 312,671 | 26,055 | 26,055.9 | 129 | 6,513 | 6,514.0 | 33 | 1,085 | 1 | 1,537 |
| BTCUSDT | majors | 312,669 | 26,055 | 26,055.8 | 129 | 6,513 | 6,513.9 | 33 | 1,085 | 1 | 1,539 |
| DOGEUSDT | majors | 312,674 | 26,056 | 26,056.2 | 128 | 6,514 | 6,514.0 | 32 | 1,085 | 1 | 1,534 |
| ETHUSDT | majors | 312,670 | 26,055 | 26,055.8 | 129 | 6,513 | 6,514.0 | 33 | 1,085 | 1 | 1,538 |
| SOLUSDT | majors | 312,671 | 26,055 | 26,055.9 | 129 | 6,513 | 6,514.0 | 33 | 1,085 | 1 | 1,537 |
| XRPUSDT | majors | 312,672 | 26,056 | 26,056.0 | 128 | 6,514 | 6,514.0 | 32 | 1,085 | 1 | 1,536 |
| XMRUSDT | alts | 208,800 | 17,400 | 17,400.0 | 0 | 4,350 | 4,350.0 | 0 | 725 | 0 | 0 |
| BRUSDT | alts | 185,895 | 15,491 | 15,491.2 | 1 | 3,872 | 3,872.8 | 1 | 645 | 0 | 0 |
| INITUSDT | alts | 178,482 | 14,873 | 14,873.5 | 1 | 3,718 | 3,718.4 | 1 | 619 | 0 | 0 |
| SKYAIUSDT | alts | 170,667 | 14,222 | 14,222.2 | 1 | 3,555 | 3,555.6 | 1 | 592 | 0 | 0 |
| HUSDT | alts | 158,286 | 13,190 | 13,190.5 | 1 | 3,297 | 3,297.6 | 1 | 549 | 0 | 0 |
| SQDUSDT | alts | 162,279 | 13,523 | 13,523.2 | 1 | 3,380 | 3,380.8 | 1 | 563 | 0 | 0 |
| ICNTUSDT | alts | 155,940 | 12,995 | 12,995.0 | 0 | 3,248 | 3,248.8 | 1 | 541 | 0 | 0 |
| IDOLUSDT | alts | 155,697 | 12,974 | 12,974.8 | 1 | 3,243 | 3,243.7 | 1 | 540 | 0 | 0 |
| TAGUSDT | alts | 149,625 | 12,468 | 12,468.8 | 1 | 3,117 | 3,117.2 | 1 | 519 | 0 | 0 |
| AKEUSDT | alts | 131,466 | 10,955 | 10,955.5 | 1 | 2,738 | 2,738.9 | 1 | 456 | 0 | 0 |
| BLESSUSDT | alts | 132,366 | 11,030 | 11,030.5 | 1 | 2,757 | 2,757.6 | 1 | 459 | 0 | 0 |
| HANAUSDT | alts | 131,478 | 10,956 | 10,956.5 | 1 | 2,739 | 2,739.1 | 1 | 456 | 0 | 0 |
| **total** | — | 4,109,681 | 342,465 | 342,473.4 | 910 | 85,608 | 85,618.4 | 239 | 14,259 | 7 | 10,756 |

- 1h dataset: complete buckets kept = 342,465; partial/empty buckets dropped = 910 (of which non-empty partial = 16).
- 4h dataset: complete buckets kept = 85,608; partial/empty buckets dropped = 239 (of which non-empty partial = 17).

## Per-symbol 5m funnel and gaps

| Symbol | Group | Files | 5m raw rows | Deduped overlaps | First 5m ts | Last 5m ts | Gap segments | Missing 5m bars | Warm-up dropped 1h/4h | Label-NaN dropped 1h L/S | Label-NaN dropped 4h L/S |
|---|---|---:|---:|---:|---|---|---:|---:|---|---|---|
| ADAUSDT | majors | 30 | 312,673 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,535 | 719/719 | 24/24 | 12/12 |
| BNBUSDT | majors | 30 | 312,671 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,537 | 719/719 | 24/24 | 12/12 |
| BTCUSDT | majors | 30 | 312,669 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,539 | 719/719 | 24/24 | 12/12 |
| DOGEUSDT | majors | 30 | 312,674 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,534 | 719/719 | 24/24 | 12/12 |
| ETHUSDT | majors | 30 | 312,670 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,538 | 719/719 | 24/24 | 12/12 |
| SOLUSDT | majors | 30 | 312,671 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,537 | 719/719 | 24/24 | 12/12 |
| XRPUSDT | majors | 30 | 312,672 | 0 | `2024-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 1 | 1,536 | 719/719 | 24/24 | 12/12 |
| XMRUSDT | alts | 49 | 208,800 | 0 | `2025-01-01T00:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| BRUSDT | alts | 47 | 185,895 | 0 | `2025-03-21T12:45:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| INITUSDT | alts | 46 | 178,482 | 0 | `2025-04-16T06:30:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| SKYAIUSDT | alts | 45 | 170,667 | 0 | `2025-05-13T09:45:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| HUSDT | alts | 44 | 158,286 | 0 | `2025-06-25T09:30:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| SQDUSDT | alts | 44 | 162,279 | 0 | `2025-06-11T12:45:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| ICNTUSDT | alts | 43 | 155,940 | 0 | `2025-07-03T13:00:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| IDOLUSDT | alts | 43 | 155,697 | 0 | `2025-07-04T09:15:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| TAGUSDT | alts | 43 | 149,625 | 0 | `2025-07-25T11:15:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| AKEUSDT | alts | 41 | 131,466 | 0 | `2025-09-26T12:30:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| BLESSUSDT | alts | 41 | 132,366 | 0 | `2025-09-23T09:30:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |
| HANAUSDT | alts | 41 | 131,478 | 0 | `2025-09-26T11:30:00+00:00` | `2026-12-26T23:55:00+00:00` | 0 | 0 | 719/719 | 24/24 | 12/12 |

### Gap detail (5m series, all three sources concatenated)

- ADAUSDT: 1 gap(s), 1,535 missing 5m bars: 2026-08-26T16:00:00+00:00 → 2026-09-01T00:00:00+00:00 (1,535 missing 5m bars) (Nov→Dec boundary contiguous=True).
- BNBUSDT: 1 gap(s), 1,537 missing 5m bars: 2026-08-26T15:50:00+00:00 → 2026-09-01T00:00:00+00:00 (1,537 missing 5m bars) (Nov→Dec boundary contiguous=True).
- BTCUSDT: 1 gap(s), 1,539 missing 5m bars: 2026-08-26T15:40:00+00:00 → 2026-09-01T00:00:00+00:00 (1,539 missing 5m bars) (Nov→Dec boundary contiguous=True).
- DOGEUSDT: 1 gap(s), 1,534 missing 5m bars: 2026-08-26T16:05:00+00:00 → 2026-09-01T00:00:00+00:00 (1,534 missing 5m bars) (Nov→Dec boundary contiguous=True).
- ETHUSDT: 1 gap(s), 1,538 missing 5m bars: 2026-08-26T15:45:00+00:00 → 2026-09-01T00:00:00+00:00 (1,538 missing 5m bars) (Nov→Dec boundary contiguous=True).
- SOLUSDT: 1 gap(s), 1,537 missing 5m bars: 2026-08-26T15:50:00+00:00 → 2026-09-01T00:00:00+00:00 (1,537 missing 5m bars) (Nov→Dec boundary contiguous=True).
- XRPUSDT: 1 gap(s), 1,536 missing 5m bars: 2026-08-26T15:55:00+00:00 → 2026-09-01T00:00:00+00:00 (1,536 missing 5m bars) (Nov→Dec boundary contiguous=True).
- XMRUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- BRUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- INITUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- SKYAIUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- HUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- SQDUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- ICNTUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- IDOLUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- TAGUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- AKEUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- BLESSUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).
- HANAUSDT: no gaps (strictly 5m contiguous; Nov→Dec boundary 5m contiguous=True).

## Fresh December 2026 coverage

- 1h: fresh_dec rows = **22,800** across 19 symbols; per-symbol: ADAUSDT:1,200, BNBUSDT:1,200, BTCUSDT:1,200, DOGEUSDT:1,200, ETHUSDT:1,200, SOLUSDT:1,200, XRPUSDT:1,200, XMRUSDT:1,200, BRUSDT:1,200, INITUSDT:1,200, SKYAIUSDT:1,200, HUSDT:1,200, SQDUSDT:1,200, ICNTUSDT:1,200, IDOLUSDT:1,200, TAGUSDT:1,200, AKEUSDT:1,200, BLESSUSDT:1,200, HANAUSDT:1,200
- 4h: fresh_dec rows = **5,472** across 19 symbols; per-symbol: ADAUSDT:288, BNBUSDT:288, BTCUSDT:288, DOGEUSDT:288, ETHUSDT:288, SOLUSDT:288, XRPUSDT:288, XMRUSDT:288, BRUSDT:288, INITUSDT:288, SKYAIUSDT:288, HUSDT:288, SQDUSDT:288, ICNTUSDT:288, IDOLUSDT:288, TAGUSDT:288, AKEUSDT:288, BLESSUSDT:288, HANAUSDT:288
- Every symbol has fresh_dec rows in both datasets: PASS

## Sanity checks (asserted by script)

- Source 5m series deduplicated (keep-last), sorted, gaps reported: PASS
- Resampled buckets kept only when exact 12/48/288 5m-bar count; partial/empty counted: PASS
- Output schema, dtypes, timestamp UTC, no NaT: PASS
- No duplicate (symbol, timestamp, direction_sign); long block then short block; timestamps ascending: PASS
- No NaN/Inf in any of the 45 features or stored outcome fields: PASS
- label in {-1,0,1}; exit_bar in [1, horizon]; p_star == (1+cost_atr)/3; entry_price finite: PASS
- Split boundary checks (dev/reuse/holdout/fresh_dec timestamp windows): PASS
- Per-symbol rows, split rows and label counts reconcile against parquet readback: PASS
- All four splits populated; every symbol has fresh_dec rows in both datasets: PASS

## Notes

- Majors' 5m history has a gap 2026-08-26 → 2026-09-01 (base CSV ends before extension); complete resampled buckets are only built from buckets with the exact bar count, so partial buckets around the gap are among the dropped buckets above. No data is bridged or fabricated.
- Label right edge: the final horizon bars (24 at 1h, 12 at 4h) per symbol have NaN labels and are dropped (counted above), matching the fee-aware labeller contract.
- Row ordering: symbol-major (majors then alts), within each symbol all long rows then all short rows, each ascending by timestamp.
- Vol-regime bar counts 24/288/720 represent different wall-clock durations at 1h vs 4h (see above).

- Build elapsed seconds: 20.19

