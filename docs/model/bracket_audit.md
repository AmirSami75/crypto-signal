# Bracket-alignment audit: scanner model price vs bot execution

**Scope.** Read-only audit of the `crypto-signal` repo and its live Postgres snapshot (`crypto-signal-db-1`). All figures below come from one consistent SQL statement snapshot: **40 non-deleted `TradingBots`** (all `Kind = 1` / Scanner, `StrategyKey` null) and **385 closed `BotPositions`** (`Status = 2`). Every closed position joined through `OpenedByOrderIntentId -> OrderIntents -> StrategyDecisions` (385/385 rows; all 385 `StrategyDecisions.ReasonCode = 'scanner_signal'`). The database is live, so these are snapshot counts, not a moving target. No code, config, data, or git state was changed.

## 1. Mechanics confirmed from source

- **The scanner prices the model at a 1.5 / 1.0 ATR bracket.** `ScannerOptions.ModelTakeProfitAtr` defaults to `1.5` and `ModelStopLossAtr` defaults to `1.0` (`src/backend/src/CryptoSignal.Api/Application/Trading/Execution/MarketScannerService.cs:317-318`; `ModelEnabled` at `:314`, `ModelMinimumConfidence` at `:321`). `appsettings.json:154-155` sets `ModelTakeProfitAtr: 1.5` and `ModelStopLossAtr: 1.0`, with `ModelEnabled: true` (`:153`) and `ModelMinimumConfidence: 0.45` (`:159`). `appsettings.Development.json` has no `Scanner` section — it only overrides `Trading` (`:14-20`, including `ScannerMinimumScore: 0.05` at `:20`) — so the base `Scanner` values bind in Development. Both files are JSONC; comments were stripped before reading.
- **The engine is asked to price that 1.5 / 1.0 bracket.** `MarketScannerService` builds `MlScanModelSpec(settings.ModelTakeProfitAtr, settings.ModelStopLossAtr, ...)` at `MarketScannerService.cs:157-164` and passes it to `engine.ScanSymbolsAsync` (`:166-172`). The model row is authoritative for its symbol and its `ScannerSignal.Score` is the model's expected points/R (or calibrated confidence when no points head is available) (`MarketScannerService.cs:203-204`, `:215-238`). The scanner-options `DefaultTakeProfitAtr` / `DefaultStopLossAtr` are also 1.5 / 1.0 (`appsettings.json:149-150`).
- **Scanner bots do not re-price the signal with the engine.** `BotTickExecutor` routes `BotKind.Scanner` into `RunScannerBotAsync` and returns before the model-consult path (`BotTickExecutor.cs:234-246`). They claim a `ScannerSignal` and execute it; the stored `Score` was computed by the scanner/model for the 1.5 / 1.0 ATR bracket.
- **Execution rebuilds the bracket from the bot's own ATR multiples.** Stop-tradeability filtering uses `bot.StopLossAtrMultiple ?? 1.0` (`BotTickExecutor.cs:489`, `:505-506`). Once claimed, `tpAtrMultiple = bot.TakeProfitAtrMultiple ?? 1.5` and `slAtrMultiple = bot.StopLossAtrMultiple ?? 1.0` (`:577-580`), and TP/SL are set off the signal's ATR at `entryPrice ± multiple * atr` (`:581-599`; percent fields only when ATR is unavailable). The decision records `ExpectedValue = candidate.Score` (`:615-618`) — the 1.5 / 1.0 model ranking number — beside TP/SL built from the bot's multiples (`:619-622`). The position stores the intent's TP/SL (`BotTickExecutor.cs:1149-1150`) while `AverageEntryPrice` is the fill average (`:1131`, `:1146`), so distance measured from fill can also differ from the decision bracket.

## 2. Bot population by configured bracket

All 40 bots are Scanner-kind. There are 27 distinct `(TakeProfitAtrMultiple, StopLossAtrMultiple, MinimumConfidence)` combinations; only 6 bots (15%) use the scanner's 1.5 / 1.0 bracket and **34 bots (85%) execute a different bracket**.

