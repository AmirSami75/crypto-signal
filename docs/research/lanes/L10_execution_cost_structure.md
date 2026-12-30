# L10 — Execution Cost and Structure: Binance USDⓈ-M Perpetual Futures at 5 Minutes

**Scope:** read-only research memo. No code, config, or data was changed.
**Decision question:** how does Binance USDⓈ-M execution actually charge this 5-minute fleet, and what execution rules should be tested before paying more than the edge?

## Sources

All web sources were opened on **2026-12-27** unless noted. Binance pages were retrieved in a browser because plain `curl` received HTTP 202 challenges. The ACM page for [S11] was blocked by Cloudflare; its headline numbers were taken from the authors' reproduction README at https://github.com/Ginger-Tec/SlipClock. Testnet fee and funding behavior was not verified with an authenticated account, so those points remain open questions.

| ID | Title | URL | Type | Retrieved |
|---|---|---|---|---|
| S1 | USDⓈ-M Futures Trading Fee Rate | https://www.binance.com/en/fee/futureFee | Official exchange fee schedule | 2026-12-27 |
| S2 | Introduction to Binance Futures Funding Rates | https://www.binance.com/en/support/faq/detail/360033525031 | Official exchange FAQ, updated 2026-03-06 | 2026-12-27 |
| S3 | Binance Futures Fee Structure & Fee Calculations | https://www.binance.com/en/support/faq/detail/360033544231 | Official exchange FAQ, updated 2026-05-01 | 2026-12-27 |
| S4 | Types of Order on Binance Futures | https://www.binance.com/en/support/faq/detail/360033779452 | Official exchange FAQ, updated 2026-04-08 | 2026-12-27 |
| S5 | Public Endpoints Info — Filters, order types, time-in-force | https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition | Official API reference, last modified 2026-12-25 | 2026-12-27 |
| S6 | Trade — Futures (USDⓈ-M) REST API | https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade | Official API reference | 2026-12-27 |
| S7 | How to Use Binance Demo Trading? | https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd | Official exchange FAQ, updated 2025-10-15 | 2026-12-27 |
| S8 | General Info — Futures (USDⓈ-M), testnet endpoints | https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info | Official API reference | 2026-12-27 |
| S9 | Bid-ask spread and slippage: what a market order really costs | https://iqtrend.com/blog/bid-ask-spread-and-slippage/ | Industry measurement study, 169 Binance USDT-M books, updated 2026-12-19 | 2026-12-27 |
| S10 | Crypto slippage by trade size: what you lose on $1k to $1M orders | https://www.costdepth.io/research/crypto-slippage-by-trade-size | Industry measurement study, 6–10 Nov 2026 samples | 2026-12-27 |
| S11 | SlipClock: A Conditional Displayed-Depth Cost Benchmark for Evaluating Financial AI Strategies in Crypto Futures | https://doi.org/10.1145/3858063.3858813 | Peer-reviewed ICAIF 2026 paper + reproduction repository | 2026-12-27 |
| S12 | When altcoin open interest jumps 50% in an hour, 3 in 4 coins are lower a day later | https://www.perpcall.com/open-interest-surge | Vendor data study, 426 events, 7 Aug–14 Dec 2026 | 2026-12-27 |

Local evidence read: `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`; `BotTickExecutor.cs`; `BinanceFuturesTestnetBroker.cs`; `TradingOptions.cs`; `InstrumentRules.cs`; `PositionAccounting.cs`; `research_lab/experiments/E4_RESULT.md`.

## Findings

### 1. Current fee schedule, BNB discount, and testnet reality

**USDT-margined USDⓈ-M perpetuals, standard schedule on 2026-12-27 [S1]:** fees are charged on position value at execution, per leg. The base tier and current VIP rows are:

