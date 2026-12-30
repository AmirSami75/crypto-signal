# E20 GBDT baseline — LightGBM reference on the E20 panels (1h / 4h / 1d)

**Date:** 2026-12-28 · **Status:** DONE · **Model:** LightGBM multiclass (3-class: 0 = SL, 1 = timeout, 2 = TP)
**Script:** `src/signal-ml/research_lab/experiments/e20_train_gbdt.py` (server `/var/cs/scripts/e20_train_gbdt.py`)
**Runs:** `/var/cs/runs/e20_1h_lgbm`, `/var/cs/runs/e20_4h_lgbm`, `/var/cs/runs/e20_1d_lgbm` (TensorBoard port 6006)
**Logs:** `/var/cs/logs/e20_gbdt_1h.log`, `e20_gbdt_4h.log`, `e20_gbdt_1d.log`

## Data and protocol

- Panels: `/var/cs/data/e20/panels/<TF>/*.npz`; both sides per bar (long + short), rows = 2 × bars minus `label == -2` unresolved rows.
- Features: the 36 panel features (metadata `feature_columns.json`) + `direction` (+1 long / -1 short) as the 37th feature.
- Target: `label -1 → class 0 (SL)`, `0 → class 1 (timeout)`, `+1 → class 2 (TP)`.
- Sample weights: equal per-symbol weights (row weight `1 / n_rows_of_symbol`, normalized to mean 1), dev only — same as E15/E19.
- Splits by `ts` (epoch ms): **dev** `< 2025-07-01T00:00Z` (1751328000000); **reuse** `2025-07-01 .. 2026-03-01`; **holdout** `>= 2026-03-01T00:00Z` (1772323200000). The 2026 holdout is exploratory (2026 is burned by E15–E19).
- LightGBM params (E19/E15 model D): `learning_rate 0.05, num_leaves 31, min_data_in_leaf 20, lambda_l2 0, feature_fraction 1.0, bagging 1.0/0, max_bin 255, seed 20261227, deterministic true, num_threads 3`; early stopping on reuse `multi_logloss`, patience 50, max 600 rounds.
- Labels: fee-aware triple barrier (TP 2.0 ATR / SL 1.0 ATR, ATR14, 14 bps round trip), horizons 1h 24 bars, 4h 12 bars, 1d 2 bars.
- Book rule (holdout): long/short row fires when `p_TP(side) >= p_star = (1 + cost_atr)/3`; when both sides fire on a bar the higher `p_TP` wins (tie → long); sequential non-overlapping per symbol — after entry at bar `t` skip events with `ts <= ts[exit_bar]`; day-block bootstrap LB95 = 2.5th percentile of 2,000 resamples (seed 20261227).
- ECE15: 15 equal-width bins of `p_TP` vs `(label == TP)`. Base-rate LL = entropy of the split's empirical class distribution.

## Results (per timeframe)

| TF | Dev rows | Reuse rows | Holdout rows | Best iter | Fit s | LL reuse | Base LL reuse | LL holdout | Base LL holdout | Acc reuse | Acc holdout | ECE15 reuse | ECE15 holdout | Book trades | Win rate | Mean net R | PF | LB95 | Runtime s | Peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1h | 2,447,648 | 978,274 | 1,347,642 | 202 | 73.2 | 0.751744 | 0.772140 | 0.755763 | 0.770124 | 0.6449 | 0.6492 | 0.010459 | 0.016221 | 30,412 | 33.98% | -0.086246 | 0.8784 | -0.133317 | 87.1 | 2,017 |
| 4h | 542,744 | 211,734 | 325,252 | 69 | 9.9 | 0.918451 | 0.944580 | 0.939454 | 0.959809 | 0.5892 | 0.5800 | 0.017171 | 0.023541 | 5,508 | 37.16% | -0.029144 | 0.9549 | -0.122011 | 12.1 | 804 |
| 1d | 36,170 | 18,924 | 25,732 | 44 | 1.0 | 0.674447 | 0.706649 | 0.681274 | 0.701708 | 0.7371 | 0.7364 | 0.004322 | 0.015727 | 21 | 33.33% | -0.180479 | 0.7196 | -0.617375 | 1.7 | 433 |

