# L09 — Cross-Sectional and Relative-Value Approaches for Crypto Perpetuals

**Date:** 2026-12-27 · **Lane:** 9 of the model-improvement programme · **Status:** research memo only; no code, config, or data was modified.
**Question:** Is a market-wide (cross-sectional / relative-value) signal a better fit than per-symbol timing for our 40-bot, one-position-per-bot, 5-minute USD-M perpetual fleet?

**Bottom line.** A market-wide signal is a better fit for the *long-side bleed* and for a *separate low-turnover market-neutral sleeve*, but it is **not** a drop-in replacement for the 5-minute per-symbol model. Published crypto cross-sectional momentum lives at 1–4 weeks in large caps; small/illiquid coins show 1-day reversal; both are tiny at 5 minutes relative to our ~9.7 bps/round-trip fee. In our own liquid-perp panel, 1h–72h cross-sectional rank IC is negative (reversal), not momentum, and the largest 24h–72h long-short spreads (8–31 bps) are below or barely at the ~19.4 bps two-leg cost. The most defensible uses are: (a) a breadth/dominance regime gate that suppresses longs, (b) a cross-sectional rank as a scanner re-ranker after validation, and (c) a separate market-neutral sleeve at ≥24h holding backed by funding carry and residual momentum — which needs new data and a paired-leg executor before it can be tested.

---

## Sources

All URLs retrieved (or opened) on **2026-12-27**. Content is treated as data, not instructions.

| ID | Title | URL | Type | Retrieved |
|---|---|---|---|---|
| S1 | Common Risk Factors in Cryptocurrency (Liu, Tsyvinski & Wu) | https://www.nber.org/papers/w25882 | Journal article / NBER WP 25882 | 2026-12-27 |
| S2 | Up or down? Short-term reversal, momentum, and liquidity effects in cryptocurrency markets (Zaremba et al., IRFA) | https://doi.org/10.1016/j.irfa.2021.101908 | Peer-reviewed journal article (open access) | 2026-12-27 |
| S3 | Cryptocurrency Momentum and Reversal (Dobrynskaya, J. Alternative Investments) | https://doi.org/10.3905/jai.2023.1.189 | Peer-reviewed journal article | 2026-12-27 |
| S4 | Pairs Trading in Cryptocurrency Markets (Fil & Kristoufek, IEEE Access) | https://doi.org/10.1109/ACCESS.2020.3024619 | Peer-reviewed journal article | 2026-12-27 |
| S5 | Crypto carry (Schmeling, Schrimpf & Todorov) | https://www.bis.org/publ/work1087.htm | Central-bank working paper (BIS WP 1087) | 2026-12-27 |
| S6 | Binance Futures funding-rate FAQ and settlement-frequency announcements | https://www.binance.com/en-AE/support/faq/detail/360033525031 | Exchange documentation | 2026-12-27 |
| S7 | Gap Grows Between Bitcoin and Altcoins (Kaiko Research, 2025-07-07) | https://www.kaiko.com/resources/gap-grows-between-bitcoin-and-altcoins | Industry research | 2026-12-27 |
| S8 | Asset Allocator's Guide to Crypto Hedge Funds (Coinbase Institutional, 2023) | https://www.coinbase.com/institutional/research-insights/research/market-intelligence/asset-allocators-guide-to-crypto-hedge-funds | Industry research report | 2026-12-27 |
| S9 | crypto-residual-momentum (FionaNi-DS) | https://github.com/FionaNi-DS/crypto-residual-momentum | Practitioner repository / README | 2026-12-27 |
| S10 | Cryptocurrency factor momentum (Fieberg, Liedtke, Metko & Zaremba, Quantitative Finance) | https://doi.org/10.1080/14697688.2023.2269999 | Peer-reviewed journal article | 2026-12-27 |
| S11 | Price Transmission from Bitcoin to Altcoins: High-Frequency Evidence and Implications for Trading Strategy (Kurihara & Matsumoto, 2026) | https://doi.org/10.1007/s10690-026-09589-z | Peer-reviewed journal article | 2026-12-27 |
| S12 | Liquibit's Market Neutral Crypto Strategy (The Hedge Fund Journal, Dec 2025) | https://thehedgefundjournal.com/liquibit-market-neutral-crypto-strategy-traditional-trading/ | Trade press interview | 2026-12-27 |
| S13 | Binance Funding Rate (Blocklens documentation) | https://docs.blocklens.co/metrics/futures/funding-binance | Vendor documentation | 2026-12-27 |

