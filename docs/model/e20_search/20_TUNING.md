# E20 GBDT tuning lane — hyperparameters, sample weights, threshold margin (8h / 6h / 4h)

**Date:** 2026-12-29 · **Status:** DONE (8h, 6h, 4h; 1h not run — time)
**Script:** `src/signal-ml/research_lab/experiments/e20_lane_tuning.py` (server copy `/var/cs/exp/tuning/e20_lane_tuning.py`)
**Results JSON:** `/var/cs/exp/tuning/{8h,6h,4h}_results.json` + `/var/cs/exp/tuning/results.json`; run log `/var/cs/exp/tuning/run.log`
**Protocol code:** imports `e20_train_gbdt.py` from `/var/cs/scripts` (same panel loader, splits, row metrics, sequential non-overlap book, day-block bootstrap LB95 seed 20261227, ECE15). `num_threads=2`.

## Selection procedure

- **Split roles:** dev < 2025-07-01 (train), reuse 2025-07-01..2026-03-01 (early stopping **and** all selection), holdout >= 2026-03-01 (reported once per TF for the chosen config, plus the unmodified baseline).
- **Stage 0 — baseline reproduction:** model-D params, equal per-symbol weights, early stop on reuse `multi_logloss` (patience 50, max 1000 rounds). All three TFs reproduce the reference exactly: holdout LL **0.992475** (8h), **0.998172** (6h), **0.939454** (4h); holdout trades 422 / 1558 / 5508.
- **Stage 1 — random search (n=25 configs per TF, seed 20261227):** `num_leaves` 15–127 (log-uniform), `min_data_in_leaf` 50–2000 (log-uniform), `feature_fraction` 0.5–1.0, `bagging_fraction` 0.5–1.0 with `bagging_freq=1`, `lambda_l1`/`lambda_l2` 0 (30%/20% chance) or log-uniform 1e-3–10, `learning_rate` 0.02–0.1 (log-uniform), `max_bin` ∈ {63,127,255,511}. Every config trained with equal-per-symbol weights, early stop on reuse LL. Book at margin 0 computed on reuse for each config.
- **Stage 2 — sample weights (12 fits per TF):** 6 schemes × {best random params, baseline params}: uniform, recency half-life 6m, recency half-life 12m (age vs `reuse_start`), per-symbol × recency 6m/12m, equal-per-symbol × inverse-sqrt class frequency (class-weight variant). Ordinal formulation not tested.
- **Stage 3 — candidate choice (reuse only):** among the 25 + 12 + 1 baseline = **38 candidates**, pick minimum **reuse multi_logloss** subject to a viability floor of reuse book trades >= 200 (fallback 100/1). Rationale: the unconstrained reuse-LL winner on 8h was a uniform-weight model that fires only **4 reuse trades** (dead book); the floor keeps the threshold sweep meaningful. Unconstrained LL winner is kept in the JSON for reference.
- **Stage 4 — threshold margin:** `p_TP >= p_star + m`, m ∈ {0, 0.005, 0.01, 0.02, 0.05}. Reuse book computed for every m; chosen m = max reuse mean net R with reuse trades >= min(300, max_m trades) (6h/4h floor 300; 8h floor 207). Holdout is predicted once for the chosen (params, weights, margin); holdout m=0 of the same model also logged.
- **Counts:** 25 random configs + 12 weight variants + baseline = 38 candidates, plus 5 margin points, per TF.

## Best config per TF vs baseline

