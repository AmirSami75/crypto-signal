# 5m pooled 7-symbol dataset manifest

- Generated at (UTC): `2026-12-27T13:36:22.762619+00:00`
- Script: `src/signal-ml/research_lab/experiments/build_5m_panel.py`
- Interval: `5m`
- ATR window: `14`
- Symbols (7): `ADAUSDT`, `BNBUSDT`, `BTCUSDT`, `DOGEUSDT`, `ETHUSDT`, `SOLUSDT`, `XRPUSDT`

## Panel artifact

- Path: `src/signal-ml/research_lab/artifacts/panel_5m_7sym.parquet`
- SHA-256: `018c116d63bebb81bd0139045c2c89308f4b264140116d78ec8c0eee122bb07a`
- Size: 353,241,783 bytes
- Format: Apache Parquet (snappy), feature columns float32, raw OHLC/ATR float64
- Rows: 1,951,652
- Columns: 49 (symbol, timestamp, open, high, low, close, atr + 42 features)
- Feature count: `42`
- Feature order authority: bundle metadata `src/signal-ml/artifacts/models/_pooled_5m.metadata.json` (sha256 `a84af40e9e544a25d1168d8ac56dd8b46e5a9ec30556758c38194d0b09edb9cd`), confirmed equal to `build_features` output + `labeling.BARRIER_FEATURE_COLUMNS`

The four trailing barrier columns (`take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio`, `direction_sign`) are request/bet parameters in the served bundle rather than candle-derived features. Because this panel is one row per candle, they are fixed to the 5m baseline bracket from `config_5m.toml` and `artifacts_5m/models/metadata.json`: take_profit_atr=1.5, stop_loss_atr=1.0, risk_reward_ratio=1.5, direction_sign=+1.0 (long). Experiment code that samples barrier variants must overwrite these columns.

## Pooled totals

- Source CSV rows (all 7 symbols): 1,952,828
- Panel rows kept: 1,951,652
- Warm-up rows dropped (NaN features): 1,176
- Additional non-warm-up NaN rows dropped: 0
- Pooled row count equals sum of per-symbol kept rows: `True`
- First timestamp: `2024-01-01T14:00:00+00:00`
- Last timestamp: `2026-08-26T16:05:00+00:00`

## Feature columns

Feature count: **42**

1. `log_return_1`
2. `momentum_1`
3. `log_return_3`
4. `momentum_3`
5. `log_return_6`
6. `momentum_6`
7. `log_return_12`
8. `momentum_12`
9. `log_return_24`
10. `momentum_24`
11. `log_return_72`
12. `momentum_72`
13. `volatility_6`
14. `sma_ratio_6`
15. `volatility_24`
16. `sma_ratio_24`
17. `volatility_72`
18. `sma_ratio_72`
19. `volatility_168`
20. `sma_ratio_168`
21. `ema_ratio_12`
22. `ema_ratio_26`
23. `macd_normalized`
24. `rsi_14`
25. `atr_14_normalized`
26. `bollinger_z_20`
27. `stochastic_14`
28. `volume_log_change_1`
29. `volume_ratio_24`
30. `volume_ratio_168`
31. `candle_body`
32. `high_low_range`
33. `upper_shadow`
34. `lower_shadow`
35. `hour_sin`
36. `hour_cos`
37. `weekday_sin`
38. `weekday_cos`
39. `take_profit_atr`
40. `stop_loss_atr`
41. `risk_reward_ratio`
42. `direction_sign`

## Per-symbol sources

| Symbol | Source CSV | SHA-256 | CSV rows | Panel rows | Warm-up dropped | Additional NaN dropped | First panel timestamp | Last panel timestamp |
|---|---|---|---:|---:|---:|---:|---|---|
| ADAUSDT | `ADAUSDT_5m.csv` | `8fdf7409c801b7481116142919f5091d83352cc3eb6f0b337b220af20da732ae` | 278,977 | 278,809 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T16:00:00+00:00` |
| BNBUSDT | `BNBUSDT_5m.csv` | `39992fd99138efeb6a52b5fdf9a9e32c02ef0f9e7d846ec5f4262d98d111e016` | 278,975 | 278,807 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T15:50:00+00:00` |
| BTCUSDT | `BTCUSDT_5m.csv` | `1474fa0a4f188aafe711df6e7a7c26d7fbd4fd8769b478a00f2bece272112d99` | 278,973 | 278,805 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T15:40:00+00:00` |
| DOGEUSDT | `DOGEUSDT_5m.csv` | `92490fc9bace05072485e25ec3ea6b026e614425e47755919ec54e62957d721d` | 278,978 | 278,810 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T16:05:00+00:00` |
| ETHUSDT | `ETHUSDT_5m.csv` | `58da9c529e44de7459f25a0cf8a9afdd45ff0c8ec60ec76073903a1d8dfac40c` | 278,974 | 278,806 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T15:45:00+00:00` |
| SOLUSDT | `SOLUSDT_5m.csv` | `15c3c37cb0bfdf8965906aafda670dfa11e97c645b9d1d1c378828e3c925e24a` | 278,975 | 278,807 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T15:50:00+00:00` |
| XRPUSDT | `XRPUSDT_5m.csv` | `4e76652a172530ee4be3f618e1da9981359aded7c762b2bbb79091b9517e2f3c` | 278,976 | 278,808 | 168 | 0 | `2024-01-01T14:00:00+00:00` | `2026-08-26T15:55:00+00:00` |