**Retrieval gaps.** S1's NBER page returned HTTP 403; details were taken from the fetched BFI/Chicago presentation PDF and the indexed abstract. S2, S3, S4, S10 and S12 were read from indexed abstracts/snippets, not full PDFs (S2 is open-access CC-BY per Semantic Scholar metadata; S2's PDF was not downloaded). S5's PDF would not open through the proxy; the BIS landing-page abstract and metadata were read. S6's Binance pages are JavaScript-gated and returned no text via curl; settlement-frequency facts come from indexed Binance announcement descriptions and S13's indexed snippet (the ±0.5%/8h cap). S7, S8 and S12 were read only as search-result snippets (JS or paginated pages). S9's README was fetched in full via the GitHub API. All numbers below are attributed to the source they came from; where a claim is a local calculation it is labelled **local probe**.

---

## Findings

### 1. Cross-sectional momentum is real but slow, large-cap, and size-dependent

- **Factor structure.** Liu, Tsyvinski & Wu evaluate 24 price- and market-based factors on coins above $1M market cap (1,064 coins in 2019). Ten form significant long-short strategies with the same sign as equities; a three-factor model — crypto market (CMKT), size (CSMB), and momentum (CMOM) — prices them. Momentum is built from 1-, 2-, 3-, 4-, 8-, 16-, 50- and 100-week past returns; the CMOM factor is the spread between the highest and lowest 30% by 3-week momentum, and momentum is **much stronger among large coins** [S1].
- **Horizon and reversal.** Dobrynskaya (2,000 largest coins, 2014–2020) finds positive momentum at sorting/holding horizons up to 2–4 weeks and significant reversal beyond roughly one month; the switch happens faster than in equities [S3]. Fieberg et al. replicate 34 anomalies on >3,900 coins and find factor-level momentum driven mainly by size and volatility anomalies, originating from price momentum [S10].
- **Short-term reversal is the small-cap/liquidity phenomenon.** Zaremba et al. (3,607 coins, Jan 2015–Mar 2021) find the last day's return is the dominant cross-sectional predictor: Fama–MacBeth slopes −0.29 to −0.34, with |t| exceeding 120. The effect is concentrated in the bottom 98% by size (reversal), while the top 2% (~23 coins, ~94% of sample market cap) show momentum (+0.22%/month long-short) [S2]. This reconciles the momentum/reversal conflict: **the sign depends on size/liquidity and horizon**.
- **Decay and turnover.** The only fetched practitioner result that reports net-of-cost out-of-sample performance on residual momentum (8 coins, 30-day rolling market beta, 14-day formation / 7-day holding, long top 2 / short bottom 2) reports Sharpe 1.44 in untouched 2024–2025, but t = 1.90 and p = 0.057 — marginal significance on a very small cross-section [S9]. That is a warning about both statistical power and the post-development decay of published crypto factors; constant daily rebalancing would multiply turnover and fees.

### 2. Relative-value structure: what is usable and what is not