| TF | Config | Reuse LL | Reuse ECE15 | Reuse trades (m*) | Reuse meanR | Reuse LB95 | Holdout LL | Holdout ECE15 | Holdout trades | Holdout meanR | Holdout PF | Holdout LB95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8h | baseline | 0.991388 | 0.012469 | 247 (0) | -0.0036 | -0.2494 | 0.992475 | 0.008415 | 422 | +0.0673 | 1.1296 | -0.0897 |
| 8h | **rand_14 (equal-symbol), m=0** | **0.989459** | 0.014728 | 207 | -0.0918 | -0.3429 | **0.990748** | **0.007254** | 350 | **+0.0693** | **1.1364** | -0.0923 |
| 6h | baseline | 0.984262 | 0.011308 | 845 (0) | -0.0151 | -0.2182 | 0.998172 | 0.015004 | 1558 | +0.0226 | 1.0386 | -0.0761 |
| 6h | **rand_12 params + uniform, m=0.01** | **0.980451** | **0.007606** | 353 | +0.2519 | -0.1018 | **0.995063** | **0.010392** | 683 | **+0.0656** | **1.1183** | -0.0880 |
| 4h | baseline | 0.918451 | 0.017171 | 3786 (0) | +0.0347 | -0.1029 | 0.939454 | 0.023541 | 5508 | -0.0291 | 0.9549 | -0.1220 |
| 4h | **rand_11 params + uniform, m=0.05** | **0.912401** | **0.012720** | 366 | +0.3470 | **+0.0234** | **0.935230** | **0.017772** | 494 | **+0.0173** | **1.0274** | -0.1457 |

Base-rate LL (for reference): 8h reuse 1.024318 / holdout 1.019679; 6h 1.016555 / 1.020440; 4h 0.944580 / 0.959809.

Chosen parameters:

| TF | lr | num_leaves | min_data_in_leaf | lambda_l1 | lambda_l2 | feature_fraction | bagging_fraction/freq | max_bin | best_iter | weights | margin |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---:|
| 8h | 0.0381 | 18 | 77 | 0.0 | 0.0822 | 0.992 | 0.922 / 1 | 511 | 81 | equal per-symbol | 0.0 |
| 6h | 0.0587 | 54 | 121 | 0.0 | 0.0 | 0.517 | 0.648 / 1 | 255 | 58 | uniform | 0.01 |
| 4h | 0.0210 | 17 | 86 | 5.2728 | 0.0090 | 0.536 | 0.895 / 1 | 127 | 324 | uniform | 0.05 |

Gate (LB95>0, PF>=1.10, trades>=300, ECE15<0.02): **no TF passes** — 8h fails LB95/PF barely, 6h fails LB95 (PF 1.118, trades 683, ECE 0.0104), 4h fails LB95 and PF.

## Findings by lever

### 1. Hyperparameters (random search, 25/TF)
- Small trees + low LR win on LL: best random configs use 16–54 leaves, LR 0.021–0.059; heavy `lambda_l2` or large `min_data_in_leaf` helps 8h/6h, `lambda_l1` ≥ 1 hurts 2h-scale data but the 4h winner has `lambda_l1=5.27` with only 17 leaves and min-leaf 86.
- Reuse LL spread: 8h 0.9891–0.9936 (base 0.9914); 6h 0.9820–0.9852 (base 0.9843); 4h 0.9153–0.9186 (base 0.9185). Tuning gains on reuse LL: +0.0019 (8h), +0.0038 (6h), +0.0061 (4h).
- Reuse-LL improvement transferred to holdout LL on all three TFs (+0.0017 / +0.0031 / +0.0042), so the search is not purely reuse overfit, but effect sizes are small relative to gate gaps.
- 8h holdout book is essentially unchanged by better LL: 422→350 trades, meanR +0.0673→+0.0693, LB95 -0.0897→-0.0923.
- `max_bin` mattered: 6h/4h winners use 255/127, configs with 63 often underfit; 511 appears in several top-6 but not the winners.

### 2. Sample weights (6 schemes × 2 param sets)
- **Uniform** beat equal-per-symbol on reuse LL for 6h and 4h (6h baseline params: 0.982353 vs 0.984262; 4h: 0.914609 vs 0.918451) and won both TFs after combining with the tuned params. On 8h uniform also had the best unconstrained LL (0.986862) but collapsed the book to 4 reuse trades (118 with baseline params) — rejected by the viability floor.
- **Recency** weights (6m/12m) raised reuse LL vs baseline slightly on 6h/4h and lowered on 8h; they raised reuse book meanR (e.g. 8h baseline recency_hl6 meanR +0.174 with 236 trades; 4h baseline recency_hl12 +0.0656 vs baseline +0.0347) but never beat the chosen LL winner on reuse LL.
- **Per-symbol × recency** hurt consistently (worse LL and worse book meanR on all three TFs).
- **Class-frequency (inverse-sqrt) weighting** was clearly harmful for the book: LL 1.00–1.01 on 8h, 1.00 on 6h, 0.955–0.959 on 4h, and meanR near zero/negative with 2–3× more trades; it over-fires low-p TP events.
- Overall: equal per-symbol is best on 8h; uniform is best on 6h/4h.

