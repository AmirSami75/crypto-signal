# E19 — Pooled 1h and 4h fee-aware LightGBM (19 symbols, fresh Dec vintage)

**Date:** 2026-12-27 · **Status:** DONE · **Family:** e19-mtf-1
**Question:** Does a pooled 3-class LightGBM trained on the new 1h and 4h fee-aware datasets (45 features, E15 model-D parameters, equal per-symbol weights) clear the pre-registered net-edge gates on the never-seen December 2026 vintage?

## Combined summary

| TF | Best iter | Fit s | LL reuse | LL holdout | LL fresh_dec | ECE15 holdout | ECE15 fresh_dec | Trades reuse / holdout / fresh | Fresh mean net R (14 bps) | Fresh PF | Fresh 95% LB | Fresh verdict | Holdout verdict (14 bps) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---|
| 1h | 91 | 6.0 | 0.766635 | 0.774282 | 0.772081 | 0.012071 | 0.028213 | 2,355 / 898 / 406 | -0.141819 | 0.8007 | -0.276073 | REJECT | REJECT |
| 4h | 52 | 2.3 | 0.941141 | 0.946683 | 0.981852 | 0.031484 | 0.048517 | 602 / 191 / 99 | -0.078925 | 0.8719 | -0.320533 | INCONCLUSIVE | REJECT |

## 1h timeframe

| Item | Value |
|---|---|
| Dataset | `research_lab/artifacts/e19_dataset_1h.parquet` sha256 `114d1c3278a8fbb22671d350252182957cadd48dbc10f4c63129a21a0addcf7e` |
| Rows | dev 331,088 · reuse 219,816 · holdout 82,992 · fresh_dec 22,800 |
| Labels | `fee_aware_tb_2_1_h24_atr14_cost14` (tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, horizon=24); p_star=(1+cost_atr)/3.0 |
| Features | 45; sha256 `4a8d9d5f47511daca960fe5348fb0413f2983ffae82bccda0218b2e90f1d3ce5` |
| Model | E15 model-D params, LightGBM 3-class unweighted, no symbol categorical, equal per-symbol weights; best iter 91 (reuse LL 0.766635); fit 6.0s |
| Decision rule | `p_TP(side) >= p_star`; sequential non-overlapping per symbol via `exit_bar`; day-block bootstrap 2,000 resamples seed 20261227 |

### Row metrics

| Split | Rows | Log loss | ECE15 (p_TP vs label==1) | Brier(p_TP) | Brier(3-class) | Macro-F1 |
|---|---:|---:|---:|---:|---:|---:|
| reuse | 219,816 | 0.766635 | 0.014451 | 0.214445 | 0.482866 | 0.2719 |
| holdout | 82,992 | 0.774282 | 0.012071 | 0.215094 | 0.489253 | 0.2673 |
| fresh_dec | 22,800 | 0.772081 | 0.028213 | 0.216342 | 0.485160 | 0.2757 |

### Book (14 bps round-trip) and take-all baseline

| Split | Trades | Win rate | Mean net R | PF | 95% day-block LB | Take-all row mean r_net | Take-all sequential mean R |
|---|---:|---:|---:|---:|---:|---:|---:|
| reuse | 2,355 | 32.95% | -0.104405 | 0.8516 | -0.162733 | -0.128727 | -0.114305 |
| holdout | 898 | 33.30% | -0.077554 | 0.8884 | -0.169903 | -0.110310 | -0.189833 |
| fresh_dec | 406 | 31.28% | -0.141819 | 0.8007 | -0.276073 | -0.084758 | -0.075528 |

### Cost-tier sensitivity (14 / 8 / 4 bps round-trip; sensitivity only, not separate candidates)

| Tier | Split | Trades | Win rate | Mean net R | PF | 95% day-block LB |
|---|---|---:|---:|---:|---:|---:|
| 14bps | holdout | 898 | 33.30% | -0.077554 | 0.8884 | -0.169903 |
| 14bps | fresh_dec | 406 | 31.28% | -0.141819 | 0.8007 | -0.276073 |
| 8bps | holdout | 1,365 | 33.85% | -0.047375 | 0.9303 | -0.134416 |
| 8bps | fresh_dec | 536 | 30.60% | -0.144168 | 0.7966 | -0.255862 |
| 4bps | holdout | 1,981 | 33.77% | -0.029423 | 0.9561 | -0.122035 |
| 4bps | fresh_dec | 719 | 31.85% | -0.087811 | 0.8723 | -0.236885 |

### Verdict — 1h

| Gate (fresh_dec primary) | Value | Threshold | Pass |
|---|---:|---|---|
| Net expectancy (mean net R) | -0.141819 | > 0 | FAIL |
| 95% day-block bootstrap LB | -0.276073 | > 0 | FAIL |
| Profit factor | 0.8007 | >= 1.10 | FAIL |
| Sequential trades | 406 | >= 300 | PASS |
| ECE15 (p_TP vs label==1) | 0.028213 | < 0.02 | FAIL |

Verdict (1h, fresh_dec): REJECT

Failure reason / gate note: REJECT: failed gates net_expectancy_gt_0, boot_lb95_gt_0, profit_factor_ge_1_10, ece_lt_0_02; fresh_dec trades=406, mean_net_r=-0.141819, lb95=-0.276073, PF=0.8007, ECE15=0.028213

Context — 14 bps holdout verdict: REJECT (trades=898, mean net R=-0.077554, LB=-0.169903, PF=0.8884, ECE15=0.012071; failed gates: net_expectancy_gt_0, boot_lb95_gt_0, profit_factor_ge_1_10).

Artifact: `research_lab/artifacts/e19_model_1h.joblib` (0.93 MB) + `research_lab/artifacts/e19_config_1h.json`.
Elapsed: 7.2 s.

