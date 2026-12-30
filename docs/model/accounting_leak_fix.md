# RealizedPnl accounting leak — root cause and fix (2026-12-27)

## 1. The 11 inconsistent rows

Reproduced against live Postgres (snapshot filter `CreatedAt <= 2026-12-27 13:41:36.198535+00`,
closed bots with `TakeProfitAtrMultiple = 2.0` and `StopLossAtrMultiple = 2.0`). The reconstruction is

```
recon = dir * (AverageExitPrice - AverageEntryPrice) * Quantity - FeesPaid
      where dir = +1 when Direction = 1 (Long), -1 otherwise
ratio = RealizedPnl / recon
```

Eleven rows have `|ratio|` between 2.49 and 7.27 (all are venue-bracket closes, `CloseReason` 1/2;
no local-close `3` or manual `5` row is affected). They cluster into exactly five symbol/close-time
batches, one per exchange-connection-wide simultaneous close.

| Id | Symbol | CloseReason | Qty | AvgEntry | AvgExit | FeesPaid | RealizedPnl | Recon | Ratio | OpenedAt (UTC) | ClosedAt (UTC) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 01a2b743-f713-7a0a-91c5-a3c081291083 | SKYAIUSDT | 2 | 92 | 0.10864 | 0.10639 | 0.03903643 | -1.52595643 | -0.2460 | 6.20 | 11:30:14.419 | 11:40:31.235 |
| 01a2b751-b4da-71b8-a0c8-2dd48d58b875 | SKYAIUSDT | 2 | 94 | 0.10743 | 0.1058818138 | 0.08928891 | -1.20920891 | -0.2348 | 5.15 | 11:45:14.970 | 13:18:06.511 |
| 01a2b79f-a2da-7705-80e8-02f4d0ae6d05 | SKYAIUSDT | 2 | 95 | 0.10525 | 0.1029235125 | 0.02435657 | -0.98583657 | -0.2454 | 4.02 | 13:10:22.170 | 13:18:06.511 |
| 01a2b7a6-fd70-7c70-b4ff-4b32c6bc6b8b | BLESSUSDT | 1 | 852 | 0.01175 | 0.01194 | 0.05043414 | 0.81008586 | 0.1114 | 7.27 | 13:18:24.113 | 13:28:02.936 |
| 01a2b7a9-1ae1-758e-b4ae-3abe4f7f4820 | BLESSUSDT | 1 | 852 | 0.01173 | 0.01194 | 0.04042314 | 0.82009686 | 0.1385 | 5.92 | 13:20:42.722 | 13:28:02.936 |
| 01a2b7b0-ec18-7407-8cf5-4d96bde50caa | BLESSUSDT | 1 | 848 | 0.01206 | 0.01214 | 0.03078240 | 0.17273760 | 0.0371 | 4.66 | 13:29:15.033 | 13:30:31.993 |
| 01a2b784-0693-7002-99fd-d0eaeddfa7d7 | BIGTIMEUSDT | 2 | 1908 | 0.00524 | 0.00515 | 0.06938441 | -1.27142441 | -0.2411 | 5.27 | 12:40:12.692 | 13:00:38.499 |
| 01a2b784-07fa-78b9-b6f5-e7662c0242aa | BIGTIMEUSDT | 2 | 1908 | 0.00524 | 0.00515 | 0.06938441 | -1.27142441 | -0.2411 | 5.27 | 12:40:13.051 | 13:00:38.499 |
| 01a2b79a-c774-71d5-9750-fb32c96a4596 | BEATUSDT | 2 | 199 | 0.05010 | 0.04926 | 0.02965896 | -0.53113896 | -0.1968 | 2.70 | 13:05:03.861 | 13:33:41.040 |
| 01a2b79a-c793-7032-9311-9a5ea62340ef | BEATUSDT | 2 | 199 | 0.05010 | 0.04926 | 0.02965896 | -0.53113896 | -0.1968 | 2.70 | 13:05:03.891 | 13:33:41.040 |
| 01a2b79b-5f48-7af7-8a72-5ceab051f9ee | IDOLUSDT | 2 | 332 | 0.03014 | 0.02988 | 0.02988996 | -0.28884996 | -0.1162 | 2.49 | 13:05:42.729 | 13:29:00.420 |

