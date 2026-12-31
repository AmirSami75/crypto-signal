# L05 — Exit management and bracket geometry for short-horizon crypto perps

**Scope:** 5-minute Binance USD-M perpetuals; served 5m barrier model and 40-bot sandbox fleet.
**Status:** research memo, read-only outside this file. Retrieval date for all sources below: **2026-12-27** (Asia/Tehran).

## Sources

1. **The 10 Reasons Most Machine Learning Funds Fail** — López de Prado (2018), SSRN working paper. URL: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3104816 (SSRN page returned 403; full text read via the author-hosted mirror https://www.smallake.kr/wp-content/uploads/2018/07/SSRN-id3104816.pdf). Type: working paper / preprint of AFML material. Retrieved 2026-12-27. Relevant: triple-barrier labels use profit-taking and stop-loss barriers scaled by estimated volatility plus a vertical (time) barrier; labels are path-dependent; meta-labeling separates side from bet size; purging/embargo for overlapping labels.
2. **When do stop-loss rules stop losses?** — Kaminski & Lo (2014), *Journal of Financial Markets* 18:234–254; DOI 10.1016/j.finmar.2013.07.001. URL: https://ideas.repec.org/a/eee/finmar/v18y2014icp234-254.html. Type: peer-reviewed journal (abstract read via RePEc; publisher full text paywalled). Retrieved 2026-12-27. Relevant: stop-loss value is not universal; at longer sampling frequencies certain stop-loss policies can increase expected return while substantially reducing volatility.
3. **Volatility-Managed Portfolios** — Moreira & Muir (2017), *Journal of Finance* 72(4):1611–1644; NBER Working Paper 22208. URL: https://www.nber.org/papers/w22208. Type: peer-reviewed journal / NBER working paper (abstract page read). Retrieved 2026-12-27. Relevant: scaling exposure down when volatility is high raises Sharpe ratios across equity factors and currency carry because volatility changes are not offset by proportional expected-return changes.
4. **Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance** — Bailey, Borwein, López de Prado & Zhu (2014), *Notices of the AMS* 61(5):458–471. URL: https://www.ams.org/notices/201405/rnoti-p458.pdf (AMS PDF returned 403; read mirror https://www.carmamaths.org/resources/jon/backtest.pdf). Type: peer-reviewed mathematical notices. Retrieved 2026-12-27. Relevant: expected maximum in-sample Sharpe from N zero-edge trials grows roughly as sqrt(2 ln N); with N=10 trials the expected best in-sample Sharpe is about 1.57 when true out-of-sample Sharpe is zero; defines minimum backtest length.
5. **Trade Fills: Key Concepts** — QuantConnect documentation. URL: https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/key-concepts. Type: vendor documentation. Retrieved 2026-12-27. Relevant: fill models determine fill price and quantity, incorporate spread/slippage, and are separate from the strategy's signal.
6. **The backtest executes both the stop loss and the take profit on the same trade** — QuantConnect forum thread. URL: https://www.quantconnect.com/forum/discussion/8190/the-backtesting-executes-both-the-stop-loss-and-the-take-profit-on-the-same-trade/. Type: vendor community forum / practitioner discussion. Retrieved 2026-12-27. Relevant: a single OHLC bar's high and low can touch both brackets; the bar path is unknown; the thread's remedies are higher-resolution data or brackets placed farther from entry.
7. **Optimal Stop-Loss and Take-Profit Parameterization for Autonomous Trading Agent Swarm** — Li, Laryea & Ihlamur (2026), arXiv:2604.27150. URL: https://arxiv.org/abs/2604.27150. Type: arXiv preprint, 8 pages, not peer-reviewed. Retrieved 2026-12-27. Relevant: replays 900+ crypto swarm trades over 8,960 exit configurations; best first-pass cells use tighter 10% stop, 3% trailing distance, 48-hour stale close and 75% partial take-profit; second-pass ATR overlay uses 1.0×ATR stop / 2.0×ATR target and reports Sharpe 0.653 versus baseline 0.419, but randomized the train/test split after a chronological split was distorted by a single war-driven regime.
8. **Chandelier Exit** — StockCharts ChartSchool. URL: https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/chandelier-exit. Type: educational reference. Retrieved 2026-12-27. Relevant: long exit = highest high over lookback minus ATR multiplier × ATR; short exit = lowest low plus multiplier × ATR; default lookback 22 periods, multiplier 3.0; buffer measured from the lookback extreme, not the current close.
9. **Risk reduction using trailing stop-loss rules** — Dai, Marshall, Nguyen & Visaltanachoti (2021), *International Review of Finance* 21:1334–1352; DOI 10.1111/irfi.12328. URL: https://doi.org/10.1111/irfi.12328. Type: peer-reviewed journal (metadata and abstract read via Crossref; publisher page returned 403). Retrieved 2026-12-27. Relevant: trailing stops had inferior mean returns to a mean-variance benchmark but reduced total and downside risk, especially in declining markets; tighter stops lose their benefit to transaction costs, while larger stop thresholds remain useful after costs.
10. **USDⓈ-M Futures Trading Fee Rate** — Binance official fee schedule. URL: https://www.binance.com/en/fee/futureFee. Type: official exchange fee schedule (direct curl returned HTTP 202 challenge; fee numbers cross-checked from the same-day browser read recorded in lane L10). Retrieved 2026-12-27. Relevant: VIP 0 USDⓈ-M perpetual maker 0.02% / taker 0.05%, i.e. 4 bps maker-maker, 7 bps maker-taker, 10 bps taker-taker round trip before discounts.

**Internal evidence read (no URLs, same date):** `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`; `src/signal-ml/config_5m.toml`; `src/signal-ml/artifacts_5m/models/metadata.json`; `src/signal-ml/src/crypto_signal/labeling/triple_barrier.py`; `src/signal-ml/src/crypto_signal/domain/expectancy.py`; `src/signal-ml/research_lab/experiments/E0_RESULT.md` and `E7_RESULT.md`; `src/backend/.../MarketScannerService.cs`, `BotTickExecutor.cs`, `AtrBrackets.cs`; `docs/HANDOFF.md`; `src/signal-ml/data/*_5m.csv`.

## Findings

### 1. The 5m fee wall is first-order, not a rounding detail

- The fleet's observed fee bill is 3.42 USDT over 357 closed trades, ≈9.7 bps per round trip on 10 USDT notional. The model's 5m label grid and the bots are all ATR-scaled, so fixed-bps cost must be expressed in ATR units.
- Using 5m ATR(14) on the seven local 5m files (2024-01-01 to 2026-08-26, ~279k candles each), median ATR/price is: BTC 14.8 bps, BNB 17.4, ETH 21.7, XRP 23.5, SOL 29.3, ADA 29.8, DOGE 30.2. At 10 bps round-trip fees, the fee alone is **0.33–0.68 ATR** on these majors, before exit slippage.
- Therefore a 1:1 bracket needs **60–84%** win rate just to cover fees (table below). The fleet is at 38.7% over all trades. The gap is not explained by "bad luck on a 60% edge"; it is arithmetically below break-even even before slippage.
- This independently reproduces E7's conclusion at a finer bar: at 15m BTC (median ATR 0.26% = 26 bps), E7 charged 0.55 ATR round trip at futures-taker assumptions and 1.17 ATR at lab assumptions. At 5m BTC the ATR is roughly 15 bps, so the same fixed costs are roughly twice as large in ATR units. Finer bars give more signals but shrink the risk unit against a fixed fee.

### 2. Repo evidence: all geometry cells negative, and time exits are a real leak

- Fleet (all bots, from the brief): 357 closed, 138 wins (38.7%), average win +0.121 USDT, average loss −0.188 USDT, total −24.57 USDT, expectancy −0.069 USDT/trade, average 6.3 candles held.
- Exit mix: take-profit 119 (33%, 91.6% positive, avg +0.133); stop-loss 146 (41%, 0.7% positive, avg −0.237); time exit 85 (24%, 28.2% positive, avg −0.047); other 7 (2%, 57% positive, avg −0.013).
- E0 swept 7 ATR geometries × 6 confidence floors = 42 cells on a 35-symbol 1h strict holdout: **every cell negative**. Best cell (2.0/1.5 ATR, floor 0.40) was −0.303 ATR/trade, PF 0.75, ~40.5k trades; larger reward-risk was strictly worse (4.0/1.5 ≈ −0.68 ATR). Confidence floors did not rescue it.
- E7 (15m volatility-targeting breakout straddle) found a real range model (12.2% MAE gain vs mean, corr 0.475) yet 0/9 cells profitable; filtered high-range signals were worse (−1.05 to −1.11 ATR vs −0.94 to −0.97 unfiltered). Outcome mix on filtered cells: SL 50%, TP 41%, whipsaw 8%, timeout 0%. The same volatility that carries price to target carries it to stop first about as often; a symmetric structure cannot harvest an asymmetric payoff from a symmetric volatility forecast.
- Conclusion from both experiments and the live mix: **exit geometry alone cannot rescue a weak/zero entry edge under these costs**. It can stop avoidable leakage, but it is not a substitute for fee-aware labels and better entry selection.

### 3. Why realised wins land below the target (0.67R vs 0.96R)

The brief reports average realised win ≈0.67R of the TP distance and average loss ≈0.96R of the SL distance. The mechanisms visible in code and trade mix are:

1. **Time exits are counted as wins.** 85 time exits have a 28.2% positive rate; at ≈24 winners that is ~17% of all 138 wins. Those small positive marks (≈+0.059 on average in the brief) pull average win size down while the losing time exits (≈−0.091) sit inside the 24% timeout bucket. This is a composition effect, not evidence that the TP bracket "did not fill".
2. **Costs and venue fills.** Fees alone consume 0.33–0.68 ATR on 5m majors; plus stop-market slippage. Even TP exits are only 91.6% positive, not 100%, which is consistent with small TP exits being flipped by costs/fill prices.
3. **Venue-owned brackets are market exits after trigger.** `BinanceFuturesTestnetBroker` uses conditional `STOP_MARKET`/`TAKE_PROFIT_MARKET` with `closePosition=true`; the trigger controls the trigger price, not the fill price. `BotTickExecutor.SettleVenueClosedPositionAsync` books the venue's reported exit price and fees, not the bracket level. A gap through the level or a one-sided book at the stop makes the loss larger and the win smaller.
4. **Local exits assume the exact level.** When the venue does not own the bracket, `EvaluateScannerExitAsync` sets `exitPrice = stop` or `exitPrice = takeProfit` on a candle touch. That is a best-case fill; it cannot be compared directly with a venue fill.
5. **Entry fill vs stored bracket.** `AtrBrackets.Resolve` builds levels from the engine's `EntryPrice`/`Atr`, while the actual average fill may differ. Realised R measured from the actual entry then differs from the designed bracket even if the exit is at the level.
6. **Same-bar ambiguity.** The repository already resolves both-touched candles as stop-first (adverse wins). That is conservative and correct for labels, but it means backtest/simulated winners can become losers live; the QuantConnect thread shows the same OHLC limitation.

**How to diagnose from trade data (read-only; not run here):** join `BotPositions` to `StrategyDecisions`, `OrderIntents`, `ExchangeOrders`/fills and venue trade history; for each trade compute side-adjusted capture ratios `(exit − entry)/(TP − entry)` and `(entry − exit)/(entry − SL)`; group by `CloseReason`, `BotId`, `Symbol`, and before/after venue-bracket rollout (HANDOFF records 2026-11-22). Report TP/SL capture separately from time exits, compute f and l on net PnL (`RealizedPnl` already subtracts fees in `BotTickExecutor`), compare `AverageEntryPrice` with the decision's `EntryPrice`, and replay the actual candles to count both-brackets-touched bars and signal-vs-fill gaps. A win rate of 91.6% on TP exits calls for a fill-level audit, not a wider target.

### 4. Literature on asymmetric exits, trailing and time stops

- **Stop-loss vs no stop:** Kaminski & Lo's analytic/empirical framework does not support a universal "tighter stop is better" rule; benefits depend on sampling frequency, return dynamics and volatility. Their longer-sampling-frequency result is about reducing volatility while preserving return, not about 5m crypto.
- **Trailing stops:** Dai et al. find trailing stops reduce total and downside risk in falling markets but have lower mean returns than a mean-variance benchmark; transaction costs erase the advantage of tight trailing stops, while wider thresholds survive costs. At 5m, a 1-ATR trail is already in the same range as the fee bill; a 3-ATR Chandelier-style trail is a different candidate (Chandelier default: 22-bar extreme ± 3×ATR).
- **ATR trailing mechanics:** Chandelier anchors the stop to the highest high/lowest low over a lookback, not to the last close; on 5m, a 22-bar lookback is only 110 minutes and 3×ATR is three times the current 1-ATR stop. This is a wide trailing candidate, not a tighter scalp stop.
- **Partial take-profit and tighter stops:** the arXiv swarm paper reports better risk-adjusted results with tighter 10% stops, 75% partial profit-taking, 48h stale close and ATR 1.0×SL/2.0×TP. It is a weak single-sample calibration (900+ trades; 8,960 configurations; randomized split after a regime shock; no deflated Sharpe or PBO). Treat it as a hypothesis generator, not proof. Its "return capture gap" (peak unrealized vs realized) is a useful metric to add.
- **Volatility targeting:** Moreira & Muir show that scaling exposure down in high-volatility states can raise Sharpe for equity factors and carry, because volatility moves more than expected returns. This supports volatility-scaled risk sizing/ATR brackets, but is not direct evidence for 5m crypto bracket exits.
- **Live-vs-backtest gap:** the repo already documented a stark version of this on 2026-11-22 (HANDOFF): the same geometry simulated 47.3% wins / −0.034R on the live cell, while the live bot realised 18.2% on the same geometry; the gap was attributed to market-order exits fired after a candle showed the breach. While exits were still market orders, a 120-cell sweep selected TP 2.0/SL 2.0/hold 12 at 55.4% simulated wins, +0.0235R over 451 trades, with bootstrap 95% CI [−0.139, +0.185] and day-split +0.41R then −0.44R. That is a win-rate change with no proven edge.

### 5. Horizon and label alignment

- The 5m config (`config_5m.toml`) and `artifacts_5m/models/metadata.json` set `barrier.max_horizon = 72`; the label grid is `[0.5, 1.0, 1.5, 2.0, 3.0]` ATR with risk/reward bounds 0.4–4.0 and `pairs_per_candle = 3`. For 5m candles, **72 bars = 6 hours**.
- Barrier labels are three-class: +1 = TP first, −1 = SL first, 0 = timeout; ties on one candle go to the adverse side; a timeout is marked at the horizon close; rows whose forward window runs off the end are dropped (`triple_barrier.py`). The timeout class is load-bearing: the module documents resolved-only reports of +0.081 ATR for longs and +0.067 for shorts on one series, while keeping the timeout branch gives +0.038 long against −0.044 short.
- Bots execute different horizons: HANDOFF records a change from `MaxHoldingPeriods` 24 to 12 on 2026-11-22 (12 × 5m = 1 hour), while the served label horizon is 72 bars (6 hours). The evaluator emits an advisory note when `max_holding_periods != descriptor.max_horizon`, but only as a warning; the expected value still describes the 72-bar label. The fleet's average hold is 6.3 bars, and 24% of trades hit a time exit, so the timeout branch is being used heavily and cannot be assumed to match the label's 72-bar horizon.
- **Horizon recommendation:** do not mix horizons. Either (a) keep the 72-bar label and set execution `MaxHoldingPeriods = 72` (or a value close to it) on the bots that trade that model, or (b) relabel/retrain at the execution horizon (12 or 24 bars) and re-calibrate the timeout probability. If the business wants faster turnover, test the 24-bar (2h) and 12-bar (1h) labels explicitly against 72; E3 used 24-bar (6h) rescaling for 15m to match 1h labels, which is a precedent for choosing horizon by economic equivalence, not by convenience.
- **Volatility-adaptive brackets:** ATR multiples already normalize distance across symbols, but a fixed 10 USDT notional does not normalize risk: with the same ATR multiple, risk in USDT varies with ATR. If risk parity is the goal, size notional ∝ target risk / (SL ATR multiple × ATR), as in volatility-managed portfolios. Also enforce a fee floor: e.g. require `c_rt / (ATR/price) ≤ 0.25` (ATR ≥ 40 bps at 10 bps round trip) before entry; this is a testable precondition, not a proven edge.

### 6. Model–execution bracket mismatch

- `MarketScannerService` asks the engine to price with `ModelTakeProfitAtr = 1.5` / `ModelStopLossAtr = 1.0` and `ModelMaxHoldingPeriods = 0` (defer to bundle's 72).
- Scanner bots then rebuild the bracket with their own `TakeProfitAtrMultiple` / `StopLossAtrMultiple` (default 1.5/1.0, range observed 1.5/1.0–3.0/2.0; demo bot 2.0/2.0). `PersistDecisionAsync` replaces the engine's levels with `AtrBrackets.Resolve(...)` while leaving `Confidence` and `ExpectedValue` as the engine's answer to the 1.5/1.0 / 72-bar bet.
- The triple-barrier model is explicitly conditioned on the requested barrier pair (`take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio` are feature columns). Its probabilities answer "which barrier first for *this* pair"; they do not transfer unchanged to a different pair. A model priced at 1.5/1.0 but executed at 2.0/2.0 is being used outside the question it answered.
- The right invariant: **the pair and max horizon sent to the model must equal the pair and max horizon actually executed** (or the model must be called per distinct bot pair). Enforce this as a hard gate in the risk/decision path, not only an advisory warning.

## Formulas

### 1. Cost in ATR and break-even win rate

Let entry price be `P`, 14-period ATR be `A` (price units), `a = TP_atr`, `b = SL_atr` multiples, and `v = A/P` (ATR as a fraction of price). Let `c` be round-trip cost as a fraction of notional (fees plus slippage; e.g. 10 bps = 0.001), and let `k = c/v = c · P/A` be the round-trip cost in ATR units.

For a resolved trade (no timeout), a win pays `a − k` ATR and a loss pays `−b − k` ATR. With win probability `p` among resolved trades:

```
p(a − k) + (1 − p)(−b − k) = 0
=> p* = (b + k) / (a + b)
```

If entry and exit costs differ by outcome (e.g. maker limit TP vs market stop SL), use path-specific costs `c_tp`, `c_sl` in ATR units:

```
p* = (b + c_sl) / (a + b + c_sl − c_tp)
```

Break-even rises with stop width `b` and cost `c`, and falls with target width `a`. A 1:1 bracket needs `p* = (1 + k)/2`; with `k = 0.5` that is **75%**, not 50%.

### 2. Timeout branch

Let `t` be the timeout share, `m` the timeout mark in ATR (gross of costs), and `c_to` the timeout exit cost. Then:

```
EV = (1 − t)[p(a − c_tp) + (1 − p)(−b − c_sl)] + t(m − c_to) = 0
=> p* = [(b + c_sl) − t(m − c_to)/(1 − t)] / (a + b + c_sl − c_tp)
```

If `m = 0` and costs are symmetric `k`, `p* = [b + k/(1 − t)]/(a + b)`. With `t = 0.24` and `k = 0.33`, a 1.5/1.0 bracket moves from 53.3% (no timeout) to 57.5% required win rate among resolved trades. The repository's engine deliberately values a timeout at zero drift in `domain/expectancy.py` and carries the diagnostic separately; do not drop the timeout class.

### 3. Realised capture and observed expectancy

If realised winners capture fraction `f` of the TP distance and losers realise fraction `l` of the SL distance (both measured from net `RealizedPnl` after fees, as `BotTickExecutor` records), the empirical break-even is:

```
p* = l·b / (f·a + l·b)
```

For the brief's 1:1 numbers `f = 0.67`, `l = 0.96`: `p* = 0.96 / (0.67 + 0.96) = 58.9%`. Using the rounded dollar averages (0.121 win / 0.188 loss) gives `0.188 / (0.121 + 0.188) = 60.8%`; the observed 38.7% win rate is 22 points below that. Check of the observed expectancy: `0.387 × 0.121 + 0.613 × (−0.188) = 0.0468 − 0.1152 = −0.0684 USDT`, matching the reported −0.069.

If `f` and `l` are price-only (not net of costs), add costs: `p* = (l·b + k) / (f·a + l·b)`; do not add fees twice if `f/l` are already net.

### 4. Plausible 5m ATR levels and break-even (c = 10 bps round trip)

```
ATR/price (bps) | k = c/v | 1.0/1.0 | 1.5/1.0 | 2.0/1.0 | 2.0/1.5 | 3.0/1.5
15              | 0.667   | 83.3%   | 66.7%   | 55.6%   | 61.9%   | 48.1%
20              | 0.500   | 75.0%   | 60.0%   | 50.0%   | 57.1%   | 44.4%
25              | 0.400   | 70.0%   | 56.0%   | 46.7%   | 54.3%   | 42.2%
30              | 0.333   | 66.7%   | 53.3%   | 44.4%   | 52.4%   | 40.7%
40              | 0.250   | 62.5%   | 50.0%   | 41.7%   | 50.0%   | 38.9%
50              | 0.200   | 60.0%   | 48.0%   | 40.0%   | 48.6%   | 37.8%
```

Actual 5m medians from the seven local files (same formula, `c = 10 bps`):

```
Symbol | ATR bps | k     | 1:1    | 1.5:1  | 2:1
BTC    | 14.8    | 0.68  | 83.8%  | 67.0%  | 55.9%
BNB    | 17.4    | 0.57  | 78.7%  | 63.0%  | 52.5%
ETH    | 21.7    | 0.46  | 73.0%  | 58.4%  | 48.7%
XRP    | 23.5    | 0.43  | 71.3%  | 57.0%  | 47.5%
SOL    | 29.3    | 0.34  | 67.1%  | 53.7%  | 44.7%
ADA    | 29.8    | 0.34  | 66.8%  | 53.4%  | 44.5%
DOGE   | 30.2    | 0.33  | 66.6%  | 53.2%  | 44.4%
```

At E7's 14 bps round-trip futures-taker assumption, multiply `k` by 1.4 (e.g. ATR 30 bps → k = 0.467; 1.5/1.0 needs 58.7%). At the lab's 30 bps round trip, ATR 30 bps gives `k = 1.0`: a 1:1 bracket needs 100% and 2:1 needs 66.7%. Any cost model that charges 30 bps on a 30 bps ATR cannot support a 1-ATR stop bracket.

## Hypotheses

Each candidate is pre-registered with a small grid (≤12 cells total across this memo), net-of-fee R as the primary metric, and a lower 95% bootstrap bound as the gate. Use purged chronological holdout / walk-forward and a frozen baseline; do not select on aggregate win rate.

### H1 — Geometry + fee floor: 2.0 ATR TP / 1.0 ATR SL only where ATR is wide enough

- **Statement:** Widening the target to 2.0 ATR while keeping the stop at 1.0 ATR, and refusing symbols whose 5m ATR is below 40 bps (so round-trip cost `k ≤ 0.25` at 10 bps), produces positive net expectancy by lowering the break-even win rate from 67% (1:1 at 30 bps ATR) to 44% (2:1 at 30 bps ATR) and excluding fee-dominated trades.
- **Deciding metric:** net expectancy in R after fees and realistic stop slippage; lower 95% bootstrap bound; profit factor; trade count and coverage by symbol; fee-to-R ratio `k/b`.
- **Pass/fail rule:** pass only if lower 95% CI > 0R, PF ≥ 1.10, ≥100 trades, and positive expectancy in both chronological halves and at least two symbols. Kill the cell if PF < 1.0 or lower CI ≤ 0 after 200 paper trades or four weeks; do not widen the grid to rescue it.
- **Expected cost:** acquire 5m history for candidate alts (only 7 majors exist locally; F11), build label/backtest rows at 72-bar horizon, ~1–2 CPU-hours for the grid, 1–2 engineer-days. No live capital before the gate. Note prior E0 found 2.0/1.5 negative at 1h; E0 tested 1h, not a fee-floored 5m alt universe, but it is a strong prior against large cells.

### H2 — Exit overlay: partial TP + ATR trail/break-even with an aligned time stop

- **Statement:** On a fixed 1.5/1.0 or 2.0/1.0 bracket, banking 50% at +1.0 ATR (or +1.5 ATR) and trailing the remainder by 1.0–1.5 ATR or a 22-bar Chandelier (2–3 ATR), with break-even move only after +1.0 ATR plus a fee buffer and a time stop aligned to the label horizon, raises realised win capture and reduces timeout losses relative to the fixed bracket.
- **Deciding metric:** net expectancy in R (same entries, same bracket baseline); realised f and l; timeout share; return-capture gap; turnover fees; PF; difference vs fixed bracket with paired bootstrap CI.
- **Pass/fail rule:** pass only if overlay beats the fixed-bracket baseline by ≥0.05R net, lower 95% CI of the difference > 0, PF ≥ 1.10, ≥100 trades, and f/l does not deteriorate. Kill if extra exit commissions or premature stop-outs erase the gain, or if the fixed-bracket baseline is already ≤0 (then exit overlay cannot create an edge).
- **Expected cost:** write a path-replay simulator with adverse-first tie-breaking and per-leg fees (1–2 engineer-days); run ≤12 pre-registered cells on existing 5m data (minutes–1 CPU-hour); paper-trade two weeks. Venue partial-TP/trailing implementation (2–3 engineer-days plus backend tests) only after simulation passes.

### H3 — Alignment: execute exactly the bracket and horizon the model prices

- **Statement:** Removing the post-hoc bot ATR override and the horizon mismatch (serve/execute the same `(a, b, max_horizon)`, e.g. 1.5/1.0 with 72 bars, or relabel at the bots' actual 12/24-bar horizon) lifts realised capture toward 1.0, cuts time-exit losses, and shows whether the remaining loss is execution or entry edge. If expectancy stays negative after alignment, the wall is the model's entry edge and costs (E0/E7), not bracket mismatch.
- **Deciding metric:** realised capture ratios for TP and SL by `CloseReason`; timeout share; expected-vs-realised gap; net expectancy in R; fill-vs-decision entry slippage; bracket-mismatch count in audit logs.
- **Pass/fail rule:** pass if alignment improves net expectancy by ≥0.05R with lower 95% CI > 0, realised TP/SL capture ≥0.90, timeout exits <10% of trades, and zero bracket/horizon mismatch events. Kill the alignment path if expectancy remains ≤0 after costs with aligned geometry; in that case stop geometry tuning and return to data/labels/entry edge (do not lower `Score` floor or widen brackets to manufacture trades).
- **Expected cost:** code/config change in scanner + executor + risk gate (1–2 engineer-days, unit tests for mismatch rejection), no new data; two weeks of paper or shadow settlement. Live change requires explicit approval. This is the cheapest and most diagnostic test; run it first.

## Implementation notes

- **Single source of truth for bracket and horizon.** Put `(take_profit_atr, stop_loss_atr, max_horizon)` in the model request and echo it in the response; `MarketScannerService` should either call the model once per distinct bot bracket/horizon or require bots to use the requested pair. Replace the post-hoc override in `PersistDecisionAsync`/`AtrBrackets.Resolve` with a fail-closed equality check (including `max_horizon`); turn the evaluator's advisory warning into a risk denial or a distinct reason code.
- **Label contract.** Keep the three-class label mapping explicit in reports: +1 TP first, −1 SL first, 0 timeout; adverse barrier wins a both-touched candle; timeout marked at horizon close; drop rows whose forward window runs off the end. For trailing/partial-TP/break-even policies, the existing first-touch label does **not** describe the executed bet; evaluate those overlays with a path-replay simulator (same candle tie-break and fee legs) and do not reuse the 3-class probability as if it priced the overlay. If an overlay passes, build matching path-dependent labels before training a model on it.
- **Fee-aware gate.** Before entry, require a minimum stop distance in cost terms, e.g. `c_rt / v ≤ 0.25` (ATR ≥ 40 bps at 10 bps) or an equivalent explicit budget in R via `k/b`. Apply the same cost assumptions in labels/backtests; store `fee_rate`, `slippage`, and assumptions in artifacts metadata.
- **Settlement hygiene.** Always read exit price, fees and realised PnL from the venue's trade history when the venue owns the bracket; never book the bracket level as the fill. For local exits, record both the assumed level and the eventual mark/fill. Add reconciliation checks: sum of trade PnL + fees vs position `RealizedPnl`; flag any TP exit whose net PnL is ≤0 or whose capture ratio is outside [0.95, 1.05] for a level touch.
- **Live scorecard script (read-only).** One command should print: counts and win rate; average win/loss in USDT and R; f, l, and empirical break-even; exit mix by reason; fee bps and fee/R; timeout share; average bars held; per-symbol and per-bot breakdown; TP/SL capture quantiles; entry fill vs signal price; and a both-brackets-touched replay count. Freeze the current 357-trade snapshot as the before-baseline before any change.
- **Validation.** Pre-register cells and report all of them; use purged walk-forward or a locked holdout, block-bootstrap CIs, and deflated Sharpe/PBO where enough trials exist (Bailey et al.). Do not repeat the 120-cell/8,960-cell style sweeps without multiplicity control. Keep a single untouched final holdout; never use it for parameter selection.
- **Operational order.** (1) Freeze baseline and run scorecard/reconciliation; (2) enforce bracket+horizon alignment (H3); (3) re-test geometry with fee floor (H1) on the 5m universe; (4) only then test exit overlays (H2). Re-check the 5m model's metadata and serving bundle (the brief notes the 5m model is BTC-only and its learned points head has near-zero rank correlation; the 5m artifact metadata read here reports BTCUSDT only, project version 0.4.0, trained 2026-08-27).

## Risks and open questions

- **Entry edge may be zero.** The brief reports the served 5m model was trained on BTCUSDT only, with points-head holdout Spearman −0.0098 and mean predicted 0.0084R vs realised 0.0112R; E0/E7 found no profitable cell. No exit geometry fixes a non-predictive signal; the main risk is spending the research budget on bracket tuning when the binding constraint is data/labels/edge. Frame all three hypotheses as diagnostics with explicit kill rules.
- **Cost inputs need verification.** Direct requests to Binance fee/FAQ pages returned HTTP 202/403; the 0.05%/0.02% schedule and 9.7 bps observed fee are from the official fee page as read in lane L10 and from repo logs/brief. Testnet fee tier, funding, and fill behaviour may differ from mainnet; venue `userTrades` should be the source of truth per trade. Stop slippage on thin alts is unmeasured here; small notional does not protect against one-sided books at stops.
- **Data gaps.** Only seven 5m CSV symbols exist locally (BTC, ETH, BNB, SOL, XRP, ADA, DOGE; 2024-01-01 to 2026-08-26); the fleet's losing symbols (SKYAI, SQD, INIT, UB) have no 5m training data (brief F11). The fee-floor hypothesis cannot be tested on the actual alt universe without new 5m history. No database queries were run for this memo; all trade-level f/l figures are from the brief and should be independently recomputed.
- **Ratio reconciliation gap.** The brief's narrative ratios are not exactly reproducible from its rounded dollar averages: 0.121/0.188 → 0.644 (break-even 60.8%), 0.1296/0.1782 → 0.727 (57.9%), while 0.67R/0.96R → 0.698 (58.9%). The conclusion (break-even well above 38.7%) is unchanged, but the scorecard should define R and net/gross PnL once and publish the raw numerator/denominator.
- **Intrabar and live-fill gap.** OHLC bars cannot reveal whether high or low came first; adverse-first is conservative but not a measurement. The repo already saw a 47% simulated vs 18% live win-rate gap on one geometry (HANDOFF). The arXiv 2604.27150 evidence is a non-peer-reviewed single-sample calibration with randomized splits and 8,960 configurations; do not treat its 75% partial-TP or 1.0/2.0 ATR recommendation as established.
- **Timeout/censoring.** Removing time exits or evaluating only resolved trades biases expectancy (López de Prado; `expectancy.py` documents sign-flipping examples). Any report must keep the timeout branch and separate time-exit wins from TP wins. The engine's zero-drift timeout valuation is a modelling choice, not an observed zero: the brief's timeout exits average −0.047 USDT.
- **Horizon uncertainty.** 72 bars = 6h on 5m, but the fleet averages 6.3 bars held and bots have used 12/24-bar max holds. Whether the 5m signal has any edge at 6h, or only at 1–2h, is unresolved; a horizon change requires relabeling, recalibration, and new holdout results, not a config tweak. Artifact metadata also conflicts: `artifacts_5m/models/metadata.json` says trained 2026-08-27 while the brief reports the served bundle trained 9 Nov 2026; pin the actually served bundle before testing.
- **Open questions:** (a) What are the actual per-trade entry/exit fills, fee bps, and bracket capture ratios by bot and close reason? (b) After enforcing exact bracket+horizon alignment, does 5m expectancy improve, or remain negative (which would confirm the entry/cost wall)? (c) Is the optimal horizon 12, 24 or 72 bars for a 5m model, and does a shorter horizon survive the 10 bps cost floor? (d) Do trailing/partial-TP overlays add value after double exit commissions and slippage, or only reduce variance at the cost of mean return? (e) Can the required 5m alt data be acquired, and does a fee/ATR floor select a tradeable subset? (f) What is the live p95 stop slippage under venue-owned `STOP_MARKET` orders on the actual testnet, and how much of the 0.96R loss realisation is fee vs slippage vs bracket mismatch?
