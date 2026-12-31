"""Public data the portfolio reads. No key, no account, nothing here can trade.

  Binance Futures   daily bars, funding, best quotes      fapi.binance.com
  DefiLlama         protocol and chain fees, stablecoins   api.llama.fi, stablecoins.llama.fi
  Coin Metrics      active addresses, market cap           community-api.coinmetrics.io (CC BY-NC 4.0)

Fee and on-chain history can be revised after the fact by its publisher, so a backtest on it is optimistic. The
daily worker keeps what it saw each day; only that record is free of hindsight.
"""
from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter, Retry

from crypto_signal.portfolio.protocols import FEE_PAGE

FAPI = "https://fapi.binance.com/fapi/v1/"
LLAMA = "https://api.llama.fi/"
STABLES = "https://stablecoins.llama.fi/stablecoincharts/all"
COINMETRICS = "https://community-api.coinmetrics.io/v4/"
_local = threading.local()


def get(url: str, **params):
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        retry = Retry(5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        _local.session.mount("https://", HTTPAdapter(max_retries=retry))
    answer = _local.session.get(url, params=params, timeout=40)
    answer.raise_for_status()
    return json.loads(answer.content)


def base_coin(symbol: str) -> str:
    """1000PEPEUSDT -> PEPE."""
    return re.sub(r"^(1000000|10000|1000|1M)(?=[A-Z])", "", symbol.removesuffix("USDT"))


def protocol_fees(coins: list[str]) -> pd.DataFrame:
    """Daily fees in USD, one column per coin. A page that no longer exists leaves its coin out."""
    def one(coin: str) -> pd.Series:
        try:
            chart = get(f"{LLAMA}summary/fees/{FEE_PAGE[coin]}").get("totalDataChart") or []
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in (400, 404):
                raise
            chart = []
        days = pd.to_datetime([int(day) for day, _ in chart], unit="s", utc=True).floor("D")
        series = pd.Series([value for _, value in chart], index=days, name=coin, dtype=float)
        return series[~series.index.duplicated(keep="last")]

    wanted = [c for c in coins if c in FEE_PAGE]
    with ThreadPoolExecutor(8) as pool:
        return pd.DataFrame({s.name: s for s in pool.map(one, wanted) if len(s)}).sort_index()


def onchain(coins: list[str], start: str) -> dict[str, pd.DataFrame]:
    """Active addresses and market cap from Coin Metrics, for the coins its free tier covers."""
    wanted = {"active_addresses": "AdrActCnt", "market_cap": "CapMrktCurUSD"}
    catalog = get(f"{COINMETRICS}catalog-v2/asset-metrics", metrics=",".join(wanted.values()), page_size=10000)["data"]
    out = {}
    for name, metric in wanted.items():
        free = [a["asset"] for a in catalog if a["asset"].upper() in coins and any(
            m["metric"] == metric and any(f["frequency"] == "1d" and f.get("community") for f in m["frequencies"])
            for m in a["metrics"])]
        rows, page = [], {"next_page_url": None}
        for i in range(0, len(free), 40):
            page = get(f"{COINMETRICS}timeseries/asset-metrics", assets=",".join(free[i:i + 40]), metrics=metric,
                       frequency="1d", start_time=start, page_size=10000)
            rows += page["data"]
            while page.get("next_page_url"):
                page = get(page["next_page_url"])
                rows += page["data"]
        table = pd.DataFrame(rows)
        table["time"] = pd.to_datetime(table["time"], utc=True)
        table["asset"] = table["asset"].str.upper()
        out[name] = table.pivot(index="time", columns="asset", values=metric).astype(float)
    return out


def stablecoin_supply() -> pd.Series:
    """Dollars of USD-pegged stablecoins in circulation, whole market."""
    chart = get(STABLES)
    days = pd.to_datetime([int(p["date"]) for p in chart], unit="s", utc=True).floor("D")
    supply = pd.Series([p["totalCirculatingUSD"].get("peggedUSD", np.nan) for p in chart], index=days, dtype=float)
    return supply[~supply.index.duplicated(keep="last")]


def daily_bars(symbols: list[str], today: pd.Timestamp, limit: int) -> dict[str, pd.DataFrame]:
    """Finished UTC days only; today's bar is still open. Any failure raises: a book ranked on part of the
    market is a wrong book."""
    def one(symbol: str) -> pd.DataFrame:
        k = pd.DataFrame(get(FAPI + "klines", symbol=symbol, interval="1d", limit=limit))
        k = k.reindex(columns=[0, 1, 2, 3, 4, 7]).astype(float)
        k.columns = ["date", "open", "high", "low", "close", "quote_volume"]
        k["date"] = pd.to_datetime(k.date, unit="ms", utc=True)
        return k[k.date < today].set_index("date")

    with ThreadPoolExecutor(8) as pool:
        return {s: f for s, f in zip(symbols, pool.map(one, symbols)) if len(f)}


def trading_coins() -> list[str]:
    return sorted(s["symbol"] for s in get(FAPI + "exchangeInfo")["symbols"]
                  if s["quoteAsset"] == "USDT" and s["status"] == "TRADING"
                  and s["contractType"] == "PERPETUAL" and s["underlyingType"] == "COIN")


def daily_funding(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Funding paid per coin and UTC day."""
    first, last = int(start.timestamp() * 1000), int(end.timestamp() * 1000) - 1
    seen: dict[tuple[int, str], float] = {}
    while True:
        page = get(FAPI + "fundingRate", startTime=first, endTime=last, limit=1000)
        seen |= {(r["fundingTime"], r["symbol"]): float(r["fundingRate"]) for r in page}
        if len(page) < 1000:
            break
        if page[-1]["fundingTime"] == first:
            raise RuntimeError("funding page did not advance")
        first = page[-1]["fundingTime"]
    table = pd.DataFrame([(t, s, r) for (t, s), r in seen.items()], columns=["day", "symbol", "rate"])
    table["day"] = pd.to_datetime(table.day, unit="ms", utc=True).dt.floor("D")
    return table.pivot_table(index="day", columns="symbol", values="rate", aggfunc="sum")


def recent_fees() -> dict[str, tuple[float, float]]:
    """Per coin, fees of the last 30 days and of the 30 before, from DefiLlama's one overview page."""
    page = get(LLAMA + "overview/fees", excludeTotalDataChart="true", excludeTotalDataChartBreakdown="true")
    total: dict[str, list[float]] = {}
    for p in page["protocols"]:
        for name in {(p.get("parentProtocol") or "").removeprefix("parent#"), p["slug"]} - {""}:
            pair = total.setdefault(name, [0.0, 0.0])
            pair[0] += p.get("total30d") or 0.0
            pair[1] += p.get("total60dto30d") or 0.0
    return {coin: tuple(total[slug]) for coin, slug in FEE_PAGE.items() if slug in total and total[slug][0] > 0}
