# Capture diagnosis: where the 2.0/2.0 fleet loses R between signal, fill, bracket and exit

Status: read-only diagnosis, 2026-12-27. No code, config or data changed.
Venue: `BinanceFuturesTestnet` (MarketVenue = 6). Fleet paused (40/40 bots `Status = 3`).
All numbers below are reproduced from SQL / scripts quoted in the appendix; each table names
the query that produced it.

Cohort filter (the same 2.0/2.0 filter E14 used):

```sql
join "TradingBots" b on b."Id" = p."BotId"
where b."TakeProfitAtrMultiple" = 2.0 and b."StopLossAtrMultiple" = 2.0 and p."Status" = 2
```

**n = 351 closed rows** (E14 counted 344; the extra rows are closes written after the E14
extract, 7 of them `CloseReason = 5` from 2026-11-22/23). 7 bots match 2.0/2.0: `binance-demo-scanner-5m` (333 rows)
and six `fleet-*` bots (3 rows each, all opened on 2026-12-27). Bracket multiples are exactly
symmetric, so 1R is unambiguous: `1R = |TP − SL| / 2` in price, `R_usdt = 1R × Quantity`,
`1R ≈ 172 bps` of entry notional (median 140 bps), `R_usdt` mean 0.171 USDT (median 0.141).

---

## 1. Headline

Realised net expectancy of the cohort is **−0.404 R per trade** (−0.064 USDT/trade,
−22.45 USDT over 351 trades, total design risk 60.17 USDT).

Decomposition (per closed trade, R units; `Q-DECOMP` in the appendix reproduces every cell):

| # | component | R / trade | USDT total | share of the gap |
|---|---|---:|---:|---:|
| 0 | **design** (label mix: 120 TP / 141 SL / 83 timeout / 7 manual vs 50/50) | −0.0598 | −2.98 | 14.8 % |
| a | **entry slippage** (fill vs signal anchor) | −0.0794 | −4.68 | 19.7 % |
| b | **exit slippage** (TP shortfall + SL overshoot) | −0.0748 | −3.08 | 18.5 % |
| c | **fees** (taker both legs) | −0.0740 | −3.37 | 18.3 % |
| d | **time-stop dilution** (timeout exits vs anchor) | −0.0373 | −2.52 | 9.2 % |
| e | **residual = PnL booking leak** (13 rows, already patched in the working tree) | −0.0783 | −5.82 | 19.4 % |
| | **realised net** | **−0.4037** | **−22.45** | 100 % |

Notes on the decomposition:

* It closes exactly. `realised = design − entry − exit − fees + time` per row; the only
  difference between that sum and `RealizedPnl / R_usdt` is the booking residual (e), which is
  a data defect, not an execution cost.
* `design` is the payoff the realised labels would have paid at their bracket (`+1R` for
  `CloseReason = 1`, `−1R` for `2`, `0` for `3`/`5`). A 1:1 bracket at 50/50 is 0.00R; the
  realised mix of 120/141 is −0.060R. That is the only component that is a strategy matter.
* **Execution + cost = 0.265R of the 0.404R gap** (entry 0.079, exit 0.075, fees 0.074,
  time 0.037); **booking = 0.078R**; strategy/hit-mix = 0.060R.
* Venue-bracket era only (`2026-11-23 ≤ OpenedAt < 2026-12-27`, n = 288, i.e. after the first
  `Protective bracket placed` audit at 2026-11-22 11:50): realised **−0.247R**
  = design −0.014, entry −0.064, exit −0.053, fees −0.077, time −0.039 (closes exactly, no
  booking residual in that slice). The 45 rows of 2026-11-21/22 are the pre-bracket,
  candle-close-exit build and are a different mechanism: TP-labelled rows there average
  **−0.407R** gross (exit filled 1.88 ATR below the TP level, see §2.5).

---

## 2. Distributions

### 2.1 Entry slip (fill vs the signal anchor)

`anchor = (TP + SL) / 2` **is** the decision entry price (`BotTickExecutor.cs:584-590`), and the
decision entry price is the close of the signal candle (`:526-530`). Verified against
production 5m klines for the 136 cohort rows whose symbol is in the December dataset:
`anchor − signal_candle_close` = **0.0 bps median** (mean 1.3, p10 −12.5, p90 +15.4).
So anchor ÷ signal close for the purposes of this report.

Signed so that **positive = worse fill** (`(entry − anchor) × dir`):

| metric | mean | median | p10 | p90 |
|---|---:|---:|---:|---:|
| entry slip, bps of anchor | **+13.4** | +8.4 | −33.6 | +52.0 |
| entry slip, ATR | **+0.159** | +0.112 | −0.507 | +0.880 |
| entry slip, R (`slip_ATR / 2`) | **+0.0794** | +0.056 | −0.254 | +0.440 |

By leg (mean bps): TP 16.1 · SL 11.3 · TIME 12.8 · MANUAL 14.0.
By direction (mean bps): **long 19.9 (n=167) · short 7.4 (n=184)**.
t-stat of `cost_e_R`: 4.0 (mean 0.0794, se 0.0197) — the entry concession is not noise.

