# L04 — Market regime, session/time-of-day, and volatility-targeting gates for 5-minute crypto perpetual trading

**Date:** 2026-12-27 (Asia/Tehran) · **Lane:** L04 · **Status:** research memo only — no code, config, model, or data changes
**Read-only scope:** `/home/sudoix/Desktop/project/crypto-signal`. No trainings, containers, git writes or installs.
**Inputs read:** `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`; `research_lab/ASSESSMENT.md`; `research_lab/experiments/E0, E3, E4, E5, E7, E8, E10, E12_RESULT.md`; `src/signal-ml/data` (7 symbols with 5m CSVs, 35 with 1h, funding CSVs).

**Local measurement caveat:** all numbers labelled "local" are descriptive statistics computed read-only on 7 major-pair 5m CSVs (2024-01-01 → 2026-08-26, ~279k bars/symbol, ~1.95M bars). They use no model scores, no fees, no execution simulation. They are priors and sanity checks, not an edge.

**Bottom line:**
- At 5m the cost arithmetic is the dominant wall: with median 14-bar ATR ≈ 0.236% and observed fleet fee ≈ 9.7 bps round-trip, one stop-distance (1R ≈ 1.0 ATR) costs **0.42R**; at a conservative 14 bps all-in it is **0.59R**. US-hours bars (14–20 UTC) have ~1.35× the ATR of Asia (0.285% vs 0.212%), cutting cost/R to ~0.35–0.49R; Asia is the worst window (~0.47–0.66R).
- Volatility clusters strongly at 5m (ACF of |r| = 0.281 at lag 1, 0.099 at 288 bars; daily-vol AR(1) corr = 0.516), so volatility state is easy to forecast. Direction is not: local sign-continuation is 48–50% in every vol and efficiency-ratio bucket; VR(6)=0.934, VR(12)=0.899, VR(36)=0.893.
- Regime gates on the existing model have already failed four times: E5 (4-bucket vol × trend at 15m, every bucket negative), E7 (high-predicted-range filter worsened P&L), E10 (skip top-range q90/q95, best +0.011 ATR, still −0.27), E12 (range-proportional sizing, worse risk-adjusted). **Do not re-run "skip high predicted range" or "vol-size by range" as new work.**
- The untested angles with external support are **session/time-of-day** and **funding-timestamp proximity** (plus a cost-driven **low-volatility** off-switch). Volatility targeting is risk management, not alpha; it can only be evaluated after a strategy has positive gross expectancy.

---

## Sources

All external pages retrieved **2026-12-27** (Asia/Tehran). Gaps are recorded at the end of this section.

| # | Title | URL | Type | Retrieved |
|---|-------|-----|------|-----------|
| S1 | Hansen, Kim, Kimbrough (2021/2024), *Periodicity in Cryptocurrency Volatility and Liquidity* (arXiv:2109.12142; J. Financial Econometrics 22(1):224, 2024) | https://arxiv.org/abs/2109.12142 | Working paper / peer-reviewed | 2026-12-27 |
| S2 | Brauneis, Mestel, Theissen (2024), *The crypto world trades at tea time: intraday evidence from centralized exchanges across the globe*, Review of Quantitative Finance and Accounting | https://link.springer.com/article/10.1007/s11156-024-01304-1 | Peer-reviewed (abstract via Crossref) | 2026-12-27 |
| S3 | Aldhahi (2026), *Bitcoin on Wall Street Time: Natural Experiments on the Institutionalization of a 24/7 Market*, J. Risk Financial Manag. 19(9):707 | https://www.mdpi.com/1911-8074/19/9/707 | Peer-reviewed | 2026-12-27 |
| S4 | Ardia, Bluteau, Rüede (2019), *Regime changes in Bitcoin GARCH volatility dynamics*, Finance Research Letters 29:266–271 | https://www.sciencedirect.com/science/article/pii/S1544612318303970 | Peer-reviewed (abstract via RePEc) | 2026-12-27 |
| S5 | Harvey, Hoyle, Korgaonkar, Rattray, Sargaison, Van Hemert (2018), *The Impact of Volatility Targeting*, J. Portfolio Management 45(1):14–33 | https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf | Peer-reviewed / practitioner | 2026-12-27 |
| S6 | Moreira, Muir (2017), *Volatility-Managed Portfolios*, Journal of Finance 72(4) | https://doi.org/10.1111/jofi.12513 | Peer-reviewed (abstract via Crossref) | 2026-12-27 |
| S7 | De Sousa Filho, Silva, Bertella, Brigatti (2020), *The leverage effect and other stylized facts displayed by Bitcoin returns* (arXiv:2004.05870) | https://arxiv.org/abs/2004.05870 | Preprint | 2026-12-27 |
| S8 | Adams, MacKay (2007), *Bayesian Online Changepoint Detection* (arXiv:0710.3742) | https://arxiv.org/abs/0710.3742 | Preprint (method) | 2026-12-27 |
| S9 | Lo, MacKinlay (1988), *Stock Market Prices Do Not Follow Random Walks: Evidence from a Simple Specification Test*, Review of Financial Studies 1(1):41–66 | https://doi.org/10.1093/rfs/1.1.41 | Peer-reviewed (method) | 2026-12-27 |
| S10 | Bailey, López de Prado (2014), *The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality*, J. Portfolio Management 40(5) | http://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf | Peer-reviewed (method) | 2026-12-27 |
| S11 | Binance USDⓈ-M Futures API, `GET /fapi/v1/fundingRate` (live query for BTCUSDT) | https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=5 | Exchange API (primary) | 2026-12-27 |
| S12 | QuantPedia (2022), *Periodicity in Cryptocurrencies – Recurrent Patterns in Volatility and Volume* (summary of Hansen, Kim, Kimbrough) | https://quantpedia.com/periodicity-in-cryptocurrencies-recurrent-patterns-in-volatility-and-volume/ | Secondary summary | 2026-12-27 |