| Tier | 30-day futures volume / BNB balance | USDT maker / taker | With BNB 10% off |
|---|---:|---:|---:|
| Regular | < 5,000,000 USD or >= 0 BNB | 0.0200% / 0.0500% | 0.0180% / 0.0450% |
| VIP 1 | >= 5,000,000 USD and >= 5 BNB | 0.0180% / 0.0500% | 0.0162% / 0.0450% |
| VIP 2 | >= 10,000,000 USD and >= 25 BNB | 0.0160% / 0.0400% | 0.0144% / 0.0360% |
| VIP 3 | >= 50,000,000 USD and >= 100 BNB | 0.0120% / 0.0320% | 0.0108% / 0.0288% |
| VIP 4 | >= 600,000,000 USD and >= 500 BNB | 0.0100% / 0.0300% | 0.0090% / 0.0270% |
| VIP 5 | >= 1,000,000,000 USD and >= 1,000 BNB | 0.0080% / 0.0270% | 0.0072% / 0.0243% |
| VIP 6 | >= 2,500,000,000 USD and >= 1,750 BNB | 0.0060% / 0.0250% | 0.0054% / 0.0225% |
| VIP 7 | >= 5,000,000,000 USD and >= 3,000 BNB | 0.0040% / 0.0220% | 0.0036% / 0.0198% |
| VIP 8 | >= 12,500,000,000 USD and >= 4,500 BNB | 0.0020% / 0.0200% | 0.0018% / 0.0180% |
| VIP 9 | >= 25,000,000,000 USD and >= 5,500 BNB | 0.0000% / 0.0170% | 0.0000% / 0.0153% |

- The standard schedule implies VIP 0 round-trip fees of **4 bps** maker-maker, **7 bps** maker-entry/taker-exit, and **10 bps** taker-taker. The fleet's observed **9.7 bps** [brief] is essentially the uncapped taker-taker row, not a discounted row.
- The 10% BNB discount is not automatic: BNB must be in the USDⓈ-M Futures Wallet to pay the fee; otherwise the venue deducts USDT and the discount does not apply [S3]. BNB price exposure is then also introduced.
- The banner on [S1] advertises a separate promotion for **U (United Stable)-margined** perps (0 maker and up to 50% off taker). That is not evidence that the USDT columns are reduced; confirm eligibility before budgeting it.
- A single market round trip at VIP 0 consumes **0.08–0.67R** before slippage when the stop is 1 ATR and ATR is 0.15–0.40% of price (table in Formulas). This is the central economic fact, not a rounding issue.

**Testnet versus mainnet:** Binance's current Demo Trading FAQ says virtual funds, similar pages, but **possible discrepancies in chart data, actual order-book pricing, and order execution**, and says demo performance is not a reliable indicator of live performance [S7]. Current official USDⓈ-M testnet REST base is `https://demo-fapi.binance.com` (streams `wss://demo-fstream.binance.com`) [S8]. The repository still points its testnet adapter and kline source at `testnet.binancefuture.com` and has no Binance USD-M mainnet broker, so the 40-bot fleet is a sandbox measurement, not a live-cost measurement. Demo fees appear in its own fills (the fleet's 9.7 bps is consistent with simulated fees), but demo funding settlement and fee tiers must be read from `userTrades` and income history rather than assumed. Do not project sandbox fills onto mainnet fills.

### 2. Funding mechanics and the eight-hour boundary

- Default funding is every 8 hours at **00:00, 08:00, and 16:00 UTC**; the exchange may change the interval under extreme volatility [S2].
- Funding is paid **only if a position is open at the funding time**. Closing before the time avoids it, but there is a **15-second settlement deviation**: opening at 08:00:05 can still incur the funding payment [S2]. Operationally, avoid entries within at least 1 minute of the boundary if the expected payment is adverse.
- Funding amount is `mark_price × contract_size × funding_rate`; it is a transfer between longs and shorts, not an exchange fee [S2]. Positive rate: longs pay shorts. Negative rate: shorts pay longs.
- Formula: `F = [avg_premium + clamp(I − P, −0.05%, +0.05%)] / (8/N)`; `I` is 0.01% per 8-hour interval for most symbols; `P` is the premium index; `N` is the funding interval in hours. For most alts the cap/floor is ±2%; a named major list uses ±0.75 × maintenance margin ratio instead [S2].
- A 5-minute strategy is not normally a funding strategy: mean hold is 6.3 bars = 31.5 minutes, so a random entry crosses a boundary about **6.6% of the time** (`31.5/480`). At a typical 1 bp rate that is only ~0.07 bp expected per trade. But the tail is not small: a ±2% alt funding print is **6.7R** on a 1 ATR stop at 0.30% ATR. Funding must be a tail gate, not a blanket 1 bp assumption.
- Current repo data does not measure funding cost; the brief states this explicitly. Add a funding leg to position accounting before drawing any net-expectancy conclusion.

