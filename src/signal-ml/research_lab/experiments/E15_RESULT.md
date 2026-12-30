# E15 — Pooled multi-symbol fee-aware 5m GBDT (core model rebuild)

**Date:** 2026-12-27 · **Status:** DONE · **Family:** 5m-pooled-gbdt-1
**Question:** Does a pooled 7-major + 12-alt fee-aware 5m GBDT (deduped repo features, reparameterised windows, closed-candle 1h MTF, compact vol-regime block, symbol categorical, equal per-symbol weights) beat the majors-only HGB on log-loss and reach a net-positive economic cell?

## Dataset / split / feature banner

| Item | Value |
|---|---|
| Dataset | E15 pooled 5m parquet panel, 7,905,628 rows (majors 4,261,830 + alts 3,643,798) |
| Symbols | 7 majors: ADAUSDT, BNBUSDT, BTCUSDT, DOGEUSDT, ETHUSDT, SOLUSDT, XRPUSDT; 12 alts: XMRUSDT, BRUSDT, INITUSDT, SKYAIUSDT, HUSDT, SQDUSDT, ICNTUSDT, IDOLUSDT, TAGUSDT, AKEUSDT, BLESSUSDT, HANAUSDT |
| Files | `research_lab/artifacts/e15_dataset_majors.parquet` sha256 `638dd33384a73f3333e02fd406031be10096107ad5f9400e25253ca6912b950c`; `e15_dataset_alts.parquet` sha256 `e69626ca2c4355cacf360045a495caa8a430f70c52e26a49ca976a3f0a5be69b` |
| Split rows | dev **4,273,668** (<2026-01-01) · reuse **2,637,880** (2026-01-01..2026-08-31) · holdout **994,080** (2026-09-01..2026-11-30) |
| Labels | `fee_aware_labels.labelled_bars` tp_atr=2.0 sl_atr=1.0 horizon=48 atr_window=14 cost_bps=14.0 delta=0.0; 3-class TP-first(+1)/SL-first(-1)/timeout(0); p_star=(1+cost_atr)/3.0 |
| Features | 45: 32 deduped repo features + 5 closed-candle 1h MTF + 4 vol-regime + 4 barrier/request fields; SHA-256 of newline-joined feature names = `a8ec4b228987cd4cdf2ae036c0c1b3e2ec9a19c7b588939fb86983e78e3b90f3` |
| Sample weighting | Equal per-symbol weights (normalized mean 1), dev rows only |
| Validation | Fit on dev; early-stopping/validation and iteration count on reuse; select by reuse log loss |
| Decision rule | Trade row if `p_TP(side) >= p_star` (row's own fee-aware threshold); sequential non-overlapping per-symbol book |

## Models and reuse validation metrics

| ID | Model | Features / symbols | Best iter | Dev rows used | Fit s | Reuse LL | Reuse ECE15 | Reuse macro-F1 | Reuse trades | Reuse mean net R | Reuse PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | HGB baseline (majors only, 32 repo feats) | 32 feats; 7 majors | 1 | 2,937,326 | 9.9 | 0.670539 | 0.005530 | 0.2784 | 23 | 0.057009 | 1.0901 |
| B | HGB pooled (45 feats + symbol cat) | 45 feats; 19 symbols | 44 | 4,273,668 | 42.9 | 0.662712 | 0.004199 | 0.2752 | 3,151 | -0.100406 | 0.8591 |
| C | LightGBM pooled (45 feats + symbol cat) | 45 feats; 19 symbols | 88 | 4,273,668 | 35.7 | 0.661951 | 0.004785 | 0.2703 | 3,999 | -0.098368 | 0.8626 |
| D | LightGBM pooled (45 feats, no symbol cat) | 45 feats; 19 symbols | 91 | 4,273,668 | 37.7 | 0.661901 | 0.004807 | 0.2698 | 3,639 | -0.075754 | 0.8927 |

**Selected model:** **D** — pooled LightGBM, 45 features without symbol categorical, all 19 symbols. Selected because it had the lowest reuse log loss (0.661901); chosen iteration count **91** trees by reuse early stopping. Rows used for fit: 4,273,668/4,273,668 (subsample factor 1/1).

## Ablations — reuse only (holdout not touched for ablations)

| Comparison | Δ log loss (left − right) | Δ mean net R (left − right) | Δ ECE15 |
|---|---:|---:|---:|
| B − A (pooling + extra features + symbol cat vs baseline) | -0.007828 | -0.157415 | -0.001331 |
| C − B (LightGBM vs HGB, same features/symbol cat) | -0.000761 | +0.002037 | +0.000586 |
| C − D (symbol categorical effect, diagnostic) | +0.000050 | -0.022614 | -0.000022 |

## Holdout — single sealed look (2026-09-01 → 2026-11-30)

Economic rows are the pre-registered sequential non-overlapping book per symbol (one position per symbol at a time; rows of that symbol skipped until the exit bar has passed; same-timestamp long/short ties choose higher p_TP, baseline/take-all long first). LL/ECE/Brier are over all holdout rows for the row-level probability model.

| Row | Trades | Win rate | Mean net R | PF | 95% day-block LB | Log loss | ECE15 | Brier(p_TP) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Selected model D — economic book | 2,163 | 32.73% | -0.100394 | 0.8590 | -0.156734 | 0.662447 | 0.006577 | 0.221895 |
| Baseline HGB A — economic book | 6 | 50.00% | 0.225882 | 1.4421 | -1.029315 | 0.672206 | 0.005099 | 0.221903 |
| Take-all — sequential book (long-first) | 69,259 | 32.07% | -0.498172 | 0.4995 | -0.536502 | n/a | n/a | n/a |
| Take-all — all candidate rows (reference only, non-sequential) | 994,080 | 33.09% | -0.470870 | 0.5201 | -0.500848 | n/a | n/a | n/a |

## Gate components — selected model on holdout

| Gate | Value | Threshold | Pass |
|---|---:|---|---|
| Net expectancy (mean net R) | -0.100394 | > 0 | FAIL |
| 95% day-block bootstrap lower bound | -0.156734 | > 0 | FAIL |
| Profit factor | 0.8590 | >= 1.10 | FAIL |
| Sequential trades | 2,163 | >= 300 | PASS |
| ECE (p_TP vs label==1, 15 equal-width bins) | 0.006577 | < 0.02 | PASS |

Verdict: REJECT

Failure reason / gate note: REJECT: failed gates net_expectancy_gt_0, boot_lb95_gt_0, profit_factor_ge_1_10; holdout trades=2163, mean_net_r=-0.100394, lb95=-0.156734, PF=0.8590, ECE15=0.006577

## Calibration decile table — selected model on holdout (p_TP vs label==1)

| Decile (equal-frequency by p_TP) | N | Mean p_TP | Observed TP rate | Gap (mean p − observed) |
|---:|---:|---:|---:|---:|
| 1 | 99,408 | 0.293923 | 0.328575 | -0.034652 |
| 2 | 99,408 | 0.315960 | 0.315779 | 0.000180 |
| 3 | 99,408 | 0.323251 | 0.313365 | 0.009886 |
| 4 | 99,408 | 0.327980 | 0.327227 | 0.000753 |
| 5 | 99,408 | 0.332402 | 0.337287 | -0.004885 |
| 6 | 99,408 | 0.336689 | 0.334369 | 0.002320 |
| 7 | 99,408 | 0.341029 | 0.335406 | 0.005623 |
| 8 | 99,408 | 0.345280 | 0.345103 | 0.000177 |
| 9 | 99,408 | 0.349461 | 0.348755 | 0.000706 |
| 10 | 99,408 | 0.363715 | 0.333092 | 0.030623 |

## Memory, fit times, artifacts and notes

- Peak process RSS (VmHWM): **6482 MB**; wall elapsed **153.4 s**; fit times: A=9.9s, B=42.9s, C=35.7s, D=37.7s.
- Subsample factors: A=1/1, B=1/1, C=1/1, D=1/1 (no memory-pressure halving unless factor > 1).
- Selected model artifact saved: `research_lab/artifacts/e15_selected_model.joblib` (0.94 MB) + `e15_selected_config.json` (0.0029 MB); combined well below ~150 MB.
- Evaluation book rule: per symbol rows processed by timestamp; first row with `p_TP >= p_star` opens at most one virtual position; all rows of that symbol skipped until `exit_bar` bars after entry has passed (next eligible timestamp > entry timestamp + exit_bar*5m); then next signal allowed. At a shared long/short timestamp among firing rows, the higher p_TP wins (tie → long). Count trades and sum row `r_net` from the dataset labels.
- 95% LB is the 2.5th percentile of 2,000 day-block bootstrap resamples (seed 20261227) over all UTC calendar days in the split; row-level take-all is reported only as a reference and is not sequential.
- Holdout was touched once for the selected model, baseline A, and take-all; no holdout ablations. Reuse block is the previously scored dev-gate block and is not promoted as a holdout.
- Environment: Python 3.14 venv, scikit-learn 1.9.0 HistGradientBoostingClassifier, LightGBM 4.7.0, no CatBoost; no Docker/container training; no git writes.