**Local evidence used (not counted as external sources):** `src/signal-ml/data/{BTC,ETH,SOL,BNB,XRP,ADA,DOGE}USDT_5m.csv`; `*_funding.csv`; prior experiment results E0/E3/E4/E5/E7/E8/E10/E12; brief tables (357 closed trades, 38.7% win rate, −0.069 USDT/trade; main bot 41% win, realised win 0.67R vs loss 0.96R, expectancy −0.29R).

**Retrieval gaps and substitutions:**
- Binance FAQ/help pages (`/en/support/faq/detail/360033525031`) returned HTTP 202 with empty body through both direct and SOCKS5 proxy; Exchange API was used instead as the primary source for funding timestamps. The API response confirmed `fundingTime` at 8-hour spacing; local funding CSVs show {00:00, 08:00, 16:00} UTC cadence (SOL has 6,597 rows, including a small early cluster of off-cadence timestamps).
- SSRN pages were blocked by bot protection; ScienceDirect and JFEC full texts were paywalled; their abstracts were obtained via RePEc/Crossref/arXiv. The Springer article page returned a redirect stub; abstract obtained through Crossref.
- No peer-reviewed paper found that tests regime/session gates on **5-minute** crypto perpetual data specifically. Most regime evidence is daily (S4) or hourly (S1–S3); statements about 5m are extrapolations or local measurements.

---

## Findings

### 1. Regime detection on 5m crypto: cheap vs research-only

**What the local 5m data shows**
- Volatility is highly persistent and forecastable: ACF of |5m return| = 0.281 (lag 1), 0.213 (lag 3), 0.169 (lag 12 = 1h), 0.099 (lag 288 = 1 day); correlation of consecutive daily realized vols = 0.516.
- Direction is close to a coin flip and slightly mean-reverting: 6-bar sign continuation = 49.0% overall; variance ratios VR(2)=1.019, VR(6)=0.934, VR(12)=0.899, VR(36)=0.893 (Lo–MacKinlay VR<1 means mean reversion). Forward 30m signed momentum after the last bar is negative in every vol tercile and every efficiency-ratio quartile.
- Efficiency ratio (ER) does **not** isolate continuation: sign continuation by ER quartile Q1→Q4 = 50.1%, 49.9%, 49.3%, **48.1%**; mean signed 30m forward return = −0.14, −0.23, −0.25, **−0.90 bps**. Higher ER at 5m is followed by slightly more reversal, not trend.
- Volatility terciles: mean 30m absolute forward move rises 22.8 → 32.6 → 51.7 bps from low to high vol, but sign continuation stays 49.0–49.6%. Vol regime predicts **magnitude**, not **direction** — same conclusion as E7's range study.

**Production-realistic (compute at every closed 5m bar from OHLCV only)**
- Causal EWMA volatility and trailing percentile (O(1) update per bar).
- Realized variance over a rolling window (e.g., 288 bars = 1 day).
- ATR(14) (Wilder) for cost/R and bracket geometry.
- Efficiency ratio over 12–48 bars; ADX(14) — cheap but with weak prior (see above).
- Boolean "vol regime" from percentile bands; "session" from UTC timestamp; "funding proximity" from next funding time.