### 3. Order types and what they actually guarantee

| Order mechanism | What it does at the venue | Execution/cost implication |
|---|---|---|
| `LIMIT` (GTC/IOC/FOK/GTD) | Rests at a limit or better; may be maker if not immediately crossed, taker if it crosses | Price control; no fill guarantee. GTC can rest for a year per [S5] |
| `MARKET` | Matches immediately against the book | Always taker; direct spread + impact + fee at 0.05% VIP 0 |
| `STOP_MARKET` | Conditional trigger, then a market order | Stop price controls trigger, **not fill price**. Gap and thin-book risk remain; taker fee |
| `STOP` | Conditional trigger, then a limit order | Caps fill price but can miss the exit entirely in a fast drop |
| `TAKE_PROFIT_MARKET` | Conditional trigger, then a market order | Gets out when touched, but pays taker fee and can fill beyond the target |
| `TAKE_PROFIT` | Conditional trigger, then a limit order | Can capture a better price or maker fee, but has non-fill risk |
| Post-only (`GTX`) | Rejects rather than crossing if it would be taker | Protects maker fee but has zero fill guarantee; not a guaranteed entry [S4][S5] |
| `reduceOnly` / `closePosition` | `reduceOnly` prevents adding exposure; `closePosition=true` closes the whole remaining position on conditional orders | In Hedge Mode `reduceOnly` cannot be sent; `closePosition` is mutually exclusive with quantity and `reduceOnly` [S5][S6]. The repo uses `positionSide` instead |

- `LIMIT` with `GTX` is the post-only flag on USDⓈ-M; if it would immediately match, it is rejected (error `-5022`), not queued [S5][S4]. That is why a maker-entry experiment must count unfilled attempts; E4 dropped unfilled rows, which changes the sample population.
- All current repo intents are `OrderType.Market` with no limit price (`BotTickExecutor.BuildIntent`). The broker maps conditional types, but the executor never constructs a limit/post-only entry.
- **`closePosition=true` is full-close only.** It is the right shape for a venue bracket, but it cannot be partially sized. A local close with explicit quantity can partially fill, and that case is not handled safely by the current booking code.
- Filters that bind execution: `PRICE_FILTER.tickSize` applies to price and `stopPrice`; `LOT_SIZE` gives min/max quantity and `stepSize`; `MARKET_LOT_SIZE` is the market-order equivalent; `MIN_NOTIONAL` requires `price × quantity` above the symbol floor (the public docs example is 5.0; always read `exchangeInfo`) [S5]. The application caps quantity by `MaxQuantity` and checks notional, but the actual per-symbol values come from the provider.

### 4. Liquidity filters and the long/short asymmetry on small alts