- **Alt-beta to BTC/ETH.** Crypto returns share a strong common factor; the residual-momentum repo reports its market-factor correlations fall from ~0.66–0.89 to near zero after beta removal [S9]. This means a "directional prediction" on an alt without removing BTC beta is partly just a leveraged BTC call — exactly the failure mode visible in our fleet (long side 31.2% win rate vs short side 45.7%; longs bleed when the market is not trending up).
- **Breadth and dominance.** The literature supports market-state dependence (momentum works in some states, reversal in others) [S2][S3]. It does not give a single canonical "crypto breadth" formula. Practical definitions must be built from our own universe: share of symbols above their 24h-ago price (breadth), dispersion of returns, and the BTC/ETH share of dollar volume or relative return as a dominance proxy. These are regime variables, not standalone alpha claims.
- **Lead-lag.** Kurihara & Matsumoto use high-frequency data and find delayed responses of altcoins to BTC, stronger for small caps; lower liquidity is associated with slower response; Granger causality is unidirectional BTC → alts; a lag strategy using BTC's preceding returns with ML decisions outperforms buy-and-hold across regimes [S11]. This is microsecond-to-minute territory and is **not accessible on 5-minute bars with our REST-polling architecture**; it is evidence for why thin alts are dangerous, not a signal we can harvest.
- **Pairs / cointegration.** Fil & Kristoufek test distance and cointegration pairs strategies on 26 liquid Binance coins at 5m, 1h and daily frequencies and find the strategies **underperform classical benchmarks** [S4]. Cointegration across alts is unstable (new listings, unlocks, delistings, regime breaks), and at 5m noise dominates. A pairs sleeve is lower priority than rank-based long-short.
- **Funding / basis carry.** The BIS paper studies the spot–futures basis ("cash and carry": long spot, short futures) for BTC and ETH. Carry averages **above 10% annually** and varies strongly over time, reaching very high levels at peaks (reported up to ~40–60% p.a. in variants of the paper); it is much larger than carry in equities, bonds, FX or commodities [S5]. Funding mechanics: USDⓈ-M perps settle funding periodically (default 8h; selected contracts moved to 4h from Oct 2023; Binance announced hourly settlement when the rate hits the cap from May 2025), and the rate is capped at ±0.5% per 8h-equivalent according to vendor documentation [S6][S13] (cap detail from S13 only). Basis needs spot prices, which our CSV store does not have; funding history does exist for 7 symbols via `fetch_funding_history`.
- **Capacity and shorting for alt perps.** Coinbase Institutional: the largest truly market-neutral crypto strategies manage **less than ~$50M**; liquidity deep in the alt universe constrains size; BTC+ETH are ~65% of market cap [S8]. Kaiko: in Q2 2025 altcoin 2% market depth drawdowns reached up to **−31.3%** versus −18.05% for BTC [S7]. On Binance USDⓈ-M, shorting an alt does **not** require token borrow (the perp is the short), but it does require margin, carries funding and liquidation risk, and thin books mean exit slippage. Liquibit's interview describes funding arb across venues with up to ~6× leverage, liquidation risk on the short leg, and the need to trade only coins with several liquid venues [S12]. At our ~$10 clip, **capacity is not the binding constraint; per-trade friction and data quality are**.

### 3. Local data probe (new analysis, 2026-12-27)

Purpose: check whether cross-sectional momentum/reversal is visible in the repo's own CSVs before proposing hypotheses. This is a **screening probe, not a backtest**: no fees, no slippage, equal weighting, current-file universe (survivorship), and overlapping forward windows make the t-statistics optimistic.

Data used: 51 symbols with 1h CSVs (2020-01 to 2026-12; 44 end ~2026-09, 7 run to 2026-12), and 7 majors with 5m CSVs (BTC, ETH, BNB, SOL, XRP, ADA, DOGE; 2024-01 to 2026-08). Method: at each bar, cross-sectional Spearman rank IC between past k-bar return and forward h-bar return; universe restricted to symbols with rolling 24h quote volume ≥ $10M (mean 31.6 symbols/bar on 1h; 7 symbols on 5m); L/S20% = mean forward return of top 20% past-return winners minus bottom 20% losers (negative IC with negative L/S = reversal; positive L/S = momentum). Period: 2024-01-01 to 2025-12-31 for 1h.

| Panel | k (past) | h (forward) | Rank IC | t (daily-avg, overlapping) | L/S20% (bps) |
|---|---:|---:|---:|---:|---:|
| 1h raw | 1h | 1h | −0.0371 | −16.7 | −1.8 |
| 1h raw | 4h | 4h | −0.0236 | −6.0 | +1.1 |
| 1h raw | 24h | 24h | −0.0308 | −3.8 | +11.5 |
| 1h raw | 72h | 24h | −0.0497 | −5.4 | +8.1 |
| 1h raw | 168h | 24h | −0.0185 | −2.0 | +31.2 |
| 1h raw | 168h | 72h | +0.0073 | +0.6 | +105.6 |
| 1h residual vs BTC (30d β) | 24h | 24h | −0.0290 | −3.9 | +10.3 |
| 1h residual vs BTC (30d β) | 72h | 24h | −0.0425 | −4.9 | +12.9 |
| 1h residual vs BTC (30d β) | 168h | 72h | +0.0111 | +1.0 | +92.2 |
| 5m, 7 majors | 1 bar | 1 bar | −0.0308 | −32.7 | −0.5 |
| 5m, 7 majors | 12 bars | 12 bars | −0.0357 | −17.1 | −1.4 |
| 5m, 7 majors | 288 bars | 288 bars | +0.0046 | +0.5 | +20.2 |

