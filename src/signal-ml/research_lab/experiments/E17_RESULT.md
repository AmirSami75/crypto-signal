# E17-4h — stacked out-of-fold meta-labeling on the E19 4h primary model

**Date:** 2026-12-27 · **Status:** DONE · **Family:** meta-labeling-1 · **Verdict tag:** META-ADDS-NOTHING
**Question:** Does a stacked out-of-fold meta-labeling layer (P(r_net > 0)) add anything on top of the E19 4h primary model under the pre-registered combined rule `p_TP(side) >= p_star AND meta p >= 0.50`?

## Pre-registration and exploratory status

- Both vintages used here (holdout and fresh_dec) were **already looked at once in E19** (holdout and fresh_dec reported in `E19_RESULT.md`). This is therefore a **second look** at the same two blocks (holdout_looks_used = 2).
- Nothing here is confirmatory. reuse was used for meta early stopping (design split); holdout and fresh_dec are re-used exploratory blocks. The combined-rule threshold (0.50), the meta feature set (12 columns), the meta target (r_net > 0) and the verdict rule below were fixed before running; 0.55 / 0.60 are sensitivity only.
- Verdict rule: `META-ADDS` iff on reuse (design split) the meta>=0.50 combined book improves mean net R **and** its 95% day-block LB exceeds the primary-only LB, and the sign of the mean-net-R delta is the same on holdout and fresh_dec; otherwise `META-ADDS-NOTHING`.

## Method summary

| Item | Value |
|---|---|
| Dataset | `research_lab/artifacts/e19_dataset_4h.parquet` sha256 `58593bdb68eb449744c3645fa9c885187c58672dad4ce258779f7e4d2b2fb6f0` |
| Labels | `fee_aware_tb_2_1_h12_atr14_cost14` (tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, horizon=12); p_star=(1+cost_atr)/3.0 |
| Primary features | 45; sha256 `6432a8304acdfaf9422a75d9d4c40b50f3f881d70616d6985492e616080a2e3b` (same as E19 4h) |
| Primary params | E19 4h / E15 model-D LightGBM 3-class, equal per-symbol weights; **fixed 52 rounds** (= E19 4h best iteration), no early stopping on any OOF fold or on the full retrain |
| OOF scheme | chronological 5-fold on dev by unique candle timestamp (whole candles), symmetric purge/embargo 12 bars (12 = horizon) at every fold boundary |
| Meta features | 12: `p_TP`, `p_SL`, `p_TO`, `p_star`, `p_tp_margin`, `cost_atr`, `atr_14_normalized`, `direction_sign`, `symbol_code`, `vol_ratio_24_288`, `semivar_skew_24`, `mtf_1d_close_vs_ema20`; sha256 `3a0df8c4daf72f87892e3417eb17a789974f7a07b53ba7f6e7a32b5608dbf291` |
| Meta target | y_meta = 1 if r_net > 0 else 0; binary LightGBM on **dev rows with OOF primary probabilities**, equal per-symbol weights, early stop on reuse binary log loss (best iter 10, reuse LL 0.660724); fit 0.1s |
| Combined rule | primary fires (p_TP(side) >= p_star) AND meta p >= 0.50 (sensitivity 0.55, 0.60); sequential non-overlapping per symbol via exit_bar; 95% LB = 2,000 day-block bootstrap resamples, seed 20261227 |

## Out-of-fold primary probabilities (dev)

| Fold | Held-out window (UTC) | Held rows | Train rows | Purged rows | Rounds | LL | ECE15 | Brier(p_TP) | Macro-F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2024-04-29 20:00 → 2024-08-29 20:00 | 10,262 | 52,632 | 182 | 52 | 0.922304 | 0.007746 | 0.195039 | 0.2470 |
| 1 | 2024-08-30 00:00 → 2024-12-30 00:00 | 10,262 | 52,464 | 350 | 52 | 0.907136 | 0.022113 | 0.197102 | 0.2530 |
| 2 | 2024-12-30 04:00 → 2025-05-01 08:00 | 10,284 | 52,416 | 376 | 52 | 0.946110 | 0.021576 | 0.189707 | 0.2448 |
| 3 | 2025-05-01 12:00 → 2025-08-31 12:00 | 12,456 | 50,184 | 436 | 52 | 0.919876 | 0.013357 | 0.198588 | 0.2472 |
| 4 | 2025-08-31 16:00 → 2025-12-31 20:00 | 19,812 | 43,024 | 240 | 52 | 0.970574 | 0.051609 | 0.195847 | 0.2839 |
| **OOF all** | dev 5 folds pooled | **63,076** | — | — | 52 | **0.938400** | **0.018774** | 0.195460 | 0.2614 |