### 2.2 Exit slip (`CloseReason = 1` = TP touched, `CloseReason = 2` = SL touched)

Signed so that positive = worse than the bracket level.

| leg | n | mean R | mean ATR | mean bps | median bps | p10 bps | p90 bps |
|---|---:|---:|---:|---:|---:|---:|---:|
| TP shortfall `(TP − exit)×dir` | 120 | **+0.2445** | +0.489 | +30.1 | +15.5 | +0.8 | +77.0 |
| SL overshoot `(SL − exit)×dir` | 141 | **−0.0217** | −0.044 | −3.8 | +0.3 | −36.0 | +30.2 |

The TP shortfall is a **one-sided** cost (p10 is +0.8 bps: 90 % of TP exits land at or below
the TP, only 10 % at or better). The SL side is centred on the level (p10 −36, p90 +30 bps) —
i.e. the loss leg fills where it should and the win leg is systematically short by ~1 bid-ask
spread. Cohort-weighted exit cost = 0.2445×120/351 − 0.0217×141/351 = **0.0748R**.

Capture ratio: gross realised ratio at a TP hit = 1 − 0.245 (exit) − 0.105 (entry) = **0.650R**
(0.629R net of fees); loss at an SL hit = 1 + 0.055 (entry) − 0.022 (slight favourable
overshoot) → **1.033R** gross, 1.355R net. That is the 0.74 / 1.10 “capture” picture,
reproduced.

### 2.3 Fees

| metric | mean | median | p10 | p90 | max |
|---|---:|---:|---:|---:|---:|
| fees, bps of entry notional (round trip) | **9.67** | 9.95 | 0.00 | 10.09 | 88.42 |
| fees, R | **0.0740** | 0.0606 | 0.0000 | 0.1256 | 1.0382 |

`OrderFills` charges **3.96 bps per fill** (taker, both legs, 550 fills); `IsMaker` is NULL on
every fill, so no maker rebate was ever earned. 42 rows carry `FeesPaid = 0` (38 of them in the
2026-11-21/22 era) — the close-side commission was not recorded before the
`TryReadVenueCommissionAsync` addition now in the working tree.

### 2.4 Holding period and timeout exits

| CloseReason | n | BarsHeld mean | median | p10 | p90 | gross R | net R | entry R | fees R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 TP | 120 | 5.4 | 5 | 0 | 10 | +0.650 | +0.629 | 0.105 | 0.070 |
| 2 SL | 141 | 4.8 | 4 | 0 | 9 | −1.034 | −1.355 | 0.055 | 0.086 |
| 3 max holding | 83 | 11.0 | 12 | 12 | 12 | −0.247 | −0.306 | 0.078 | 0.059 |
| 5 manual | 7 | 0.0 | 0 | 0 | 0 | −0.003 | −0.093 | 0.142 | 0.091 |

Timeout rows are **8/12/16/24-bar** bots (p50 = 12). Their −0.247R gross is drift against the
position by bar 12, not a missed bracket: on production klines, holding longer does **not**
recover it — extending the hold for another `MaxHoldingPeriods` from the close gives
**−0.308R** mean (18 more SL, 8 TP, 12 unresolved, n = 38 covered). Shortening, however, helps:

Mean gross R of the 38 timeout trades if the clock were cut at bar N (barrier-aware replay):

| horizon (bars) | 2 | 4 | 6 | 8 | 10 | 12 |
|---|---:|---:|---:|---:|---:|---:|
| mean R | −0.303 | **−0.209** | −0.230 | −0.273 | −0.329 | −0.430 |

≈ +0.22R on each timeout trade from a 4–6 bar clock (≈ +0.05R cohort-wide) — but this is a
subset conditioned on surviving 12 bars, so it must be re-validated by a full replay, not
taken as a straight gain.

### 2.5 By bot and era

| bot | n | net R | entry bps | TP gap ATR | SL over ATR | fee bps |
|---|---:|---:|---:|---:|---:|---:|
| binance-demo-scanner-5m | 333 | −0.299 | 12.4 | 0.493 | −0.003 | 8.2 |
| fleet-03 | 3 | −1.192 | 95.9 | −0.269 | −0.467 | 23.3 |
| fleet-10 | 3 | −3.620 | 6.8 | – | −0.150 | 36.3 |
| fleet-17 | 3 | −3.372 | 4.0 | – | −0.150 | 36.4 |
| fleet-24 | 3 | −1.861 | 45.7 | 0.639 | −1.422 | 59.5 |
| fleet-31 | 3 | −2.349 | 8.1 | 0.639 | −0.443 | 37.9 |
| fleet-38 | 3 | −1.613 | 24.4 | – | −0.495 | 23.1 |

The six `fleet-*` bots have only 3 closes each and their net R is dominated by the booking
leak of §5 (−4.078R mean on their 11 SL rows). **Major vs alt is not analysable**: the 2.0/2.0
cohort contains exactly one major-symbol trade (XRPUSDT, 1 row) and 350 alt trades — the fleet
traded alts exclusively, so no major/alt split is reported rather than a 1-row split.

