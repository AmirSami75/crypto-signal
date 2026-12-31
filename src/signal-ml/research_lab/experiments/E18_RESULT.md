# E18-lite — Funding / premium-basis / mark-gap features + incremental LightGBM

**Date:** 2026-12-27 · **Status:** EXPLORATORY · **Family:** deriv-features-1
**Question:** Do causal funding, premium-basis and mark-gap features from the 2026-12 derivatives archives add incremental value to the E15 45-feature 5m model on log loss / ECE and on the fee-aware sequential book?

## Coverage banner

| Item | Value |
|---|---|
| Derivative block | `research_lab/artifacts/e18_deriv_block.parquet`, sha256 `b1679af62901412402f8fe71e8f4143c6f581e092f0b79bbd1577bb191c2eacf` |
| Derivative sources | Binance USD-M fundingRate (settled), premiumIndexKlines 5m, markPriceKlines 5m; 19 symbols; 2025-01..2026-11; 376/437 symbol-months (61 genuine 404s for pre-listing alt months) |
| Feature block columns | `symbol`, `timestamp`, 9 features: 5 funding + 2 premium-derived + 2 mark-derived |
| E15 dataset | `e15_dataset_majors.parquet` sha256 `638dd33384a73f3333e02fd406031be10096107ad5f9400e25253ca6912b950c`; `e15_dataset_alts.parquet` sha256 `e69626ca2c4355cacf360045a495caa8a430f70c52e26a49ca976a3f0a5be69b` |
| dev2 rows | total **2,808,022** · matched block **2,808,022** · all 9 derivative features finite **1,007,660** (row retention 35.89%) |
| reuse2 rows | total **2,637,880** · matched block **2,637,880** · all 9 derivative features finite **2,458,020** (row retention 93.18%) |
| holdout rows | total **994,080** · matched block **994,080** · all 9 derivative features finite **941,832** (row retention 94.74%) |
| Split scheme | dev2 2025-01-01..2025-12-31 (fit, 1,007,660 derivative-complete rows) · reuse2 2026-01-01..2026-08-31 (early stopping/validation) · holdout 2026-09-01..2026-11-30 (exploratory third read) |
| Model | LightGBM, same params as E15 D, 54 features (45 E15 + 9 derivatives), early stopping on reuse2 log loss, equal per-symbol weights, plain 3-class multiclass objective; selected iteration 16 (fit 6.0s) |
| Causality | all joins backward as-of; asserted max(availability) <= decision time over every available row (see manifest) |

## Feature tables

| Feature | Definition | Availability rule |
|---|---|---|
| `funding_rate_last` | Latest settled funding rate at or before t | as-of `calc_time <= t` |
| `funding_interval_hours` | Funding interval (4h/8h) of that settlement | same settlement |
| `hours_since_funding` | (t - calc_time)/3600 | same settlement |
| `funding_rate_z30d` | z-score of settlement rate vs trailing 30d settlements | causal per settlement, as-of `calc_time <= t` |
| `funding_tail` | -1 / +1 if trailing-180d percentile <= 0.10 / >= 0.90 else 0 | causal per settlement, as-of `calc_time <= t` |
| `prem_z60` | z-score of premium index close over trailing 60d | kline `close_time <= t`, rolling window ending at t |
| `prem_chg_1h` | prem_close(t) - prem_close(t-1h) | two as-of joins (`close_time <= t`, `<= t-1h`) |
| `mark_gap` | (mark_close - E15 market close)/market close at row t | kline `close_time <= t` + market close at t |
| `mark_gap_z60` | z-score of mark_gap over trailing 60d | causal rolling on decision grid ending at t |

### Distribution sanity (finite rows in block)

| Feature | N valid | Mean | Std | Min | P50 | Max | Frac zero | Degenerate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `funding_rate_last` | 3,219,984 | 0.00002713 | 0.00050942 | -0.02000000 | 0.00005000 | 0.00420096 | 0.0371 | no |
| `funding_interval_hours` | 3,219,984 | 5.94558016 | 2.06861713 | 1.00000000 | 4.00000000 | 8.00000000 | 0.0000 | no |
| `hours_since_funding` | 3,219,984 | 2.97349616 | 2.09037232 | 0.00000000 | 2.66666532 | 8.00000000 | 0.0080 | no |
| `funding_rate_z30d` | 3,020,120 | -0.01159772 | 1.15721340 | -13.41640759 | -0.07824089 | 13.41640759 | 0.0000 | no |
| `funding_tail` | 2,242,624 | 0.02616979 | 0.39829483 | -1.00000000 | 0.00000000 | 1.00000000 | 0.8407 | no |
| `prem_z60` | 2,900,295 | 0.01204284 | 1.11929440 | -119.24504852 | -0.06228419 | 101.27385712 | 0.0000 | no |
| `prem_chg_1h` | 3,219,900 | 0.00000003 | 0.00186417 | -0.34374192 | 0.00000000 | 0.30692738 | 0.2193 | no |
| `mark_gap` | 3,219,984 | -0.00017998 | 0.00585684 | -0.34198326 | -0.00019960 | 0.96935219 | 0.0166 | no |
| `mark_gap_z60` | 2,900,367 | 0.00543298 | 1.06383273 | -80.71576691 | 0.00689981 | 122.83571625 | 0.0000 | no |

