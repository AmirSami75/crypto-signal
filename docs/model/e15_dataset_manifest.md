# E15 pooled 5m modelling dataset manifest

- Generated at (UTC): `2026-12-27T13:53:51.865520+00:00`
- Script: `src/signal-ml/research_lab/experiments/e15_build_dataset.py`
- Deterministic seed: `20261227` (no stochastic steps in the build)
- Interval: `5m` | ATR window: `14`
- Symbols: 7 majors (`ADAUSDT`, `BNBUSDT`, `BTCUSDT`, `DOGEUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`) + 12 alts (`XMRUSDT`, `BRUSDT`, `INITUSDT`, `SKYAIUSDT`, `HUSDT`, `SQDUSDT`, `ICNTUSDT`, `IDOLUSDT`, `TAGUSDT`, `AKEUSDT`, `BLESSUSDT`, `HANAUSDT`)
- Sides per candle: both — `direction_sign=+1` (long) and `direction_sign=-1` (short)
- Barrier parameters: `take_profit_atr=2.0`, `stop_loss_atr=1.0`, `risk_reward_ratio=2.0`
- Label config (`fee_aware_labels.labelled_bars`): `tp_atr=2.0`, `sl_atr=1.0`, `horizon=48`, `atr_window=14`, `cost_bps=14.0`, `delta=0.0`, next-bar-open entry, adverse-first ties, timeout marked to market
- `p_star = (sl_atr + cost_atr) / (tp_atr + sl_atr)` = `(1.0 + cost_atr) / 3.0`
- Splits: `dev` = timestamp < 2026-01-01; `reuse` = 2026-01-01 <= timestamp < 2026-09-01 (previously scored block, dev-gate only); `holdout` = timestamp >= 2026-09-01 (fresh sealed vintage, not scored before)

## Output artifacts

Two files are written (majors, alts), so neither exceeds roughly 2 GB. Pooled total is 7,905,628 rows.

| Group | Path | SHA-256 | Size (bytes) | Rows | Columns |
|---|---|---|---:|---:|---:|
| majors | `src/signal-ml/research_lab/artifacts/e15_dataset_majors.parquet` | `638dd33384a73f3333e02fd406031be10096107ad5f9400e25253ca6912b950c` | 1,019,919,844 | 4,261,830 | 61 |
| alts | `src/signal-ml/research_lab/artifacts/e15_dataset_alts.parquet` | `e69626ca2c4355cacf360045a495caa8a430f70c52e26a49ca976a3f0a5be69b` | 764,178,388 | 3,643,798 | 61 |

## Schema / columns and dtypes

Total columns: **61** (3 metadata + 5 raw OHLC/ATR + 45 features + 8 label/outcome fields).

| # | Column | Dtype | Group |
|---:|---|---|---|
| 1 | `symbol` | `string` | metadata |
| 2 | `timestamp` | `timestamp[ns, tz=UTC]` | metadata |
| 3 | `split` | `string` | metadata |
| 4 | `open` | `float64` | raw OHLC/ATR |
| 5 | `high` | `float64` | raw OHLC/ATR |
| 6 | `low` | `float64` | raw OHLC/ATR |
| 7 | `close` | `float64` | raw OHLC/ATR |
| 8 | `atr` | `float64` | raw OHLC/ATR |
| 9 | `log_return_1` | `float32` | feature |
| 10 | `log_return_3` | `float32` | feature |
| 11 | `log_return_6` | `float32` | feature |
| 12 | `log_return_12` | `float32` | feature |
| 13 | `log_return_24` | `float32` | feature |
| 14 | `log_return_72` | `float32` | feature |
| 15 | `volatility_6` | `float32` | feature |
| 16 | `sma_ratio_6` | `float32` | feature |
| 17 | `volatility_24` | `float32` | feature |
| 18 | `sma_ratio_24` | `float32` | feature |
| 19 | `volatility_72` | `float32` | feature |
| 20 | `sma_ratio_72` | `float32` | feature |
| 21 | `volatility_168` | `float32` | feature |
| 22 | `sma_ratio_168` | `float32` | feature |
| 23 | `ema_ratio_12` | `float32` | feature |
| 24 | `ema_ratio_26` | `float32` | feature |
| 25 | `macd_normalized` | `float32` | feature |
| 26 | `rsi_14` | `float32` | feature |
| 27 | `atr_14_normalized` | `float32` | feature |
| 28 | `bollinger_z_20` | `float32` | feature |
| 29 | `stochastic_14` | `float32` | feature |
| 30 | `volume_log_change_1` | `float32` | feature |
| 31 | `volume_ratio_24` | `float32` | feature |
| 32 | `volume_ratio_168` | `float32` | feature |
| 33 | `candle_body` | `float32` | feature |
| 34 | `high_low_range` | `float32` | feature |
| 35 | `upper_shadow` | `float32` | feature |
| 36 | `lower_shadow` | `float32` | feature |
| 37 | `hour_sin` | `float32` | feature |
| 38 | `hour_cos` | `float32` | feature |
| 39 | `weekday_sin` | `float32` | feature |
| 40 | `weekday_cos` | `float32` | feature |
| 41 | `mtf_1h_ema_ratio` | `float32` | feature |
| 42 | `mtf_1h_close_vs_ema20` | `float32` | feature |
| 43 | `mtf_1h_atr_norm` | `float32` | feature |
| 44 | `mtf_1h_bb_pos` | `float32` | feature |
| 45 | `mtf_1h_rsi14` | `float32` | feature |
| 46 | `vol_ratio_24_288` | `float32` | feature |
| 47 | `atr_pct_rank_720` | `float32` | feature |
| 48 | `semivar_skew_24` | `float32` | feature |
| 49 | `volnorm_ret_24` | `float32` | feature |
| 50 | `take_profit_atr` | `float32` | feature (barrier param) |
| 51 | `stop_loss_atr` | `float32` | feature (barrier param) |
| 52 | `risk_reward_ratio` | `float32` | feature (barrier param) |
| 53 | `direction_sign` | `float32` | feature (barrier param) |
| 54 | `label` | `int8` | label/outcome |
| 55 | `exit_reason` | `int8` | label/outcome |
| 56 | `exit_bar` | `int8` | label/outcome |
| 57 | `r_gross` | `float32` | label/outcome |
| 58 | `r_net` | `float32` | label/outcome |
| 59 | `cost_atr` | `float32` | label/outcome |
| 60 | `atr_signal` | `float32` | label/outcome |
| 61 | `p_star` | `float32` | label/outcome |