Also: 5m cross-sectional standard deviation of returns averages **10.5 bps** (median 8.2, p90 18.9); BTC absolute 1h return averages 39.0 bps (median 23.5).

Reading the probe honestly:

1. **Short horizons show reversal, not momentum.** IC is negative for k = 1h–72h; winners underperform losers modestly. The L/S extremes are noisy and sometimes positive even when IC is negative (non-monotonic tails). There is no clean monotone cross-sectional momentum in this liquid sample; the positive 168h→72h L/S is not statistically distinguishable from zero (t ≈ 0.6–1.0) and is the kind of result that should be treated as a candidate, not a finding.
2. **Cost kills the fast version.** Our live fee is ~9.7 bps per round-trip position (fees only, from the 357-trade ledger) → ~19.4 bps for a two-leg long-short pair before slippage. 5m L/S spreads of 0.5–1.4 bps are 14–39× too small; 24h–72h spreads of 8–31 bps are below or barely at the pair cost. The only spread that clears cost is the 168h→72h tail, and it is statistically weak.
3. **Residualizing does not create momentum here.** Residual IC stays negative at 24h–72h and near zero at 168h→72h. This differs from the 8-coin weekly repo [S9]; possible reasons are our shorter holding horizons, 51-coin liquid universe, and 2024–2025 sample.
4. **Data limits the test.** Only 7 majors have 5m history; the 1h cross-section is roughly 30 liquid symbols and grows over 2024–2025 from newly listed alts. Any production feature needs a backfilled, point-in-time universe.

### 4. Decision: fit to our architecture

| Use case | Fit | Why |
|---|---|---|
| Replace the per-symbol 5m directional model | **No** | Cross-sectional evidence is at ≥1 day; 5m spreads (~1 bp) are far below two-leg cost (~19 bps); only 7 majors have 5m data. |
| Market-wide gate on longs (breadth / BTC-ETH dominance / dispersion / funding) | **Yes — first thing to test** | Directly targets the 31.2% long win rate vs 45.7% short; cheap; fits the existing scanner/bot contract; no paired-leg execution required. |
| Cross-sectional rank as scanner re-ranker or Score overlay | **Maybe** | One-position-per-bot already ranks candidates by Score and takes the top 12; a rank feature is a natural overlay, but it must be shown to add incremental net expectancy, not just reshuffle. |
| Separate market-neutral long-short sleeve (≥24h, top 50–100 perps) | **Best conceptual fit, higher cost** | Neutralizes BTC beta; uses rank/residual/funding signals; needs a paired-leg executor and history. Funding carry is the best-grounded component [S5]. |
| 5m cross-sectional reversal/momentum | **No** | Cost and data verdict above; our probe shows ~1 bp spreads. |
| Pairs/cointegration stat arb | **No (at 5m/1h)** | Fil & Kristoufek find underperformance [S4]; structural breaks and fees. |

**Answer to the lane question:** treat the market-wide signal as (1) a **risk gate** and (2) a **separate low-turnover relative-value sleeve**, not as a new per-symbol timing model. If only one thing is funded, fund the long-side breadth gate; it is the cheapest test with the clearest link to the observed loss.

---

## Formulas

Definitions use only information available at bar close t (all rolling windows end at t; forward returns are used only for labels/metrics). Let U_t be the eligible universe at t.

**Returns and dollar volume**
- r_i(t,h) = P_i(t) / P_i(t−h) − 1, with P_i the close of the last completed bar.
- DV_i(t) = Σ_{u=t−23h}^{t} quote_volume_i(u) (use 288 × 5m bars for a 24h sum on 5m data).
- Eligibility at t (point-in-time): DV_i(t) ≥ 10,000,000 USDT; at least 30 days (720 hourly bars) since first bar; price ≥ 0.001; not a stablecoin/pegged token; non-missing bars ≥ 90% over the last 7 days; universe = top 100 by 30-day median DV (or top 50 for a first test).

