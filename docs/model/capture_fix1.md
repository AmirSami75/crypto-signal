# Capture fix #1 — quantity-scoped venue brackets, scoped cancellation, entry guard

Status: implemented + unit-tested 2026-12-27. Bots are paused; no live trading was exercised.
Scope: `src/backend/src/CryptoSignal.Api/Application/Trading/` and
`src/backend/tests/CryptoSignal.Tests/` only. No schema migration, no config change, no DB rows touched.

## 1. Root cause recap

`BinanceFuturesTestnetBroker.PlaceBracketAsync` placed both bracket legs as CONDITIONAL
`/fapi/v1/algoOrder` orders with `closePosition=true`. On a hedged futures account `positionSide`
plus `closePosition` is account-and-symbol scoped, not bot scoped. All fleet bots shared one
`ExchangeConnectionId`, so on 2026-12-27 seven bots that had stacked a BIGTIMEUSDT position (7 × 1908
units, one net venue position) were all flattened by one bot's bracket and each booked the venue's
batch PnL (covered by the merged accounting fix `PositionAccounting.SettleVenueClose`).

Two related lifecycle defects:

* `CancelBracketAsync` listed `/fapi/v1/openAlgoOrders` for the symbol and deleted **every** algo,
  including other bots' brackets; only a timeout/local close called it at all.
* When a venue bracket leg filled, `SettleVenueClosedPositionAsync` never cancelled the surviving
  sibling leg, leaving an orphan stop/take-profit resting on the symbol.

`FleetMaxSymbolPositions` did not prevent the stack: it is configured to 2 (`appsettings.json`) / 3
(`appsettings.Development.json`), not 1, it counts open positions fleet-wide per symbol rather than per
`(ExchangeConnectionId, Symbol)`, and the scheduler ticks bots in parallel (`MaxParallelTicks`), so
several bots read the same snapshot before any of them inserted its position row. That is why the fix
is a per-connection symbol guard serialised by an advisory lock in addition to the existing risk
snapshot.

The booking half was already fixed and is left intact (`VenueCloseReport.ClosedQuantity/ClosingFees`,
`PositionAccounting.SettleVenueClose`); its tests still pass.

## 2. Changes (key hunks in words)

### `Application/Trading/Models/ProtectiveBracket.cs`

* `ProtectiveBracketRequest` gains `Quantity` (the owning position's size) and `PositionId` (the owning
  position id), both optional defaults for source compatibility but validated at placement.