## Per-symbol timestamp coverage (common timestamps across all 7 symbols)

- Common timestamps present in all 7 symbols: 278,805
- Common timestamp range: `2024-01-01T14:00:00+00:00` → `2026-08-26T15:40:00+00:00`

| Symbol | Panel rows | Common timestamps | Non-common rows | Coverage share |
|---|---:|---:|---:|---:|
| ADAUSDT | 278,809 | 278,805 | 4 | 99.9986% |
| BNBUSDT | 278,807 | 278,805 | 2 | 99.9993% |
| BTCUSDT | 278,805 | 278,805 | 0 | 100.0000% |
| DOGEUSDT | 278,810 | 278,805 | 5 | 99.9982% |
| ETHUSDT | 278,806 | 278,805 | 1 | 99.9996% |
| SOLUSDT | 278,807 | 278,805 | 2 | 99.9993% |
| XRPUSDT | 278,808 | 278,805 | 3 | 99.9989% |

## Sanity checks (enforced by script)

- Timestamps strictly increasing per symbol: PASS
- No duplicate timestamps per symbol: PASS
- No NaN/Inf in last 100 rows of each symbol: PASS
- Pooled rows equals sum of per-symbol kept rows: PASS (1,951,652 = 1,951,652)
- No NaN feature values anywhere in pooled panel: PASS

## Feature summary (stored float32 values)