| TP ATR | SL ATR | Min confidence | Bots | Bot names |
|---:|---:|---:|---:|---|
| 1.5 | 1 | 0.46 | 1 | fleet-15 |
| 1.5 | 1 | 0.48 | 1 | fleet-36 |
| 1.5 | 1 | 0.5 | 2 | fleet-01, fleet-22 |
| 1.5 | 1 | 0.52 | 1 | fleet-08 |
| 1.5 | 1 | 0.54 | 1 | fleet-29 |
| 1.5 | 1.5 | 0.44 | 1 | fleet-27 |
| 1.5 | 1.5 | 0.46 | 2 | fleet-13, fleet-34 |
| 1.5 | 1.5 | 0.5 | 1 | fleet-20 |
| 1.5 | 1.5 | 0.54 | 1 | fleet-06 |
| 2 | 1.5 | 0.46 | 1 | fleet-30 |
| 2 | 1.5 | 0.48 | 2 | fleet-23, fleet-37 |
| 2 | 1.5 | 0.52 | 3 | fleet-02, fleet-09, fleet-16 |
| 2 | 2 | 0.44 | 2 | fleet-03, fleet-38 |
| 2 | 2 | 0.48 | 2 | fleet-24, fleet-31 |
| 2 | 2 | 0.5 | 3 | binance-demo-scanner-5m, fleet-10, fleet-17 |
| 2.5 | 1.5 | 0.44 | 2 | fleet-14, fleet-28 |
| 2.5 | 1.5 | 0.48 | 1 | fleet-35 |
| 2.5 | 1.5 | 0.5 | 1 | fleet-07 |
| 2.5 | 1.5 | 0.54 | 1 | fleet-21 |
| 2.5 | 2 | 0.44 | 1 | fleet-32 |
| 2.5 | 2 | 0.46 | 2 | fleet-04, fleet-39 |
| 2.5 | 2 | 0.5 | 1 | fleet-11 |
| 2.5 | 2 | 0.52 | 1 | fleet-18 |
| 2.5 | 2 | 0.54 | 1 | fleet-25 |
| 3 | 2 | 0.46 | 2 | fleet-05, fleet-33 |
| 3 | 2 | 0.48 | 2 | fleet-12, fleet-19 |
| 3 | 2 | 0.52 | 1 | fleet-26 |

## 3. Closed-position performance by bracket combo

Outcome definition: win = `RealizedPnl > 0` (2 zero-PnL trade(s) count as non-wins). Across all 385 closed trades: 145 wins (37.66%), sum `RealizedPnl` = -34.2615, mean = -0.0890, mean bars held = 6.38, mean fee = 0.011570, mean |TP-entry|/entry = 1.7610%, mean |SL-entry|/entry = 1.9221%. Distances are measured from the position's actual `AverageEntryPrice` to its stored bracket levels.

### 3.1 Outcome metrics

| TP ATR | SL ATR | Trades | Wins | Win rate | Sum RealizedPnl | Mean RealizedPnl | Mean bars held | Mean fees |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.5 | 1 | 5 | 0 | 0.00% | -4.0267 | -0.8053 | 7.20 | 0.031330 |
| 1.5 | 1.5 | 8 | 3 | 37.50% | 0.4018 | 0.0502 | 7.50 | 0.017293 |
| 2 | 1.5 | 10 | 2 | 20.00% | -6.8044 | -0.6804 | 5.00 | 0.039913 |
| 2 | 2 | 344 | 137 | 39.83% | -19.2044 | -0.0558 | 6.39 | 0.009184 |
| 2.5 | 1.5 | 6 | 2 | 33.33% | 0.0165 | 0.0028 | 7.00 | 0.021626 |
| 2.5 | 2 | 6 | 0 | 0.00% | -2.7248 | -0.4541 | 7.17 | 0.041297 |
| 3 | 2 | 6 | 1 | 16.67% | -1.9197 | -0.3199 | 4.83 | 0.037289 |
| **Total** |  | **385** | **145** | **37.66%** | **-34.2615** | **-0.0890** | **6.38** | **0.011570** |

### 3.2 Executed bracket distances and break-even win rate

`Break-even (observed)` = mean SL distance / (mean TP distance + mean SL distance), using the mean absolute distances in this table and ignoring costs. `Break-even incl. fees` adds mean round-trip fee as % of entry notional to the loss leg: `(mean SL% + mean fee% of notional) / (mean TP% + mean SL%)`; it is illustrative, not a full cost model. `Nominal ATR break-even` = SL multiple / (TP multiple + SL multiple), i.e. the ratio if distances were exactly the configured ATR multiples from the signal entry.

| TP ATR | SL ATR | Trades | Mean TP distance | Mean SL distance | Mean fee % notional | Break-even (observed) | Break-even incl. fees | Nominal ATR break-even |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.5 | 1 | 5 | 1.7529% | 0.4974% | 0.3190% | 22.11% | 36.28% | 40.00% |
| 1.5 | 1.5 | 8 | 6.0389% | 6.2806% | 0.1729% | 50.98% | 52.38% | 50.00% |
| 2 | 1.5 | 10 | 2.2950% | 1.8136% | 0.3992% | 44.14% | 53.86% | 42.86% |
| 2 | 2 | 344 | 1.6061% | 1.8432% | 0.0926% | 53.44% | 56.12% | 50.00% |
| 2.5 | 1.5 | 6 | 2.7958% | 1.4259% | 0.2168% | 33.78% | 38.91% | 37.50% |
| 2.5 | 2 | 6 | 1.7499% | 2.3582% | 0.4147% | 57.40% | 67.50% | 44.44% |
| 3 | 2 | 6 | 3.0291% | 2.0622% | 0.3736% | 40.50% | 47.84% | 40.00% |