**Research-only or monitoring-only (do not wire into entry logic before validation)**
- Markov-switching GARCH / HMM: S4 finds strong evidence of regime changes in Bitcoin GARCH and better 1-day VaR than single-regime GARCH, but fitting/state inference is slow, labels are unstable at 5m, and it is estimated on daily data. Use at hourly/daily for monitoring or model-risk, not as a 5m gate.
- Hurst exponent: window- and estimator-sensitive; on short bars it is dominated by microstructure noise. Research-only.
- Variance-ratio and BOCPD/CUSUM change-point tests (S8, S9): useful for drift detection on hourly/daily aggregates; 5m change-point alarms fire on noise and create look-ahead temptation. Monitoring-only.
- Any learned regime classifier (HMM/LSTM on regimes) adds parameters and overfitting risk with no 5m evidence. Deprioritise.

**Prior evidence in this repo:** E5 already tested a 4-bucket (vol × trend) regime-conditioning on the 15m model; every bucket was negative and the gate died at selection. Treat "regime conditioning finds edge" as a **low-probability hypothesis**, not the default.

### 2. Time-of-day, sessions, and funding timestamps

**Local hourly profile (UTC, 7 majors, normalized by symbol mean, 2024–2026)**
- Absolute 5m return peaks at 14:00–16:00 UTC: 1.388×, 1.313×, 1.222× mean; trough at 04:00–11:00 UTC: 0.826×–0.868×. Quote-volume peaks at 14:00 (1.70×) and 15:00 (1.63×); lowest around 04:00–05:00 (0.81–0.83×).
- 14-bar ATR% median by session: Asia 00–07 UTC 0.212%, Europe 08–13 0.214%, US 14–20 **0.285%**, Late 21–23 0.216%. Peak hour 15:00 = 0.344%; low hour 05:00 = 0.192%.
- Day-of-week: Monday highest (abs return 1.124×, volume 1.269×); Saturday lowest (0.759×/0.768×); Sunday volatility 0.834× but volume 1.167×. With only one 2.6-year sample and 7 symbols, day-of-week is weak and easy to overfit (168 hour×day cells).

**External evidence**
- S2 (1,940 pairs, 38 exchanges across 5 continents): trading activity, volatility and illiquidity all peak **16:00–17:00 UTC** ("UK tea time"); patterns are remarkably similar across exchanges, time zones and pairs despite 24/7 trading.
- S1 (abstract; within-hour detail per S12): systematic day-of-week, hour-of-day and within-hour patterns in BTC/ETH volatility and volume, stronger in recent years, linked to algorithmic trading and **funding times**; volatility bursts at the first minute of the hour, after 15/30/45 minutes, and every 5 minutes.
- S3 (Kraken hourly BTC, 2016–2025): intraday volatility migrated toward US hours; when US clocks change, the UTC peak shifts by one hour; on NYSE holidays the US-hours share of realized variance drops 13.9 percentage points; structural break around Nov 2021. This makes a fixed UTC session rule time-varying and DST-sensitive.
- S11 plus local funding CSVs: Binance USDⓈ-M funding is at 00:00, 08:00, 16:00 UTC for the majors studied (8h intervals). Some newer/smaller symbols use 4h intervals; always read the symbol's funding interval instead of hardcoding 8h.

**Funding-proximity local observation (descriptive, no costs, pooled 7 majors)**
- 5m bar at funding timestamp: mean |r| = 17.65 bps vs 15.19 bps in a matched non-funding sample (+16%); median 11.82 bps.
- 30m return before funding: mean signed +0.67 bps (n=20,302 events; unconditional 30m mean +0.20 bps); 30m after: +0.20 bps — no excess directional drift after funding and only a small pre-funding drift.
- However, the 30m pre→post return correlation is **+0.067** around funding vs **−0.053** at other times (n=336,980): the usual short-horizon reversal flips to slight continuation across funding. Difference is >10 standard errors, but events are clustered by day/symbol and the mean difference is tiny in bps; treat as a hypothesis, not a trading rule.
- Mechanisms are plausible (settlement flows, algo bursts, S1 funding-time periodicity), but magnitude is small relative to 10–14 bps round-trip cost. A funding gate can only be justified as a **short-window risk-off** filter, not as a directional alpha.

