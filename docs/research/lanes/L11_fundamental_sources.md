# L11 — Fundamental data sources (checked 2026-12-30)

Question: which non-price data has enough history, covers the coins we rank, and can be used without seeing the
future? APIs were called directly; nothing was bulk-downloaded and no model was trained.

Coverage = share of E22's daily top-100 members (since Oct 2020) that the source has, matched by ticker. For
DefiLlama it only means "exists today", so it is an upper bound.

| Source | Coverage 2021 → 2026 | Cost | Can it leak the future? | Verdict |
|---|---|---|---|---|
| DefiLlama fees/revenue | ≤36% → ≤51% | free | Yes: history is backfilled when an adapter is added | Test first |
| Token unlocks (DefiLlama Pro, Tokenomist) | not measured, paywalled | see below | Dates are known ahead, but today's schedule may not be the one published then | Best idea, paid |
| Binance archive `metrics` (open interest, long/short) | 10% → 100% (98% from 2022) | free | Low; 5m snapshots | Positioning, not fundamental; reserve |
| DefiLlama TVL | ≤56% → ≤70% | free | Yes, backfilled; also moves with the coin's own price | Skip |
| DefiLlama stablecoin supply | market-wide, since Nov 2017 | free | Some | Cannot rank coins; only a risk switch |
| Coin Metrics community | 37% → 21% | free, CC BY-NC | Some values get revised | Skip: coverage shrinks, exchange flow has 2 assets |
| CoinGecko market cap | not measured | free tier stops at 365 days | Unknown | Only needed for fee/market-cap ratios |

## What the direct checks showed

- **Fees start late for many coins.** Of 30 random coins matched, 14 have fee data from before they entered our universe;
  SUI starts 2026-03, ARB 2025-04, NEAR 2025-05.
- **Tickers are not safe keys.** FLOW matched "flow-swap", STRK matched "strike", and LIT is now Lighter while our 2021
  rows are the earlier coin. A reviewed coin-to-protocol map is required before any test.
- **Unlocks:** `api.llama.fi/emissions` answers 402 (Pro only) and the `DefiLlama/emissions-adapters` repo answers 404.
- **Binance metrics:** one zip per coin per day. Universe days since Dec 2021: 181,671 files, roughly 2 GB. BTCUSDT
  2022-03-01 has 864 empty cells. E21 already found no confirmed gain from microstructure features at 4h-8h.
- **Prices seen in search results, conflicting, confirm on the official pages:** DefiLlama API $250-300/month; Tokenomist
  $69/month (±1 year of data) up to $450/month, personal/non-commercial licence.

## Outside evidence

- TVL-sorted portfolios are explained by the market's own return (arXiv 2506.03287).
- Keyrock's unlock study (40 tokens, 16,000+ events, ETH-adjusted) reports falls starting ~30 days before an unlock, worst
  for team unlocks. It gives no costs, funding, significance tests or treatment of dead coins: a hypothesis, not proof.

## If fees are tested

Fix before looking: reviewed map; growth of 30d fees against the prior 90d (needs no market cap); data lagged 2 days; same
universe, 7d hold, costs and PASS rule as E22; judged on what it adds to 28d momentum on the same covered coins. Backfill
means a pass is only a lead. Snapshotting the sources daily from now on is the only clean point-in-time record.
