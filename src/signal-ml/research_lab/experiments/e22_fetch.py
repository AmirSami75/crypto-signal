"""Daily bars and funding for every USDT perp Binance ever archived, delisted ones included, for E22.

Run from src/signal-ml:  python -m research_lab.experiments.e22_fetch [SYMBOL ...]
Writes data/e22_daily/SYMBOL.parquet. A symbol already on disk is skipped, so a broken run resumes; delete the
folder to refresh. Stocks, metals and index contracts are left out: they are not coins.
"""
from __future__ import annotations

import io
import json
import re
import sys
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter, Retry

LIST = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
KLINES, FUNDING = "data/futures/um/monthly/klines/", "data/futures/um/monthly/fundingRate/"
OUT = Path("data/e22_daily")
_local = threading.local()


def get(url: str, **params) -> bytes:
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        _local.session.mount("https://", HTTPAdapter(max_retries=Retry(5, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])))
    answer = _local.session.get(url, params=params, timeout=30)
    answer.raise_for_status()
    return answer.content


def symbols() -> list[str]:
    found, marker = [], ""
    while True:
        page = get(LIST, delimiter="/", prefix=KLINES, marker=marker).decode()
        found += re.findall(rf"<Prefix>{KLINES}([^<]+)/</Prefix>", page)
        more = re.search(r"<NextMarker>([^<]+)", page)
        if not more:
            break
        marker = more[1]
    listed = json.loads(get("https://fapi.binance.com/fapi/v1/exchangeInfo"))["symbols"]
    other = {s["symbol"] for s in listed if s["underlyingType"] != "COIN"}
    kept = [s for s in found if s.endswith("USDT") and s not in other]
    print(f"{len(kept)} coins; left out as not coins: {sorted(set(found) & other)}")
    return kept


def table(prefix: str) -> pd.DataFrame:
    """Every monthly zip under a prefix as one frame; the archive's older files have no header row."""
    parts = []
    for key in re.findall(r"<Key>([^<]+\.zip)</Key>", get(LIST, prefix=prefix).decode()):
        with zipfile.ZipFile(io.BytesIO(get(FILES + key))) as z:  # reading checks the CRC
            part = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), header=None, dtype=str)
        parts.append(part[pd.to_numeric(part[0], errors="coerce").notna()].astype(float))
    return pd.concat(parts) if parts else pd.DataFrame()


def build(symbol: str) -> str:
    path = OUT / f"{symbol}.parquet"
    if path.exists():
        return "kept"
    k, f = table(f"{KLINES}{symbol}/1d/"), table(f"{FUNDING}{symbol}/")
    if k.empty:
        return "empty"
    day = k[[0, 1, 2, 3, 4, 7]].set_axis(["date", "open", "high", "low", "close", "quote_volume"], axis=1)
    day["date"] = pd.to_datetime(day.date, unit="ms", utc=True)
    day = day.drop_duplicates("date").sort_values("date").set_index("date")
    day["funding"] = float("nan")
    if not f.empty:  # calc_time, interval hours, rate
        f = f.drop_duplicates(0)
        day["funding"] = f.groupby(pd.to_datetime(f[0], unit="ms", utc=True).dt.floor("D"))[2].sum()
    temporary = path.with_suffix(".tmp")
    day.reset_index().to_parquet(temporary, index=False)
    temporary.rename(path)
    return "new"


def main(wanted: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = wanted or symbols()
    failed = []
    with ThreadPoolExecutor(48) as pool:
        jobs = {pool.submit(build, s): s for s in wanted}
        for n, job in enumerate(as_completed(jobs), 1):
            if job.exception():
                failed.append(jobs[job])
                print(jobs[job], "FAILED", job.exception())
            if n % 50 == 0:
                print(n, "/", len(wanted), flush=True)
    print(f"done, {len(failed)} failed: {failed}")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main(sys.argv[1:])
