# Model improvement programme — final report (2026-12-27)

**Verdict: NO NET EDGE FOUND at 5-minute OHLCV after costs on fresh vintages.** Four pre-registered
tests ran (E14, E15, E15b, E16-pilot) plus one exploratory derivatives test (E18-lite); none cleared the
gate. **The 40-bot fleet is PAUSED** (all bots `Status = Paused`, no new intents) until a candidate
passes the gate. Nothing was committed: the working tree stays uncommitted by repo convention.

Programme plan: `.omh/plans/2026-12-27T125402658905Z-model-improvement-programme-phased-multi-subagent-plan-to-fix-th-cc08f5.md`
(accepted 13:00:33Z). Diagnosis brief: `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`. Synthesis + specs:
`docs/research/SYNTHESIS.md`, `docs/experiments/E14.md` … `E18.md`. Ledger: `src/signal-ml/research_lab/experiments/LEDGER.json`.

## خلاصهٔ فارسی

- **نتیجه:** مدل ۵ دقیقه‌ای (هم قدیمی و هم بازسازی‌شده) هیچ **لبهٔ خالص پس از هزینه** ندارد. سه آزمون مستقل
  (هولدآوت ۲۰۲۶-۰۹ تا ۱۱، وینتیج تازهٔ دسامبر ۲۰۲۶، و ۱۲ گیت اجرایی) همه منفی بودند.
- **ربات‌ها:** هر ۴۰ ربات از طریق API متوقف (Paused) شدند؛ پوزیشن‌های باز با براکت صرافی باقی می‌مانند.
- **چه چیزهایی درست شد:** باگ یادگیری آنلاین (خطای دسترسی فایل) رفع و در عمل ثابت شد؛ اسکریپت کارنامهٔ زنده
  (`scripts/model_scorecard.py`)؛ ممیزی عدم‌تطابق براکت (۳۴ از ۴۰ ربات)؛ استخراج متادیتای باندل ۵m؛ برچسب‌گذاری
  fee-aware با تست؛ دیتاست ۷٫۹ میلیون ردیفی ۱۹ نماد؛ پایپ‌لاین کامل و قابل‌تکرار.
- **چه چیزی «نه» بود:** نه مدل عمیق‌تر، نه کالیبراسیون، نه گیت‌های سشن/فاندینگ/حجم، نه فیچرهای مشتقه
  (funding/basis/mark-gap) وضعیت را مثبت نکرد.
- **پیشنهاد بعدی:** رفتن به تایم‌فریم بالاتر (۱h/۴h) با برچسب fee-aware، اجرای maker/post-only برای کاهش
  کارمزد، رفع نشتی حسابداری (۱۱ از ۳۴۷ معامله) و اصلاح capture (۰٫۶۷R)، و آزمون استراتژی‌های مقطعی ≥۲۴ ساعته.

## 1. Verdicts

| Experiment | Question (short) | Verdict | Headline numbers |
|---|---|---|---|
| **E14** geometry audit | Can the served BTC-only 5m bundle be re-priced at wider brackets / horizons / maker fees into a net-positive cell? | **FAIL** | Served bundle reproduced (LL 0.6848 / bal-acc 40.89 %). 0/8 pre-registered cells pass; 39 positive exploratory cells all have ≤12 trades; every cell with ≥30 trades negative (best −0.396 R) |
| **E15** pooled fee-aware GBDT | Pooled 19-symbol GBDT (fee-aware labels, dedup features, closed-hour 1h MTF, vol-regime block) vs BTC-only baseline on a fresh holdout | **REJECT** | Selected D (LightGBM 45f, 91 trees): reuse LL 0.6619 vs baseline 0.6705. Holdout 2026-09→11: 2,163 trades, win 32.73 %, **mean net R −0.1004**, PF 0.859, LB −0.157 (ECE 0.0066 pass) |
| **E15b** December fresh vintage | Does the frozen E15 model hold on a brand-new December 2026 vintage? | **REJECT** | Dec dataset 282,720 rows (33.17 % TP, 66.12 % SL, 0.71 % timeout). 886 trades, win 32.28 %, **mean net R −0.114**, PF 0.841, LB −0.217, LL 0.6702, ECE 0.0166 |
| **E16-pilot** gate screen (exploratory, 12 cells) | Do US session, funding proximity, fee-in-R floor, EV margin, side and vol-regime gates lift the rule? | **EXPLORATORY — no gate passes** | All 12 holdout cells negative; best reuse cell (EV margin 0.02 + US session) was +0.0109 R on reuse but −0.0467 R on holdout (n=428); EV margin 0.05 holdout −0.0206 R (n=516) |
| **E18-lite** derivatives features (exploratory) | Do causal funding / premium-basis / mark-gap features add incremental value over the 45 features? | **EXPLORATORY — adds nothing** | reuse2 LL 0.6659 vs 0.6619 baseline (Δ +0.0040); holdout LL 0.6662 vs 0.6625; holdout mean net R −0.191 vs −0.100; PF 0.753 vs 0.860; ECE improves only (0.0030 vs 0.0069) i.e. smoother, not better |
| E17 meta-labeling | Stacked OOF meta model + EV gate | **not run** | Primary p_TP shows no discrimination (decile means 0.294–0.364), so there is nothing to stack; recorded instead of spending compute |