**Session implication:** the US-hours window improves the cost/R ratio by ~25–30% relative to Asia because ATR is higher, and it has more liquidity (lower implied spread/slippage). It does **not** by itself create directional edge: sign continuation is ~48–49% in every session block (Asia 48.9%, Europe 48.8%, US 48.3%, Late 48.4%) and forward 30m follow-through is −0.03 bps in US, −0.45 bps Europe, +0.10 bps Asia. A session gate is therefore a cost-geometry and activity filter; it cannot turn a 38.7% win-rate model into a profitable one unless the model conditional on that window has positive rank skill.

### 3. Volatility targeting and scaling

**Standard definition**
- Target a constant portfolio volatility (e.g., σ_target annualized) by scaling exposure: `w_t = clip(σ_target / σ̂_t, w_min, w_max)` applied to a base position, where σ̂_t is a causal forecast from returns through bar t−1. In risk-budget form, size = risk_budget / (k_SL × ATR_t × price), which makes 1R constant per trade.
- Requires a causal volatility forecast (EWMA/RV/GARCH) and a cap to avoid leverage spikes; rebalancing frequency and turnover matter.

**Documented effects and mechanism**
- S5 (60+ assets, data from 1926): volatility scaling raises Sharpe for **risk assets** (US equities 0.40 → 0.48–0.51) mainly via the leverage effect — volatility rises after negative returns, so scaling down introduces momentum-like exposure. It reduces extreme returns and volatility-of-volatility. For bonds, currencies and commodities the Sharpe effect is negligible.
- S6: volatility-managed portfolios produce large alphas and higher Sharpe for market, value, momentum, profitability, investment factors and currency carry because volatility changes are not fully offset by proportional expected-return changes.
- S7: Bitcoin intraday 2013–2020 displays a leverage effect, heavy tails and regime shifts, but regime behavior differs across subperiods. Crypto's leverage effect is not guaranteed to be stable (crashes and short squeezes can produce positive return–volatility co-movement), so the S5 mechanism cannot be assumed without testing. Even where volatility is forecastable (local ACF/daily persistence above), forecastability of risk is **not** alpha.
- No source found that establishes volatility targeting as a Sharpe improver in 5m crypto perps; the evidence is daily equities/factors. This is an open empirical question.

**Why E10 and E12 were rejected (do not repeat)**
- E10: HGB range regressor (1h/24 candles) gating entries; best cell (floor 0.50, skip top range q90) improved expectancy by **+0.011 ATR** (still −0.272 ATR/trade), range skill only +3.7% MAE at 1h vs +12.2% at 15m. Declared gate (beat ungated on expectancy and PF, ≥200 trades) not met.
- E12: range-proportional sizing `clip(pred_range/dev_median, 0.5, 2.0)`; flat vs vol-sized at floor 0.40: expectancy −0.3071 vs −0.3370 ATR; risk-adjusted (exp/σ) −0.247 vs −0.255; maxDD 20,347 vs 21,480. Gate not met at either floor.
- E7: high predicted range selects whipsaw candles (SL 50%, TP 41% when filtered); range is symmetric magnitude with no sign, and a symmetric bracket cannot extract asymmetric payoff from it.
- E5: vol × trend regime calibration all negative. Combined with E10/E12, the repo has already falsified the obvious "vol regime = filter/size" family on the incumbent. Any new vol-regime work must be framed as a **low-vol cost-ratio off-switch** on 5m with a predeclared one-sided test, not a redo of range gates.

### 4. Concrete gate designs and minimal outcome metrics

**Design candidates (all evaluated on the same 5m trade ledger to be built once for the follow-up experiment, identical bracket and cost assumptions; gates only switch trades on/off or scale risk, never change direction)**

| Gate | Predeclared rule (boolean / feature) | Rationale | Prior after E5/E7/E10/E12 |
|---|---|---|---|
| G1 Session (US hours) | `allow = (13 <= utc_hour < 20)`; optionally `14 <= utc_hour < 19` | ATR% ~1.35× Asia; cost/R ~0.35–0.49 vs 0.47–0.66; highest liquidity | Low-medium (untested on 5m) |
| G2 Low-vol off-switch | `allow = pct_rank(EWMA_vol_t, 8640 bars) >= 0.20` (skip bottom quintile) | Avoids states where cost/R is highest and bracket distance is smallest | Low (E5 low-vol buckets were negative; cost logic is new) |
| G3 Funding proximity | `allow = not (t_next_funding - t <= 15m or t - t_funding <= 15m)`; evaluate ±15m and ±30m separately | Funding bar volatility +16%; pre/post correlation sign flip; settlement flow noise | Low-medium (descriptive only) |
| G4 Trend/range (negative control) | `allow = ER_12 >= q75 OR ADX_14 >= 25` | Tests the common claim that trend regimes help; local continuation ≤50% in high ER | Very low; predeclared falsification |
| G5 Vol-target sizing | `size_t = clip(sigma_target / sigma_hat_t, 0.5, 2.0) × base`; only if un-gated strategy has positive gross expectancy | Standard risk management (S5/S6); not a gate and not an alpha source | Do not test on current zero-edge model |

