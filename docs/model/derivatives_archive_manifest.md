# Derivatives archive manifest (E18, 2026-12 vintage)

Generated: 2026-12-27T13:56:06.386282+00:00 UTC  
Script: `src/signal-ml/research_lab/experiments/fetch_derivatives_archive.py`  
Source: `https://data.binance.vision` (Binance USD-M public archives)  
Proxy: `http://127.0.0.1:10808`  
Output root: `src/signal-ml/data/incoming_2026-12/derivatives`  
JSON manifest: `src/signal-ml/data/incoming_2026-12/derivatives/manifest.json`  

Universe: 7 majors (BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT, XRPUSDT, ADAUSDT, DOGEUSDT) + 12 traded alts (AKEUSDT, BLESSUSDT, BRUSDT, HANAUSDT, HUSDT, ICNTUSDT, IDOLUSDT, INITUSDT, SKYAIUSDT, SQDUSDT, TAGUSDT, XMRUSDT).  
Months requested: 2025-01..2026-11 (23 months) for monthly archives; daily metrics fallback 2026-09-01..2026-11-30 (91 days, 7 majors).  
Download cap: 3,000,000,000 bytes per run; downloaded this run: 0 bytes; elapsed: 28.9s.  
Total zip bytes on disk: 128,879,932 bytes; total extracted CSV bytes on disk: 57,550,416 bytes.  

## Probes (HTTP HEAD)

| probe | http | time s | url |
|---|---|---|---|
| monthly metrics BTCUSDT 2026-11 (.zip) | 404 | 0.765819 | https://data.binance.vision/data/futures/um/monthly/metrics/BTCUSDT/BTCUSDT-metrics-2026-11.zip |
| monthly metrics BTCUSDT 2026-11 (.csv) | 404 | 0.635273 | https://data.binance.vision/data/futures/um/monthly/metrics/BTCUSDT/BTCUSDT-metrics-2026-11.csv |
| daily metrics BTCUSDT 2026-11-01 | 200 | 0.824178 | https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-11-01.zip |
| monthly fundingRate BTCUSDT 2026-11 | 200 | 0.640909 | https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip |
| monthly premiumIndexKlines BTCUSDT 5m 2026-11 | 200 | 0.644811 | https://data.binance.vision/data/futures/um/monthly/premiumIndexKlines/BTCUSDT/5m/BTCUSDT-5m-2026-11.zip |
| monthly premiumIndexKlines BTCUSDT 1h 2026-11 | 200 | 0.974821 | https://data.binance.vision/data/futures/um/monthly/premiumIndexKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip |
| monthly markPriceKlines BTCUSDT 5m 2026-11 | 200 | 0.863412 | https://data.binance.vision/data/futures/um/monthly/markPriceKlines/BTCUSDT/5m/BTCUSDT-5m-2026-11.zip |
| monthly markPriceKlines BTCUSDT 1h 2026-11 | 200 | 0.750172 | https://data.binance.vision/data/futures/um/monthly/markPriceKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip |
| monthly indexPriceKlines BTCUSDT 1h 2026-11 | 200 | 0.635128 | https://data.binance.vision/data/futures/um/monthly/indexPriceKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip |

- **Monthly metrics are HTTP 404** under `monthly/metrics/...` (both `.zip` and `.csv`). Fallback used: **daily metrics only, 7 majors, 2026-09-01..2026-11-30**. The 12 alts and earlier months have no metrics in this vintage.
- Monthly premiumIndexKlines/markPriceKlines exist with interval path `<SYM>/5m/<SYM>-5m-<YYYY-MM>.zip` (1h also 200; 5m chosen to match the 5m panel).
- Monthly fundingRate and klines paths returned HTTP 200 for 2026-11.

## Per-dataset summary

| kind | dataset | symbols | months requested | months fetched/covered | files on disk | zip bytes | extracted csv bytes | rows/file min..max | failures | skipped |
|---|---|---|---|---|---|---|---|---|---|---|
| funding | fundingRate (monthly) | 19 | 437 | 376 (new this run 0; already-valid/reused 376) | 752 (376 zip + 376 csv) | 423,049 | 1,460,832 | 27..744 | 61 (HTTP 404/err; see below) | 0 |
| premium | premiumIndexKlines 5m (monthly) | 19 | 437 | 376 (new this run 0; already-valid/reused 376) | 397 (376 zip + 21 csv) | 56,166,242 | 16,167,295 | 1290..8928 | 61 (HTTP 404/err; see below) | 0 |
| mark | markPriceKlines 5m (monthly) | 19 | 437 | 376 (new this run 0; already-valid/reused 376) | 397 (376 zip + 21 csv) | 64,898,506 | 16,890,395 | 1304..8928 | 61 (HTTP 404/err; see below) | 0 |
| metrics | metrics (daily fallback) | 7 | 637 | 637 (new this run 0; already-valid/reused 637) | 1274 (637 zip + 637 csv) | 7,392,135 | 23,031,894 | 288..288 | 0 | 0 |