## 2. Why (what the numbers say)

- **Base-rate entropy of the label is ≈0.666** (33.2 % TP-first / 66.3 % SL-first / 0.5 % timeout at 2.0/1.0 ATR,
  h48). E15's log loss is 0.6624 — a margin of ≈0.004 nats; the model is calibrated but has almost no
  discrimination. Its `p_TP` lives in 0.29–0.36; the pre-registered rule buys rows whose own cost
  threshold `p* = (1+cost_atr)/3` is low (high-ATR alts), and there the top decile predicted 0.364 vs
  **realised 0.333**. That gap, times ~2:1 payoff, is the −0.10 R.
- **The fee wall is not the alts' wall.** Majors' 5m ATR is 0.15–0.30 % of price, but the alts the fleet
  actually trades have 5m ATR ≈ 1.3–2.1 % of price (BLESSUSDT, INITUSDT). Round-trip cost is ≈0.05–0.15 R
  for those pairs — they lose on *direction*, not fees. For the majors `p*` is ≈0.55 and unreachable.
- **Gates don't add information.** US-session and funding-proximity filters trim cost slightly on the
  validation block but do not survive the holdout; completeness and honesty beat a grid of gates.
- **Derivatives (funding/basis/mark-gap) do not rescue the 5m barrier task**; the literature's 1–24 h
  horizon is the plausible home for them (untested here because OI/LS/taker archives exist only for the
  7 majors inside the holdout window, which cannot train).
- **Execution findings from live data (Phase 0):** capture ratio 0.673 (wins realise 0.74R of the observed TP
  distance, losses 1.10R of the SL distance); brackets are symmetric around the *signal anchor*, not the
  fill (entry slippage ≈0.12 % → observed SL 1.85 % vs TP 1.60 %); 11/347 closed trades show
  `RealizedPnl` 2.5–7.3× the quantity-consistent reconstruction (accounting leak, to fix before re-measuring);
  the scorecard's earlier mean `loss_R −2.05` was driven by 15 extreme >5R rows (mean −1.06 without them).

## 3. What was built and changed (all uncommitted)

- **Labels:** `src/signal-ml/research_lab/experiments/fee_aware_labels.py` + `tests/ml-engine/test_fee_aware_labels.py`
  (10 tests pass; 279k bars in 0.15 s; adverse-first ties, MTM timeouts, both sides).
- **Datasets:** `research_lab/artifacts/e15_dataset_majors.parquet` (4,261,830 rows) + `e15_dataset_alts.parquet`
  (3,643,798) — 61 cols, 45 features, splits dev/reuse/holdout(2026-09..11); `e15b_dec_dataset.parquet`
  (282,720 rows, Dec-2026); `e18_deriv_block.parquet` (3.22M rows, 9 causal features); manifests in `docs/model/`.
- **Models/evals:** `e15_train.py` (+ `e15_selected_model.joblib`, `e15_selected_config.json`), `e15b_december_vintage.py`,
  `e16_gate_screen.py`, `e18_derivatives_features.py`; results `E14/E15/E15b/E16/E18_RESULT.md`; ledger 19 entries.
- **Data:** 240 monthly 5m CSVs (19 symbols; majors to 2026-11, alts 15–23 months) + 494 daily CSVs Dec 2026 +
  derivatives archive (funding/premium/mark 376/437 symbol-months; daily metrics 7 majors 2026-09..11) on disk (~1.2 GB).
