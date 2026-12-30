# SYNTHESIS — model improvement programme, merged backlog and experiment set (E14–E18)

**Date:** 2026-12-27 · **Inputs:** 10 lane memos (`docs/research/lanes/`) verified by `scripts/check_research_lanes.py --expect 10`
(exit 0), three synthesis backlogs (`docs/research/synth/S1..S3`), Phase 0 evidence
(`docs/model/scorecard_baseline.md`, `docs/model/bracket_audit.md`, `docs/model/p0_online_learning_fix.md`,
`src/signal-ml/artifacts/models/_pooled_5m.metadata.json` / `.REPORT.md`).
**Gate (unchanged, predeclared):** strict-holdout **net expectancy > 0 with 95 % lower bound > 0**, **PF ≥ 1.10**,
**≥ 300 sequential trades**, **ECE < 0.02**; plus R1–R5 screen items from S3 §2.3 (LL better than base rate and incumbent,
concentration, shifted-label null, DSR/PBO, cost stress). A candidate that misses is logged **REJECT** in `research_lab/experiments/E1x_RESULT.md`.

## 1. What the evidence now says (one screen)

1. **The cost wall is the primary fact, not the model class.** 5m median ATR is 14.8–30.2 bps across the 7 majors; a
   10 bps round trip is **0.33–0.68 ATR** before exit slippage. A 1:1 bracket needs 60–84 % wins just to cover fees,
   1.5:1 needs 53–67 %. The fleet's realised profile (win 0.67R of TP, loss 0.96R of SL, 24 % time exits with
   −0.047 USDT mean) is below break-even **before** fees (≈ 59–61 % required vs 38.7 % achieved).
   → Exit geometry alone cannot rescue a weak entry edge (E0 42/42 cells negative, E7 0/9); and execution alone cannot flip the gross distribution.
2. **The served 5m model is mis-specified for the fleet.** Trained on BTCUSDT only (bundle metadata: `symbols=["BTCUSDT"]`,
   42 features, trained 2026-11-09, 300,307 candles, 1,801,842 label rows) and pushed to 248 perps; its points head
   (Spearman −0.0098, MAE 1.09R) is noise but gates entries at `Score ≥ 0.05` (mean Score 0.041); the scanner prices
   1.5/1.0 ATR while **34/40 bots execute other multiples** (dominant 2.0/2.0: 344 trades, 39.8 % win, −19.20 USDT).
3. **The live baseline moved and is now worse:** scorecard at 2026-12-27 ~17:00 UTC — **377 closed, 37.1 % win,
   −37.48 USDT**, mean win_R 0.674, mean loss_R −2.05 (see §3 decision 2), longs 29.3 % vs shorts 45.2 %.
4. **What can plausibly move the gate** (ranked by S1/S2/S3 synthesis): (a) fee-aware labels + bracket/horizon alignment,
   (b) pooled multi-symbol training (7× sample) with symbol categorical, (c) MTF closed-candle context + compact
   vol-regime block + dropping the 6 exact `momentum_*` duplicates and fixing 1h-tuned bar windows,
   (d) per-bracket EV gate (calibrated multinomial EV) replacing `Score ≥ 0.05` and the noisy points head,
   (e) pre-registered cost-geometry gates (US session 13–20 UTC, funding proximity ±15 min, low-vol off-switch,
   liquidity floor), (f) derivatives features (OI 1h change, funding tails, basis) as gates at 1–24 h — after data build,
   (g) meta-labeling stacked OOF and fractional Kelly only after a positive EV gate exists.
5. **What must not be tried again:** deep sequence models as the next experiment (TCN E6 LL 0.6368 vs HGB 0.5979; TFT OOM ×2),
   calibration as the fix (E13 gate failed; identity holds), class weights / focal loss for probability gates
   (ECE 0.010→0.039), high-range/vol-bucket filters (E5/E7/E10/E12 all negative), row-level purge / random K-fold /
   row bootstrap, accuracy-based claims, materialised 200-bar × 42-channel windows.
