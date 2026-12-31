# L03 — Derivatives and Microstructure Data for Binance USD-M Perpetual Futures (5m Model)

**Scope:** research memo for the 5m directional model and the 40-bot sandbox fleet.
**Repo grounding:** `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`, `src/signal-ml/src/crypto_signal/data.py`, `src/signal-ml/research_lab/experiments/E2_RESULT.md`, `E9_RESULT.md`, `E8`/`E11LITE` ledger entries, `src/signal-ml/data/` (75 CSVs, 7 funded symbols, 7 symbols with 5m history), `src/signal-ml/research_lab/data/ingest_binance.py`. Read-only inspection; no code, data, config or deployment was changed.
**Live checks:** all endpoint probes and archive listings below were run on **2026-12-27** (UTC 12:40–13:45) from this host through the documented proxy; times are UTC.

## Sources

1. **Market Data — Futures (USDⓈ-M) REST API** — Binance Developer Docs. URL: https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data — type: primary (official API reference) — retrieved: 2026-12-27. Direct page fetch returned HTTP 202 (JS/Cloudflare, empty body); fields/limits were cross-checked against live endpoint behaviour (Source 3) and the indexed doc text.
2. **Binance Public Data / Binance Vision** — official archive repository and bucket. URL: https://github.com/binance/binance-public-data and https://data.binance.vision — type: primary (official bulk archive) — retrieved: 2026-12-27 (S3 listings, checksums and sample zips fetched).
3. **Binance USDⓈ-M Futures API — live probes (BTCUSDT)** — `https://fapi.binance.com/fapi/v1/fundingRate`, `/futures/data/openInterestHist`, `/futures/data/topLongShortAccountRatio`, `/futures/data/topLongShortPositionRatio`, `/futures/data/globalLongShortAccountRatio`, `/futures/data/takerlongshortRatio`, `/futures/data/basis`, `/fapi/v1/premiumIndex`, `/fapi/v1/premiumIndexKlines`, `/fapi/v1/markPriceKlines`, `/fapi/v1/indexPriceKlines`, `/fapi/v1/fundingInfo`, `/fapi/v1/exchangeInfo` — type: primary (live data sample) — retrieved: 2026-12-27.
4. **Microstructure Signals and Crypto Perpetual Futures Returns from Five Minutes to Twenty Days** — Daniel Szemerey and Mark Aron Szulyovszky (Aperiodic), working paper, December 2026 (SSRN 7780918). URL: https://aperiodic.io/research/papers/microstructure-signals-crypto-perpetual-futures-2026.pdf — type: working paper — retrieved: 2026-12-27 (PDF fetched and text-extracted; SSRN landing page returned 403).
5. **Extreme Perpetual Futures Funding and Subsequent Bitcoin Returns: Intraday Evidence from Binance** — Advanced International Journal of Multidisciplinary Research (2026), DOI 10.62127/aijmr.2026.v04i04.1493. URL: https://doi.org/10.62127/aijmr.2026.v04i04.1493 — type: primary (journal article) — retrieved: 2026-12-27 (landing page fetched).
6. **Conditional Arbitrage Capacity: Evidence from Crypto Perpetual Funding Rates** — SSRN 7520320 (2026). URL: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7520320 — type: working paper — retrieved: 2026-12-27 (SSRN direct 403; abstract from search index).
7. **PERP3: Funding-anchored asset pricing for cryptocurrency perpetual futures** — International Review of Economics & Finance (2026), DOI 10.1016/j.iref.2026.105967. URL: https://doi.org/10.1016/j.iref.2026.105967 — type: primary (journal article) — retrieved: 2026-12-27 (DOI redirected to Elsevier linkinghub without article text; abstract and sample details via search index).
8. **Predictability of Funding Rates** — Emre Inan, International Review of Financial Analysis (2026), DOI 10.1016/j.irfa.2026.105464. URL: https://doi.org/10.1016/j.irfa.2026.105464 — type: primary (journal article) — retrieved: 2026-12-27 (DOI redirected to Elsevier linkinghub without article text; abstract via search index).
9. **Explainable Patterns in Cryptocurrency Microstructure** — Bartosz Bieganowski and Robert Ślepaczuk, arXiv:2602.00776 (2026). URL: https://arxiv.org/abs/2602.00776 — type: preprint — retrieved: 2026-12-27 (HTML fetched).
10. **Microstructure alpha: hierarchical learning and cross-asset transfer in cryptocurrency markets** — Frontiers in Blockchain (2026), DOI 10.3389/fbloc.2026.1811716. URL: https://www.frontiersin.org/journals/blockchain/articles/10.3389/fbloc.2026.1811716/full — type: primary (journal article) — retrieved: 2026-12-27 (HTML fetched).
11. **The Price Impact of Order Book Events** — Rama Cont, Arseniy Kukanov and Sasha Stoikov, Journal of Financial Econometrics (2014); arXiv:1011.6402. URL: https://arxiv.org/abs/1011.6402 — type: primary (journal article/preprint) — retrieved: 2026-12-27 (abstract fetched).
12. **Anatomy of a Crypto Cascade: Minute-Level Evidence from the Oct 10–11, 2025 Liquidation Cascade** — SSRN 6579278 (2026). URL: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6579278 — type: working paper — retrieved: 2026-12-27 (SSRN 403; abstract via search index).
13. **Funding Rates and Their Impact on Perpetual Swap Positions** — Kaiko Research (2025; originally Amberdata). URL: https://www.kaiko.com/resources/funding-rates-and-their-impact-on-perpetual-swap-positions — type: practitioner research — retrieved: 2026-12-27 (indexed text).
14. **Where does the criticality live? Early-warning signals are event-heterogeneous across seven crypto-perpetual liquidation cascades** — arXiv:2607.27070 (2026). URL: https://arxiv.org/abs/2607.27070 — type: preprint — retrieved: 2026-12-27 (abstract fetched).

