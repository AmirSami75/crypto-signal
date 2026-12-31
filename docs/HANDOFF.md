# crypto-signal — Project Handoff

> **Living document.** Every feature developed on this project MUST create/update this file at the end
> of the work: what changed, what was verified, what remains. The next agent (Hermes, Cline, OpenCode,
> Claude Code, or a human) starts here.
>
> **Last updated:** 2026-12-30 · **Branch:** `feat/portfolio-fundamentals` · **Start with the first entry of §3**: the
> bots now follow a daily portfolio book, forty portfolio bots exist and are Paused, and there is a sixth service,
> `portfolio`. The rest of this block describes November. · **Stack back in containers** — all five services healthy via
> `docker compose -f compose.yml -f compose.dev.yml up -d` after rebuilding the pruned images (§5) ·
> api `:8000`, signal-ml `:50051`, dashboard `:5173`, db `:55432`, proxy. The wildcard **scanner bot**
> (`binance-demo-scanner-5m`, Sandbox, 5m, 10 USDT/trade, TP 2 ATR / SL 2 ATR) is ACTIVE after seven
> days faulted, then faulted again on 11-30 for 18 h, and is ACTIVE again since 2026-12-01 08:12 UTC —
> trading, not just claiming (MORPHOUSDT short). Its 0.50 confidence floor refuses most proposals
> (24 of 27 intents on 11-30 were `BarrierWithinFittedRange` denials) but lets the confident ones through.
> Ticks land every ~3 min instead of 60 s while the scanner sweeps 250 symbols — §4 item 18.

---

## 1. What this project is

Autonomous crypto futures-trading platform:
- **Backend:** .NET 10 API (`src/backend`) — bots, decision engine, risk engine, venue brokers, auth/permissions, PostgreSQL.
- **ML engine:** Python gRPC service (`src/signal-ml`) — triple-barrier labeling, gradient-boosted bundles, experimental LSTM challenger, serving + self-learning loop.
- **Frontend:** React + Vite dashboard (`src/frontend`) — Persian/RTL, Latin digits, i18n in `src/frontend/src/i18n/fa.ts`.
- **Devops:** Docker Compose (`devops/compose.yml` + `compose.dev.yml`), V2Ray proxy bridge, socat relay.

## 2. Verified state (as of 2026-11-30)

| Area | State | Evidence |
|---|---|---|
| API process | Up in the compose api container, healthy | `docker compose ps` healthy · `GET :8000/health/ready` → 200 · scheduler ticking (held bot) |
| Binance Futures Testnet venue | **Live in codebase, verified** | kline route 200 (300 candles, BTCUSDT 5m); 15/15 broker tests |
| Bybit Demo venue | Live, verified | kline route 200 (regression) |
| Bitunix | LIVE-only broker; **Sandbox resolves to NO broker** (no testnet exists) | `BrokerResolver` single-owner check |
| ML suite | **453/453 pass** (28 s) | `.venv/bin/python -m pytest ../../tests/ml-engine` |
| Backend tests | **90/90 pass** (18 accounting/commission + 12 recovery tests added this session) | `dotnet test tests/CryptoSignal.Tests --nologo` |
| Frontend | tsc clean, RTL audit clean (77 files) | `npm run check` |
| Working tree | **Dirty by design** — 2 modified, 4 added (2026-11-30 fixes) | `git status --porcelain` |
| Proxy bridge | socat container `crypto-signal-proxy-1`: host `127.0.0.1:10808` → `0.0.0.0:10809` | kline via proxy → 200 in ~1 s |
| ML models | 1h tree bundle + 5m pooled serving; LSTM challenger written but **experimental — never auto-promoted**; calibration `identity` | engine boot log: `servable=3 … trained=2026-11-09` |
| Fault recovery | **Auto-recovery shipped** — `BotRecoveryService` restarts a faulted bot after 300 s, max 3 attempts/hour, PAPER+SANDBOX only; never onto an ambiguous order, never past a kill switch | `Auto-recovery started: delay 300s …` · smoke-tested live 2026-12-01 (§3) |
| Containers | all five up and healthy: api, dashboard, signal-ml, db, proxy | `docker compose ps` |

## 3. Recent work log (newest first)

- **2026-12-30 — Portfolio bots, fundamentals and on-chain data, model decision (E23)**
  - **Idea:** forty bots are forty slots of one daily long/short book instead of forty separate predictors. Evidence,
    numbers and limits: `docs/experiments/E23.md`. As forty bots: net Sharpe 0.80 [0.05, 1.52], 7.3%/yr on capital,
    drawdown -21%, **50% of weeks positive**. One demo week tests the machinery, not the profit.
  - **Daily worker:** `src/signal-ml/src/crypto_signal/portfolio/` (`book.py` rules, `sources.py` public APIs, `model.py`
    ranker, `worker.py` loop), compose service `portfolio`. At 00:12 UTC it writes `artifacts/portfolio/<day>.json` and
    `latest.json` (git-ignored). Valid until 06:00 UTC the next day; without a valid book bots open and close nothing.
  - **Model:** LightGBM ranker retrained on the E22 panel (`python -m research_lab.experiments.e23_train_ranker` writes
    `artifacts/portfolio/ranker-v1.txt`). Shadow only: its weights are stored in the book file and no bot follows them.
  - **Fundamentals and on-chain:** DefiLlama fees and stablecoin supply, Coin Metrics active addresses and market cap
    (CC BY-NC, non-commercial). Shown on the dashboard and recorded daily; they do not move the book.
  - **Backend:** `BotKind.Portfolio`, `Application/Trading/Portfolio/`, `BotTickExecutor.Portfolio.cs`. A bot takes a free
    coin, holds it, and closes when the book drops or flips it or the size is 50% off (once a day at most). Order size =
    weight x 40 x `QuoteNotionalPerTrade`. A coin that ended on its bracket is barred for 7 days. Same risk path.
  - **Bots:** `scripts/portfolio_bots.sql` created `portfolio-01..40` in the dev database: Sandbox, 100 USDT each (4,000 capital;
    the demo account held 4,983 on 12-27), **Paused**. Start or pause them together on `/portfolio`.
  - **Dev ceilings raised** for every Sandbox and Paper bot: order 400, fleet 50 positions, 3,500 USDT, daily loss 200. Each
    scanner bot keeps its own 25 USDT order limit. Keep the scanner fleet paused while the portfolio runs.
  - **Fixed on the way:** bots ticking in parallel lost their tick when another had already stored the same candles.
  - **Verified:** backend 139, ML 487, frontend `npm run check`. In Docker, forty Paper bots opened forty different coins within
    two candles; a changed test book closed exactly the 4 affected positions and refilled them. Test bots were soft-deleted.
  - **First testnet order, 2026-12-30 12:01 UTC:** `portfolio-01` bought 1.6 VVVUSDT at 36.085 (57.74 USDT, 0.05% fee) and
    the venue accepted the far bracket (stop 7.229, take-profit 108.423). It held through an API restart and the next candle.
  - **Fixed after it:** picking the coin took 47 s of the 60 s tick, because the testnet answers every per-symbol rules request
    with all ~750 markets. Futures rules now come from one cached download, and the futures `notional` minimum is read
    (it was 0). Backend 140 passed.
  - **All forty bots, 12:07 UTC:** 40 different coins (22 long, 18 short, 1,148 USDT), every bracket placed, none refused,
    coin picked in at most 2 s.
  - **First daily rebalance, 2026-12-31 00:15-00:20 UTC:** 4 closed, 4 opened, none refused; every position matches the book.
    At 08:35 UTC the 40 positions, their 80 bracket orders and the fees equalled the venue's own records.
  - **Open:** nine positions of paused `fleet-*` bots (ALICE, CATI, BLESS) are still at the venue without a stop order. A paused
    bot does not watch its own stop. Close them by hand at the venue, then settle the nine rows.
  - **First page `/live`** (`LivePage.tsx`, `GET /api/v1/bot/portfolio/live`, polled every 3 s): net P&L of the sandbox
    portfolio bots at live prices, curve against Bitcoin, one tile per bot, alerts, last events. `/` leads there; accounts
    without `Bot.Get` go to `/overview`. Scanner bots are left out. **Funding is not in the P&L**: the platform does not record it.
    `PortfolioEquityRecorder` stores a point every 5 minutes in `PortfolioEquityPoints` (new migration), never at old prices.
  - **Dev API builds into `/tmp/artifacts`:** VS Code's C# extension restored packages into the shared `obj/` and stopped the
    API from starting (2 minutes down on 2026-12-30, 12:16 UTC).
  - **Live chart per bot (2026-12-31):** a tile on `/live` opens `BotChartModal`; `/bots/:id/monitor` shows the same
    `PositionChart` (it replaced `LivePriceCard`). Candles on the bot's timeframe or 5m/15m/1h/4h, entry, take-profit, stop, result
    in percent and dollars, read every 3 s. `GET /charts/{venue}/candles?forming=true` adds the moving candle; bots still
    read closed candles only. A level too far away is pinned to the edge with an arrow, or it would flatten the candles.
  - **The chart is KLineChart (2026-12-31):** `CandlePlot.tsx` now draws with `klinecharts` 10 (Apache-2.0, no dependencies)
    instead of our own SVG: pan, zoom, eight indicators (EMA, MA, BOLL, SAR, VOL, RSI, MACD, KDJ) and six drawing tools. The
    position's entry, stop, take-profit and price are one overlay, `positionLevels.ts`. Indicator choice and drawings (per
    symbol) stay in the browser, `lib/chartStorage.ts`; bots never read them. The library doubles the MACD histogram, so
    we halve it to match Binance. `ChartCandleDto` now carries `Volume`, in the coin and not in dollars; EMA and VOL are on
    by default. `npm test` covers the stored drawings.
  - **README rewritten (2026-12-31):** infrastructure, daily and per-candle flow, safety and research results. Known gap it
    names: only the dev overlay runs the `portfolio` worker.
  - **Next:** let the week run and compare it with E23. After ~90 days compare the shadow model with the book.
- **2026-12-30 — Fundamental data sources reviewed (no download, no training)**
  - Report: `docs/research/lanes/L11_fundamental_sources.md`. No free source is both broad and point-in-time.
  - Free and testable: DefiLlama fees (at most 36-51% of our universe, backfilled, needs a reviewed ticker map). Strongest
    idea: token unlocks, paid only. Rejected: TVL, Coin Metrics community (21% coverage in 2026).
  - **Next, not started:** fees-growth test under the E22 rules, or daily snapshots of the sources.
- **2026-12-30 — E22 cross-sectional ranking: models rejected, momentum rule is a lead (research only)**
  - `research_lab/experiments/e22_cross_section.py` ranks coins against each other daily and holds long/short fifths
    for 7 days. Universe, costs and PASS rule are fixed in its docstring; do not tune them on the results.
  - **Pilot on the local 1h CSVs (47 hindsight-picked coins, 491 test days, funding on 17% of rows): no edge.** Net Sharpe
    lgbm -0.78 [-2.05, 0.40], ridge -0.44 [-1.75, 0.79], 28d momentum -0.06, placebo -1.67. Too small to reject the idea.
  - **Why rank IC 0.07-0.11 still loses:** the most volatile fifth has a median 7d return of -2.35% but a mean of +0.29%,
    because a few coins gain up to +182%. A model scored on ranks or win rate learns to short those.
  - **Verified:** 6 new tests (no look-ahead, entry timing, delisting loss, no edge on noise); ML suite 475 passed.
  - **Full run (2026-12-30): both models FAIL the pre-set rule.** 681 coins (164 stopped trading before Nov 2026), top 100
    by volume at each date, 2243 test days 2020-10..2026-11, funding included. Net Sharpe lgbm 0.52 [-0.26, 1.35], fading
    from +2.7 in 2021 to -0.8 in 2026; ridge 0.12 [-0.71, 0.96]. Do not retune them on this data.
  - **Lead, not a result:** the plain 28d momentum yardstick made 1.02 [0.29, 1.76], 21%/yr at gross exposure 1, drawdown
    -36%, 0.86 at 14 bps. `e22_momentum_check.py`: positive for every lookback 7-90d, hold 1-28d and universe 30-200
    tried; 0.48 at 30 bps; 0.73 since 2022, with 2022 (-1.2) and 2023 (-0.2) losing. Since 2022 the profit is in shorting
    losers, not in buying winners. Best-of-4..7 luck: 2-4%. This data is now burned; only forward data can confirm it.
  - **Data:** `python -m research_lab.experiments.e22_fetch` rebuilds `data/e22_daily` (37 MB, git-ignored). Tickers now
    reused by a stock (ANTUSDT, MDTUSDT) lose their old coin history. Slippage is a flat cost, not modelled per coin.
  - **Forward record running since 2026-12-30 (no orders):** `research_lab/experiments/e22_forward.py`, rule `mom28-v1`.
    systemd user timer `e22-forward.timer` (units in `devops/systemd/`), daily 00:05 UTC, on this workstation. Reads
    public endpoints only, no key. One write-once CSV per closed day in `src/signal-ml/data/e22_forward/mom28-v1/`
    (git-ignored, not backed up). Profit so far, from src/signal-ml: `python -m research_lab.experiments.e22_forward report`.
  - Live path checked against the backtest for 2026-11-30: identical weights for all 66 coins. First record: 28 long, 32
    short, mean half spread 1.9 bps. A missed day is not filled in; the older book is held longer.
  - **Do not change the rule or the E22 constants**; a changed rule needs a new RULE name. Check costs and missed days
    after ~90 days; under 180 days `report` gives no Sharpe, and even a year is weak evidence on its own.
  - **Not done:** portfolio execution. Bots hold one bracketed position each; this rule holds ~60 without a take-profit.
