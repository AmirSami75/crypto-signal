# E15b — Confirmation look at the frozen E15 model on a fresh December 2026 5m vintage

**Date:** 2026-12-27 · **Status:** DONE · **Family:** 5m-pooled-gbdt-1-confirm
**Question:** Does the frozen E15 selected model (pooled LightGBM D: 45 features, 91 trees, no symbol categorical, trained on dev and selected on reuse) keep a net-positive fee-aware economic cell on a fresh, previously unseen December 2026 daily 5m vintage?

## Dataset / split / feature banner

| Item | Value |
|---|---|
| Dataset | E15b December 2026 chunk, `research_lab/artifacts/e15b_dec_dataset.parquet`, sha256 `7b5568afcb9d272b2f40ebf09b84b75bfa69778f32f49bdd7b486e59af924d46`, **282,720 rows** |
| Date range | 2026-12-01 → 2026-12-26 (latest Binance daily zip available; 2026-12-27 probed 404) |
| Symbols | 19: 7 majors (ADAUSDT, BNBUSDT, BTCUSDT, DOGEUSDT, ETHUSDT, SOLUSDT, XRPUSDT) + 12 alts (XMRUSDT, BRUSDT, INITUSDT, SKYAIUSDT, HUSDT, SQDUSDT, ICNTUSDT, IDOLUSDT, TAGUSDT, AKEUSDT, BLESSUSDT, HANAUSDT) |
| Download | 494 validated daily 5m CSVs (19 symbols × 26 days, 288 bars each) under `data/incoming_2026-12/5m_daily_dec/{SYMBOL}/`; 12 columns, exact 5m day coverage, OHLC sane — all PASS |
| Feature set | 45 features in the frozen saved order: 32 deduped repo + 5 closed-candle 1h MTF + 4 vol-regime + 4 barrier/request fields; sha256 of newline-joined names `a8ec4b228987cd4cdf2ae036c0c1b3e2ec9a19c7b588939fb86983e78e3b90f3` — exact match verified |
| Label spec | `fee_aware_labels.labelled_bars` tp_atr=2.0, sl_atr=1.0, horizon=48, atr_window=14, cost_bps=14.0, delta=0.0; next-bar-open entry, adverse-first ties, timeout marked to market; 3-class +1 TP-first / -1 SL-first / 0 timeout; `p_star = (1.0 + cost_atr)/3.0` |
| Label distribution | +1 93,782 (33.17%), -1 186,924 (66.12%), 0 2,014 (0.71%); pooled mean r_net -0.321850 |
| Model | Frozen E15 selected model **D**: pooled LightGBM, 45 features, 91 trees, no symbol categorical (read-only; never retrained or modified) |
| Split scheme | Frozen model, fresh vintage |
| Holdout | `dec-2026` (single look, holdout_looks_used=1); rows 2026-12-01..2026-12-26 |
| Decision rule | Trade a candidate row when `p_TP(side) >= row p_star` (pre-registered, unchanged); sequential non-overlapping per-symbol book |

## Feature-order verification

- Config `feature_columns` (45) == payload `feature_columns` == `e15_build_dataset.FEATURE_COLUMNS`: PASS
- LightGBM `booster.feature_name()` == the saved 45-name order: PASS
- `num_feature` == 45, `best_iteration` == 91, `uses_symbol_categorical` == false, feature hash matches: PASS
- Rebuild vs stored E15 parquet on November week, both sides: BTCUSDT 4,608 rows max feature diff 0.0e+00 exact=True; XMRUSDT 4,608 rows max feature diff 0.0e+00 exact=True — pipeline identical

## Single-look result — December 2026 fresh vintage

Economic rows are the pre-registered sequential non-overlapping book per symbol (one virtual position per symbol at a time; its rows are skipped until `exit_bar` bars have passed; same-timestamp long/short ties choose the higher p_TP). Log loss / ECE15 / Brier are over all December rows for the row-level probability model (`p_TP` vs `label==1`).

| Row | Trades | Win rate | Mean net R | PF | 95% day-block LB | Log loss | ECE15 | Brier(p_TP) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Selected model D (frozen) — economic book | 886 | 32.28% | -0.113762 | 0.8413 | -0.216655 | 0.670203 | 0.016642 | 0.222225 |
| Take-all — sequential book (long-first) | 19,111 | 33.52% | -0.313235 | 0.6413 | -0.371679 | n/a | n/a | n/a |
| Take-all — all candidate rows (reference only, non-sequential) | 282,720 | 33.65% | -0.321850 | 0.6339 | -0.354512 | n/a | n/a | n/a |

## Gate components — frozen E15 model on December 2026

| Gate | Value | Threshold | Pass |
|---|---:|---|---|
| Net expectancy (mean net R) | -0.113762 | > 0 | FAIL |
| 95% day-block bootstrap lower bound | -0.216655 | > 0 | FAIL |
| Profit factor | 0.8413 | >= 1.10 | FAIL |
| Sequential trades | 886 | >= 300 | PASS |
| ECE (p_TP vs label==1, 15 equal-width bins) | 0.016642 | < 0.02 | PASS |

Failure reason / gate note: REJECT: failed gates net_expectancy_gt_0, boot_lb95_gt_0, profit_factor_ge_1_10; dec-2026 trades=886, mean_net_r=-0.113762, lb95=-0.216655, PF=0.8413, ECE15=0.016642

## Calibration decile table — p_TP vs label==1 (all December rows)

| Decile (equal-frequency by p_TP) | N | Mean p_TP | Observed TP rate | Gap (mean p - observed) |
|---:|---:|---:|---:|---:|
| 1 | 28,272 | 0.289111 | 0.332909 | -0.043798 |
| 2 | 28,272 | 0.312273 | 0.333616 | -0.021344 |
| 3 | 28,272 | 0.320953 | 0.327568 | -0.006615 |
| 4 | 28,272 | 0.326059 | 0.336022 | -0.009962 |
| 5 | 28,272 | 0.330669 | 0.333864 | -0.003195 |
| 6 | 28,272 | 0.335334 | 0.331883 | 0.003451 |
| 7 | 28,272 | 0.340102 | 0.333192 | 0.006910 |
| 8 | 28,272 | 0.344909 | 0.340584 | 0.004324 |
| 9 | 28,272 | 0.349644 | 0.334501 | 0.015143 |
| 10 | 28,272 | 0.367073 | 0.312995 | 0.054078 |

## Notes

- Rows: 282,720 (labels +1 93,782, -1 186,924, 0 2,014; pooled mean r_net -0.321850).
- Day-block bootstrap: 2,000 resamples (seed 20261227) over all UTC calendar days in the vintage; 2.5th percentile of trade-weighted mean net R.
- Features were recomputed from the full history through 2026-11 plus December daily bars; labels use the same fee-aware contract. Rows with unresolved labels (last 48 bars per symbol) are excluded.
- The E15 model, its config and the E15 dataset were read-only; no retraining, no threshold change, no symbol selection, one look at dec-2026.
- Evaluation-path sanity: re-scoring the stored E15 holdout (2026-09-01..2026-11-30, 994,080 rows) with this exact code path reproduces E15's published metrics exactly — log loss 0.662447, ECE15 0.006577, Brier 0.221895, 2,163 trades, win 32.73%, mean net R -0.100394, PF 0.8590, 95% LB -0.156734.
- Full dataset detail: `docs/model/e15b_december_dataset_manifest.md`.

Verdict: REJECT
