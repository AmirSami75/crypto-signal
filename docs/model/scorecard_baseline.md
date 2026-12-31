# Fleet Scorecard Baseline

- Captured at: 2026-12-27 13:27:01 (UTC)
- Date note: snapshot captured on 2026-12-27 UTC; closed trades span 2026-11-21 to 2026-12-27 UTC. The last-12-days section is anchored on the latest ClosedAt date in UTC rather than wall clock, so a frozen baseline is reproducible.

## 1. Overall (closed trades, Status = 2)

| Metric | Value |
|---|---|
| Closed count | 377 |
| Wins (> 0) | 140 |
| Losses (< 0) | 235 |
| Zero PnL | 2 |
| Win rate | 37.14% |
| Sum RealizedPnl (USDT) | -37.4755 |
| Mean RealizedPnl (USDT) | -0.0994 |
| Mean win (USDT) | 0.1229 |
| Mean loss (USDT) | -0.2327 |
| Realised win/loss ratio (|mean win| / |mean loss|) | 0.5283 |
| Total fees (USDT) | 4.1428 |
| Mean BarsHeld | 6.42 |

Consistency check: wins + losses + zero = 140 + 235 + 2 = 377 vs total 377 -> OK; win rate recomputed 37.14%.

## 2. By Direction

| Direction | Count | Wins | Win rate | Sum PnL (USDT) | Mean PnL (USDT) |
|---|---|---|---|---|---|
| 1 (Long) | 191 | 56 | 29.32% | -33.8833 | -0.1774 |
| 2 (Short) | 186 | 84 | 45.16% | -3.5921 | -0.0193 |

## 3. By CloseReason

| CloseReason | Count | Wins | Win rate | Sum PnL (USDT) | Mean PnL (USDT) |
|---|---|---|---|---|---|
| 1 (TakeProfitTouched) | 119 | 109 | 91.60% | 13.4747 | 0.1132 |
| 2 (StopLossTouched) | 157 | 1 | 0.64% | -46.5832 | -0.2967 |
| 3 (MaxHoldingPeriodsReached) | 94 | 26 | 27.66% | -4.2785 | -0.0455 |
| 5 (Manual) | 7 | 4 | 57.14% | -0.0885 | -0.0126 |

## 4. Last 12 days by ClosedAt date (UTC)

| Date (UTC) | Count | Wins | Win rate | Sum PnL (USDT) |
|---|---|---|---|---|
| 2026-12-27 | 44 | 5 | 11.36% | -23.5641 |

## 5. By bot (at least 5 closed trades, worst PnL first)

| Bot | TP ATR | SL ATR | N | Win rate | Sum PnL (USDT) |
|---|---|---|---|---|---|
| binance-demo-scanner-5m | 2.00 | 2.00 | 333 | 40.54% | -13.9114 |

## 6. Realised R-quality of the bracket

| Metric | Value |
|---|---|
| Wins with valid R denominator | 140 |
| Mean win R | 0.6743 |
| Losses with valid R denominator | 235 |
| Mean loss R | -2.0473 |
| Wins skipped by guard | 0 |
| Losses skipped by guard | 0 |

## 7. Confidence buckets (0.05 wide, via OrderIntents -> StrategyDecisions)

| Confidence bucket | Count | Wins | Win rate | Mean PnL (USDT) |
|---|---|---|---|---|
| 0.45-0.50 | 35 | 5 | 14.29% | -0.4064 |
| 0.50-0.55 | 254 | 103 | 40.55% | -0.0752 |
| 0.55-0.60 | 70 | 26 | 37.14% | -0.0396 |
| 0.60-0.65 | 16 | 6 | 37.50% | -0.0700 |
| 0.65-0.70 | 2 | 0 | 0.00% | -0.1260 |