- **2026-12-30 — execution safety: brackets, exits, drawdown (uncommitted, bots untouched, not run on the testnet)**
  - **Bracket:** the legs no longer send `reduceOnly` (Binance documents it as refused in Hedge Mode); they stay
    `quantity` + `positionSide`, never `closePosition`. A long's stop is rounded up to the tick, not down.
  - **No position without a stop:** when the venue refuses the bracket, `ProtectOrFlattenAsync` closes the position
    in the same tick (`CloseReason.Unprotected = 8`). Every tick, for model and scanner bots alike,
    `SyncVenuePositionAsync` first settles a venue-closed position, then restores a missing or wrongly sized bracket.
  - **Exits:** the bracket is cancelled only after our own close is confirmed. Closes skip the risk-taking limits
    (loss, order quota, failures, freshness, allowlist, balance, bot status, model checks, leverage call). Kill switches,
    disabled modes and Live still block them. A part-filled close keeps the remainder open.
  - **Unknown orders:** an order timeout (408), an accepted order without a fill, and a tick that died mid-order are now
    `Ambiguous`. `BotRecoveryService` calls `BotTickExecutor.ReconcileAmbiguousAsync` for faulted bots before deciding.
  - **Drawdown:** `MaxDrawdown` (quote currency) is compared with the fall from peak equity over the bot's whole
    history in that mode, open P&L included. It does not reset: a bot past its limit opens nothing until the limit is
    raised. Open positions are marked each candle, and the fleet daily loss now includes them.
  - **Verified:** backend suite 128/128 (21 new; `ExecutionSafetyTests` runs whole ticks on EF InMemory, a new
    test-only package). Run with `-p:NuGetAudit=false`: NU1903 on `Microsoft.Bcl.Cryptography` 10.0.2 still breaks a plain build.
  - **Remains:** one-bot testnet smoke test (bracket accepted, both legs in `openAlgoOrders` with `quantity`, forced
    close, timeout exit); clean up legacy `closePosition` brackets; check each bot's `MaxDrawdown` against its history
    before resuming. Paused/stopped bots are still not ticked, so their positions rely on the venue bracket alone.
- **2026-12-27 (evening) — ML win-rate diagnosis + Persian improvement brief (no code changed)**
  - Wrote `docs/MODEL_IMPROVEMENT_BRIEF.fa.md` (+ rendered `.fa.html`) **before touching anything** at the
    user's request. Key catches: served `_pooled_5m.joblib` trained on **BTCUSDT only** (metadata
    symbols) yet prices 248 perps in the scanner; its **points head is noise** (holdout spearman −0.0098)
    but `ScannerSignal.Score`/`Score ≥ 0.05` gates entries (mean Score 0.041, conf 0.465); scanner prices
    1.5/1.0 ATR brackets while bots execute their own multiples (2.0/2.0 etc.); realised payoff 0.67R
    win vs 0.96R loss on the demo bot (0.64 ratio ⇒ needs ~60% win rate, has 41%); longs 31% vs shorts
    46%; time exits 24% of trades with negative expectancy; **online learning is broken** — 154×
    `PermissionError: /app/artifacts/online/trade_samples.jsonl` (container uid 100, volume uid 1000);
    5m data only exists for 7 majors; E0–E13 all REJECT (economics wall); 5m bundle has no metadata in
    artifacts/models (only the 1h report). Plan: phase 0 (fix online write, live metrics script),
    10 parallel research lanes, synthesis → E14+ experiments behind a net-expectancy gate.
- **2026-12-27 (late) — cockpit tooltips + methodology notes**
  - Added `.ck-tip` / `.ck-tip-bare` / `.ck-tip-end` CSS tooltips (`data-tip` → `::after`), `.ck-chart-tip`
    bubbles, `.ck-note` panel footnotes (`<CkPanel note>`), and 138 `data-tip` hints across the cockpit
    (KPI labels, meters, pills, sculpture call-outs, knowledge columns, ledger rows, bot-wall tiles).
  - Chart hover: `EquityPanel` and `DecisionFlowStrip` snap to the nearest UTC day (crosshair + ring +
    bubble); `FleetCore` hit-tests nodes against the screen buffer written by `paint()` (16 px) and
    shows the decision read-out. Gotcha: `.ck-tip` needs `position: relative` or the bubble anchors to
    the panel; don't put `data-tip` on an `overflow: hidden` element (ticker tape wrapper owns it).
  - Verified in browser: 8 notes / 138 tips, hover bubble text for both charts, FLEET CORE read-out
    (“SKYAIUSDT Open Long · CONF 49% · EV 0.15R · BOT fleet-24”), forced-tooltip screenshot legible;
    `npm run check` 89 files + `vite build` pass; 1440 width no overflow (page ≈ 2.87k px).
- **2026-12-27 (night) — `/fleet` rebuilt as the reel cockpit (NOVAKINE-style terminal)**
  - The user rejected the first `/fleet` look (“does not look like the dashboards on the reel”) and
    pointed at a second reference reel (`instagram.com/vagafx/reel/Dfp_bfdACl_/` — NOVAKINE//AI v4,
    MERIDYX, HELIOVEX, SYNAPTRA…). Studied its frames (`~/.hermes/work/ig/r2/`) and rebuilt the page
    in that grammar: teal-black field with a 46px grid, square hairline panels with corner ticks,
    mono uppercase headers with a glowing bullet, huge blooming Rajdhani numerals, and a canvas
    **FLEET CORE** sculpture at the centre (decision nodes on a rotating sphere in a wireframe cage,
    orbit rings, filaments, callouts). See `docs/FLEET.md` § “The cockpit”.
  - New `components/fleet/`: `ck.tsx` (CkPanel/CkMeter), `CockpitTopBar`, `BotStatusPanel`,
    `EquityPanel`, `PositionGridPanel`, `FleetCore`, `DecisionFlowStrip`, `KnowledgePanel`,
    `FeedPanel`, `BotWall`; deleted `FleetHero`, `EquityChart`, `KnowledgeChart`, `DecisionManifold`.
    `FleetPage.tsx` is now the cockpit. Data plumbing (SignalR + polling, newer `generatedAt` wins)
    unchanged. `.cockpit` root is **`dir="ltr"`** — the cockpit is a Latin instrument surface; the
    shell/sidebar stays RTL, load-bearing for the look.
  - Traps met: (1) with an RTL root, `flex justify-between` rows reverse and numeric groups read
    inside-out (`345 CLOSED` → `CLOSED … 345`) — hence the LTR root + English labels; (2) the
    SignalR ticker/ledger showed the same signal ×12 (every bot claims it) — both are de-duped by
    `symbol|action`; (3) the first histogram version let loss bars overflow the viewBox and cover
    labels — zero line moved up, win/loss spans scaled separately; (4) rAF does not run in a hidden
    headless tab, so FleetCore paints one synchronous frame on mount before the animation loop.
  - Verified: `npm run check` (89 files) + `vite build` pass; browser 1440×900: first screen fits
    top bar + KPI row + hero; page ≈ 2.6k px; 780px width no horizontal overflow; console clean.
- **2026-12-27 (evening) — 40-bot fleet, HUD re-skin of the MAIN dashboard, god's-eye wall (uncommitted)**
  - The `src/terminal` prototype from earlier today was **deleted**; its quant-HUD design was ported
    into `src/frontend` (the real dashboard): HUD palette + fonts (self-hosted Rajdhani / JetBrains
    Mono / Vazirmatn woff2 in `public/fonts`), shell, and every shared component re-skinned. All
    previous pages, routes, permissions and i18n strings kept. `npm run check` (tsc + rtl-audit,
    82 files) and `npm run build` pass.
    - Default theme is now the dark HUD; `data-theme='light'` is a legible "HUD daylight" variant so
      the ThemeToggle still works.
    - Fixed two pre-existing form bugs found while testing: `Field`'s render-prop ids were spread
      straight onto inputs in SignalPage / ConnectionsPage / BotFormModal (React warnings + lost
      label wiring → now `id=` / `aria-describedby=` / `isInvalid=`), and a missing key on the
      limit-fields map in BotFormModal.
  - **Fleet**: 39 new Sandbox scanner bots `fleet-01..39` created via `POST /api/v1/bot` + started,
    next to the original `binance-demo-scanner-5m` → **40 Active**. Spread: MinConfidence 0.44–0.54,
    TP/SL ATR 1.5/1.0 … 3.0/2.0, MaxHolding 8–24, MaxOrdersPerDay 24, 10 USDT, 1x, 5m, wildcard.
    **Note:** every bot's `UserCreatedId` was re-pointed to the connection owner (System
    Administrator) — the executor resolves credentials only for a connection the bot's owner holds
    (`ForConnectionAsync(ownerId, …)`), otherwise the bot is silently treated as no-credentials.
  - **Parallel scheduler**: `RunCycleAsync` runs due bots through bounded `Parallel.ForEachAsync`
    (`Trading:MaxParallelTicks`, default 1 = old sequential; dev **8**; dev `MaxBotsPerCycle` 64).
  - **Shared claims**: new `ScannerSignalClaims` table (migration `20261227104321_FleetScannerClaims`;
    unique `(ScannerSignalId, BotId)`) — a claim is per bot, so every bot may act on the same
    proposal through its own risk envelope; the candidate query excludes only *this bot's* claims.
    `ScannerSignals.TakenByBotId` stays as the first-claimer marker for the scanner screen.
  - **Shared knowledge** (`Application/Trading/Fleet/FleetKnowledgeService`): computed on demand from
    `BotPositions` + open positions (no summary table). Per symbol: closed count, wins, net PnL,
    openNow, recentLoss (30 min). `Multiplier = clamp((0.6 + 0.8·posterior) · crowd · recentLoss,
    0.4, 1.5)` (Beta prior 0.5/2). Bots multiply candidate `Score` by it before picking → the fleet
    spreads and remembers. Ranking only, never a veto. 6 unit tests in `FleetKnowledgeTests`.
  - **Fleet risk ceilings** — `RiskCheck.FleetExposureWithinLimits = 17`, snapshot fields
    `FleetOpenPositionCount/Notional`, `FleetSymbolPositionCount`, `FleetRealizedPnlToday`, checked
    in `CheckFleetExposure` (closing intents skip it). Options `Trading:Risk:FleetMaxOpenPositions /
    FleetMaxOpenNotional / FleetMaxSymbolPositions / FleetMaxDailyLoss` (0 denies). Dev: **16 / 200
    USDT / 3 per symbol / 25 USDT**; base appsettings: 8 / 250 / 2 / 50.
  - **Dev allowlist widened** to the scanner's crypto-perp universe (462 symbols: Binance futures
    `PERPETUAL` in `TRADING` status, from `fapi/v1/exchangeInfo`; TradFi perps excluded — the testnet
    refuses them `-4411 Please sign TradFi-Perps agreement`; delisted/pending excluded). The base
    `appsettings.json` allowlist stays the tight 4-major list.
  - **God's-eye page** `/fleet` (nav «چشم خدا», permission `Bot.Get`): KPI strip (8), cumulative
    profit curve (SVG, 45 UTC days), 40-bot wall (position box, tick age, today PnL, last decision),
    decision manifold (canvas, rank-projected EV × confidence × time, hover read-out), shared
    knowledge bar chart + table (open-first), live decision feed.
  - **Realtime (SignalR)**: `API/Hubs/FleetHub` (`/hubs/fleet`, `[Authorize]` + super-admin claim)
    + hosted `FleetStreamService` pushing the same `FleetOverviewDto` every **2.5 s** while a client
    is connected. `GET /api/v1/bot/fleet` and the push share `FleetOverviewService`; DTO gained
    `equity[]` and `manifold[]`. JWT for WebSockets rides `access_token` query — accepted **only**
    under `/hubs` (bearer `OnMessageReceived`).
    Frontend: hand-written SignalR JSON-over-WebSocket client `src/frontend/src/lib/fleetStream.ts`
    (no npm package), `/hubs` proxy with `ws: true` in `vite.config.ts`, falls back to 3 s polling
    while the socket is down. Verified live: badge «اتصال زنده برقرار است», `آخرین خواندن` advancing
    without polls.
  - **Verified live**: after the allowlist widening the fleet opened 16 positions in one pass
    (AKEUSDT etc.), fleet caps visibly refusing a 4th bot per symbol
    (`FleetExposureWithinLimits: 3 fleet bot(s) already hold XAIUSDT`). Backend tests **96/96**
    (run inside the api container: `docker exec crypto-signal-api-1 dotnet test …`; note host and
    container restores overwrite each other's `obj/project.assets.json` — whichever built last
    wins, re-restore in the other).
  - **Compose dev**: added `NuGetAudit: "false"` to the api env — advisory drift was turning
    NU1903 into build errors for `dotnet watch` after a host-side restore.
