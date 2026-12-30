"""Forward record of the 28d momentum rule. It writes down what the rule would hold; it cannot send an order:
only public market data is read, with no key and no broker code.

The rule is frozen as of 2026-12-30: E22's universe, 28d move over 30d volatility, long the top fifth, short the
bottom fifth, seven daily tranches, gross exposure 1. Changing any of it means a new RULE name and a new folder,
because a record that mixes two rules proves nothing.

Run from src/signal-ml:
  python -m research_lab.experiments.e22_forward          record the last closed UTC day, once
  python -m research_lab.experiments.e22_forward report   profit so far, from recorded quotes only

One CSV per day in data/e22_forward/RULE, never rewritten. A missed day is not filled in later: the older book is
simply held longer, as it would have been in reality.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from research_lab.experiments import e22_cross_section as e22
from research_lab.experiments.e22_fetch import get

RULE = "mom28-v1"
OUT = Path("data/e22_forward") / RULE
API = "https://fapi.binance.com/fapi/v1/"
FEE = 5e-4  # taker; the recorded half spread is added per coin. shortcut: top of book only, add depth before sizing up
DAY = pd.Timedelta("1D")


def ask(path: str, **params):
    return json.loads(get(API + path, **params))


def bars(symbol: str, today: pd.Timestamp, limit: int = 99) -> pd.DataFrame:
    k = pd.DataFrame(ask("klines", symbol=symbol, interval="1d", limit=limit)).reindex(columns=[0, 1, 2, 3, 4, 7]).astype(float)
    k = k.set_axis(["date", "open", "high", "low", "close", "quote_volume"], axis=1)
    k["date"] = pd.to_datetime(k.date, unit="ms", utc=True)
    return k[k.date < today].set_index("date").assign(funding=float("nan"))  # today's bar is still open


def decide(frames: dict[str, pd.DataFrame], day: pd.Timestamp) -> pd.Series:
    w = e22.widen(frames)
    held = e22.targets(e22.features(w)["mom_28"], w)
    return held.loc[day].where(w["close"].loc[day].notna(), 0.0)


def funding_since(start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Rates paid per coin after start, up to end."""
    first, last = int(start.timestamp() * 1000) + 1, int(end.timestamp() * 1000)
    seen: dict[tuple[str, int], float] = {}
    while True:
        page = ask("fundingRate", startTime=first, endTime=last, limit=1000)
        seen |= {(r["symbol"], r["fundingTime"]): float(r["fundingRate"]) for r in page}
        if len(page) < 1000:
            total: dict[str, float] = {}
            for (symbol, _), rate in seen.items():
                total[symbol] = total.get(symbol, 0.0) + rate
            return pd.Series(total, dtype=float)
        if page[-1]["fundingTime"] == first:
            raise RuntimeError("funding page did not advance")
        first = page[-1]["fundingTime"]


def load() -> list[pd.DataFrame]:
    return [pd.read_csv(p, index_col="symbol", parse_dates=["recorded_at"]) for p in sorted(OUT.glob("*.csv"))]


def record(now: pd.Timestamp) -> Path | None:
    today = now.floor("D")
    path = OUT / f"{(today - DAY).date()}.csv"
    if path.exists():
        print(f"{path} is already recorded")
        return None
    past = load()
    before = past[-1] if past else None
    trading = {s["symbol"] for s in ask("exchangeInfo")["symbols"] if s["quoteAsset"] == "USDT" and s["status"] == "TRADING"
               and s["contractType"] == "PERPETUAL" and s["underlyingType"] == "COIN"}
    still_held = set() if before is None else set(before.index[before.weight != 0])  # a delisted coin needs an exit price
    wanted = sorted(trading | still_held)
    with ThreadPoolExecutor(8) as pool:  # any failure stops the run: a book ranked on part of the market is a wrong book
        frames = dict(zip(wanted, pool.map(lambda s: bars(s, today), wanted)))
    weight = decide({s: f for s, f in frames.items() if s in trading and len(f)}, today - DAY)

    quotes = pd.DataFrame(ask("ticker/bookTicker")).set_index("symbol")[["bidPrice", "askPrice"]].astype(float)
    at = pd.Timestamp.now(tz="UTC")
    row = pd.DataFrame(index=pd.Index(wanted, name="symbol"))
    row["weight"] = weight.reindex(row.index).fillna(0.0)
    row["bid"], row["ask"] = quotes.bidPrice.reindex(row.index), quotes.askPrice.reindex(row.index)
    row["close"] = pd.Series({s: f.close.iloc[-1] for s, f in frames.items() if len(f)})
    row["funding"] = 0.0 if before is None else funding_since(before.recorded_at.iloc[0], at).reindex(row.index).fillna(0.0)
    row["recorded_at"] = at.isoformat()
    if not (row.weight > 0).any() or not (row.weight < 0).any():
        raise RuntimeError("the book has an empty side")
    OUT.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    row.to_csv(temporary)
    temporary.rename(path)
    print(f"{path}: {(row.weight > 0).sum()} long, {(row.weight < 0).sum()} short, gross {row.weight.abs().sum():.2f}, "
          f"{len(trading)} coins seen, no orders sent")
    return path


def mark(row: pd.DataFrame) -> pd.Series:
    return ((row.bid + row.ask) / 2).where((row.bid > 0) & (row.ask > 0), row.close)


def account(books: list[pd.DataFrame]) -> pd.DataFrame:
    """Each row: what the previous book earned until this record, less the cost of trading into this one."""
    rows = []
    for i, now in enumerate(books):
        old = books[i - 1].weight if i else pd.Series(dtype=float)
        old = old[old != 0]
        moved = mark(now).reindex(old.index) / mark(books[i - 1]).reindex(old.index) - 1 if i else old
        if moved.isna().any():
            raise ValueError(f"no price for {list(moved.index[moved.isna()])}")
        traded = now.weight.sub(old, fill_value=0).abs()
        half = ((now.ask - now.bid) / (now.ask + now.bid)).where((now.bid > 0) & (now.ask > 0), 0.0)
        rows.append({"recorded_at": now.recorded_at.iloc[0], "price": (old * moved).sum(),
                     "funding": -(old * now.funding.reindex(old.index)).sum(), "cost": (traded * (FEE + half)).sum(),
                     "turnover": traded.sum()})
    out = pd.DataFrame(rows).set_index("recorded_at")
    out["net"] = out.price + out.funding - out.cost
    return out


def report() -> None:
    names = [p.stem for p in sorted(OUT.glob("*.csv"))]
    if not names:
        print("nothing recorded yet")
        return
    a = account(load())
    missed = pd.date_range(names[0], names[-1]).strftime("%Y-%m-%d").difference(names)
    equity = (1 + a.net).cumprod()
    print(f"{RULE}: {len(names)} days, {names[0]}..{names[-1]}, missed {list(missed)}")
    print(f"net {equity.iloc[-1] - 1:+.2%}  price {a.price.sum():+.2%}  funding {a.funding.sum():+.2%}  cost {-a.cost.sum():+.2%}  "
          f"drawdown {(equity / equity.cummax().clip(lower=1) - 1).min():.2%}  cost per unit traded {a.cost.sum() / a.turnover.sum() * 1e4:.1f} bps (backtest 7)")
    print("Too short to judge the rule." if len(names) < 180 else f"Sharpe {e22.sharpe(a.net.iloc[1:]):.2f}, backtest 1.02")


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    elif not sys.argv[1:]:
        record(pd.Timestamp.now(tz="UTC"))
    else:
        sys.exit(__doc__)