Era split (see §1) is the informative cut: pre-bracket (45 rows, 2026-11-21/22) vs
venue-bracket (288 rows, 2026-11-23 → 2026-12-26) vs fleet day (18 rows, 2026-12-27).

---

## 3. What the code actually does (file:line)

All paths relative to `src/backend/src/CryptoSignal.Api/`.

| question | answer | reference |
|---|---|---|
| Where is the bracket computed? | `takeProfit = entryPrice ± tpAtrMultiple × atr`, `stopLoss = entryPrice ∓ slAtrMultiple × atr`, with `atr = candidate.AtrAtSignal` (the scanner signal's ATR, `MarketScannerService.cs:234`) | `Application/Trading/Execution/BotTickExecutor.cs:575` and `:583-600` |
| What is `entryPrice`? | the **close of the last closed candle** fetched at claim time (`GetClosedCandlesAsync(symbol, interval, 2)[^1].Close`) | `BotTickExecutor.cs:526-530` |
| Is there an anchor separate from the fill? | No separate anchor: `(TP+SL)/2 ≡ entryPrice ≡ signal-candle close`. The gap is that the **fill** is not that price. | `:584-590`, §4 |
| Entry order type | **Market**, `LimitPrice = null`, `TimeInForce = null` | `:1349`, `:1351`, `:1354` |
| Entry timing | same tick as the decision; the intent is submitted inside the same executor call, so the fill lands **15–208 s after the signal candle closed** (median 59 s) | `:906-960`, §4.1 |
| Are exits venue-held or local? | **Venue-held** for this venue. `TradingOptions.VenueBracketOrders` defaults `true`; `BinanceFuturesTestnetBroker` is the only `IProtectiveOrderBroker`; `PlaceBracketAsync` sends `TAKE_PROFIT_MARKET` + `STOP_MARKET` as `/fapi/v1/algoOrder` CONDITIONAL orders with `closePosition=true`, `workingType=CONTRACT_PRICE`, `positionSide=LONG/SHORT`, prices `decimal.Truncate`d to the tick grid | `Execution/TradingOptions.cs:111`; `Brokers/BinanceFuturesTestnetBroker.cs:245-322` (`:259` grid, `:280` closePosition, `:304-305` legs) |
| When does the local candle exit run? | Only when the venue does not own the bracket: `foreach (var candle in venueOwnsBracket ? [] : candles)` — with venue brackets the loop is empty and the only local exit left is the **timeout** | `:709`, `:728` |
| Timeout close | local Close decision, bracket cancelled first (`CancelBracketAsync`), then a Market close | `:728-733`, `:926-930` |
| How is `CloseReason` assigned? | local closes: `MapCloseReason(decision.ReasonCode)` (`take_profit_touched`→1, `stop_loss_touched`→2, `max_holding_periods_reached`→3, else 5). Venue closes: derived from the fill price by `PositionAccounting.MapVenueClose` — `exit ≥ TP` → 1, `exit ≤ SL` → 2, and **when the fill lands between the levels it falls back to “in profit / in loss vs entry”** | `:1768-1774`; `Application/Trading/Models/PositionAccounting.cs:43-60` |
| How is `AverageExitPrice` computed? | `Σ(price×qty)/Σqty` over the fills of the closing order (local close), or `closeNotional/closedQty` over the venue's closing-side trades since `OpenedAt − 1 min` (venue close) | `:1129-1131`; `BinanceFuturesTestnetBroker.cs:375-455` (`:425-434` sums every closing-side fill) |
| Are fees inside `RealizedPnl`? | Yes. Local close: `RealizedPnl = realised − entryFeesPaid − exitFee`, `FeesPaid += exitFee` (`:1175-1176`). Venue close, current tree: `PositionAccounting.SettleVenueClose(...)` = gross from own entry/qty minus own entry fees minus a **pro-rata share** of the closing commission (`:1525-1536`; `PositionAccounting.cs:74-91`) | `:1175`, `:1527-1536` |
| Bracket placement failure | `-1111 Precision is over the maximum defined for this asset` → both legs refused; across all audits 313 `placed` vs **69 `NOT placed`** (295 / 22 / 34 with-no-audit in the cohort). Unplaced brackets leave the trade to the local candle path only. | `BotAuditEvents.Summary like 'Protective bracket%'`, Q-CLOSES |

Which path actually closed the 351 cohort rows (Q-CLOSES): 228 venue-settled
(`ClosedByOrderIntentId is null`: 107 TP + 121 SL) and 123 local closes (13 TP + 20 SL + 83
timeout + 7 manual). 295 of 351 rows had a `Protective bracket placed` audit row on their
`BotPositionId`; 22 had `NOT placed`; 34 have no bracket audit at all (pre-bracket era and
all 33 local TP/SL closes outside the venue-bracket era).
The 7 `CloseReason = 5` rows are 2026-11-22/23 venue stop-outs whose fill was at the SL level
(e.g. SKYAIUSDT short, SL 0.037737, exit 0.037730) mislabelled `Manual` before
`MapVenueClose` existed.

Two code-level gaps that the data cannot price but which are live:

1. **The surviving bracket leg is never cancelled.** `SettleVenueClosedPositionAsync`
   (`:1488-1550`) settles a venue-triggered close and never calls `CancelBracketAsync`, so
   after a TP fires the SL algo order stays resting on the symbol, and vice versa. The next
   local close cancels **all** algos on the symbol (`CancelBracketAsync` iterates
   `/fapi/v1/openAlgoOrders` with no ownership filter, `BinanceFuturesTestnetBroker.cs:525-565`),
   which also deletes another bot's bracket. Test performed: 29 of 196 exits (15/92 TP, 14/104
   SL) landed within 20 bps of a *prior* bracket level on the same symbol — at chance level, so
   no orphan-order fill was demonstrated, but the hazard is structural.