**Winsorising and cross-sectional normalisation**
- Clip x_i at its cross-sectional 1st and 99th percentiles (or median ± 3×1.4826×MAD).
- z_i = clip((x_i − median_j x_j) / (1.4826 × MAD_j x_j), −3, 3).
- Rank score: q_i = (rank_i − 1)/(N − 1) − 0.5 ∈ [−0.5, 0.5]; weights w_i = q_i / Σ_j |q_j| (dollar-neutral, gross 1 on each side). Missing feature → assign q_i = 0 (neutral), never drop the symbol from the cross-section silently.

**Cross-sectional momentum / reversal**
- MOM_i^{(k)} = q(r_i(t,k)), k ∈ {1h, 4h, 24h, 72h, 168h}.
- Composite: CSMOM_i = 0.2·MOM_i^{(1h)} + 0.3·MOM_i^{(4h)} + 0.5·MOM_i^{(24h)}. Reversal signal = −CSMOM_i.
- Residual momentum: over a rolling 720-bar (30-day) window, estimate r_i = α_i + β_i r_BTC + ε_i; β_i = Cov(r_i, r_BTC)/Var(r_BTC). RM_i^{(L)} = q(Σ_{u=t−L+1}^{t} ε_i(u)) with L = 168h (7 days) as the slow version; also compute with β_i to ETH.

**Breadth, dominance, dispersion**
- Breadth_24h(t) = (1/N) Σ_i 1[r_i(t,24h) > 0]; Breadth_1h analogous. Alternative trend breadth: share of eligible symbols with P_i(t) > SMA_24h,i(t).
- Dominance proxy (perp-only): DOM_BTCETH(t) = Σ_{i∈{BTC,ETH}} DV_i(t) / Σ_{j∈U} DV_j(t); relative-strength version: RS(t) = r_BTC(t,24h) − mean_j r_j(t,24h). Do not call this CoinGecko market-cap dominance.
- Dispersion: D(t) = std_j r_j(t,24h) (or MAD); use as a regime modulator (cross-sectional signals are expected to matter more when D is high).

**Lead-lag (positive-only diagnostic; not proposed for 5m)**
- Lag regression: r_i(t,1h) = α_i + Σ_{l=1..3} b_{i,l} r_BTC(t−l,1h) + ε_i; feature LEAD_i(t) = β_i · r_BTC(t−1,1h). Pooled event-time checks for BTC→alt Granger causality follow [S11].

**Funding / carry**
- Annualised funding: F_i(t) = f_i(t) × (24/interval_hours) × 365, where f_i(t) is the last settled rate and interval_hours = 8 (default), 4, or 1. For a first cross-section use the trailing 3-settlement average to avoid single-print spikes.
- Funding z: zF_i = z_i(F_i(t)). Carry signal C_i = −zF_i (short high-positive funding, long negative/low funding), dollar- and beta-neutralised against BTC.
- Funding dispersion: FD(t) = std_i F_i(t). Trade only if FD(t) exceeds a pre-registered floor.
- Perp basis (needs spot): basis_i(t) = (mark_i(t) − spot_i(t)) / spot_i(t); carry = basis annualised over the contract horizon.

**Cost hurdle and metrics**
- H_pair = c_roundtrip_long + c_roundtrip_short + s_long + s_short; baseline c = 9.7 bps per position, s = 5–15 bps per side stress; H_pair ≈ 19.4 bps + slippage. A signal is investable only if E[gross L/S] > H_pair with margin.
- Rank IC_t = Spearman(qpast_i(t), r_i(t,t+h)); IC_mean = mean_t IC_t; ICIR = mean_t(IC_t)/std_t(IC_t) × √(periods per year). Use daily-averaged ICs for t-stat inference; overlapping h-bar labels inflate t and must be block-bootstrapped or non-overlapped.
- Net long-short return per rebalance = mean(w_i r_i(t,t+h)) − turnover × cost_per_notional; turnover = Σ_i |w_i(t) − w_i(t−h)|.
- Gate metric: net expectancy per trade in R, win rate, PF, trade retention, on a strict 2026 holdout after 2022–2025 development.
- Sleeve metric: annualised net Sharpe after 2× cost stress, max drawdown, PBO (probability of backtest overfitting), deflated Sharpe, and capacity (slippage at size).