## Feature configuration

- Feature count: **45**
- 42-column bundle order authority: `src/signal-ml/artifacts/models/_pooled_5m.metadata.json` feature_columns (confirmed equal to the expected 42-column order)
- Dropped duplicate columns (exact monotone duplicates of `log_return_*`, L02): `momentum_1`, `momentum_3`, `momentum_6`, `momentum_12`, `momentum_24`, `momentum_72`
- Repo-32 kept candle features: `log_return_1`, `log_return_3`, `log_return_6`, `log_return_12`, `log_return_24`, `log_return_72`, `volatility_6`, `sma_ratio_6`, `volatility_24`, `sma_ratio_24`, `volatility_72`, `sma_ratio_72`, `volatility_168`, `sma_ratio_168`, `ema_ratio_12`, `ema_ratio_26`, `macd_normalized`, `rsi_14`, `atr_14_normalized`, `bollinger_z_20`, `stochastic_14`, `volume_log_change_1`, `volume_ratio_24`, `volume_ratio_168`, `candle_body`, `high_low_range`, `upper_shadow`, `lower_shadow`, `hour_sin`, `hour_cos`, `weekday_sin`, `weekday_cos`
- Closed-candle 1h MTF block (5): resampled from the same 5m series using only hours with all 12 5m candles present (`count == 12`); hourly indicator values are joined backward with `close_time = hour_open + 1h <= 5m timestamp` (`merge_asof(direction='backward', allow_exact_matches=True)`). Columns: `mtf_1h_ema_ratio` = EMA20/EMA50 hourly close; `mtf_1h_close_vs_ema20` = close/EMA20 - 1; `mtf_1h_atr_norm` = ATR14/close; `mtf_1h_bb_pos` = (close - SMA20)/(2*std20); `mtf_1h_rsi14` = RSI14/100 (0-1 scale, matching repo `rsi_14`).
- Vol-regime block (4): `vol_ratio_24_288` = std(log return, 24)/std(log return, 288); `atr_pct_rank_720` = causal rolling percentile rank (`<=` tie rule) of `atr_14_normalized` over the last 720 bars; `semivar_skew_24` = (RS+ - RS-)/(RS+ + RS-) over last 24 bars with RS+ = sum(max(r,0)^2), RS- = sum(max(-r,0)^2); `volnorm_ret_24` = sum(last 24 log returns)/(std(log return, 288)*sqrt(24)).
- Barrier/request columns (4): `take_profit_atr`=2.0, `stop_loss_atr`=1.0, `risk_reward_ratio`=2.0, `direction_sign`=+1 (long) / -1 (short).
- Warm-up rule: any row with NaN/Inf in the modelled candle features (repo-32 + MTF + vol-regime) or non-finite/non-positive ATR is dropped; no NaNs remain in stored features.
- Row ordering: symbol-major in output order (majors: ADAUSDT, BNBUSDT, BTCUSDT, DOGEUSDT, ETHUSDT, SOLUSDT, XRPUSDT; alts: XMRUSDT, BRUSDT, INITUSDT, SKYAIUSDT, HUSDT, SQDUSDT, ICNTUSDT, IDOLUSDT, TAGUSDT, AKEUSDT, BLESSUSDT, HANAUSDT); within each symbol all long rows then all short rows, each sorted ascending by timestamp.

## Pooled reconciliation

- Total stored rows: **7,905,628**
- Sum of per-symbol processed candidate rows: 7,905,628 (match: `True`)
- Sum of per-symbol long rows + per-symbol short rows: 3,952,814 + 3,952,814 = 7,905,628
- Split row total check: dev=4,273,668 + reuse=2,637,880 + holdout=994,080 = 7,905,628 (match: `True`)
- Per-file parquet metadata rows equal readback rows and processed sums: PASS (majors=4,261,830; alts=3,643,798)

## Split totals and label distribution (pooled both sides and groups)

| Split | Rows | Share | Long | Short | +1 count | +1 rate | -1 count | -1 rate | 0 count | 0 rate | Mean r_gross | Mean r_net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dev | 4,273,668 | 54.059% | 2,136,834 | 2,136,834 | 1,429,391 | 33.446% | 2,827,607 | 66.163% | 16,670 | 0.390% | 0.009073 | -0.568016 |
| reuse | 2,637,880 | 33.367% | 1,318,940 | 1,318,940 | 874,340 | 33.146% | 1,749,447 | 66.320% | 14,093 | 0.534% | 0.002202 | -0.513901 |
| holdout | 994,080 | 12.574% | 497,040 | 497,040 | 329,931 | 33.190% | 658,827 | 66.275% | 5,322 | 0.535% | 0.003562 | -0.470870 |

### By group and split

