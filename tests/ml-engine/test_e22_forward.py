"""The forward record must be the frozen rule, written once, from closed bars, and priced from what it recorded."""
import numpy as np
import pandas as pd
import pytest

from research_lab.experiments import e22_cross_section as e22
from research_lab.experiments import e22_forward as fwd

NOW = pd.Timestamp("2027-01-10 00:05", tz="UTC")


class Venue:
    """Public endpoints only; anything else, an order above all, is a KeyError."""

    def __init__(self, coins=40, days=99):
        rng = np.random.default_rng(3)
        self.names = ["BTCUSDT", *[f"C{i}USDT" for i in range(coins - 1)]]
        self.start = NOW.floor("D") - pd.Timedelta(days=days - 1)  # the last bar is today's, still open
        self.close = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, (days, coins)), 0))
        self.status = dict.fromkeys(self.names, "TRADING")
        self.funding = []
        self.broken = None

    def __call__(self, path, **q):
        return {"exchangeInfo": self.info, "klines": self.klines, "ticker/bookTicker": self.quotes, "fundingRate": self.rates}[path](**q)

    def info(self):
        coin = dict(quoteAsset="USDT", contractType="PERPETUAL", underlyingType="COIN")
        return {"symbols": [dict(coin, symbol=s, status=v) for s, v in self.status.items()]
                + [dict(coin, symbol="AAPLUSDT", status="TRADING", underlyingType="EQUITY")]}

    def klines(self, symbol, interval, limit):
        if symbol == self.broken:
            raise OSError("no answer")
        c = self.close[:, self.names.index(symbol)]
        ms = [int((self.start + pd.Timedelta(days=i)).timestamp() * 1000) for i in range(len(c))]
        return [[t, str(v), str(v * 1.01), str(v * 0.99), str(v), "1", t, "1000000", 1, "1", "1", "0"] for t, v in zip(ms, c)]

    def quotes(self):
        return [dict(symbol=s, bidPrice="99", askPrice="101") for s in self.names if self.status[s] == "TRADING"]

    def rates(self, startTime, endTime, limit):
        return [r for r in self.funding if startTime <= r["fundingTime"] <= endTime][:limit]


@pytest.fixture
def venue(monkeypatch, tmp_path):
    v = Venue()
    monkeypatch.setattr(fwd, "ask", v)
    monkeypatch.setattr(fwd, "OUT", tmp_path)
    return v


def test_the_rule_is_still_the_one_that_was_frozen():
    assert (fwd.RULE, e22.HOLD, e22.TOP_N, e22.MIN_AGE, e22.QUANTILE) == ("mom28-v1", 7, 100, 60, 0.2)


def test_records_the_closed_day_once_and_ignores_the_open_bar(venue):
    path = fwd.record(NOW)
    assert path.stem == "2027-01-09"
    first = path.read_text()
    weight = pd.read_csv(path, index_col="symbol").weight
    assert weight.sum() == pytest.approx(0, abs=1e-9)
    assert "AAPLUSDT" not in weight.index
    assert fwd.record(NOW) is None and path.read_text() == first
    path.unlink()
    venue.close[-1] *= np.linspace(0.1, 10, 40)
    pd.testing.assert_series_equal(pd.read_csv(fwd.record(NOW), index_col="symbol").weight, weight)


def test_a_coin_that_fails_to_load_leaves_no_record(venue, tmp_path):
    venue.broken = "C5USDT"
    with pytest.raises(OSError):
        fwd.record(NOW)
    assert not list(tmp_path.iterdir())


def test_a_delisted_holding_is_closed_at_its_last_price(venue):
    book = pd.read_csv(fwd.record(NOW), index_col="symbol")
    gone = book.weight.abs().idxmax()
    venue.status[gone] = "SETTLING"
    after = pd.read_csv(fwd.record(NOW + fwd.DAY), index_col="symbol").loc[gone]
    assert after.weight == 0 and np.isnan(after.bid) and after.close > 0


def test_funding_is_summed_across_pages_without_double_counting(venue):
    t = int(NOW.timestamp() * 1000)
    venue.funding = [dict(symbol=s, fundingTime=t + h, fundingRate="0.001") for h in range(1, 61) for s in venue.names]
    total = fwd.funding_since(NOW, NOW + fwd.DAY)
    assert len(total) == 40 and total.to_numpy() == pytest.approx(0.06)


def test_profit_comes_from_recorded_quotes_funding_and_spread():
    def book(day, weight, bid, ask, funding):
        return pd.DataFrame({"weight": weight, "bid": bid, "ask": ask, "close": 1.0, "funding": funding,
                             "recorded_at": pd.Timestamp(day, tz="UTC")}, index=["A", "B"])
    a = fwd.account([book("2027-01-01", [0.5, -0.5], [99.0, 99.0], [101.0, 101.0], [0.0, 0.0]),
                     book("2027-01-02", [0.0, -0.5], [109.0, 89.0], [111.0, 91.0], [0.01, 0.02])])
    assert a.price.iloc[1] == pytest.approx(0.5 * 0.1 + 0.5 * 0.1)
    assert a.funding.iloc[1] == pytest.approx(-0.5 * 0.01 + 0.5 * 0.02)
    assert a.cost.tolist() == pytest.approx([1.0 * (fwd.FEE + 0.01), 0.5 * (fwd.FEE + 1 / 110)])
