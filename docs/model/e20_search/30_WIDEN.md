# E20 search lane 30 — wider dataset (widen)

**Date:** 2026-12-29 · **Status:** DONE · **Lane:** widen
**Script:** `src/signal-ml/research_lab/experiments/e20_lane_widen.py` (server `/var/cs/exp/widen/e20_lane_widen.py`; part B helper `/var/cs/exp/widen/e20_lane_widen_b.py`)
**Results:** `/var/cs/exp/widen/results.json` (plus `fetch_report.json`, `fetch_extra_report.json`, `build_report.json`, `universe_next100.json`)
**Runs:** `/var/cs/exp/widen/runs_base` (repro), `runs_ext` (A, 105 symbols), `runs_ext_b` (B, 205 symbols)
**Logs:** `/var/cs/exp/widen/logs/`

## Question

Does a wider dataset improve the E20 1h GBDT signal — measured on the same dev/reuse/holdout cuts and book rule vs the current 1h baseline (LL 0.755763, 30,412 trades, mean R -0.086246, PF 0.8784, LB95 -0.133317)?

Protocol identical to `e20_train_gbdt.py`: 36 panel features + `direction` (37), 3-class SL/timeout/TP, equal per-symbol dev weights, LightGBM model-D params, early stopping on reuse multi-LogLoss (patience 50, max 600), splits dev `<1751328000000`, reuse `1751328000000..1772323200000`, holdout `>=1772323200000`, book `p_TP >= p_star=(1+cost_atr)/3`, sequential non-overlap via `exit_bar`, day-block bootstrap LB95 (2000 resamples, seed 20261227), ECE15. `num_threads=2` per lane constraint.

## Baseline reproduction (VERIFY)

Retrained the current 1h baseline from `panels_orig` with the same script and `num_threads=2`:

| metric | ref doc | repro | delta |
|---|---:|---:|---:|
| LL reuse | 0.751744 | 0.751744 | ~0 |
| LL holdout | 0.755763 | 0.755763 | -2.7e-7 |
| best_iter | 202 | 202 | 0 |
| holdout trades | 30,412 | 30,412 | 0 |
| mean net R | -0.086246 | -0.086246 | -3.6e-7 |
| PF | 0.8784 | 0.8784 | ~0 |
| LB95 | -0.133317 | -0.133317 | +2.3e-8 |
| ECE15 holdout | 0.016221 | 0.016221 | 0 |

Exact match — baseline harness verified; A/B deltas are attributable to the data change only.

## (A) Extend 1h history back for the 105 symbols

- Requested monthly 1h zips for 2019-09..2021-11 (`data.binance.vision/data/futures/um/monthly/klines/<SYM>/1h/...zip`) via proxy `<proxy-host>:10809`.
- Binance USD-M monthly archive has **no 2019 months** (2019-09..2019-12 all HTTP 404; BTCUSDT 1h monthly starts 2020-01). Available extension is therefore **2020-01..2021-11 = 23 months**, not 2019-09.
- 105 symbols × 27 requested months = 2,835 requests: 497 HTTP 200, 2,338 HTTP 404 (symbols listed after 2021-12), 0 other errors.
- **28 of 105 symbols** had pre-2021-12 history; **23 months** added; **+354,691 1h klines rows** (2,475,194 → 2,829,885).
- Earliest merged kline: 2020-01-01T00:00Z (old: 2021-12-01).
- Panels rebuilt with unmodified `/var/cs/scripts/e20_build_panels.py` (`--tfs 1h --force`): +354,691 bars = **+709,382 label rows**, all in dev (dev 2,447,648 → 3,157,030); reuse 978,274 and holdout 1,347,642 unchanged. Extended panel starts 2020-01-30 after the 720-bar warm-up.
- Retrained GBDT, same early-stop, same cuts/book:

