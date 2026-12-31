# E16-pilot — Exploratory pre-registered execution-gate screen on the E15 rule

**Date:** 2026-12-27 · **Status:** EXPLORATORY · **Family:** exec-gates-1
**Question:** On top of the frozen E15 model D selection rule (`p_TP >= p_star`, sequential non-overlapping per-symbol book), do 12 pre-registered execution-gate cells improve trade quality on reuse and on the already-burned holdout?

## Pre-registration note (exploratory only)

- **12 cells pre-registered before evaluating holdout:** `a`–`j` are singles; `k` and `l` are the two most promising non-redundant pairwise AND combinations of `a`–`j` chosen on **reuse only** (highest reuse mean net R with at least 300 reuse trades; nested pairs `a&b`, `a&c`, `b&c`, `f&g` excluded because they collapse to a single gate). 41 pairwise combinations were eligible for selection.
- **No confirmatory claim:** the 2026-09..11 holdout was already looked at once in E15 and rejected there, so this second read is burned for confirmation. The reuse block is a prior validation block, not a fresh holdout. **Treat every number below as exploratory.**
- **Base book (unchanged):** frozen `research_lab/artifacts/e15_selected_model.joblib` (LightGBM, 91 trees, 45 features in saved order, no symbol categorical); predict `p_TP` = class +1 probability; entry fires iff `p_TP >= p_star`; at a shared long/short timestamp the higher `p_TP` wins (tie -> long); after entry all rows of that symbol are skipped until the entry timestamp plus `exit_bar` 5m bars has passed (next eligible timestamp strictly after). Each gate cell is an AND filter on the entry row before the same sequential book logic.
- **Gates:** `a` ev_margin_0.01: p_TP - p_star >= 0.01; `b` ev_margin_0.02: p_TP - p_star >= 0.02; `c` ev_margin_0.05: p_TP - p_star >= 0.05; `d` us_session_13_20: 13 <= UTC hour < 20; `e` funding_prox_skip_15m: exclude entry dist < 15m from 00/08/16 UTC; `f` cost_atr_le_0.25: cost_atr <= 0.25; `g` cost_atr_le_0.15: cost_atr <= 0.15; `h` long_only: direction_sign == +1; `i` short_only: direction_sign == -1; `j` vol_regime_atr_rank_ge_0.2: atr_pct_rank_720 >= 0.2. Funding proximity excludes entry timestamps strictly within 15 minutes of 00:00, 08:00, or 16:00 UTC (`dist >= 15m` kept).
- **Metrics:** win rate = share of trades with `r_net > 0`; mean net R = average `r_net`; PF = sum positive `r_net` / |sum negative `r_net`|; 95% LB = 2.5th percentile of 2,000 UTC day-block bootstrap resamples (seed 20261227); retention = cell trades / base book trades in the same block.
- **No model/dataset/feature change and no new training.** The frozen E15 artifact and parquet datasets are read only.

## Base E15 rule — sanity check on both blocks

| Block | Trades | Win rate | Mean net R | PF | 95% day-block LB |
|---|---:|---:|---:|---:|---:|
| reuse | 3,639 | 33.55% | -0.075754 | 0.8927 | -0.123364 |
| holdout | 2,163 | 32.73% | -0.100394 | 0.8590 | -0.156734 |

Matches E15's reported base book (holdout 2,163 trades / -0.100394 mean net R / PF 0.8590; reuse 3,639 / -0.075754 / 0.8927), confirming the frozen model predictions and book logic.

## Reuse block — all 12 pre-registered cells (exploratory)

