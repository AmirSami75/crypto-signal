# E20 search — synthesis and decision

**Date:** 2026-12-29 · **Status:** DONE · **Scope:** read-only synthesis of lanes
`features`, `tuning`, `widen`, `ensemble`; all numbers are holdout (2026-03 → 2026-11)
on the **burned E15–E19 vintage** and are exploratory, not confirmatory.
**Sources:** `10_FEATURES.md`, `20_TUNING.md`, `30_WIDEN.md`, `40_ENSEMBLE.md`,
`docs/model/e20_gbdt_baseline.md`.

## 1. Answer — lever ranking by expected value

**Rank: (1) extra features (specifically `d_microstructure`), (2) ensembling
(`logit_mean` GBDT+TCN), (3) wider dataset (205-symbol universe), (4) parameter
tuning.** No single lever passes the full gate (LB95 > 0, PF ≥ 1.10, trades ≥ 300,
ECE15 < 0.02), and none is confirmatory on the burned holdout, so the ranking is by
measured holdout uplift against the E20 reference on the same protocol. Features
lead because `d_microstructure` on 8h is the only candidate in the entire search to
clear all four gate checks — holdout meanR +0.1331 (vs +0.0673 baseline, Δ +0.0659),
PF 1.269 (vs 1.130), LB95 +0.0007 (vs −0.0897), 464 trades, ECE 0.0097 — for
low effort (~0.5–1 h), though the LB95 margin is hair-thin and 6h regresses
(−0.0248R vs +0.0226). Ensembling is second: `logit_mean` lifts 8h from +0.0725
(best single TCN) to +0.1166R (PF 1.211) and 6h from +0.0238 to +0.0728R, is
stable across 8h/6h and works at 4h, and needs no retraining (~half day wrapper);
it is the most consistent lever but its best LB95 is still −0.0373. Widening the
universe to 205 symbols is third: it improves 1h holdout LL by 0.0046, meanR by
+0.0067 and PF by +0.0095 with 2.2× trades (67,227), but 1h stays deeply negative
(meanR −0.0796, PF 0.888, LB95 −0.131) — it is a base-data upgrade, not an edge.
Tuning is last: +0.002–0.004 holdout LL, book essentially flat on 8h (meanR
+0.0673 → +0.0693, LB95 −0.0897 → −0.0923), no gate pass; adopt the configs as
reference but do not count it as a gate lever. The realistic path is a **combined
test of `d_microstructure` features + `logit_mean` ensemble on 8h/6h over the
205-symbol panels, evaluated once on a fresh unburned vintage**.

## 2. Best result per lever vs E20 reference (holdout)

Reference = E20 GBDT baseline, model-D params (`docs/model/e20_gbdt_baseline.md`,
also reproduced exactly in all four lanes).