- **Live Binance book data [S9]:** across 169 USDT-M markets on 2026-12-19, median bid-ask spread was 0.04 bps for BTC/ETH, 1.65 bps for large alts, and 2.93 bps for smaller alts. A $10k market order cost 2.00 bps (large alts) and 11.32 bps (smaller alts) versus mid; a $100k order cost 6.85 and 54.17 bps. Median depth within ±0.1% was **$15.3M on BTC** and only **$8k on the median smaller alt**. One in ten smaller alts had spread >8.3 bps; 4.1% of all markets had spread >10 bps. At $10 notional direct impact is tiny even on small alts, but the **stop and tail exits** are not $10 of calm-book impact; they occur when the book is one-sided.
- **Slippage by size [S10]:** up to $10k, BTC/ETH futures paid about 0.01–0.03 bps spread+slippage; from $1k to $1M BTC cost per dollar rose ~85× and ETH ~46×. In the fastest 5% of minutes, large BTC/ETH orders paid 2–5× normal slippage. This is why a small notional makes fees, not ordinary impact, the dominant steady cost, while liquidity filters buy protection against tail slippage and gap risk.
- **Timing and universe concentration [S11]:** using minute-level displayed L2 depth on Binance USD-M, mean $100k date-level costs were 7.215 bps for PIT top-25 portfolios versus 33.555 bps for top-200; high-minus-low UTC clock costs were 0.874, 2.309, and 3.477 bps for top-25/top-100/top-200. Three of ten Sharpe pairs reversed after measured cost. Liquidity selection and execution clock are therefore first-order, not cosmetic.
- **Why shorts and longs are hurt differently:** both sides pay the same half-spread on entry and exit, but the tails differ. A long pays positive funding in a crowded rally and sells into a thinning bid when momentum reverses. A short pays negative funding when shorts are crowded, and its stop is a **buy** order into a thinning ask during a squeeze. The 426-event alt OI study found 75.2% of coins were lower after 24h (median −10.6%) but **30% traded at least +20% above the jump price at some point in those 24h and 13% at least +50%** [S12]. Shorts need an OI/squeeze gate in addition to volume and spread; longs need a positive-funding and post-spike entry gate. The short loss tail is also less bounded by a small stop when liquidity gaps.
- **Candidate filters (testable, not yet proven for this fleet):** 24h quote volume >= 10M USDT; top-of-book spread <= 3 bps (prefer <= 2 bps); resting depth within ±0.1% >= 50k USDT; listed age >= 30 days; open interest >= 1M USDT; reject a symbol with a 1h OI jump >= 30–50%; reject if the planned stop is fewer than 8 ticks wide (the repo already enforces the last rule). Keep the filter as a gate for a separate A/B test, because it can cut trade count substantially.

### 5. Bracket touched intrabar versus market close on the next bar

- The local exit path evaluates a **closed** candle. If a stop or target is touched inside candle `t`, `EvaluateScannerExitAsync` records `exitPrice` as the level and the next execution sends a market order. The fill therefore occurs after the close, at the next available price, not at the touched level.
- A venue conditional order removes that bar-delay: trigger is intrabar. But `STOP_MARKET` and `TAKE_PROFIT_MARKET` still send **market** orders. They remove the "wait for the closed candle" loss, not the bid-ask spread, trigger-to-fill gap, or stop-run slippage.
- If entry is `E`, target `T`, stop `S`, local fill `F`, the two pathologies are:
  - win shortfall in R: `(T − F) / (E − S)` for a long;
  - loss overshoot in R: `(E − S) / (F − S)` when a long stop fills below `S` (or the short analogue).
  A market close on the bar after an intrabar touch can turn a target touch into a smaller win, or a stop touch into a larger loss. A gap through the stop can be much worse than 1R.
- The observed 0.67R win capture and 0.96R loss realization are consistent with this mechanism, but they do not prove venue brackets were the missing piece: they may also reflect bracket mismatch (model 1.5/1.0 versus bots 1.5–3.0/1.0–2.0), fees, and funding. The deciding test is a fill-level comparison, not an aggregate win rate.
- E4 matters here: maker-fill execution at 15m, with unfilled rows dropped, produced 474 trades at floor 0.45 with −1.792 ATR expectancy and PF 0.32; no cell with >=30 trades cleared the gate [E4]. Execution engineering cannot rescue a signal whose amplitude is below the cost floor.

### 6. Current repo execution findings that block a clean test