| Group | Split | Rows | +1 rate | -1 rate | 0 rate | Mean r_net |
|---|---|---:|---:|---:|---:|---:|
| majors | dev | 2,937,326 | 33.688% | 66.035% | 0.277% | -0.660149 |
| majors | reuse | 958,264 | 33.575% | 66.100% | 0.325% | -0.863723 |
| majors | holdout | 366,240 | 33.336% | 66.300% | 0.364% | -0.786412 |
| alts | dev | 1,336,342 | 32.915% | 66.446% | 0.639% | -0.365504 |
| alts | reuse | 1,679,616 | 32.901% | 66.446% | 0.653% | -0.314318 |
| alts | holdout | 627,840 | 33.104% | 66.261% | 0.635% | -0.286804 |

## By symbol

| Symbol | Group | Rows | dev | reuse | holdout | +1 rate | -1 rate | 0 rate | Mean r_net | Exit bar mean |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSDT | majors | 608,836 | 419,618 | 136,898 | 52,320 | 33.480% | 66.244% | 0.276% | -0.484404 | 6.132734 |
| BNBUSDT | majors | 608,832 | 419,618 | 136,894 | 52,320 | 33.768% | 65.975% | 0.258% | -0.920781 | 6.011236 |
| BTCUSDT | majors | 608,828 | 419,618 | 136,890 | 52,320 | 33.936% | 65.743% | 0.321% | -1.158347 | 5.926242 |
| DOGEUSDT | majors | 608,838 | 419,618 | 136,900 | 52,320 | 33.504% | 66.167% | 0.329% | -0.520799 | 6.235570 |
| ETHUSDT | majors | 608,830 | 419,618 | 136,892 | 52,320 | 33.694% | 65.945% | 0.362% | -0.741295 | 6.242238 |
| SOLUSDT | majors | 608,832 | 419,618 | 136,894 | 52,320 | 33.519% | 66.233% | 0.249% | -0.534917 | 6.109738 |
| XRPUSDT | majors | 608,834 | 419,618 | 136,896 | 52,320 | 33.528% | 66.198% | 0.274% | -0.656872 | 6.163800 |
| XMRUSDT | alts | 401,090 | 208,802 | 139,968 | 52,320 | 33.354% | 66.491% | 0.155% | -0.471492 | 6.001521 |
| BRUSDT | alts | 355,236 | 162,948 | 139,968 | 52,320 | 32.204% | 66.578% | 1.218% | -0.556596 | 7.404078 |
| INITUSDT | alts | 340,454 | 148,166 | 139,968 | 52,320 | 33.303% | 66.289% | 0.407% | -0.332182 | 6.337623 |
| SKYAIUSDT | alts | 324,824 | 132,536 | 139,968 | 52,320 | 32.942% | 66.279% | 0.779% | -0.279341 | 6.826081 |
| HUSDT | alts | 300,062 | 107,774 | 139,968 | 52,320 | 33.212% | 66.238% | 0.550% | -0.220684 | 6.704954 |
| SQDUSDT | alts | 308,048 | 115,760 | 139,968 | 52,320 | 33.508% | 66.203% | 0.289% | -0.314167 | 6.248916 |
| ICNTUSDT | alts | 295,370 | 103,082 | 139,968 | 52,320 | 32.969% | 66.412% | 0.619% | -0.279394 | 6.774984 |
| IDOLUSDT | alts | 294,884 | 102,596 | 139,968 | 52,320 | 32.531% | 66.619% | 0.849% | -0.335838 | 7.096669 |
| TAGUSDT | alts | 282,740 | 90,452 | 139,968 | 52,320 | 33.131% | 66.341% | 0.528% | -0.273307 | 6.785832 |
| AKEUSDT | alts | 246,422 | 54,134 | 139,968 | 52,320 | 32.216% | 66.679% | 1.105% | -0.216513 | 7.401068 |
| BLESSUSDT | alts | 248,222 | 55,934 | 139,968 | 52,320 | 33.059% | 66.424% | 0.517% | -0.213439 | 6.680423 |
| HANAUSDT | alts | 246,446 | 54,158 | 139,968 | 52,320 | 32.635% | 66.447% | 0.918% | -0.314925 | 7.330490 |

## Fresh holdout coverage

- majors: holdout rows = **366,240** (long 183,120 / short 183,120; +1 33.336%, -1 66.300%, 0 0.364%, mean r_net -0.786412)
- alts: holdout rows = **627,840** (long 313,920 / short 313,920; +1 33.104%, -1 66.261%, 0 0.635%, mean r_net -0.286804)
- Every symbol has holdout rows: PASS (ADAUSDT:52,320, BNBUSDT:52,320, BTCUSDT:52,320, DOGEUSDT:52,320, ETHUSDT:52,320, SOLUSDT:52,320, XRPUSDT:52,320, XMRUSDT:52,320, BRUSDT:52,320, INITUSDT:52,320, SKYAIUSDT:52,320, HUSDT:52,320, SQDUSDT:52,320, ICNTUSDT:52,320, IDOLUSDT:52,320, TAGUSDT:52,320, AKEUSDT:52,320, BLESSUSDT:52,320, HANAUSDT:52,320)
- Holdout timestamp range: `2026-09-01T00:00:00+00:00` → `2026-11-30T19:55:00+00:00`

## Per-symbol sources, continuity and row funnel