The only combo with a material sample is 2 / 2 (344/385 = 89.4%); its win rate 39.83% is below both its observed break-even (53.44%) and its nominal ATR break-even (50.00%), and fees raise the bar further. Every other combo is small (see table), so their win rates are descriptive only; none exceeds its break-even.

Mean distances are skewed by low-priced instruments where one ATR multiple spans a very large share of price (e.g. GUAUSDT with ATR 0.00139 and TP/SL distances ~20.3% / ~20.5%) and by entry-fill versus signal-entry quantization (e.g. SKYAIUSDT and BANUSDT where fill placement makes the stored SL closer to fill than TP). 13/385 trades in this snapshot have a TP or SL distance above 6%; such outliers explain why observed break-even in small combos can differ sharply from the nominal ATR ratio.

### 3.3 CloseReason distribution

Enum mapping (`Domain/Enums/Trading/PositionCloseReason.cs`): 1 = TakeProfitTouched, 2 = StopLossTouched, 3 = MaxHoldingPeriodsReached, 5 = Manual (4 = DirectionReversed, 6 = KillSwitch, 7 = BotFaulted; none observed).

| TP ATR | SL ATR | TP touched | SL touched | Timeout (max holding) | Manual | Total |
|---:|---:|---:|---:|---:|---:|---:|
| 1.5 | 1 | 0 | 3 | 2 | 0 | 5 |
| 1.5 | 1.5 | 1 | 3 | 4 | 0 | 8 |
| 2 | 1.5 | 2 | 6 | 2 | 0 | 10 |
| 2 | 2 | 119 | 137 | 81 | 7 | 344 |
| 2.5 | 1.5 | 2 | 2 | 2 | 0 | 6 |
| 2.5 | 2 | 0 | 5 | 1 | 0 | 6 |
| 3 | 2 | 0 | 4 | 2 | 0 | 6 |
| **Total** |  | **124** | **160** | **94** | **7** | **385** |

## 4. Bots whose bracket differs from the scanner's 1.5 / 1.0

All 34 mismatched bots (of 40). Delta columns compare the bot's configured ATR multiple with the scanner model's 1.5 TP / 1.0 SL bracket used to compute the signal's model price. Nominal R:R is `TP multiple / SL multiple` (model bracket = 1.5).

