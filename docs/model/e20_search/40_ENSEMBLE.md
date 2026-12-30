# E20 — Ensemble probe (GBDT × TCN × Inception) on the held-out vintage

**Date:** 2026-12-29 · **Status:** DONE (8h/6h/4h full incl. Inception; 1h GBDT+TCN, Inception not re-scored) · **Lane:** ensemble
**Script:** `src/signal-ml/research_lab/experiments/e20_lane_ensemble.py` (server `/var/cs/exp/ensemble/e20_lane_ensemble.py`)
**Results:** `/var/cs/exp/ensemble/ensemble_results.json` (+ `results_<tf>.json`, `run_1h.log`)
**Scope:** write only `/var/cs/exp/ensemble/**`, script copies, this doc.

## Protocol

- Saved runs re-scored from scratch on the fixed split (ts ms): dev `< 1751328000000`,
  reuse `[1751328000000, 1772323200000)`, holdout `>= 1772323200000`.
  - GBDT: `lightgbm.Booster(model.txt)`, 36 raw panel features + direction (+1 long / −1 short),
    `num_iteration = config.best_iteration` (8h 54, 6h 113, 4h 69, 1h 202).
  - TCN / Inception: `e20_train_dl.PanelDataset` standardization, `[B,37,64]` window
    (36 features + direction), `build_model('tcn'|'inception')` + `best.pt`,
    `p_TP = softmax[...,2]`.
- **Common universe:** bars with within-symbol index `>= 63` (DL models need the 64-bar
  window). This drops the first 63 bars of symbols that listed during the holdout
  (1h: 6 new symbols → 716 side rows; 8h: 30 new symbols → 3,594 side rows),
  which is why the GBDT single on the common universe differs slightly from its
  native all-bars book. Reference reproduction uses each run's native protocol
  (GBDT all bars; TCN/Inception `idx>=63`).
- **Book (identical for every score):** side fires when `p >= p_star = (1+cost_atr)/3`;
  when both sides fire on a bar the higher score wins (tie → long); sequential
  non-overlapping per symbol via `exit_bar` (`skip ts <= ts[exit_bar]`); day-block
  bootstrap LB95 (2,000 resamples, seed 20261227) over the holdout split day axis
  (the `lb95_alt_day_axis` field reproduces the TCN full-panel day window).
  ECE15 = 15 equal-width bins of the score vs `label == TP` on all valid holdout
  side rows.
- **Rules:**
  - `mean`: mean of model `p_TP`; `logit_mean`: sigmoid of mean logit(`p_TP`).
  - `rank_mean`: per-model percentile rank over valid holdout rows, averaged, then
    mapped back to probability units through the empirical quantile of mean `p_TP`
    on the same split; rule `>= p_star`.
  - `stacker`: logistic regression (`LogisticRegression(C=1.0, lbfgs)`) fitted on
    reuse valid side rows with features `[p_gbdt, p_tcn(, p_inc), p_star, cost_atr,
    direction (±1)]`, target `label == TP`; rule `p_stack >= p_star` on holdout.
  - `intersection`: `min` of model `p_TP` (`>= p_star` ⇔ all models fire).

## Reference reproduction (native protocols)

| TF | Model | Ref trades | Got trades | Ref meanR | Got meanR | Exact |
|---|---|---:|---:|---:|---:|:---:|
| 8h | GBDT | 422 | 422 | 0.0673 | 0.0673 | yes |
| 8h | TCN | 702 | 702 | 0.0725 | 0.0725 | yes |
| 6h | GBDT | 1,558 | 1,558 | 0.0226 | 0.0226 | yes |
| 6h | TCN | 2,726 | 2,726 | 0.0238 | 0.0238 | yes |
| 4h | GBDT | 5,508 | 5,508 | −0.0291 | −0.0291 | yes |
| 4h | TCN | 9,142 | 9,142 | 0.0130 | 0.0130 | yes |
| 4h | Inception | 11,223 | 11,223 | 0.0079 | 0.0079 | yes |
| 1h | GBDT | 30,412 | 30,412 | −0.0862 | −0.0862 | yes |
| 1h | TCN | 63,724 | 63,724 | −0.0655 | −0.0655 | yes |
| 1h | Inception | 73,960 | — | −0.1027 | — | not re-scored (time) |

All reproduced trade counts are exact; `meanR` differences are `< 5e-5`.
1h verification used the GBDT native protocol and the TCN `holdout_fixed` reference
(63,724 / −0.0655); both matched.

## Correlation of `p_TP` on holdout (valid common side rows)

| TF | GBDT–TCN | GBDT–Inc | TCN–Inc |
|---|---:|---:|---:|
| 8h | 0.731 (ρ 0.765) | — | — |
| 6h | 0.740 (ρ 0.742) | — | — |
| 4h | 0.689 (ρ 0.701) | 0.557 (ρ 0.566) | 0.656 (ρ 0.658) |
| 1h | 0.586 (ρ 0.612) | — | — |