- **Bracket placement is one-shot after the fill.** `PlaceAndRecordAsync` opens the position, then calls `PlaceBracketAsync`; if either leg fails, the audit records `NOT placed` but the position remains open and the next tick does not re-arm it. A failed bracket is an unprotected position.
- **Scanner exit treats "broker supports brackets" as "bracket exists."** `RunScannerBotAsync` sets `venueOwnsBracket = protective is not null`; when true, `EvaluateScannerExitAsync` skips candle-level TP/SL checks entirely and only checks the holding-period timeout. If bracket placement failed, the position has no stop or target at all until timeout. This is the most important fix before attributing outcome changes to execution.
- **Model bots can also receive venue brackets, but only scanner bots call `SettleVenueClosedPositionAsync`.** A venue-side close on a model bot can leave the local position open and the book divergent. Restrict venue brackets to one bot kind or add settlement to the model path.
- **`CancelBracketAsync` cancels every open algo order on the symbol.** With `FleetMaxSymbolPositions` = 2 in production and 3 in Development, one bot's timeout or close can cancel another bot's protective orders on the same symbol. Cancel by recorded `algoId` and position, not by symbol-wide list.
- **Partial closes mark the position closed.** `ApplyToPositionAsync` sets `Status = Closed` and computes realized PnL from the filled quantity even when the order status is `PartiallyFilled`. A residual venue position would remain while the database is flat.
- **Slippage tolerance is not enforced by the Binance testnet broker.** Risk checks require `MaxSlippageBps > 0`, but `PlaceAsync` sends an unrestricted `MARKET` order. On a market order there is no price parameter that enforces a slippage cap; the bound is only a bookkeeping assumption unless the order is converted to a limit or a limit-protected cross.
- **Tick rounding is directionally wrong for one side.** `PlaceBracketAsync.OnGrid` truncates both bracket prices toward zero. For a long stop this moves the stop lower (wider risk); for a short stop it moves the stop lower (closer/tighter risk); for a short target it makes the target harder. Conservative rounding is: target toward entry, stop away from entry (long: floor both; short: ceil both), then recheck distance and tick count.
- **Trigger type is `CONTRACT_PRICE` (last price), not mark.** This can be wicked by a single off-market print on an illiquid alt, but mark-price triggers can also fire on index moves. It is a measurable A/B choice, not a default to leave unexamined.
- **Testnet host drift.** Current official testnet base is `demo-fapi.binance.com` [S8], while the adapter constant and kline source use `testnet.binancefuture.com`. Confirm the configured host and the current `algoOrder` behavior on the account before a paper test.

### 7. Practical rules for this fleet

1. **Budget cost in R, not in bps.** Require `C_R <= 0.10R` (or a stricter threshold) before entry. On the current 5-minute ATR range of 0.15–0.40%, a 10 bps round trip is 0.25–0.67R on a 1 ATR stop. A 0.10R budget requires at least 100 bps of stop distance at 10 bps, or 70 bps at 7 bps, or 40 bps at 4 bps. That is 2.5–6.7 ATR at 0.15% ATR and 1.0–2.5 ATR at 0.40% ATR, before slippage.
2. **Do not use fee/exit engineering to deny a model-edge problem.** The realized 0.64 win/loss ratio at a 38.7% win rate is below breakeven even before fees (breakeven ~59% at 0.67R wins and 0.96R losses). Stop paying avoidable execution costs, but keep a fee-aware model gate; execution alone cannot make the current distribution positive.
3. **Use venue-held brackets for every open position once the re-arm, per-bot cancel, and settlement fixes are in.** Prefer `STOP_MARKET` for the protective stop and `TAKE_PROFIT_MARKET` for the exit, with `closePosition=true`, because full-close conditional market orders are the only mechanism that guarantees a trigger is not missed by a closed-candle loop. Test `STOP` and `TAKE_PROFIT` limit variants separately; do not assume a limit exit is cheaper until fill probability and missed-target cost are measured.
4. **Do not place the bracket only after the fill with no retry.** Either arm protection immediately after the fill with retry/verification, or place a protective reduce-only/conditional order before the entry where the venue supports it. At minimum, if `PlaceBracketAsync` fails, mark the position unprotected and block new risk until it is re-armed or closed.
5. **Gate funding and squeezes.** Exclude new entries in the 1–5 minutes before 00/08/16 UTC when expected funding is adverse; include the known rate and the 15-second boundary in the entry decision. Reject symbols with |funding| above a threshold and recent 1h OI jumps >=30–50% on the short side.
6. **Use maker entry only as a measured experiment.** Post-only entries can halve the entry fee, but the fill filter changes the population. E4 already rejected a maker-fill variant at 15m (474 trades, −1.792 ATR) because unfilled rows were dropped and the surviving sample was worse. Require fill-rate accounting and conditional post-fill expectancy.
7. **Filter the universe before sizing.** Volume, spread, depth, listing age, OI, and tick-width filters should be a pre-entry gate, not a post-hoc explanation. Keep a liquid core for 5m and send illiquid alts to a slower horizon or paper-only.
8. **Verify live data against the bracket, not against the decision log.** For every close, join `OrderFill` to the venue order/algo, compute actual entry/exit versus planned levels, fee bps, trigger-to-fill time, maker share, and funding income. A win that is 0.67R of target is a measurable slippage event, not a reason to widen the model's target.

