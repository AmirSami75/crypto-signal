# Fleet mode — 40 bots, shared knowledge, god's-eye wall

How the fleet is put together, what each piece owns, and the traps that bite. The day-by-day
history lives in `docs/HANDOFF.md`; this file is the standing reference.

## Shape

```
                 ┌────────────── ScannerService (one pass per poll) ─────────────┐
                 │ writes ScannerSignals (proposal + Score + fitted barrier)    │
                 └──────────────────────────┬──────────────────────────────────┘
                                            │  every bot reads the same proposals
   ┌─────────────┬─────────────┬───────────┴──┬─────────────┬─────────────┐
   ▼             ▼             ▼              ▼             ▼             ▼
bot-01 … bot-40  (Sandbox, wildcard symbol, 5m, MinConfidence floor …)
   │  claims: ScannerSignalClaims (ScannerSignalId, BotId) — per bot, shared proposal
   │  score:  proposal.Score × FleetKnowledge.Multiplier(symbol)   ← the shared memory
   │  gate :  RiskEngine (per-bot + fleet ceilings)
   ▼
OrderIntents → venue (testnet) → BotPositions → FleetKnowledge (derived, no table)
                 │
                 └─ every 2.5 s: FleetOverviewService → REST /api/v1/bot/fleet
                                                     → SignalR /hubs/fleet → /fleet page
```

## Pieces

| Concern | Where | Notes |
|---|---|---|
| Scheduler | `Application/Trading/Execution/BotSchedulerService.cs` | bounded parallel per cycle (`Trading:MaxParallelTicks`, dev 8) |
| Tick | `BotTickExecutor.cs` | unchanged per-bot logic; picks from the candidate pool |
| Claims | `Domain/Models/Trading/ScannerSignalClaim.cs` + cfg + migration `20261227104321_FleetScannerClaims` | unique `(ScannerSignalId, BotId)`; a bot never double-claims; two bots may claim the same signal |
| Shared knowledge | `Application/Trading/Fleet/FleetKnowledgeService.cs` | derived from `BotPositions` + open positions per mode; multiplier = `clamp((0.6 + 0.8·winRate_smoothed) · crowding · recentLoss, 0.4, 1.5)` |
| Fleet ceilings | `RiskEngine.CheckFleetExposure` + `RiskCheck.FleetExposureWithinLimits = 17` | `FleetMaxOpenPositions`, `FleetMaxOpenNotional`, `FleetMaxSymbolPositions`, `FleetMaxDailyLoss`; closing intents bypass |
| Snapshot | `Application/Trading/Fleet/FleetOverviewService.cs` | one read: totals, bots, knowledge, feed, equity curve, manifold; used by REST and push |
| Hub | `API/Hubs/FleetHub.cs` + `FleetStreamService.cs` | `/hubs/fleet`; `[Authorize]` + super-admin claim in `OnConnectedAsync`; pushes `fleet` messages while connected |
| Auth for WS | `CryptoSignal.Auth/.../JWTSvcInjection.cs` | `access_token` query accepted **only** for paths under `/hubs` |
| Client | `src/frontend/src/lib/fleetStream.ts` | hand-written SignalR JSON-over-WebSocket (handshake + `type:1` invocations), exponential reconnect; page falls back to 3 s polling |
| Page | `src/frontend/src/pages/FleetPage.tsx` (+ `components/fleet/*`) | the cockpit (see below): top ticker strip → 3 KPI panels → FLEET CORE sculpture → daily-flow strip → knowledge + ledger → 40-node wall |

## Invariants & traps

- **Claims are per bot on purpose.** Making them exclusive would let one bot monopolise a proposal
  and the other 39 would idle. Cross-bot collision is bounded by the fleet risk ceilings, not claims.
- **Knowledge reorders, never vetoes.** The multiplier scales `Score` before candidate ranking; the
  risk engine remains the only veto. A market with no history multiplies by exactly 1.0.
- **Fleet ceilings must be per operating mode.** Sandbox exposure never blocks paper, and vice versa.
  0 means "deny" (same convention as the per-bot limits).
- **Bots must be owned by the connection owner.** `ForConnectionAsync(ownerId, …)` returns nothing
  otherwise and the bot silently runs without credentials; the seeded fleet was re-pointed to the
  admin for this reason.
- **Dev allowlist is deliberately wide** (462 crypto perps); TradFi perps and delisted symbols cause
  venue rejects (`-4411`). Keep the wide list in `appsettings.Development.json` only.
- **Host vs container restores collide**: both write `obj/project.assets.json`; re-run `dotnet
  restore` in whichever side builds next (container: `docker exec crypto-signal-api-1 dotnet test …`).
- **Hub requires a super-admin JWT.** A non-owner connection is aborted; the page falls back to
  polling automatically (watch the header badge: «اتصال زنده برقرار است» vs «…برقرار نشد»).