**Retrieval gaps:** SSRN (Sources 4, 6, 12) returned HTTP 403 to direct fetches; the Elsevier DOI pages for Sources 7 and 8 redirected to linkinghub without serving article text (a direct ScienceDirect article probe returned 403); the Binance developer docs page returned HTTP 202 with an empty body. Their quantitative claims were taken from retrieved search-index abstracts/extracts and, for Source 4, from the fetched PDF; every Binance endpoint behaviour below was independently verified by live calls or archive downloads. Papers dated 2026 are recent and not yet independently replicated.

## Findings

### 1. What would be different this time (E2 and E9 were read)

- **E2 (funding at 1h, 7 symbols, 24h label)** added only `funding_rate_last` and `funding_rate_chg_3` to a pooled HGB, 80% of whose rows had no funding column at all; Δ strict LL was **+0.00024** and the gate cells were byte-identical. This lane is different in five ways: native **5m** bars across **48 symbols**; **nonlinear tail** and trailing-percentile funding features instead of a linear level (the 2026 funding papers find the effect concentrated in extreme negative funding at 24h, not in the linear 1h level); **a contract universe anchored to the USDT-M perps the fleet actually trades** rather than a BTC-only proxy; **positioning features (OI, long/short, basis)** alongside funding; and **net-of-BTC/cross-sectional** targets where the literature finds the effect. Linear funding level at 1h is not retested.
- **E9 (aggTrades aggregated to 15m, 3 symbols, 12h label)** built 52 GB of trades to reconstruct aggressor flow, then aggregated it to 15m and paired it with a 12h label; ΔLL was +0.0020, AUC 0.5125, zero sequential trades. This lane differs: taker imbalance comes directly from the **5m kline's own `taker_buy_base_volume`** (no aggTrades rebuild, already in every local 5m CSV); horizons are **5–30 minutes** (where the literature actually puts intraday order-flow information), not 12h; and the main test is **derivatives positioning** (OI, funding tail, long/short, basis, mark gap), which E9 never touched. Second-level LOB/OFI stays closed (E11-lite) and tick-level OFI is not reopened.
- **Shared arithmetic remains binding.** E9 measured a **0.55 ATR** round trip at 15m; the live fleet's 357 trades show ~**9.7 bps** total fees per round trip (brief §2.1). Szemerey & Szulyovszky (Source 4) estimate a **10 bp** taker round trip (5 bp/side) and **4 bp** maker round trip on Binance. Therefore no feature below is proposed as a standalone 5m entry; they are proposed as **filters/gates** on the existing bracket entries or as features for **1–24h holds**.

### 2. Verified public endpoints, retention and limits

All endpoints are public (no API key). "API 30d" means the endpoint itself serves only the latest 30 days; longer history must come from Binance Vision or own recording.