### 3. Threshold margin (m per TF)
| TF | m=0 | m=0.005 | m=0.01 | m=0.02 | m=0.05 | chosen (reuse rule) | holdout at chosen |
|---|---:|---:|---:|---:|---:|---:|---:|
| 8h reuse trades / meanR | 207 / -0.092 | 188 / -0.078 | 171 / -0.099 | 146 / -0.086 | 75 / -0.125 | **m=0** | 350 tr, meanR +0.0693, PF 1.136, LB -0.092 |
| 6h reuse trades / meanR | 472 / +0.242 | 402 / +0.245 | 353 / +0.252 | 268 / +0.237 | 114 / +0.344 | **m=0.01** | 683 tr, meanR +0.0656, PF 1.118, LB -0.088 |
| 4h reuse trades / meanR | 3145 / +0.088 | 2673 / +0.113 | 2251 / +0.114 | 1600 / +0.090 | 366 / +0.347 | **m=0.05** | 494 tr, meanR +0.0173, PF 1.027, LB -0.146 |

- Margin helps meanR on reuse for 6h and 4h but cuts trade counts; on 4h m=0.05 is the only reuse cell with positive LB95 (+0.0234).
- Holdout transfer is uneven: for 6h the chosen m=0.01 gives meanR +0.0656 (m=0 gives +0.0808 with 917 trades and LB95 -0.0768); for 4h m=0.05 lifts holdout from -0.0010 to +0.0173 meanR and turns PF from 0.998 to 1.027 while trades drop 4655→494; for 8h m=0 was best on reuse and holdout book is basically flat across small margins.
- Trade counts trade off against LB95: higher margin reduces overlap/noise but shrinks the bootstrap sample, so LB95 stays negative everywhere on holdout.

## Next step (concrete)

1. **Adopt the tuned configs as the new E20 GBDT reference** (uniform weights + small trees for 6h/4h; equal-symbol + deeper `max_bin` for 8h) — expected holdout LL gain +0.002–0.004, PF +0.04–0.07 on 6h/4h, new positive holdout meanR on 4h (+0.017 at m=0.05); effort ~0 (already trained; save `model.txt`/config into the run dirs if promoted).
2. **Do not expect tuning alone to pass the gate.** No TF reaches LB95 > 0; 4h's chosen-margin holdout LB95 (-0.146) is worse than baseline (-0.122) because 494 trades is under-powered. Tuning is a low-effort (+0.002–0.004 LL, ~10 min/TF on 2 threads) lever; the cheaper-looking threshold lever needs trade-count monitoring.
3. **Highest-value next experiment:** combine these tuned GBDT configs into the ensemble lane (GBDT + TCN probability average) and/or widen features — a ~0.003 LL gain from tuning is unlikely to close a ~0.09 LB95 gap on its own. If continuing tuning, run 1h (25 configs ≈ 60–90 min at `num_threads=2`; baseline LL 0.7558, 30k trades) and test ordinal/binary TP formulation.

## Verification
- Baseline reproduced: 8h holdout LL **0.992475**, 6h **0.998172**, 4h **0.939454**; 8h reuse LL 0.991388.
- #configs per TF: 25 random + 12 weight variants + baseline = 38 candidates; 5 margin points.
- Best reuse LL: 8h 0.989459 (rand_14), 6h 0.980451 (rand_12 + uniform), 4h 0.912401 (rand_11 + uniform).
- Chosen holdout numbers as in the table above; gate pass = false for all three.
