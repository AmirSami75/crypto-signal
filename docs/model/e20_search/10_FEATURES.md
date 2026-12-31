# E20 extra-features probe (feature lane)

**Date:** 2026-12-29 · **Status:** DONE (exploratory holdout) · **Lane:** features
**Script:** `/var/cs/exp/features/e20_lane_features.py` (server copy) · requested repo copy `src/signal-ml/research_lab/experiments/e20_lane_features.py`
**Results JSON:** `/var/cs/exp/features/results.json` · **Logs:** `/var/cs/exp/features/run_8h.log`, `run_6h_4h.log`

## Protocol

- Same rows, splits, labels and model as `e20_train_gbdt.py`: 36 panel features +
  `direction` (37) plus the candidate extra columns; LightGBM multiclass 3-class,
  E19/E15 model-D params (lr 0.05, leaves 31, min_data 20, max_bin 255, seed
  20261227), dev training with equal per-symbol weights, early stopping on reuse
  `multi_logloss` (patience 50, max 600 rounds), splits by `ts` (dev < 2025-07-01,
  reuse → 2026-03-01, holdout ≥ 2026-03-01), book rule
  `p_TP(side) >= (1 + cost_atr)/3`, sequential non-overlap via `exit_bar`, day-block
  bootstrap LB95 (2,000 resamples, seed 20261227), ECE15.
- Only `num_threads` differs from the reference runs (2 vs 8) to respect the shared
  8-core host. Baseline reproduction is exact on all three TFs (below).
- All extra features are computed from the existing klines only, causally
  (bars `<= t`; labels enter at open of `t+1`). The 1d block uses only closed daily
  bars (`open_time <= ts - 1 day`). NaNs from longer warm-ups are left as NaNs
  (LightGBM handles them natively); no rows are dropped.
- **Sets evaluated:** 5 candidate sets per TF (`a`, `b`, `c`, `d`, `combo_all`) ×
  3 TFs (4h, 6h, 8h) = **15 candidate model fits**, plus 3 baseline reproductions
  (18 fits total). One look per candidate set on the holdout; no tuning on holdout.
- **1h was not run:** at `num_threads=2` its 2.45M-row dev fit is ~4–5 min per fit
  (reference 1h fit was 73 s at 8 threads), so 6 fits would take ~30 min versus
  3.5 min for the three TFs done — not cheap enough for this probe.
- The 2026-03 → 2026-11 holdout is the **burned E20 exploratory vintage** (E15–E19);
  all numbers here are exploratory, not confirmatory.

### Feature groups (24 new columns)

| Group | Columns | Construction |
|---|---|---|
| `a_cross_section` | `cs_ret_z`, `cs_ret_rank`, `cs_rel_btc_24`, `cs_breadth_ema20`, `cs_disp_1`, `cs_beta_btc_72` | per bar across the TF's panel universe (101 syms 8h/6h, 104 4h): z-score/percentile rank of 1-bar log return; 24-bar log return minus BTC's; share of symbols above their 20-EMA; cross-sectional std of 1-bar returns; rolling 72-bar beta of symbol returns to BTC returns |
| `b_1d_context` | `d1_ema20_ratio`, `d1_ema50_ratio`, `d1_ema20_50_spread`, `d1_atr_pct`, `d1_bb_pos`, `d1_rsi14` | daily (1d) bar features from klines, mapped to a TF bar only from the last **closed** daily bar (`open_time + 1d <= ts`) |
| `c_long_lookback` | `ret_168`, `ret_720`, `range_pos_168`, `range_pos_720`, `vol_720`, `drawdown_720` | 168/720-bar log returns, close position in the 168/720-bar high-low range, 720-bar return std, drawdown from 720-bar high |
| `d_microstructure` | `micro_signed_vol_24`, `micro_clv_24`, `micro_wick_asym_24`, `micro_vol_z_24`, `micro_gap`, `micro_ret_vol_corr_24` | 24-bar signed-volume share (sign(close-open)·vol), mean close-location-value, mean wick asymmetry, volume vs 72-bar mean, open/prev-close gap, 24-bar return–log-volume corr |
| `combo_all` | all 24 | union of a+b+c+d |

