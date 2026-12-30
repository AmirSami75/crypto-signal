import numpy as np
import pandas as pd
import pytest

from research_lab.experiments.e21_walk_forward import DAY, masks, book
from research_lab.experiments.e21_report import intervals


def test_purge_both_boundaries_and_keep_test_exits():
    ts = np.array([4, 5, 6, 10, 95, 96, 100, 110]) * DAY
    exits = np.array([7, 8, 11, 12, 98, 101, 111, 112]) * DAY
    train, tune, test = masks(ts, exits, 100 * DAY, 110 * DAY)
    assert np.flatnonzero(train).tolist() == [0]
    assert np.flatnonzero(tune).tolist() == [3]
    assert np.flatnonzero(test).tolist() == [6]


def test_invalid_exit():
    with pytest.raises(ValueError):
        masks(np.array([1]), np.array([1]), 100, 200)


def test_one_continuous_book_across_folds():
    rows = pd.DataFrame(dict(symbol=list("AAAAABB"), ts=[1, 1, 2, 3, 4, 2, 3],
                             exit_ts=[3, 3, 4, 4, 5, 3, 4], fold=[1, 1, 2, 2, 2, 2, 2],
                             side=[0, 1, 0, 1, 0, 0, 0], cost_atr=.05,
                             p_tp=[.4, .5, .6, .7, .4, .34, .4]))
    assert book(rows).index.tolist() == [1, 6, 4]


def test_bootstrap_constant():
    trades = pd.DataFrame(dict(ts=[1772323200000], r_net=[.5]))
    np.testing.assert_allclose(intervals(trades, draws=500), [.5] * 3)


def test_no_trade_intervals():
    empty = pd.DataFrame({"ts": np.array([], dtype=int), "r_net": np.array([], dtype=float)})
    assert np.isnan(intervals(empty, draws=15)).all()


def test_training_only_expands_with_matured_events():
    ts = np.array([1, 99, 100, 101]) * DAY
    exits = ts + DAY
    first = masks(ts, exits, 100 * DAY, 190 * DAY)
    second = masks(ts, exits, 190 * DAY, 280 * DAY)
    assert not (first[2] & second[2]).any()
    assert not (second[0] & first[2]).any()
    assert second[1][2]