**Impossible-value check:** no feature is all-zero or constant; funding rate / z-scores / tail / premium change / mark gap all carry real non-zero variation. (Raw premium/mark price levels are intermediate inputs, not stored in the 9-feature block.)

## Incremental comparison — reuse2 (2026-01-01..2026-08-31) and holdout (2026-09-01..2026-11-30)

Baseline = frozen E15 model D (`e15_selected_model.joblib`, 91 trees, 45 features) restricted to the same derivative-complete rows as the incremental model. Both use the sequential non-overlapping per-symbol book under `p_TP >= p_star`; 95% LB is the 2,000-resample day-block bootstrap (seed 20261227). LL/ECE15 are row-level across all evaluated rows. `Retention` = baseline book trades on derivative-complete rows / E15 full-split baseline book trades (3,639 reuse, 2,163 holdout); row retention is in the coverage banner.

### reuse2

| Model | Log loss | ECE15 | Trades | Win rate | Mean net R | PF | 95% LB | Retention |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline E15 D (restricted) | 0.661866 | 0.004860 | 3,391 | 33.71% | -0.070661 | 0.8996 | -0.120323 | 93.18% |
| + 9 derivative features | 0.665863 | 0.002689 | 3,505 | 34.38% | -0.123453 | 0.8337 | -0.170897 | — |
| **Delta (+deriv − baseline)** | **+0.003997** | **-0.002172** | **+114** | **0.0067** | **-0.052792** | **-0.0659** | **-0.050574** | — |

Row-level: total 2,637,880, matched 2,637,880, derivative-complete 2,458,020 (93.18% row retention); baseline book trade retention 93.18%; new/base restricted trade ratio 1.034.

### holdout

| Model | Log loss | ECE15 | Trades | Win rate | Mean net R | PF | 95% LB | Retention |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline E15 D (restricted) | 0.662509 | 0.006876 | 2,162 | 32.75% | -0.099960 | 0.8596 | -0.156187 | 99.95% |
| + 9 derivative features | 0.666235 | 0.002990 | 2,133 | 32.44% | -0.190967 | 0.7529 | -0.251997 | — |
| **Delta (+deriv − baseline)** | **+0.003727** | **-0.003886** | **-29** | **-0.0030** | **-0.091007** | **-0.1067** | **-0.095811** | — |

Row-level: total 994,080, matched 994,080, derivative-complete 941,832 (94.74% row retention); baseline book trade retention 99.95%; new/base restricted trade ratio 0.987.

## Delta summary

| Metric | reuse2 delta (+deriv − baseline) | holdout delta (+deriv − baseline) |
|---|---:|---:|
| Log loss | +0.003997 | +0.003727 |
| ECE15 | -0.002172 | -0.003886 |
| Trades | +114 | -29 |
| Mean net R | -0.052792 | -0.091007 |
| 95% day-block LB | -0.050574 | -0.095811 |

## Read

- On reuse2 the derivative block worsens log loss (+0.003997) and improves ECE (-0.002172); sequential-book mean net R moves -0.052792 and the 95% LB moves -0.050574 with +114 trades.
- On the exploratory holdout the derivative block worsens log loss (+0.003727) and improves ECE (-0.003886); mean net R moves -0.091007 and the 95% LB moves -0.095811 with -29 trades (baseline holdout mean net R -0.099960, new -0.190967).
- **Short read:** the derivative block does not add incremental predictive or economic value here — log loss worsens on both reuse2 and holdout, and sequential mean net R / 95% LB worsen on both; only ECE15 improves (the model becomes smoother / under-confident), which does not offset the weaker book. Early stopping chose only 16 trees, indicating the 9 derivative features mostly add noise/overfit risk on top of the 45 E15 features. Dev2 fit coverage is limited (35.89% of 2025 rows have all 9 derivative features because 180d funding-tail and 60d z-score warmups drop 2025 H1; reuse2/holdout retention is higher at 93.18% / 94.74%).
- This is an **exploratory** comparison on rows where derivatives are available. Coverage is smaller than the full E15 panel because warmup drops early 2025 rows (180d funding tail / 60d z-scores) and late-listed alts have shorter histories; both models are evaluated on exactly the same derivative-complete rows, and baseline trade retention is reported above.
- **Third read caveat:** the 2026-09..2026-11 holdout was already inspected in E15 (model D REJECT) and E16 (gate screen all-negative). Nothing here is confirmatory; a positive exploratory cell would need a fresh vintage (e.g. forward Dec 2026+) before any promotion.
- **Limitations:** only funding / premium-basis / mark-gap features were built. OI, long-short crowding and taker-ratio metrics exist only for the 7 majors in 2026-09-01..2026-11-30 (holdout window only, monthly metrics are 404), so they are not usable for training and are excluded. No liquidation or index-price features.
- Elapsed wall time for the incremental test: 22.6 s; no git writes, no Docker, no container restarts.

Verdict: EXPLORATORY