| Data | Endpoint (host `fapi.binance.com`) | Params / granularity | History & retention | Timestamp semantics | Limits observed / documented |
|---|---|---|---|---|---|
| Funding settlement history | `GET /fapi/v1/fundingRate` | `symbol`, `startTime`, `endTime`, `limit=1000`; one row per settlement (8h default; 4h/1h for some) | **Full history**: `startTime=2020-01-01` paged 1,000 rows to 2020-11-29; 2026-12-20→27 returned 23 settlements for BTCUSDT | `fundingTime` = settlement time, known at settlement | 1,000 rows/call; paginate forward. `fundingInfo` at retrieval: 854 entries → 4h 463, 8h 376, 1h 15 |
| Funding configuration | `GET /fapi/v1/fundingInfo` | current config only | no history | config effective at retrieval | 854 entries; caps/floors, `fundingIntervalHours` |
| Premium index snapshot | `GET /fapi/v1/premiumIndex` | `symbol` | current only | `time`; includes `nextFundingTime` | live only; no historical snapshots |
| Open interest (statistics) | `GET /futures/data/openInterestHist` | `period=5m/15m/30m/1h/2h/4h/6h/12h/1d`, `limit`, `startTime`+`endTime` | **API 30d only**; 5m `limit=1000` covered 2026-12-24 01:45→12-27 13:00 | `timestamp` = **period end** | Docs: max 500 (live accepted 1000; 1500 → HTTP 400 `-1130`); 1,000 req/5min/IP; IP weight 0 |
| Top-trader account long/short | `GET /futures/data/topLongShortAccountRatio` | `symbol`, `period`, `limit` | API 30d | `timestamp` = period end | `longAccount`, `shortAccount`, `longShortRatio`; 1,000 req/5min/IP |
| Top-trader position long/short | `GET /futures/data/topLongShortPositionRatio` | same | API 30d | period end | same fields; positions rather than accounts |
| Global account long/short | `GET /futures/data/globalLongShortAccountRatio` | same | API 30d | period end | same fields; retail/global accounts |
| Taker buy/sell volume | `GET /futures/data/takerlongshortRatio` | same | API 30d | `timestamp` = **period start**; available at `timestamp + 5m` | `buyVol`, `sellVol`, `buySellRatio`; verified equals the kline's taker volumes for that bar |
| Basis | `GET /futures/data/basis` | `pair`, `contractType=PERPETUAL`, `period`, `limit` | API 30d | `timestamp` = **period start**; bar-open snapshot | `indexPrice`, `futuresPrice`, `basis`, `basisRate`, `annualizedBasisRate` |
| Premium index klines | `GET /fapi/v1/premiumIndexKlines` | `symbol`, `interval=5m`, `startTime`, `endTime`, `limit=1500` | **Full history** (5m from 2020-01-01 verified) | bar open; OHLC of premium index | 1,500 rows/call (verified n=1500) |
| Mark price klines | `GET /fapi/v1/markPriceKlines` | `symbol`, `interval=5m`, … | **Full history** (2020-01-01 verified) | bar open; OHLC of mark price | 1,500 rows/call |
| Index price klines | `GET /fapi/v1/indexPriceKlines` | `pair` (e.g. BTCUSDT), `interval`, … | Full history (2024 verified) | bar open | needs `pair`, not `symbol` |
| Vision metrics (5m) | `data.binance.vision/data/futures/um/daily/metrics/<SYM>/<SYM>-metrics-YYYY-MM-DD.zip` | 288 rows/day at 300s; 8 columns: OI, OI value, top-trader account ratio, top-trader position ratio, global account ratio, taker volume ratio | **Daily archives**: BTCUSDT from 2020-09-01; many majors from 2021-12-01; alts from listing; 48 of 51 local-dir symbols present | `create_time` = bar close (all fields cover the bar ending at `create_time`) | ~11.6 KB zipped/day (BTC); daily only, no monthly metrics directory |
| Vision klines / fundingRate | `.../monthly/klines/<SYM>/5m/<SYM>-5m-YYYY-MM.zip`; `.../monthly/fundingRate/<SYM>/<SYM>-fundingRate-YYYY-MM.zip` | 5m OHLCV incl. `taker_buy_base_volume`; monthly funding | From listing to 2026-11 monthly (5m); funding from 2020-01 | bar open / settlement | 5m zip ≈370–400 KB/symbol-month; funding zip ≈0.9 KB/month |
| Liquidations | none | — | **No durable public archive**; `allForceOrders` returned an HTML error page; Vision daily root has no liquidations folder | — | must be proxied by OI collapse + price/funding |

Note: `/fapi/v1/openInterest` (current OI) is useful for live fallback only; `limit` on `/futures/data/*` is 1000 live while the docs state max 500. `startTime` on the 30d endpoints is rejected (`-1130`) if it is older than 30 days, and a `startTime` without `endTime` returned the latest page instead of that start; always send **both** `startTime` and `endTime`.

### 3. Causality: what is known when (verified alignment probes)

- **Taker flow rows are stamped at period start.** For BTCUSDT, the `takerlongshortRatio` row at 19:20 UTC had `buyVol=200.531`, `sellVol=319.423`; the 19:20 5m kline had `taker_buy_base_volume=200.531` and `volume=519.954` (519.954 − 200.531 = 319.423). The row is the full aggregate of [19:20, 19:25) and is only complete at **19:25**.
- **Basis rows are bar-open snapshots.** The `basis` row at 19:20 had `futuresPrice=49368.40`, equal to the 19:20 kline's open; `indexPrice=49407.197`. It is observable at the open (conservatively treat it as available at +5m).
- **Vision metrics rows are bar-close snapshots.** The metrics row at `create_time=00:00` matched API OI/LS values stamped 00:00, but its taker ratio 0.644242 matched the API taker row stamped 23:55 (i.e. the bar 23:55–00:00). Metrics row `create_time=c` is therefore the closed bar ending at `c`, and belongs with the kline whose **open is `c − 5m`**.
- **OI / long-short ratio rows are period-end.** API rows stamped 00:00 matched metrics 00:00 for OI and ratios; they are known at 00:00.
- **Funding is known at settlement.** Use only settlements with `fundingTime <= decision_time`. The *next* funding time is known ex ante only via live `premiumIndex.nextFundingTime`; historical files do not archive pre-settlement predicted rates. 4h/1h funding symbols make "change over 3 settlements" ≠ 24h.
- **Rule for joins:** map every raw series to an `avail_ts` (settlement time; period-end timestamp; `timestamp + period` for taker/start-stamped aggregates; bar close for klines/metrics) and `merge_asof(..., direction="backward")` on decision time. Never join a raw taker/basis row by its printed timestamp onto the same-timestamp candle open — that puts the current bar's own flow (and therefore label information) into its own feature.
- **Gaps are real.** BTCUSDT metrics on 2022-05-10 had 288 rows but all top-trader account/position ratios were `0` and taker ratio was zero/blank on 126/288 rows; 2021-12-05, 2022-06-15 and 2023-03-15 were complete. A 2026 paper (Source 14) independently notes incomplete 2022 metrics dumps. Rows are also stored out of chronological order (file not sorted; 288 unique 300s steps once sorted).

### 4. Literature evidence (what is established, and at which horizon)

