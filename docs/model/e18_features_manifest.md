# E18 derivatives feature block manifest (funding / premium basis / mark gap)

Generated: 2026-12-27T14:46:10.365965+00:00 UTC  
Script: `src/signal-ml/research_lab/experiments/e18_derivatives_features.py`  
Block: `src/signal-ml/research_lab/artifacts/e18_deriv_block.parquet`  
Sources: `src/signal-ml/data/incoming_2026-12/derivatives/` (`funding/<SYM>/<SYM>-fundingRate-YYYY-MM.csv`, `premium/<SYM>/<SYM>-5m-YYYY-MM.zip`, `mark/<SYM>/<SYM>-5m-YYYY-MM.zip`); see `docs/model/derivatives_archive_manifest.md`.

## Block identity

| Item | Value |
|---|---|
| Rows (symbol x 5m decision timestamp, 2025-01-01..2026-11-30) | 3,219,991 |
| Rows with all 9 derivative features finite | 2,203,756 |
| Columns | `symbol`, `timestamp`, `funding_rate_last`, `funding_interval_hours`, `hours_since_funding`, `funding_rate_z30d`, `funding_tail`, `prem_z60`, `prem_chg_1h`, `mark_gap`, `mark_gap_z60` |
| Size | 69,543,438 bytes (zstd parquet) |
| SHA-256 | `b1679af62901412402f8fe71e8f4143c6f581e092f0b79bbd1577bb191c2eacf` |
| Derivative feature names SHA-256 | `263913ffc1b2840fa8e88e56896aa1eabce2648aa43c683de00f3449ad417516` |
| Combined 54-feature names SHA-256 (E15 45 + 9) | `25925a8146e3252b39dba9aaae86941a2e3ee04f792fcd3a7494e240a3458a3b` |
| Symbols | 19: 7 majors + 12 alts (E15 universe) |

## Feature list, definitions and availability rules

| # | Feature | Definition | Source | Causal availability rule | Warmup / guards |
|---:|---|---|---|---|---|
| 1 | `funding_rate_last` | Most recent settled funding rate (fraction, e.g. 0.0001 = 1bp) at or before decision timestamp t. | fundingRate `last_funding_rate` | backward as-of join on `calc_time <= t` | none beyond first settlement; NaN before first archive row |
| 2 | `funding_interval_hours` | Funding interval of that settlement (4h or 8h). | fundingRate `funding_interval_hours` | same as-of settlement row | same as above |
| 3 | `hours_since_funding` | (t - settlement `calc_time`) / 3,600,000 ms. | fundingRate `calc_time` | same as-of settlement row, non-negative by construction | none |
| 4 | `funding_rate_z30d` | Z-score of the settlement rate vs settlements with `calc_time` in (t-30d, t] (inclusive of current settlement, population std ddof=0). | fundingRate `last_funding_rate` | computed per settlement causally, then as-of joined at `calc_time <= t` | requires >= 30 days since symbol's first settlement and >= 10 settlements in window; NaN if std=0 |
| 5 | `funding_tail` | -1 if trailing-180d percentile rank of the settlement rate <= 0.10, +1 if >= 0.90, else 0 (ties half-counted). | fundingRate `last_funding_rate` | computed per settlement causally, then as-of joined at `calc_time <= t` | requires >= 180 days since symbol's first settlement and >= 30 settlements in trailing 180d window |
| 6 | `prem_z60` | Z-score of the prem_close 5m series over trailing 60 days on the decision grid (inclusive of t, ddof=0). | premiumIndexKlines 5m `close` | close of latest kline with `close_time <= t`; rolling window ends at t | requires >= 60 days since symbol's first premium bar; >= 288 non-null 5m bars in window; NaN if std=0 |
| 7 | `prem_chg_1h` | prem_close(t) - prem_close(t - 1h), both causal as-of values. | premiumIndexKlines 5m `close` | two backward as-of joins with `close_time <= t` and `close_time <= t-1h` | NaN if either as-of value missing |
| 8 | `mark_gap` | (mark_close - market_close) / market_close, where market_close is the E15 dataset close at the same symbol+timestamp row. | markPriceKlines 5m `close` + E15 `close` | mark close of latest kline with `close_time <= t`; E15 close at decision timestamp t | NaN if mark or market close missing; requires close > 0 |
| 9 | `mark_gap_z60` | Z-score of mark_gap over trailing 60 days on the decision grid (inclusive of t, ddof=0). | mark_gap series | computed causally on decision grid ending at t | requires >= 60 days since symbol's first mark bar; >= 288 non-null 5m bars in window; NaN if std=0 |