Notes:
- **Log-loss margins vs base-rate:** 1h +0.0204 reuse / +0.0144 holdout; 4h +0.0261 reuse / +0.0204 holdout; 1d +0.0322 reuse / +0.0204 holdout. The model beats the class base-rate entropy on log loss on every split, but the book is still negative after cost on every timeframe.
- **Book composition:** 1h long 6,818 / short 23,594; 4h long 644 / short 4,864; 1d long 18 / short 3. All holdouts span 274 UTC days (1h/1d) or 273 days (4h).
- **Book ECE** equals the holdout row ECE15 above (computed over all valid holdout side samples).
- Symbols: 1h 105, 4h 104, 1d 53 non-empty panels. 1d has fewer symbols because the 720-bar `atr_pct_rank_720` warm-up drops short-history listings.
- Runtime/memory are whole-run wall clock (load + fit + evaluate + TensorBoard) and peak RSS (`VmHWM`); the training job ran alongside the 1h TCN job with `num_threads=3`.

## Comparison vs E19 (holdout, 14 bps)

| | E19 1h holdout | E20 1h holdout | E19 4h holdout | E20 4h holdout | E19 1d holdout | E20 1d holdout |
|---|---:|---:|---:|---:|---:|---:|
| LL | 0.774282 | 0.755763 | 0.946683 | 0.939454 | n/a | 0.681274 |
| ECE15 | 0.012071 | 0.016221 | 0.031484 | 0.023541 | n/a | 0.015727 |
| Trades | 898 | 30,412 | 191 | 5,508 | n/a | 21 |
| Win rate | 33.30% | 33.98% | 38.22% | 37.16% | n/a | 33.33% |
| Mean net R | -0.077554 | -0.086246 | +0.010126 | -0.029144 | n/a | -0.180479 |
| PF | 0.8884 | 0.8784 | 1.0163 | 0.9549 | n/a | 0.7196 |
| LB95 | -0.169903 | -0.133317 | -0.197823 | -0.122011 | n/a | -0.617375 |

- E19 trained 45 features on 19 symbols (dev/reuse/holdout + fresh Dec 2026) with a smaller holdout; E20 trains 37 features on 105/104/53 symbols over 2021-12–2026-11 with a much larger 2026-03→2026-11 holdout. So the LL differences are not an apples-to-apples feature/panel comparison: 1h/4h E20 LL is lower (better), but both use the same fee-aware labels, p_star rule and sequential book evaluator, and both reach the same conclusion on the holdout — **no positive book edge**: 1h negative (PF 0.88), 4h near break-even but negative mean net R / negative LB95 (PF 0.95, LB -0.122), 1d negative with only 21 trades.
- The E19 4h holdout was reported INCONCLUSIVE/REJECT (191 trades, positive mean R +0.010 but LB -0.198 and fresh-Dec negative); E20 4h has far more holdout trades (5,508) and lands clearly negative (-0.029 R, PF 0.955, LB -0.122). E20 1d is new (no E19 counterpart) and is both negative and under-powered (21 trades; ECE15 0.0157).
- These baselines are the reference for the TCN/InceptionTime models on the same panels: a DL model must at minimum beat the E20 base-rate LL and produce a positive holdout book LB95 under the same `p_TP >= p_star` rule to be interesting. All E20 numbers here are on the burned 2026 holdout, exploratory only.

## Extended baseline — remaining 9 timeframes (2h, 6h, 8h, 12h, 30m, 15m, 5m, 3m, 1m)