## Formulas

Let `N` be entry notional, `D_pct = k_sl × ATR_pct` the stop distance in percent, `T_pct = k_tp × ATR_pct` the target distance, `C_bps` total round-trip cost in bps, and `T_R = k_tp/k_sl`.

- Per-leg fee: `fee_leg = N × fee_rate_leg`; round-trip fee rate `f_rt = f_entry + f_exit` (maker-maker 4 bps, maker-taker 7 bps, taker-taker 10 bps at VIP 0 before BNB).
- Cost in R: `C_R = (f_rt + s_entry + s_exit + funding_bps) / (k_sl × ATR_bps)`. Slippage and funding are optional terms when measured.
- Net expectancy in R: `E[R] = p(T_R − C_R) − (1 − p)(1 + C_R) = p(1 + T_R) − 1 − C_R`.
- Breakeven win rate: `p* = (1 + C_R)/(1 + T_R)`. For a 1:1 bracket and fee-only `C_R` = 0.175, 0.25, 0.323, 0.485, 0.647, `p*` = 58.8%, 62.5%, 66.2%, 74.3%, 82.4% (before slippage). For `T_R = 1.5`, the corresponding `p*` is 47.0%, 50.0%, 52.9%, 59.4%, 65.9%.
- Required stop distance for a fee budget `b_R`: `D_pct >= (f_rt + slippage_bps)/(b_R × 100)`. At 10 bps and `b_R = 0.10`, `D_pct >= 1.00%`; at 7 bps, 0.70%; at 4 bps, 0.40%.
- Actual exit shortfall/overshoot: long win capture `= (F − E)/(T − E)`; long stop overshoot `= (E − F)/(E − S)` when `F < S`; use mirrored signs for shorts.
- Funding: `funding_amount = mark_price × qty × F`; charge sign positive to longs and negative to shorts; apply only at funding timestamps while open. Probability a random hold of `h` minutes crosses one of the 8-hour boundaries is approximately `min(1, h/480)` (for 6.3 bars, 6.6%).
- Effective stop distance after slippage: `loss_R ≈ 1 + (fee_rt_bps + stop_slippage_bps)/(k_sl × ATR_bps)`.

**Fee-in-ATR table, 1 ATR stop (`C_R`):**

| Round-trip fee | ATR 15 bps | ATR 20 bps | ATR 30 bps | ATR 40 bps |
|---|---:|---:|---:|---:|
| 4 bps (maker-maker) | 0.267 | 0.200 | 0.133 | 0.100 |
| 7 bps (maker-taker) | 0.467 | 0.350 | 0.233 | 0.175 |
| 9.7 bps (observed fleet) | 0.647 | 0.485 | 0.323 | 0.243 |
| 10 bps (VIP 0 taker-taker) | 0.667 | 0.500 | 0.333 | 0.250 |

At a 2 ATR stop, divide each value by 2; at a 0.5 ATR stop, multiply by 2.

## Hypotheses

**H1 — Venue-held bracket removes the next-bar local-close shortfall.**
- **Statement:** replacing closed-candle local exits with venue `STOP_MARKET`/`TAKE_PROFIT_MARKET` brackets (after fixing bracket re-arm and per-bot cancellation) raises realized R per trade.
- **Deciding metric:** net expectancy in R after fees and funding; win-capture ratio; stop-overshoot ratio; p95 stop slippage bps; timeout share.
- **Pass/fail rule:** pass only if net expectancy improves by >=0.05R on >=100 trades with a positive lower 95% confidence bound and p95 stop slippage <=10 bps; reject if the gain disappears after fees or if bracket-failure trades are excluded.
- **Expected cost:** 1–2 engineer-days, no live capital; run on testnet/shadow first.