- **5m order-flow edge exists but is sub-cost and shorter than one bar.** Source 4 tests 195 order-flow, liquidity and positioning measures on Binance perps at 5m, 1h and 1d. At 5m (30 most liquid contracts, Dec 2024–Nov 2026) 178/975 tests survive multiple-testing correction; end-of-bar top-of-book imbalance has t=21.4, but 1 SD predicts **0.77 bp** over the next 5m (median half-spread 0.46 bp, round trip 0.92 bp) and the information is in the price **by the end of the next bar**. Net taker buying has the *opposite* sign (t=−7.5) and t=−2.8 when the return starts one bar later; it is a small reversal. No 5m column beats the spread.
- **Open interest is the strongest derivatives survivor at 1h–1d.** Same source: hourly OI percentage change predicts lower returns with t=**−8.7** at 1h and **−5.4** at 1 day; a 1 SD signal predicts **6.3 bp** lower over 24h, and it survives controls and step-down correction; its predicted move exceeds a maker's 4 bp round trip but **not** a taker's 10 bp. On daily bars, OI and trade-run length are among the few signals that predict returns net of BTC. Basis passes at 20 days; funding-rate columns do not appear among survivors.
- **Funding tails predict 24h, not minutes.** Source 5 (Binance BTCUSDT, Sep 2019–Aug 2026): extreme negative funding (≤10th percentile of trailing 180d mid-rank) precedes a **+0.506%** 24h return (t-test p≈0.000023, Wilcoxon 0.000103, FDR-adjusted), while extreme positive funding gives an insignificant +0.094%; 15m–8h returns are not significant. Source 6 finds the reversal is conditional on market direction: funding extremes on up days revert +1.88%, on down days continue −1.74% over 24h (274 events, BTC/ETH/SOL, 2021–2026). Source 8 shows funding rates themselves are predictable (DAR beats random walk; 48.7–60.2% directional accuracy on Binance) — supporting an expected/next-funding feature rather than raw level.
- **Basis dominates cross-sectional weekly pricing.** Source 7 (Binance USDT perps, Oct 2019–Jul 2026, 8h formation/holding, weekly aggregation): the basis factor (FBAS) earns 0.701%/week (t=7.47) OOS and is the dominant negative pricing characteristic; OI growth is negative (−0.867%/week, t=−2.05) in the full specification; positioning signals do not survive OOS FDR as a persistent family.
- **Microstructure information can be real but not tradable at retail costs.** Source 10 (3M minute obs, six cryptos, Binance spot+perp, Aug 2025–Feb 2026): all nine microstructure features are stably selected at minute frequency; however, gradient boosting overfits once leakage is controlled and **no strategy survives realistic exchange fees**; models trained on one coin do not transfer to others. Source 9 (1-second Binance perp books/trades, 2022–2025) finds stable cross-asset order-flow/order-book feature importance but requires 1-second LOB data, not 5m derivatives series. Source 11 is the canonical OFI result at seconds-to-minutes on equities; it supports the mechanism but not a 5m tradable horizon.
- **Cascades and practitioner framing.** Source 12 documents the Oct 10–11 2025 event erasing $19B of OI in 36 hours — OI collapse is a usable cascade marker, but there is no public minute-level liquidation archive on Binance. Source 13 frames funding as a crowding/positioning gauge to be combined with OI and liquidations; this is consistent with the academic direction but is not an independent test.

### 5. Minimum viable derivative feature set (5–8 features)

Ranked by expected signal per unit of data cost, given that OHLCV-only 5m/15m/1h/4h models failed (E0–E13). These are **model features/gates**, not standalone 5m entries. `F*` refer to the Formulas section.

| Rank | Feature | Source / incremental cost | Expected role and sign |
|---|---|---|---|
| 1 | `oi_chg_1h_z` (F2) | Vision metrics; 2–3 days backfill, ~0.4 GB | Strongest derivatives survivor in the literature (t=−8.7 at 1h; 6.3 bp/24h): rising OI → lower forward returns; gate longs |
| 2 | `oi_price_conf` (F3) | same download; derived | Leverage confirmation: OI rising with price (new longs) vs OI falling with price (short covering/liquidation) |
| 3 | `oi_chg_5m_z` (F2, k=1) | same download; derived | Fast OI shock / cascade flush; event feature and risk gate |
| 4 | `funding_z30d` + `funding_tail` (F1) | funding API/Vision; 1 day (7 symbols already local) | 24h tail only: extreme negative funding → positive 24h; linear level not expected to work at 5m |
| 5 | `basis_z60d` (F6) | premiumIndexKlines (full history); 1–2 days | Cross-sectional 8–24h: high basis → lower forward return (Source 7); premium above index also raises carry cost |
| 6 | `tbi_z5` (F5) | existing 5m klines (`taker_buy_base_volume`); 0.5 day, zero download | 5–30m weak reversal (Source 4); entry-timing filter only; order-flow lacks edge after spread/fees |
| 7 | `ls_crowd_z` and `smart_retail_z` (F4) | Vision metrics; same backfill as OI | Crowding: retail accounts long while top positions are not → negative forward returns; cheap but weakest evidence |
| 8 (optional) | `mark_gap_z` (F7) | markPriceKlines (full history); 1 day | 1h reversion toward mark (t=6.4 in Source 4) but dies after ~2h |

**Do not add:** another linear funding-level variant, another aggregated trade-flow feature, a second-level order-book model (E11-lite), or any tick-level latency strategy — each has already failed or is arithmetically closed by costs. The 5m model should be fit on a **small** set (above) and evaluated at multiple horizons (5m, 15m, 1h, 24h) and both raw and net-of-BTC returns, because Source 4 shows the horizon changes which features survive and Source 10 shows cross-asset feature overfitting without leakage control.