- **Ops:** online-learning ACL fix (`u:100:rw` on `artifacts/online/*`, live-proven: a fresh trade sample was written);
  `scripts/model_scorecard.py` + `docs/model/scorecard_baseline.md`; `src/signal-ml/scripts/dump_bundle_metadata.py`
  → `_pooled_5m.metadata.json` + `_pooled_5m.REPORT.md`; `scripts/check_research_lanes.py`.
- **Research:** 10 lane memos `docs/research/lanes/L01…L10.md`, synthesis `docs/research/synth/S1…S3.md`,
  `docs/research/SYNTHESIS.md`, specs `docs/experiments/E14…E18.md`; plan record + acceptance in `.omh/plans/`.
- **Fleet:** 40/40 bots **Paused** via `POST /api/v1/bot/{id}/pause` (reason recorded on each bot: E14/E15/E15b
  rejected). Open positions keep their venue brackets.

## 4. Open leads (ranked) — none tested yet

1. **Higher timeframe, fee-aware.** Relabel at 1h/4h (or 24h holds) with the same fee-aware labeller; the
   cost/ATR ratio drops 12–48× and derivatives evidence lives at 1–24h. The old 1h pooled report was also
   negative, but it predates the fee-aware labels and 1h MTF/vol blocks.
2. **Maker/post-only entries + venue brackets A/B** (L10 H1–H5): cut fee 10→4 bps; fix capture 0.673 → ≥0.90;
   re-arm/per-bot-cancel lifecycle fixes (S2 invariants).
3. **Accounting leak** (11/347 `RealizedPnl` rows) and the fill-vs-anchor bracket offset: fix, then re-score.
4. **Derivatives at 1–24h with proper training history**: the OI/LS/taker archive must cover dev (2025) too —
   daily metrics for 7 majors are only 103 days (holdout). A Vision daily-metrics backfill is the gate to E18.
5. **Cross-sectional long-side breadth gate** (L09) and a ≥24 h market-neutral sleeve — separate product shape.
6. **Sequential model** (E20, one small TCN/GRU) only after a tuned GBDT clears economics; not before.

## 5. Reproduce / verify

```bash
cd ~/Desktop/project/crypto-signal
src/signal-ml/.venv/bin/python -m pytest tests/ml-engine -q            # 463 collected (453 + 10 new)
python3 scripts/model_scorecard.py                                     # live fleet scorecard (bots paused -> frozen)
src/signal-ml/.venv/bin/python -c "import json;print(len(json.load(open('src/signal-ml/research_lab/experiments/LEDGER.json'))))"  # 19
grep -H '^Verdict:' src/signal-ml/research_lab/experiments/E1*_RESULT.md
ls docs/model docs/experiments docs/research/lanes docs/research/synth
```
Containers untouched: api, db, signal-ml, dashboard healthy. Bots remain Paused until a candidate passes the gate;
resume via `POST /api/v1/bot/{id}/start` after a PASS.


---

## Round 2 (option b, evening 2026-12-27) — higher timeframe + execution fixes

### E19 — pooled 1h and 4h fee-aware LightGBM (19 symbols, 45 features, same rule p_TP >= p_star)

Datasets: `research_lab/artifacts/e19_dataset_1h.parquet` (656,696 rows; dev 331,088 / reuse 219,816 /
holdout 82,992 / fresh_dec 22,800; labels TP 31.2 % / SL 64.5 % / timeout 4.1 %) and
`e19_dataset_4h.parquet` (143,438 rows; 63,076 / 54,142 / 20,748 / 5,472; TP 25–26 % / SL 56–59 % /
timeout 15–19 %). 1h uses horizon 24 bars, 4h horizon 12 bars, TP 2.0 / SL 1.0 ATR, cost 14 bps.
Manifest: `docs/model/e19_datasets_manifest.md`.

| TF | Model | reuse LL | holdout LL / ECE | fresh_dec LL / ECE | book holdout (14 bps) | book fresh_dec (14 bps) | Verdict (fresh_dec) |
|---|---|---:|---|---|---|---|---|
| 1h | LightGBM 91 trees | 0.7666 | 0.7743 / 0.012 | 0.7721 / 0.028 | 898 tr · −0.0776 R · PF 0.888 · LB −0.170 | 406 tr · −0.1418 R · PF 0.801 · LB −0.276 | **REJECT** |
| 4h | LightGBM 52 trees | 0.9411 | 0.9467 / 0.031 | 0.9819 / 0.049 | **191 tr · +0.0101 R · PF 1.016 · LB −0.198** | 99 tr · −0.0789 R · PF 0.872 · LB −0.321 | **INCONCLUSIVE** (99 < 300 trades, negative) |