| Cell | Name | Gate | Trades | Retention | Win rate | Mean net R | PF | 95% LB |
|---|---|---|---:|---:|---:|---:|---:|---:|
| base | base E15 rule | p_TP >= p_star (sequential book) | 3,639 | 1.0000 | 33.55% | -0.075754 | 0.8927 | -0.123364 |
| a | ev_margin_0.01 | p_TP - p_star >= 0.01 | 2,448 | 0.6727 | 33.50% | -0.071301 | 0.8980 | -0.126151 |
| b | ev_margin_0.02 | p_TP - p_star >= 0.02 | 1,728 | 0.4749 | 33.04% | -0.084481 | 0.8793 | -0.148764 |
| c | ev_margin_0.05 | p_TP - p_star >= 0.05 | 652 | 0.1792 | 31.44% | -0.132707 | 0.8127 | -0.230553 |
| d | us_session_13_20 | 13 <= UTC hour < 20 | 1,446 | 0.3974 | 35.68% | -0.024158 | 0.9647 | -0.095035 |
| e | funding_prox_skip_15m | exclude entry dist < 15m from 00/08/16 UTC | 3,543 | 0.9736 | 33.59% | -0.075263 | 0.8933 | -0.125345 |
| f | cost_atr_le_0.25 | cost_atr <= 0.25 | 3,637 | 0.9995 | 33.57% | -0.075064 | 0.8936 | -0.122719 |
| g | cost_atr_le_0.15 | cost_atr <= 0.15 | 3,510 | 0.9646 | 33.87% | -0.062754 | 0.9103 | -0.111235 |
| h | long_only | direction_sign == +1 | 2,330 | 0.6403 | 34.51% | -0.041441 | 0.9397 | -0.103325 |
| i | short_only | direction_sign == -1 | 1,618 | 0.4446 | 31.52% | -0.141007 | 0.8085 | -0.214251 |
| j | vol_regime_atr_rank_ge_0.2 | atr_pct_rank_720 >= 0.2 | 3,315 | 0.9110 | 33.70% | -0.069360 | 0.9012 | -0.118136 |
| k | combo_b_d | (b p_TP - p_star >= 0.02) AND (d 13 <= UTC hour < 20) | 635 | 0.1745 | 36.38% | 0.010866 | 1.0164 | -0.088030 |
| l | combo_d_j | (d 13 <= UTC hour < 20) AND (j atr_pct_rank_720 >= 0.2) | 1,314 | 0.3611 | 36.30% | -0.004986 | 0.9926 | -0.079028 |

## Holdout block — all 12 pre-registered cells (second look, exploratory only)

| Cell | Name | Gate | Trades | Retention | Win rate | Mean net R | PF | 95% LB |
|---|---|---|---:|---:|---:|---:|---:|---:|
| base | base E15 rule | p_TP >= p_star (sequential book) | 2,163 | 1.0000 | 32.73% | -0.100394 | 0.8590 | -0.156734 |
| a | ev_margin_0.01 | p_TP - p_star >= 0.01 | 1,582 | 0.7314 | 32.36% | -0.108610 | 0.8473 | -0.173041 |
| b | ev_margin_0.02 | p_TP - p_star >= 0.02 | 1,179 | 0.5451 | 32.49% | -0.103834 | 0.8533 | -0.172932 |
| c | ev_margin_0.05 | p_TP - p_star >= 0.05 | 516 | 0.2386 | 35.66% | -0.020576 | 0.9692 | -0.126232 |
| d | us_session_13_20 | 13 <= UTC hour < 20 | 857 | 0.3962 | 33.96% | -0.076154 | 0.8917 | -0.164887 |
| e | funding_prox_skip_15m | exclude entry dist < 15m from 00/08/16 UTC | 2,096 | 0.9690 | 32.49% | -0.108020 | 0.8488 | -0.164916 |
| f | cost_atr_le_0.25 | cost_atr <= 0.25 | 2,160 | 0.9986 | 32.73% | -0.100175 | 0.8593 | -0.155903 |
| g | cost_atr_le_0.15 | cost_atr <= 0.15 | 2,108 | 0.9746 | 32.69% | -0.099269 | 0.8603 | -0.156433 |
| h | long_only | direction_sign == +1 | 1,467 | 0.6782 | 33.06% | -0.088673 | 0.8737 | -0.147557 |
| i | short_only | direction_sign == -1 | 846 | 0.3911 | 32.74% | -0.105446 | 0.8538 | -0.202524 |
| j | vol_regime_atr_rank_ge_0.2 | atr_pct_rank_720 >= 0.2 | 2,027 | 0.9371 | 32.66% | -0.100862 | 0.8581 | -0.157351 |
| k | combo_b_d | (b p_TP - p_star >= 0.02) AND (d 13 <= UTC hour < 20) | 428 | 0.1979 | 35.05% | -0.046720 | 0.9316 | -0.166303 |
| l | combo_d_j | (d 13 <= UTC hour < 20) AND (j atr_pct_rank_720 >= 0.2) | 801 | 0.3703 | 33.83% | -0.078699 | 0.8879 | -0.170166 |