2. **Algo orders are not persisted.** Only an audit `Summary` string holds the algo ids; there
   is no row per leg to attribute a fill to its trigger. That is why the TP shortfall cannot be
   proved from venue records (see §6).

---

## 4. Why the anchor and the fill disagree

### 4.1 It is not “next candle open”; it is a market order 1–3 minutes later

The claim is evaluated at the tick that sees the candle close, and the entry is a Market order
fired in the same call. Lag from signal-candle close to `OpenedAt`:

| lag | mean | median | p10 | p90 |
|---|---:|---:|---:|---:|
| seconds after `OpenedFromCandleOpenTime + 5m` | **81.7** | 58.8 | 15.9 | 207.7 |

`CadenceSeconds = 60`, so the binding constraint is the fleet's 60 s tick, not the matching
engine. On the 136 rows with production klines (Dec dataset, 19 symbols):

| step | mean bps | median bps | p10 | p90 |
|---|---:|---:|---:|---:|
| signal-candle close → open of the bar the fill lands in | +1.0 | 0.0 | −4.3 | +6.2 |
| **open of the fill bar → actual entry fill** | **+18.1** | **+11.7** | −23.2 | +52.6 |
| signal-candle close → entry fill (same rows) | +19.1 | +10.8 | −25.1 | +55.7 |

So the drift between the signal close and the fill bar’s open is ~1 bps — the 81 s lag itself
is worth almost nothing. **All of the entry cost is intra-bar**: the price at the instant the
market order lands is ~12–18 bps worse than the bar open. Lag bucketing confirms it — mean
`cost_e_R` is 0.093 / 0.096 / 0.078 / 0.032 for lags ≤30 s, 30–60 s, 60–120 s, 120–300 s
(correlation of lag with slip: Spearman 0.03). A cost that is flat in the delay is not drift,
it is **crossing the book**: ~12–18 bps on a testnet book, i.e. half-spread plus a tick or two.

### 4.2 Method (reproducible)

For every cohort row whose symbol is in `src/signal-ml/data/incoming_2026-12/5m_daily_dec/`
(172 of 351 rows; the rest are Nov symbols or Dec-27 symbols outside the 19-symbol download):

* `t_sig = OpenedFromCandleOpenTime`, `t_fill = floor(OpenedAt, 5m)`;
* compare `AverageEntryPrice` to `close[t_sig]`, `open[t_fill]`;
* walk `high/low` of `[t_fill, floor(ClosedAt, 5m)]` for the first bracket touch and compare
  it with the stored `CloseReason`; repeat over a post-close window for the timeout
  counterfactual.

Script: `Q-CANDLES` in the appendix.

### 4.3 Label vs candle path (sanity check on `CloseReason`)

| stored label | TP touched first | SL touched first | neither |
|---|---:|---:|---:|
| TP (1) | 48 | 2 | 1 |
| SL (2) | 6 | 40 | 1 |
| TIME (3) | 3 | 15 | 20 |

The `MapVenueClose` fallback (“in profit → TP”) explains the 6 SL-labelled rows whose path
touched the TP first and the 18 timeout rows whose path did touch a level: the label is
derived from the *fill side*, not from the level crossed. Both are mislabels of a correctly
executed close; neither changes the P&L, but they inflate any per-leg statistic read off
`CloseReason`.

---

## 5. The −0.078R residual is a booking leak from stacked bots on one connection

`RealizedPnl` minus (gross from the row’s own entry/exit/qty, minus its fees) is non-zero on
13 rows (`|residual| > 0.05R`): 10 understate by 1.7–6.4R and 3 overstate by 0.5–2.7R, netting
**−27.48R = −5.82 USDT**. All 13 are 2026-12-27.

Cause, verified against the venue rows: all 40 bots (including the 7 cohort bots) share
**one** `ExchangeConnectionId` (`01a1fd0f-88d0-73bc-9f5d-ad941c9155e0`), a bracket is
`positionSide + closePosition=true` — account-and-symbol scoped, not bot scoped — and the
pending “claim per (signal, bot)” change lets every wildcard bot take the same proposal in the
same tick. Example, `BIGTIMEUSDT` 2026-12-27:

* 7 bots (fleet-16, -10, -18, -09, -17, -19, -02) each opened qty 1908 at 0.00524 between
  12:40:12.676 and 12:40:14.132 → the venue holds one 13,356-unit position;
* one bracket fired at 13:00:38.499 and flattened all of it;
* `TryReadCloseAsync` sums every closing-side fill since `OpenedAt − 1min` on the shared
  account, so **each of the 7 bots booked the same venue realizedPnl of −1.271** (−1.202
  gross − 0.069 fees) for a real gross loss of 13,356 × (0.00515 − 0.00524) = −1.202 USDT,
  plus ≈ 0.07 USDT of fees, **shared once**.

7 cross-bot same-symbol overlaps exist in this cohort (14 rows: DEEP, SKYAI, BIGTIME, BEAT,
BLESS, INIT) — Q-OVERLAP. The booking half is already corrected in the uncommitted tree
(`PositionAccounting.SettleVenueClose`, `BotTickExecutor.cs:1527-1536`); the execution half is
not: **one bot’s bracket still closes every other bot’s position on that symbol**, and the
`AverageExitPrice` of all co-located bots is the same single fill. That is why the per-bot R
numbers for `fleet-*` are unusable and why the cohort’s `CloseReason` mix on 2026-12-27 is an
artefact of the stacking, not of the strategy.

---

## 6. What the TP shortfall is (and is not)

Facts: TP exits fill a mean 0.489 ATR (30 bps) below the TP level; the median is 0.24 ATR
(15.5 bps); 90 % are below the level. SL exits are centred on the SL. Both legs are
`closePosition=true` MARKET-triggered orders on the same venue, so the asymmetry is not a code
asymmetry. Splitting the 50 covered TP exits by when the venue filled:

| fill timing | n | mean TP shortfall |
|---|---:|---:|
| same 5m bar as the production-data touch | 30 | 0.212 ATR (0.106R) |
| a later bar (1–12 bars after the touch) | 20 | 0.326 ATR (0.163R) |

Two mechanisms, in order of size:

1. **Trigger-vs-fill gap on a thin testnet book** (same-bar cases, 0.21 ATR). A
   `TAKE_PROFIT_MARKET` triggers on `CONTRACT_PRICE` and then sells at market. Long TP prints
   occur on the offer (price ≥ TP) and the market sell executes at the bid ≈ one spread lower.
   The stop leg does not pay this because its trigger print *is* on the bid it sells into. The
   observed 15–30 bps is the same order as the 13 bps entry spread — consistent, not proven.
2. **The venue’s own price path ≠ our candle path** (later-bar cases, 0.33 ATR). Our bracket
   levels come from production klines (`data.binance.vision` / venue market data), the trigger
   is evaluated on testnet’s own book. 20 of 50 TP touches did not trigger on the bar the
   production candle touched, and filled 1–12 bars later. Same effect explains 18 of 38 covered
   timeout trades whose production path *did* touch a bracket but which the venue never closed.

Because `closePosition` algo orders are not persisted (§3), this cannot be closed out from
DB rows. The decisive test (cheap, no new code): for the next ~20 venue closes log the algo
`triggerPrice` and the fill price from `/fapi/v1/userTrades` plus the order status from
`/fapi/v1/algoOrder`; if fills land >10 bps from the trigger on the same bar, it is a testnet
book artifact and will not reproduce on production; if the trigger fires bars after our candle
touch, it is a price-feed mismatch and the fix is to price brackets from the venue’s own
stream.

---

## 7. Ranked fixes

Gains are per closed trade in the cohort’s R units (1R = 2 × ATR × qty ≈ 0.17 USDT); “USDT”
is the cohort total over 351 trades. Gains are **upper bounds** unless stated — the entry and
exit components are measured as realised costs, and a fix that avoids the cost also changes
which trades exist.

