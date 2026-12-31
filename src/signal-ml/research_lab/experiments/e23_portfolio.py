"""E23: is there a better daily portfolio than plain 28d momentum, and do fundamentals or ML add to it?

The history was already used by E22, so a win here is a reason to run forward on the demo account, not a proof.
Written before the first run; the choice is made by these rules and not by the best-looking line:

  sleeves    momentum (E22's rule), trend (Donchian ensemble, long only, 20 coins)
  blend      half and half after scaling each to 15% volatility. Deployed if its net Sharpe is at least momentum's.
  slots      the blend as forty one-coin positions with an emergency stop: what the bots can really do
  signals    fee growth, active-address growth, addresses per market cap: long/short fifths of the covered coins,
             data lagged two days, 30d mean against the prior 90d
  ML         E22's walk-forward, but the target is the 7d return over volatility (clipped at 5), not its rank, because
             ranks taught the model to short coins that occasionally triple. With and without the fundamental columns.
  ML enters the deployed book only if adding it raises the blend's net Sharpe with a 95% paired-bootstrap lower
  bound above zero. The same bar applies to each fundamental signal.
  cost       7 bps per unit traded plus funding; 14 bps is shown as the stress case

Run from src/signal-ml:  python -m research_lab.experiments.e23_portfolio
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from crypto_signal.portfolio import book as rules
from crypto_signal.portfolio.sources import base_coin
from research_lab.experiments import e22_cross_section as e22

START = "2020-11-15"
FUNDAMENTALS = Path("data/e23_fundamentals")


def settle(weights: pd.DataFrame, w: dict, ret: pd.DataFrame | None = None) -> pd.DataFrame:
    """Daily result of weights decided at a close and held over the next day."""
    ret = e22.daily_returns(w) if ret is None else ret
    held = weights.shift(1).fillna(0.0).where(ret.notna(), 0.0)
    out = pd.DataFrame({"gross": (held * ret.fillna(0)).sum(axis=1), "turnover": held.diff().abs().sum(axis=1),
                        "funding": -(held * w["funding"].fillna(0)).sum(axis=1), "btc": ret["BTCUSDT"]})
    return out.loc[START:]


def net(b: pd.DataFrame, cost: float = e22.COST) -> pd.Series:
    return b.gross + b.funding - cost * b.turnover


def slots(blend: pd.DataFrame, w: dict, count: int = rules.SLOTS, stops: bool = True) -> pd.DataFrame:
    """One-coin bots as they really behave: coins bought at entry drift with the price until they are redone.

    A resize closes and reopens, so it pays twice. A stopped coin is not re-entered while the book still wants it."""
    returns = e22.daily_returns(w).to_dict("index")
    opened, high, low, funding = (w[c].to_dict("index") for c in ("open", "high", "low", "funding"))
    days = blend.index
    held: dict[str, float] = {}
    entry: dict[str, float] = {}
    barred: dict[str, float] = {}
    rows = []
    for i in range(days.searchsorted(pd.Timestamp(START, tz="UTC")) - 1, len(days) - 1):
        target, today = blend.iloc[i], days[i + 1]
        barred = {s: side for s, side in barred.items() if target[s] * side > 0}
        book = rules.assign(held, target.drop(list(barred)), count)
        book = {s: size for s, size in book.items() if opened[today][s] == opened[today][s]}
        traded = sum(abs(x) for s, x in held.items() if book.get(s) != x) + sum(abs(x) for s, x in book.items() if held.get(s) != x)
        entry = {s: entry[s] if held.get(s) == x else opened[today][s] for s, x in book.items()}
        gross = fund = 0.0
        after, stopped = {}, 0
        for s, x in book.items():
            side, start = np.sign(x), opened[today][s]
            level = entry[s] * (1 - rules.LONG_STOP if side > 0 else 1 + rules.SHORT_STOP) if stops else np.nan
            rate, move = funding[today][s], returns[today][s]
            fund -= x * (rate if rate == rate else 0.0)
            if low[today][s] <= level if side > 0 else high[today][s] >= level:
                fill = (min(start, level) if side > 0 else max(start, level)) * (1 - side * 0.01)  # one percent slippage
                gross, traded, stopped = gross + x * (fill / start - 1), traded + abs(x), stopped + 1
                barred[s] = side
            else:
                gross += x * (move if move == move else 0.0)
                after[s] = x * (1 + (move if move == move else 0.0))
        held = after
        rows.append((today, gross, traded, fund, returns[today]["BTCUSDT"], len(book), stopped))
    return pd.DataFrame(rows, columns=["day", "gross", "turnover", "funding", "btc", "positions", "stopped"]).set_index("day")


def paired(a: pd.Series, b: pd.Series, block: int = 20) -> tuple[float, float, float]:
    """Sharpe of b minus Sharpe of a, with a 95% interval from resampling the same days of both."""
    x = pd.concat([a, b], axis=1).dropna().to_numpy()
    rng, n = np.random.default_rng(42), len(x)
    pick = (rng.integers(n, size=(3000, n // block + 1, 1)) + np.arange(block)).reshape(3000, -1)[:, :n] % n
    draw = x[pick]
    sharpe = draw.mean(1) / draw.std(1) * np.sqrt(365)
    low, high = np.quantile(sharpe[:, 1] - sharpe[:, 0], [0.025, 0.975])
    return e22.sharpe(x[:, 1]) - e22.sharpe(x[:, 0]), low, high


def on_symbols(table: pd.DataFrame, w: dict) -> pd.DataFrame:
    """A per-coin table on the panel's days and symbols, two days late."""
    days, symbols = w["close"].index, w["close"].columns
    table = table.reindex(days)
    return pd.DataFrame({s: table[base_coin(s)] for s in symbols if base_coin(s) in table}).shift(2).reindex(columns=symbols)