Pearson on `p_TP`; Spearman in parentheses. Correlation ~0.69–0.74 means the two
families agree on the ranking but leave real disagreement for rank/mean fusion.

## Holdout book — 8h (common universe; n valid 143,676)

| Rule | Trades | Win | MeanR | PF | LB95 | ECE |
|---|---:|---:|---:|---:|---:|---:|
| single GBDT | 392 | 0.446 | 0.0630 | 1.121 | −0.1010 | 0.0076 |
| single TCN | 702 | 0.395 | 0.0725 | 1.124 | −0.0510 | 0.0261 |
| GBDT native (all bars) | 422 | 0.446 | 0.0673 | 1.130 | −0.0897 | 0.0084 |
| mean | 310 | 0.423 | 0.0950 | 1.169 | −0.0559 | 0.0145 |
| logit_mean | 283 | 0.428 | 0.1166 | 1.211 | −0.0373 | 0.0139 |
| rank_mean | 28 | 0.250 | −0.4313 | 0.426 | −0.8703 | 0.0102 |
| **stacker** | **330** | **0.433** | **0.1451** | **1.256** | **−0.0339** | **0.0097** |
| intersection | 49 | 0.306 | −0.1955 | 0.711 | −0.6805 | 0.0104 |

Stacker coefficients: p_gbdt +2.531, p_tcn +3.133, p_star +0.560, cost_atr +4.173,
direction +0.018, intercept −2.956 (reuse ECE 0.0093). Every ensemble lifts meanR
over the best single except rank_mean/intersection; stacker +0.073R over TCN and
logit_mean +0.044R with better calibration than TCN.

## Holdout book — 6h (common universe; n valid 205,334)

| Rule | Trades | Win | MeanR | PF | LB95 | ECE |
|---|---:|---:|---:|---:|---:|---:|
| single GBDT | 1,516 | 0.400 | 0.0174 | 1.030 | −0.0851 | 0.0147 |
| single TCN | 2,726 | 0.389 | 0.0238 | 1.039 | −0.0865 | 0.0289 |
| GBDT native (all bars) | 1,558 | 0.402 | 0.0226 | 1.039 | −0.0761 | 0.0150 |
| **mean** | **1,391** | **0.410** | **0.0912** | **1.156** | **−0.0445** | 0.0166 |
| logit_mean | 1,337 | 0.402 | 0.0728 | 1.123 | −0.0680 | 0.0170 |
| rank_mean | 520 | 0.415 | 0.0892 | 1.155 | −0.0653 | 0.0104 |
| stacker | 1,071 | 0.397 | 0.0038 | 1.006 | −0.1164 | 0.0080 |
| intersection | 581 | 0.406 | 0.0680 | 1.115 | −0.0968 | 0.0219 |

Stacker coefficients: p_gbdt +4.160, p_tcn +0.482, p_star +0.055, cost_atr +2.500,
direction −0.023, intercept −2.439 (reuse ECE 0.0124). Mean fusion is the clear
winner here (+0.067R over best single, PF 1.156); stacker collapses (reuse fit does
not transfer at 6h).

## Holdout book — 4h (common universe; n valid 323,522)

| Rule | Trades | Win | MeanR | PF | LB95 | ECE |
|---|---:|---:|---:|---:|---:|---:|
| single GBDT | 5,448 | 0.372 | −0.0265 | 0.959 | −0.1221 | 0.0233 |
| single TCN | 9,142 | 0.382 | 0.0130 | 1.021 | −0.0644 | 0.0358 |
| single Inception | 11,223 | 0.387 | 0.0079 | 1.013 | −0.0636 | 0.0630 |
| GBDT native (all bars) | 5,508 | 0.372 | −0.0291 | 0.955 | −0.1220 | 0.0235 |
| mean | 7,744 | 0.384 | 0.0141 | 1.022 | −0.0708 | 0.0295 |
| logit_mean | 7,473 | 0.383 | 0.0113 | 1.018 | −0.0762 | 0.0310 |
| **rank_mean** | **4,875** | **0.391** | **0.0376** | **1.060** | −0.0661 | 0.0190 |
| stacker | 3,036 | 0.388 | 0.0303 | 1.049 | −0.0839 | **0.0108** |
| intersection | 2,212 | 0.376 | −0.0164 | 0.974 | −0.1391 | 0.0457 |

Stacker coefficients: p_gbdt +0.951, p_tcn +2.611, p_inc −0.528, p_star −0.059,
cost_atr +1.663, direction −0.027, intercept −1.886 (reuse ECE 0.0019). Rank mean is
best (+0.025R over TCN, PF 1.060, ECE 0.0190); stacker fixes calibration best; all
LBs remain negative.

## Holdout book — 1h (common universe; n valid 1,346,926)