---

## Hypotheses

Each hypothesis is pre-registered for the E-series ledger; all are rejected unless the stated pass rule is met on untouched data.

### H1 — Market breadth gate removes the long-side bleed (cheapest, highest priority)
- **Statement:** Long entries in weak breadth (Breadth_24h below the bottom quartile of its own 1-year distribution and/or RS_BTC-ALT < 0) have materially worse net expectancy than long entries in strong breadth; suppressing longs in the weak state raises fleet net expectancy.
- **Deciding metric:** Conditional net expectancy in R per long trade by breadth quartile; overall net expectancy and PF before/after the gate; fraction of long trades retained; monotonicity across quartiles.
- **Pass/fail rule:** PASS if gated long expectancy improves by ≥ 0.05R with ≥ 40% of long trades retained and quartile ordering is monotone on the 2026 holdout (and direction agrees on the 2022–2025 development window); FAIL otherwise. A gate that only cuts sample size without improving per-trade expectancy is a fail.
- **Expected cost:** Low — 1–2 analyst-days; variables computable from existing 1h data; no new executor. Requires 1h history backfill for ~30–50 symbols (~1 day).

### H2 — 24h cross-sectional reversal on liquid perps is net positive after costs
- **Statement:** Long the bottom quintile and short the top quintile of 24h return among the top 100 liquid perps, rebalanced every 24h, earns a net long-short spread above H_pair.
- **Deciding metric:** Net daily L/S spread after 2× cost stress; rank IC (expect negative); net Sharpe; turnover; PBO.
- **Pass/fail rule:** PASS if net annualised Sharpe ≥ 1.0 after 2× cost stress, net expectancy per rebalance > 0 with lower 95% bootstrap bound > 0, ≥ 200 rebalances, and PBO < 0.5. FAIL if gross spread < 25 bps/day or net ≤ 0. (Local probe: gross 11.5 bps at 24h→24h with mixed tail sign, so a fail is the base case.)
- **Expected cost:** Medium — 3–5 days: backfill top-100 1h/5m klines, build point-in-time universe, purged walk-forward. Production sleeve not built until PASS.

### H3 — Residual momentum vs BTC (weekly/slow) survives net of costs
- **Statement:** Ranking top-50 liquid perps by 7-day residual return vs BTC (30-day rolling beta) and holding 3 days (or 14d/7d as a variant) earns positive net L/S spread after costs.
- **Deciding metric:** Rank IC of residual signal vs forward residual return; net L/S spread per rebalance; ICIR; net Sharpe; t-stat with block bootstrap; PBO.
- **Pass/fail rule:** PASS if mean IC ≥ 0.02 with t ≥ 2, net L/S ≥ 25 bps per 72h rebalance after 2× costs, ≥ 80 non-overlapping rebalances over 2022–2026, and positive net spread in the 2026 holdout. FAIL if IC ≤ 0 or net ≤ 0. (Local probe: +0.011 IC / +92 bps over 72h with t ≈ 1.0 — close, not sufficient.)
- **Expected cost:** Medium — 3–4 days; beta estimation and backfill. Needs at least 40 symbols with 1-year+ history; our 1h store has ~31 liquid symbols, so backfill to top 50–100 is required.

### H4 — Funding carry / dispersion is a tradeable market-neutral sleeve
- **Statement:** Within top-50 perps, short the highest-funding quartile and long the lowest/negative-funding quartile (beta-neutral to BTC), rebalanced daily or at funding events, captures funding plus convergence net of costs.
- **Deciding metric:** Net return = funding received/paid + price P&L − fees − slippage; funding dispersion FD(t); net annualised Sharpe; max drawdown; net exposure vs BTC; turnover.
- **Pass/fail rule:** PASS if net annualised Sharpe ≥ 1.0 on 2025–2026 out-of-sample after 2× cost stress, positive net return in at least 2 of 3 volatility regimes, max drawdown < 15%, and funding data coverage ≥ 30 symbols. FAIL if net funding carry is offset by price P&L/spread or coverage is insufficient.
- **Expected cost:** High — 4–7 days analysis plus a new paired-leg executor and funding-accrual accounting if it proceeds (1–2 weeks engineering); funding history backfill via existing `fetch_funding_history`; spot prices needed for basis confirmation.