**Date:** 2026-12-29 · **Status:** DONE · **Script:** `/var/cs/scripts/e20_train_gbdt.py` (local copy `src/signal-ml/research_lab/experiments/e20_train_gbdt.py`)
**Runs:** `/var/cs/runs/e20_2h_lgbm`, `e20_6h_lgbm`, `e20_8h_lgbm`, `e20_12h_lgbm`, `e20_30m_lgbm`, `e20_15m_lgbm`, `e20_5m_lgbm`, `e20_3m_lgbm`, `e20_1m_lgbm`
**Logs:** `/var/cs/logs/e20_gbdt_<tf>.log`

Protocol is identical to the 1h/4h/1d runs: same 36 features + `direction` (37), 3-class target SL=0 / timeout=1 / TP=2, equal per-symbol dev weights, LightGBM model-D params with `num_threads=8` (was 3), early stopping patience 50 on reuse multiclass LL (max 600 rounds), same splits/cuts, same `p_TP >= p_star = (1+cost_atr)/3` sequential non-overlap book, day-block bootstrap LB95 (2,000 resamples, seed 20261227), ECE15.

**Subsampling (documented):** the script now accepts `--tf` (comma list / `all`) and `--max-dev-rows` / `--max-reuse-rows` / `--max-holdout-rows` caps. For 30m/15m/5m/3m/1m the splits exceeded the caps, so dev was capped at 3,000,000 rows and reuse/holdout at 2,000,000 rows each (load-time deterministic per-symbol uniform random subset, proportional allocation by resolved row count, rng seeded `[20261227, split_idx, sym_idx]`, original row order preserved). 2h/6h/8h/12h were under the caps and are full-data runs. All reuse/holdout metrics (LL, accuracy, ECE15, book trades, win%, mean net R, PF, LB95) for the five subsampled TFs are computed on those sampled rows: mean R / PF / LL are representative, but trade counts scale with the sampling fraction (~40% of holdout kept at 30m, ~37% at 15m, ~12% at 5m, ~16% at 3m, ~5.4% at 1m), so full-data book trade counts would be larger and LB95 narrower. Symbol panels: 2h 105, 6h 101, 8h 101, 12h 95, 30m 105, 15m 105, 5m 105, 3m 47, 1m 47 (3m/1m only have 47 panel files).

### New timeframes (9)

| TF | Dev rows | Full dev rows | Reuse rows | Holdout rows | Best iter | Fit s | LL reuse | Base LL reuse | LL holdout | Base LL holdout | Acc reuse | Acc holdout | ECE15 reuse | ECE15 holdout | Book trades | Win rate | Mean net R | PF | LB95 | Runtime s | Peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2h | 1,175,214 | 1,175,214 | 468,086 | 665,540 | 96 | 10.8 | 0.754949 | 0.770394 | 0.767330 | 0.782293 | 0.6439 | 0.6451 | 0.018986 | 0.013172 | 19,065 | 36.42% | +0.002388 | 1.0036 | -0.058344 | 13.8 | 1,172 |
| 6h | 333,892 | 333,892 | 128,320 | 208,190 | 113 | 4.8 | 0.984262 | 1.016555 | 0.998172 | 1.020440 | 0.5360 | 0.5259 | 0.011308 | 0.015004 | 1,558 | 40.18% | +0.022632 | 1.0386 | -0.076110 | 6.4 | 664 |
| 8h | 232,232 | 232,232 | 87,292 | 147,270 | 54 | 2.5 | 0.991388 | 1.024318 | 0.992475 | 1.019679 | 0.5047 | 0.4976 | 0.012469 | 0.008415 | 422 | 44.55% | +0.067255 | 1.1296 | -0.089723 | 3.5 | 620 |
| 12h | 132,130 | 132,130 | 49,232 | 82,924 | 58 | 110.0 | 0.926578 | 0.963015 | 0.923824 | 0.948027 | 0.5443 | 0.5374 | 0.007274 | 0.013597 | 125 | 45.60% | +0.126583 | 1.2455 | -0.127659 | 110.9 | 556 |
| 30m | 3,000,000 | 4,995,356 | 2,000,000 | 2,000,000 | 88 | 23.6 | 0.664695 | 0.669322 | 0.663367 | 0.665713 | 0.6631 | 0.6661 | 0.006219 | 0.010538 | 22,619 | 33.74% | -0.073402 | 0.8971 | -0.105312 | 30.0 | 2,770 |
| 15m | 3,000,000 | 10,092,712 | 2,000,000 | 2,000,000 | 2 | 9.9 | 0.652120 | 0.642829 | 0.646045 | 0.641444 | 0.6674 | 0.6683 | 0.009471 | 0.003269 | 942 | 34.50% | -0.000504 | 0.9993 | -0.081542 | 13.7 | 2,778 |
| 5m | 3,000,000 | 30,485,000 | 2,000,000 | 2,000,000 | 2 | 9.9 | 0.642030 | 0.638498 | 0.639871 | 0.638036 | 0.6652 | 0.6650 | 0.005241 | 0.003616 | 2,699 | 34.23% | -0.038314 | 0.9452 | -0.091596 | 16.1 | 2,916 |
| 3m | 3,000,000 | 23,882,792 | 2,000,000 | 2,000,000 | 2 | 9.2 | 0.641298 | 0.639097 | 0.639184 | 0.638497 | 0.6638 | 0.6640 | 0.002097 | 0.002306 | 2,567 | 32.88% | -0.086305 | 0.8799 | -0.144497 | 14.7 | 2,915 |
| 1m | 3,000,000 | 71,749,154 | 2,000,000 | 2,000,000 | 8 | 10.7 | 0.642212 | 0.641860 | 0.642097 | 0.641866 | 0.6590 | 0.6588 | 0.001609 | 0.001657 | 4,715 | 34.57% | -0.067680 | 0.9064 | -0.109353 | 21.2 | 3,215 |