| Lever | Best candidate (TF) | Holdout meanR | PF | LB95 | LL / ECE15 | Trades | Gate | Source |
|---|---|---:|---:|---:|---:|---:|:--:|---|
| **Baseline** | GBDT 8h (reference) | +0.0673 | 1.130 | −0.0897 | 0.9925 / 0.0084 | 422 | no | `10_FEATURES.md`, `e20_gbdt_baseline.md` |
| **Features** | `d_microstructure` 8h | **+0.1331** | **1.269** | **+0.0007** | 0.9930 / 0.0097 | 464 | **PASS** | `10_FEATURES.md` (8h table) |
| Features (alt) | `combo_all` 8h | +0.2201 | 1.478 | −0.0426 | 0.9941 / 0.0115 | 606 | no | `10_FEATURES.md` |
| Features (4h best) | `combo_all` 4h | +0.0128 | 1.020 | −0.0766 | 0.9356 / 0.0199 | 5,866 | no | `10_FEATURES.md` |
| **Ensemble** | `stacker` 8h (exploratory) | **+0.1451** | **1.256** | −0.0339 | n/r / 0.0097 | 330 | no | `40_ENSEMBLE.md` (8h table) |
| Ensemble (recommended) | `logit_mean` 8h (GBDT+TCN) | +0.1166 | 1.211 | −0.0373 | n/r / 0.0139 | 283 | no | `40_ENSEMBLE.md` |
| Ensemble (6h) | `mean` 6h | +0.0912 | 1.156 | −0.0445 | n/r / 0.0166 | 1,391 | no | `40_ENSEMBLE.md` |
| Ensemble (4h) | `rank_mean` 4h | +0.0376 | 1.060 | −0.0661 | n/r / 0.0190 | 4,875 | no | `40_ENSEMBLE.md` |
| **Widen** | B: 205 symbols, 1h | −0.0796 | 0.8879 | −0.1314 | 0.7512 / 0.0162 | 67,227 | no | `30_WIDEN.md` |
| Widen (A) | A: 105 sym +23 mo, 1h | −0.0866 | 0.8781 | −0.1360 | 0.7553 / 0.0144 | 27,880 | no | `30_WIDEN.md` |
| **Tuning** | rand_14, 8h | +0.0693 | 1.1364 | −0.0923 | 0.9907 / 0.0073 | 350 | no | `20_TUNING.md` |
| Tuning (6h) | rand_12+uniform, 6h | +0.0656 | 1.1183 | −0.0880 | 0.9951 / 0.0104 | 683 | no | `20_TUNING.md` |
| Tuning (4h) | rand_11+uniform, 4h | +0.0173 | 1.0274 | −0.1457 | 0.9352 / 0.0178 | 494 | no | `20_TUNING.md` |

- Baseline reference across TFs: 8h +0.0673R / 1.130 / −0.0897 / 422 tr; 6h +0.0226R
  / 1.0386 / −0.0761 / 1,558 tr; 4h −0.0291R / 0.9549 / −0.1220 / 5,508 tr; 1h
  −0.0862R / 0.8784 / −0.1334 / 30,412 tr (`e20_gbdt_baseline.md`).
- "n/r" = LL not reported in the lane doc; `40_ENSEMBLE.md` reports ECE15 and
  LB95 but not holdout LL per fusion rule.
- Features `d_microstructure` deltas: 8h +0.0659R (meanR), PF +0.139, LB95 +0.0904,
  +42 trades; 4h meanR −0.0291 → −0.0125 (+0.0166R), PF 0.955 → 0.981; 6h meanR
  +0.0226 → −0.0248 (Δ −0.0474R) (`10_FEATURES.md`).
- Widen B vs baseline (1h): LL −0.0046, meanR +0.0067, PF +0.0095, LB95 +0.0020,
  trades +36,815, ECE −0.000057 (`30_WIDEN.md`).
- Tuning holds 8h at reuse-LL gain +0.0019, 6h +0.0038, 4h +0.0061; holdout LL
  gain +0.0017 / +0.0031 / +0.0042 (`20_TUNING.md`).
- Ensemble: all rules on common universe (`idx >= 63`); single GBDT 8h becomes 392
  tr / +0.0630R / PF 1.121 there (vs 422 / +0.0673 native) (`40_ENSEMBLE.md`).

## 3. Consistency notes

**Same protocol in all four lanes:** splits `dev < 1751328000000`,
`reuse [1751328000000, 1772323200000)`, `holdout >= 1772323200000`; fee-aware triple
barrier labels (TP2/SL1 ATR, 14 bps); book rule `p_TP >= p_star = (1+cost_atr)/3`,
higher side wins, tie → long, sequential non-overlap via `exit_bar`, day-block
bootstrap LB95 (2,000 resamples, seed 20261227), ECE15. Baseline was reproduced
exactly in every lane: 8h LL 0.992475 / 422 tr / +0.067255R; 6h 0.998172 / 1,558 /
+0.022632R; 4h 0.939454 / 5,508 / −0.029144R (`10_FEATURES.md`, `20_TUNING.md`);
1h 0.755763 / 30,412 / −0.086246R (`30_WIDEN.md`); ensemble re-scored singles match
reference trade counts exactly and |ΔmeanR| < 5e-5 (`40_ENSEMBLE.md`).