The full DB query returns 25 such rows today (the 11 above plus later batches such as INITUSDT opened
13:50 UTC) — all on the venue-close path (`CloseReason IN (1,2)`), all from bots sharing one
`ExchangeConnectionId` (`01a1fd0f-88d0-73bc-9f5d-ad941c9155e0`).

### Proof that the values are account-wide sums

`01a2b743-f713` (SKYAIUSDT, qty 92) was one of five bots closing at `11:40:31.235` on the same
symbol/side: three positions of 92 and two of 88, total 452 units. Summing each bot's own
quantity-consistent gross PnL gives `3 * (-0.207) + 2 * (-0.433) = -1.487`. The stored
`RealizedPnl + FeesPaid = -1.52595643 + 0.03903643 = -1.48692` — exactly the five-position total.
`FeesPaid / (Quantity * AverageExitPrice)` is ~40 bps = 5 × the 8 bps round-trip fee. The same check
holds for the BLESS batch (`RealizedPnl + FeesPaid = 0.86052 = 2*0.1619 + 3*0.1789`) and BIGTIME
(6 bots, quantity 11,448). So each row was booked with the venue's whole-batch realized PnL and
whole-batch commissions while keeping only its own quantity/entry/exit.

## 2. Root cause

`BotTickExecutor.SettleVenueClosedPositionAsync` trusted `report.RealizedPnl - report.Fees` and
`position.FeesPaid = report.Fees`. `BinanceFuturesTestnetBroker.TryReadCloseAsync` builds that report
from `/fapi/v1/userTrades?symbol=<symbol>&startTime=<openedAt-1m>` — trade history is **per exchange
connection**, not per position. Every fleet bot on that connection trades the same symbol, so all
co-closing fills (and their commissions, both opening and closing sides) land in the same response.
It summed `realizedPnl` and `commission` over every trade for the symbol, making the report an
account-wide aggregate, not this position's close. Because all co-closing bots fill at the same
trigger price, `ExitPrice` (weighted average) happened to be right and hid the bug; `RealizedPnl`
and `FeesPaid` were inflated by the number of co-closing positions (2.5–7.3× observed).

No quantity-precision, notional-vs-base, partial-fill or mark-price hypothesis fits: `Quantity` is
base quantity and the reconstruction matches the venue total to the cent when summed across the batch.
Local closes (`BotTickExecutor.cs:1175`) are unaffected because they use only the bot's own order fill.

## 3. Fix (surgical)

1. `Application/Trading/Models/ProtectiveBracket.cs` — `VenueCloseReport` gains
   `ClosedQuantity` and `ClosingFees` (defaults 0 so existing construction stays valid). The old
   `RealizedPnl`/`Fees` fields remain documented as account-wide venue totals, not position facts.
2. `Application/Trading/Brokers/BinanceFuturesTestnetBroker.cs` — while reading `userTrades`, also
   accumulate `closingFees` for the closing-side trades only, and return `closedQty` and
   `closingFees` on the report. One line in the closing branch, one in the report constructor.
3. `Application/Trading/Models/PositionAccounting.cs` — new pure function `SettleVenueClose(...)`:
   allocates `venueClosingFees * quantity / venueClosedQuantity` as this position's closing fee,
   adds it to the opening fee already recorded in `FeesPaid`, reconstructs gross PnL from **this**
   position's entry/exit/quantity/direction, and returns `(FeesPaid, RealizedPnl)`.
4. `Application/Trading/Execution/BotTickExecutor.cs` — `SettleVenueClosedPositionAsync` replaces
   `position.FeesPaid = report.Fees; position.RealizedPnl = report.RealizedPnl - report.Fees;` with
   `PositionAccounting.SettleVenueClose(...)` using the position's own entry/quantity and the
   report's closing-only fee share and closed quantity. Audit detail now records the settled
   per-position values plus the venue batch totals.

Opening fees were already recorded per position at open (`FeesPaid = feePaid` from the bot's own
commission), so adding only the allocated closing fee produces the position's round-trip cost.

### Unit tests

- `tests/CryptoSignal.Tests/PositionAccountingTests.cs::Settles_a_shared_connection_venue_close_from_its_own_quantity_and_entry`
  reproduces the SKYAI batch (5 bots, 452 units, 0.019235 closing fees) for the 92-unit/0.10864
  bot and asserts `RealizedPnl` is `-0.207 - fees` (≈ -0.2149), not the old -1.52595643. It does
  not compile/run against the pre-fix code (the settlement helper did not exist) and the old
  arithmetic yields the asserted-wrong 7.18× figure.