### Combined table — all 12 timeframes

| TF | Dev rows | Reuse rows | Holdout rows | Subsampled | Best iter | LL reuse | Base LL reuse | LL holdout | Base LL holdout | Acc reuse | Acc holdout | ECE15 reuse | ECE15 holdout | Book trades | Win rate | Mean net R | PF | LB95 | Gate pass |
|---|---:|---:|---:|:--:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:--:|
| 1h | 2,447,648 | 978,274 | 1,347,642 | no | 202 | 0.751744 | 0.772140 | 0.755763 | 0.770124 | 0.6449 | 0.6492 | 0.010459 | 0.016221 | 30,412 | 33.98% | -0.086246 | 0.8784 | -0.133317 | no (old run) |
| 2h | 1,175,214 | 468,086 | 665,540 | no | 96 | 0.754949 | 0.770394 | 0.767330 | 0.782293 | 0.6439 | 0.6451 | 0.018986 | 0.013172 | 19,065 | 36.42% | +0.002388 | 1.0036 | -0.058344 | no |
| 4h | 542,744 | 211,734 | 325,252 | no | 69 | 0.918451 | 0.944580 | 0.939454 | 0.959809 | 0.5892 | 0.5800 | 0.017171 | 0.023541 | 5,508 | 37.16% | -0.029144 | 0.9549 | -0.122011 | no (old run) |
| 6h | 333,892 | 128,320 | 208,190 | no | 113 | 0.984262 | 1.016555 | 0.998172 | 1.020440 | 0.5360 | 0.5259 | 0.011308 | 0.015004 | 1,558 | 40.18% | +0.022632 | 1.0386 | -0.076110 | no |
| 8h | 232,232 | 87,292 | 147,270 | no | 54 | 0.991388 | 1.024318 | 0.992475 | 1.019679 | 0.5047 | 0.4976 | 0.012469 | 0.008415 | 422 | 44.55% | +0.067255 | 1.1296 | -0.089723 | no |
| 12h | 132,130 | 49,232 | 82,924 | no | 58 | 0.926578 | 0.963015 | 0.923824 | 0.948027 | 0.5443 | 0.5374 | 0.007274 | 0.013597 | 125 | 45.60% | +0.126583 | 1.2455 | -0.127659 | no |
| 1d | 36,170 | 18,924 | 25,732 | no | 44 | 0.674447 | 0.706649 | 0.681274 | 0.701708 | 0.7371 | 0.7364 | 0.004322 | 0.015727 | 21 | 33.33% | -0.180479 | 0.7196 | -0.617375 | no (old run) |
| 30m | 3,000,000 | 2,000,000 | 2,000,000 | yes | 88 | 0.664695 | 0.669322 | 0.663367 | 0.665713 | 0.6631 | 0.6661 | 0.006219 | 0.010538 | 22,619 | 33.74% | -0.073402 | 0.8971 | -0.105312 | no |
| 15m | 3,000,000 | 2,000,000 | 2,000,000 | yes | 2 | 0.652120 | 0.642829 | 0.646045 | 0.641444 | 0.6674 | 0.6683 | 0.009471 | 0.003269 | 942 | 34.50% | -0.000504 | 0.9993 | -0.081542 | no |
| 5m | 3,000,000 | 2,000,000 | 2,000,000 | yes | 2 | 0.642030 | 0.638498 | 0.639871 | 0.638036 | 0.6652 | 0.6650 | 0.005241 | 0.003616 | 2,699 | 34.23% | -0.038314 | 0.9452 | -0.091596 | no |
| 3m | 3,000,000 | 2,000,000 | 2,000,000 | yes | 2 | 0.641298 | 0.639097 | 0.639184 | 0.638497 | 0.6638 | 0.6640 | 0.002097 | 0.002306 | 2,567 | 32.88% | -0.086305 | 0.8799 | -0.144497 | no |
| 1m | 3,000,000 | 2,000,000 | 2,000,000 | yes | 8 | 0.642212 | 0.641860 | 0.642097 | 0.641866 | 0.6590 | 0.6588 | 0.001609 | 0.001657 | 4,715 | 34.57% | -0.067680 | 0.9064 | -0.109353 | no |