| rank | fix | mechanism | component | est. gain / trade | cohort USDT | effort | files | risks |
|---|---|---|---|---|---|---|---|---|
| 1 | **Quantity-scoped exits + one position per (account, symbol, side)** — replace `closePosition=true` with explicit `quantity` on both legs; refuse or serialise a symbol already held on the connection (a per-connection symbol claim at the same place as the signal claim) | One bracket can no longer flatten co-located bots; each bot’s fill is its own | (e) residual + exit (uncontrolled exits) | **+0.078R** (removes the leak) + makes exit/close-reason attributable; stops cross-closing 7 bots at one price | +5.82 USDT (leak) | **M** | `Brokers/BinanceFuturesTestnetBroker.cs:245-322`, `BotTickExecutor.cs:1006-1025`, risk: reset of `closePosition` needs a verified algo shape (the code notes `closePosition`+limit is refused with −4136 at `BinanceFuturesTestnetBroker.cs:269`) | partial-fill re-sizing; algo orders must be cancelled by id (see fix 4) |
| 2 | **TP leg as a maker limit at the level** (`TAKE_PROFIT` limit, quantity-scoped) instead of `TAKE_PROFIT_MARKET` | Resting limit at the TP fills **at** the level (0.245R better) and as maker (2 bp vs 4 bp) | (b) exit | **+0.0836R** on TP hits = +0.0836R/trade cohort-wide if it captures the whole gap; realistically +0.05–0.07R, plus 0.012R fee | up to +2.9 USDT + 0.4 USDT fees | **M** | `BinanceFuturesTestnetBroker.cs:304` (`Send("TAKE_PROFIT_MARKET"…)`), `:245-322`; keep `STOP_MARKET` as is (SL fills are already on level) | a limit that the wick never reaches back to is unfilled; needs re-arm/cancel; must not regress the 2.0/2.0 replay gate |
| 3 | **Fee tier / maker-on-exit** — BNB fee discount, VIP tier, and the maker TP from fix 2 | 9.67 bps round trip at 4 bps per taker fill → 2 bps maker; halving the round-trip fee | (c) fees | **+0.037R** (max, both legs maker); **+0.012R** with maker TP only; 10 % BNB discount ≈ +0.007R | +1.7 USDT max | **L** (config/account, no code) | none in this repo (`AssumedFeeBps = 10m` at `:70`, used at `:1334`) | testnet has no tier; benefit realises only in production. Expected-value math must stay honest about cost_bps in the label config (currently 14 bps in `e15b`) |
| 4 | **Bracket lifecycle hygiene** — persist both algo ids on the position, cancel the surviving leg on a venue close, cancel by id instead of “all algos on the symbol” | Removes the resting-orphan hazard and the cross-bot bracket deletion | none measured (risk) | 0R measured; removes an uncontrolled exit path | 0 | **M** | `SettleVenueClosedPositionAsync` (`BotTickExecutor.cs:1488-1550`), `CancelBracketAsync` (`BinanceFuturesTestnetBroker.cs:525-565`), new column/table for algo ids | an orphan that does fire would book a `CloseReason` at another trade’s level — the 29 exits within 20 bps of a prior level (of 196) are at chance, so treat as hygiene, not as a measured leak |
| 5 | **Post-only / limit entry at or inside the anchor, with a short expiry** | The 13 bps is the spread paid for crossing; a resting bid at the anchor earns it back | (a) entry | upper bound **+0.079R**; realistic **+0.03–0.05R** net of missed entries and adverse selection | up to +4.68 USDT | **M** | `BuildIntent` (`:1288-1360`, `Type = OrderType.Market` at `:1349`), `PlaceAndRecordAsync` (`:906-960`); brokers already implement LIMIT + TIF | fill-rate loss is the whole question — the trades that never come back are the winners. Must be A/B’d on a replay before touching the fleet; `MaxSlippageBps = 50` is currently unused as a guard |
| 6 | **Shorten the timeout clock** (12 → 4–6 bars, per bot `MaxHoldingPeriods`) | Timeout trades drift; the candle replay says −0.209R at 4 bars vs −0.430R at 12 | (d) time-stop | ~+0.05R cohort-wide (subset-biased estimate) | ~+0.9 USDT | **L** (config) | none (TradingBots.MaxHoldingPeriods) | subset is conditioned on surviving 12 bars; needs a full replay; already 8/12/16/24 per bot |
| 7 | **Bracket recentering after the fill** | Re-anchor TP/SL to `AverageEntryPrice` so R is symmetric about the fill | none | **0R** (same entry, same exit — no money moves); slightly negative if it widens TP | 0 | L | `BotTickExecutor.cs:1006-1025` | changes hit probabilities; do not sell it as a P&L fix |
| 8 | **`workingType = MARK` instead of `CONTRACT_PRICE`** | Avoid triggers on last-price wicks; a mark trigger is smoother | (b) exit (maybe) | unquantified; would not fix the same-bar spread gap | – | L | `BinanceFuturesTestnetBroker.cs:281` | MARK can trigger *less* often on a thin testnet book; measure trigger-vs-fill first (see §6 test) |
| 9 | **Enter at the signal close rather than the next tick** | Tempting, but the lag costs ~1 bps: close→fill-bar-open is +1.0 bps mean, and slip is flat across 0–300 s of lag | (a) entry | **≈ +0.005R** | ≈ +0.2 USDT | M (CadenceSeconds 60 → fewer) | `TradingOptions`/scheduler cadence | near-zero payoff; the spread, not the delay, is the cost |
| 10 | **Record the venue commission / stop booking zero-fee rows** | 42 rows `FeesPaid = 0` (38 in the pre-bracket era) hide 0.014R of measured fee cost | (c) fees (measurement) | 0R real | 0 | already in tree (`TryReadVenueCommissionAsync`, `:1671-1693`) | – | – |