## Formulas

### Notation and causal alignment

`t` = decision time = 5m bar close (UTC). Bar `(t)` covers `[t−5m, t)`. `r_k(t) = ln(P_t / P_{t−k})`. For a series `x`, `z_W(x)_t = (x_t − mean_W(x_{<t})) / std_W(x_{<t})`, trailing window `W` (30d = 8,640 bars; 60d = 17,280) with `min_periods = 7d` and clipping to ±5; only values with `avail_ts <= t` enter the window (shift the raw series by one bar if publication latency is uncertain). `xs_rank(x)_i,t = 2·rank(x_i,t)/(N_t+1) − 1` across eligible symbols at the same `t` (`N_t ≥ 20`), computed only from `avail_ts <= t`. `logit(p) = ln(p/(1−p))`.

Join (one `avail_ts` per raw series; never join by bar open without shifting):

```
fundingRate:        avail = fundingTime
openInterestHist:   avail = timestamp              # period end
*LongShortRatio:    avail = timestamp              # period end
takerlongshortRatio:avail = timestamp + 5m         # period start, bar-complete at end
basis:              avail = timestamp              # bar-open snapshot (use +5m if conservative)
Vision metrics:     avail = create_time            # bar close; row belongs to open create_time−5m
klines / markPriceKlines / premiumIndexKlines: avail = bar_open + 5m
premiumIndex:       avail = time; nextFundingTime is known at time
```

### F1 — Funding level, z-score, percentile tail, carry, countdown

```
f_t          = last settled fundingRate with fundingTime <= t        # realized
z_f(t)       = z_30d(f_t)                                             # trailing 30d of settlements
pct180(t)    = mid-rank percentile of f_t among settlements in [t−180d, t]
funding_tail = −1 if pct180 <= 0.10; +1 if pct180 >= 0.90; else 0
f_24h(t)     = sum of settlements in (t−24h, t]                       # cumulative carry
ttf(t)       = max(0, nextFundingTime − t) / 300                      # bars to next settlement
ramp(t)      = 1 − ttf(t) / bars_per_interval                        # interval from fundingInfo/history
funding_press(t) = z_30d(f_t) · ramp(t)                               # imminence-weighted pressure
f_exp(t)     = clip(premiumIndexClose_t + 0.0001, floor_s, cap_s)     # proxy next rate (optional)
```

Use `funding_tail` and `z_f` as the primary nonlinear features; `funding_press` is for cost-aware entry timing. Do not use future settlements to compute `pct180`; the 180d window ends at `t`.

### F2 — Open interest change and z-score

```
oi_t   = sumOpenInterestValue_t                      # USD value; else sumOpenInterest_t · price_t
r_oi,k(t) = ln(oi_t / oi_{t−k}),  k ∈ {1, 12, 288}   # 5m, 1h, 24h
oi_chg,k_z(t) = z_60d(r_oi,k(t))
oi_chg_1h_z = oi_chg,k=12_z;  oi_chg_5m_z = oi_chg,k=1_z
```

Use USD value to avoid contract-size differences (e.g. 1000PEPE vs PEPE); for Vision metrics use its `sum_open_interest_value` if populated, otherwise `sum_open_interest × close`. Normalize by trailing 60d, not a fixed cross-symbol scale.

### F3 — OI–price confirmation / divergence

```
oi_price_conf(t) = z_60d(r_oi,12(t)) · z_60d(r_12(t))
signed_oi(t)     = sign(r_12(t)) · z_60d(r_oi,12(t))
```

`oi_price_conf > 0`: price and OI rise together (new positions on the move); `< 0`: price rises while OI falls (short covering) or price falls while OI rises (new shorts). `signed_oi` keeps the sign of the price leg for a directional tree split.

### F4 — Long/short ratio crowding

```
g_t   = logit(longAccount_global_t)        # global account long share (or log longShortRatio)
p_t   = logit(longAccount_toppos_t)        # top-trader position long share
ls_crowd_z(t)    = z_60d(g_t)
smart_retail_z(t) = z_60d(p_t) − z_60d(g_t)
```

`ls_crowd_z` high = retail crowded long (contrarian negative for forward returns). `smart_retail_z > 0` = top-trader positions more long than the global account pool (smart-money vs crowd). Metrics columns map to `count_long_short_ratio` (global accounts) and `sum_toptrader_long_short_ratio` (top positions).

### F5 — Taker imbalance and CVD

```
tbi_t          = 2 · taker_buy_base_volume_t / volume_t − 1          # per 5m bar, [−1, 1]
tbi_z5(t)      = z_30d(tbi_t)                                      # or z of 3-bar mean
cvd_1h(t)      = Σ_{i=0..11} (2·taker_buy_base_{t−i} − volume_{t−i})
cvd_z(t)       = z_30d(cvd_1h(t) / Σ_{i=0..11} volume_{t−i})
```

Use the kline's `taker_buy_base_volume` and `volume`; no aggTrades rebuild. `tbi_z5` and `cvd_z` are the same signed-flow family — keep at most one in the model to avoid collinearity.

### F6 — Basis and basis momentum

```
b_t          = premiumIndexClose_t                    # fractional premium over index; or (mark−index)/index
basis_z60(t) = z_60d(b_t)
b_mom(t)     = b_t − b_{t−12}                          # 1h change
b_mom_z(t)   = z_60d(b_mom(t))
```