### H5 — Cross-sectional rank improves scanner selection as an overlay
- **Statement:** Adding a cross-sectional rank score (CSMOM/reversal or residual strength) to the existing model Score, or using it as a tie-breaker among the top `ScannerCandidateDepth` = 12 candidates, raises net expectancy per trade at the same trade count.
- **Deciding metric:** Incremental net expectancy (filtered/reranked minus baseline) in R; win rate; PF; monotonicity of outcome across cross-sectional rank quintiles; Δ on 2026 holdout; stability by month.
- **Pass/fail rule:** PASS if Δ net expectancy ≥ +0.05R on holdout with the same number of trades and monotone quintile ordering in both development and holdout. FAIL if Δ ≤ 0, or if gains come only from dropping trades (that is H1/H2, not ranking).
- **Expected cost:** Low–medium — 2–3 days offline replay/scanner backtest; production change is one score field and config (not authorised by this memo).

---

## Implementation notes

All notes are design guidance; none of this was implemented (read-only task).

1. **Where it plugs in today.**
   - `MarketScannerService` produces shared `ScannerSignal` rows with `Score`; bots read them in `BotTickExecutor`: filter `Interval == bot.Interval`, `Score >= ScannerMinimumScore` (0.05 in Development), optional `AllowedSymbols`, `bot.StrategyKey == "model"`, order by `Score` desc then `CreatedAt`, take `ScannerCandidateDepth` (12), then multiply by fleet-memory multiplier. A cross-sectional feature belongs in the scanner pass (all symbols must be scored in the same pass before ranking), stored on the signal row and combined into `Score` only after H5 passes.
   - `ScannerMinimumScore` is a single global threshold; a long-side breadth gate can be applied per direction before insertion or at claim time (the proposal already carries direction/levels). Shorts are left unchanged (they are the profitable side today).
2. **One-position-per-bot constraint.** A paired long-short sleeve cannot be expressed as one ordinary bot position. Options: (a) two bots, one per leg, coordinated by a pairing key with atomic claim semantics; (b) a new executor mode/strategy key that writes two legs and nets exposure in the risk layer. Do not attempt to fake neutrality by opening two uncorrelated bots at different times — the legs drift and funding is not netted. This requires explicit authorisation and tests; capital required is ~2× current per-trade notional per pair.
3. **Data to acquire before any test.**
   - Top 100–150 USDⓈ-M symbols: 1h and (for execution research) 5m klines from Binance public archives/API; existing `data.py` already has funding fetch (`GET /fapi/v1/fundingRate`) and open-interest fetch; OI history is short, so don't depend on it.
   - Spot klines (`/api/v3/klines`) for basis and carry; not present in `signal-ml/data`.
   - Point-in-time symbol listing/delisting metadata to avoid survivorship bias. The current 51 1h CSVs are a surviving subset; 44 end around 2026-09 and 7 run to 2026-12.
   - Funding today exists for 7 major symbols only; extend to the liquid top 50 before H4.
4. **Universe hygiene (50–450 perps input).**
   - Reconstitute the universe daily using trailing 30-day median dollar volume; do not use same-day volume (lookahead). Top 100 is a practical start; our probe found ~31 symbols clearing $10M/24h in 2024–2025, so a $10M floor would shrink the cross-section too far today. Either lower the floor to ~$2–5M/24h for the 50-symbol test or backfill more symbols; report the chosen rule with the result.
   - Require min 30 days of history for features (not for inclusion in volume ranking), min 90% complete bars over the last 7 days, price ≥ 0.001 (avoid tick rounding), and exclude stablecoins/pegged tokens. Never backfill a symbol into a historical cross-section before its listing date.
   - Winsorise at 1st/99th percentiles cross-sectionally and clip z-scores at ±3; rank-normalise to [−0.5, 0.5] so one thin alt cannot dominate. Neutral-fill missing features with 0 rank, not deletion.