## Results vs baseline (holdout 2026-03 → 2026-11)

Baseline reproductions (all exact, `reproduced=True`): 8h LL 0.9925 / 422 trades /
+0.0673R; 6h LL 0.9982 / 1,558 / +0.0226R; 4h LL 0.9395 / 5,508 / −0.0291R.

### 8h

| Set | Feats | Reuse LL | Holdout LL | ΔLL vs base | ECE15 | Trades | Win% | Mean R | PF | LB95 | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:--:|
| base (37f) | 37 | 0.9914 | 0.9925 | +0.0000 | 0.0084 | 422 | 44.5 | +0.0673 | 1.130 | -0.0897 | no |
| a cross-section | 43 | 0.9893 | 0.9937 | +0.0012 | 0.0113 | 698 | 44.1 | +0.0387 | 1.075 | -0.1425 | no |
| b 1d-context | 43 | 0.9917 | 0.9937 | +0.0013 | 0.0117 | 506 | 44.7 | +0.0408 | 1.078 | -0.1032 | no |
| c long-lookback | 43 | 0.9901 | 0.9942 | +0.0017 | 0.0127 | 721 | 49.5 | +0.1710 | 1.373 | -0.0335 | no |
| d microstructure | 43 | 0.9910 | 0.9930 | +0.0006 | 0.0097 | 464 | 47.0 | +0.1331 | 1.269 | +0.0007 | PASS |
| combo a+b+c+d | 61 | 0.9897 | 0.9941 | +0.0017 | 0.0115 | 606 | 49.8 | +0.2201 | 1.478 | -0.0426 | no |

### 6h

| Set | Feats | Reuse LL | Holdout LL | ΔLL vs base | ECE15 | Trades | Win% | Mean R | PF | LB95 | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:--:|
| base (37f) | 37 | 0.9843 | 0.9982 | +0.0000 | 0.0150 | 1558 | 40.2 | +0.0226 | 1.039 | -0.0761 | no |
| a cross-section | 43 | 0.9852 | 0.9975 | -0.0006 | 0.0108 | 916 | 35.3 | -0.1280 | 0.792 | -0.2748 | no |
| b 1d-context | 43 | 0.9849 | 0.9973 | -0.0008 | 0.0117 | 898 | 38.3 | -0.0159 | 0.974 | -0.1447 | no |
| c long-lookback | 43 | 0.9845 | 0.9982 | -0.0000 | 0.0151 | 1159 | 41.3 | +0.0242 | 1.043 | -0.1277 | no |
| d microstructure | 43 | 0.9851 | 0.9974 | -0.0008 | 0.0129 | 1208 | 38.5 | -0.0248 | 0.958 | -0.1430 | no |
| combo a+b+c+d | 61 | 0.9838 | 0.9977 | -0.0005 | 0.0135 | 825 | 35.9 | -0.1053 | 0.829 | -0.2749 | no |

### 4h

| Set | Feats | Reuse LL | Holdout LL | ΔLL vs base | ECE15 | Trades | Win% | Mean R | PF | LB95 | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:--:|
| base (37f) | 37 | 0.9185 | 0.9395 | +0.0000 | 0.0235 | 5508 | 37.2 | -0.0291 | 0.955 | -0.1220 | no |
| a cross-section | 43 | 0.9170 | 0.9353 | -0.0041 | 0.0167 | 4897 | 37.3 | +0.0037 | 1.006 | -0.0970 | no |
| b 1d-context | 43 | 0.9178 | 0.9388 | -0.0006 | 0.0237 | 5463 | 36.9 | -0.0335 | 0.948 | -0.1260 | no |
| c long-lookback | 43 | 0.9170 | 0.9395 | +0.0001 | 0.0248 | 5820 | 37.5 | -0.0206 | 0.968 | -0.1072 | no |
| d microstructure | 43 | 0.9183 | 0.9377 | -0.0018 | 0.0227 | 6037 | 37.3 | -0.0125 | 0.981 | -0.1060 | no |
| combo a+b+c+d | 61 | 0.9153 | 0.9356 | -0.0038 | 0.0199 | 5866 | 38.0 | +0.0128 | 1.020 | -0.0766 | no |