Cost-tier sensitivity (book on holdout / fresh_dec): 1h at 8 bps −0.047 / −0.144, at 4 bps −0.029 / −0.088;
4h at 8 bps −0.026 / −0.074, at 4 bps −0.011 / −0.057. Take-all baseline fresh_dec: 1h −0.085 R, 4h −0.000045 R.
Read: 4h is the closest to break-even so far (the unconditional candidate is at zero after fees), and its
holdout book was slightly positive, but the fresh December vintage is negative and underpowered (99 trades);
1h is rejected outright. Full detail: `research_lab/experiments/E19_RESULT.md`; ledger `E19-1h`, `E19-4h`.

### Backend fixes shipped in the working tree (uncommitted, backend tests 107/107 green)

- **Accounting leak (E14's 11/347):** `BinanceFuturesTestnetBroker.TryReadCloseAsync` read `/fapi/v1/userTrades`
  per shared `ExchangeConnection`, so `RealizedPnl`/fees summed all co-closing bots on the symbol (SKYAI batch:
  5 bots aggregate −1.48692 = stored, 6.2×). Fix: `VenueCloseReport.ClosedQuantity/ClosingFees` +
  `PositionAccounting.SettleVenueClose()` reconstructs each bot's own PnL and allocates its closing-fee share.
  Doc `docs/model/accounting_leak_fix.md` (backfill SQL proposed, not executed).
- **Capture fix #1** (`docs/model/capture_fix1.md`, from `docs/model/capture_diagnosis.md`): bracket legs now
  use explicit position quantity + `reduceOnly=true` (no `closePosition=true`), position-scoped `clientAlgoIds`,
  partial-placement cleanup, `CancelBracketAsync(symbol, positionId)` cancels only that position's legs,
  surviving sibling leg cancelled after a venue close, and a `ConnectionSymbolGuard` (DB check + symbol-scoped
  advisory lock) blocks a second position on the same (connection, symbol).
- **Capture decomposition (351-trade 2.0/2.0 cohort, −0.404 R/trade):** design(label mix) −0.060, entry
  slippage −0.079 (market fill 15–208 s after signal; long 19.9 bps vs short 7.4 bps), exit slippage −0.075
  (TP fills mean 30 bps short of trigger), fees −0.074 (9.7 bps round trip), time-stop −0.037, booking/cross-close
  leak −0.078. Brackets were already venue-held (TAKE_PROFIT_MARKET + STOP_MARKET, CONTRACT_PRICE).

### Still open after round 2

- E17 meta-labeling not run (primary p_TP has weak discrimination; cheap to try on 4h).
- Capture fix #2 (TP leg as quantity-scoped maker limit at the level, +0.05–0.07 R expected) and #3
  (fee tier / maker exits) not implemented; post-only entry not done; legacy brackets need one-time cleanup.
- `reduceOnly` algo-order behaviour on hedged accounts needs live/testnet re-verification before resuming;
  fleet stays **Paused** (40/40) until a model passes the gate.

### E17-4h — meta-labeling on the 4h primary (exploratory): META-ADDS-NOTHING

OOF primary (dev, chronological 5-fold, 12-bar purge): pooled LL 0.9384, ECE 0.0188. Retraining on
full dev reproduced the saved e19_model_4h exactly. Meta binary LightGBM (y = r_net > 0, 12 features,
early stop on reuse): reuse LL 0.660724 vs base-rate 0.660916 (Δ +0.0002), ECE 0.0092; holdout ECE 0.0100;
fresh_dec LL 0.668573 vs base 0.668496 (worse). Meta probabilities max 0.4418 on every split, so the
pre-registered rule (primary fires AND meta p ≥ 0.50) takes **0 trades** on reuse/holdout/fresh_dec.
Post-hoc thresholds (0.35/0.40/0.45; not pre-registered) flip sign across blocks — nothing consistent.
Verdict: `EXPLORATORY META-ADDS-NOTHING`; ledger `E17-4h` (holdout_looks_used=2). Report: `E17_RESULT.md`.

**Round-2 bottom line:** nothing passed the gate (1h REJECT, 4h INCONCLUSIVE, meta no-add). The fleet
stays Paused. Before any resume the new quantity-scoped bracket code needs a one-bot live smoke test
(verify the venue accepts `reduceOnly` algo orders) plus cleanup of legacy `closePosition` brackets.