**H2 — A fee-in-R entry gate turns “more trades” into “positive net trades.”**
- **Statement:** trading only when `C_R <= 0.10R` (and otherwise standing down) improves net expectancy, even though it cuts trade count.
- **Deciding metric:** net expectancy in R, total net PnL, trade count, fee/R, and share of trades above the gate.
- **Pass/fail rule:** pass if net expectancy >0 with lower 95% bound >0 and PF >=1.10 on the held-out sample; reject and record “no 5m edge at this cost” if fewer than 50 trades remain or the confidence bound crosses zero.
- **Expected cost:** about 1 engineer-day for the backtest, plus a paper-forward period; implementation is a single gate.

**H3 — Liquidity filters reduce tail loss more than they reduce edge.**
- **Statement:** filtering to 24h quote volume >=10M USDT, spread <=3 bps, ±0.1% depth >=50k USDT, listed age >=30 days, and OI >=1M USDT reduces stop slippage and p95 loss.
- **Deciding metric:** p95 loss in R, stop slippage bps, net expectancy, trade count, and share of total losses from the excluded bottom quartile.
- **Pass/fail rule:** pass if p95 loss falls by >=20% and net expectancy improves by >=0.03R while retaining >=40% of baseline trades; reject if the filter only improves the mean by removing most trades or fails out of sample.
- **Expected cost:** 0.5–1 engineer-day; no capital; can be evaluated on historical `/fapi/v1/klines` and order-book snapshots.

**H4 — Post-only maker entry lowers fees enough to matter only if fills are real.**
- **Statement:** a post-only entry at the best bid/ask, with unfilled orders counted as no-trade, has positive conditional net expectancy after the fill filter.
- **Deciding metric:** fill rate, maker share, conditional net expectancy, fee/R, and post-fill adverse-selection (markout 1–3 bars).
- **Pass/fail rule:** pass only if fill rate >=30%, net expectancy >0 with lower 95% bound >0, and PF >=1.10; reject if fill rate <30% or post-fill markout is negative enough to offset the fee saving. Treat E4's −1.792 ATR at 15m as the prior to beat.
- **Expected cost:** 2–3 engineer-days, plus shadow capital; one rejected prior run already exists.

**H5 — Funding and squeeze gates pay for themselves in the tails.**
- **Statement:** skipping adverse funding entries within 5 minutes of 00/08/16 UTC and rejecting short entries after a >=30–50% 1h OI jump reduces net losses without destroying the trade count.
- **Deciding metric:** funding paid per trade, worst-5% short loss in R, p95 loss, net expectancy, and retained trade fraction.
- **Pass/fail rule:** pass if net expectancy improves by >=0.01R and p95 short loss falls by >=15% while retaining >=75% of trades; reject if the gate only removes the best trades or the effect is absent in a second month.
- **Expected cost:** 1 engineer-day plus historical funding/OI pulls; low capital cost.

**H6 — Correct tick rounding and trigger type remove avoidable stop errors.**
- **Statement:** rounding target toward entry and stop away from entry (long floor, short ceil) and testing `MARK_PRICE` versus `CONTRACT_PRICE` reduces off-grid rejections and wick-stop losses.
- **Deciding metric:** off-grid rejection count, trigger-to-fill latency, stop slippage bps, wick-stop rate, and net expectancy.
- **Pass/fail rule:** pass if off-grid rejections are zero and p95 stop slippage falls without reducing trade count or worsening net expectancy; reject the trigger variant if it increases missed stops more than it reduces wick losses.
- **Expected cost:** 0.5–1 engineer-day; no capital.

## Implementation notes