Runtime: 8h 57.1s, 6h 82.9s, 4h 120.7s total per-TF wall clock (base-panel load,
extras build ~2–3 s per TF, all 6 fits, holdout book). Total 3.5 min for the three
TFs on 2 threads. Peak RSS < 1.1 GB.

## Ranked feature-group findings

1. **d_microstructure (best single change on 8h)** — the only 8h set to clear all
   four gate checks: LB95 **+0.0007** (base −0.0897), PF **1.269**, 464 trades,
   ECE 0.0097; holdout mean R rises +0.0673 → **+0.1331** (Δ +0.0659R). It also
   improves 4h mean R (−0.0291 → −0.0125R), 4h LL (−0.0018) and 6h LL (−0.0008).
   Costs: 6h mean R flips to −0.0248R (Δ −0.0474R), and 8h LL is slightly worse
   than base (+0.0006). The LB95 margin is tiny and the holdout is burned.
2. **c_long_lookback (most consistent mean-R improvement)** — improves holdout
   mean R at all three TFs: 8h +0.1042R (to +0.1710, PF 1.373, LB −0.0335),
   4h +0.0086R, 6h +0.0015R. No gate pass and 8h LL is slightly worse (+0.0017).
3. **combo_all** — highest 8h mean R (+0.2201R) and PF 1.478, but LB95 −0.0426
   and 6h −0.1053R/PF 0.829 (the a/b drag dominates there). No gate pass.
4. **a_cross_section** — best LL/ECE improvement at 4h (LL 0.9395 → 0.9353,
   ECE 0.0235 → 0.0167) and 4h mean R turns positive (+0.0037R), but 8h mean R
   falls to +0.0387R (vs base +0.0673) and 6h collapses (−0.1280R, PF 0.792).
5. **b_1d_context (weakest)** — never improves holdout mean R vs base on any TF
   (8h +0.0408 vs +0.0673; 6h −0.0159; 4h −0.0335); only tiny LL gains at 4h/6h.

## Recommendation (feature lever)

- **What to change:** add the 6 `d_microstructure` columns to the E20 panels for
  4h/6h/8h (same causal construction, aligned by `(symbol, ts)`), then re-run the
  same LightGBM protocol on a **fresh unburned vintage** before any promotion.
  Treat `c_long_lookback` as the second candidate if 8h stays the target; do not
  spend a run on `b_1d_context`.
- **Expected gain (exploratory, from the 2026-03→11 holdout):** at 8h mean R
  +0.0673 → +0.1331R (Δ +0.0659R), PF 1.130 → 1.269, LB95 −0.0897 → +0.0007
  (marginal gate pass), 464 trades, ECE 0.0097; at 4h mean R −0.0291 → −0.0125R
  (Δ +0.0166R), PF 0.955 → 0.981. Expected gain is **not** confirmed: 15 candidate
  sets were evaluated on the same burned holdout and the positive LB95 is only
  +0.0007, so a fresh vintage is required.
- **Effort:** low — 6 extra columns computable from existing OHLCV klines (~2.5 s
  per TF); the 18 fits above took 3.5 min at 2 threads. Panel/join integration plus
  tests: ~0.5–1 h.

## Verification notes

- Baseline reproduced exactly on 8h (LL 0.992475, 422 trades, +0.067255R), 6h
  (0.998172, 1,558, +0.022632R) and 4h (0.939454, 5,508, −0.029144R); all deltas
  0.0 (0.8h/6h/4h `reproduced: true` in `results.json`).
- Feature alignment: every split row's `(symbol, ts)` was checked to exist in the
  panel ts grid and every panel ts to exist in the source resampled frame; the
  script raises on any mismatch.
- Number of candidate sets evaluated: **15** (5 sets × 3 TFs), one look each.
- `results.json` carries per-TF, per-candidate `reuse`, `holdout`, `book`, `gate`,
  feature names, best iteration and fit time.