**Deviations to carry into interpretation:**
- **Features** ran only 8h/6h/4h (1h skipped for time at 2 threads) and evaluated
  **15 candidate sets** (5 sets × 3 TFs) plus 3 baseline fits = 18 fits, one holdout
  look each, on the burned vintage. Multiple-look risk is high; the d 8h LB95
  +0.0007 is one candidate among 15 and is exploratory only. Features are aligned
  to the native panel (all bars), not the DL common universe.
- **Tuning** searched **38 candidates per TF** (25 random + 12 weight + baseline)
  plus 5 threshold margins, but selection used **reuse only** (min reuse LL subject
  to reuse trades ≥ 200, then reuse book meanR with trade floor); holdout was
  predicted once per TF for the chosen config. Multiple-look risk on holdout is
  therefore low, but reuse selection over 38 configs is not independent of reuse.
- **Widen** tested only 1h, two candidates (A: 105 sym +23 mo; B: 205 sym) plus
  baseline repro, on rebuilt `panels_ext/1h`. Lowest multiple-look risk; no 8h/6h/4h
  widening was run, so its gain is not directly comparable across the target TFs.
- **Ensemble** re-scored saved runs on the **common universe `idx >= 63`** (drops
  early holdout bars of newly listed symbols), so GBDT singles differ slightly from
  native books (8h 392/422 tr). It tested 6 fusion rules × 3–4 TFs on the same
  burned holdout — high multiple-look risk; stacker is fitted on reuse and swings
  (best 8h, collapses 6h). 1h Inception not re-scored.
- **Cross-lane:** features, tuning and ensemble all report on the same burned
  2026-03→11 holdout; widen only ran 1h. No lane tested a combination.

## 4. Ordered next-step plan (with effort and expected gain)

1. **Integrate `d_microstructure` (6 columns) into the 4h/6h/8h panels and retrain**
   using the tuned GBDT configs on the **205-symbol extended panels** (from widen B),
   then score the 8h/6h/4h books.
   - Expected gain (exploratory, 8h): meanR +0.0673 → +0.1331R (Δ +0.0659R),
     PF 1.130 → 1.269, LB95 −0.0897 → +0.0007, 464 trades, ECE 0.0097; 4h meanR
     +0.0166R; 6h is a known regression risk (−0.0474R).
   - Effort: low — ~0.5–1 h integration + ~3.5 min compute at 2 threads for 18 fits.
2. **Add `logit_mean` (GBDT+TCN) scoring wrapper for 8h/6h** over the same panels/features.
   - Expected gain: 8h +0.044R over best single (0.0725 → 0.1166R, PF 1.12 → 1.21,
     LB95 −0.0897 → −0.0373); 6h +0.05R (0.0238 → 0.0728R), trades ~0.6–0.9× single,
     ECE ≤ 0.017.
   - Effort: low (~half a day wrapper, no retraining; `/var/cs/exp/ensemble/e20_lane_ensemble.py`).
3. **Adopt the 205-symbol 1h panels as the base dataset** for any further 1h work
   (and as the cross-section base for future feature/ensemble runs).
   - Expected gain: 1h LL −0.0046, meanR +0.0067, PF +0.0095, trades 30,412 → 67,227
     (still gate-negative: PF 0.888, LB95 −0.131).
   - Effort: low — fetch ~6 min, panel rebuild ~25 s, train ~4 min; ~+500 MB.
4. **Promote the tuned GBDT configs as the new E20 reference** (8h rand_14 equal-symbol;
   6h rand_12 + uniform, m=0.01; 4h rand_11 + uniform, m=0.05).
   - Expected gain: holdout LL +0.0017 / +0.0031 / +0.0042; 6h meanR +0.0226 → +0.0656,
     PF 1.039 → 1.118; 4h meanR −0.0291 → +0.0173 but LB95 −0.146 (494 trades).
   - Effort: ~0 (already trained; save `model.txt`/config into run dirs).