### Availability / causality unit check

- Rule asserted: max(funding calc_time, premium close_time, mark close_time, decision timestamp) <= decision timestamp.
- Rows checked (all three sources available): **3,219,984**; violations: **0**.
- Max(availability - decision) = **0 ms** (must be <= 0); min(decision - availability) = **0 ms**.
- All joins are backward-as-of (`searchsorted(..., side='right') - 1`) on epoch-millisecond close/settlement times; rolling z-scores use trailing windows ending at the decision timestamp inclusive and are gated by full warmup spans. No feature reads a kline that closes after t or a funding settlement after t.

## Coverage per symbol

| Symbol | Group | Block rows | Valid (all 9) | First valid | Last valid | Funding non-null | Premium non-null | Mark non-null | Tail non-null |
|---|---|---:|---:|---|---|---:|---:|---:|---:|
| `ADAUSDT` | major | 199,729 | 147,792 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,728 | 199,728 | 199,728 | 147,792 |
| `BNBUSDT` | major | 199,727 | 147,790 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,726 | 199,726 | 199,726 | 147,790 |
| `BTCUSDT` | major | 199,725 | 147,788 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,724 | 199,724 | 199,724 | 147,788 |
| `DOGEUSDT` | major | 199,730 | 147,793 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,729 | 199,729 | 199,729 | 147,793 |
| `ETHUSDT` | major | 199,726 | 147,789 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,725 | 199,725 | 199,725 | 147,789 |
| `SOLUSDT` | major | 199,727 | 147,790 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,726 | 199,726 | 199,726 | 147,790 |
| `XRPUSDT` | major | 199,728 | 147,791 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 199,727 | 199,727 | 199,727 | 147,791 |
| `XMRUSDT` | alt | 200,545 | 147,015 | 2025-06-30 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 200,545 | 200,545 | 200,545 | 149,327 |
| `BRUSDT` | alt | 177,618 | 126,479 | 2025-09-17 16:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 177,618 | 177,618 | 177,618 | 126,479 |
| `INITUSDT` | alt | 170,227 | 108,032 | 2025-10-13 08:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 170,227 | 170,227 | 170,227 | 119,087 |
| `SKYAIUSDT` | alt | 162,412 | 107,109 | 2025-11-09 12:00:00+00:00 | 2026-11-30 19:55:00+00:00 | 162,412 | 162,412 | 162,412 | 111,264 |
| `HUSDT` | alt | 150,031 | 98,831 | 2025-12-22 16:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 150,031 | 150,031 | 150,031 | 98,831 |
| `SQDUSDT` | alt | 154,024 | 89,775 | 2025-12-08 13:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 154,024 | 154,024 | 154,024 | 102,899 |
| `ICNTUSDT` | alt | 147,685 | 92,754 | 2025-12-30 16:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 147,685 | 147,685 | 147,685 | 96,527 |
| `IDOLUSDT` | alt | 147,442 | 91,838 | 2025-12-31 12:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 147,442 | 147,442 | 147,442 | 96,287 |
| `TAGUSDT` | alt | 141,370 | 90,240 | 2026-01-21 12:00:00+00:00 | 2026-11-30 19:55:00+00:00 | 141,370 | 141,370 | 141,370 | 90,240 |
| `AKEUSDT` | alt | 123,211 | 72,095 | 2026-03-25 12:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 123,211 | 123,211 | 123,211 | 72,095 |
| `BLESSUSDT` | alt | 124,111 | 72,960 | 2026-03-22 12:00:00+00:00 | 2026-11-30 19:55:00+00:00 | 124,111 | 124,111 | 124,111 | 72,960 |
| `HANAUSDT` | alt | 123,223 | 72,095 | 2026-03-25 12:05:00+00:00 | 2026-11-30 19:55:00+00:00 | 123,223 | 123,223 | 123,223 | 72,095 |

