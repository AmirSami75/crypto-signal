# E14 — Geometry/cost audit of the served 5m model

**Date:** 2026-12-27 · **Status:** DONE · **Family:** geometry-audit-1
**Question:** can the served BTCUSDT 5m bundle produce any net-positive cell when re-priced at wider brackets, longer horizons and 9.7/14 bps cost — or is the 5m economics wall confirmed?

## Data / split / feature-check banner

| Item | Value |
|---|---|
| Data | `BTCUSDT_5m.csv`, 278,973 candles, 2024-01-01 00:00 → 2026-08-26 15:40 UTC |
| Served bundle | `_pooled_5m.joblib`, sha256 `d0d2ba3845103bf2…`, trained 2026-11-09, symbols [BTCUSDT] |
| Split | dev 2024-01-01 → 2025-12-31; **dev-gate block 2026-01-01 → 2026-08-26** (flagged reused: scored in the prior Aug-2026 5m report and earlier work) |
| Block decision candles | 68,373 (warm-up 168 bars, 72-bar forward window enforced) |
| Features | rebuilt with repo `build_features`; **42/42 columns and order match** the bundle (`log_return_1` … `direction_sign`); model `n_features_in_=42`; hash `3bc7e3280ccd55523c37eb6d4304834e7a815bc3d6a61971fd612a1ec7ea768f` |
| Prediction check | non-degenerate on the block: p(TP-first) unique=409,944, range [0.055122, 0.7978], mean 0.4557 |
| Sanity — block | block-rebuilt sampled rows=410,238; log loss **0.6848**, balanced accuracy **40.89%**, macro F1 41.20% |
| Sanity — strict-holdout subset | rows=334,482 from 2026-02-13 20:10:00; log loss **0.6837**, balanced accuracy **40.90%** vs published 0.6851 / 40.71% — reproduces the bundle; proceeding with sweep |

## Evaluator conventions (inline; D1 `fee_aware_labels.py` not present)

Self-contained conservative barrier evaluator: signal on closed candle t, **entry at next bar open**; barriers at entry ± TP/SL ATR multiples × ATR14(t); scan bars t+1..t+H; **adverse barrier wins if both are touched in the same bar**; timeout exits at close of bar t+H marked to market vs entry; gross R in ATR units (+TP, −SL, timeout mark); round-trip cost in ATR units `cost_atr = (cost_bps/1e4) * entry / ATR(t)`; **net R = gross R − cost_atr**. Both sides are priced; the side with the higher p(TP-first) is taken when it clears the threshold. One position at a time; next decision may occur at the close of the exit bar (entry next bar open). Bootstrap: 95% lower bound from 2,000 day-block resamples of all 238 UTC calendar days in the block (seed 20261227).

## Pre-registered cells (threshold 0.50, cost 14 bps, horizons 48/72)

| TP/SL (ATR) | Horizon | Threshold | Cost bps | Trades | Win rate | Mean net R (ATR) | PF | 95% LB | Timeout | Capture |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.5/1 | 48 | 0.50 | 14.0 | 107 | 21.5% | -2.1525 | 0.090 | -2.8640 | 0.0% | 0.329 |
| 1.5/1 | 72 | 0.50 | 14.0 | 107 | 21.5% | -2.1525 | 0.090 | -2.8640 | 0.0% | 0.329 |
| 2/1 | 48 | 0.50 | 14.0 | 12 | 41.7% | +0.0189 | 1.027 | -0.4037 | 0.0% | 1.437 |
| 2/1 | 72 | 0.50 | 14.0 | 12 | 41.7% | +0.0189 | 1.027 | -0.4037 | 0.0% | 1.437 |
| 2/2 | 48 | 0.50 | 14.0 | 6669 | 42.9% | -1.3575 | 0.239 | -1.5300 | 1.6% | 0.317 |
| 2/2 | 72 | 0.50 | 14.0 | 6517 | 43.4% | -1.3448 | 0.244 | -1.5163 | 0.5% | 0.318 |
| 3/1 | 48 | 0.50 | 14.0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| 3/1 | 72 | 0.50 | 14.0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |

PASS gate per cell: mean net R > 0, PF > 1.0, trades ≥ 30, 95% LB > 0. Pre-registered cells passing: **0 / 8**.

## Exploratory grid (192 cells)

4 brackets × 4 horizons × 2 cost tiers × 6 probability thresholds. Full table written to `research_lab/experiments/E14_cells.csv`.

- Cells with mean net R > 0: **39 / 192** (all small-sample, ≤12 trades); cells with PF > 1.0: **39 / 192**.
- Cells with ≥30 trades: **50**, of which **0** are net-positive; best ≥30-trade cell is 2/2 H=12 th=0.60 cost=9.7: 31 trades, mean net R -0.3962, PF 0.599, 95% LB -1.0128.
- Best pre-registered cell: 2/1 H=72 th=0.50 cost=14.0: trades=12, mean net R=+0.0189, PF=1.027, 95% LB=-0.4037.
- Worst pre-registered cell: 1.5/1 H=48 th=0.50 cost=14.0: trades=107, mean net R=-2.1525, PF=0.090, 95% LB=-2.8640.

### Best 5 exploratory cells

| TP/SL | H | Th | Cost | Trades | Win rate | Mean net R | PF | 95% LB | Timeout | Capture |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2/1 | 48 | 0.55 | 9.7 | 2 | 100.0% | +1.8252 | inf | +1.7407 | 0.0% | n/a |
| 2/1 | 72 | 0.55 | 9.7 | 2 | 100.0% | +1.8252 | inf | +1.7407 | 0.0% | n/a |
| 2/1 | 48 | 0.55 | 14.0 | 2 | 100.0% | +1.7478 | inf | +1.6258 | 0.0% | n/a |
| 2/1 | 72 | 0.55 | 14.0 | 2 | 100.0% | +1.7478 | inf | +1.6258 | 0.0% | n/a |
| 2/1 | 24 | 0.55 | 9.7 | 2 | 100.0% | +1.3993 | inf | +0.8889 | 50.0% | n/a |