## Retention and short read

Retention is shown in the tables as cell trades divided by the base trades in the same block (reuse base 3,639; holdout base 2,163).

- **Combos chosen on reuse only:** `k` = (b p_TP - p_star >= 0.02) AND (d 13 <= UTC hour < 20); `l` = (d 13 <= UTC hour < 20) AND (j atr_pct_rank_720 >= 0.2).
- **Reuse vs base (-0.075754):** 9/12 cells improve mean net R. Improvers: `a` (+0.004453, ret 0.673), `d` (+0.051596, ret 0.397), `e` (+0.000491, ret 0.974), `f` (+0.000690, ret 0.999), `g` (+0.013000, ret 0.965), `h` (+0.034313, ret 0.640), `j` (+0.006394, ret 0.911), `k` (+0.086620, ret 0.174), `l` (+0.070768, ret 0.361). All cells by mean net R Δ vs base: `k` +0.086620, `l` +0.070768, `d` +0.051596, `h` +0.034313, `g` +0.013000, `j` +0.006394, `a` +0.004453, `f` +0.000690, `e` +0.000491, `b` -0.008727, `c` -0.056953, `i` -0.065253.
- **Holdout vs base (-0.100394):** 7/12 cells improve mean net R. Improvers: `c` (+0.079818, ret 0.239), `d` (+0.024239, ret 0.396), `f` (+0.000219, ret 0.999), `g` (+0.001125, ret 0.975), `h` (+0.011721, ret 0.678), `k` (+0.053673, ret 0.198), `l` (+0.021695, ret 0.370). All cells by mean net R Δ vs base: `c` +0.079818, `k` +0.053673, `d` +0.024239, `l` +0.021695, `h` +0.011721, `g` +0.001125, `f` +0.000219, `j` -0.000469, `b` -0.003441, `i` -0.005052, `e` -0.007626, `a` -0.008216.
- **Best reuse cell:** `k` combo_b_d — 635 trades (retention 0.1745), mean net R 0.010866, PF 1.0164, LB -0.088030; its holdout is 428 trades, mean -0.046720, PF 0.9316.
- **Best holdout cell (exploratory):** `c` ev_margin_0.05 — 516 trades (retention 0.2386), mean net R -0.020576, PF 0.9692, LB -0.126232; its reuse is 652 trades, mean -0.132707, PF 0.8127.
- **Read:** margins, session, funding skip, cost caps, side filters and vol regime trade fewer rows; any mean-net-R lift must be weighed against retention loss and day-block LB. The holdout was already used once in E15, so none of these lifts is a confirmation or promotion signal. Cells are capped at 12 and were fixed before the holdout read; `k`/`l` were selected on reuse only.

## Artifacts and method notes

- Script: `research_lab/experiments/e16_gate_screen.py`; cells CSV: `research_lab/experiments/E16_cells.csv`; ledger entries appended for `E16-pilot` in `research_lab/experiments/LEDGER.json` and `LEDGER.jsonl`.
- Frozen model: `research_lab/artifacts/e15_selected_model.joblib` (sha not modified); config feature hash `a8ec4b228987cd4cdf2ae036c0c1b3e2ec9a19c7b588939fb86983e78e3b90f3`; dataset sha256 majors `638dd33384a73f3333e02fd406031be10096107ad5f9400e25253ca6912b950c`, alts `e69626ca2c4355cacf360045a495caa8a430f70c52e26a49ca976a3f0a5be69b`.
- Peak process RSS: 2446 MB; elapsed: 9.2 s.
- Reads/reports only; no model, dataset, or feature files were modified, and no new model was trained.

Verdict: EXPLORATORY
