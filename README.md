<div align="center">

# 📡 Crypto Signal

**A platform for running a fleet of algorithmic trading bots on crypto futures:
research, daily portfolio, risk control, execution and live monitoring in one stack.**

![.NET 10](https://img.shields.io/badge/.NET-10-512BD4?logo=dotnet&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white)
![PostgreSQL 18](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![gRPC](https://img.shields.io/badge/gRPC-Protobuf-244C5A)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Mode: paper and testnet](https://img.shields.io/badge/mode-paper%20%2B%20testnet-F0B90B)
![License: MIT](https://img.shields.io/badge/license-MIT-2EA44F)

[How it works](#-how-it-works) ·
[Infrastructure](#-infrastructure) ·
[Safety](#-safety) ·
[Quick start](#-quick-start) ·
[Research](#-what-the-research-says) ·
[Docs](#-documentation)

<img src="docs/assets/live-chart.jpg" alt="Live bot chart: candles with EMA, volume and RSI panes" width="880">

<sub>The live chart of a bot: indicators, drawing tools, and the entry, stop and target of an open position. The dashboard is in Persian (RTL).</sub>

</div>

> [!WARNING]
> This is research software. It trades on **paper** and on **exchange demo accounts** only, and orders with real money are
> refused in code. Nothing here is financial advice or a promise of profit. Read the [disclaimer](DISCLAIMER.md).

## ✨ What it does

| | |
|---|---|
| 🤖 **Bot fleet** | Every bot has its own symbol, limits, status and history. The reference setup is forty bots holding one portfolio. |
| 🧭 **Daily portfolio** | A worker ranks the most traded coins once a day and writes the book that the bots follow. |
| 🧠 **ML engine** | Leakage-aware training, calibrated probabilities and versioned models, served over gRPC. |
| 🛡️ **Risk engine** | Every order passes one gate first: exposure, loss, leverage, data freshness, kill switches. |
| 📊 **Live dashboard** | Positions, profit and loss, equity, and a live chart for each bot with eight indicators and six drawing tools. |
| 🔗 **Fundamental and on-chain data** | Protocol fees, stablecoin supply and active addresses, recorded daily with their sources. |

## 🧭 How it works

The platform runs on two rhythms: **once a day** it decides what to hold, and **on every candle** each bot checks its own
position.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "lineColor": "#718096", "textColor": "#718096", "titleColor": "#718096", "edgeLabelBackground": "#334155"}}}%%
flowchart LR
    close("🌙 <b>00:00 UTC</b><br/>the daily candle<br/>closes")
    write("🧭 <b>00:12 UTC</b><br/>the worker writes<br/>the new book")
    move("🔁 <b>next bot ticks</b><br/>old coins closed,<br/>new coins opened")
    hold("👀 <b>every candle</b><br/>each bot checks<br/>its position")

    close ==> write ==> move ==> hold
    hold -. "next day" .-> close

    classDef data fill:#0f766e,stroke:#2dd4bf,stroke-width:1.5px,color:#ffffff
    classDef brain fill:#6d28d9,stroke:#a78bfa,stroke-width:1.5px,color:#ffffff
    classDef book fill:#b45309,stroke:#fbbf24,stroke-width:1.5px,color:#ffffff
    classDef core fill:#1d4ed8,stroke:#60a5fa,stroke-width:1.5px,color:#ffffff
    classDef gate fill:#be123c,stroke:#fb7185,stroke-width:2.5px,color:#ffffff
    classDef venue fill:#15803d,stroke:#4ade80,stroke-width:1.5px,color:#ffffff
    classDef store fill:#334155,stroke:#94a3b8,stroke-width:1.5px,color:#ffffff

    class close store
    class write brain
    class move core
    class hold venue
    linkStyle default stroke:#718096,stroke-width:2px,color:#ffffff
```

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "lineColor": "#718096", "textColor": "#718096", "titleColor": "#718096", "edgeLabelBackground": "#334155"}}}%%
flowchart TB
    subgraph sources["Public data"]
        direction LR
        market("📈 <b>Binance Futures</b><br/>price, volume, funding")
        fund("🏦 <b>DefiLlama</b><br/>fees, stablecoins")
        chain("⛓️ <b>Coin Metrics</b><br/>on-chain activity")
    end

    worker("🧭 <b>Portfolio worker</b><br/>once a day, after 00:00 UTC")
    book[("📒 <b>Daily book</b><br/>coin, side, weight")]
    bots("🤖 <b>Bot fleet</b><br/>one coin per bot")
    risk{"🛡️ <b>Risk<br/>engine</b>"}
    venue("🏛️ <b>Exchange testnet</b><br/>or paper broker")
    db[("🗄️ <b>PostgreSQL</b><br/>positions, orders, audit")]
    ui("📊 <b>Dashboard</b><br/>live positions and charts")

    market ==> worker
    fund -. "recorded only" .-> worker
    chain -. "recorded only" .-> worker
    worker ==> book ==> bots ==> risk
    risk == "allowed" ==> venue
    risk -- "every verdict" --> db
    venue -- "fills" --> db
    db --> ui

    classDef data fill:#0f766e,stroke:#2dd4bf,stroke-width:1.5px,color:#ffffff
    classDef brain fill:#6d28d9,stroke:#a78bfa,stroke-width:1.5px,color:#ffffff
    classDef book fill:#b45309,stroke:#fbbf24,stroke-width:1.5px,color:#ffffff
    classDef core fill:#1d4ed8,stroke:#60a5fa,stroke-width:1.5px,color:#ffffff
    classDef gate fill:#be123c,stroke:#fb7185,stroke-width:2.5px,color:#ffffff
    classDef venue fill:#15803d,stroke:#4ade80,stroke-width:1.5px,color:#ffffff
    classDef store fill:#334155,stroke:#94a3b8,stroke-width:1.5px,color:#ffffff

    class market,fund,chain data
    class worker brain
    class book book
    class bots,ui core
    class risk gate
    class venue venue
    class db store
    style sources fill:transparent,stroke:#2dd4bf,stroke-width:1.5px,stroke-dasharray:6 4
    linkStyle default stroke:#718096,stroke-width:2px,color:#ffffff
```

**1. Decide the book (daily).** The [portfolio worker](src/signal-ml/src/crypto_signal/portfolio/worker.py) reads daily
bars and blends two rules: *momentum* (long the strongest coins, short the weakest) and *trend* (long coins that are
breaking out). It sends no order; it only writes a file.

**2. Follow the book (every candle).** Each bot takes one coin and keeps it for as long as the book wants it. It closes
the position when the coin leaves the book, changes side, or its size drifts too far from the target.

**3. Pass the gate.** An open or a close becomes an *order intent*, and the
[risk engine](src/backend/src/CryptoSignal.Api/Application/Trading/Risk/RiskEngine.cs) allows or refuses it. Refusals are
stored with their reasons.

**4. Execute and protect.** The broker for that mode and venue places the order. On venues that support it, the stop and
target rest at the exchange, so they still work if this platform is down.

**5. Watch.** Fills, positions and equity are stored in PostgreSQL and shown live on the dashboard.

<details>
<summary><b>One bot tick, step by step</b></summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "lineColor": "#718096", "textColor": "#718096", "titleColor": "#718096", "edgeLabelBackground": "#334155", "actorBkg": "#1d4ed8", "actorBorder": "#60a5fa", "actorTextColor": "#ffffff", "actorLineColor": "#718096", "signalColor": "#718096", "signalTextColor": "#718096", "labelBoxBkgColor": "#b45309", "labelBoxBorderColor": "#fbbf24", "labelTextColor": "#ffffff", "loopTextColor": "#718096", "sequenceNumberColor": "#ffffff"}}}%%
sequenceDiagram
    autonumber
    participant S as ⏱️ Scheduler
    participant B as 🤖 Bot
    participant P as 📒 Daily book
    participant R as 🛡️ Risk engine
    participant X as 🏛️ Exchange
    participant D as 🗄️ PostgreSQL

    S->>B: a candle closed
    B->>X: read candles and position state
    B->>P: does the book still want my coin?
    alt nothing to change
        B->>D: record the tick as Hold
    else open or close
        B->>R: order intent
        R->>D: store the verdict and its checks
        alt allowed
            rect rgba(34, 197, 94, 0.14)
                B->>X: place the order
                X-->>B: fill
                B->>D: store order, fill and position
            end
        else refused
            rect rgba(244, 63, 94, 0.14)
                B->>D: record the refusal
            end
        end
    end
```

</details>

<details>
<summary><b>The other bot type: scanner bots</b></summary>

A scanner bot does not follow the daily book. A market scanner sends many symbols to the ML engine, which returns a
direction, a bracket and a calibrated probability for each. The bot claims the best proposal above its confidence floor
and sends it through the same risk gate. These short-term models have shown no edge after costs
([results below](#-what-the-research-says)), so the portfolio bots are the main path today.

</details>

## 🏗 Infrastructure

Everything runs in Docker Compose. Only the .NET API can authorize or place an order. The ML engine gives advice and never
sees an exchange key, and the browser talks to the API alone.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "lineColor": "#718096", "textColor": "#718096", "titleColor": "#718096", "edgeLabelBackground": "#334155"}}}%%
flowchart TB
    browser("🌐 <b>Browser</b>")

    subgraph compose["Docker Compose"]
        dashboard("📊 <b>dashboard</b><br/>React 19 + Vite")
        api("⚙️ <b>api</b><br/>.NET 10: bots, risk, brokers, auth")
        ml("🧠 <b>signal-ml</b><br/>Python gRPC inference")
        portfolio("🧭 <b>portfolio</b><br/>Python daily worker")
        db[("🗄️ <b>db</b><br/>PostgreSQL 18")]
        files[("📒 <b>book files</b><br/>shared volume")]
    end

    exchange("🏛️ <b>Exchange testnets</b>")
    data("📈 <b>Public data APIs</b><br/>market and on-chain")

    browser ==> dashboard
    dashboard == "REST + SignalR" ==> api
    api -- "gRPC / Protobuf" --> ml
    api --> db
    api <== "orders, prices" ==> exchange
    data --> portfolio
    portfolio -- "writes" --> files
    files -- "read-only" --> api

    classDef data fill:#0f766e,stroke:#2dd4bf,stroke-width:1.5px,color:#ffffff
    classDef brain fill:#6d28d9,stroke:#a78bfa,stroke-width:1.5px,color:#ffffff
    classDef book fill:#b45309,stroke:#fbbf24,stroke-width:1.5px,color:#ffffff
    classDef core fill:#1d4ed8,stroke:#60a5fa,stroke-width:1.5px,color:#ffffff
    classDef gate fill:#be123c,stroke:#fb7185,stroke-width:2.5px,color:#ffffff
    classDef venue fill:#15803d,stroke:#4ade80,stroke-width:1.5px,color:#ffffff
    classDef store fill:#334155,stroke:#94a3b8,stroke-width:1.5px,color:#ffffff

    class browser,db store
    class dashboard,api core
    class ml,portfolio brain
    class files book
    class exchange venue
    class data data
    style compose fill:transparent,stroke:#60a5fa,stroke-width:1.5px,stroke-dasharray:6 4
    linkStyle default stroke:#718096,stroke-width:2px,color:#ffffff
```

| Service | Role | Dev address (loopback only) |
|---|---|---|
| `dashboard` | Operator interface | `127.0.0.1:5173` |
| `api` | Public API, scheduler, risk engine, brokers, identity | `127.0.0.1:8000` |
| `signal-ml` | Signals, scanning and model info over gRPC | `127.0.0.1:50051` |
| `portfolio` | Writes the daily book, no port | none |
| `db` | State, audit trail, equity history | `127.0.0.1:55432` |
| `proxy` | Dev only: passes outbound traffic to a proxy on the host | `10809` (all interfaces) |

**Environments.** [`compose.yml`](devops/compose.yml) holds the shared services, and one overlay is added per environment:

| Overlay | For |
|---|---|
| [`compose.dev.yml`](devops/compose.dev.yml) | Local work: mounted source, hot reload, the portfolio worker |
| [`compose.prod.yml`](devops/compose.prod.yml) | Runtime images, restart policies, private database and ML engine |
| [`compose.aws.yml`](devops/compose.aws.yml) | Cloud host with a managed PostgreSQL |

> [!NOTE]
> The `portfolio` worker is defined in the dev overlay only. The production and AWS overlays do not run it yet.

## 🛡 Safety

- **No real money.** The risk engine refuses every `LIVE` order, whatever the configuration says. `PAPER` is the default
  mode and `SANDBOX` uses exchange demo accounts.
- **Fails closed.** If the state needed for a check cannot be read, the order is refused.
- **Closing is always easier than opening.** A spent loss limit or a stale feed can block a new position, but not an exit.
- **Kill switches** stop new orders for everything, or for one mode, exchange, bot or symbol.
- **Limits at two levels.** Each bot has its own caps, and the whole fleet has shared ones.
- **Audit trail.** Decisions, risk verdicts, orders and fills are stored and linked to each other.
- **Sealed credentials.** Exchange API keys are encrypted with AES-GCM before they reach the database.

Full policy: [Live-trading safety](docs/LIVE_TRADING_SAFETY.md).

## 🚀 Quick start

You need Docker with Compose v2.

```bash
git clone https://github.com/AmirSami75/crypto-signal.git
cd crypto-signal/devops
docker compose -f compose.yml -f compose.dev.yml up --build -d
docker compose -f compose.yml -f compose.dev.yml ps
```

Then open the dashboard at <http://127.0.0.1:5173> and check <http://127.0.0.1:8000/health/ready>. Database migrations run
when the API starts.

**Before you start, know that:**

- The dev overlay sends outbound traffic through a proxy that must listen on the host at `127.0.0.1:10808`. If you have
  direct internet access, clear the `*_PROXY` and `ProxyUrl` values in [`compose.dev.yml`](devops/compose.dev.yml).
- Trained models are not in the repository. Signals need a model in `src/signal-ml/artifacts/models`; see the
  [ML engine guide](src/signal-ml/README.md) for training.
- The values in `devops/env/dev` are public. Before you store any exchange key you care about, replace
  `Sercurity__KeyEncryptionKey` with your own and keep it out of git.

## 🧪 Tests

```bash
# Backend, from src/backend
dotnet test

# ML engine, from the repository root with its dependencies installed
python -m pytest

# Dashboard, from src/frontend: types, RTL audit and unit tests
npm run check
```

## 🔬 What the research says

Experiments have pass rules written down before the run, and failures are kept. Results are after fees and funding.

| Question | Result | Used by bots? |
|---|---|:---:|
| Can a model predict one coin's next minutes or hours? ([E15](docs/experiments/E15.md)) | No edge after costs | ❌ |
| Does ranking coins against each other work better? ([E23](docs/experiments/E23.md)) | Blend of momentum and trend, held by forty bots: Sharpe **0.80** (95% interval 0.05 to 1.52), worst drawdown **-21%** | ✅ |
| Does an ML ranker improve that book? ([E23](docs/experiments/E23.md)) | Better in the backtest, but short of its pass rule | 👁 recorded daily |
| Do fundamentals and on-chain data help? ([E23](docs/experiments/E23.md)) | Not reliably; most of the gain came from hindsight in the data | 👁 recorded daily |

In the same backtest only **half of all weeks were positive**, and the same history was used to compare several rules. A
good or bad week on a demo account says little about the rule. Expect less than the table shows.

## 🗂 Repository map

```text
crypto-signal/
├── src/
│   ├── backend/      .NET 10 API: bots, risk, brokers, auth, persistence, tests
│   ├── signal-ml/    Python: features, training, portfolio worker, gRPC server, research lab
│   └── frontend/     React + TypeScript dashboard
├── contracts/        Protobuf contract shared by .NET and Python
├── devops/           Compose files, Dockerfiles, Ansible, environment templates
├── docs/             Architecture, safety, experiments, handoff log
├── scripts/          Model scorecards and maintenance tools
└── tests/ml-engine/  Python test suite
```

## 📚 Documentation

| Read this | To learn |
|---|---|
| [Handoff log](docs/HANDOFF.md) | The current state and what changed last; **start here to contribute** |
| [Architecture](docs/ARCHITECTURE.md) | Service boundaries and why they exist |
| [Code walkthrough](docs/CODE_WALKTHROUGH.md) | Where things live in the code |
| [Fleet mode](docs/FLEET.md) | How many bots share knowledge and limits |
| [Experiments](docs/experiments) | Method and numbers behind each decision |
| [Database migrations](docs/DATABASE_MIGRATIONS.md) | How the schema changes |
| [DevOps guide](devops/README.md) | Compose overlays and operations |

## 📄 License

[MIT](LICENSE). Data sources keep their own terms; Coin Metrics Community data is licensed for non-commercial use.