**Minimal outcome metrics that would justify a gate**
- **Net expectancy per trade in R** after all fees, slippage and funding (R = initial stop distance = k_SL × ATR). Primary metric.
- **Win rate with realised asymmetry**: keep both raw win rate and realised avg win/avg loss in R; current fleet breakeven win rate is **~59–61%** (main bot 0.67R win / 0.96R loss → 58.9%; fleet USDT 0.121/0.188 → 60.8%). A gate that raises win rate but not expectancy/R is not enough.
- **Trade count retained** and absolute count per arm; require ≥200 trades total and ≥30 per symbol or per subperiod before believing a cell (the E0/E3/E4 small-sample trap).
- **Cost/R** (round-trip cost ÷ stop distance) and **outcome mix** (TP/SL/time/other), plus PF and max drawdown on exposure-normalised equity.
- **Consistency**: sign of effect in both chronological halves of the holdout and across ≥4 of 7 symbols; block-bootstrap 95% CI (resample by day) for the lift.
- **Statistical power**: with σ≈1R, a two-arm comparison detecting Δ=0.15R at 80% power needs ~700 trades per arm; a paired gate-vs-no-gate test on the same signals needs ~350 pairs. The live sample (357 trades, one period) can only detect very large effects; historical multi-symbol simulation and paper trading are mandatory. Numbers computed from standard normal power formula: `n = 2(z_0.975 + z_0.80)^2 σ² / Δ²`.

### 5. Keeping the filter from becoming a fitting exercise

- **Predeclare one primary hypothesis and one threshold per gate family** before touching the holdout. Write the rule, the metric, the pass/fail threshold and the expected sign in advance; freeze config hash. Report every cell tried, including failures (ledger convention already used in `research_lab/experiments/LEDGER.json`).
- **Time-based out-of-sample**: development 2024-01-01 → 2025-12-31; holdout 2026-01-01 → 2026-08-26, never used to choose thresholds. Purge/embargo at split boundaries at least the maximum label horizon (24 × 5m = 2h) to avoid overlap leakage. If using walk-forward, step forward and re-estimate only on past data.
- **Do not scan 24 hours × 7 weekdays.** Restrict to the two predeclared windows supported by external evidence (US 13–20 UTC; funding ±15m). The search space size must be reported; adjust with Deflated Sharpe Ratio (S10) or Holm/Bonferroni over the actual number of gates/cells. A DSR computed on the family, not just the winner, is required for any promotion.
- **Cross-sectional validation**: calibrate thresholds on a subset of symbols (e.g., 4 majors) and test on the remaining 3; or calibrate on BTC/ETH and test on SOL/BNB/XRP/ADA/DOGE. A gate that only works on the calibration symbols is rejected.
- **Paired evaluation**: apply each gate to the same base signals and compare outcome differences; this removes signal-selection variance and is the largest power gain available.
- **Falsification first**: include G4 (trend gate) as a negative control; if the negative control "passes", inspect for leakage/multiple testing before celebrating.
- **No tuning after holdout**: if fail, record REJECT and stop; do not iteratively adjust thresholds on the same holdout (E10 was already a near-miss at +0.011 ATR; a re-tune would be pure overfitting).

---

## Formulas

All indicators computed at bar close t using data through t (and executed at t+1 open) to avoid look-ahead.