Archive coverage per symbol (funding/premium/mark) is 376/437 symbol-months: 7 majors + XMRUSDT cover 2025-01..2026-11; the other 11 alts start at their listing month (BRUSDT 2025-03, INITUSDT 2025-04, SKYAIUSDT 2025-05, HUSDT/SQDUSDT 2025-06, ICNTUSDT/IDOLUSDT/TAGUSDT 2025-07, AKEUSDT/BLESSUSDT/HANAUSDT 2025-09). Missing months are genuine HTTP 404s in the upstream archive (see `docs/model/derivatives_archive_manifest.md`).

## Feature distributions (all rows with finite value)

| Feature | N valid | Mean | Std | Min | P01 | P50 | P99 | Max | Frac zero | Frac NaN | Degenerate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `funding_rate_last` | 3,219,984 | 0.00002713 | 0.00050942 | -0.02000000 | -0.00109295 | 0.00005000 | 0.00070411 | 0.00420096 | 0.0371 | 0.0000 | no |
| `funding_interval_hours` | 3,219,984 | 5.94558016 | 2.06861713 | 1.00000000 | 1.00000000 | 4.00000000 | 8.00000000 | 8.00000000 | 0.0000 | 0.0000 | no |
| `hours_since_funding` | 3,219,984 | 2.97349616 | 2.09037232 | 0.00000000 | 0.08333167 | 2.66666532 | 7.83333349 | 8.00000000 | 0.0080 | 0.0000 | no |
| `funding_rate_z30d` | 3,020,120 | -0.01159772 | 1.15721340 | -13.41640759 | -3.12211156 | -0.07824089 | 3.41066480 | 13.41640759 | 0.0000 | 0.0621 | no |
| `funding_tail` | 2,242,624 | 0.02616979 | 0.39829483 | -1.00000000 | -1.00000000 | 0.00000000 | 1.00000000 | 1.00000000 | 0.8407 | 0.3035 | no |
| `prem_z60` | 2,900,295 | 0.01204284 | 1.11929440 | -119.24504852 | -2.58048163 | -0.06228419 | 3.02179460 | 101.27385712 | 0.0000 | 0.0993 | no |
| `prem_chg_1h` | 3,219,900 | 0.00000003 | 0.00186417 | -0.34374192 | -0.00301824 | 0.00000000 | 0.00301927 | 0.30692738 | 0.2193 | 0.0000 | no |
| `mark_gap` | 3,219,984 | -0.00017998 | 0.00585684 | -0.34198326 | -0.01412301 | -0.00019960 | 0.01333333 | 0.96935219 | 0.0166 | 0.0000 | no |
| `mark_gap_z60` | 2,900,367 | 0.00543298 | 1.06383273 | -80.71576691 | -2.78919024 | 0.00689981 | 2.75848729 | 122.83571625 | 0.0000 | 0.0993 | no |

Degenerate check: no feature is all-zero or constant (`std == 0` / `frac_zero == 1` would be flagged YES). Raw premium/mark levels (`prem_close`, `mark_close`) are intermediate inputs and are intentionally not stored in the 9-feature block (the task's 9-feature budget is the 5 funding + 2 premium-derived + 2 mark-derived columns).

## Availability limitations (honest scope)

- **Only funding / premium-basis / mark-gap features** are built here. No open interest, long/short crowding, taker imbalance, liquidation, or index-price features are used.
- **OI / long-short / taker metrics exist only for the 7 majors and only for 2026-09-01..2026-11-30** (daily 5m rows, 7 x 91 days; monthly metrics are HTTP 404 upstream). They cover the holdout window only, are **not usable for training**, and are deliberately excluded from the feature block; any future model using them would need an earlier training vintage.
- Warmup drops early rows: funding tail needs 180 days of settlements, premium/mark z60 need 60 days of bars, funding z30d needs 30 days of settlements. Consequently 2025 H1 rows have NaN derivative features and are excluded from the incremental training/evaluation rows (`keep rows with all derivative features`).
- The 2026-09..2026-11 holdout has already been inspected in E15 and E16; every result in E18-lite is **exploratory**, not confirmatory.