| Symbol | Group | Files | First raw ts | Last raw ts | Raw rows | Overlap deduped | Gaps | Missing bars | Warm-up dropped | Label-NaN dropped L/S | Long rows | Short rows | Candidate rows |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| ADAUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,185 | 0 | 1 | 1,535 | 719 | 48/48 | 304,418 | 304,418 | 608,836 |
| BNBUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,183 | 0 | 1 | 1,537 | 719 | 48/48 | 304,416 | 304,416 | 608,832 |
| BTCUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,181 | 0 | 1 | 1,539 | 719 | 48/48 | 304,414 | 304,414 | 608,828 |
| DOGEUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,186 | 0 | 1 | 1,534 | 719 | 48/48 | 304,419 | 304,419 | 608,838 |
| ETHUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,182 | 0 | 1 | 1,538 | 719 | 48/48 | 304,415 | 304,415 | 608,830 |
| SOLUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,183 | 0 | 1 | 1,537 | 719 | 48/48 | 304,416 | 304,416 | 608,832 |
| XRPUSDT | majors | 4 | `2024-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 305,184 | 0 | 1 | 1,536 | 719 | 48/48 | 304,417 | 304,417 | 608,834 |
| XMRUSDT | alts | 23 | `2025-01-01T00:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 201,312 | 0 | 0 | 0 | 719 | 48/48 | 200,545 | 200,545 | 401,090 |
| BRUSDT | alts | 21 | `2025-03-21T12:45:00+00:00` | `2026-11-30T23:55:00+00:00` | 178,407 | 0 | 0 | 0 | 741 | 48/48 | 177,618 | 177,618 | 355,236 |
| INITUSDT | alts | 20 | `2025-04-16T06:30:00+00:00` | `2026-11-30T23:55:00+00:00` | 170,994 | 0 | 0 | 0 | 719 | 48/48 | 170,227 | 170,227 | 340,454 |
| SKYAIUSDT | alts | 19 | `2025-05-13T09:45:00+00:00` | `2026-11-30T23:55:00+00:00` | 163,179 | 0 | 0 | 0 | 719 | 48/48 | 162,412 | 162,412 | 324,824 |
| HUSDT | alts | 18 | `2025-06-25T09:30:00+00:00` | `2026-11-30T23:55:00+00:00` | 150,798 | 0 | 0 | 0 | 719 | 48/48 | 150,031 | 150,031 | 300,062 |
| SQDUSDT | alts | 18 | `2025-06-11T12:45:00+00:00` | `2026-11-30T23:55:00+00:00` | 154,791 | 0 | 0 | 0 | 719 | 48/48 | 154,024 | 154,024 | 308,048 |
| ICNTUSDT | alts | 17 | `2025-07-03T13:00:00+00:00` | `2026-11-30T23:55:00+00:00` | 148,452 | 0 | 0 | 0 | 719 | 48/48 | 147,685 | 147,685 | 295,370 |
| IDOLUSDT | alts | 17 | `2025-07-04T09:15:00+00:00` | `2026-11-30T23:55:00+00:00` | 148,209 | 0 | 0 | 0 | 719 | 48/48 | 147,442 | 147,442 | 294,884 |
| TAGUSDT | alts | 17 | `2025-07-25T11:15:00+00:00` | `2026-11-30T23:55:00+00:00` | 142,137 | 0 | 0 | 0 | 719 | 48/48 | 141,370 | 141,370 | 282,740 |
| AKEUSDT | alts | 15 | `2025-09-26T12:30:00+00:00` | `2026-11-30T23:55:00+00:00` | 123,978 | 0 | 0 | 0 | 719 | 48/48 | 123,211 | 123,211 | 246,422 |
| BLESSUSDT | alts | 15 | `2025-09-23T09:30:00+00:00` | `2026-11-30T23:55:00+00:00` | 124,878 | 0 | 0 | 0 | 719 | 48/48 | 124,111 | 124,111 | 248,222 |
| HANAUSDT | alts | 15 | `2025-09-26T11:30:00+00:00` | `2026-11-30T23:55:00+00:00` | 123,990 | 0 | 0 | 0 | 719 | 48/48 | 123,223 | 123,223 | 246,446 |

### Timestamp continuity detail

- Total timestamp gap segments across all 19 symbols: 7; missing 5m bars: 10,756

- ADAUSDT: 1 gap(s), 1,535 missing bars: 2026-08-26T16:00:00+00:00 → 2026-09-01T00:00:00+00:00 (1,535 missing bars)
- BNBUSDT: 1 gap(s), 1,537 missing bars: 2026-08-26T15:50:00+00:00 → 2026-09-01T00:00:00+00:00 (1,537 missing bars)
- BTCUSDT: 1 gap(s), 1,539 missing bars: 2026-08-26T15:40:00+00:00 → 2026-09-01T00:00:00+00:00 (1,539 missing bars)
- DOGEUSDT: 1 gap(s), 1,534 missing bars: 2026-08-26T16:05:00+00:00 → 2026-09-01T00:00:00+00:00 (1,534 missing bars)
- ETHUSDT: 1 gap(s), 1,538 missing bars: 2026-08-26T15:45:00+00:00 → 2026-09-01T00:00:00+00:00 (1,538 missing bars)
- SOLUSDT: 1 gap(s), 1,537 missing bars: 2026-08-26T15:50:00+00:00 → 2026-09-01T00:00:00+00:00 (1,537 missing bars)
- XRPUSDT: 1 gap(s), 1,536 missing bars: 2026-08-26T15:55:00+00:00 → 2026-09-01T00:00:00+00:00 (1,536 missing bars)
- XMRUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- BRUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- INITUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- SKYAIUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- HUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- SQDUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- ICNTUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- IDOLUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- TAGUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- AKEUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- BLESSUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).
- HANAUSDT: no gaps (strictly 5m contiguous, no duplicate overlap).

### Source files per symbol