- Log return: `r_t = ln(C_t / C_{t-1})`.
- Realized variance over n bars: `RV_t^(n) = (1/n) Σ_{i=0}^{n-1} r_{t-i}^2`; annualized vol: `σ_t = sqrt(RV_t^(n) × BARS_PER_YEAR)` with `BARS_PER_YEAR = 365 × 288 = 105,120` for 5m. (For n=288, i.e. one day, `σ_t = sqrt(n × RV_t^(n) × 365)`.)
- EWMA variance: `σ²_t = λ σ²_{t-1} + (1 - λ) r_t²`, `λ = 0.5^(1/H)`; H=288 bars → λ = 0.997595. (Forecast for next bar uses σ²_t.)
- Volatility percentile: `p_t = rank(σ_t in {σ_{t-W+1..t}}) / W`, e.g., W = 30 days × 288 = 8,640 bars.
- Standard volatility-target weight: `w_t = clip(σ_target / σ̂_t, w_min, w_max)`; portfolio return `r^port_t = w_{t-1} × r_t`.
- Risk-budget size (constant 1R): `qty_t = Risk_budget_USDT / (k_SL × ATR_t × P_t)`; if `Risk_budget = 1R` in price terms, `1R = k_SL × ATR_t`.
- ATR (Wilder, n=14): `TR_t = max(H_t - L_t, |H_t - C_{t-1}|, |L_t - C_{t-1}|)`; `ATR_t = ATR_{t-1} + (TR_t - ATR_{t-1}) / n`.
- Cost in R: `C_R = (2 × (fee_bps + slip_bps)) / (k_SL × ATR_bps)` where `ATR_bps = 10,000 × ATR_t / P_t`. Example: fee+slip = 7 bps/side → 14 bps round trip; ATR = 0.236% = 23.6 bps; k_SL=1.0 → `C_R = 14/23.6 = 0.59R`.
- Realised expectancy in R: `E[R] = p × W_R - (1-p) × L_R` (costs embedded in realised W_R/L_R; otherwise subtract `C_R` from the weighted return).
- Breakeven win rate with asymmetric realised outcomes: `p* = L_R / (W_R + L_R)`. With W_R=0.67, L_R=0.96: `p* = 0.96/(0.67+0.96) = 0.589`.
- Variance ratio (Lo–MacKinlay, S9): `VR(k) = Var(r_t^(k)) / (k × Var(r_t))`, `r_t^(k) = Σ_{i=0}^{k-1} r_{t+i}`; VR<1 mean reversion, VR>1 trend.
- Efficiency ratio: `ER_t = |C_t - C_{t-n}| / Σ_{i=0}^{n-1} |C_{t-i} - C_{t-i-1}|` (n=12).
- CUSUM (monitoring): `S_t = max(0, S_{t-1} + (z_t - μ0 - k))`; alarm when `S_t > h` (z_t standardized return/vol feature).
- Gate `allow_t` is a boolean; any continuous feature can be written as `allow_t = 1[feature_t in [lo, hi]]`, with `lo/hi` frozen pre-holdout.
- Sample size for detecting edge Δ in R: `n_per_arm ≈ 2 (z_{1-α/2} + z_{1-β})² σ² / Δ²`; Δ=0.15, σ=1, α=0.05, β=0.20 → ≈698/arm.

---

## Hypotheses

All hypotheses are evaluated on the **same 5m trade ledger to be built for the follow-up experiment** (7 majors, 2024-01→2026-08), with dev period 2024-01→2025-12 and strict holdout 2026-01→2026-08, after-cost `E[R]`, paired gate-vs-no-gate differences, and block-bootstrap CIs by day. Thresholds are frozen before holdout.

### H1 — US-session gate (time-of-day filter)
- **Statement:** Restricting 5m entries to 13:00–20:00 UTC improves net expectancy per trade in R versus the all-hours baseline, because higher ATR and liquidity reduce cost/R and execution slippage.
- **Deciding metric:** OOS net `E[R]` difference (paired), cost/R, win rate, trade count retained.
- **Pass/fail rule:** PASS iff paired lift ≥ +0.10R with day-block 95% CI lower bound > 0, retained ≥ 25% of baseline trades and ≥ 200 trades, and no symbol has a >0.20R negative deterioration; FAIL otherwise (record REJECT).
- **Expected cost:** Low — one boolean over existing timestamps; ~1–2 hours compute, no new data.
- **Prior:** Low-medium; E5 did not test sessions, but local session sign-continuation is not higher (~48.3%) so only the cost/R channel is credible.