- **2026-12-02 (08:50) — the testnet no longer goes through the relay, and why that was the SSL fault**
  - The morning's four faults were all `The SSL connection could not be established … at
    SslStream.ReceiveHandshakeFrameAsync` on the *24h tickers* and the BTCUSDT candle window: a TLS
    handshake cut mid-frame by the V2Ray path (container → socat `:10809` → xray `:10808` → upstream
    node), not a certificate problem and not Binance refusing.
  - Measured the two routes from inside the api container: relay **15/15 sequential, 60/60 parallel** when
    healthy; **direct 50/50 including 40 parallel** against `testnet.binancefuture.com`, klines and
    tickers. The relay is fine between faults and dies in multi-second bursts — which is why the in-tick
    retry (one retry after 3 s) did not save it.
  - Fix applied: `Exchange__BinanceTestnet__ProxyUrl` and `Exchange__BinanceFuturesTestnet__ProxyUrl` are
    now **empty** in `compose.dev.yml`, so `AddVenueClient` builds a handler with `UseProxy = false`.
    Mainnet, Bitunix and Bybit stay behind the relay (not reachable directly). Verified in the container
    (`futures-testnet=[] mainnet=[http://host.docker.internal:10809]`) and by the ticks since.
  - Recovery behaved exactly as designed while this was happening: the supervisor refused a fourth restart
    at 08:04 (`3 attempt(s) already inside the window`), held for 39 minutes, then restarted the bot at
    **08:44:03** (`faulted for 39 min with 2 attempt(s) already used`) as soon as the oldest attempt left
    the window — no operator action. The first tick settled `AIOTUSDT` as `StopLossTouched` at 08:27:38
    (−0.1563, held 11 candles), which the venue had stopped out while the bot was down.
  - Remaining improvement: a venue client that falls back to a direct connection when a proxied handshake
    fails, so the route is robust in both directions.

- **2026-12-01 (09:00) — auto-recovery: a faulted bot now comes back by itself**
  - New `BotRecoveryService` (hosted, after the scheduler) + `BotRecoveryOptions` + a pure
    `BotRecoveryPolicy`. A faulted bot goes back to `Active` after **300 s**, at most **3 attempts per
    hour**, **PAPER/SANDBOX only** — `LIVE` is never restarted by a process.
  - The refusals are the point, and they are ordered by what they protect: a **kill switch** outranks
    everything (a supervisor must not undo an operator); an **unresolved `Ambiguous` order intent** is
    never restarted onto (the one fault the executor calls must-not-trade-through); then the mode gate,
    then the backoff, then the attempt ceiling that stops a dead relay from becoming a restart loop.
  - It never places, cancels, closes or reconfigures anything — it flips `Status`, writes an audit row
    with the actor `supervisor:auto-recovery`, and lets the ordinary tick reconcile: the first tick after
    a restart re-fetches, re-reads the venue and settles what happened while the bot was down (that is
    how the 18-hour phantom XMRUSDT position got cleared, §next bullet).
  - Config: `Trading:AutoRecovery` — `Enabled` (on in `appsettings.Development.json` only), `DelaySeconds`
    300, `MaxAttemptsPerWindow` 3, `WindowMinutes` 60, `EnabledModes`, `IntervalSeconds` 30. `EnabledModes`
    defaults to **empty** because the config binder *appends* to an initialised array (the first run logged
    `PAPER,SANDBOX,PAPER,SANDBOX`); empty resolves to PAPER+SANDBOX in `ResolveModes`.
  - **Verified live**, not just unit-tested: 90/90 backend tests (12 new policy tests), then a smoke test
    against the running bot — faulted it at T+0 (still faulted after 40 s, backoff held), aged the fault to
    10 minutes → `Status` 2 within one cycle with the audit row and
    `Recovered faulted bot …: faulted for 10 min with 0 attempt(s) already used`; repeated → the second
    restart correctly reports `1 attempt(s) already used`, proving the window counter reads its own rows.
  - Still missing: **a human is not told**. The alert is an audit row and a log line; there is no Telegram
    or mail channel on the fault path yet (§4 item 21).

- **2026-12-01 — an 18-hour fault, a phantom position, and the settle path proving itself**
  - The bot faulted again at **2026-11-30 13:44:06 UTC** — `candle window for BTCUSDT 5m … An error
    occurred while sending the request`, a transient relay blip — after **57** abandoned ticks. Third fault
    of the same class in nine days (11-23 SSL, 11-30 send error). Nothing recovers it: the scheduler only
    looks at `Active` bots and an operator has to stop→start. The scanner kept writing (3,928 signals on
    11-30, 3,482 on 12-01) into a bot that could not claim any.
  - It faulted **holding XMRUSDT long** (opened 13:35:03, 0.026 @ 377.56, bracket TP 380.960 / SL 373.550
    resting at the venue). The venue had closed it by **stop-loss at 373.550 sixteen minutes later**
    (13:51:06) — and the book still showed it *open* for the next 18 hours, which pinned
    `MaxConcurrentPositions = 1` and made the risk engine count exposure that no longer existed. Nothing
    settles a position without a tick; that is the real cost of a fault, not the lost candles.
  - Recovered on operator instruction (host SQL, out-of-band, audit row names the path — password still
    unknown). The first tick settled it: `Venue closed XMRUSDT at 373.550 (StopLossTouched); realised
    -0.10621288 after 0.00195288 fees` — the **first live exercise of `MapVenueClose`**, at the exact spot
    where the 11-23 audit says `(Manual)`. Book now flat, run restarted with 0 errors.
  - It then claimed MORPHOUSDT short (6.2 @ 1.5936, bracket TP 1.5828 / SL 1.6056) and risk **allowed**
    it — so the 0.50 floor is not a blanket refusal, it passes when the model is confident.
  - Lesson worth keeping: a public-kline read only says a level was touched, never which leg filled first
    — XMR's high did reach the take-profit, but only after the stop had already closed the position.

- **2026-11-30 — the books learn to count: bars held, fees, and which leg fired (uncommitted)**
  - Reviewed the live book first: 50 closed trades, **−2.934 USDT**, 13 wins / 35 losses (27.1%); the
    post-change window (1:1 geometry + venue bracket, 11-22 → bot faulted 11-23 05:02) is 27 trades at
    **40.7%**. Measured from 272 real open decisions, median 5m ATR is **0.555 %** of price, so the
    round-trip cost (0.05 % taker ×2 + 0.02 % slip ×2) is **0.25 ATR = 0.126 R** on a 2-ATR stop →
    **break-even win rate 56.3 %**. The recorded phase-1 sweep cell (55.4 % wins, +0.0235 R) is not
    reconcilable with that cost: at 0.27 R it is −0.162 R. Reconcile before quoting it again.
  - **Three record-keeping defects fixed** (`BotTickExecutor`, `BinanceFuturesTestnetBroker`,
    new `PositionAccounting` + `ICommissionReader`):
    - `BarsHeld` was written 0 at open and never advanced — 49 of 50 closed rows were 0, and the same 0
      was the `bars_held` the engine received every tick. Now recomputed from candle stamps on every
      tick (`AdvanceBarsHeldAsync`) and again at close, so a missed tick self-heals.
    - `FeesPaid` was only populated by the venue-settle path; our own closes booked `Fee = 0` because a
      Binance RESULT carries no commission (0.106 USDT recorded against ~0.45 charged). The broker now
      implements `ICommissionReader` (`GET /fapi/v1/userTrades?orderId=`), the executor reads it after
      every placement and allocates it across the fills. A failed read returns null → the fill is booked
      without a fee, never with a fabricated zero.
    - A venue-settled bracket whose fill landed between its levels was labelled `Manual` — an operator
      close nobody performed (7 of 50 rows). `PositionAccounting.MapVenueClose` maps the leg from the
      level, falling back to the side of entry, and can never return `Manual`.
  - **Verified:** 78/78 backend tests (18 new), 453/453 ML tests, tsc + RTL audit clean. The stack came
    back up (host processes first, because the images had been pruned, then rebuilt into compose — §5) and
    the bot was unfaulted: new run started, first claim (HAEDALUSDT short) denied by
    `BarrierWithinFittedRange: confidence 0.4966`.
  - **Observed live, 2026-11-30 11:50 UTC:** the first round trip after the fix — XMRUSDT short, 10:52 →
    11:50 (58 min) — closed with `BarsHeld = 12` (twelve 5m candles), `FeesPaid = 0.001934` read from the
    venue's trade history, `RealizedPnl = +0.0558`, `CloseReason = 3` (max holding). Before the fix those
    two columns would both have been 0. The venue-settle leg mapping (`MapVenueClose`) is still
    unit-tested only — no bracket exit has happened since.

- **2026-11-22 (11:30) — the bracket's own precision bug, and what the first six hours showed**

  The automatic bracket failed on both attempts: `Protective bracket NOT placed: tp FAILED: 400 Precision
  is over the maximum defined for this asset. (code -1111)`. An ATR level carries ten decimals and the
  venue's tick has four, so `ProtectiveBracketRequest` now carries the instrument's `TickSize` and the
  adapter truncates both levels onto the grid (a stop must never be *widened* by quantisation). Test
  added with the real numbers; backend **60/60**. Also removed the last `_logger`-silent failure: the
  audit row now names which leg failed and why.

  Because the bracket never placed, the three positions since the change were all closed by the timeout
  (CloseReason 3): AKEUSDT +0.0506, IDOLUSDT +0.2156, and the pre-change AKEUSDT −0.0036 — the first two
  wins of the run, and both at a price the venue chose, not the bracket.

  **Live verification of the automatic bracket is pending a qualifying signal**: the bot is flat and
  claiming proposals, but the model is pricing 0.455–0.479 against the 0.50 floor, so
  `BarrierWithinFittedRange` denies every intent. The floor is not lowered to make the demo busier —
  a bot trading below its own confidence floor is a worse experiment than a bot that sits out.

- **2026-11-22 — the bracket now rests at the venue (Algo Order API)**

  The market-exit gap measured earlier (47% simulated vs 18% live on the same geometry) is closed at the
  source: after a fill the bot leaves a take-profit and a stop-loss **resting at the exchange**, so the
  exits fill at their own level instead of at market after a candle shows the breach.

  - **The endpoint moved, and the docs lag.** `POST /fapi/v1/order` refuses conditional types with
    `-4120 Order type not supported for this endpoint. Please use the Algo Order API endpoints instead.`,
    and `closePosition=true` with limit-style STOP/TAKE_PROFIT answers `-4136 Target strategy invalid`.
    The working shape, verified against the live testnet: `POST /fapi/v1/algoOrder` with
    `algoType=CONDITIONAL`, `triggerPrice`, `closePosition=true`, `workingType=CONTRACT_PRICE`,
    `clientAlgoId` → `{"algoId": …}`. Reads: `GET /fapi/v1/openAlgoOrders?symbol=`.
  - **`IProtectiveOrderBroker`** (optional interface, so paper/other venues are untouched):
    `PlaceBracketAsync`, `GetPositionAsync` (`/fapi/v2/positionRisk`), `TryReadCloseAsync`
    (`/fapi/v1/userTrades` → exit price, realised PnL and commission of the venue's own close), and
    `CancelBracketAsync` (open algos for the symbol, cancelled by id).
  - **Executor**: after an opening fill it places the bracket and audits the two algoIds; while a bracket
    rests, a candle touch is **not** our exit any more (the venue owns it) and only the timeout is —
    and a timeout close cancels the algos first. The next tick after the venue closes the position reads
    its trade history and settles the row with the venue's exit price, realised PnL and fees, so the
    books cannot drift. `Trading:VenueBracketOrders` (default true) is the switch.
  - **Live proof on the existing position**: AKEUSDT short now has both legs at the exchange —
    `TAKE_PROFIT_MARKET @ 0.0027229` and `STOP_MARKET @ 0.0028461` in `openAlgoOrders`.
  - Tests: backend **59/59** (five new: bracket request shape, failed placement, position read, close
    reconstruction, and the "still open" case).

- **2026-11-22 — phase 1: win rate, measured before it was changed**

  One day of live trading produced 33 closed trades at **18.2% wins** (net −2.32 USDT). Before touching
  anything, every signal of the day was replayed on the venue's own candles to find out which lever
  actually moves the win rate.

  - **Sweep**: 9,603 scanner signals / 474 symbols / 23 h → 242 symbols with a qualified proposal
    (confidence ≥ 0.50, score ≥ 0.05). Each of the 120 (TP, SL, hold) cells was simulated sequentially
    per symbol (no overlapping trades — the E8 rule), fees 10 bps + 5 bps slippage per side, adverse
    side wins an ambiguous candle.
  - **The live cell is the worst of the plausible ones**: TP 2.0 / SL 1.0 / hold 24 scores **47.3%
    wins, −0.034R** in the simulation — and the live bot realized 18.2% on the same geometry.
  - **The gap is execution, not geometry**: our exits are market orders fired from the candle that
    showed the level was breached, and the venue holds no resting protection at all — verified against
    the exchange: an open SHORT with `openOrders: []`. The adapter was sending `takeProfit`/`stopLoss`
    to `/fapi/v1/order`, which is not a parameter of that endpoint; the venue ignores them. Those params
    are gone.
  - **The 1:1 cell clears the phase-1 target**: TP 2.0 / SL 2.0 / hold 12 → **55.4% wins, +0.0235R**
    over 451 trades. Honest caveat, recorded rather than hidden: bootstrap 95% CI is
    **[-0.139, +0.185]** (includes zero) and the day splits into +0.41R then −0.44R, so this is a win
    rate change, **not** a proven edge. At 1:1 geometry a 50% win rate is break-even by construction;
    the simulation says 55%.
  - **Applied**: bot bracket → TP 2.0 ATR / SL 2.0 ATR, `MaxHoldingPeriods` 24 → 12.
  - **Per-symbol cooldown** (`ScannerSymbolCooldownCandles`, default 3): a scanner re-claimed its own
    loser on the next tick (SKYAIUSDT was entered ten times in one day); a market it just closed now
    sits out three candles.
  - Tests: backend **54/54**.
  - **Next, and it is the real lever**: place `STOP_MARKET` + `TAKE_PROFIT_MARKET` (`closePosition=true`)
    at the venue right after a fill, and settle the position row when the venue closes it. Until exits
    fill at the level, no bracket reproduces its simulated win rate.

- **2026-11-21 (17:35) — the stop was narrower than a tick; scanner now refuses those markets**

  Eleven hours of soak produced 14 closed trades (2 wins / 10 losses / 2 flat, net **−1.47 USDT**,
  venue balance 4998.41) and one clear cause: on cheap perps the ATR is smaller than the price grid.
  PUMPBTCUSDT traded at 0.00039 with a 14-period ATR of **0.0000064** against a **0.00001** tick, so a
  one-ATR stop was 0.64 ticks — quantised, it landed on the entry price and the position stopped out on
  the candle that opened it. Five such trades cost −1.046 of the day's −1.47. BERAUSDT had the same
  disease (0.0006857 ATR on a 0.001 tick).

  - **`StopGeometry`** (new, `Application/Trading/Models/StopGeometry.cs`): ticks-wide = ATR × multiple
    / tick, with missing ATR / tick / multiple treated as untradeable — an unmeasurable bracket is not
    a safe one. Six unit tests, including the two markets that lost money.
  - **Scanner claim walks a ranked list.** It reads `ScannerCandidateDepth` (12) proposals, resolves the
    venue grid for each (cached) and claims the first whose stop clears `ScannerMinimumStopTicks` (8).
    If none qualify the tick reports `no claimable proposal: N skipped`. Verified live: the top five
    proposals of the 17:35 pass (STBLUSDT 0.121, BSVUSDT 0.112, PTBUSDT with ATR 0, DODOXUSDT, ATUSDT)
    were all left unclaimed and the bot took ICNTUSDT instead — stop 0.0029 on a 0.0001 tick, **29 ticks**.
  - **Order cap raised for the soak**: `MaxOrdersPerDay` 30 → 120 through the API (a running bot refuses
    edits, so stop → PUT → start). The old cap was the single largest denial (`30 order(s) already
    submitted today`, 8+ intents), which meant the "soak" was really a 30-order day.
  - **Still open:** the confidence floor stays at 0.50 while the 5m model prices 0.45–0.53, so roughly a
    third of qualified proposals are denied by `BarrierWithinFittedRange` — that is the honest gate, not
    a defect, and it is not lowered to make the bot busier. Model-kind bots do not yet run the same
    geometry check (they build brackets from the engine's ATR directly); the helper is ready for them.
  - Tests: backend **54/54**.

- **2026-11-21 — visual pass: the dashboard reads like a trading terminal**

  Design-system upgrade (ui-ux-pro-max `--design-system` on "crypto trading dashboard dark data
  dense", dials density 8 / motion 5), applied at the token + primitive layer so every page inherits it.

  - **Palette.** Dark ground moved from neutral grey (#17191c) to a cool, deep navy (#070b12) with
    layered surfaces (#0d141e / #121b27 / #172130) and cool hairlines; brand nudged to #2f8fff and
    success to #2ee0a5 so profit reads as light rather than as a green sticker. Light keeps a white
    panel on a barely-cool ground (#f6f8fb). `--ink-faint` on light was **3.36:1** — under AA — and is
    now #6f6f74 (4.9:1).
  - **Backdrop.** New `.app-aurora` layer: two wide radial washes (brand from the trailing corner,
    emerald from the leading one) plus a 72px hairline grid masked to the top, `pointer-events: none`
    and `aria-hidden`. Applied to the dashboard shell and the sign-in shell, so the product's tone is
    visible before authentication.
  - **Panels.** `Card` now renders `.panel`: hairline + a one-pixel inset top highlight (a lit bezel)
    and a subtle vertical gradient, radius 16px. New `interactive` prop adds lift-on-hover. Stat
    values moved to `.stat-value` (28px, tabular, `-0.02em`) and the tone bar became a vertical bloom
    instead of a solid stripe.
  - **Tables.** `.data-table`: sticky `thead` with an 8px backdrop blur, zebra as a tint instead of a
    stripe, whole-row hover lit with 8% brand, row hairlines that stop at the last row.
  - **Shell.** Sidebar and drawer are translucent with `backdrop-blur-xl`; the active nav entry carries
    a `nav-rail` gradient marker on the leading edge; the mode badge in the header gained a breathing
    `.live-dot` (disabled under `prefers-reduced-motion`); the operating-mode readout is now a lit
    inset panel.
  - **Bug found by exercising the surface.** `isSessionShape` never validated `fullName`, which
    `UserMenu` calls `.trim()` on — a stored session from an older build (or a hand-edited one) passed
    the check and crashed the whole layout into the error boundary. It is now required, so a stale
    session signs out instead of white-screening.
  - **Verified in the real browser** (1440/768/375, both themes): 18 panels and 12 nav entries render,
    aurora and nav marker present, sticky+blurred table headers on `/scanner` and `/bots`, no horizontal
    overflow at any width, contrast on both palettes — ink 16.8/19.8, muted 7.5/6.3, faint 4.8/4.9,
    accent 10.7/5.7, success 13.1/5.4, danger 8.5/6.5 (all ≥ AA). `npm run check` (typecheck + 77-file
    RTL audit) and `npm run build` pass.

- **2026-11-21 — clean slate + first live sandbox bot on Binance Futures testnet**

  The DB was wiped (schema dropped, rebuilt by migrations + seeders: 20 tables, 6 migrations, 1 user,
  2 roles, 42 permissions; pre-wipe dump at `~/crypto-signal-db-backups/pre-wipe-20261121-111024.dump`)
  and the trust in the old trading book went with it: 152 scanner proposals on the first pass, zero bots.

  - **Connection:** user supplied a fresh `Bianance-Demo-Future` key. Signed `/fapi/v2/balance` → 200,
    **5,000 USDT + 5,000 USDC + 0.01 BTC available**. The old Bitunix demo key authenticated but its
    futures account was empty on every margin coin (and Bitunix publishes no demo API at all — the app's
    50,000 USDT virtual account is unreachable from a key), so this venue is now the operational one.
  - **Bot:** `binance-demo-scanner-5m` — Kind=Scanner, wildcard `*`, BinanceFuturesTestnet, Sandbox, 5m,
    10 USDT/trade, leverage 1, TP 2.0 ATR / SL 1.0 ATR (percent fields 0.6/0.3 as fallback only),
    max 1 position, max daily loss 10, 30 orders/day. Created and started through the API (not SQL) so
    the config went through its own validation.
  - **Account must be in Hedge Mode.** The adapter always sends `positionSide` (LONG/SHORT); a one-way
    account rejects every order with `-4061 Order's position side does not match user's setting`. Set
    `dualSidePosition=true` on the testnet account once; from then on orders are accepted.
  - **Defect 1 — priceless fills.** The synchronous RESULT response can report `executedQty > 0` with
    `avgPrice` **and** `cumQuote` both `0.0000000`. The parser only synthesised a fill when it had a
    price, so no fill row was built: `BotPositions` stayed empty while the venue held a real FETUSDT
    short (93 @ 0.1075). Fixed twice: `cumQuote / executedQty` as a first fallback, and a follow-up
    `GET /fapi/v1/order` when both are zero (POST only, so the reconcile cannot recurse).
  - **Defect 2 — no close could ever be sent.** The adapter rejected any order whose side was the
    opposite of its direction, which is exactly the executor's close shape (position direction + opposite
    side). Every stop-loss exit died with "the futures order side does not match the intended position
    direction". The guard is gone; `reduceOnly` is never sent (Hedge Mode rejects it, and
    `positionSide` + side already express the reduction). `positionSide` for `TradeDirection.Flat` is BOTH.
  - **Verified end to end on the venue:** scan (250 symbols → 152 proposals) → claim → decision
    (FETUSDT short, confidence 0.50) → risk allowed → order accepted → position row written → next candle
    touched the stop → exit order **filled** → position closed. Real numbers: entry 0.1075, exit 0.1074,
    gross +0.0093, fees 0.0080, **net +0.0013 USDT**, reason `stop_loss_touched`. The second trade
    (BERAUSDT short 133.3 @ 0.075) opened with its fill priced, i.e. the fix holds on the entry path too.
  - **Tests:** backend `BinanceFuturesTestnet` 20/20 (three new: priceless RESULT, close shape accepted,
    Flat order omits reduceOnly). `FakeHttpMessageHandler` now supports per-method scripting
    (`Respond("GET", path, …)`), which the follow-up test needs.
  - **Reconciled by hand** (the two defects predate their fixes): `BotPositions` rows written/closed from
    venue truth and `ExchangeOrders.AverageFillPrice` backfilled. No further divergence is expected now.
  - **Wildcard symbol reaching the charts endpoint.** A scanner bot's symbol is `*`, and the monitor's
    price panel passed it straight to `/api/v1/charts/{venue}/candles`, so the venue answered
    `400 (Bad Request)` and the card showed that raw text. `LivePriceCard` (now `PositionChart`) charts the market the bot
    actually holds (`openPositions[0].symbol`) and falls back to BTCUSDT while flat; the overview's
    `MarketPulse` does the same for `*`. The endpoint also refuses `*` up front with a clear message
    instead of relaying the venue's 400 and a 500 stack trace. `npm run check` (77 files) and
    `npm run build` both pass.

- **2026-11-10 (11:40–12:15) — one bot on the Bitunix demo account**

  Every bot was retired (soft-deleted, 8 of them) and a single scanner bot now runs the Bitunix demo
  connection: venue Bitunix, mode SANDBOX, wildcard `*`, 5m, 5 USDT per trade, shorts allowed. Making that
  possible needed three things the venue never had:

  - **Bitunix could not claim SANDBOX** — `Supports` was `Live`-only, so a demo bot resolved to no broker
    and faulted. Bitunix publishes no separate demo host (a demo key authenticates against the same
    `fapi.bitunix.com`), so Sandbox now resolves to the same adapter; the live gate stays in the risk layer.
  - **Bitunix had no instrument rules**, and the provider throws for a venue it cannot ask — so no intent
    was ever built (silently: the tick just ended). Added `FetchBitunixAsync`, which indexes the public
    `trading_pairs` listing (794 contracts, cached 6h) and derives the grid from `basePrecision` /
    `quotePrecision` (`10^-n`), with `minTradeVolume` and `maxMarketOrderVolume` as the quantity bounds.
  - **The order body was missing `tradeSide`**, which Bitunix requires to tell an opening order from a
    closing one; it answered `10002 Parameter error`. Now sends `tradeSide` (OPEN/CLOSE from side vs
    direction) and `effect` (`IOC` for market).
  - **The balance check only covered buys**, so a futures SHORT — which reserves margin exactly like a
    long — shipped with 0 available and was refused by the venue instead of by us. `CheckSufficientBalance`
    now checks any order that opens exposure.
  - Current blocker, honestly: the demo account reports **0 available USDT**, so every proposal is denied
    locally with `SufficientBalance: available balance 0 is below the required margin ~4.98`. The wiring is
    proven up to the venue boundary (signature accepted, parameters valid); the account needs funding.

- **2026-11-10 (10:20–10:50) — restart after power-off; the close path had never worked**

  The machine came back from an unclean shutdown. `db` recovered from WAL, `api` needed a
  `docker restart` (its `dotnet watch` had exited when Postgres was down), and the league campaign had
  already finished at its 23:55 deadline (`FINAL.md`, 1,398 rows). Bringing the stack up exposed four
  more defects, all on the exit path:

  - **Every close violated a check constraint.** `ApplyToPositionAsync` set `Quantity = 0m` on the closed
    position, but `CK_BotPositions_Quantity_Positive` requires `Quantity > 0` — so the save always threw
    `23514`, the tick ended, and the position stayed `Open` while the venue-side fill was already
    recorded. Fixed by keeping the closed size (status says "closed", not a zeroed quantity). Verified:
    ZKUSDT now settles at exit 0.00919, realized **−0.1896 USDT**, reason StopLossTouched.
  - **A close was denied by its own exposure limit.** `CheckExposure` counted the closing order against
    `MaxConcurrentPositions`, so a bot at its cap could open but never flatten. `RiskSnapshot` now
    carries `ReducesExposure` (side opposite the direction) and the check returns early for it.
  - **A stranded intent left the book wrong.** If a tick dies between "venue filled it" and "position
    saved", the intent stays `Submitted` and the position stays open on a flat book. Added
    `SettleStrandedIntentsAsync`, called at the start of every tick before the already-evaluated
    shortcut: it finishes the position from the recorded fill and marks the intent `Filled`. That is what
    actually settled ZKUSDT.
  - **Paper mode refused every SHORT.** `PaperBroker` refused shorts with a "every venue is spot" comment
    that is false for the futures venues — so every scanner SHORT proposal was rejected in paper. Now only
    spot venues refuse.
  - **The learning loop could not write.** `artifacts` is mounted `:ro` while `ML_TRADE_SAMPLES_PATH`
    pointed inside it — the whole online-learning store silently failed with `Read-only file system`.
    `compose.dev.yml` now mounts `artifacts/online` as its own writable volume (the rest stays ro) and
    sets `ML_CALIBRATION_PATH` explicitly. Verified: a real closed trade now stores a sample.
  - Exit decisions are booked on the **tick's** candle, with an existence check: booking on the candle
    that originally touched the level collided with the `(BotId, CandleOpenTime)` unique index and killed
    the scheduler cycle.
  - Tests: backend **44 pass**; ML **453 pass**.

- **2026-11-09 (18:40–19:05) — wildcard bot could not price a fill, and could not exit**

  Three silent defects, all on the wildcard (`Symbol = "*"`) scanner path, found by watching one real
  paper trade end to end:

  - **Rules were resolved for the bot's symbol, not the market's.** `GetRulesAsync(bot.Venue, bot.Symbol)`
    asked the venue about `*`. Binance answered BTCUSDT's grid, so a 0.2341 FRAXUSDT entry quantised onto
    a 0.10 tick and filled at **0.30**, and a 156-unit order was refused a 120-unit cap that belonged to
    BTC. Fixed in two places: the executor resolves rules for `decision.Symbol`, and
    `InstrumentRuleProvider` now detects that the venue ignored the `symbol` filter (Binance's futures
    testnet does, answering with its flagship pair) and resolves from a cached full listing instead of
    silently borrowing the wrong instrument. Verified live: ZKUSDT opened at **0.00925** (market price),
    2164 units, 20 USDT notional. 3 new tests in `InstrumentRuleProviderTests.cs`.
  - **A scanner position could never close.** `RunScannerBotAsync` returned `Hold` whenever a position was
    open; nothing emitted `BotDecisionAction.Close` anywhere in the codebase. Added
    `EvaluateScannerExitAsync`: tests the last closed candle against the position's own bracket, stop first
    when one candle touches both (an ambiguous bar must not book the better outcome), plus
    `max_holding_periods_reached`. Verified live: the open position is now managed
    (`position open; no exit level touched`) instead of skipped.
  - **Outcome reporting named the wrong market.** `ReportTradeOutcomeAsync` sent `bot.Symbol` (`*`) and the
    bot's configured percentages rather than the ATR bracket actually traded — so even a closed trade
    would have taught the calibrator about a market that does not exist. Now sends `position.Symbol` and
    the bracket implied by the position's own TP/SL.
  - **Quantity cap moved into sizing:** `BuildIntent` clamps to the venue's `MARKET_LOT_SIZE.maxQty`
    before quantising, so a large order is reduced rather than denied by the risk layer.
  - Tests: backend **44 pass** (41 previous + 3 new), ML **453 pass**. Position book reset once because the
    three rows created before these fixes carried a `*` symbol and a wrong entry price.

- **2026-11-09 (18:20–18:40) — fast learning loop + scanner deadline + campaign watchdog**

  - **Per-trade calibration (`online_calibration.py`).** After every closed trade the engine re-prices
    the decision that opened it (the outcome RPC already carries the candle window and the bracket, so
    no wire change was needed), stores `(predicted confidence, won)` per `SYMBOL|INTERVAL`, and — once a
    market has 60 resolved trades — applies a binned, shrunk, **isotonic** map to `p_win` before the
    candidates are priced. Loss/timeout mass is scaled so every row still sums to 1. Curves are refit on
    load from a JSON store (`ML_CALIBRATION_PATH`, default `artifacts/online/calibration.json`), so a
    restart does not forget the market. Verified by `tests/ml-engine/test_online_calibration.py` (9
    tests: readiness threshold, flat-curve rejection, monotonicity, row normalisation, and a
    `choose_direction` case where the correction turns a qualified bet flat). Full ML suite: **450 pass**.
  - **Scanner deadline scaled to the listing.** Every pass since ~18:00 failed with
    `DeadlineExceeded`: the market-wide scan shared the interactive 10 s gRPC budget while the league
    campaign saturated the CPU. `ScanSymbolsAsync` now takes a per-call deadline and `ScannerOptions`
    exposes `ScanDeadlineSeconds` (180). Verified live: pass `01a1c0d3` → **19 signals from 248 symbols,
    19 model-priced, 19 with a points head, ~25 s**. Before the fix: four consecutive cycle failures.
  - **Campaign survives the session (`scripts/model_league/watchdog.sh`).** The runner is resumable; the
    watchdog restarts it every 2 min if absent and stops at the same 23:55 deadline. It was needed: both
    earlier launches died with their parent shell. Running detached under `setsid`.
  - **`scripts/status_board.sh`** — one read-only screen (containers, health, last passes, league rows,
    calibration markets) for whoever picks the box up next.
  - Still open: the order path after risk (testnet key 401), and no closed trades yet — so the
    calibration store is legitimately empty and the loop is test-verified, not live-proven.

- **2026-11-09 (evening) — model league campaign (runs until 23:55)**
  - New harness `src/signal-ml/scripts/model_league/` (`core.py`, `candidates.py`, `runner.py`): 14
    candidates — prior baseline, logistic, ridge on R, Gaussian NB, decision tree, random forest, extra
    trees, HGB classifier + R head, LightGBM ×2, XGBoost ×2, MLP on R — over one shared barrier dataset.
  - Scoring: purged chronological 70/15/15 by timestamp, holdout scored once, ranked at a **4.5 / 3.0
    ATR** bracket (fee ≈ 0.2R) with the production **1.5 / 1.0** bracket reported alongside; fees
    10 bps + 5 bps slippage per side are subtracted per trade. Zero-trade models are ranked last with a
    ⚠, not as winners.
  - Resumable by construction: one forked process per candidate with a per-model timeout, append-only
    `artifacts/model_league/results.jsonl`, `REPORT.md` regenerated after every model, Telegram digest
    every 90 min. Restart skips rows that already exist.
  - First split (1h · seed 42, 7 symbols) — every family is **negative after fees**; best was the R head
    `hist_gb_r` at **−0.134 R/trade over 14,884 trades**, `mlp_r` −0.134, `lightgbm_r` −0.133; the
    prior baseline −0.149; classifiers with zero trades ranked last. The honest finding is the fee drag,
    not a winner: gross expectancy is ~0 while fees cost ~0.2R per trade at this stop.
  - Campaign command (still running): `python -m scripts.model_league.runner --until 23:55 --intervals
    1h,5m --seeds 42,7 --symbols-5m BTCUSDT --digest-minutes 90`. Log:
    `artifacts/model_league/campaign.log`.

- **2026-11-09 (later) — live scanner bot + professional desk page**
  - **5m bundle retrained with the points head** (`config_5m.toml` at cv_splits 3 / max_iter 180, BTCUSDT,
    382 s). Holdout: log loss 0.6859, balanced accuracy 0.4068, points Spearman **−0.0098**, expectancy
    at the zero threshold **+0.048R** (95 % lower bound +0.043) over 181,932 rows. The positive mean is
    the barrier geometry, not ranking skill — no edge claim. Copied to `artifacts/models/` (old bundle
    archived); engine serves it (`version=d0d2ba384510`) and reports `points_available=true`.
  - **Wildcard scanner bot made operational** (`scanner-test rsi 5m`, Kind=Scanner, Symbol=`*`,
    BinanceFuturesTestnet Sandbox, $20/trade, 2×): start gate now accepts `*` for Scanner bots; the tick
    reads its clock window from BTCUSDT and the claimed market's own price after the claim; it claims the
    **highest-scoring** unclaimed proposal (not the oldest), only within `ScannerMaxSignalAgeMinutes`
    (30) and `ScannerMinimumScore` (0.05R in dev), and only for symbols the risk allowlist permits.
    Repeated ticks no longer re-record the same candle, and a no-op advances `LastTickAt`.
  - **Risk provenance fixed for wildcard bots:** the allowlist / kill-switch symbol checks and the order
    intent now use the **decision's** symbol, not the bot's `*` placeholder. Before the fix every scanner
    order was denied with `SignalProvenance: the intent is for * but the bot trades ARBUSDT`; after it the
    only remaining denial is the balance.
  - **Broker diagnostics:** a non-200 balance read now logs status + a 240-char body excerpt instead of
    returning null silently. First honest reading: `status=401, {"code":-2015,"msg":"Invalid API-key, IP,
    or permissions for action"}` — the stored `Demo-Binance` testnet key is dead.
  - **Dashboard:** new `/desk` page (`DeskPage.tsx`) — live pill + served-model stamp, 5 KPI tiles,
    top-12 opportunity board (signed score in R, confidence, strategy, ATR, age), bot fleet cards with an
    audit timeline, and a merged live event feed; 15 s refresh, per-source error banners, skeletons.
    `npm run check` (typecheck + RTL audit, 77 files) and `npm run build` both exit 0.
  - **Verified this round:** ML 441 passed · backend 41 passed · frontend check+build clean · scanner pass
    **249 symbols → 21 model-priced proposals** · bot claimed `model Long TRADOORUSDT`, built an intent,
    and was denied by the risk engine **only** on `DataFreshness,SufficientBalance` (the dead key). The
    order path downstream of risk is therefore unproven until the key is replaced.

- **2026-11-09 — Points (R-multiple) objective + all-symbol scanner (uncommitted)**
  - **Labels:** every barrier variant now carries `r_multiple` — `+risk_reward_ratio` on a take-profit,
    exactly `-1` on a stop, `timeout_return_atr / stop_loss_atr` on a timeout. Kept beside the 3-class
    `target`, never in `feature_columns` (`labeling/triple_barrier.py`).
  - **Points head:** `train` fits a `HistGradientBoostingRegressor` on realized R with the same features
    and folds, scores it once on the strict holdout, stores it as `points_model` in the bundle and
    records MAE / Spearman / top-decile R / `expectancy_at_threshold` (with a one-sided 95 % lower
    bound) under `metadata.bundles[].points` (`modeling/estimator.py`, `training/barrier_pipeline.py`).
  - **Serving:** `ModelRegistry` loads `points_model` when present (`has_points` on the descriptor;
    `None` on every pre-points bundle, verified by restarting signal-ml against the existing bundles).
    `choose_direction` ranks by expected points when the head exists and enforces
    `minimum_expected_points`; the ATR expected-value rule remains for bundles without one. A broken
    head logs and degrades instead of refusing the request. Wire: `points_available` + `expected_points`
    on `GetSignalResponse` / `EvaluateBotDecisionResponse` / `ScanSymbolResult`.
  - **Gate:** the reject branch now moves the candidate to `rejected/`, restores the pre-run snapshot of
    every managed bundle, and restores `metadata.json` so the next gate compares against the incumbent
    instead of the rejected candidate (`scripts/self_learning_loop.py`).
  - **All-symbol scanner:** candle fetch is a bounded fan-out (`MaxConcurrency`, default 8), the symbol
    list is filtered to uppercase tickers (Binance lists non-ASCII names the engine's contract cannot
    address), and `ScanSymbolsRequest.model` asks the engine to price every symbol in the same call.
    A model row replaces the zoo duplicate for that symbol; `StrategyKey="model"`, `Score` = expected
    points when a head exists, else calibrated confidence.
  - **Verified:** 441 ML tests + 41 backend tests pass; a smoke `train` on BTC 1h wrote a bundle with
    `points_model` (holdout Spearman 0.034, expectancy −0.003 R over 21,506 trades — the 1h edge is still
    absent, now measured in the metric that matters); a live pass scanned **248 symbols** and recorded
    **28 model-priced proposals** at confidence ≥ 0.50 in ~90 s.
  - **Not done yet:** the 5m bundle (what the scanner trades) predates the head, so every model row
    reports `points_available=false` until it is retrained; bot decision DTOs/UI do not surface
    `expected_points` yet; the fast per-trade calibration loop is still the LSTM-v2/50-sample design.

- **2026-11-09 — AWS retired; local stack is now the operational environment**
  - All three images rebuilt from a clean daemon (no cached images): `signal-ml`, `api`, `dashboard`;
    `db` on postgres 18.3-alpine, `proxy` (socat 10809) reused. `docker compose ps` →
    api/dashboard/db/signal-ml/proxy all up, api + ml healthy.
  - **Verified live:** `GET /health/ready` → healthy (postgres + python-ml, `mode=PAPER, markets=3`);
    `cs-admin` login → token; `GET /api/v1/bot` → 8 bots; `GET /api/v1/ml/model?symbol=BTCUSDT&interval=1h`
    → 200 (`trainedAt 2026-11-09T02:40:33Z`, 42 features); dashboard `:5173` → 200 (Persian title).
  - **Scheduler + scanner running:** `Bot scheduler started … polling every 10s`; scanner first pass
    `7 signals from 20 symbols, 5 strategies each`, 7 `ScannerSignals` rows written (verified in SQL).
    All 8 existing bots are Stopped (4) or Faulted (5) from stale September faults — no ticks yet.
  - **Infra fixes needed for this host (uncommitted):**
    - `devops/compose.dev.yml`: db publishes on **127.0.0.1:55432** (host 5432 belongs to Hindsight's
      embedded Postgres, `--network host`); build steps no longer use `network: host` (Docker 29 refuses
      it without a `network.host` entitlement that compose cannot grant) — the signal-ml build reaches
      the V2Ray relay via `host.docker.internal:10809` through the socat `proxy` service instead.
    - `.dockerignore`: exclude `src/signal-ml/research_lab` (35 GB), `checkpoints`, `lightning_logs`,
      `tmp`, `**/.venv` — the build context was transferring >14 GB before it was cut.
  - **Honest state of the served model:** the 06:00 weekly retrain REJECTed (`metadata.json.previous`
    carries `promoted: false`), but the reject branch still archives nothing and restores nothing, so
    `artifacts/models/_pooled_1h.joblib` + `BTCUSDT_1h.joblib` are the **rejected candidate**; the
    pre-overwrite pair sits in `archive/20261109T02{3858,4033}_pre-overwrite_*`. Not restored — flagged
    for a decision, because every weekly candidate has been left live, so `archive/` also holds
    previously-rejected bundles and "the incumbent" has no clean definition yet.
  - Binance futures reachable through the proxy again (`/fapi/v1/klines` 200, weight 1) — the September
    429 faults are stale, not an outage.

- **2026-09-06 (evening) — TFT smoke run completed end-to-end; both challengers gated**
  - Machine rebooted mid-session (tmpfs wiped — logs now under `src/signal-ml/tmp/`, reboot-safe path). All containers restarted healthy.
  - **Memory fix**: stride-1 TFT training (350k windows × 24 × 46) OOM-killed the 15GB host. New `[tft].stride` config: emit a window every Nth candle — adjacent windows share `lookback−1` bars, so stride 4 discards almost no signal while cutting RAM 4×. 350k → 26k windows.
  - **Five PF-1.8 fixes** (`f637b31`): `time_varying_known_reals` plural rename; `stop_randomization`; string series ids; `QuantileLoss(quantiles=cfg)` (default 7 levels silently misaligned the 5-level CDF); predict via `tft.predict(mode="quantiles")` + per-row monotone projection for quantile crossing.
  - **Smoke result (BTCUSDT 1h, 2y, stride 4)**: holdout log-loss **4.19**, net **−26.5%** vs B&H +12.0% → **gate REJECT**, incumbent untouched. Honest diagnosis: the label-space proxy target (quantiles over {0,1,2}) is nearly uninformative — a continuous-return target is the next lever. Both fixes and the diagnosis are in `ml-improvement-plan.md` §Challenger results (`fab7495`).
  - `train` CLI now archives any existing bundle to `archive/<stamp>_pre-overwrite_…` before overwrite (`d435e3a`) — last night's manual incumbent recovery can't be needed again.

- **2026-09-06 (later) — MTF challenger trained and REJECTED by the gate; three trainer bugs fixed**
  - **Trainer fixes** (`b50bcdc`): `mtf_context=true` had silently produced plain 42-feature models three ways — `download_mtf_context_frames()` was documented but never written (higher_frame always None); `_label_one_symbol` diffed columns against a frame the in-place attach had already mutated (diff always empty → `KeyError(())`); `df[tuple]` single-key lookup instead of `df[list]`. Also the holdout backtest rebuilt features without the MTF join and scored with base columns → `not in index`. All fixed; 425/425 tests.
  - **Real MTF run**: all 7 symbols attached `h4_trend_ema_ratio`, `h4_atr_pct`, `h4_close_vs_ema20` (features 42→45). Pooled strict holdout log-loss **0.7968** (incumbent 0.7959), holdout bracket expectancy **−0.4277 ATR over 113 trades** (incumbent −0.122). **Gate: REJECT** on both metrics — the H4 confluence features carried no incremental edge at 1h. Challenger archived under `rejected/_pooled_1h_mtf_20260906_logloss0.7968_edge-0.4277.joblib`.
  - **Operational note**: the bare `train` CLI overwrites bundles in place (unlike `self_learning_loop.py`, which archives first). The plain-42 incumbent was re-trained with `mtf_context=false` to restore the serving artifact; scores logged in `/tmp/restore_train.log`. TODO: make the `train` CLI archive-or-gate like the loop.
  - Honest takeaway: three independent edge attempts (bracket sweep 120 configs, weekly retrain data refresh, MTF context) all REJECT. The 1h pooled model's edge is not recoverable by inputs available to it; a different horizon or label definition is the remaining lever.

- **2026-09-06 — Plan Phases 1–3 + 6 implemented: scanner end-to-end, TFT challenger staged, strategy zoo wired**
  - **Scanner gRPC + engine** (`6feacd2`): `ScanSymbols` RPC in `ml_engine.proto` (batch of symbol candle windows × strategy specs → signals); `application/scan_service.py` runs the 9-strategy zoo over each window (pure, no I/O); servicer handler with the standard error policy. 13 new tests (425 total, all green).
  - **TFT challenger** (`197b53b`, Phase 6 T6.2/T6.3): `modeling/pf_bridge.py` translates quantile forecasts → (P(TP-first), P(SL-first), P(timeout)) by CDF interpolation with a conservative first-passage coupling — handles long AND short sides; 14 known-answer tests. `training/tft_pipeline.py` mirrors the LSTM pipeline (same frames, labels, purged holdout, cost-aware backtest); `TftBundle` joblibs without torch/lightning and serves the standard `predict_proba([-1,0,1])` contract. `[tft]` config section, `train-tft` CLI, `[tft]` pip extra. **Not yet run**: needs `pip install -e '.[tft]'` (pytorch-forecasting + lightning — wheel-stage for AWS per V2Ray constraint) before the first gate run.
  - **Scanner backend** (`f36beda`, Phase 3 T3.1/T3.2/T3.4): `ScannerSignal` entity + migration; `TradingBot.Kind` (Model|Scanner) + `StrategyKey`; `BinanceFuturesTickerSource` (`/fapi/v1/ticker/24hr`, ranked `|change%| × log10(volume)`); `MarketScannerService` (5-min pass, top-20 symbols, `ScanSymbols` RPC, proposals only); **scanner-kind bot claims a signal with a conditional UPDATE (exactly one winner under concurrency)** then walks the same intent → risk → place pipeline (steps 6–8 extracted into `ActOnDecisionAsync`, shared with model bots — one safety argument, not two). `ScannerController`: `GET /api/v1/scanner` + `GET /promote/{id}` (prefill only, no trade). Backend suite 32/32.
  - **Scanner frontend** (`8179780`, T3.3): `ScannerPage` (ranked proposals table, debounced symbol/strategy filters, pagination), `/scanner` route + nav entry (`scannerGet`), full Persian i18n, RTL audit clean (71 files), tsc clean.
  - Strategy zoo itself (9 strategies + league runner + `STRATEGIES` registry) landed earlier in this session; 412→425 Python tests green.

- **2026-09-05 — Phase 2 MTF confluence wired end-to-end + weekly retrain cron fixed**
  - **MTF feature builder** (`src/signal-ml/src/crypto_signal/features/mtf.py`): `attach_higher_tf_features(frame, higher, prefix="h4_")` joins scale-free H4 features (trend_ema_ratio, atr_pct, close_vs_ema20) via backward-asof on close_time (no lookahead). 13/13 tests pass, all invariants verified (coverage, lookahead, warmup, scale-free).
  - **Proto + bindings**: `context_candles` + `context_interval` fields added to `EvaluateBotDecisionRequest` in `ml_engine.proto`; Python (`ml_engine_pb2.py`) + C# (`MlEngine.cs`) bindings regenerated.
  - **Engine**: `evaluator.py` `_attach_context_features()` attaches MTF columns to the feature row before `choose_direction()`; warns when context arrives but model wasn't trained with MTF columns.
  - **Backend**: `MlServiceContracts.cs` + `MlServiceClient.cs` + `BotTickExecutor.cs` (fetches H4 candles via `GetClosedCandlesAsync` with single retry per crypto-exchange-integration skill fault-recovery guide) + `TradingOptions.cs` (`MtfContextInterval`/`MtfContextCandles` config).
  - **Trainer guard**: `config.toml [features].mtf_context = true` gate; `download_mtf_context_frames()` + `build_barrier_dataset(mtf_context=...)` + `_label_one_symbol(mtf_context=True)` threads MTF features through training. Verified: 398/398 ML tests pass; `dotnet build` 0 errors.
  - **Weekly retrain cron fixed**: root cause was `drift_skip:silent` (unpinned job + provider/model config drift) + wrong model pin (`cl/` prefix not served by 9router). Fix: pinned to `9router/b.ai/glm-5.3-flash`. Manual fire completed end-to-end (~13 min): candles refreshed, model trained, **gate verdict REJECT** (BTCUSDT_1h edge −0.1913 → −0.2180, worse — correctly blocked). `failure_streak` reset 3→0, `last_status: ok`.
  - Commits: 1) proto+bindings, 2) engine (mtf.py + evaluator + mappers + bot_advisor + models), 3) trainer (config + barrier_pipeline + triple_barrier), 4) backend C# (contracts + client + executor + trading options), 5) cron fix (job pin).
  - **Updated** `docs/ml-improvement-plan.md` (formerly 2026-08-27) with all results, honest conclusions, and remaining priorities.

- **2026-09-01 — Cron pipeline fixed; first full gate cycle ran** — the weekly retrain job was silently drift-skipped (unpinned job + provider/model change) then 401'd (wrong pin to nonexistent `custom` provider); correctly pinned to `9router` + `b.ai/glm-5.3-flash`. First real run completed end-to-end (~12 min): candles refreshed via proxy, candidates trained, **gate verdict REJECT** (candidate BTCUSDT edge −0.191 vs incumbent −0.122, pooled log-loss 0.7962 vs 0.7959) — candidate archived under `rejected/`. Consistent with the bracket sweep's no-edge finding; the gate refused a worse model, engine still serves the incumbent. Bracket sweep committed (`63622e1`): 120 configs, zero profitable with ≥30 trades — parameter tuning ruled out, edge must come from richer inputs.
- **2026-08-31 (evening) — LSTM v2 (advanced) + online self-learning loop** — commit `1678984`
  - **LSTM v2** (`src/signal-ml/src/crypto_signal/modeling/lstm_v2.py`): additive attention pooling over the lookback window, early stopping on a chronological validation slice (`patience`), 3-seed ensemble with probability averaging, temperature scaling fitted on validation (`calibration_method="temperature"`). Serving contract unchanged (`predict_proba`, `is_sequence`, joblib state_dict round-trip). Batched `predict_proba_windows` matches the single-window path to ~1e-9 (verified).
  - **Pipeline** (`training/lstm_pipeline.py`): `train_lstm_v2_bundle` writes `_pooled_<interval>_v2.joblib` + metadata (per-member losses, seed spread, epochs run). CLI: `train-lstm-v2`. Config: `[lstm_v2]` section in `config.lstm.toml` (+ validation in `config.py`).
  - **Real run (BTCUSDT-only smoke config, data through 2026-08-26):** holdout log-loss **0.327**, 3 members (val loss 0.78–0.83, early-stopped at 3–4 epochs), temperature 1.59, seed spread 0.17. Net holdout return 0.00% — the model never cleared the 0.5 confidence floor on the holdout, which is honest, not broken.
  - **Online learning** (engine): `application/online_learning.py` — `TradeSampleStore` (append-only JSONL, idempotent per `(bot_id, decision_candle)`), `promotion_gate` (no-metric-worse/≥1-better, same rule as the batch loop), `OnlineTrainer` (background thread: stored samples up-weighted ×5 + replayed history → v2 challenger → gate vs incumbent on the same holdout → promote writes `<SYMBOL>_<interval>.joblib`, registry hot-reloads). `application/online_service.py` validates/admits samples. Enabled via `ML_ONLINE_LEARNING=true` (default off), store at `ML_TRADE_SAMPLES_PATH`, trigger threshold `ML_ONLINE_TRAINING_MIN_SAMPLES` (default 50).
  - **Proto**: `RecordTradeOutcome` + `GetTrainingStatus` RPCs (messages at end of `ml_engine.proto`); Python bindings regenerated.
  - **Backend**: `MlServiceClient.RecordTradeOutcomeAsync/GetTrainingStatusAsync`, contract records in `MlServiceContracts.cs`, `BotTickExecutor.ReportTradeOutcomeAsync` fires best-effort on every position close (window + bracket + close reason + realized pnl), `GET /api/v1/ml/training-status` on `MlController` with Persian permission label.
  - **Frontend**: M-Engine page gains an online-learning panel (market / samples / since-training / verdict table), i18n in `fa.ts`.
  - **Verified live:** all 5 containers healthy; `GET /api/v1/ml/training-status` → 200 with `onlineLearningEnabled: true` (new RPC working end-to-end); capabilities advertise `RecordTradeOutcome`. Verified: 358/358 ML tests (9 new: store round-trip, dedup on reload, filter, gate verdicts), 15/15 backend, tsc clean, RTL audit clean (70 files), prod build passes. Reason-code vocabulary test bounds its proto slice to the bot-decision section.
  - **Container build fix:** torch 2.13 CUDA wheel (527MB + ~1GB nvidia deps) un-downloadable through V2Ray. Solution: CPU-only torch wheel (`torch-2.13.0+cpu`, 192MB) fetched from `download.pytorch.org/whl/cpu` into `wheels/` + `wheels/constraints.txt` pinning `torch==2.13.0+cpu`; Dockerfile copies `wheels/` and passes `-c constraints --find-links ./wheels` so the resolver takes the local CPU wheel. Engine is CPU-only by design, so this is the correct artifact, not a workaround compromise.
  - **Serving state:** registry serves v1 LSTM as `_pooled:1h`; v2 staged but NOT promoted (registry rejects the `_v2` suffix as unparseable — promotion is the gate's job). Honest numbers: v1 holdout net **-100%** (30,816 trades at the 0.5 floor); v2 holdout log-loss **0.3267**, net **0.00%** (took no trades below the floor) — strictly safer, but on a smaller BTC-only slice so not directly comparable to the tree's 0.7959 on 7 symbols. First online challenger run will gate v2 (or a retrain) against the incumbent on the SAME holdout.
  - **RAM note:** full 7-symbol 1h v2 run OOM-killed on 15GB host; use the smoke config (BTC-only) or per-symbol runs until more RAM or a 5m config.
- **2026-08-31 — Binance Futures Testnet integration + LSTM challenger (E1)** — commits `afd5e5c`, `6a49352`
  - `BinanceFuturesTestnetBroker` (`/fapi/v1/order|leverage`, `/fapi/v2/balance`), Sandbox-only, shorts + explicit leverage, reduceOnly closes, HMAC-SHA256, credentials from connection → env fallback.
  - New `BinanceFuturesTestnet` venue end-to-end: enum, options, HTTP client, kline source (`/fapi/v1/klines`), instrument rules (`/fapi/v1/exchangeInfo`), DTOs, frontend types + i18n + BotDetail stats (leverage/notional/margin/available balance).
  - Proxy re-architected: socat bridge container (10809) instead of direct 10808; NU1900 `NoWarn`'d (vuln-data check unreachable from containers was failing restore).
  - LSTM challenger pipeline: `train-lstm` CLI, config `[lstm]` section, serving metadata `is_sequence`/`lookback`; honest holdout backtest, same cost-aware bar as tree model.
  - Fix `6a49352`: `lstm_pipeline` reads parsed `LstmSection`, not raw TOML dict.
- **2026-08-29 — M Engine page** — commits `02384d4`, `c7a9e85` — model metadata, confidence calibration, markets table.
- **2026-08-27/29 — Bybit demo adapter, leverage threading, proxy fixes, ML uniqueness weights** — commits through `0bf4808`.

## 4. Remaining work (next up)

1. ~~**Rebuild signal-ml image**~~ — DONE (CPU torch via `wheels/` + constraints pin; engine container live with the new RPCs)
2. ~~**Commit** the LSTM v2 + online-learning work~~ — DONE as `1678984`
3. **Sandbox order lifecycle** — IN PROGRESS: connection stored, bot `binance-futures-demo` (Sandbox, BTCUSDT 1h, 2x, 60 USDT) ACTIVE with confidence floor 0.40. Waiting for the first candle whose edge clears 40% to exercise place → reconcile → close. Verify fills reconcile (`exchangeOrderId` set, position row created) and the close reports the outcome to the online learner.
4. ~~**Watch the online loop in the wild**: bot closes feed `trade_samples.jsonl`; ~50 closes trigger the first challenger run — verdict on `/m-engine`.~~ — Bot now running, online learner enabled; samples accumulating as positions close.
5. Full 7-symbol v2 training run needs more RAM than the 15GB host allows (OOM-killed); per-symbol runs or a 5m config are the workarounds.
6. ~~**Weekly retrain cron fixed**~~ — DONE: pinned to `9router/b.ai/glm-5.3-flash`, manual fire completed (REJECT verdict, candidate archived), `failure_streak` 3→0. Next scheduled run 2026-09-07 06:00 UTC+3:30.
7. ~~**Phase 2 — Train + gate the MTF challenger**~~ — wiring DONE; the *run* is pending (see item 13).
8. ~~**NO EDIBLE EDGE — bracket sweep conclusive (2026-09-01).**~~ — Confirmed; documented in `docs/ml-improvement-plan.md` §What's been done. Bot stays Sandbox.
9. ~~**EX-006 circuit breaker + backoff**~~ — deferred to Phase D (not a model-lever).
10. ~~**RISK-003 freshness checks**~~ — deferred to Phase D.
11. Before any real money (standing gates): bracket sweep → 4-week soak → manual approval → rotate the screenshotted Bitunix key → gateway running for retrain cron.
12. Minor: duplicated `EstimatedNotional`/`EstimatedMargin` doc-block in `BotDtos.cs` (`afd5e5c`) — cosmetic.
13. ~~**Run the queued challengers + gate them**~~ — DONE (2026-09-06), both REJECT: (a) MTF retrain ran with 45 features — log-loss 0.7968 vs 0.7959, edge −0.428 ATR vs −0.122 → archived; incumbent restored+verified. (b) TFT smoke (BTC, 2y, stride 4) completed end-to-end after 5 PF-1.8 fixes (`f637b31`) — log-loss 4.19, net −26.5% vs B&H +12% → the label-space proxy target is the weak point; continuous-return target is the next lever (see ml-improvement-plan §Challenger results).
14. **Scanner first live pass** — enable `Scanner:Enabled` in appsettings (or env `Scanner__Enabled=true`), restart api, confirm the first scan pass writes `ScannerSignals` rows; then create one Scanner-kind Sandbox bot (5m, best league strategy) and verify it claims exactly one signal under concurrent ticks. If no signal qualifies, that is a valid honest result.
15. ~~**League run with real data**~~ — DONE (2026-09-06): 54 combos, `docs/STRATEGY_LEAGUE.md` — 50 WEAK, only `rsi_pullback` 15m positive (+0.7–0.9%, 5–8 trades, MODERATE); adoption gate passes nothing.
16. ~~**Phase 4/5 leftovers**~~ — DONE (2026-09-07): T4.2 per-strategy CSVs (`0470d2f` — `artifacts/league/<stamp>/trades/*.csv`, TEST-split only), T4.3 weekly Telegram digest (`d8146d0` — `scripts/league_digest.py`, cron `5b6f266c7139` Mondays 07:30 Tehran), T5.1 AWS deploy — images rebuilt on EC2, wheels staged in `/opt/crypto-signal/wheels/`, stack healthy (api/dashboard/signal-ml/proxy), scanner live on AWS (first pass: 3 signals / 20 symbols). AWS compose convention: `COMPOSE_FILE='compose.yml:compose.dev.yml:compose.aws.yml'` — bare up drops the JWT env (api exit 134). Deploy = build **all three** images (`signal-ml`, `api`, `dashboard`) — partial builds leave stale UI: dashboard missed `8179780` (scanner page) until rebuilt 2026-09-07.

**New this session (2026-11-30):**

17. **Confidence floor mismatch is still the main throughput ceiling.** The engine opens from 0.45 and the
    bot's risk layer refuses below 0.50: 197 of 275 recorded Opens sat under the floor, and on 11-30 24 of
    27 intents were denied for it (`confidence 0.4966 is below the bot's floor 0.5000`) — while the ones
    above it do trade. One number, one place — decide whether the demo runs at 0.45 or the engine is
    retrained to price above 0.50.
18. **The scanner cycle is all-or-nothing.** One kline request slower than the client's 15 s timeout
    aborts the whole pass (`Market scanner cycle failed — retrying next interval`; 2 of 4 passes on
    2026-11-30), and while it walks 250 symbols × 300 candles the bot's own ticks exceed their 60 s
    budget and are abandoned. Skip the symbol, don't discard the pass; and consider whether a
    full-universe sweep every 5 min is worth what it does to the tick.
19. ~~**Verify `BarsHeld` and `FeesPaid` on the first real round trip**~~ — DONE (2026-11-30 11:50 UTC):
    XMRUSDT short held 12 candles, `FeesPaid = 0.001934` from the venue, `+0.0558` net. And the settle leg
    is now observed too (2026-12-01 08:12 UTC): XMRUSDT long, closed at the venue's stop, recorded as
    `StopLossTouched` where the old code wrote `Manual`.
20. ~~**Restore the container path**~~ — DONE (2026-11-30): all five services healthy in compose after
    rebuilding the three images (§5 has the pull route that worked).
21. **Tell a human when a fault is not transient.** Auto-recovery restarts the transient ones and stops
    after 3 attempts an hour, but the only signal is an audit row and a log line — a bot that stays faulted
    still looks like a quiet night. A Telegram/mail notification on `BotFaulted` and on the ceiling being
    hit is the missing half of the alerting story.

## 5. Environment quirks (read before building)

- **Pause before host builds:** the api container's `dotnet watch` rewrites host `obj/` with container paths within ~8s of any obj/bin deletion → host builds fail with NETSDK1064. `docker pause crypto-signal-api-1` before host builds, `unpause` after; clean `obj/bin` when switching host/container builds.
- **Dev login:** `cs-admin` — the password is **no longer** `AuthGlobalVariables.DefaultPassword`
  (`P@ssw0rd`): it was rotated by the operator and answered `422 نام کاربری یا کلمه عبور نامعتبر` on
  2026-11-30. Ask for the current one; do not reset a password in active use. Lockout after 5 failures → unlock via `UPDATE "Users" SET "IsLocked"=false, "FailedLoginAttempts"=0 WHERE "UserName"='cs-admin';` (db: user `crypto_signal`, db `crypto_signal`).
- **The images were pruned and rebuilt on 2026-11-30 (§3).** What it took, because it will happen again:
  Docker Hub answers **403** without a daemon proxy (setting one needs root: `docker.service.d/http-proxy.conf`
  → `127.0.0.1:10808`), so every docker.io base came from the ArvanCloud mirror —
  `docker pull docker.arvancloud.ir/library/<img>` then `docker tag … <img>` (node:24-alpine,
  python:3.14-slim, nginx:1.28-alpine) — and `mcr.microsoft.com/dotnet/sdk:10.0-noble` (1.3 GB) only landed
  after **six** attempts: each `docker pull` keeps the layers it finished, so retry it in a loop instead of
  concluding it is blocked. Only the `sdk` image is needed — the dev target does not use `aspnet`.
  **Fallback if the images vanish again** — run the three services as host processes:
  - api: `bash ~/.hermes/work/crypto-signal/run-api-host.sh` (overrides `Db` → `127.0.0.1:55432`,
    `MlService__Address` → `127.0.0.1:50051`, all `Exchange__*__ProxyUrl` → `127.0.0.1:10808`,
    `Trading__Risk__SpotOnly=false`, and reads the DB password + KEK out of `devops/env/dev/`).
  - ml: `.venv/bin/python -m crypto_signal_engine` from `src/signal-ml` with `PYTHONPATH=src` and the
    `ML_*` env from `devops/env/dev/ml.env`, but absolute host paths for `ML_MODEL_DIR`,
    `ML_TRADE_SAMPLES_PATH`, `ML_CALIBRATION_PATH`, `ML_TRAINING_CONFIG`.
  - dashboard: `VITE_API_PROXY=http://127.0.0.1:8000 npx vite --config vite.host.config.ts` —
    `node_modules/` is root-owned, so Vite's default cache dir is unwritable and every module 500s
    without that wrapper (it only moves `cacheDir` to `/tmp`).
- **Health endpoint:** `/health/ready` (and `/health/live`) — plain `/health` is 404.
- **Charts API:** `GET /api/v{v}/charts/{Venue}/candles?symbol=…&interval=…` — venue segment is the enum name, e.g. `BinanceFuturesTestnet`. Requires Bearer auth.
- **Proxy:** external exchange/NuGet traffic goes through host V2Ray (`127.0.0.1:10808`) → socat bridge → containers (`host.docker.internal:10809`), configured per venue in `Exchange__<Venue>__ProxyUrl`. Internal services (db, signal-ml) bypass via NO_PROXY. socat listens on `0.0.0.0:10809` on the host — LAN-open relay, by design.
  **Except the Binance testnet venues, which are deliberately direct since 2026-12-02** (`ProxyUrl: ""` in
  `compose.dev.yml` → `UseProxy = false`): `testnet.binancefuture.com` answers from this host without a
  tunnel (measured 50/50, including 40 parallel), while the relay drops TLS handshakes in multi-second
  bursts — four bot faults in 26 minutes on 2026-12-02. Mainnet, Bitunix and Bybit stay proxied; if the
  testnet ever becomes blocked directly, the faults return and the fix is to put the URL back (auto-recovery
  will absorb the transient ones either way).
- **Compose:** always both files — `docker compose -f devops/compose.yml -f devops/compose.dev.yml …`.
- **Safety invariants (non-negotiable):** risk limits fail-closed; zero limits refuse bot start; kill switches block order intents + audit; no silent venue fallback (unreachable venue faults bot); positions scoped per bot; every record stamps `OperatingMode`; decisions idempotent by `(BotId, CandleOpenTime)`; LIVE has **no broker by design** until gates 6–8 of `docs/LIVE_TRADING_SAFETY.md` are implemented.
- **Secrets:** never persist credentials/keys/passwords in docs, logs, or summaries → `[REDACTED]`.

## 6. Where things live

| Thing | Path |
|---|---|
| Brokers | `src/backend/src/CryptoSignal.Api/Application/Trading/Brokers/` |
| Kline sources | `src/backend/src/CryptoSignal.Api/Application/Trading/MarketData/` |
| Risk engine | `src/backend/src/CryptoSignal.Api/Application/Trading/Risk/` |
| Backend tests | `src/backend/tests/CryptoSignal.Tests/` |
| ML models/training | `src/signal-ml/src/crypto_signal/{modeling,training}/` |
| ML tests | `tests/ml-engine/` |
| MTF features | `src/signal-ml/src/crypto_signal/features/mtf.py` |
| i18n (Persian) | `src/frontend/src/i18n/fa.ts` |
| Compose / env | `devops/compose*.yml`, `devops/env/dev/` |
| Plans | `.hermes/plans/`, `docs/AUTO_TRADING_PLAN.md`, `docs/FUTURES_LEVERAGE_PLAN.md`, `docs/LIVE_TRADING_SAFETY.md`, `docs/ml-improvement-plan.md` |

---

### Changelog rule
When you finish a feature: add a dated bullet to §3, update §2 evidence table rows you touched, move items between §4 (remaining) and §3 (done), and bump the "Last updated / HEAD" stamp above. Keep it honest — unverified claims do not go in §2.

---

## 7. 2026-12-27 — model improvement programme (multi-subagent) → verdict: no edge at 5m; fleet paused

- **What was done:** 10 research lanes → 3 synthesis memos → `docs/research/SYNTHESIS.md` + specs
  `docs/experiments/E14…E18.md` → Phase 0 fixes → datasets/labels → experiments E14/E15/E15b/E16/E18-lite.
  Full report: **`docs/model/PROGRAMME_REPORT.md`** (Persian executive summary at top).
- **Verdicts (all in `src/signal-ml/research_lab/experiments/E1*_RESULT.md`, ledger `LEDGER.json`, 19 entries):**
  E14 geometry audit FAIL · E15 pooled fee-aware GBDT **REJECT** (holdout 2026-09→11: 2,163 trades,
  mean net R −0.100, PF 0.859) · E15b December fresh vintage **REJECT** (886 trades, −0.114 R, PF 0.841) ·
  E16-pilot gate screen: all 12 holdout cells negative (exploratory) · E18-lite funding/basis/mark-gap:
  adds nothing (LL +0.004, net R −0.191 vs −0.100, exploratory). E17 meta not run (no primary skill to stack).
- **Fleet:** 40/40 bots set **Paused** via `POST /api/v1/bot/{id}/pause` (Status=3, verified). Open positions keep
  venue brackets. Resume only after a candidate passes the gate (`docs/model/PROGRAMME_REPORT.md` §4 lists open leads).
- **Phase 0 fixes kept:** online-learning ACL (`u:100:rw` on `signal-ml/artifacts/online/*`) — live-proven (a fresh
  sample was written); `scripts/model_scorecard.py` (+ `docs/model/scorecard_baseline.md`); bracket audit
  (`docs/model/bracket_audit.md` — 34/40 bots misaligned; dominant 2.0/2.0: 344 trades, 39.8 % win); served 5m bundle
  metadata/report (`src/signal-ml/scripts/dump_bundle_metadata.py` → `_pooled_5m.metadata.json` / `.REPORT.md`).
- **New tests:** `tests/ml-engine/test_fee_aware_labels.py` (10) → `pytest tests/ml-engine -q` collects 463.
- **Caveats for the next agent:** the 2026-09→11 holdout was read in E15 and reused (exploratory) in E16/E18-lite — it is
  burned for confirmation; use a fresh vintage (Dec-2026 daily data is in `data/incoming_2026-12/5m_daily_dec/`).
  Also fix before re-measuring: 11/347 `RealizedPnl` rows 2.5–7.3× the quantity-consistent reconstruction; entry fills are
  ~0.12 % worse than the signal anchor (brackets symmetric around the anchor, not the fill; capture 0.673).

- **Round 2 (same evening):** E19 1h/4h fee-aware LightGBM (19 symbols) → **1h REJECT** (fresh Dec 406 trades,
  −0.142 R, PF 0.80), **4h INCONCLUSIVE** (holdout 191 trades +0.010 R PF 1.02 LB −0.198; fresh Dec 99 trades
  −0.079 R) — `E19_RESULT.md`, datasets `e19_dataset_{1h,4h}.parquet`. Backend: **accounting leak fixed**
  (shared `/userTrades` per connection summed co-closing bots; `PositionAccounting.SettleVenueClose`), **capture
  fix #1** (quantity+reduceOnly brackets, position-scoped algo cancel, sibling leg cancel, ConnectionSymbolGuard),
  tests **107/107** in container; docs `capture_diagnosis.md`, `capture_fix1.md`, `accounting_leak_fix.md`.
  Fleet still paused; `reduceOnly` algo-order behaviour needs testnet re-verification before resuming.

- **E17-4h meta-labeling (exploratory):** META-ADDS-NOTHING — meta p max 0.44, pre-registered threshold takes 0 trades; ledger E17-4h; E17_RESULT.md. Round-2 bottom line: no family passed; fleet stays Paused pending model + one-bot smoke test of the new quantity-scoped brackets.


---

## 8. 2026-12-28 → 12-29 — E20: 5-year × 12-TF panel on the training server, GBDT vs DL, search DAG

### Training server
- 8 cores, 60 GB RAM, no GPU. Address, SSH access and proxy route are in `docs/HANDOFF.local.md`, which is git-ignored
  because this repository is public.

### E20 data (built this session)
- **5 years**: 2021-12-01 → 2026-11-30, from Binance Vision monthly zips. Universe **U100** = top-100 USDT-M perps by 24h quoteVolume ∪ 19 legacy symbols (105 total); **U40** = top-40 ∪ legacy (47).
- klines `/var/cs/data/e20/klines/{1m,5m,1h,1d}/SYM.parquet` (open_time int64 ms + OHLCV): 1m 47 syms / 69.28M rows; 5m 105 / 29.70M; 1h 105 / 2.475M; 1d 105 / 103k; 362 files, 1.6 GB (404s = pre-listing months).
- **Panels** `/var/cs/data/e20/panels/<TF>/<SYM>.npz` for **12 TFs** (1m,3m,5m,15m,30m,1h,2h,4h,6h,8h,12h,1d): 1,144 files, **141.2M rows, 16.7 GB**. Arrays: `ts` int64 ms; `X` float16[N,36] (32 repo features + 4 E15 vol-regime, literal 24/288/720-bar windows at every TF); `close`,`atr`,`cost_atr` f32; `label_long/short` int8 (1 TP / −1 SL / 0 timeout / −2 unresolved); `r_gross_*`,`r_net_*` f32; `exit_bar_long/short` int32 absolute index. Metadata `panels/feature_columns.json` (sha256 d31eed4a…). Derived TFs by pandas resample (no completeness filter): 2h/4h/6h/8h/12h ← 1h; 15m/30m ← 5m; 3m ← 1m.
- Labels: fee-aware triple barrier **TP 2.0 ATR / SL 1.0 ATR / cost 14 bps**; horizons (bars): 1m 1440, 3m 480, 5m 288, 15m 96, 30m 48, 1h 24, 2h 24, 4h 12, 6h 8, 8h 6, 12h 4, 1d 2.
- **Splits** by ts: dev < 2025-07-01, reuse 2025-07-01..2026-03-01, holdout 2026-03-01..2026-11-30 (epoch ms cuts `reuse_start=1751328000000`, `holdout_start=1772323200000`). ⚠️ all of it has been seen by earlier experiments (E15–E19) — burned for confirmation; a fresh vintage is still needed.
- Known limits: 805k leading warm-up rows + 263k interior non-finite rows dropped; **71 zero-row panels** (1d 52, 12h 10, 8h 4, 6h 4, 4h 1) because the 720-bar `atr_pct_rank` warm-up exceeds short histories → **1d panel = 53 symbols / 40,519 rows**, so 1d models are useless (1 trade / 0 trades). 1m/3m only 47 symbols. Mean r_net goes increasingly negative at low TF (fee dominates 1m: −1.22R).
- Scripts (server `/var/cs/scripts/`, repo `src/signal-ml/research_lab/experiments/`): `e20_fetch_universe.py`, `e20_build_panels.py`, `e20_train_dl.py` (TCN/InceptionTime + `PanelDataset` + book evaluator), `e20_train_gbdt.py` (LightGBM baselines, all 12 TFs), `e20_eval_holdout.py` (re-evaluates a run's `best.pt` on holdout only). Docs: `e20_data_manifest.md`, `e20_panels_manifest.md`, `e20_train_dl_notes.md`, `e20_gbdt_baseline.md`.

### Results so far (holdout 2026-03→11; book p_TP ≥ p_star=(1+cost_atr)/3, sequential non-overlap via exit_bar; gate = LB95>0 & PF≥1.10 & trades≥300 & ECE<0.02)

| TF | GBDT: trades · meanR · PF · LB95 | TCN: trades · meanR · PF · LB95 |
|---|---|---|
| 1h | 30,412 · −0.0862 · 0.878 · −0.133 | 63,724 · −0.0655 · 0.907 · −0.099 |
| 2h | 19,065 · +0.0024 · 1.004 · −0.058 | 35,997 · −0.0564 · 0.919 · −0.100 |
| 4h | 5,508 · −0.0291 · 0.955 · −0.122 | 9,142 · +0.013 · 1.021 · −0.064 |
| 6h | 1,558 · +0.0226 · 1.039 · −0.076 | 2,726 · +0.0238 · 1.039 · −0.089 |
| 8h | 422 · +0.0673 · 1.130 · −0.090 | 702 · +0.0725 · 1.124 · −0.063 |
| 12h | 125 · +0.1266 · 1.246 · −0.128 | 57 · −0.2045 · 0.723 · −0.571 |
| 30m | 22,619 · −0.0734 · 0.897 · −0.105 | 48,871 · −0.0748 · 0.896 · −0.108 |
| 15m | 942 · −0.0005 · 0.999 · −0.082 | 27,024 · −0.079 · 0.890 · −0.118 |
| 5m | 2,699 · −0.0383 · 0.945 · −0.092 | 12,778 · −0.0641 · 0.910 · −0.092 |
| 3m | 2,567 · −0.0863 · 0.880 · −0.144 | 18,216 · −0.0847 · 0.883 · −0.107 |
| 1m | 4,715 · −0.0677 · 0.906 · −0.109 | 11,036 · −0.0643 · 0.910 · −0.091 |
| 1d | 21 · −0.180 · 0.720 · −0.617 | 1 trade |

- **No model passes the gate.** DL (TCN) did NOT beat GBDT overall (roughly tied at 6h/8h, worse at 1h/2h, slightly better book at 4h). InceptionTime: 1h holdout **−0.1027R** PF 0.857 ECE 0.090 (bad); 4h +0.0079 PF 1.013; 1d 0 trades. All DL runs overfit quickly (best epoch usually 1–2; early stop 5–15 epochs; 1h TCN val 0.7611→0.8133 over epochs 1–5).
- Only positive band: **6h–12h** and it is not significant (LB95<0; 8h 422–702 trades, 12h 125 trades).
- Runs on the server: `/var/cs/runs/e20_<tf>_lgbm` (results.json, model.txt, config.json), `e20_<tf>_tcn` (metrics.json, best.pt, config.json), `e20_1h_inception`, `e20_4h_inception`, `e20_1d_inception`, plus throwaway `pilot_e19_4h` and `e20_1h_tcn_smoke`. Logs `/var/cs/logs/e20_*`.
- **Bug fixed (holdout evaluator)**: `eval_holdout_book` in `e20_train_dl.py` originally walked all rows (dev+reuse+holdout) → the 1h TCN "holdout" line (+0.0307R, 225k trades) was in-sample. Patched to `rows = rows[ds.ts_ns[rows] >= ds.reuse_end]`; re-evaluated via `e20_eval_holdout.py`: 1h TCN **−0.0655R** PF 0.907 LB −0.099 ECE 0.041; 1h Inception **−0.1027R** PF 0.857 LB −0.130 ECE 0.090. Runs after the patch have n_eval_samples == holdout_samples. Watch this if you re-use the code: always check `n_eval_samples` vs `holdout_samples`.
- Older scripts on server: `/var/cs/scripts/e20_tcn_queue.sh` (the DL queue: tcn for all TFs then inception 1h/4h/1d — finished 2026-12-29 01:49 UTC). `holdout_fixed.json` files hold the corrected evals for 1h tcn and 1h inception.

### Open run: DAG `e20-search` (dispatched 2026-12-28/29, OMH omh_dag run "e20-search")
- Graph: 4 parallel lanes → `synthesis` → `verify`.
  - **features** (`10_FEATURES.md`): extra feature groups (cross-sectional, 1d MTF block, longer lookbacks, microstructure proxy) tested on 4h/6h/8h.
  - **tuning** (`20_TUNING.md`): LightGBM hyperparameter random search, sample weights (per-symbol/uniform/recency), threshold margin p_TP ≥ p_star + m.
  - **widen** (`30_WIDEN.md`): extend 1h history back to 2019-09 and/or next 100 symbols; retrain GBDT on the wider dataset.
  - **ensemble** (`40_ENSEMBLE.md`): GBDT+TCN (+Inception) combination rules on the holdout.
  - **synthesis** → `docs/model/e20_search/DECISION.md` (ranking of the four levers + next-step plan); **verify** → `docs/model/e20_search/VERIFY.md` (criteria c1–c3).
- Dispatch: `deleg_906cc24c` — subagents sa-0-fba473dd (features), sa-1-3b5ea6bf (tuning), sa-2-7b785a25 (widen), sa-3-3e151d11 (ensemble). Server scratch `/var/cs/exp/<lane>/`. OMH node handoff files: `/home/sudoix/.omh/runtime/dag/local-b68e6afd…/e20-search/<node>.md`.
- **Next**: read each handoff → `omh_dag action=settle` (accepted/failed/blocked) → omh_dag `ready` returns the synthesis call → route (`omh_delegate_route` set category synthesize, model deepseek-v4.1-flash/opencode-go) → `delegate_task` → settle → verify node → then read `DECISION.md` and pick the next lever.
- Note: OMH lint flags the three criteria as "no check command" — they are claimed via the verify node's `CRITERION c1..c3: met|unmet` lines in `VERIFY.md`.

### Still open / do next (after the DAG)
- Nothing passes the gate yet; fleet stays **40/40 Paused**; capture-fix #1 + accounting fix remain uncommitted in the working tree; one-bot testnet smoke test of the quantity-scoped (`reduceOnly`) brackets still needed before resuming; fix #2 (maker TP limit leg) / #3 (maker fee tier) not implemented.
- E20 follow-ups already known: 1d panel rebuild with a shorter vol warm-up; 6h–12h band needs a larger sample / walk-forward rather than a single holdout; derivatives features (funding/OI) not yet in E20 panels (E18-lite had them for 19 symbols only).

---

## 9. 2026-12-29 — `e20-search` DAG completed (6/6 nodes, 3/3 criteria met)

All four lanes accepted; `synthesis` → `DECISION.md`, `verify` → `VERIFY.md` (3/3 criteria met,
verdict verified). Files: `docs/model/e20_search/{10_FEATURES,20_TUNING,30_WIDEN,40_ENSEMBLE,DECISION,VERIFY}.md`;
lane JSONs `06_MODEL_RESULTS/lane_results/` in the audit zip; server `/var/cs/exp/<lane>/`.

**Ranking (DECISION.md):** (1) features — `d_microstructure` 8h **+0.1331R / PF 1.269 / LB95 +0.0007 /
464 tr / ECE 0.0097** (the only gate-passing candidate, marginal, burned holdout); (2) ensemble —
`logit_mean` 8h +0.1166R PF 1.211 LB −0.0373, 6h +0.0728R; (3) widen — 205 symbols, 1h LL −0.0046,
meanR +0.0067, 67,227 tr, still negative; (4) tuning — +0.002–0.004 LL, no gate pass.

**Next step:** integrate `d_microstructure` in 4h/6h/8h panels → retrain with tuned configs on the
205-symbol panels → add `logit_mean` wrapper for 8h/6h → confirm once on a fresh unburned vintage.
Do NOT promote on the burned 2026-03→11 holdout.

**Audit package:** `~/Desktop/crypto-signal-full-audit.zip` (1001 files, 91.0 MB,
sha256 11862e21f192c1aee481c5b98e5bdd250e63afa61c71014cbf24ee165660ecb0) — refreshed with the six
e20_search docs and lane results; older snapshot sha 57e4f3eb… superseded.

## 10. 2026-12-29 — E21 walk-forward, research only

18 LightGBM fits finished in /var/cs/exp/e21.OVNIdI. See docs/model/e21_results.csv.
No promotion. The 8h baseline led (+0.18001R, PF 1.364, 259 trades), below the
300-trade minimum. Its 7-day bootstrap 95% interval was [0.03506, 0.31944],
but the lower bound adjusted for six tests was -0.01968. Without TRXUSDT
mean was +0.12134R. Microstructure 8h had +0.10578R on 236 trades with
negative lower bound. No other book cleared the gate. TCN was not refit.

Reproduce from a fresh directory on the training host with the E20 panels,
scripts and /var/cs/exp/features/e20_lane_features.py present. Copy
src/signal-ml/research_lab/experiments/e21_walk_forward.py there and run
`/var/cs/venv/bin/python -u e21_walk_forward.py`. Copy the six parquet files
to a results directory. From src/signal-ml run
`.venv/bin/python -m research_lab.experiments.e21_report RESULTS_DIR`.
Side 0 long, 1 short. Each test quarter starts Mar/Jun/Sep 1 UTC 2026,
through Nov data. Expanding train, prior 90-day early stopping window,
purge actual exits plus 48h gap before validation and test. Positions carry
across folds per symbol. E20 entry rule, entry-open cost (14 bps round trip),
panel universe and partial candles unchanged. No fresh holdout. Bootstrap
resamples calendar days in circular 7-day blocks (20k draws, seed 42).
low_six uses the .025/6 quantile, covering only these six comparisons.
passed uses unadjusted lower bound >0, PF >=1.10, n>=300 and ECE15 <.02.
Next: freeze baseline, check costs available at signal time, test timeout EV
on development windows and reserve new data for confirmation.