| Bot | TP ATR | SL ATR | Min conf | Δ TP vs 1.5 | Δ SL vs 1.0 | Nominal R:R | Closed trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| fleet-06 | 1.5 | 1.5 | 0.54 | +0.0% | +50.0% | 1.00 | 0 |
| fleet-13 | 1.5 | 1.5 | 0.46 | +0.0% | +50.0% | 1.00 | 4 |
| fleet-20 | 1.5 | 1.5 | 0.5 | +0.0% | +50.0% | 1.00 | 0 |
| fleet-27 | 1.5 | 1.5 | 0.44 | +0.0% | +50.0% | 1.00 | 3 |
| fleet-34 | 1.5 | 1.5 | 0.46 | +0.0% | +50.0% | 1.00 | 1 |
| fleet-02 | 2 | 1.5 | 0.52 | +33.3% | +50.0% | 1.33 | 1 |
| fleet-09 | 2 | 1.5 | 0.52 | +33.3% | +50.0% | 1.33 | 1 |
| fleet-16 | 2 | 1.5 | 0.52 | +33.3% | +50.0% | 1.33 | 1 |
| fleet-23 | 2 | 1.5 | 0.48 | +33.3% | +50.0% | 1.33 | 1 |
| fleet-30 | 2 | 1.5 | 0.46 | +33.3% | +50.0% | 1.33 | 4 |
| fleet-37 | 2 | 1.5 | 0.48 | +33.3% | +50.0% | 1.33 | 2 |
| binance-demo-scanner-5m | 2 | 2 | 0.5 | +33.3% | +100.0% | 1.00 | 333 |
| fleet-03 | 2 | 2 | 0.44 | +33.3% | +100.0% | 1.00 | 2 |
| fleet-10 | 2 | 2 | 0.5 | +33.3% | +100.0% | 1.00 | 1 |
| fleet-17 | 2 | 2 | 0.5 | +33.3% | +100.0% | 1.00 | 1 |
| fleet-24 | 2 | 2 | 0.48 | +33.3% | +100.0% | 1.00 | 2 |
| fleet-31 | 2 | 2 | 0.48 | +33.3% | +100.0% | 1.00 | 3 |
| fleet-38 | 2 | 2 | 0.44 | +33.3% | +100.0% | 1.00 | 2 |
| fleet-07 | 2.5 | 1.5 | 0.5 | +66.7% | +50.0% | 1.67 | 0 |
| fleet-14 | 2.5 | 1.5 | 0.44 | +66.7% | +50.0% | 1.67 | 3 |
| fleet-21 | 2.5 | 1.5 | 0.54 | +66.7% | +50.0% | 1.67 | 0 |
| fleet-28 | 2.5 | 1.5 | 0.44 | +66.7% | +50.0% | 1.67 | 1 |
| fleet-35 | 2.5 | 1.5 | 0.48 | +66.7% | +50.0% | 1.67 | 2 |
| fleet-04 | 2.5 | 2 | 0.46 | +66.7% | +100.0% | 1.25 | 2 |
| fleet-11 | 2.5 | 2 | 0.5 | +66.7% | +100.0% | 1.25 | 0 |
| fleet-18 | 2.5 | 2 | 0.52 | +66.7% | +100.0% | 1.25 | 1 |
| fleet-25 | 2.5 | 2 | 0.54 | +66.7% | +100.0% | 1.25 | 0 |
| fleet-32 | 2.5 | 2 | 0.44 | +66.7% | +100.0% | 1.25 | 1 |
| fleet-39 | 2.5 | 2 | 0.46 | +66.7% | +100.0% | 1.25 | 2 |
| fleet-05 | 3 | 2 | 0.46 | +100.0% | +100.0% | 1.50 | 3 |
| fleet-12 | 3 | 2 | 0.48 | +100.0% | +100.0% | 1.50 | 0 |
| fleet-19 | 3 | 2 | 0.48 | +100.0% | +100.0% | 1.50 | 2 |
| fleet-26 | 3 | 2 | 0.52 | +100.0% | +100.0% | 1.50 | 0 |
| fleet-33 | 3 | 2 | 0.46 | +100.0% | +100.0% | 1.50 | 1 |

Aligned with the scanner's 1.5 / 1.0 bracket (6 bots): fleet-01, fleet-08, fleet-15, fleet-22, fleet-29, fleet-36. Of these, fleet-01, fleet-15, fleet-22, fleet-36 have closed trades; fleet-08, fleet-29 have none.

Bots with no closed positions (10): fleet-06, fleet-07, fleet-08, fleet-11, fleet-12, fleet-20, fleet-21, fleet-25, fleet-26, fleet-29. Together with the 30 bots that have closed trades this accounts for all 40 bots.

## 5. What an alignment fix would have to change

An alignment fix has to make the bracket the model prices and the bracket the bot executes the same bet: either pin every Scanner bot to 1.5 / 1.0 ATR TP and 1.0 ATR SL, or pass each bot's `(TakeProfitAtrMultiple, StopLossAtrMultiple)` into the model scan spec and rank/filter proposals using expected R priced at that bot's own bracket. Because `ScannerSignal` stores one `Score`/`AtrAtSignal` per symbol and the scanner runs one model pass per interval, supporting heterogeneous bots requires either re-pricing per bracket cohort (one scanner pass per distinct bracket) or bucketing bots by bracket and having each cohort consume only signals priced for its bracket; otherwise the 34/40 mismatched bots keep ranking trades on expected R computed for a bracket they do not take. The claim/execution path should also enforce that the bracket recorded on `StrategyDecision`/`BotPosition` is the one the signal was priced with, and preserve that geometry through tick quantization and entry fill, since observed filled distances already diverge from the configured multiples on low-priced symbols. Finally, thresholds and calibration (`ScannerMinimumScore`, `ModelMinimumConfidence`, expected holding horizon, and any retraining) must be re-validated against the aligned bracket by replay before treating the resulting win rate as evidence; changing bot multiples without re-pricing the model would just move the same mismatch.

## 6. Reconciliation

- Bots: 40 total = 34 mismatched + 6 aligned; 40 accounted for.
- Closed trades: 385 total (raw `BotPositions` Status=2 = 385; all joined) = 5 (1.5/1) + 8 (1.5/1.5) + 10 (2/1.5) + 344 (2/2) + 6 (2.5/1.5) + 6 (2.5/2) + 6 (3/2).
- Per-combo trade count sum = 385 = 385.
- All 385/385 closed positions joined to `OrderIntents` -> `StrategyDecisions`; close-reason breakdown: 1=124, 2=160, 3=94, 4=0, 5=7, 6=0, 7=0; all ReasonCode = scanner_signal.
- Bot coverage: 30 bots with closed trades + 10 with none = 40.