Not a fix but a measurement blocker: `MarketCandles` stores every scanner window under
`Symbol = '*'` (5,515 rows, one symbol value) so no per-symbol candle replay exists in the DB;
the December 19-symbol CSV download (`src/signal-ml/data/incoming_2026-12/5m_daily_dec`) is
the only price source that can be joined, and it covers 172/351 cohort rows.

### Expected effect of the top three

`−0.404R → −0.404 + 0.078 (fix 1) + 0.06 (fix 2) + 0.016 (fix 3) ≈ −0.25R`, of which the
remaining execution cost is entry spread (~0.079R) and residual exit/fee slippage. Closing the
rest needs fix 5, whose value is not knowable without a replay.

---

## Appendix: queries and scripts

All SQL ran through
`docker exec -i crypto-signal-db-1 psql -U crypto_signal -d crypto_signal -A -F'|' -f - < tmp/<file>.sql`
(scratch under `tmp/`, not committed). Python ran the repo venv
`src/signal-ml/.venv/bin/python`. Production klines: the 19-symbol December download.

### Q-COHORT (the filter and the count)

```sql
select "CloseReason", count(*) from "BotPositions" p join "TradingBots" b on b."Id"=p."BotId"
where b."TakeProfitAtrMultiple"=2.0 and b."StopLossAtrMultiple"=2.0 and p."Status"=2
group by 1 order by 1;
-- 1|120  2|141  3|83  5|7   total 351
```

### Q-DECOMP (the §1 table, one query)

```sql
with coh as (
  select p."Id", p."Symbol", p."Direction" d, p."CloseReason" cr, p."Quantity" q,
         p."AverageEntryPrice" entry, p."AverageExitPrice" ex, p."TakeProfitPrice" tp,
         p."StopLossPrice" sl, p."FeesPaid" fees, p."RealizedPnl" pnl, p."BarsHeld" bars,
         case when p."TakeProfitPrice" > p."StopLossPrice" then 1 else -1 end dir,
         (p."TakeProfitPrice" + p."StopLossPrice")/2 anchor,
         abs(p."TakeProfitPrice" - p."StopLossPrice")/4 atr,
         abs(p."TakeProfitPrice" - p."StopLossPrice")/2 rprice
  from "BotPositions" p join "TradingBots" b on b."Id"=p."BotId"
  where b."TakeProfitAtrMultiple"=2.0 and b."StopLossAtrMultiple"=2.0 and p."Status"=2),
m as (
  select c.*, rprice*q as r_usdt,
    (entry-anchor)*dir/(2*atr) as ce_r,
    case when cr=1 then (tp-ex)*dir/(2*atr)
         when cr=2 then (sl-ex)*dir/(2*atr) end as cx_r,
    case when cr in (3,5) then (ex-anchor)*dir/(2*atr) else 0 end as t_r,
    case when cr=1 then 1.0 when cr=2 then -1.0 else 0.0 end as design_r,
    fees/rprice/q as fee_r
  from coh c)
select count(*) n, round(sum(r_usdt),2) sum_r_usdt, round(avg(r_usdt),4) mean_r_usdt,
  round(avg(pnl/r_usdt),4) realized_net_r, round(sum(pnl),3) realized_usdt,
  round(avg(design_r),4) design_r, round(sum(design_r*r_usdt),3) design_usdt,
  round(-avg(ce_r),4) entry_slip_r, round(-sum(ce_r*r_usdt),3) entry_usdt,
  round(-avg(coalesce(cx_r,0)),4) exit_slip_r, round(-sum(coalesce(cx_r,0)*r_usdt),3) exit_usdt,
  round(-avg(fee_r),4) fees_r, round(-sum(fees),3) fees_usdt,
  round(avg(t_r),4) time_r, round(sum(t_r*r_usdt),3) time_usdt,
  round(avg(pnl/r_usdt)-(avg(design_r)-avg(ce_r)-avg(coalesce(cx_r,0))-avg(fee_r)+avg(t_r)),4) residual_r,
  round(sum(pnl)-(sum(design_r*r_usdt)-sum(ce_r*r_usdt)-sum(coalesce(cx_r,0)*r_usdt)-sum(fees)+sum(t_r*r_usdt)),3) residual_usdt
from m;
-- n=351 sum_r_usdt=60.17 mean_r_usdt=0.1714 realized_net_r=-0.4037 realized_usdt=-22.452
-- design=-0.0598/-2.982  entry=-0.0794/-4.677  exit=-0.0748/-3.081
-- fees=-0.0740/-3.368     time=-0.0373/-2.522   residual=-0.0783/-5.822
```

### Q-CLOSES (venue vs local close, bracket placement)

```sql
with cohort as (
  select p.* from "BotPositions" p join "TradingBots" b on b."Id"=p."BotId"
  where b."TakeProfitAtrMultiple"=2.0 and b."StopLossAtrMultiple"=2.0 and p."Status"=2),
br as (
  select "BotPositionId", bool_or("Summary" like 'Protective bracket placed%') placed
  from "BotAuditEvents" where "Summary" like 'Protective bracket%' group by 1)
select c."CloseReason", c."ClosedByOrderIntentId" is not null as local_close,
       coalesce(br.placed::text,'no audit') placed, count(*)
from cohort c left join br on br."BotPositionId"=c."Id" group by 1,2,3 order by 1,2,3;
-- 1|f|false 5  | 1|f|true 102 | 1|t|no audit 13
-- 2|f|false 10 | 2|f|true 111 | 2|t|no audit 20
-- 3|t|false 7  | 3|t|true 75  | 3|t|no audit 1  | 5|f|true 7
```

