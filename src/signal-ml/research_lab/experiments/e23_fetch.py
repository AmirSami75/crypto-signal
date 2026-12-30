"""Full history of the fundamental and on-chain sources for E23. Run from src/signal-ml:

  python -m research_lab.experiments.e23_fetch      writes data/e23_fundamentals/*.parquet (git-ignored)
"""
from pathlib import Path

from crypto_signal.portfolio import sources

OUT = Path("data/e23_fundamentals")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    coins = sorted({sources.base_coin(p.stem) for p in Path("data/e22_daily").glob("*.parquet")})
    fees = sources.protocol_fees(coins)
    fees.to_parquet(OUT / "fees.parquet")
    print("fees", fees.shape, flush=True)
    for name, table in sources.onchain(coins, "2019-06-01").items():
        table.to_parquet(OUT / f"{name}.parquet")
        print(name, table.shape, flush=True)
    sources.stablecoin_supply().to_frame("usd").to_parquet(OUT / "stablecoins.parquet")


if __name__ == "__main__":
    main()