5. **Confirm everything on a fresh unburned vintage** (required before any promotion).

**What NOT to do:**
- **Do not deploy or promote on the 2026-03→11 holdout** — burned vintage, 15 feature
  looks, 6×4 ensemble rule looks, and `d_microstructure` LB95 is only +0.0007.
- **Do not use intersection fusion** (hurts every TF: 8h 49 tr −0.1955R, 4h 2,212 tr
  −0.0164R, 1h −0.0801R) or **`rank_mean` at 8h** (28 tr −0.4313R).
- **Do not deploy the 8h stacker yet** — +0.1451R at 8h but collapses to +0.0038R at
  6h; needs regularisation/shrinkage toward mean first (medium effort, 1–2 days).
- **Do not add `b_1d_context`** (never improves meanR on any TF; weakest group) or
  **class-frequency inverse-sqrt weights** (LL 1.00–1.01, meanR near zero/negative).
- **Do not expect tuning or widening alone to pass the gate**; do not spend a run on
  further 1h history extension A (wash: meanR −0.000324, LL −0.0005).
- **Do not expand the universe to ranks 201+ expecting edge** — B already shows
  modest gains and still negative book; prefer feature/ensemble work on 205 symbols.

## 5. Unresolved gaps

- **No fresh unburned vintage**: every lever's holdout number is exploratory on the
  burned 2026-03→11 holdout; nothing can be promoted without a new split.
- **Features**: 1h not run; `d_microstructure` + `c_long_lookback` combined was not
  tested (combo_all includes the harmful a/b groups); 6h regression unexplained.
- **Tuning**: 1h not tuned (~60–90 min at 2 threads); ordinal/binary target not
  tested; 4h chosen-margin LB95 (−0.1457) is worse than baseline (−0.1220) due to
  494 trades — under-powered.
- **Widen**: only 1h panel; 8h/6h/4h widening and combined widen+features/ensemble
  runs not done; model-D params only.
- **Ensemble**: 1h Inception not re-scored; fusion rules not re-tested with tuned
  GBDT configs or widened universe; stacker reuse-transfer instability at 6h.
- **Cross-lane**: no joint test of features + ensemble + widen; universe mismatch
  (features/tuning native all-bars vs ensemble common `idx>=63`); multiple-look
  risk across lanes on one holdout; LB95 remains < 0 for every lever except the
  marginal +0.0007 feature pass.
- **Process**: lane scripts could not be written to
  `src/signal-ml/research_lab/experiments/` due to the OMH scope-guard path
  double-prefix; copies exist on the server `/var/cs/exp/` and nested repo dir,
  not in the intended repo location.

## Verification (cross-checked against lane docs)

| Number | Value | Source |
|---|---|---|
| E20 8h baseline | meanR +0.0673, PF 1.130, LB95 −0.0897, 422 tr, LL 0.992475 | `10_FEATURES.md` 8h table; `e20_gbdt_baseline.md` |
| d_microstructure 8h | meanR +0.1331, PF 1.269, LB95 +0.0007, 464 tr, ECE 0.0097 | `10_FEATURES.md` 8h table (line 55) |
| Tuning 6h winner | meanR +0.0656, PF 1.1183, LB95 −0.0880, 683 tr, LL 0.995063 | `20_TUNING.md` table |
| Widen B 1h | LL 0.751165, meanR −0.079564, PF 0.8879, LB95 −0.131363, 67,227 tr | `30_WIDEN.md` table |
| Ensemble 8h stacker | meanR +0.1451, PF 1.256, LB95 −0.0339, 330 tr, ECE 0.0097 | `40_ENSEMBLE.md` 8h table |
| Ensemble 8h logit_mean | meanR +0.1166, PF 1.211, LB95 −0.0373, 283 tr | `40_ENSEMBLE.md` 8h table |
| Ensemble 6h mean | meanR +0.0912, PF 1.156, LB95 −0.0445, 1,391 tr | `40_ENSEMBLE.md` 6h table |