- `BinanceFuturesTestnetProtectiveOrderTests::Reconstructs_the_close_from_the_venues_own_trades`
  now also asserts `ClosedQuantity = 100` and `ClosingFees = 0.0012` (closing side only, while
  `Fees = 0.0024` still covers both sides).

### Tests run

```
docker exec crypto-signal-api-1 sh -c 'cd /workspace/src/backend && dotnet test tests/CryptoSignal.Tests/CryptoSignal.Tests.csproj --no-restore -p:NuGetAudit=false -v q'
Passed! - Failed: 0, Passed: 97, Skipped: 0, Total: 97
```

(96 existing tests + 1 new test. Note: the test project's `obj/project.assets.json` had a host path
(`/home/sudoix/.nuget/packages`) that does not exist in the container; restored once inside the
container with `NUGET_PACKAGES=/tmp/nuget dotnet restore ... --ignore-failed-sources` before running.)

## 4. Historical rows / backfill note (NOT executed)

Yes, the 11 rows (and the other 14 rows with the same venue-close signature, 25 total) should be
corrected before any scorecard reads them: their `RealizedPnl` is wrong by up to ~1.3 USDT each and
`FeesPaid` holds the whole batch's commissions. No live trading is happening (bots paused), so a
backfill is safe if run in a transaction after a table backup and verified with a SELECT first.

Proposed SQL (deterministic from stored columns; groups the co-closing batch by
symbol + exact ClosedAt, allocates the batch's aggregate `FeesPaid` back by each position's share of
round-trip notional — valid because the venue charges the same taker rate on each side):

```sql
-- preview first, then run inside BEGIN; ... COMMIT; after backing up "BotPositions"
WITH batches AS (
  SELECT p."Id", p."Symbol", p."ClosedAt", p."Direction", p."Quantity",
         p."AverageEntryPrice", p."AverageExitPrice", p."RealizedPnl", p."FeesPaid",
         p."EntryNotional",
         p."Quantity" * p."AverageExitPrice" AS exit_notional,
         SUM(p."FeesPaid") OVER w AS batch_fees,
         SUM(p."EntryNotional" + p."Quantity" * p."AverageExitPrice") OVER w AS batch_notional
  FROM "BotPositions" p
  WHERE p."Status" = 2
    AND p."CloseReason" IN (1, 2)
    AND p."ClosedAt" >= '2026-12-27 11:00:00+00'
  WINDOW w AS (PARTITION BY p."Symbol", p."ClosedAt")
), fixed AS (
  SELECT "Id", "Symbol", "ClosedAt",
         CASE WHEN batch_notional > 0
              THEN batch_fees * ("EntryNotional" + exit_notional) / batch_notional
              ELSE "FeesPaid" END AS fees_paid,
         (CASE WHEN "Direction" = 1
               THEN ("AverageExitPrice" - "AverageEntryPrice")
               ELSE ("AverageEntryPrice" - "AverageExitPrice") END) * "Quantity" AS gross
  FROM batches
)
SELECT b."Id", b."Symbol", b."RealizedPnl" AS old_pnl, f.fees_paid,
       f.gross - f.fees_paid AS new_pnl, b."FeesPaid" AS old_fees
FROM batches b JOIN fixed f USING ("Id")
WHERE abs(b."RealizedPnl" - (f.gross - b."FeesPaid")) > 0.05
ORDER BY b."ClosedAt", b."Symbol";

UPDATE "BotPositions" p
SET "FeesPaid" = f.fees_paid,
    "RealizedPnl" = f.gross - f.fees_paid
FROM fixed f
WHERE p."Id" = f."Id"
  AND abs(p."RealizedPnl" - (f.gross - p."FeesPaid")) > 0.05;
```

A more conservative alternative (no fee reallocation, only fixing PnL arithmetic from stored columns)
is the same UPDATE with `"RealizedPnl" = f.gross - p."FeesPaid"`; it removes the multi-x leak but
leaves `FeesPaid` ~N× too high, so the batch-allocation version is preferred. Re-run the ratio query
afterwards; all rows should have `ratio ≈ 1.0`. Do not run this without a `pg_dump`/table snapshot
of `BotPositions` first.