`premiumIndexKlines` gives full-history 5m basis; `/futures/data/basis` is convenient but only 30 days and stamped at bar open. Cross-sectional rank of `basis_z60` is the preferred use (Source 7 is cross-sectional).

### F7 — Mark–last gap (optional 8th)

```
mg_t        = (mark_close_t − close_t) / close_t
mark_gap_z(t)= z_60d(mg_t)
```

Use `markPriceKlines` (full history) and the last-traded kline close of the same bar. The literature sign (Source 4) is positive for the next hour when the last trade is below mark.

### F8 — Cross-sectional normalisation and net-of-BTC returns

```
rank_feature_i,t = xs_rank(feature_i,t)                          # per timestamp, N_t ≥ 20
r_net_i,t+h      = r_i,t+h − beta_i,60d · r_BTC,t+h             # beta from trailing 60d daily/5m
```

Report both raw and net-of-BTC IC/expectancy; Source 4 shows most crypto returns co-move with BTC, and cross-sectional relative value is where derivatives features are most stable.

## Hypotheses

### H1 — Extreme funding tails predict positive 24h returns; linear funding level does not

- **Statement:** On the 48-symbol 5m panel, `funding_tail = −1` (trailing 180d percentile ≤0.10) and `funding_z30d ≤ −1.85` predict positive 24h (288-bar) returns, with no reliable 5–30m effect; `funding_press` adds near-settlement information. This is a nonlinear tail test, not E2's linear 1h level.
- **Deciding metric:** Δ strict-holdout log-loss of fee-aware 24h net-outcome labels versus the 5m OHLCV-only baseline; conditional mean 24h return of tail events; number of events; block-bootstrap CI; sequential non-overlapping trade expectancy.
- **Pass/fail rule:** Pass only if ΔLL ≥ +0.005, tail events n≥100 across ≥5 symbols, mean 24h return net of costs >0 with 95% block-bootstrap lower bound >0, top-symbol share <40%, and shuffled-label null pass rate ≤5%. Fail if ΔLL <0.002 or the CI includes zero.
- **Expected cost:** 1 day (funding history already local for 7 symbols; add 41 symbols, ~2 MB); low compute.

### H2 — Hourly open-interest change is a usable gate for the existing bracket strategy

- **Statement:** `oi_chg_1h_z` (and `oi_price_conf`) has a negative relation to forward 1–24h returns; conditioning the fleet's long entries on low/negative `oi_chg_1h_z` improves net expectancy and long-side win rate versus the un-gated bracket baseline, even if it does not create standalone 5m trades.
- **Deciding metric:** ΔLL on strict-holdout fee-aware labels at 1h/4h/24h; sequential net expectancy in ATR (real robot brackets, 9.7 bps fees + spread/slippage); long-side win rate; gate cell trade count.
- **Pass/fail rule:** Pass if ΔLL ≥ +0.005 AND a pre-declared gate cell (e.g. exclude top-quartile `oi_chg_1h_z` longs) has net expectancy ≥ +0.05 ATR/trade with 95% block-bootstrap lower bound >0, ≥30 sequential trades, top-symbol share <40%, null pass rate ≤5%. Fail if ΔLL <0.002 or no cell.
- **Expected cost:** 2–3 days (Vision metrics backfill for 48 symbols, ~0.4 GB download; join/quality checks; HGB fits).

### H3 — Basis and mark-gap carry cross-sectional and short-horizon reversion

- **Statement:** Cross-sectionally, high `basis_z60` predicts lower 8–24h returns (consistent with PERP3), and `mark_gap_z` predicts positive ~1h reversion; the two are distinct (premium vs mark-last gap).
- **Deciding metric:** mean cross-sectional Spearman IC over the strict holdout at 1h/8h/24h; quintile long-short net PnL after 10 bps round trip; ΔLL for the 1h mark-gap feature; net-of-BTC IC.
- **Pass/fail rule:** Pass if basis IC has the expected negative sign with |IC| ≥ 0.03 and HAC t ≥ 2 (or mark-gap |IC| ≥ 0.03 with positive sign), AND a long-short quintile portfolio earns >0 after 10 bps round trip. Fail if |IC| <0.015, wrong sign, or net PnL ≤0. Mark-gap alone must not be claimed beyond 2h (Source 4).
- **Expected cost:** 1–2 days (download monthly `premiumIndexKlines`/`markPriceKlines` for 48 symbols, ~0.9 GB compressed; no API retention issue).

### H4 — Taker imbalance/CVD is a timing gate, not a standalone signal

- **Statement:** `tbi_z5` and `cvd_z` show a small negative (reversal) relation to next 5–30m returns in liquid symbols, but the predicted move is below the round-trip spread+fee; used as an entry-timing filter on existing binned/bracket entries it reduces adverse fills and improves net expectancy.
- **Deciding metric:** strict-holdout IC at 5m/15m/30m; ΔLL over OHLCV; gated bracket net expectancy versus un-gated; average entry slippage.
- **Pass/fail rule:** Pass as gate only if a pre-declared timing rule improves net expectancy by ≥ +0.03 ATR/trade with 95% block-bootstrap lower bound >0 and ≥50 trades (top-symbol <40%). Standalone pass requires a 1 SD gross move >10 bps round trip; based on Source 4 (~0.77 bp at 5m) this is expected to fail and should be recorded as such.
- **Expected cost:** 0.5 day; no download (`taker_buy_base_volume` already in local 5m CSVs).