5. **Feature block to build (minimal first pass).**
   - 1h/4h/24h/72h/168h cross-sectional returns ranks; residual momentum vs BTC (30d rolling beta) at 24h/72h/168h; beta to BTC and ETH; idio-vol; 24h dollar volume; bid-ask proxy if available.
   - Market state: Breadth_24h, Breadth_1h, dispersion D, DOM_BTCETH (volume share), BTC 24h return, funding dispersion (when available), funding z-score per symbol.
   - All computed on closed bars only; shift by one bar to be safe against exchange timestamp alignment.
6. **Execution and cost model.**
   - Measured live fee ≈ 9.7 bps/round-trip position (fee only). Add half-spread and slippage per side; stress at 2× and 3× fees. For alts with 2% depth drawdowns up to −31% in stress [S7], assume worse fills than BTC/ETH.
   - Sleeve holding period ≥24h (ideally 3–7 days); rebalance at a fixed UTC time away from the top-of-hour funding prints; use limit/post-only where possible but account for adverse selection. Track funding accrual daily; funding can flip sign and a short can pay.
   - Cap per-symbol notional at a small fraction of 24h volume; cap total gross and per-side exposure in the risk layer; enforce a kill switch on drawdown and on funding-data staleness.
7. **Evaluation protocol.**
   - Pre-register the exact universe rule, feature windows, rebalance time, cost model and pass/fail before looking at 2026. Purged + embargoed walk-forward; final untouched holdout 2026; report PBO/deflated Sharpe given 14 prior rejects (E0–E13). A PASS on a single metric is not a pass; require the direction to agree across development and holdout.
   - For gates, report both per-trade expectancy and total P&L, so a gate that simply avoids trading is not mistaken for alpha.

---

## Risks and open questions

- **Survivorship and coverage.** The 51 1h CSVs are survivors; newly listed 2024–2025 alts dominate the liquid cross-section, and 2026 data is truncated (44 files end ~September). Any cross-sectional result from them overstates live opportunity.
- **Cost uncertainty.** The 9.7 bps figure is fee-only from the 357-trade fleet ledger; real alt slippage, spreads, and funding may be materially worse. We do not have live spread data in the repo. Break-even holding period per symbol is unknown and should be measured before sizing any sleeve.
- **Only 7 majors have 5m and only 7 have funding.** No spot data, no historical OI/long-short ratio/liquidations, no order-book snapshots. Basis carry cannot be computed from current files; funding dispersion across 7 symbols is too narrow to test H4.
- **Horizon mismatch.** Published cross-sectional momentum is weekly and large-cap [S1][S3]; our architecture is 5-minute and alt-heavy. A 1–7 day sleeve is a different product from the current bots, requiring separate risk limits, funding accounting, and monitoring, not a tweak to the 5m model.
- **Multiple-testing history.** E0–E13 already rejected 14 hypotheses. Five new hypotheses add to the selection burden; without pre-registration and PBO/deflated-Sharpe gates, any positive cell is likely noise.
- **Market-neutral is not risk-free.** Beta estimates are unstable; alt betas go to ~1 in stress; long-short spreads can lose on liquidity/basis even when delta-neutral. Short-leg liquidation in a sharp alt rally is the classic failure mode [S12]; cross-venue collateral adds counterparty risk.
- **Funding and shorting constraints.** Funding settles at intervals, is capped, and can turn sharply negative; hourly settlement at the cap (since May 2025) means a short can pay more frequently. On Binance perps shorting does not need token borrow, but margin, liquidation, and exchange rules do bind; some alts may have insufficient depth to build a neutral pair at all.
- **Lead-lag is not harvestable here.** The BTC→alt delay [S11] is a microstructure/latency effect; our 5m bar + REST polling cannot compete, and acting on it with market orders would pay spread on the slowest, thinnest names.
- **Open questions to resolve before E14+:** (1) Does breadth add information beyond BTC's own 24h return, or is it redundant? (2) What is the realistic all-in cost per alt round trip (fee + spread + slippage + funding) measured from live fills rather than testnet? (3) Can the executor support paired legs without breaking one-position-per-bot accounting and risk caps? (4) Is there any cross-sectional signal in the 7 majors at 1h–24h with a holding period long enough to clear costs? (5) What universe floor keeps ≥50 symbols throughout 2022–2026 without survivorship bias?