- ADAUSDT (majors, 4 files, loaded rows 305,185): `ADAUSDT_5m.csv`, `ADAUSDT-5m-2026-09.csv`, `ADAUSDT-5m-2026-10.csv`, `ADAUSDT-5m-2026-11.csv`
- BNBUSDT (majors, 4 files, loaded rows 305,183): `BNBUSDT_5m.csv`, `BNBUSDT-5m-2026-09.csv`, `BNBUSDT-5m-2026-10.csv`, `BNBUSDT-5m-2026-11.csv`
- BTCUSDT (majors, 4 files, loaded rows 305,181): `BTCUSDT_5m.csv`, `BTCUSDT-5m-2026-09.csv`, `BTCUSDT-5m-2026-10.csv`, `BTCUSDT-5m-2026-11.csv`
- DOGEUSDT (majors, 4 files, loaded rows 305,186): `DOGEUSDT_5m.csv`, `DOGEUSDT-5m-2026-09.csv`, `DOGEUSDT-5m-2026-10.csv`, `DOGEUSDT-5m-2026-11.csv`
- ETHUSDT (majors, 4 files, loaded rows 305,182): `ETHUSDT_5m.csv`, `ETHUSDT-5m-2026-09.csv`, `ETHUSDT-5m-2026-10.csv`, `ETHUSDT-5m-2026-11.csv`
- SOLUSDT (majors, 4 files, loaded rows 305,183): `SOLUSDT_5m.csv`, `SOLUSDT-5m-2026-09.csv`, `SOLUSDT-5m-2026-10.csv`, `SOLUSDT-5m-2026-11.csv`
- XRPUSDT (majors, 4 files, loaded rows 305,184): `XRPUSDT_5m.csv`, `XRPUSDT-5m-2026-09.csv`, `XRPUSDT-5m-2026-10.csv`, `XRPUSDT-5m-2026-11.csv`
- XMRUSDT (alts, 23 files, loaded rows 201,312): `XMRUSDT-5m-2025-01.csv`, `XMRUSDT-5m-2025-02.csv`, `XMRUSDT-5m-2025-03.csv`, `XMRUSDT-5m-2025-04.csv`, `XMRUSDT-5m-2025-05.csv`, `XMRUSDT-5m-2025-06.csv`, `XMRUSDT-5m-2025-07.csv`, `XMRUSDT-5m-2025-08.csv`, `XMRUSDT-5m-2025-09.csv`, `XMRUSDT-5m-2025-10.csv`, `XMRUSDT-5m-2025-11.csv`, `XMRUSDT-5m-2025-12.csv`, `XMRUSDT-5m-2026-01.csv`, `XMRUSDT-5m-2026-02.csv`, `XMRUSDT-5m-2026-03.csv`, `XMRUSDT-5m-2026-04.csv`, `XMRUSDT-5m-2026-05.csv`, `XMRUSDT-5m-2026-06.csv`, `XMRUSDT-5m-2026-07.csv`, `XMRUSDT-5m-2026-08.csv`, `XMRUSDT-5m-2026-09.csv`, `XMRUSDT-5m-2026-10.csv`, `XMRUSDT-5m-2026-11.csv`
- BRUSDT (alts, 21 files, loaded rows 178,407): `BRUSDT-5m-2025-03.csv`, `BRUSDT-5m-2025-04.csv`, `BRUSDT-5m-2025-05.csv`, `BRUSDT-5m-2025-06.csv`, `BRUSDT-5m-2025-07.csv`, `BRUSDT-5m-2025-08.csv`, `BRUSDT-5m-2025-09.csv`, `BRUSDT-5m-2025-10.csv`, `BRUSDT-5m-2025-11.csv`, `BRUSDT-5m-2025-12.csv`, `BRUSDT-5m-2026-01.csv`, `BRUSDT-5m-2026-02.csv`, `BRUSDT-5m-2026-03.csv`, `BRUSDT-5m-2026-04.csv`, `BRUSDT-5m-2026-05.csv`, `BRUSDT-5m-2026-06.csv`, `BRUSDT-5m-2026-07.csv`, `BRUSDT-5m-2026-08.csv`, `BRUSDT-5m-2026-09.csv`, `BRUSDT-5m-2026-10.csv`, `BRUSDT-5m-2026-11.csv`
- INITUSDT (alts, 20 files, loaded rows 170,994): `INITUSDT-5m-2025-04.csv`, `INITUSDT-5m-2025-05.csv`, `INITUSDT-5m-2025-06.csv`, `INITUSDT-5m-2025-07.csv`, `INITUSDT-5m-2025-08.csv`, `INITUSDT-5m-2025-09.csv`, `INITUSDT-5m-2025-10.csv`, `INITUSDT-5m-2025-11.csv`, `INITUSDT-5m-2025-12.csv`, `INITUSDT-5m-2026-01.csv`, `INITUSDT-5m-2026-02.csv`, `INITUSDT-5m-2026-03.csv`, `INITUSDT-5m-2026-04.csv`, `INITUSDT-5m-2026-05.csv`, `INITUSDT-5m-2026-06.csv`, `INITUSDT-5m-2026-07.csv`, `INITUSDT-5m-2026-08.csv`, `INITUSDT-5m-2026-09.csv`, `INITUSDT-5m-2026-10.csv`, `INITUSDT-5m-2026-11.csv`
- SKYAIUSDT (alts, 19 files, loaded rows 163,179): `SKYAIUSDT-5m-2025-05.csv`, `SKYAIUSDT-5m-2025-06.csv`, `SKYAIUSDT-5m-2025-07.csv`, `SKYAIUSDT-5m-2025-08.csv`, `SKYAIUSDT-5m-2025-09.csv`, `SKYAIUSDT-5m-2025-10.csv`, `SKYAIUSDT-5m-2025-11.csv`, `SKYAIUSDT-5m-2025-12.csv`, `SKYAIUSDT-5m-2026-01.csv`, `SKYAIUSDT-5m-2026-02.csv`, `SKYAIUSDT-5m-2026-03.csv`, `SKYAIUSDT-5m-2026-04.csv`, `SKYAIUSDT-5m-2026-05.csv`, `SKYAIUSDT-5m-2026-06.csv`, `SKYAIUSDT-5m-2026-07.csv`, `SKYAIUSDT-5m-2026-08.csv`, `SKYAIUSDT-5m-2026-09.csv`, `SKYAIUSDT-5m-2026-10.csv`, `SKYAIUSDT-5m-2026-11.csv`
- HUSDT (alts, 18 files, loaded rows 150,798): `HUSDT-5m-2025-06.csv`, `HUSDT-5m-2025-07.csv`, `HUSDT-5m-2025-08.csv`, `HUSDT-5m-2025-09.csv`, `HUSDT-5m-2025-10.csv`, `HUSDT-5m-2025-11.csv`, `HUSDT-5m-2025-12.csv`, `HUSDT-5m-2026-01.csv`, `HUSDT-5m-2026-02.csv`, `HUSDT-5m-2026-03.csv`, `HUSDT-5m-2026-04.csv`, `HUSDT-5m-2026-05.csv`, `HUSDT-5m-2026-06.csv`, `HUSDT-5m-2026-07.csv`, `HUSDT-5m-2026-08.csv`, `HUSDT-5m-2026-09.csv`, `HUSDT-5m-2026-10.csv`, `HUSDT-5m-2026-11.csv`
- SQDUSDT (alts, 18 files, loaded rows 154,791): `SQDUSDT-5m-2025-06.csv`, `SQDUSDT-5m-2025-07.csv`, `SQDUSDT-5m-2025-08.csv`, `SQDUSDT-5m-2025-09.csv`, `SQDUSDT-5m-2025-10.csv`, `SQDUSDT-5m-2025-11.csv`, `SQDUSDT-5m-2025-12.csv`, `SQDUSDT-5m-2026-01.csv`, `SQDUSDT-5m-2026-02.csv`, `SQDUSDT-5m-2026-03.csv`, `SQDUSDT-5m-2026-04.csv`, `SQDUSDT-5m-2026-05.csv`, `SQDUSDT-5m-2026-06.csv`, `SQDUSDT-5m-2026-07.csv`, `SQDUSDT-5m-2026-08.csv`, `SQDUSDT-5m-2026-09.csv`, `SQDUSDT-5m-2026-10.csv`, `SQDUSDT-5m-2026-11.csv`
- ICNTUSDT (alts, 17 files, loaded rows 148,452): `ICNTUSDT-5m-2025-07.csv`, `ICNTUSDT-5m-2025-08.csv`, `ICNTUSDT-5m-2025-09.csv`, `ICNTUSDT-5m-2025-10.csv`, `ICNTUSDT-5m-2025-11.csv`, `ICNTUSDT-5m-2025-12.csv`, `ICNTUSDT-5m-2026-01.csv`, `ICNTUSDT-5m-2026-02.csv`, `ICNTUSDT-5m-2026-03.csv`, `ICNTUSDT-5m-2026-04.csv`, `ICNTUSDT-5m-2026-05.csv`, `ICNTUSDT-5m-2026-06.csv`, `ICNTUSDT-5m-2026-07.csv`, `ICNTUSDT-5m-2026-08.csv`, `ICNTUSDT-5m-2026-09.csv`, `ICNTUSDT-5m-2026-10.csv`, `ICNTUSDT-5m-2026-11.csv`
- IDOLUSDT (alts, 17 files, loaded rows 148,209): `IDOLUSDT-5m-2025-07.csv`, `IDOLUSDT-5m-2025-08.csv`, `IDOLUSDT-5m-2025-09.csv`, `IDOLUSDT-5m-2025-10.csv`, `IDOLUSDT-5m-2025-11.csv`, `IDOLUSDT-5m-2025-12.csv`, `IDOLUSDT-5m-2026-01.csv`, `IDOLUSDT-5m-2026-02.csv`, `IDOLUSDT-5m-2026-03.csv`, `IDOLUSDT-5m-2026-04.csv`, `IDOLUSDT-5m-2026-05.csv`, `IDOLUSDT-5m-2026-06.csv`, `IDOLUSDT-5m-2026-07.csv`, `IDOLUSDT-5m-2026-08.csv`, `IDOLUSDT-5m-2026-09.csv`, `IDOLUSDT-5m-2026-10.csv`, `IDOLUSDT-5m-2026-11.csv`
- TAGUSDT (alts, 17 files, loaded rows 142,137): `TAGUSDT-5m-2025-07.csv`, `TAGUSDT-5m-2025-08.csv`, `TAGUSDT-5m-2025-09.csv`, `TAGUSDT-5m-2025-10.csv`, `TAGUSDT-5m-2025-11.csv`, `TAGUSDT-5m-2025-12.csv`, `TAGUSDT-5m-2026-01.csv`, `TAGUSDT-5m-2026-02.csv`, `TAGUSDT-5m-2026-03.csv`, `TAGUSDT-5m-2026-04.csv`, `TAGUSDT-5m-2026-05.csv`, `TAGUSDT-5m-2026-06.csv`, `TAGUSDT-5m-2026-07.csv`, `TAGUSDT-5m-2026-08.csv`, `TAGUSDT-5m-2026-09.csv`, `TAGUSDT-5m-2026-10.csv`, `TAGUSDT-5m-2026-11.csv`
- AKEUSDT (alts, 15 files, loaded rows 123,978): `AKEUSDT-5m-2025-09.csv`, `AKEUSDT-5m-2025-10.csv`, `AKEUSDT-5m-2025-11.csv`, `AKEUSDT-5m-2025-12.csv`, `AKEUSDT-5m-2026-01.csv`, `AKEUSDT-5m-2026-02.csv`, `AKEUSDT-5m-2026-03.csv`, `AKEUSDT-5m-2026-04.csv`, `AKEUSDT-5m-2026-05.csv`, `AKEUSDT-5m-2026-06.csv`, `AKEUSDT-5m-2026-07.csv`, `AKEUSDT-5m-2026-08.csv`, `AKEUSDT-5m-2026-09.csv`, `AKEUSDT-5m-2026-10.csv`, `AKEUSDT-5m-2026-11.csv`
- BLESSUSDT (alts, 15 files, loaded rows 124,878): `BLESSUSDT-5m-2025-09.csv`, `BLESSUSDT-5m-2025-10.csv`, `BLESSUSDT-5m-2025-11.csv`, `BLESSUSDT-5m-2025-12.csv`, `BLESSUSDT-5m-2026-01.csv`, `BLESSUSDT-5m-2026-02.csv`, `BLESSUSDT-5m-2026-03.csv`, `BLESSUSDT-5m-2026-04.csv`, `BLESSUSDT-5m-2026-05.csv`, `BLESSUSDT-5m-2026-06.csv`, `BLESSUSDT-5m-2026-07.csv`, `BLESSUSDT-5m-2026-08.csv`, `BLESSUSDT-5m-2026-09.csv`, `BLESSUSDT-5m-2026-10.csv`, `BLESSUSDT-5m-2026-11.csv`
- HANAUSDT (alts, 15 files, loaded rows 123,990): `HANAUSDT-5m-2025-09.csv`, `HANAUSDT-5m-2025-10.csv`, `HANAUSDT-5m-2025-11.csv`, `HANAUSDT-5m-2025-12.csv`, `HANAUSDT-5m-2026-01.csv`, `HANAUSDT-5m-2026-02.csv`, `HANAUSDT-5m-2026-03.csv`, `HANAUSDT-5m-2026-04.csv`, `HANAUSDT-5m-2026-05.csv`, `HANAUSDT-5m-2026-06.csv`, `HANAUSDT-5m-2026-07.csv`, `HANAUSDT-5m-2026-08.csv`, `HANAUSDT-5m-2026-09.csv`, `HANAUSDT-5m-2026-10.csv`, `HANAUSDT-5m-2026-11.csv`