### H5 — Long/short crowding divergence predicts reversal over 1–24h

- **Statement:** When `ls_crowd_z` is in the top decile (retail crowded long) and `smart_retail_z` is low/negative, forward 1–24h returns are negative; the bottom decile with positive `smart_retail_z` is positive; the spread is tradeable after costs only if the 24h move exceeds fees.
- **Deciding metric:** conditional forward returns by decile pair; block-bootstrap spread; ΔLL; sequential non-overlapping expectancy; top-symbol share.
- **Pass/fail rule:** Pass if the 24h bottom-minus-top decile spread is ≥10 bps net of fees with 95% block-bootstrap lower bound >0, n≥100 event-days, ΔLL ≥0.003, top-symbol <40%. Fail if CI includes 0 or ΔLL <0.002. Drop 2022-05-style rows with zero/missing top-trader ratios.
- **Expected cost:** 2–3 days (same metrics backfill as H2; data-quality cleaning is the main cost).

## Implementation notes

1. **Do not write code in this task.** Suggested future files: `src/signal-ml/research_lab/data/fetch_derivatives.py` (download/backfill), `src/signal-ml/research_lab/data/build_derivatives_features.py` (causal join + formulas), and an `E14` harness. Reuse the proxy/retry pattern in `src/crypto_signal/data.py` and `research_lab/data/ingest_binance.py`; use `--symbols`, `--start`, `--end`, `--out`.
2. **Universe.** Start from the **48 of 51 local symbols** that have Vision metrics and 5m klines (local `DEMOUSDT`, `PEPEUSDT`, `UUSDT` have no archive; the real PEPE contract is `1000PEPEUSDT`). Then extend to the top 100 USDT-M perpetuals by trailing 30-day dollar volume. Build a point-in-time universe from each symbol's first archive date; drop the first 30 days after listing to avoid listing volatility; record delistings. Current `exchangeInfo` reports **517 TRADING USDT perpetuals**; the scanner's 248-symbol list is not the same as the archive's coverage — check per symbol before claiming multi-symbol training.
3. **Backfill (Vision, 2024-01-01→2026-12-26 to match local 5m data; extend majors to 2021-12-01, BTC to 2020-09-01).**
   - Daily metrics: `https://data.binance.vision/data/futures/um/daily/metrics/{SYM}/{SYM}-metrics-YYYY-MM-DD.zip`; verify the sibling `.CHECKSUM`; unzip in memory; parse CSV; sort by `create_time`; **replace blank/0 in ratio columns with NaN** (2022-05-10 evidence); write parquet.
   - Monthly 5m klines: `.../monthly/klines/{SYM}/5m/{SYM}-5m-YYYY-MM.zip`; keep `timestamp, open, high, low, close, volume, quote_volume, trade_count, taker_buy_base_volume, taker_buy_quote_volume`.
   - Monthly funding: `.../monthly/fundingRate/{SYM}/{SYM}-fundingRate-YYYY-MM.zip`.
   - Monthly `markPriceKlines/{SYM}/5m/` and `premiumIndexKlines/{SYM}/5m/` zips for F6/F7.
   - Tail/current: every 5m at `:00:20` UTC poll `/futures/data/openInterestHist`, `topLongShortAccountRatio`, `topLongShortPositionRatio`, `globalLongShortAccountRatio`, `takerlongshortRatio`, `/futures/data/basis` with `limit=2`, and `/fapi/v1/premiumIndex` (for `nextFundingTime`). Append with `avail_ts`.