6. **Data reality:** local 5m CSVs for 7 majors only (BTC, ETH, BNB, SOL, XRP, ADA, DOGE; 2024-01-01→2026-08-26, ~279k candles each);
   Binance endpoints verified by L03 (funding full history; `/futures/data/*` 30-day retention; premiumIndex/mark/index klines full;
   Vision daily metrics from 2020-09-01 covering 48/51 local symbols). Alts are the traded universe but have no training data yet.

## 2. Merged top-10 backlog (one table, from S1/S2/S3)

| # | Item | Type | Source | Priority |
|---|---|---|---|---|
| 1 | Fee-aware triple-barrier labels with per-symbol cost model; timeout marked to market, never dropped | label | S3 #2 (L01/L08) | **E14–E15** |
| 2 | Bracket + horizon alignment: model-priced = executed (TP, SL, horizon); fail-closed mismatch gate | execution invariant | S2 #1 (L05 H3) | **E14/E16** |
| 3 | Pooled 7-symbol (then + alts) 5m panel; symbol categorical; equal per-symbol weights; leave-one-symbol-out check | data/model | S3 #3–#6 (L08/L01) | **E15** |
| 4 | Feature hygiene: drop 6 `momentum_*` duplicates; reparameterise windows in hours (288/day, 2016/week); add closed-candle 1h MTF (code exists, `mtf_context=false`) + compact vol-regime block | features | S1 #1–#3 (L02) | **E15** |
| 5 | Per-bracket EV gate from calibrated multinomial probabilities; drop the points head if Spearman ≤ 0.02 | model/serving | S3 #4–#5 (L01) | **E15–E16** |
| 6 | Cost-geometry gates: US session 13–20 UTC, funding proximity ±15 min, low-vol off-switch, liquidity floor (DV ≥ 10M, spread ≤ 3 bps, depth, age, OI) | gates | S1 #6/#14–#16 (L04/L10) | **E16** |
| 7 | Fee-in-R entry gate: require round-trip cost ≤ 0.10R (ATR floor ≥ 40 bps at 10 bps) | gate | S2 #3 (L10 H2) | **E16** |
| 8 | Bracket lifecycle repair (re-arm, per-bot cancel via algoId, settlement of venue closes, partial-fill accounting) + venue-held bracket A/B vs local next-bar close | execution | S2 #2/#4 (L10/L05) | E16 (shadow) |
| 9 | Derivatives panel (48 symbols: Vision metrics, funding, mark/premium klines, taker-buy volume) + causal `avail_ts` join ledger; features `oi_chg_1h_z`, `funding_tail`, `basis_z60`, `tbi_z5` | data/features | S1 #7–#14 (L03) | E18 |
| 10 | Meta-labeling stacked OOF + fractional Kelly sizing (only after EV-positive gate) | model | S3 #9/#12 (L01) | E17 |

Dropped up front: linear funding level (E2 failed), aggregate-trade-flow / L2 OFI / liquidation archive (below cost or unavailable),
5m cross-sectional momentum / pairs / lead-lag (net negative after 19.4 bps two-leg cost), HMM/Hurst/learned regime classifiers,
all deep-sequence variants (E20 is one small TCN/GRU challenger only after a tuned GBDT clears economics).

## 3. Decision log — conflicts resolved (so experiments are comparable)

1. **Canonical cost model:** base = fee 10 bps round trip (VIP-0 taker-taker) + slippage 4 bps round trip = **14 bps base**;
   sensitivity at **9.7 bps** (the observed fleet bill) and 8 bps (maker-taker scenario 7 bps + 1). Funding is charged only when a
   hold crosses settlement (added in E18); E14–E15 labels are fee+slippage only and say so in metadata.
2. **The R-quality arithmetic conflict (loss_R −2.05 vs 0.96):** the scorecard's `loss_R` divides by the stored SL distance
   (`abs(SL − entry)/entry`), and for the 2.0/2.0 fleet bots that distance is ATR-based at entry while realised losses include
   slippage and **observed SL distance mismatch** — so −2.05 is a real measurement to investigate, not a typo.
   E14 includes a diagnostic on the dominant 2/2 combo: compare `abs(SL − entry)/entry` vs realised loss magnitude and vs ATR at entry;
   do not size from R multiples until that reconciles.