def growth(table: pd.DataFrame) -> pd.DataFrame:
    recent, before = table.rolling(30, min_periods=25).mean(), table.rolling(90, min_periods=75).mean().shift(30)
    return np.log(recent.where(recent > 0) / before.where(before > 0))


def fundamentals(w: dict) -> dict[str, pd.DataFrame]:
    fees, addresses, cap = (pd.read_parquet(FUNDAMENTALS / f"{n}.parquet") for n in ("fees", "active_addresses", "market_cap"))
    return {"fee_growth": growth(on_symbols(fees, w)), "address_growth": growth(on_symbols(addresses, w)),
            "address_value": np.log(on_symbols((addresses / cap).where(cap > 0).rolling(30, min_periods=20).mean(), w))}


def main() -> None:
    w = e22.load_daily(Path("data/e22_daily"))
    member = e22.universe(w)
    prices = {k: w[k] for k in ("open", "high", "low", "close", "quote_volume")}
    momentum, trend, blend = rules.momentum(prices), rules.trend(prices), rules.blend(prices)

    signals = fundamentals(w)
    signals = {k: v.where(member) for k, v in signals.items()}
    feats = e22.features(w)
    feats["breakouts"] = (rules.breakouts(w["close"])).where(member).rank(axis=1, pct=True) - 0.5
    days = w["close"].index[member.sum(axis=1) >= e22.MIN_NAMES]
    mask = member.loc[days].stack(future_stack=True)

    def stack(tables: dict) -> pd.DataFrame:
        x = pd.DataFrame({k: v.loc[days].stack(future_stack=True) for k, v in tables.items()})
        return x[mask.reindex(x.index).to_numpy()]

    grown = np.log1p(e22.daily_returns(w)).fillna(0).cumsum()
    forward = (np.exp(grown.shift(-e22.HOLD) - grown) - 1) / (rules.daily_volatility(w) * np.sqrt(e22.HOLD))
    forward = forward.where(member).clip(-5, 5)
    forward.iloc[-e22.HOLD - 1:] = np.nan
    y = stack({"y": forward.sub(forward.mean(axis=1), axis=0)})["y"]

    supply = pd.read_parquet(FUNDAMENTALS / "stablecoins.parquet").usd
    supply = np.log(supply).diff(30).shift(2).reindex(w["close"].index)
    regime = {"stablecoin_growth": supply, "btc_trend": np.log(w["close"]["BTCUSDT"]).diff(60)}
    x = stack(feats)
    wide_rank = {k: v.rank(axis=1, pct=True) - 0.5 for k, v in signals.items()}
    fund = x.assign(**{k: v for k, v in stack(wide_rank).items()},
                    **{k: v.reindex(x.index.get_level_values(0)).to_numpy() for k, v in regime.items()})

    books = {"momentum": settle(momentum, w), "trend": settle(trend, w), "blend": settle(blend, w),
             "blend, 40 slots": slots(blend, w), "blend, 80 slots": slots(blend, w, 80), "  40 slots, no stop": slots(blend, w, stops=False)}
    scores = {f"ML {k}": v for k, v in e22.walk_forward(x, y, days).items()}
    scores |= {f"ML {k} + fundamentals": v for k, v in e22.walk_forward(fund, y, days).items()}
    extra = {k: e22.targets(s.unstack().reindex(index=w["close"].index, columns=w["close"].columns), w) for k, s in scores.items()}
    extra |= {f"signal: {k}": e22.targets(v.where(v.notna().sum(axis=1) >= 15), w) for k, v in signals.items()}
    books |= {k: settle(v, w) for k, v in extra.items()}

    nothing = pd.Series([np.nan])
    table = pd.DataFrame([e22.report(k, b, nothing) for k, b in books.items()]).set_index("book").drop(columns="rank_ic")
    print(table.to_string(float_format=lambda v: f"{v:.3f}"))
    print("coins per day with a signal:", {k: int(v.loc[START:].notna().sum(axis=1).median()) for k, v in signals.items()})
    s = books["blend, 40 slots"]
    print(f"slots: {s.positions.mean():.0f} open on average, {s.stopped.sum()} stops in {len(s)} days; "
          f"momentum vs trend correlation {net(books['momentum']).corr(net(books['trend'])):.2f}")

    print("\nchange in the blend's net Sharpe when a third is given to:")
    base = net(books["blend"])
    for k, weights in extra.items():
        mixed = blend * 2 / 3 + rules.scaled(weights, prices) / 3
        print(f"  {k:32s} {'%+.2f [%+.2f, %+.2f]' % paired(base, net(settle(mixed, w)))}")
    print("  %-32s %+.2f [%+.2f, %+.2f]" % ("(blend against momentum alone)", *paired(net(books["momentum"]), base)))

    week = (1 + net(s)).rolling(7).apply(np.prod, raw=True).dropna() - 1
    print(f"\none week of the 40-slot book: positive {np.mean(week > 0):.0%}, median {week.median():+.2%}, "
          f"5th to 95th percentile {week.quantile(.05):+.1%} to {week.quantile(.95):+.1%}, worst {week.min():+.1%}")
    recent = week["2025-12-01":]
    print(f"last twelve months only: positive {np.mean(recent > 0):.0%}, median {recent.median():+.2%}, worst {recent.min():+.1%}")


if __name__ == "__main__":
    main()