### H2 — Funding-timestamp proximity gate
- **Statement:** New entries within a predeclared window around funding (test ±15m; confirm with ±30m) are hostile, so suppressing them improves net `E[R]`; the alternative directional test is that 30m post-funding continuation exceeds 30m pre-funding after costs.
- **Deciding metric:** Event-window vs matched non-event net `E[R]`, trade count retained, pre/post 30m correlation and mean return in bps.
- **Pass/fail rule:** PASS iff blocking the window yields paired lift ≥ +0.05R with 95% CI > 0 and retains ≥ 80% of trades (or, for the directional variant, net mean post-funding continuation > 10 bps after costs with CI > 0); FAIL otherwise. Use each symbol's actual funding interval from the exchange API; do not assume 8h.
- **Expected cost:** Very low — join on funding timestamps (local CSVs already exist); <1 hour compute.
- **Prior:** Low-medium; local +16% funding-bar vol and +0.067 vs −0.053 pre/post correlation are suggestive but small and pooled.

### H3 — Low-volatility off-switch (cost-ratio gate)
- **Statement:** Skipping the bottom quintile of causal EWMA volatility (which has the smallest ATR and therefore the highest cost/R) improves net expectancy and cost/R relative to the all-hours baseline; this is distinct from E10/E12's high-range filters and E5's four-bucket calibration.
- **Deciding metric:** OOS innovation in `E[R]`, average cost/R, trade count retained and average trade duration.
- **Pass/fail rule:** PASS iff paired lift ≥ +0.08R with 95% CI > 0, retained ≥ 40% of trades (≥200 trades), and the improvement survives removing the highest and lowest cost symbols; FAIL otherwise and close the vol-regime gate family for 5m.
- **Expected cost:** Low — EWMA + percentile, one threshold; ~2 hours.
- **Prior:** Low; E5's low-vol cells were negative, but cost/R arithmetic at 5m is new and explicit.

### H4 — Trend/range classifier (negative control)
- **Statement:** An ER/ADX trend gate (`ER_12 >= q75 OR ADX_14 >= 25`) does **not** improve 5m net expectancy; local descriptive data show lower sign continuation in the top ER quartile (48.1%) and negative forward momentum (−0.90 bps).
- **Deciding metric:** OOS net `E[R]`, win rate, retention; sign of the effect in each symbol.
- **Pass/fail rule:** PASS (i.e., the claim "trend gate helps") only if paired lift ≥ +0.05R with 95% CI > 0 and retained ≥ 25%; if it passes, audit for leakage/multiple testing before accepting. FAIL = confirms the negative control and permanently closes this family.
- **Expected cost:** Low — indicators already cheap; ~2 hours.
- **Prior:** Very low; four prior negative regime experiments (E5/E7/E10/E12) plus local stats.