3. **Horizon:** one primary evaluation bracket **2.0 ATR TP / 1.0 ATR SL, horizon 48 bars** (L05 H1) with the two executed bot
   brackets (1.5/1.0 and 2.0/2.0, horizon 48) as controls; horizons 12/24/72 appear only in the E14 sweep. After E14/E15 the winning
   bracket becomes the canonical one and bots are aligned to it (Phase 4, S2 invariant #1).
4. **Trade-count floor:** 300 **sequential non-overlapping trades** on the strict holdout for a PASS (as gate G3); cells below that are
   INCONCLUSIVE, not passes. Lane-level bars (n ≥ 30/100/200) are screening leads only.
5. **Holdout vintage:** the 2026-01→2026-08 block was already scored in earlier work (E0–E13); it stays a **dev-gate** until fresh
   data is acquired. If lane D fetches 5m data through 2026-12, the sealed holdout becomes **2026-09-01→2026-12-27** (single look,
   burned on use). Every experiment states `holdout_id` and `holdout_looks_used` in its ledger line (S3 §2.4).
6. **Universe:** E14–E15 core = 7 local 5m majors (equal per-symbol weights); extended alt panel only after lane D delivers
   the manifest; the scanner's 462 symbols are out of scope for training until then.
7. **Funding:** not in E14–E15 labels (charge-only, later E18); the "24 h funding tail" idea needs E18 data before any claim.

## 4. Experiment set (specs in `docs/experiments/`)

| ID | One-line question | Depends on | Owner lane in Wave 3 |
|---|---|---|---|
| **E14** | Can re-pricing the served 5m model at wider brackets / longer horizons / maker fees produce any net-positive cell? Also: does a fresh multi-symbol fee-aware baseline beat the served bundle? | existing data + served bundle | D3 (baseline/geometry audit) |
| **E15** | Does a pooled 7-symbol fee-aware GBDT (dropped duplicates, rescaled windows, 1h MTF, vol block, symbol categorical) beat the BTC-only HGB on log-loss and reach a net-positive economic cell? | E14 + D1 labels + D2 panel | runner after builders |
| **E16** | Do the pre-registered execution gates (bracket/horizon alignment, EV gate, fee-in-R, US session, funding proximity) lift net expectancy while keeping ≥ 300 trades? | E15 model output (or served-model probabilities) | runner |
| **E17** | Does a stacked OOF meta-labeling layer add over the calibrated primary (EV_L > 0, PF ≥ 1.10, ECE < 0.02)? | E15/E16 | runner |
| **E18** | Do derivatives features (OI change, funding tails, basis, taker imbalance) add incremental value at 1–24 h with a causal availability map? | lane D data + features | runner |

Each spec has a PASS gate, a kill criterion and a ledger line template. Experiment **status stays `pending`** until its runner writes
`research_lab/experiments/E1x_RESULT.md` with `Verdict: PASS|REJECT|INCONCLUSIVE` and the numbers.

## 5. Phase 0 results (verified by the parent)

- **P0.1 online-learning write fix:** ACLs applied (`u:100:rw` on file, `rwx` on dir + default ACL) on
  `src/signal-ml/artifacts/online/`; container probes print `FILE_WRITABLE` / `DIR_WRITABLE`; PermissionError count stable in
  3-minute window; a freshly closed trade must confirm a new line (follow-up). Report: `docs/model/p0_online_learning_fix.md`.
- **P0.2 live scorecard:** `scripts/model_scorecard.py` (stdlib, `--out`, `--json`) → baseline `docs/model/scorecard_baseline.md`.
- **P0.3 bracket audit:** `docs/model/bracket_audit.md` — 40 bots, 27 distinct (TP,SL,minConf) combos, 34/40 mismatch with the
  scanner 1.5/1.0, dominant 2/2 = 344 trades at 39.8 % win, observed break-even 53.4 % vs 50 % nominal (fees on top).
- **P0.4 served-bundle metadata:** `src/signal-ml/scripts/dump_bundle_metadata.py` → `_pooled_5m.metadata.json` +
  `_pooled_5m.REPORT.md` beside the bundle (sha256 `d0d2ba38…33e95`, keys actually present are only 11 — no model_id/version/split
  metrics in the bundle metadata; recorded as a gap).