- dev candles: 3,667; OOF pooled LL **0.938400**, ECE15 **0.018774**.
- Reference — full primary model **in-sample** on dev: LL 0.873765, ECE15 0.050465 (optimistic; OOF is the honest number used for the meta model).

## Primary model retrain parity and row metrics

Reuse/holdout/fresh_dec probabilities come from a **retrained full-dev primary model** (all 63,076 dev rows, same params, 52 rounds) for consistency with the OOF fold learners. Parity vs the saved `e19_model_4h.joblib` (best_iteration 52): max |Δp_TP| on reuse = 0.00e+00, saved reuse LL = 0.941141 vs retrained 0.941141. Fit 1.4s.

| Split | Rows | Log loss | ECE15 (p_TP vs label==1) | Brier(p_TP) | Macro-F1 |
|---|---:|---:|---:|---:|---:|
| reuse | 54,142 | 0.941141 | 0.015129 | 0.188243 | 0.2873 |
| holdout | 20,748 | 0.946683 | 0.031484 | 0.195594 | 0.2992 |
| fresh_dec | 5,472 | 0.981852 | 0.048517 | 0.192947 | 0.3040 |

## Meta model calibration

| Split | Rows | Meta log loss | Base-rate log loss | ΔLL vs base rate | ECE15 | Brier | Accuracy @0.50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev_oof (OOF probs) | 63,076 | 0.654961 | 0.656785 | +0.001824 | 0.003540 | 0.2312 | 63.40% |
| reuse | 54,142 | 0.660724 | 0.660916 | +0.000192 | 0.009159 | 0.2340 | 62.63% |
| holdout | 20,748 | 0.662375 | 0.662504 | +0.000129 | 0.009967 | 0.2348 | 62.31% |
| fresh_dec | 5,472 | 0.668573 | 0.668496 | -0.000078 | 0.025306 | 0.2378 | 61.06% |

Meta p distribution: reuse p50 0.3668, p99 0.3974, max 0.4418, share >= 0.50 0.000%; holdout p50 0.3692, p99 0.3954, max 0.4298, share >= 0.50 0.000%; fresh_dec p50 0.3704, p99 0.4042, max 0.4418, share >= 0.50 0.000%.

Meta feature gain ranking: `symbol_code` 1134, `p_TP` 900, `p_SL` 822, `vol_ratio_24_288` 735, `semivar_skew_24` 706, `mtf_1d_close_vs_ema20` 666.

## Book comparison — primary-only vs meta-filtered (14 bps round-trip)