### H5 — Standard volatility-target exposure (conditional sizing)
- **Statement:** If and only if an un-gated 5m strategy shows positive gross expectancy (and H1–H3 do not already fix it), causal EWMA vol targeting `w_t = clip(σ_target/σ̂_t, 0.5, 2.0)` improves risk-adjusted return (Sharpe / expectancy-per-unit-risk) and reduces drawdown/vol-of-vol without reducing net expectancy per trade by more than 10%.
- **Deciding metric:** Expected shortfall-aware Sharpe (or `E[R]/σ_R`), max drawdown, annualized volatility, turnover; net `E[R]` per trade as a constraint.
- **Pass/fail rule:** PASS iff risk-adjusted metric improves ≥ 15% (or ≥0.15 Sharpe) with block-bootstrap 95% CI > 0, net `E[R]` per trade is not worse than baseline −10%, and max drawdown does not increase; FAIL otherwise. Do **not** run on the current zero-edge model (E12's failure is the precedent).
- **Expected cost:** Medium — requires a positive-edge signal and a realistic execution/cost model; 1–2 days once a candidate exists.
- **Prior:** Medium only conditionally; S5/S6 support the mechanism for risk assets, but S7 shows crypto's leverage effect is regime-dependent and no 5m crypto evidence exists.

---

## Implementation notes

- **No code changes were made.** This memo is the only artifact. All local statistics were computed from CSVs in a scratch directory (`/home/sudoix/.hermes/cache/scratch`), outside the repo.
- **Where a gate would attach (for the later experiment, not now):** `src/backend/src/CryptoSignal.Api/Application/Trading/Execution/MarketScannerService.cs` (`ScannerOptions`: ModelTakeProfitAtr=1.5, ModelStopLossAtr=1.0, ModelMinimumConfidence, ModelMinimumExpectedPoints) and `BotTickExecutor.cs` line 423 (`s.Score >= settings.ScannerMinimumScore`). A gate should be a separate boolean feature/column on `ScannerSignal` (e.g., `SessionOk`, `VolPct`, `FundingDistanceMin`), not a retrained model. Keep it versioned/config-driven and off by default until a gate passes.
- **Timestamp discipline:** use UTC bar timestamps. Sessions must be fixed UTC windows (e.g., 13–20 UTC) or DST-aware; S3 shows the US-hours volatility peak shifts with DST, so either use fixed UTC windows or an explicit exchange-calendar function. Do not use server local time (Asia/Tehran adds confusion and is not the market clock).
- **Funding schedule:** query Binance `fundingIntervalHours` / next funding time per symbol; 4h intervals exist. Local `*_funding.csv` files cover 7 majors from 2020 at 8h cadence; do not extrapolate to all 248 symbols.
- **Data limits:** only 7 symbols have 5m CSVs (BTC/ETH/SOL/BNB/XRP/ADA/DOGE). Losses concentrate in low-liquidity alts (SKYAI, SQD, INIT, UB) with no 5m history here. Any gate calibrated on 7 majors is **not** validated for 248-symbol fleets; acquire at least the traded alts' 5m history or restrict deployment.
- **Logging for future tests:** persist per trade: bar timestamp UTC, session block, EWMA vol percentile, ATR%, cost/R, funding distance, realised W_R/L_R, outcome reason, symbol, model Score/Confidence. Without these fields, no gate can be evaluated honestly.
- **Measurement protocol:** build the ledger once with identical bracket/horizon/cost assumptions; apply all gates as paired masks; report all cells in the ledger JSON; require ≥200 trades and ≥30 per cell before inference. Run a paper-trade shadow period before any live policy change.
- **Cost model:** use both the observed fleet fee (~9.7 bps round-trip) and a conservative futures taker+slip assumption (14 bps round-trip); test on time-normalised R. Current 5m economics cannot be fixed by gates if cost/R remains 0.4–0.6R and directional edge is ~0.1–0.2 ATR.

---

## Risks and open questions

- **Descriptive results are not strategy evidence.** Local hour/vol/funding stats are pooled, unconditional, gross of costs, and from 7 majors only; they can reverse out of sample or on alts.
- **Overfitting risk is high.** 24 hours × 7 weekdays × multi-threshold vol percentiles is a large search space. The pre-registered protocol (one primary gate, fixed thresholds, DSR, negative control) exists because the repo has already run 14 experiments; adding a new search without correction would repeat the failure mode. S10 is the reference.
- **Session effects are non-stationary.** S3 documents migration toward US hours and a structural break; DST shifts the UTC peak by an hour. A US-hours gate may be partly a bet on the 2021–2026 institutionalization trend, not a stable law.
- **Funding findings are thin.** +16% volatility at the funding bar and a pre/post correlation flip are small, pooled, and sensitive to event clustering; funding interval and settlement mechanics vary by symbol and exchange. Directional drift after funding was zero in local data.
- **Volatility targeting is not alpha.** S5's Sharpe improvement depends on the leverage effect and is absent for bonds/FX/commodities; S7 suggests crypto's leverage effect is regime-dependent. E10/E12 show that scaling/filtering a zero-edge model makes risk-adjusted results worse. Do not promote vol targeting without a positive-edge signal.
- **Cost uncertainty dominates.** Fee tiers (testnet vs live), maker/taker fills, spread widening, and slippage are not fully captured. At 5m the cost/R is 0.42–0.59R (conservative 14 bps: up to 0.66R in Asia); a 0.1–0.2 ATR signal cannot clear that. This is consistent with E3/E7/E8 and should drive timeframe/bracket decisions before adding gates.
- **Statistical power is low.** 357 live trades, one day of fleet operation; a 0.15R effect needs ~350 paired trades or ~700 per arm. Treat any positive gate on <200 trades as unproven; keep a paper-trade shadow and rollback.
- **Open questions:** (1) Does the existing 5m model's rank skill (Spearman −0.0098 on BTC holdout) differ by session or funding window on multi-symbol data? (2) Is the funding-bar volatility burst tradable after costs or only a market-making/avoidance effect? (3) Does the low-vol off-switch help because of cost/R or because it proxies for spread/liquidity? (4) Is the US-hours effect stable across 2024–2026 subperiods and alts, and does it survive DST? (5) Do 4h or 1h bars with wider ATR and lower cost/R make brackets viable where 5m is not? (6) Would a regime-conditioned *direction* model trained per session (not a simple gate) have enough data to beat the pooled model?

---

*Prepared from read-only inspection on 2026-12-27. No files other than this memo were created or modified inside the repository.*