| metric | baseline repro | A (105 sym, +2020-01..2021-11) | delta |
|---|---:|---:|---:|
| dev rows | 2,447,648 | 3,157,030 | +709,382 |
| reuse / holdout rows | 978,274 / 1,347,642 | 978,274 / 1,347,642 | 0 |
| best_iter | 202 | 197 | -5 |
| LL reuse | 0.751744 | 0.751962 | +0.000218 (worse) |
| LL holdout | 0.755763 | 0.755257 | **-0.000505 (better)** |
| holdout acc | 0.649185 | 0.649411 | +0.000226 |
| ECE15 holdout | 0.016221 | 0.014418 | -0.001804 |
| holdout trades | 30,412 | 27,880 | -2,532 |
| win rate | 33.98% | 34.04% | +0.06 pp |
| mean net R | -0.086246 | -0.086571 | -0.000324 (worse) |
| PF | 0.8784 | 0.8781 | -0.00025 |
| LB95 | -0.133317 | -0.136013 | -0.002696 (worse) |
| gate pass | no | no | — |

**Verdict A:** more history for the same 105 symbols is a wash: a small holdout LL gain (-0.0005) and better ECE, but no book improvement (mean R/PF/LB95 slightly worse, fewer trades). Not a lever.

## (B) Add the next 100 USDT perps by quoteVolume (1h)

- Selected ranks 101-200 by 24h quoteVolume among TRADING USDT PERPETUAL symbols not in the existing 105 (`universe_next100.json`; first HYPERUSDT, last RVNUSDT).
- Downloaded monthly 1h zips from each symbol's onboard month-1 through 2026-11: 3,209 requests, 3,110 HTTP 200, 99 HTTP 404; **100/100 symbols got data**, **+2,232,925 kline rows**.
- Rebuilt extended panels over 205 symbols: **+2,161,025 bars vs A** (+2,515,716 frames vs original), **9,800,196 rows total** (dev 5,343,492 / reuse 1,853,588 / holdout 2,603,116); same date range 2020-01-30..2026-11-30.
- Retrained GBDT (`runs_ext_b`):

| metric | baseline | A (105) | B (205 sym) | B vs baseline |
|---|---:|---:|---:|---:|
| dev / reuse / holdout rows | 2.45M / 0.98M / 1.35M | 3.16M / 0.98M / 1.35M | 5.34M / 1.85M / 2.60M | +2.90M / +0.88M / +1.26M |
| best_iter | 202 | 197 | 221 | +19 |
| LL reuse | 0.751744 | 0.751962 | 0.749450 | -0.002294 |
| LL holdout | 0.755763 | 0.755257 | **0.751165** | **-0.004598** |
| ECE15 holdout | 0.016221 | 0.014418 | 0.016164 | -0.000057 |
| holdout trades | 30,412 | 27,880 | 67,227 | +36,815 |
| win rate | 33.98% | 34.04% | 34.52% | +0.54 pp |
| mean net R | -0.086246 | -0.086571 | -0.079564 | **+0.006683** |
| PF | 0.8784 | 0.8781 | 0.8879 | +0.0095 |
| LB95 | -0.133317 | -0.136013 | -0.131363 | +0.001953 |
| gate pass | no | no | no (LB95<0, PF<1.10) | — |

**Verdict B:** adding 100 more symbols is the stronger widening direction — holdout LL improves 0.0046, trades more than double, mean R improves +0.0067 R and PF +0.0095 — but the book remains clearly negative (mean R -0.080, PF 0.888, LB95 -0.131, gate fails). Broadening the cross-section helps calibration/selection modestly; it does not create a positive edge on its own.

## Ranking of widening levers (within this lane)

1. **Universe expansion (B, +100 symbols):** best measurable gain (LL -0.0046, mean R +0.0067, PF +0.0095, 2.2× trades) — still gate-negative.
2. **History extension (A, +23 months for 28 symbols):** negligible/negative on the book (mean R -0.0003, LL -0.0005); wash.
3. Not tested here (other lanes): features, parameter tuning, ensembling.

## Recommendation

Widening alone does not unlock the gate. If the next lever stays on data: keep the 205-symbol universe as the base for other levers (features/tuning/ensembling) because it delivers the largest LL and trade-count gain at no book cost, but do not expect a positive book from widening alone. Effort was low (~6 min fetch, ~25 s panel rebuild, ~4 min train) and storage +~500 MB panels. A further universe expansion (ranks 201+) is cheap to test but the B result suggests diminishing edge; prefer feature or ensembling work on the 205-symbol panels.