4. **Join and feature builder.** Reindex every symbol to a complete UTC 5m grid; compute `avail_ts` per the table in Formulas; use `merge_asof(direction="backward")` on decision time `t`; map Vision metrics row `create_time=c` to bar open `c−5m`; never use a record with `avail_ts > t`. Apply trailing z-scores after the join and then `shift(1)` only if a record's publication latency is unknown. Assert in tests: `max(avail_ts) <= decision_time`; feature at `t` unchanged if future rows are deleted (future-blind test); no zeros silently accepted as values.
5. **Storage format.** Parquet + zstd, partitioned `symbol=.../year=...`, one row per `(symbol, bar_close_utc)`; columns: `open, high, low, close, volume, quote_volume, taker_buy_base_volume, taker_buy_quote_volume` (klines), plus joined `oi_usd, oi_value_metrics, oi_chg_1h_z, oi_price_conf, funding_rate, funding_z30d, funding_pct180, funding_tail, funding_press, ttf_bars, ls_crowd_z, smart_retail_z, tbi_z5, cvd_z, basis_close, basis_z60, mark_gap_z, staleness_bars, source, avail_ts`. Keep raw zips in a deletable cache. Document a data version/date hash for every experiment.
6. **Size estimate (48 symbols, 2 years, 5m bars = 105,120 bars/symbol/year → 10.09M rows).** Downloads: metrics ~35,040 daily zips × ~11.6 KB ≈ **0.41 GB**; 5m klines 48×24 monthly zips × ~380 KB ≈ **0.44 GB**; mark+premium klines ≈ **0.88 GB**; funding ≈ **2 MB**; total raw ≈ **1.7 GB** (delete after parquet). Curated parquet: 5m klines ≈ 0.6–0.9 GB, metrics ≈ 0.3–0.5 GB, mark+premium ≈ 0.6–1.0 GB, features ≈ 0.3–0.5 GB → **~2–3 GB**; a 3-year, 100-symbol run is roughly 3× (plan disk accordingly; host has ample free space but the repo's data dir is already 507 MB).
7. **Split and evaluation protocol.** Train 2024-01-01→2026-04-30; strict holdout 2026-05-01→2026-08-26 (same period as E9, ~1.1M rows for 48 symbols); additional untouched holdout 2026-09-01→2026-12-26 once live tail is recorded. Purge at least the label horizon (24h = 288 bars) between train and holdout. Use **E8's upgraded gate**: sequential non-overlapping trades, block-bootstrap 95% lower bound >0, top-symbol <40%, shuffled-label null pass rate ≤5%, LL margin >0, plus fee-aware net expectancy. Pre-register H1–H5 and apply FDR across features/hypotheses.
8. **Causal sanity checklist.** (a) taker ratio is shifted by at least one bar relative to bar-open features; (b) funding only settled values, never `nextFundingTime` implied from a future settlement in historical features; (c) 180d percentile uses only past settlements; (d) metrics row belongs to `c−5m`; (e) no full-sample mean/std anywhere; (f) point-in-time symbol universe; (g) stale/NaN flags are features, not silently filled.
9. **Serving.** Model should consume the feature vector at bar close; cache last published API values with their `avail_ts`; if the 5m endpoint is late, use the previous closed bar (do not pull a future timestamp); log `avail_ts` per feature with the signal; show model version, training symbols and feature version in the dashboard (brief F13). Run live feature parity tests against the batch builder on the same timestamps.

## Risks and open questions

- **The 5m horizon may simply be uneconomic for every feature here.** The strongest derivatives evidence (Source 4: 6.3 bp at 24h; Source 4/10: 5m edge below spread; Source 5: +0.506% only at 24h for rare extreme funding) implies the realistic use is gating/1–24h holds, not 5m standalone entries. If the fleet cannot extend hold lengths or use the features as filters, the honest result is likely negative. The 0.55 ATR round trip at 15m (E9) and ~9.7 bps live fees make this arithmetic, not a model-capacity issue.
- **Retention and availability.** `/futures/data/*` keeps only 30 days; `/fapi/v1/fundingRate` and mark/premium index klines are full history, and Vision daily metrics are the only durable 5m positioning archive. New symbols listed after the archive's last daily file may lack metrics; check each symbol's coverage. 2022 metrics have zero/missing ratio fields (verified 2022-05-10) and are also noted incomplete by Source 14. Rows in daily files are not time-sorted.
- **Zero vs missing.** Metrics archives encode missing as `0` or blank; a naive merge would treat 0 open interest/ratio as an extreme signal. Use explicit sentinel detection, per-column missing-rate reports by symbol-year, and a staleness feature.
- **Timestamp semantics differ by family.** Taker and basis are period-start; OI/ratios are period-end; Vision metrics `create_time` is bar close; funding is settlement time. Mixing them without an `avail_ts` ledger can create label leakage (verified in the 19:20 probe). Keep the ledger in code and test it.
- **Funding regime changes.** 463/854 fundingInfo entries are 4h, 376 are 8h, 15 are 1h at retrieval; intervals and caps/floors can change per symbol. "3 settlements = 24h" is false for 4h/1h symbols. Historical fundingInfo snapshots are not available; infer intervals only from past settlements and flag changes. `funding_press`/countdown needs live `nextFundingTime`; backtest must approximate it and report the approximation.
- **No liquidation data.** Binance's public `allForceOrders` path returned an HTML error page and Vision has no liquidation folder; a liquidation-cascade hypothesis cannot be tested from public history. OI drops + funding extremes are proxies only. If liquidation events are required, a paid archive or own recording (last-price + mark) would be needed.
- **API limits inconsistent with docs.** Live `/futures/data/*` accepted `limit=1000` though docs say max 500; `startTime` older than 30 days gives `-1130`, and `startTime` without `endTime` returned latest rows. Pin the verified behavior in tests; do not rely on undocumented limits for production bursts. IP cap is 1,000 requests/5min for these endpoints (weight 0), exchange-wide weight 2,400/min.
- **Literature is new and mostly not yet replicated; 2026 papers (Sources 4–10, 14) dominate the evidence.** Source 4's 5m sample is the 30 most liquid perps, 2 years; effects on small alts may differ, and its funding columns did not survive. Source 5/6 events are rare and conditional; multiple-testing and data snooping remain the main overfitting risk given E0–E13's history.
- **Correlated features.** OI change, funding, basis, long/short and taker flow are all correlated with price and with each other. Fit at most one from each family (e.g. `oi_chg_1h_z` + `oi_price_conf` are correlated; `tbi_z5` vs `cvd_z`; `basis_z60` vs funding). Check VIF/feature importance and prefer small HGB/L2-logistic before deep models.
- **Open questions.** Which 48-symbol universe and how to treat 1000x contracts (e.g. 1000PEPE)? Do the live bots hold long enough for 24h funding-tail cells, or should the features be used only as gates? Can the fleet switch to maker entries (4 bp) where OI's edge might clear costs, and can it measure maker fill adverse selection? Is 2021-12-01 the true start for major-symbol metrics or are there earlier files? What is the actual fee tier and slippage per bot so the cost model matches the 9.7 bps ledger?