- **Order of work:** (1) instrument and fix bracket re-arm/settlement; (2) per-bot `algoId` cancellation; (3) partial-fill-safe position accounting; (4) correct tick rounding; (5) run H1 and H6; then (6) H2/H3/H5; only then (7) consider maker entry H4. Do not turn on venue brackets fleet-wide before steps 1–4.
- **Record bracket IDs on the position or a bracket table.** `CancelBracketAsync(symbol)` currently cannot distinguish bots. Store the `algoId` returned by each leg, cancel only those IDs, and verify cancellation responses.
- **Add a bracket-health state.** `Unprotected` must block new entries and force a retry; a `PlaceBracketAsync` partial failure currently leaves a live position without protection while the scanner assumes the venue owns exits.
- **Separate “broker supports” from “bracket active.”** Pass an explicit bracket-active flag to `EvaluateScannerExitAsync`; fall back to local checks when the bracket is not confirmed active.
- **Use full-close conditional orders for the bracket.** If a reduce-only limit is tested, remember `reduceOnly` is not allowed in Hedge Mode; use explicit quantity and `positionSide`, and reconcile partial fills before marking flat.
- **Do not treat `MaxSlippageBps` as a venue guarantee on market orders.** Either convert entries/exits to limit orders with a price cap or log the realized slippage and reject future orders when the cap is breached. A pre-trade check alone does not bound a market fill.
- **Add funding to trade accounting.** Join `userTrades`/income records for `FUNDING_FEE` to each position's open/close timestamps and report funding bps of notional and R. Without this, 6.3-bar holds may look cleaner than they are around 00/08/16 UTC.
- **Test the host and order-type contract.** Verify the configured demo endpoint (`testnet.binancefuture.com` versus `demo-fapi.binance.com`) and confirm `algoOrder` acceptance, `closePosition`, `positionSide`, and `workingType` using a read-back of open algo orders. The repo's comments already document a testnet migration where `/fapi/v1/order` refused conditional orders and pointed to the algo endpoint; do not rely on comments alone.
- **Minimum verification loop per trade:** planned bracket levels, actual entry/exit fill, fee bps per leg, maker flag, trigger-to-fill ms, funding bps, and one of `tp_hit`, `sl_hit`, `timeout`, `local_close`. Report net R and the win-capture/loss-overshoot ratios alongside win rate.
- **Do not change the model and execution simultaneously.** Run bracket/settlement fixes on the existing 40-bot rule set first; otherwise a model change and an execution change cannot be attributed.

## Risks and open questions

- **The observed loss magnitude does not reconcile with the stated ATR range.** A mean loss of −0.188 USDT at 0.96R with 10 USDT notional implies about 0.196 USDT risk, or a stop distance near 1.96% of price. A 2 ATR stop at 0.15–0.40% ATR is only 0.30–0.80%, so the observed loss is roughly 2.5–6.5× larger. Either average notional, average ATR, bracket width, or fee/PnL accounting differs from the brief's assumptions. Reconcile before using the fee-in-ATR table as a live sizing rule.
- **Execution cannot create edge from the current distribution.** Win capture 0.67R, loss 0.96R, and 38.7% win rate is below a 1:1 gross breakeven (about 59% at those realized payoffs), before fees. Venue brackets and maker entries remove leakage; they do not turn a negative gross distribution positive.
- **The fleet is sandbox-only.** There is no Binance USD-M mainnet broker in the repository, and Demo Trading's own FAQ warns of chart, book, and execution discrepancies [S7]. The 9.7 bps fee observation is consistent with simulated fees but does not establish live fill behavior.
- **Funding is unmeasured in the fleet.** A 15-second boundary, negative/positive regime changes, and the ±2% alt cap can dominate a 1 ATR stop. Do not infer funding netting from the low average hold alone.
- **Liquidity filters may overtrade or undertrade.** The candidate thresholds are based on a 169-market snapshot and a 426-event alt study, not on this 40-bot, $10-notional sample. They can cut the universe too far; run them as a gate with a held-out period.
- **Small-sample and multiple-testing risk.** 357 closed trades from roughly one day, 40 bots sharing symbols, and E0–E13 all rejected. A positive H1–H6 cell must survive a held-out period and multiple-testing discipline; do not promote on one day's mean.
- **Order-type and API drift.** Binance moved conditional orders to the algo order service; testnet hostnames and fee promotions can change. Re-read the live docs and `exchangeInfo` before each deployment, and record the retrieval date on every cost assumption.
- **Hidden liquidity and queue position are outside the displayed-depth studies.** L2 book-walk costs [S11] and the IQTrend/CostDepth snapshots do not model queue priority, hidden orders, latency, or dynamic replenishment. Limit/maker strategies will look better in a static book than in live queue competition.