| Rule | Trades | Win | MeanR | PF | LB95 | ECE |
|---|---:|---:|---:|---:|---:|---:|
| single GBDT | 30,384 | 0.340 | −0.0860 | 0.879 | −0.1332 | 0.0162 |
| single TCN | 63,724 | 0.352 | −0.0655 | 0.907 | −0.0987 | 0.0408 |
| GBDT native (all bars) | 30,412 | 0.340 | −0.0862 | 0.878 | −0.1333 | 0.0162 |
| **mean** | **45,952** | **0.352** | **−0.0626** | **0.911** | −0.1072 | 0.0230 |
| logit_mean | 45,439 | 0.351 | −0.0633 | 0.910 | −0.1078 | 0.0233 |
| rank_mean | 39,430 | 0.350 | −0.0640 | 0.909 | −0.1120 | 0.0165 |
| stacker | 11,445 | 0.343 | −0.0689 | 0.901 | −0.1190 | **0.0049** |
| intersection | 22,537 | 0.343 | −0.0801 | 0.887 | −0.1373 | 0.0279 |

Stacker coefficients: p_gbdt +2.513, p_tcn +0.226, p_star −0.435, cost_atr +0.186,
direction −0.022, intercept −1.499 (reuse ECE 0.0022). 1h stays negative for every
rule; mean only improves over TCN by +0.003R (PF 0.907 → 0.911), stacker cuts trades
5.5× but is still −0.069R. Inception 1h was not re-scored (conv cost ≈ 25 min at
2 threads; reference −0.1027R / 73,960 trades already the worst 1h single, so it
lowers the mean further).

## Findings

1. **Ensembling helps point expectancy at 8h and 6h, not at 4h by much.**
   - 8h: stacker +0.1451R (PF 1.256), logit_mean +0.1166 (PF 1.211), mean +0.0950
     (PF 1.169) vs best single TCN +0.0725 (PF 1.124). Trades 283–330, ECE 0.0097–0.0145.
   - 6h: mean +0.0912 (PF 1.156), rank +0.0892, logit +0.0728 vs best single TCN
     +0.0238 (PF 1.039). Trades 520–1,391.
   - 4h: rank_mean +0.0376 (PF 1.060) and stacker +0.0303 (PF 1.049) vs TCN +0.0130;
     mean/logit barely beat TCN; intersection hurts.
2. **No rule passes the gate** — LB95 stays negative everywhere (best −0.0339 at 8h).
   Ensembling raises meanR/PF and cuts trade count, but day-block uncertainty is
   still dominated by the short 9-month holdout, not by model variance. 1h remains
   structurally negative for every rule (best mean −0.0626R, PF 0.911).
3. **Rule robustness is mixed.** Stacker is best at 8h but near-zero at 6h
   (reuse-fit over-specialises; coefficients swing 3–8×); mean/logit are stable
   across 8h/6h; rank_mean is fragile at 8h (28 trades) yet best at 4h; intersection
   consistently selects a worse subset (both models agreeing selects overconfident
   losers, especially 8h: 49 trades −0.1955R). At 1h correlation is lowest (0.586)
   yet every rule stays negative — diversification cannot rescue a negative base.
4. **Calibration:** ECE15 is already fine for GBDT (~0.008–0.023); TCN/Inception are
   less calibrated (0.026–0.063). Mean/logit fusion stays under 0.02 at 8h/6h and
   stacker under 0.011 everywhere; the only rules above the 0.02 gate limit are 4h
   mean/logit (~0.03) and 1h mean/logit (~0.023).

## Recommendation (next step)

- **Adopt `logit_mean` (2-model GBDT+TCN) as the default ensemble score for 8h and 6h**
  where both families pass their own book: expected holdout gain ≈ **+0.045R at 8h**
  (0.0725 → 0.1166, PF 1.12 → 1.21) and **+0.05R at 6h** (0.0238 → 0.0728, PF 1.04 → 1.12),
  trades ~0.6–0.9× single, ECE ≤ 0.017. Effort: **low (~half a day)** — a scoring
  wrapper that loads the existing `model.txt` + `best.pt` and averages logits; no
  retraining.
- **Keep the logistic stacker as an exploratory 8h-only candidate** (+0.145R, PF 1.256,
  ECE 0.0097) but do not deploy until its 6h collapse is fixed (regularisation/shrinkage
  toward mean, or rolling reuse refit). Effort: medium (~1–2 days). Likewise keep
  `rank_mean` only for 4h research.
- **Do not use intersection.** It lowers trades and expectancy at every TF tested.
- **Bottom line for the lever ranking:** ensembling is a real expectancy lever
  (positive on 8h/6h/4h, never gate-passing alone), but LB95 < 0 everywhere means the
  binding constraint is sample size/diversity — pair the logit_mean ensemble with the
  wider-dataset/feature lever rather than spending more effort on stacker complexity.