* New `ProtectiveBracketIds` helper derives the two venue `clientAlgoId`s deterministically from the
  position id: `"cstp" + positionId:N` and `"cssl" + positionId:N` (36 chars, inside Binance's limit).
  This records the ownership link on the venue order itself and makes scoped cancellation possible
  without a new column/migration.

### `Application/Trading/Brokers/BinanceFuturesTestnetBroker.cs`

* `PlaceBracketAsync`:
  * refuses a bracket with `Quantity <= 0` or `PositionId == Guid.Empty` (returns `Placed=false` with a
    clear detail) instead of ever falling back to `closePosition=true`;
  * both legs now send `quantity=<position quantity>` and `reduceOnly=true` and **no**
    `closePosition` parameter;
  * `clientAlgoId` is the position-scoped id from `ProtectiveBracketIds`;
  * if one leg is accepted and its sibling is rejected, the accepted leg is cancelled by `algoId`
    (best-effort; failure logged) and the result reports `Placed=false` with null ids, so no
    half-bracket rests orphaned.
* `CancelBracketAsync(symbol, positionId, ...)`: lists `/fapi/v1/openAlgoOrders` for the symbol and
  deletes only orders whose `clientAlgoId` equals this position's two ids. It never deletes another
  position's/bot's algo. Non-200 on delete is logged and skipped (idempotent when a leg is already
  gone); non-200 on the list is logged and returns without cancelling anything.

### `Application/Trading/Abstractions/IProtectiveOrderBroker.cs`

* `CancelBracketAsync` signature now takes `Guid positionId`; XML doc states it cancels only this
  position's two legs, never every algo on the symbol.

### `Application/Trading/Execution/BotTickExecutor.cs`

* Bracket placement passes `position.Quantity` and `position.Id`; the audit `Detail` now also records
  the quantity and both derived clientAlgoIds alongside the two numeric algo ids returned by the venue
  (the existing audit row linked by `BotPositionId` remains the per-position record of the algo ids).
* Local/timeout close calls `CancelBracketAsync(intent.Symbol, openPosition.Id, ...)` instead of the
  symbol-wide cancel; skipped when there is no open position.
* `SettleVenueClosedPositionAsync` calls `CancelBracketAsync(position.Symbol, position.Id, ...)` after a
  venue close report is read (i.e. only once the close is proven), cleaning up the surviving sibling
  leg. It runs before the accounting settlement and does not alter `SettleVenueClose`.
* New entry guard at the top of `ActOnDecisionAsync` for `BotDecisionAction.Open`:
  * acquires a symbol-scoped advisory lock (`TradingIdentifiers.EntrySymbolLockKey(bot, symbol)`) for
    the duration of the open evaluation, so parallel bot ticks / replicas cannot both read "no open
    position" and stack (returns `Hold` with "entry deferred…" when another worker holds it);
  * queries open positions joined to their bots for the same `OperatingMode`, symbol and
    `(ExchangeConnectionId)` via `ConnectionSymbolGuard.DescribeConflict` — any side counts; when a
    conflict exists it appends a `RiskDenied` audit event, logs at Information, and returns `Hold`
    with the clear reason instead of building/placing an order.
  * the existing decision/intent/risk/placement code moved unchanged into `ActOnDecisionCoreAsync`
    (called by the guard for Opens; closes call it directly).
* `FindCoLocatedOpenPositionAsync` performs the DB read (`positions` join `bots`, `Status = Open`,
  case-insensitive symbol, excluding the candidate bot).
* `TradingIdentifiers.EntrySymbolLockKey` hashes `OperatingMode + Venue + connection id (or
  unpinned owner/venue tuple) + uppercase symbol` into a stable 64-bit advisory-lock key.
* `Application/Trading/Execution/ConnectionSymbolGuard.cs` (new): pure rule
  `SharesExchangeConnection` + `DescribeConflict`. Two bots share a connection when they are the same
  venue + operating mode and have equal non-null `ExchangeConnectionId`; two unpinned bots on the same
  venue/mode are conservatively treated as sharing the shared venue credentials; one pinned and one
  unpinned are treated as separate.

## 3. Implemented vs deferred from the ranked report

Implemented (fix 1 + the lifecycle part of fix 4):

* 1 — quantity-scoped exits with explicit `quantity` + `reduceOnly` and no `closePosition=true`.
* 1 — one position per `(exchange connection, symbol)` entry guard with clear skip reason.
* 4 (partial) — per-position cancel by id (ownership-scoped `clientAlgoId`), orphan sibling cancellation
  on venue close, cleanup of a half-placed bracket on partial placement failure, algo ids recorded in
  the per-position audit detail.

Deferred / not in this change:

* Numeric algo ids persisted in a dedicated column/table: would require a migration and Domain/schema
  edits outside the allowed scope; currently recorded in the position audit detail and encoded into
  the venue `clientAlgoId` which is what cancellation matches. A future migration can add
  `TakeProfitAlgoId`/`StopLossAlgoId` columns fed from `ProtectiveBracket` with no behaviour change.
* 2 — TP as maker limit (`TAKE_PROFIT` limit) at the level.
* 3 — fee tier / BNB discount / maker-on-exit (config/account work, not code).
* 5 — limit/post-only entry at the anchor.
* 6 — shorten timeout clock (config).
* 7 — recenter bracket after fill.
* 8 — `workingType=MARK`.
* 9 — enter at signal close instead of next tick.
* 10 — commission recording (already merged separately).

## 4. Risks and operational notes

* **Superseded 2026-12-30:** the legs no longer send `reduceOnly`; see `docs/HANDOFF.md` §3.
* **`reduceOnly` on a hedged account.** `PlaceAsync` notes that `/fapi/v1/order` on this hedged adapter
  rejects `reduceOnly` (positionSide already selects the book). The algo-order endpoint's acceptance of
  `reduceOnly=true` with `positionSide` has not been re-verified against the live testnet because bots
  are paused. If `/fapi/v1/algoOrder` returns a rejection for `reduceOnly`, the broker already returns
  an unplaced bracket gracefully (local candle exits take over) and the follow-up is to drop
  `reduceOnly` while keeping explicit `quantity` + `positionSide`; do not revert to `closePosition=true`.
* **Partial exits / partial fills.** The bracket legs carry the quantity at open. `reduceOnly` prevents
  overshooting the remaining position, but if a partial close/scale-out ever exists the resting leg's
  fixed quantity can be larger or smaller than the remainder; it must be re-armed/re-sized. With current
  single-shot market closes the position is fully closed before settlement, so this is a future-proofing
  concern rather than a current path.
* **Legacy brackets.** Positions opened before this change have old `cstp<stamp>`/`cssl<stamp>` client
  ids and `closePosition=true`; the new scoped cancel cannot match them. Bots are paused, so before
  resuming live trading an operator should cancel all existing open algo orders once at the venue (or
  close any legacy open positions) and confirm `/fapi/v1/openAlgoOrders` is empty for the traded
  symbols. No historical rows were modified.
* **Entry guard scope.** It compares `ExchangeConnectionId` within the same `OperatingMode`; an unpinned
  bot is treated as sharing the venue connection with other unpinned bots (conservative). The DB check
  alone would still race across parallel ticks; the symbol-scoped advisory lock closes that race within
  and across replicas as long as Postgres advisory locks are available (same mechanism as the per-bot
  lock). If the lock cannot be acquired the entry is deferred to the next tick rather than traded.
* **Cancel timing on venue close.** The sibling cancels only after `TryReadCloseAsync` returns a close
  report, because `GetPositionAsync` returns null on read failures too and cancelling a still-live
  position's bracket would leave it unprotected. If the venue close settles but the report read is
  temporarily unavailable, the sibling remains until the next tick where the position is settled again.
* **Rollback.** All changes are confined to the listed Trading application files + tests + this doc; no
  DB schema/config/data changes. Reverting those files restores the previous `closePosition=true`
  bracket, symbol-wide cancel, and no entry guard; no cleanup is needed. Because brackets placed after
  this change are quantity-scoped with new clientAlgoIds, a rollback should also cancel those resting
  orders (they are scoped and safe to leave until they fire, but rollback to closePosition=true would
  recreate the cross-flatten behaviour).

## 5. Tests

Added/updated under `src/backend/tests/CryptoSignal.Tests/`:

* `BinanceFuturesTestnetProtectiveOrderTests`:
  * bracket placement asserts both legs carry `quantity=3565`, `reduceOnly=true`, position-scoped
    `clientAlgoId`, and do **not** contain `closePosition`; TP/SL types, triggers, side/positionSide
    still asserted;
  * refuses missing quantity / missing position id without calling the venue;
  * partial placement (TP accepted, SL rejected) cancels the accepted leg by `algoId`;
  * cancel-by-id deletes only this position's two algo ids and leaves another bot's algo untouched;
  * cancel-by-id is idempotent when the legs are already gone (only one delete across two calls).
* `ConnectionSymbolGuardTests` (new): blocks a second entry on the same connection+symbol regardless of
  side; allows different connection / different symbol / closed position / own position / other
  operating mode; treats two unpinned bots on the same venue as sharing a connection.
* Existing accounting-fix tests (`PositionAccountingTests`, `VenueCloseReport` assertions) remain
  unchanged and pass.

Run in the container:

```
docker exec crypto-signal-api-1 sh -c 'cd /workspace/src/backend && NUGET_PACKAGES=/tmp/nuget dotnet test tests/CryptoSignal.Tests/CryptoSignal.Tests.csproj --no-restore -p:NuGetAudit=false -v q'
Passed!  - Failed:     0, Passed:   107, Skipped:     0, Total:   107
```

(97 tests before this change; +10 new tests.)