- **Login rotates the security stamp** → older tokens get `SecurityStampMismatch`; log in again.

## The cockpit (`/fleet`) — the reel's terminal grammar

The page is wrapped in `.cockpit` and **`dir="ltr"`** (the shell/sidebar stays RTL). The cockpit is a
self-contained instrument surface: Latin mono labels, tabular numerals, Persian only as isolated
action words (`fa.fleet.actionShort`) or captions inside `bdi`-safe runs. Own CSS tokens on
`.cockpit` (`--ck-*`: bg #05090a, panel #071314, line #163833, mint #3ff3a4, gold #f5c84a, coral
#ff5260, teal #3bdfd0) so the rest of the app's HUD palette is untouched. 46px hairline grid +
teal/mint radial glows on the field; `.ck-panel` = square hairline panel with corner ticks;
`.ck-head` = mono uppercase header with glowing `•`; `.ck-kpi*` = display numerals with bloom.

Layout (top → bottom):
1. **CockpitTopBar** — brand `CRYPTOSIGNAL // FLEET v40`, PAPER/SIGNALR/LIVE pills, UTC read time,
   then a tape of summary tokens and de-duplicated (`symbol|action`) latest decisions.
2. **KPI row** (grid `0.82fr 1.34fr 1.06fr`): **BotStatusPanel** (giant active count, FILLS/CLOSED,
   HOLDING/FAULTED/OPEN·NOTIONAL/TODAY·REALISED micro-grid, 3 meters, equity sparkline) ·
   **EquityPanel** (glowing split mint/coral area chart clipped at the zero line, peak/trough,
   ladder of the last traded days) · **PositionGridPanel** (lifecycle bars `barsHeld/maxHolding`,
   then the 40-cell bot matrix tinted by `realizedToday`).
3. **FleetCore** — the data sculpture: decisions as nodes on a rotating Fibonacci sphere (shell
   radius = confidence; mint long / coral short / gold exit), inside a wireframe cage, three tilted
   orbit rings with travelling sparks, three filaments with sparks, additive glow, callout boxes on
   both rails, legend + compass. 2D canvas, ~30 fps, one synchronous first paint (so it is visible
   when rAF is throttled), static under `prefers-reduced-motion`.
4. **DecisionFlowStrip** — per-UTC-day histogram (green above / red below the zero line, zero line
   high because most days are red, win and loss bars scaled separately) + gold cumulative line.
5. **KnowledgePanel** (bars + table over the *same* top rows sorted by |multiplier−1|) and
   **FeedPanel** (deduped decision ledger with ▲/▼ direction, conf, EV).
6. **BotWall** — 40 tile ledger: state dot, FLR, TP/SL, position box (LONG/SHORT, uPnL) or scanning,
   TODAY, trades/wins, tick age, last action.
7. Footer strip: read time, read age, stream mode.

The first 1440×900 screen is tuned to fit top bar + KPI row + hero exactly; page height ≈ 2.6k px.
Verified at 1440 and 780 widths (no horizontal overflow).

### Tooltips and notes (in the cockpit)

- **CSS tooltips** (`data-tip` + `.ck-tip` / `.ck-tip-bare`, `.ck-tip-end` to flip toward the inline
  end): `::after { content: attr(data-tip) }` on hover/focus. `.ck-tip` adds a dotted underline so the
  affordance is visible; `.ck-tip-bare` is for pills, rows and tiles. `.ck-tip` carries
  `position: relative` — without it the bubble anchors to the nearest positioned ancestor
  (`.ck-panel`) and lands under the whole panel. Do not put `data-tip` on an `overflow: hidden`
  element (the ticker tape is the case in point: its tip sits on the wrapper).
- **Chart hover** (custom state, not CSS): `EquityPanel` snaps to the nearest UTC day on
  `pointermove` (crosshair, ring, `ck-chart-tip` bubble: date · daily P&L · CUM · N);
  `DecisionFlowStrip` picks the hovered day column the same way; `FleetCore` hit-tests the pointer
  against the screen positions stored by `paint()` (16 px radius) and shows the decision read-out
  (symbol · action · direction · CONF · EV · bot). The chart bubbles clamp to 9–91 % and switch
  `.ck-chart-tip-l/-r` near the edges.
- **Panel notes** (`<CkPanel note={…}>` → `.ck-note`, `dir="rtl"`): one-line methodology footnote at
  the foot of every panel (8 panels) — units, UTC-day bucketing, the K multiplier formula, the
  dedupe rules, the dot/border colour legend of the bot wall.
- 138 `data-tip` hints across the cockpit: KPI labels, meters, pills (PAPER / SIGNALR / LIVE), stat
  callouts of the sculpture, knowledge columns, ledger rows (with reason code) and bot-wall tiles
  (win rate, tick age).
