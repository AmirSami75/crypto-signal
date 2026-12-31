"""Fits E23's price-only ranker on the whole E22 panel and saves it for the daily worker's shadow book.

Run from src/signal-ml:  python -m research_lab.experiments.e23_train_ranker
"""
from pathlib import Path

import lightgbm as lgb
import numpy as np

from crypto_signal.portfolio import book, model
from crypto_signal.portfolio.worker import BOOK_DIR, MODEL
from research_lab.experiments import e22_cross_section as e22


def main() -> None:
    w = e22.load_daily(Path("data/e22_daily"))
    x = model.rows(w)
    grown = np.log1p(e22.daily_returns(w)).fillna(0).cumsum()
    forward = (np.exp(grown.shift(-book.HOLD) - grown) - 1) / (book.daily_volatility(w) * np.sqrt(book.HOLD))
    forward = forward.where(e22.universe(w)).clip(-5, 5)
    forward.iloc[-book.HOLD - 1:] = np.nan
    y = forward.sub(forward.mean(axis=1), axis=0).stack(future_stack=True).reindex(x.index)
    fitted = lgb.train(e22.LGBM, lgb.Dataset(x[y.notna()], y[y.notna()]), 200)
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    fitted.save_model(BOOK_DIR / MODEL)
    print(f"{y.notna().sum():,} rows to {w['close'].index[-1].date()}, {len(x.columns)} columns -> {BOOK_DIR / MODEL}")


if __name__ == "__main__":
    main()