| Split | Rule | Trades | Retention vs primary | Win rate | Mean net R | PF | 95% LB | Δ mean net R | Δ LB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| reuse | primary only (p_TP >= p_star) | 602 | 100.0% | 33.89% | -0.094937 | 0.8480 | -0.189290 | +0.000000 | +0.000000 |
| reuse | primary AND meta >= 0.50 (pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| reuse | primary AND meta >= 0.55 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| reuse | primary AND meta >= 0.60 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| reuse | primary AND meta >= 0.35 (post-hoc, not pre-registered) | 415 | 68.9% | 35.42% | -0.044051 | 0.9276 | -0.170741 | +0.050886 | +0.018548 |
| reuse | primary AND meta >= 0.40 (post-hoc, not pre-registered) | 82 | 13.6% | 32.93% | -0.130219 | 0.7889 | -0.384772 | -0.035282 | -0.195483 |
| reuse | primary AND meta >= 0.45 (post-hoc, not pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| holdout | primary only (p_TP >= p_star) | 191 | 100.0% | 38.22% | 0.010126 | 1.0163 | -0.197823 | +0.000000 | +0.000000 |
| holdout | primary AND meta >= 0.50 (pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| holdout | primary AND meta >= 0.55 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| holdout | primary AND meta >= 0.60 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| holdout | primary AND meta >= 0.35 (post-hoc, not pre-registered) | 137 | 71.7% | 35.77% | -0.049414 | 0.9232 | -0.287732 | -0.059540 | -0.089909 |
| holdout | primary AND meta >= 0.40 (post-hoc, not pre-registered) | 37 | 19.4% | 48.65% | 0.271320 | 1.5462 | -0.178238 | +0.261194 | +0.019585 |
| holdout | primary AND meta >= 0.45 (post-hoc, not pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| fresh_dec | primary only (p_TP >= p_star) | 99 | 100.0% | 33.33% | -0.078925 | 0.8719 | -0.320533 | +0.000000 | +0.000000 |
| fresh_dec | primary AND meta >= 0.50 (pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| fresh_dec | primary AND meta >= 0.55 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| fresh_dec | primary AND meta >= 0.60 (sensitivity) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |
| fresh_dec | primary AND meta >= 0.35 (post-hoc, not pre-registered) | 74 | 74.7% | 31.08% | -0.114514 | 0.8184 | -0.380858 | -0.035589 | -0.060325 |
| fresh_dec | primary AND meta >= 0.40 (post-hoc, not pre-registered) | 18 | 18.2% | 38.89% | -0.138326 | 0.7569 | -0.584105 | -0.059401 | -0.263572 |
| fresh_dec | primary AND meta >= 0.45 (post-hoc, not pre-registered) | 0 | 0.0% | n/a | n/a | n/a | n/a | n/a | n/a |

E19 primary-only reference (saved `e19_model_4h.joblib`, same splits): reuse 602 trades / mean -0.094937 / LB -0.189290; holdout 191 / 0.010126 / -0.197823; fresh_dec 99 / -0.078925 / -0.320533.

Reading of the post-hoc thresholds (not pre-registered, no verdict weight): the upper region of the meta score has no consistent filtering value — at 0.35 reuse improves (mean net R -0.044051 on 415 trades) but holdout and fresh_dec both get worse (-0.049414, -0.114514); at 0.40 reuse and fresh_dec get worse while holdout's 37-trade slice looks good (+0.271320) with LB still < 0. 0.45 and above fire nothing. The meta model's tree count (10) and near-base-rate LL say the same thing: with 12 weak features the OOF primary probabilities carry almost no exploitable information about the sign of r_net beyond the base rate.

### Trade-count notes

- reuse: primary-only 602 trades → combined 0 trades (retention 0.0%).
- holdout: primary-only 191 trades → combined 0 trades (retention 0.0%).
- fresh_dec: primary-only 99 trades → combined 0 trades (retention 0.0%).

## Verdict

| Check | Value |
|---|---|
| reuse combined 0.50 trades | 0 |
| reuse Δ mean net R (combined 0.50 − primary) | n/a |
| reuse Δ 95% LB | n/a |
| reuse condition met (Δ mean R > 0 and Δ LB > 0) | NO |
| holdout Δ mean net R | n/a |
| fresh_dec Δ mean net R | n/a |
| same sign on holdout and fresh_dec | NO |
| adds | NO |

Rule: META-ADDS iff on reuse (design split) the meta>=0.50 combined book improves mean net R and its 95% LB > primary-only LB, and the sign of delta mean net R is the same on holdout and fresh_dec; otherwise META-ADDS-NOTHING.

Note: the pre-registered meta >= 0.50 floor fires **zero** trades on every split — the meta model's whole output range sits below 0.50 (max meta p reuse 0.4418, holdout 0.4298, fresh_dec 0.4418), so under the pre-registered rule the combined book is empty and cannot improve on primary-only. Lower thresholds (0.35 / 0.40 / 0.45) are shown post-hoc only to expose whether the upper region of the meta score has any filtering value; they are not pre-registered and the verdict rule is not applied to them. The meta model itself is near the base rate on every split (ΔLL vs base rate ~0.0002 on reuse/holdout, negative on fresh_dec).

Decision: **META-ADDS-NOTHING** — the meta layer does not improve the primary sequential book under the pre-registered rule (design split and/or sign consistency fails); keep the calibrated primary gate.

## Method notes

- OOF folds: dev unique timestamps split into 5 contiguous chronological blocks; every fold's training set excludes the held-out block plus a 12-bar embargo on both sides so no training label window overlaps the held-out block. Row counts per held-out fold vary slightly because symbol coverage grows over time.
- Fold learners use the E19 4h params with a fixed 52 rounds (E19 4h best iteration from the reuse early stop) so no validation/reuse information enters the OOF probabilities used to train the meta model.
- Full primary model retrained on all dev rows with the same params/rounds and used for reuse/holdout/fresh_dec; parity against the saved E19 artifact is reported above.
- Meta model trained on all dev rows (not only primary-firing rows) with OOF primary probabilities, equal per-symbol sample weights, shallow tree (15 leaves, min_data_in_leaf 100, L2 1.0, feature/bagging fraction 0.8), early stopping (30) on reuse binary log loss.
- Combined book: a row fires when primary p_TP >= p_star AND meta p >= threshold; when both sides fire the higher p_TP side is picked (tie -> long); after a trade the symbol is blocked until entry + exit_bar * 4h. Trades and net R come from the dataset labels (14 bps cost tier).
- Retention = combined trades / primary-only trades on the same split. LB = 2.5th percentile of 2,000 day-block bootstrap resamples over UTC days (seed 20261227), identical to E19.
- No costs, labels, datasets, models or engine code were modified; only this script, `E17_RESULT.md` and the ledger entries were written.

Verdict: EXPLORATORY META-ADDS-NOTHING