Notes: `metrics` counts symbol-days (7 majors x 91 days = 637) because monthly metrics do not exist. `incoming_2026-12/funding_ext/` already held converted 2-column CSVs for BTCUSDT and ETHUSDT 2026-11, but those dropped `funding_interval_hours`; raw Vision zips were fetched for those 2 symbol-months (~1.8 KB) so all 437 covered funding slices share the raw 3-column schema.

## Failures (HTTP status / error per symbol)

**funding**

- `AKEUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BLESSUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BRUSDT`: 2 x HTTP 404 (http_404) — 2025-01..2025-02
- `HANAUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `HUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `ICNTUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `IDOLUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `INITUSDT`: 3 x HTTP 404 (http_404) — 2025-01..2025-03
- `SKYAIUSDT`: 4 x HTTP 404 (http_404) — 2025-01..2025-04
- `SQDUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `TAGUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06

**premium**

- `AKEUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BLESSUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BRUSDT`: 2 x HTTP 404 (http_404) — 2025-01..2025-02
- `HANAUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `HUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `ICNTUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `IDOLUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `INITUSDT`: 3 x HTTP 404 (http_404) — 2025-01..2025-03
- `SKYAIUSDT`: 4 x HTTP 404 (http_404) — 2025-01..2025-04
- `SQDUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `TAGUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06

**mark**

- `AKEUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BLESSUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `BRUSDT`: 2 x HTTP 404 (http_404) — 2025-01..2025-02
- `HANAUSDT`: 8 x HTTP 404 (http_404) — 2025-01..2025-08
- `HUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `ICNTUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `IDOLUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06
- `INITUSDT`: 3 x HTTP 404 (http_404) — 2025-01..2025-03
- `SKYAIUSDT`: 4 x HTTP 404 (http_404) — 2025-01..2025-04
- `SQDUSDT`: 5 x HTTP 404 (http_404) — 2025-01..2025-05
- `TAGUSDT`: 6 x HTTP 404 (http_404) — 2025-01..2025-06

## Skipped

- **Budget skipped: none.** Total downloaded this run 0 bytes (total zip bytes on disk 128,879,932), well below the 3,000,000,000-byte cap; all 19 symbols x 23 months were attempted for funding/premium/mark and 7 majors x 91 days for metrics.
- **Not requested by task scope:** monthly metrics for the 12 alts (monthly metrics path does not exist anyway); daily metrics before 2026-09-01 or after 2026-11-30; months before 2025-01; 2026-12 (monthly archive not published yet).
- **Zip-only (validated but not extracted):** premium/mark 5m CSVs outside the 7-major holdout window (2026-09..2026-11). Extracted: all funding and metrics CSVs, plus premium/mark 5m CSVs for the 7 majors in 2026-09..2026-11.

## Coverage by symbol

### funding

- `BTCUSDT`: 2025-01..2026-11
- `ETHUSDT`: 2025-01..2026-11
- `BNBUSDT`: 2025-01..2026-11
- `SOLUSDT`: 2025-01..2026-11
- `XRPUSDT`: 2025-01..2026-11
- `ADAUSDT`: 2025-01..2026-11
- `DOGEUSDT`: 2025-01..2026-11
- `AKEUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BLESSUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BRUSDT`: 2025-03..2026-11; failed 2 (2025-01..2025-02)
- `HANAUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `HUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `ICNTUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `IDOLUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `INITUSDT`: 2025-04..2026-11; failed 3 (2025-01..2025-03)
- `SKYAIUSDT`: 2025-05..2026-11; failed 4 (2025-01..2025-04)
- `SQDUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `TAGUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `XMRUSDT`: 2025-01..2026-11

### premium

- `BTCUSDT`: 2025-01..2026-11
- `ETHUSDT`: 2025-01..2026-11
- `BNBUSDT`: 2025-01..2026-11
- `SOLUSDT`: 2025-01..2026-11
- `XRPUSDT`: 2025-01..2026-11
- `ADAUSDT`: 2025-01..2026-11
- `DOGEUSDT`: 2025-01..2026-11
- `AKEUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BLESSUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BRUSDT`: 2025-03..2026-11; failed 2 (2025-01..2025-02)
- `HANAUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `HUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `ICNTUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `IDOLUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `INITUSDT`: 2025-04..2026-11; failed 3 (2025-01..2025-03)
- `SKYAIUSDT`: 2025-05..2026-11; failed 4 (2025-01..2025-04)
- `SQDUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `TAGUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `XMRUSDT`: 2025-01..2026-11