### Worst 5 exploratory cells

| TP/SL | H | Th | Cost | Trades | Win rate | Mean net R | PF | 95% LB | Timeout | Capture |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2/1 | 12 | 0.45 | 14.0 | 85 | 21.2% | -2.5145 | 0.089 | -3.8435 | 10.6% | 0.331 |
| 2/1 | 48 | 0.45 | 14.0 | 85 | 18.8% | -2.5039 | 0.106 | -3.8403 | 0.0% | 0.458 |
| 2/1 | 72 | 0.45 | 14.0 | 85 | 18.8% | -2.5039 | 0.106 | -3.8403 | 0.0% | 0.458 |
| 2/1 | 24 | 0.45 | 14.0 | 85 | 20.0% | -2.4951 | 0.105 | -3.8621 | 2.4% | 0.420 |
| 1.5/1 | 72 | 0.45 | 14.0 | 999 | 19.4% | -2.3731 | 0.064 | -2.9864 | 0.0% | 0.266 |

## R-quality diagnostic — dominant 2.0/2.0 fleet combo (live Postgres snapshot)

Query snapshot: 2026-12-27T13:41:36.198535+00:00 · closed `BotPositions` (Status=2) joined to bots with `TakeProfitAtrMultiple=2.0` and `StopLossAtrMultiple=2.0` · N=**347**.

| Metric | All 2.0/2.0 closed | Accounting-consistent only |
|---|---:|---:|
| Trades | 347 | 336 |
| Wins / losses / zero | 138 / 207 / 2 | 135 / 199 / 2 |
| Mean observed SL distance / entry | 1.850% (median 1.442%) | 1.827% |
| Mean observed TP distance / entry | 1.601% (median 1.325%) | 1.594% |
| Midpoint half-distance / midpoint | 1.711% (implied ATR 0.855%) | 1.695% |
| Mean realised loss (USDT) | -0.1811 | -0.1501 |
| Mean realised win (USDT) | +0.1261 | +0.1155 |
| Mean loss / (EntryNotional * observed SL dist) | -1.098R (median -1.047R) | -0.967R (median -1.046R) |
| Mean win / (EntryNotional * observed TP dist) | +0.739R (median +0.781R) | +0.669R (median +0.777R) |
| Capture ratio win_R / abs(loss_R) | 0.673 | 0.691 |

### By CloseReason (all 2.0/2.0 trades)

| CloseReason | N | Mean obs SL % | Loss R mean | Loss R median | Win R mean |
|---|---:|---:|---:|---:|---:|
| TP touched (1) | 120 | 1.831% | -0.501 | -0.571 | +0.834 |
| SL touched (2) | 139 | 1.713% | -1.409 | -1.073 | +0.010 |
| Timeout (3) | 81 | 2.157% | -0.458 | -0.498 | +0.299 |
| Manual (5) | 7 | 1.380% | -1.055 | -1.057 | +0.828 |

### What leaks

- **Stored SL distance matches realised losses to first order.** Across all 347 2.0/2.0 trades the mean realised loss is 1.098× `EntryNotional × observed |SL−entry|/entry` (median 1.047×); accounting-consistent trades are 0.967× (median 1.046×). On SL-touched losses specifically the mean is -1.409R (median -1.073R). Excess over 1.0R is consistent with fees (round trip ~9–10 bps of notional) and stop-market slippage, not a wrong SL price.
- **TP wins under-capture observed TP distance:** mean realised win / (EntryNotional × observed TP distance) = +0.739R (median +0.781R); capture ratio win_R / |loss_R| = 0.673, below break-even before/after fees for a 1:1 bracket.
- **Stored brackets are symmetric around a signal anchor, not around the fill.** `(TP−SL)/2` is exactly symmetric (TP/SL midpoint ratio = 1.000 for every row); mean observed distance from `AverageEntryPrice` is SL 1.850% vs TP 1.601% (median observed TP/SL distance ratio <1), because fill differs from the signal anchor; implied signal ATR = midpoint half-distance / 2 = 0.855%. This is an execution/fill-vs-anchor geometry effect, not a mis-specified stored SL.
- **Accounting leak in 11 / 347 trades (3.2%):** `RealizedPnl` is 2.5–7.3× the quantity-consistent reconstruction `dir*(AverageExitPrice−AverageEntryPrice)*Quantity − FeesPaid` (opened 2026-12-27 11:30:14 → 2026-12-27 13:29:15 UTC; symbols SKYAIUSDT:3, BLESSUSDT:3, BIGTIMEUSDT:2, BEATUSDT:2, IDOLUSDT:1; CloseReasons {2: 8, 1: 3}). Excluding these 11 rows collapses the loss_R mean from 1.098 to 0.967. Across **all** closed bots the scorecard aggregate mean loss_R is -2.067 including 15 extreme (<−5R) rows, and -1.058 excluding them — so the headline −2.05R is a tail/accounting artifact, not the typical stored-SL geometry. Do not size from R multiples until those rows are reconciled.

## Verdict

Pre-registered PASS cells: 0/8. Best pre-registered mean net R = +0.0189 ATR (PF 1.027, 12 trades, 95% LB -0.4037). Best exploratory cell mean net R = +1.8252 ATR over only 2 trades (PF inf, 95% LB +1.7407); every cell with ≥30 trades is net-negative. H1 supported: no pre-registered 5m cell cleared the PASS gate after cost at the served-bundle probability gate; 5m economics closed at this cost.

Verdict: FAIL