## Feature summary (stored values across both files)

| Feature | Min | p01 | Median | p99 | Max | Mean | Std | NaN | Inf |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `log_return_1` | -0.668498 | -0.012121 | 0 | 0.012562 | 0.442884 | -2.402315e-06 | 0.004966 | 0 | 0 |
| `log_return_3` | -1.056594 | -0.020988 | 0 | 0.021939 | 0.583061 | -7.199037e-06 | 0.008542 | 0 | 0 |
| `log_return_6` | -1.089130 | -0.029766 | 0 | 0.031449 | 0.731618 | -1.433440e-05 | 0.011954 | 0 | 0 |
| `log_return_12` | -1.131292 | -0.042205 | 0 | 0.044684 | 1.040632 | -2.867502e-05 | 0.016693 | 0 | 0 |
| `log_return_24` | -1.200892 | -0.059741 | -1.401258e-05 | 0.064185 | 1.397450 | -5.732273e-05 | 0.023437 | 0 | 0 |
| `log_return_72` | -2.249336 | -0.103576 | -0.000250 | 0.114902 | 2.078243 | -0.000173 | 0.040592 | 0 | 0 |
| `volatility_6` | 0 | 0.000283 | 0.001938 | 0.017432 | 0.371386 | 0.002923 | 0.004035 | 0 | 0 |
| `sma_ratio_6` | -0.551359 | -0.014788 | -7.770129e-06 | 0.015786 | 0.421906 | 6.225366e-07 | 0.006029 | 0 | 0 |
| `volatility_24` | 4.071490e-05 | 0.000406 | 0.002194 | 0.017715 | 0.191433 | 0.003148 | 0.003850 | 0 | 0 |
| `sma_ratio_24` | -0.652345 | -0.032868 | -4.346233e-05 | 0.036054 | 1.029696 | 1.234402e-05 | 0.013136 | 0 | 0 |
| `volatility_72` | 7.845779e-05 | 0.000464 | 0.002336 | 0.018470 | 0.110789 | 0.003291 | 0.003722 | 0 | 0 |
| `sma_ratio_72` | -0.756010 | -0.057818 | -0.000139 | 0.065950 | 1.896197 | 4.507145e-05 | 0.023359 | 0 | 0 |
| `volatility_168` | 0.000124 | 0.000507 | 0.002437 | 0.019076 | 0.081804 | 0.003404 | 0.003617 | 0 | 0 |
| `sma_ratio_168` | -0.878246 | -0.088912 | -0.000341 | 0.106191 | 2.384784 | 0.000117 | 0.036565 | 0 | 0 |
| `ema_ratio_12` | -0.585210 | -0.019075 | -2.618432e-05 | 0.020580 | 0.490884 | -1.848082e-05 | 0.007656 | 0 | 0 |
| `ema_ratio_26` | -0.635309 | -0.029517 | -5.421591e-05 | 0.032382 | 0.814340 | -3.543780e-05 | 0.011746 | 0 | 0 |
| `macd_normalized` | -0.628295 | -0.014195 | -2.458413e-05 | 0.014545 | 0.188990 | -9.727006e-05 | 0.005609 | 0 | 0 |
| `rsi_14` | 0.003182 | 0.232384 | 0.498305 | 0.771944 | 0.996345 | 0.498592 | 0.113136 | 0 | 0 |
| `atr_14_normalized` | 3.544089e-05 | 0.000569 | 0.003363 | 0.026371 | 0.345540 | 0.004753 | 0.005412 | 0 | 0 |
| `bollinger_z_20` | -4.248605 | -2.663884 | -0.018041 | 2.684144 | 4.248605 | -0.010254 | 1.282884 | 0 | 0 |
| `stochastic_14` | 0 | 0.003175 | 0.500000 | 1.000000 | 1.000000 | 0.501186 | 0.286115 | 0 | 0 |
| `volume_log_change_1` | -15.326570 | -2.094442 | -0.028580 | 2.335516 | 16.390764 | -6.184152e-06 | 0.844063 | 0 | 0 |
| `volume_ratio_24` | -1.000000 | -0.890903 | -0.242165 | 4.220592 | 22.778547 | 0.033379 | 1.034116 | 0 | 0 |
| `volume_ratio_168` | -1.000000 | -0.925024 | -0.343870 | 6.014129 | 150.135056 | 0.059630 | 1.668045 | 0 | 0 |
| `candle_body` | -0.489569 | -0.012020 | 0 | 0.012622 | 0.555430 | 1.559664e-05 | 0.004929 | 0 | 0 |
| `high_low_range` | 0 | 0.000346 | 0.002976 | 0.030404 | 1.046536 | 0.004731 | 0.007187 | 0 | 0 |
| `upper_shadow` | 0 | 0 | 0.000577 | 0.009697 | 0.954199 | 0.001182 | 0.002440 | 0 | 0 |
| `lower_shadow` | 0 | 0 | 0.000595 | 0.009888 | 0.598552 | 0.001214 | 0.002480 | 0 | 0 |
| `hour_sin` | -1.000000 | -1.000000 | 1.224647e-16 | 1.000000 | 1.000000 | 5.100384e-05 | 0.707102 | 0 | 0 |
| `hour_cos` | -1.000000 | -1.000000 | -1.836970e-16 | 1.000000 | 1.000000 | -0.000218 | 0.707112 | 0 | 0 |
| `weekday_sin` | -0.974928 | -0.974928 | 0 | 0.974928 | 0.974928 | -0.000834 | 0.707036 | 0 | 0 |
| `weekday_cos` | -0.900969 | -0.900969 | -0.222521 | 1.000000 | 1.000000 | 0.000649 | 0.707177 | 0 | 0 |
| `mtf_1h_ema_ratio` | 0.443169 | 0.918392 | 0.999045 | 1.093463 | 1.585076 | 0.998989 | 0.028736 | 0 | 0 |
| `mtf_1h_close_vs_ema20` | -0.836353 | -0.090466 | -0.000546 | 0.106017 | 1.519841 | -0.000337 | 0.035366 | 0 | 0 |
| `mtf_1h_atr_norm` | 0.000596 | 0.003059 | 0.013043 | 0.087947 | 0.992835 | 0.017773 | 0.017530 | 0 | 0 |
| `mtf_1h_bb_pos` | -2.123469 | -1.374380 | -0.032377 | 1.409181 | 2.124254 | -0.014135 | 0.649316 | 0 | 0 |
| `mtf_1h_rsi14` | 0.023337 | 0.222150 | 0.493560 | 0.791215 | 0.997005 | 0.495213 | 0.118511 | 0 | 0 |
| `vol_ratio_24_288` | 0.014151 | 0.322284 | 0.859935 | 2.284889 | 3.531976 | 0.936179 | 0.395010 | 0 | 0 |
| `atr_pct_rank_720` | 0.001389 | 0.001389 | 0.476389 | 0.998611 | 1.000000 | 0.482044 | 0.312619 | 0 | 0 |
| `semivar_skew_24` | -1.000000 | -0.795459 | -0.001980 | 0.795632 | 1.000000 | -0.002151 | 0.372949 | 0 | 0 |
| `volnorm_ret_24` | -9.226783 | -2.632062 | -0.001642 | 2.709629 | 9.346009 | -0.004209 | 0.968928 | 0 | 0 |
| `take_profit_atr` | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 0 | 0 | 0 |
| `stop_loss_atr` | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 | 0 | 0 |
| `risk_reward_ratio` | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 2.000000 | 0 | 0 | 0 |
| `direction_sign` | -1.000000 | -1.000000 | 0 | 1.000000 | 1.000000 | 0 | 1.000000 | 0 | 0 |