### mark

- `BTCUSDT`: 2025-01..2026-11
- `ETHUSDT`: 2025-01..2026-11
- `BNBUSDT`: 2025-01..2026-11
- `SOLUSDT`: 2025-01..2026-11
- `XRPUSDT`: 2025-01..2026-11
- `ADAUSDT`: 2025-01..2026-11
- `DOGEUSDT`: 2025-01..2026-11
- `AKEUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BLESSUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `BRUSDT`: 2025-03..2026-11; failed 2 (2025-01..2025-02)
- `HANAUSDT`: 2025-09..2026-11; failed 8 (2025-01..2025-08)
- `HUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `ICNTUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `IDOLUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `INITUSDT`: 2025-04..2026-11; failed 3 (2025-01..2025-03)
- `SKYAIUSDT`: 2025-05..2026-11; failed 4 (2025-01..2025-04)
- `SQDUSDT`: 2025-06..2026-11; failed 5 (2025-01..2025-05)
- `TAGUSDT`: 2025-07..2026-11; failed 6 (2025-01..2025-06)
- `XMRUSDT`: 2025-01..2026-11

### metrics

- `BTCUSDT`: 2026-09-01..2026-11-30
- `ETHUSDT`: 2026-09-01..2026-11-30
- `BNBUSDT`: 2026-09-01..2026-11-30
- `SOLUSDT`: 2026-09-01..2026-11-30
- `XRPUSDT`: 2026-09-01..2026-11-30
- `ADAUSDT`: 2026-09-01..2026-11-30
- `DOGEUSDT`: 2026-09-01..2026-11-30

## On-disk totals

- Payload files under `src/signal-ml/data/incoming_2026-12/derivatives`: 187,741,408 bytes
- `du -sb src/signal-ml/data/incoming_2026-12/derivatives`: 187,741,408 bytes (includes directory entries)
- Zip archives: 128,879,932 bytes; extracted CSVs: 57,550,416 bytes

## What is now possible (honest scope)

- **Funding tails / carry / z-scores (F1):** monthly fundingRate for 19 symbols where listed across 2025-01..2026-11 (8h/4h cadence recorded per row in `funding_interval_hours`). 180-day trailing percentile needs ~6 months of settlements, so majors can build tails from ~2025-07; later-listed alts have shorter warmup. Covers 24h carry sums and funding-settlement joins (`avail_ts = fundingTime`).
- **Basis (F6):** 5m `premiumIndexKlines` for 19 symbols where listed across 2025-01..2026-11; `basis_z60` and cross-sectional basis ranks are possible after a 60-day trailing warmup (majors from ~2025-03). Premium index is the basis proxy; mark/index klines were not fetched (indexPriceKlines exists but was out of scope).
- **Mark gap (F7):** 5m `markPriceKlines` for 19 symbols where listed across 2025-01..2026-11; join to the existing local 5m kline close on the same bar open to build `mark_gap_z` with 60-day trailing normalisation.
- **OI change (F2/F3):** ONLY from daily metrics fallback, therefore ONLY 7 majors for 2026-09-01..2026-11-30 (5m rows, 288/day), plus the two pre-existing BTCUSDT days 2026-12-25/26 in `metrics_ext` if needed for live tail context. `oi_chg_1h_z`, `oi_chg_5m_z`, `oi_price_conf` are buildable for that 3-month window only; 60d z-scores have only ~28 days of warmup inside the window, so full 60d z-scores start ~2026-10-30 unless earlier months are added later.
- **Long/short crowding (F4):** same 7-major, 2026-09..2026-11 metrics window only (top-trader account/position and global account ratios). Not available for the 12 alts from this archive because monthly metrics are 404.
- **Taker imbalance (F5):** metrics fallback gives `sum_taker_long_short_vol_ratio` for 7 majors 2026-09..2026-11; separately, the existing local 5m klines for all 19 symbols already carry `taker_buy_base_volume` and `volume`, so kline-derived taker imbalance can be built beyond this fallback window without new downloads.
- **Not available:** liquidations (no public durable archive); historical metrics for the 12 alts or before 2026-09; 2026-12 monthly archives; indexPriceKlines (probed 200 but not downloaded).

Failure honesty: every failed symbol-period listed above is a real HTTP/validation result from this run; no rows or data were fabricated.

