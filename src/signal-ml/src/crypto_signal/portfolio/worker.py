"""Once a day, just after the UTC day closes: read the public sources, decide the book, write it down.

  python -m crypto_signal.portfolio.worker           loop for ever, the compose service
  python -m crypto_signal.portfolio.worker --once    one book now

It sends no order. It writes BOOK_DIR/latest.json, which the API reads and portfolio bots follow, and keeps every
day's file: what the sources said on the day itself is the only history of them without hindsight.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from crypto_signal.portfolio import book, model, sources

log = logging.getLogger("portfolio")
RULE = "blend40-v1"
BOOK_DIR = Path(os.environ.get("PORTFOLIO_DIR", "artifacts/portfolio"))
MODEL = "ranker-v1.txt"
START_AFTER = pd.Timedelta(minutes=12)  # after midnight UTC, clear of the forward recorder's own requests
RETRY_SECONDS = 600

SOURCES = [
    {"name": "Binance Futures", "url": "https://www.binance.com/en/futures", "gives": "price, volume, funding", "license": "public market data"},
    {"name": "DefiLlama", "url": "https://defillama.com/fees", "gives": "protocol and chain fees", "license": "free API"},
    {"name": "DefiLlama Stablecoins", "url": "https://defillama.com/stablecoins", "gives": "stablecoin supply", "license": "free API"},
    {"name": "Coin Metrics Community", "url": "https://coinmetrics.io/community-network-data/", "gives": "active addresses, market cap (on-chain)", "license": "CC BY-NC 4.0, non-commercial"},
]


def number(value, digits: int = 6):
    return None if value is None or not np.isfinite(value) else round(float(value), digits)


def fundamentals(coins: list[str], today: pd.Timestamp) -> dict:
    """Context for people and for the daily record. E23 found no reliable gain from it, so it does not move the book;
    a source that is down leaves its part empty instead of stopping the day."""
    failed = []

    def attempt(name, read, empty):
        try:
            return read()
        except Exception as error:  # noqa: BLE001 - any outage of an optional source
            log.warning("%s unavailable: %s", name, error)
            failed.append(name)
            return empty

    fees = attempt("DefiLlama", sources.recent_fees, {})
    chain = attempt("Coin Metrics Community",
                    lambda: sources.onchain(coins, str((today - pd.Timedelta(days=75)).date())), {})
    supply = attempt("DefiLlama Stablecoins", sources.stablecoin_supply, pd.Series(dtype=float))
    active, cap = chain.get("active_addresses", pd.DataFrame()), chain.get("market_cap", pd.DataFrame())

    def ratio(new, old):
        return number(new / old - 1, 4) if old and np.isfinite(old) and old > 0 else None

    rows = []
    for coin in coins:
        row = {"coin": coin}
        if coin in fees:
            now, before = fees[coin]
            row |= {"fees30d": number(now, 0), "feeGrowth": ratio(now, before)}
        if coin in active and active[coin].notna().sum() >= 60:
            recent = active[coin].dropna()
            row |= {"activeAddresses": number(recent.iloc[-30:].mean(), 0),
                    "addressGrowth": ratio(recent.iloc[-30:].mean(), recent.iloc[-60:-30].mean())}
        if coin in cap and cap[coin].notna().any():
            row["marketCap"] = number(cap[coin].dropna().iloc[-1], 0)
        if len(row) > 1:
            rows.append(row)
    market = {}
    if len(supply) > 31:
        market = {"stablecoinUsd": number(supply.iloc[-1], 0), "stablecoinGrowth30d": ratio(supply.iloc[-1], supply.iloc[-31])}
    return {"market": market, "coins": rows, "sources": SOURCES, "unavailable": failed}


def decide(now: pd.Timestamp) -> dict:
    today = now.floor("D")
    day = today - pd.Timedelta(days=1)
    symbols = sources.trading_coins()
    bars = sources.daily_bars(symbols, today, 499)
    w = book.widen(bars)
    if w["close"].index[-1] != day:
        raise RuntimeError(f"the newest finished day is {w['close'].index[-1].date()}, expected {day.date()}")

    # The trailing stops of the trend half depend on the whole past, so its few coins are read again in full.
    ranks = book.liquidity_rank(w)
    recent = ranks.iloc[-70:].min()
    liquid = list(recent.index[recent <= book.TREND_COINS])
    long_past = book.widen(sources.daily_bars(liquid, today, 1500))["close"]
    active = book.breakouts(long_past).reindex(index=w["close"].index).reindex(columns=w["close"].columns)
    trend = book.trend(w, active)
    momentum = book.momentum(w)
    weights = ((book.scaled(momentum, w) + book.scaled(trend, w)) / 2).where(w["close"].notna(), 0.0).iloc[-1]

    w["funding"] = sources.daily_funding(day - pd.Timedelta(days=31), today).reindex(index=w["close"].index, columns=w["close"].columns)
    shadow = None
    if (BOOK_DIR / MODEL).exists():
        s = model.shadow_weights(w, BOOK_DIR / MODEL)
        shadow = {"model": MODEL.removesuffix(".txt"), "weights": {k: number(v) for k, v in s[s != 0].items()}}

    chosen = weights[weights != 0].sort_values(key=abs, ascending=False, kind="stable")
    if not (chosen > 0).any() and not (chosen < 0).any():
        raise RuntimeError("the book is empty")
    vol, score = book.daily_volatility(w).iloc[-1], (np.log(w["close"]).diff(book.LOOKBACK)).iloc[-1]
    ranked = ranks.iloc[-1]
    universe = list(ranked.index[ranked <= book.TOP_N])
    btc = np.log(w["close"]["BTCUSDT"])
    facts = fundamentals(sorted({sources.base_coin(s) for s in universe}), today)
    facts["market"] |= {"btcChange60d": number(np.exp(btc.diff(60).iloc[-1]) - 1, 4)}
    return {
        "rule": RULE,
        "day": str(day.date()),
        "generatedAt": now.isoformat(),
        "validUntil": (today + pd.Timedelta(hours=30)).isoformat(),  # six hours of grace for the next book
        "coinsSeen": len(symbols),
        "gross": number(chosen.abs().sum()),
        "slots": book.SLOTS, "longStop": book.LONG_STOP, "shortStop": book.SHORT_STOP, "resizeBand": book.RESIZE,
        "targets": [{"symbol": s, "coin": sources.base_coin(s), "weight": number(x), "price": number(w["close"][s].iloc[-1], 10),
                     "dailyVolatility": number(vol[s], 4), "momentum28d": number(np.exp(score[s]) - 1, 4),
                     "trendShare": number(active[s].iloc[-1], 3)} for s, x in chosen.items()],
        "shadow": shadow,
        "fundamentals": facts,
    }


def write(result: dict) -> Path:
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=1)
    path = BOOK_DIR / f"{result['day']}.json"
    for target in (path, BOOK_DIR / "latest.json"):
        temporary = target.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.rename(target)
    return path


def due(now: pd.Timestamp) -> bool:
    """A book is wanted for yesterday, a few minutes into the day, unless its file is already there."""
    day = now.floor("D") - pd.Timedelta(days=1)
    return now - now.floor("D") >= START_AFTER and not (BOOK_DIR / f"{day.date()}.json").exists()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    once = sys.argv[1:] == ["--once"]
    while True:
        now = pd.Timestamp.now(tz="UTC")
        if once or due(now):
            try:
                path = write(decide(now))
                log.info("book written: %s", path)
            except Exception:
                if once:
                    raise
                log.exception("no book today yet, trying again in %d minutes", RETRY_SECONDS // 60)
                time.sleep(RETRY_SECONDS)
                continue
        if once:
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