## 4h timeframe

| Item | Value |
|---|---|
| Dataset | `research_lab/artifacts/e19_dataset_4h.parquet` sha256 `58593bdb68eb449744c3645fa9c885187c58672dad4ce258779f7e4d2b2fb6f0` |
| Rows | dev 63,076 · reuse 54,142 · holdout 20,748 · fresh_dec 5,472 |
| Labels | `fee_aware_tb_2_1_h12_atr14_cost14` (tp_atr=2.0, sl_atr=1.0, atr_window=14, cost_bps=14.0, horizon=12); p_star=(1+cost_atr)/3.0 |
| Features | 45; sha256 `6432a8304acdfaf9422a75d9d4c40b50f3f881d70616d6985492e616080a2e3b` |
| Model | E15 model-D params, LightGBM 3-class unweighted, no symbol categorical, equal per-symbol weights; best iter 52 (reuse LL 0.941141); fit 2.3s |
| Decision rule | `p_TP(side) >= p_star`; sequential non-overlapping per symbol via `exit_bar`; day-block bootstrap 2,000 resamples seed 20261227 |

### Row metrics

| Split | Rows | Log loss | ECE15 (p_TP vs label==1) | Brier(p_TP) | Brier(3-class) | Macro-F1 |
|---|---:|---:|---:|---:|---:|---:|
| reuse | 54,142 | 0.941141 | 0.015129 | 0.188243 | 0.565326 | 0.2873 |
| holdout | 20,748 | 0.946683 | 0.031484 | 0.195594 | 0.569225 | 0.2992 |
| fresh_dec | 5,472 | 0.981852 | 0.048517 | 0.192947 | 0.591244 | 0.3040 |

### Book (14 bps round-trip) and take-all baseline

| Split | Trades | Win rate | Mean net R | PF | 95% day-block LB | Take-all row mean r_net | Take-all sequential mean R |
|---|---:|---:|---:|---:|---:|---:|---:|
| reuse | 602 | 33.89% | -0.094937 | 0.8480 | -0.189290 | -0.055063 | -0.041629 |
| holdout | 191 | 38.22% | 0.010126 | 1.0163 | -0.197823 | -0.031040 | -0.166266 |
| fresh_dec | 99 | 33.33% | -0.078925 | 0.8719 | -0.320533 | -0.000045 | -0.036441 |

### Cost-tier sensitivity (14 / 8 / 4 bps round-trip; sensitivity only, not separate candidates)

| Tier | Split | Trades | Win rate | Mean net R | PF | 95% day-block LB |
|---|---|---:|---:|---:|---:|---:|
| 14bps | holdout | 191 | 38.22% | 0.010126 | 1.0163 | -0.197823 |
| 14bps | fresh_dec | 99 | 33.33% | -0.078925 | 0.8719 | -0.320533 |
| 8bps | holdout | 210 | 36.67% | -0.026231 | 0.9585 | -0.219799 |
| 8bps | fresh_dec | 109 | 34.86% | -0.073844 | 0.8799 | -0.296030 |
| 4bps | holdout | 220 | 36.82% | -0.011015 | 0.9823 | -0.192551 |
| 4bps | fresh_dec | 111 | 35.14% | -0.057341 | 0.9058 | -0.283078 |

### Verdict — 4h

| Gate (fresh_dec primary) | Value | Threshold | Pass |
|---|---:|---|---|
| Net expectancy (mean net R) | -0.078925 | > 0 | FAIL |
| 95% day-block bootstrap LB | -0.320533 | > 0 | FAIL |
| Profit factor | 0.8719 | >= 1.10 | FAIL |
| Sequential trades | 99 | >= 300 | FAIL |
| ECE15 (p_TP vs label==1) | 0.048517 | < 0.02 | FAIL |

Verdict (4h, fresh_dec): INCONCLUSIVE

Failure reason / gate note: INCONCLUSIVE: fresh_dec trade count 99 < 100/300; fresh_dec trades=99, mean_net_r=-0.078925, lb95=-0.320533, PF=0.8719, ECE15=0.048517

Context — 14 bps holdout verdict: REJECT (trades=191, mean net R=0.010126, LB=-0.197823, PF=1.0163, ECE15=0.031484; failed gates: boot_lb95_gt_0, profit_factor_ge_1_10, trades_ge_300, ece_lt_0_02).

Artifact: `research_lab/artifacts/e19_model_4h.joblib` (0.53 MB) + `research_lab/artifacts/e19_config_4h.json`.
Elapsed: 2.7 s.

## Method notes

- Fit on dev only (equal per-symbol sample weights); early stopping and iteration count on reuse multiclass log loss; holdout untouched during fitting; fresh_dec is the primary out-of-vintage gate.
- Book: per symbol, at each timestamp the long/short rows fire if `p_TP(side) >= p_star`; when both fire the higher p_TP is picked (tie -> long); after a trade all rows of that symbol are skipped until `entry timestamp + exit_bar * bar` has passed. Trades and net R come from the dataset labels.
- 95% LB is the 2.5th percentile of 2,000 day-block bootstrap resamples (seed 20261227) over UTC days.
- Cost sensitivity rescales `cost_atr' = cost_atr * bps/14`, `r_net' = r_gross - cost_atr'`, `p_star' = (1 + cost_atr') / 3.0`; model probabilities and labels are unchanged. Reported only as sensitivity, not as separate candidates.
- Verdict rule: PASS iff net expectancy > 0 and 95% LB > 0 and PF >= 1.10 and trades >= 300 and ECE15 < 0.02 on fresh_dec; REJECT if the gate fails with >= 100 trades; INCONCLUSIVE if fewer than 100 trades (fewer than 300 trades and sign positive/undecided).