### Q-OVERLAP (cross-bot stacking; §5)

```sql
select b."Name", p."Symbol", p."OpenedAt", p."ClosedAt", p."AverageEntryPrice",
       p."AverageExitPrice", p."Quantity", p."RealizedPnl"
from "BotPositions" p join "TradingBots" b on b."Id"=p."BotId"
where p."Symbol"='BIGTIMEUSDT' and p."OpenedAt" between '2026-12-27 12:00+00' and '2026-12-27 12:45+00'
order by p."OpenedAt";
-- 7 rows, fleet-16/10/18/09/17/19/02, qty 1908 each, open 12:40:12.676 .. 12:40:14.132,
-- all ClosedAt 13:00:38.499, all RealizedPnl -1.2714244
select count(distinct "ExchangeConnectionId") from "TradingBots";  -- 1
```

### Q-FEES

```sql
select "IsMaker", count(*), round(avg("Fee"/nullif("Price"*"Quantity",0))*1e4::numeric,2) bps
from "OrderFills" group by 1;   -- NULL|550|3.96
```

### Q-CANDLES (the python used for §2.4, §4 and §6)

```python
# src/signal-ml/.venv/bin/python ; cohort exported with \copy ... to stdout csv header
c = pd.read_csv('tmp/cohort.csv')
c['dir']     = np.where(c.tp > c.sl, 1, -1)
c['anchor']  = (c.tp + c.sl) / 2
c['atr']     = (c.tp - c.sl).abs() / 4
c['R_usdt']  = 2 * c.atr * c.qty
c['cost_e_R']= (c.entry - c.anchor) * c.dir / (2 * c.atr)
c['cost_x_R']= np.where(c.CloseReason == 1, (c.tp - c.exit) * c.dir / (2 * c.atr),
               np.where(c.CloseReason == 2, (c.sl - c.exit) * c.dir / (2 * c.atr), np.nan))
c['T_R']     = np.where(c.CloseReason.isin([3,5]), c.dir*(c.exit-c.anchor)/(2*c.atr), np.nan)
c['design_R']= np.where(c.CloseReason==1, 1.0, np.where(c.CloseReason==2, -1.0, 0.0))
c['lag_s']   = (c.OpenedAt - (c.candle + pd.Timedelta(minutes=5))).dt.total_seconds()

D = 'src/signal-ml/data/incoming_2026-12/5m_daily_dec'
d = pd.concat([pd.read_csv(f, usecols=['timestamp','open','high','low','close'])
               for f in glob.glob(f'{D}/{sym}/{sym}-5m-2026-12-*.csv')])
d['ts'] = pd.to_datetime(d.timestamp, format='ISO8601', utc=True)
d = d.drop_duplicates('ts').set_index('ts').sort_index()

# entry side
t_sig  = r.candle                                  # OpenedFromCandleOpenTime
t_fill = r.OpenedAt.floor('5m')                    # bar the fill lands in
gap_close_to_baropen = (d.at[t_fill,'open'] - d.at[t_sig,'close']) * r.dir / d.at[t_sig,'close'] * 1e4
gap_baropen_to_entry = (r.entry - d.at[t_fill,'open']) * r.dir / d.at[t_sig,'close'] * 1e4

# path: first bracket touch from the fill bar to the close bar
for ts, bar in d.loc[t_fill : r.ClosedAt.floor('5m')].iterrows():
    if r.dir == 1:
        if bar.low  <= r.sl: hit = ('SL', ts); break
        if bar.high >= r.tp: hit = ('TP', ts); break
    else:
        if bar.high >= r.sl: hit = ('SL', ts); break
        if bar.low  <= r.tp: hit = ('TP', ts); break

# timeout counterfactual / horizon scan: same loop over
# d.loc[r.ClosedAt.floor('5m') : +MaxHoldingPeriods*5m] and
# d.loc[r.OpenedAt.floor('5m') : +N*5m] for N in (2,4,6,8,10,12), marking to the bar close
# when no level is touched.
```

Outputs as quoted: lag mean 81.7 s / median 58.8 / p10 15.9 / p90 207.7;
`anchor − signal close` 0.0 bps median (n=136); `close → fill-bar open` +1.0 bps mean;
`fill-bar open → entry` +18.1 mean / +11.7 median; label-vs-path crosstab of §4.3;
TP same-bar 0.212 ATR vs later-bar 0.326 ATR; timeout counterfactual −0.308R (n=38);
horizon scan −0.303 / −0.209 / −0.230 / −0.273 / −0.329 / −0.430.