### Gate and findings (new timeframes)

- Gate = holdout LB95 > 0, PF >= 1.10, book trades >= 300, holdout ECE15 < 0.02. **No timeframe passes** (all 12 fail on LB95 <= 0). 8h is the closest: PF 1.1296, 422 trades, ECE15 0.0084, but LB95 -0.0897. 12h has the highest mean net R (+0.1266, PF 1.2455) but only 125 trades (< 300) and LB95 -0.1277. 2h (+0.0024) and 6h (+0.0226) have positive but statistically insignificant holdout expectancy (negative LB95).
- **Positive holdout mean net R:** 2h, 6h, 8h, 12h (2h/6h marginal, 8h/12h stronger but still LB95 < 0). Negative: 1h, 4h, 1d, 30m, 15m, 5m, 3m, 1m.
- **LL vs base rate:** 2h, 6h, 8h, 12h and 30m beat base-rate LL on both reuse and holdout; 15m, 5m, 3m and 1m are slightly worse than base-rate LL on both splits (they early-stop at 2-8 trees and the equal-symbol-weighted model prior differs slightly from the unweighted base-rate entropy). 15m/5m/3m/1m also have near-zero timeout class rates (timeout ~0.03% at 15m), so the 3-class task is effectively binary SL/TP there.
- **Runtime anomaly:** 12h fit took 110.0 s (58 trees) versus 2.5 s for 8h (54 trees, larger dev set); the same params ran 10.8 s at 2h and 23.6 s for 88 trees at 30m. This looks like transient host contention during the 12h run; metrics are unaffected.
- All 9 new runs write `config.json`, `results.json`, `model.txt` and TensorBoard events under `/var/cs/runs/e20_<tf>_lgbm`; results carry `rows_full`, `row_caps`, `subsampled`, `gate` fields in addition to the booked holdout metrics. TensorBoard `/data/runs` lists all 9 new `e20_*_lgbm` dirs.