| Feature | Min | p01 | Median | p99 | Max | Mean | Std | NaN | Unique |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `log_return_1` | -0.648615 | -0.006632 | 0 | 0.006705 | 0.218123 | 5.257598e-07 | 0.002532 | 0 | 1,263,739 |
| `momentum_1` | -0.477231 | -0.006610 | 0 | 0.006728 | 0.243740 | 3.698175e-06 | 0.002500 | 0 | 1,263,761 |
| `log_return_3` | -0.758780 | -0.011499 | 0 | 0.011608 | 0.374886 | 1.572015e-06 | 0.004303 | 0 | 1,371,525 |
| `momentum_3` | -0.531762 | -0.011433 | 0 | 0.011676 | 0.454825 | 1.076032e-05 | 0.004267 | 0 | 1,371,445 |
| `log_return_6` | -0.822051 | -0.016357 | 0 | 0.016423 | 0.559195 | 3.138943e-06 | 0.006002 | 0 | 1,436,231 |
| `momentum_6` | -0.560471 | -0.016224 | 0 | 0.016559 | 0.749264 | 2.106756e-05 | 0.005975 | 0 | 1,436,185 |
| `log_return_12` | -0.819591 | -0.023255 | 2.785645e-05 | 0.023094 | 0.564732 | 6.227368e-06 | 0.008323 | 0 | 1,499,578 |
| `momentum_12` | -0.559388 | -0.022986 | 2.785683e-05 | 0.023362 | 0.758976 | 4.077985e-05 | 0.008309 | 0 | 1,499,616 |
| `log_return_24` | -0.820368 | -0.032908 | 8.991997e-05 | 0.032379 | 0.622113 | 1.281247e-05 | 0.011593 | 0 | 1,561,846 |
| `momentum_24` | -0.559731 | -0.032372 | 8.992402e-05 | 0.032909 | 0.862861 | 8.009013e-05 | 0.011636 | 0 | 1,561,829 |
| `log_return_72` | -0.854127 | -0.055620 | 0.000128 | 0.055751 | 0.639031 | 4.144535e-05 | 0.019703 | 0 | 1,655,193 |
| `momentum_72` | -0.574345 | -0.054101 | 0.000128 | 0.057335 | 0.894644 | 0.000236 | 0.019820 | 0 | 1,655,032 |
| `volatility_6` | 0 | 0.000261 | 0.001403 | 0.007606 | 0.324543 | 0.001811 | 0.001792 | 0 | 1,881,046 |
| `sma_ratio_6` | -0.479061 | -0.008259 | 1.137421e-05 | 0.008318 | 0.279611 | 2.966954e-06 | 0.003032 | 0 | 1,635,459 |
| `volatility_24` | 5.827655e-05 | 0.000391 | 0.001571 | 0.007214 | 0.154323 | 0.001928 | 0.001652 | 0 | 1,872,571 |
| `sma_ratio_24` | -0.541170 | -0.018385 | 7.120458e-05 | 0.018205 | 0.382630 | 1.574774e-05 | 0.006508 | 0 | 1,862,732 |
| `volatility_72` | 0.000158 | 0.000451 | 0.001679 | 0.007005 | 0.088510 | 0.001999 | 0.001558 | 0 | 1,866,840 |
| `sma_ratio_72` | -0.557228 | -0.032037 | 0.000117 | 0.032094 | 0.586666 | 5.034118e-05 | 0.011292 | 0 | 1,915,183 |
| `volatility_168` | 0.000204 | 0.000498 | 0.001763 | 0.007045 | 0.057852 | 0.002055 | 0.001481 | 0 | 1,861,312 |
| `sma_ratio_168` | -0.572458 | -0.047661 | 0.000133 | 0.049846 | 0.646183 | 0.000122 | 0.017259 | 0 | 1,926,019 |
| `ema_ratio_12` | -0.496372 | -0.010781 | 3.646974e-05 | 0.010587 | 0.198099 | 1.559491e-06 | 0.003818 | 0 | 1,931,676 |
| `ema_ratio_26` | -0.529736 | -0.016526 | 6.969051e-05 | 0.016191 | 0.318378 | 5.346359e-06 | 0.005801 | 0 | 1,931,993 |
| `macd_normalized` | -0.167799 | -0.007797 | 3.148395e-05 | 0.007338 | 0.097646 | -1.543986e-05 | 0.002670 | 0 | 1,931,837 |
| `rsi_14` | 0.020982 | 0.235358 | 0.502726 | 0.767430 | 0.959726 | 0.501548 | 0.112089 | 0 | 1,714,667 |
| `atr_14_normalized` | 3.544089e-05 | 0.000520 | 0.002360 | 0.010092 | 0.134103 | 0.002831 | 0.002056 | 0 | 1,876,126 |
| `bollinger_z_20` | -4.213236 | -2.664794 | 0.033418 | 2.647829 | 4.212471 | 0.008538 | 1.283261 | 0 | 1,854,248 |
| `stochastic_14` | 0 | 0.002950 | 0.516129 | 1.000000 | 1.000000 | 0.511386 | 0.291377 | 0 | 620,671 |
| `volume_log_change_1` | -4.618347 | -1.697677 | -0.024438 | 1.907947 | 5.757409 | -3.580777e-07 | 0.707756 | 0 | 1,928,119 |
| `volume_ratio_24` | -0.995178 | -0.816657 | -0.213302 | 3.657313 | 20.296141 | 0.032189 | 0.902800 | 0 | 1,912,843 |
| `volume_ratio_168` | -0.994364 | -0.873971 | -0.304665 | 5.139190 | 87.967278 | 0.050565 | 1.327361 | 0 | 1,904,677 |
| `candle_body` | -0.477954 | -0.006605 | 0 | 0.006724 | 0.239085 | 3.577569e-06 | 0.002498 | 0 | 1,263,221 |
| `high_low_range` | 0 | 0.000293 | 0.002122 | 0.012739 | 0.931136 | 0.002829 | 0.003041 | 0 | 1,219,482 |
| `upper_shadow` | 0 | 0 | 0.000381 | 0.004147 | 0.324147 | 0.000657 | 0.001000 | 0 | 906,016 |
| `lower_shadow` | 0 | 0 | 0.000401 | 0.004383 | 0.289177 | 0.000694 | 0.001102 | 0 | 923,289 |
| `hour_sin` | -1.000000 | -1.000000 | 0 | 1.000000 | 1.000000 | -5.074947e-05 | 0.707099 | 0 | 14 |
| `hour_cos` | -1.000000 | -1.000000 | -1.836970e-16 | 1.000000 | 1.000000 | -6.594073e-05 | 0.707114 | 0 | 14 |
| `weekday_sin` | -0.974928 | -0.974928 | 0 | 0.974928 | 0.974928 | 0.001477 | 0.707253 | 0 | 7 |
| `weekday_cos` | -0.900969 | -0.900969 | -0.222521 | 1.000000 | 1.000000 | 0.000922 | 0.706958 | 0 | 4 |
| `take_profit_atr` | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 0 | 0 | 1 |
| `stop_loss_atr` | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 | 0 | 1 |
| `risk_reward_ratio` | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 1.500000 | 0 | 0 | 1 |
| `direction_sign` | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 0 | 0 | 1 |

- Build elapsed seconds: 25.32