## Sanity checks (asserted by script)

- No duplicate timestamps within source CSVs; cross-file overlaps deduped keep-last: PASS
- Every stored timestamp is strictly ascending within each symbol+direction block: PASS
- No duplicate (symbol, timestamp, direction_sign) rows: PASS
- No NaN/Inf in any of the 45 feature columns or label fields (stored): PASS
- Only constant barrier features are constant; every other feature has std > 0: PASS
- label, exit_reason in {-1, 0, 1}; exit_reason == label: PASS
- exit_bar in [1, 48]: PASS
- p_star == (1.0 + cost_atr)/3.0 within float32 tolerance: PASS
- atr_signal matches stored ATR: PASS
- Split boundary checks (dev/reuse/holdout timestamp windows): PASS
- Split row sums, per-symbol row sums, per-symbol split rows and label counts reconcile against parquet readback: PASS
- All three label classes present in every split with rates summing to 1: PASS
- Holdout contains both majors and alts, and every one of the 19 symbols has holdout rows: PASS

## Notes / known data limitations

- Majors' base CSV ends 2026-08-26 and the extension starts 2026-09-01; the resulting gap is reported above and is not bridged or fabricated. Features are computed on the concatenated series as-is, so windows spanning the gap see the jump; this affects only the first ~720 bars after the gap (inside holdout for majors).
- Label horizon=48 bars (4h at 5m); the final 48 bars of each symbol are dropped as unresolved (label NaN), matching the fee-aware labeller's right-edge contract.
- Synthetic wicks/no-intrabar-ordering: adverse barrier wins on same-bar ties, per `fee_aware_labels` convention.

- Build elapsed seconds: 77.50
