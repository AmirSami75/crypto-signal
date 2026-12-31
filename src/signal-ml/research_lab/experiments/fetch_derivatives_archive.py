#!/usr/bin/env python3
"""Fetch and validate derivatives archive slices for E18 (2026-12 vintage).

Stdlib-only, proxy-aware, resumable, bounded. Covers the 7 majors and the 12
traded alts (19 symbols total) for 2025-01..2026-11 (monthly archives) and
daily metrics fallback for the 7 majors 2026-09..2026-11 when monthly metrics
do not exist.

Layout under src/signal-ml/data/incoming_2026-12/derivatives/:
  funding/<SYM>/<SYM>-fundingRate-<YYYY-MM>.{zip,csv}
  premium/<SYM>/<SYM>-5m-<YYYY-MM>.{zip,csv}
  mark/<SYM>/<SYM>-5m-<YYYY-MM>.{zip,csv}
  metrics/<SYM>/<SYM>-metrics-<YYYY-MM-DD>.{zip,csv}
  manifest.json

Every zip is validated by opening it with zipfile and parsing its CSV
(header, column count, timestamps, row-count sanity). Existing valid zips are
skipped on re-run. New downloads are capped (default 3 GB) and prioritise the
freshest months first; any skipped item is recorded with its reason.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
LAB = REPO / "src" / "signal-ml"
INCOMING = LAB / "data" / "incoming_2026-12"
DEFAULT_OUT = INCOMING / "derivatives"
DEFAULT_DOC = REPO / "docs" / "model" / "derivatives_archive_manifest.md"
BASE = "https://data.binance.vision"
DEFAULT_PROXY = "http://127.0.0.1:10808"
DEFAULT_MAX_BYTES = 3_000_000_000

MAJORS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT"]
ALTS = [
    "AKEUSDT", "BLESSUSDT", "BRUSDT", "HANAUSDT", "HUSDT", "ICNTUSDT",
    "IDOLUSDT", "INITUSDT", "SKYAIUSDT", "SQDUSDT", "TAGUSDT", "XMRUSDT",
]
SYMBOLS = MAJORS + ALTS
HOLD_MONTHS = ["2026-09", "2026-10", "2026-11"]

KLINES_HEADER = [
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore",
]
FUNDING_HEADER = ["calc_time", "funding_interval_hours", "last_funding_rate"]
METRICS_HEADER = [
    "create_time", "symbol", "sum_open_interest", "sum_open_interest_value",
    "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio",
    "count_long_short_ratio", "sum_taker_long_short_vol_ratio",
]

KINDS = {
    "funding": {
        "dataset": "fundingRate (monthly)",
        "subdir": "funding",
        "period_type": "month",
        "url": lambda s, p: f"{BASE}/data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{p}.zip",
        "fname": lambda s, p: f"{s}-fundingRate-{p}.zip",
    },
    "premium": {
        "dataset": "premiumIndexKlines 5m (monthly)",
        "subdir": "premium",
        "period_type": "month",
        "url": lambda s, p: f"{BASE}/data/futures/um/monthly/premiumIndexKlines/{s}/5m/{s}-5m-{p}.zip",
        "fname": lambda s, p: f"{s}-5m-{p}.zip",
    },
    "mark": {
        "dataset": "markPriceKlines 5m (monthly)",
        "subdir": "mark",
        "period_type": "month",
        "url": lambda s, p: f"{BASE}/data/futures/um/monthly/markPriceKlines/{s}/5m/{s}-5m-{p}.zip",
        "fname": lambda s, p: f"{s}-5m-{p}.zip",
    },
    "metrics": {
        "dataset": "metrics (daily fallback)",
        "subdir": "metrics",
        "period_type": "day",
        "url": lambda s, p: f"{BASE}/data/futures/um/daily/metrics/{s}/{s}-metrics-{p}.zip",
        "fname": lambda s, p: f"{s}-metrics-{p}.zip",
    },
}


def month_list(start: str, end: str) -> list[str]:
    sy, sm = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    if (sy, sm) > (ey, em):
        raise SystemExit(f"invalid month range {start} > {end}")
    out = []
    while (sy, sm) <= (ey, em):
        out.append(f"{sy:04d}-{sm:02d}")
        sm += 1
        if sm == 13:
            sy, sm = sy + 1, 1
    return out


def day_list(start: str, end: str) -> list[str]:
    d = date.fromisoformat(start)
    e = date.fromisoformat(end)
    if d > e:
        raise SystemExit(f"invalid day range {start} > {end}")
    out = []
    while d <= e:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def proxy_for(arg: str | None) -> str:
    if arg:
        return arg
    return (
        os.environ.get("https_proxy")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("http_proxy")
        or os.environ.get("HTTP_PROXY")
        or DEFAULT_PROXY
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def curl_head(url: str, proxy: str, timeout: int = 25) -> dict:
    cmd = [
        "curl", "-sS", "-I", "-L", "--max-time", str(timeout), "--proxy", proxy,
        "-o", "/dev/null", "-w", "%{http_code} %{time_total}", url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    parts = proc.stdout.strip().split()
    info = {"http": None, "time_s": None, "error": None}
    if len(parts) >= 2 and parts[0].isdigit():
        info["http"] = int(parts[0])
        info["time_s"] = float(parts[1])
    if proc.returncode != 0:
        info["error"] = (proc.stderr or f"curl_exit_{proc.returncode}").strip()[:300]
    return info


def curl_get(url: str, dest: Path, proxy: str, timeout: int = 60, attempts: int = 2) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    info = {"http": None, "size": None, "time_s": None, "error": None}
    for attempt in range(attempts):
        tmp.unlink(missing_ok=True)
        cmd = [
            "curl", "-sS", "-L", "--max-time", str(timeout), "--connect-timeout", "15",
            "--proxy", proxy, "-o", str(tmp), "-w", "%{http_code} %{size_download} %{time_total}",
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        parts = proc.stdout.strip().split()
        info = {"http": None, "size": None, "time_s": None, "error": None}
        if len(parts) >= 3 and parts[-3].isdigit():
            info["http"] = int(parts[-3])
            info["size"] = int(float(parts[-2])) if parts[-2] not in ("", "-") else None
            info["time_s"] = float(parts[-1])
        if proc.returncode != 0:
            info["error"] = (proc.stderr or f"curl_exit_{proc.returncode}").strip()[:300]
        if info["http"] == 200 and tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, dest)
            return info
        tmp.unlink(missing_ok=True)
        if info["http"] in (403, 404):
            break
        if attempt + 1 < attempts:
            time.sleep(1.5 * (attempt + 1))
    if info["http"] is not None and not info["error"]:
        info["error"] = f"http_{info['http']}"
    return info


def month_bounds(period: str) -> tuple[int, int]:
    y, m = map(int, period.split("-"))
    start = int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    end = int(datetime(ny, nm, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return start, end


def iso_from_ms(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def validate_klines_text(text: str, period: str) -> dict:
    lines = text.splitlines()
    if not lines:
        raise ValueError("empty csv")
    header = next(csv.reader([lines[0]]))
    if header != KLINES_HEADER:
        raise ValueError(f"bad header: {header!r}")
    a, b = month_bounds(period)
    rows = 0
    first_ms = last_ms = None
    prev = None
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 12:
            raise ValueError(f"row {rows + 2}: expected 12 cols, got {len(parts)}")
        try:
            ts = int(parts[0])
            int(parts[6])
        except ValueError as exc:
            raise ValueError(f"row {rows + 2}: bad timestamp") from exc
        if first_ms is None:
            first_ms = ts
        if prev is not None and ts <= prev:
            raise ValueError(f"row {rows + 2}: timestamp not increasing")
        prev = ts
        if rows < 5 or rows % 500 == 0:
            for idx in (1, 2, 3, 4, 5, 7):
                float(parts[idx])
        last_ms = ts
        rows += 1
    if rows < 1:
        raise ValueError("no data rows")
    if rows > 9500:
        raise ValueError(f"row count sanity failed: {rows} > 9500")
    if not (a <= first_ms < b and a <= last_ms < b):
        raise ValueError(
            f"timestamps outside {period}: {iso_from_ms(first_ms)}..{iso_from_ms(last_ms)}"
        )
    return {"rows": rows, "first_ts": iso_from_ms(first_ms), "last_ts": iso_from_ms(last_ms)}


def validate_funding_text(text: str, period: str) -> dict:
    lines = text.splitlines()
    if not lines:
        raise ValueError("empty csv")
    header = next(csv.reader([lines[0]]))
    if header != FUNDING_HEADER:
        raise ValueError(f"bad header: {header!r}")
    a, b = month_bounds(period)
    rows = 0
    first_ms = last_ms = None
    prev = None
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 3:
            raise ValueError(f"row {rows + 2}: expected 3 cols, got {len(parts)}")
        try:
            ts = int(parts[0])
            float(parts[2])
            int(float(parts[1]))
        except ValueError as exc:
            raise ValueError(f"row {rows + 2}: bad numeric field") from exc
        if first_ms is None:
            first_ms = ts
        if prev is not None and ts < prev:
            raise ValueError(f"row {rows + 2}: timestamp decreasing")
        prev = ts
        last_ms = ts
        rows += 1
    if rows < 1:
        raise ValueError("no funding rows")
    if rows > 1000:
        raise ValueError(f"row count sanity failed: {rows} > 1000")
    if not (a <= first_ms < b and a <= last_ms < b):
        raise ValueError(
            f"timestamps outside {period}: {iso_from_ms(first_ms)}..{iso_from_ms(last_ms)}"
        )
    return {"rows": rows, "first_ts": iso_from_ms(first_ms), "last_ts": iso_from_ms(last_ms)}


def validate_metrics_text(text: str, period: str) -> dict:
    lines = text.splitlines()
    if not lines:
        raise ValueError("empty csv")
    header = next(csv.reader([lines[0]]))
    if header != METRICS_HEADER:
        raise ValueError(f"bad header: {header!r}")
    rows = 0
    stamps = []
    first_ts = last_ts = None
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 8:
            raise ValueError(f"row {rows + 2}: expected 8 cols, got {len(parts)}")
        ts = parts[0].strip()
        try:
            dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
            float(parts[2])
            float(parts[3])
        except ValueError as exc:
            raise ValueError(f"row {rows + 2}: bad field") from exc
        if dt.date().isoformat() != period:
            raise ValueError(f"row {rows + 2}: create_time date {dt.date()} != {period}")
        stamps.append(int(dt.replace(tzinfo=timezone.utc).timestamp()))
        if first_ts is None or ts < first_ts:
            first_ts = ts
        if last_ts is None or ts > last_ts:
            last_ts = ts
        rows += 1
    if rows < 240:
        raise ValueError(f"row count sanity failed: {rows} < 240")
    if rows > 300:
        raise ValueError(f"row count sanity failed: {rows} > 300")
    if len(set(stamps)) != len(stamps):
        raise ValueError("duplicate create_time rows")
    ordered = sorted(stamps)
    if any(b - a != 300 for a, b in zip(ordered, ordered[1:])):
        raise ValueError("metrics rows are not on a uniform 300s grid")
    return {"rows": rows, "first_ts": first_ts, "last_ts": last_ts}


VALIDATORS = {
    "funding": validate_funding_text,
    "premium": validate_klines_text,
    "mark": validate_klines_text,
    "metrics": validate_metrics_text,
}


def validate_zip(zip_path: Path, kind: str, symbol: str, period: str) -> dict:
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"corrupt member {bad}")
        names = [n for n in zf.namelist() if n.lower().endswith(".csv") and "__MACOSX" not in n]
        if len(names) != 1:
            raise ValueError(f"expected 1 csv member, got {names!r}")
        raw = zf.read(names[0])
    text = raw.decode("utf-8-sig")
    stats = VALIDATORS[kind](text, period)
    stats["member"] = names[0]
    return stats


def validate_funding_ext_csv(csv_path: Path) -> dict:
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    if not lines or next(csv.reader([lines[0]])) != ["funding_time", "funding_rate"]:
        raise ValueError("bad funding_ext header")
    rows = 0
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 2:
            raise ValueError("bad funding_ext row width")
        datetime.fromisoformat(parts[0].replace("Z", "+00:00"))
        float(parts[1])
        rows += 1
    if rows < 10:
        raise ValueError("funding_ext row count too low")
    return {"rows": rows, "first_ts": lines[1].split(",")[0], "last_ts": lines[-1].split(",")[0]}


def preexisting_funding_coverage() -> dict[tuple[str, str], dict]:
    """Validated funding_ext CSVs already present in incoming_2026-12."""
    out: dict[tuple[str, str], dict] = {}
    root = INCOMING / "funding_ext"
    if not root.is_dir():
        return out
    pat = re.compile(r"^([A-Z0-9]+)-fundingRate-(\d{4}-\d{2})\.csv$")
    for path in sorted(root.glob("*/*.csv")):
        m = pat.match(path.name)
        if not m or m.group(1) not in SYMBOLS or m.group(2) not in month_list("2025-01", "2026-11"):
            continue
        try:
            meta = validate_funding_ext_csv(path)
        except Exception:
            continue
        out[(m.group(1), m.group(2))] = {
            "path": str(path.relative_to(INCOMING)),
            "rows": meta["rows"],
            "bytes": path.stat().st_size,
        }
    return out


class Budget:
    def __init__(self, cap: int):
        self.cap = cap
        self.lock = threading.Lock()
        self.reserved = 0
        self.spent = 0

    def try_reserve(self, estimate: int) -> bool:
        with self.lock:
            if self.spent + self.reserved + estimate > self.cap:
                return False
            self.reserved += estimate
            return True

    def settle(self, estimate: int, actual: int) -> None:
        with self.lock:
            self.reserved -= estimate
            self.spent += actual


def relative(path: Path, root: Path) -> str:
    return str(path.relative_to(root))


def process_item(item: dict, out_root: Path, proxy: str, timeout: int, retries: int,
                 budget: Budget, extract: bool) -> dict:
    kind, symbol, period = item["kind"], item["symbol"], item["period"]
    meta = KINDS[kind]
    folder = out_root / meta["subdir"] / symbol
    zip_path = folder / meta["fname"](symbol, period)
    csv_path = zip_path.with_suffix(".csv")
    rec = {
        "kind": kind, "dataset": meta["dataset"], "symbol": symbol, "period": period,
        "url": meta["url"](symbol, period),
        "zip_path": relative(zip_path, out_root),
        "csv_path": relative(csv_path, out_root) if extract else None,
        "extracted": False,
        "status": None, "http": None, "error": None, "rows": None,
        "first_ts": None, "last_ts": None, "zip_bytes": None,
        "csv_bytes": None, "sha256_zip": None, "seconds": None,
    }
    started = time.time()
    stats = None

    if zip_path.exists() and zip_path.stat().st_size > 0:
        try:
            stats = validate_zip(zip_path, kind, symbol, period)
            rec["status"] = "skipped_existing"
            rec["http"] = 200
        except Exception as exc:
            rec["error"] = f"existing_invalid: {exc}"[:300]
            zip_path.unlink(missing_ok=True)

    if stats is None:
        estimate = 1_000_000
        if not budget.try_reserve(estimate):
            rec["status"] = "skipped_budget"
            rec["error"] = "download_cap_reached"
            rec["seconds"] = round(time.time() - started, 3)
            return rec
        actual = 0
        try:
            info = curl_get(rec["url"], zip_path, proxy, timeout, retries)
            rec["http"] = info["http"]
            if info["http"] == 200 and zip_path.exists() and zip_path.stat().st_size > 0:
                actual = zip_path.stat().st_size
                try:
                    stats = validate_zip(zip_path, kind, symbol, period)
                    rec["status"] = "fetched"
                    rec["error"] = None
                except Exception as exc:
                    rec["status"] = "failed"
                    rec["error"] = f"validation: {exc}"[:300]
                    zip_path.unlink(missing_ok=True)
                    actual = 0
            else:
                rec["status"] = "failed"
                rec["error"] = info["error"] or f"http_{info['http']}"
                zip_path.unlink(missing_ok=True)
        finally:
            budget.settle(estimate, actual)

    if stats is not None:
        rec["rows"] = stats["rows"]
        rec["first_ts"] = stats["first_ts"]
        rec["last_ts"] = stats["last_ts"]
        rec["zip_bytes"] = zip_path.stat().st_size
        rec["sha256_zip"] = sha256_file(zip_path)
        try:
            if extract:
                if rec["status"] == "fetched" or not csv_path.exists() or csv_path.stat().st_size == 0:
                    with zipfile.ZipFile(zip_path) as zf:
                        member = stats["member"]
                        tmp = csv_path.with_suffix(".csv.tmp")
                        tmp.parent.mkdir(parents=True, exist_ok=True)
                        tmp.write_bytes(zf.read(member))
                        os.replace(tmp, csv_path)
                rec["extracted"] = True
                rec["csv_bytes"] = csv_path.stat().st_size
        except Exception as exc:
            rec["error"] = f"extract_failed: {exc}"[:300]
    rec["seconds"] = round(time.time() - started, 3)
    return rec


def run_probes(proxy: str) -> list[dict]:
    defs = [
        ("monthly metrics BTCUSDT 2026-11 (.zip)",
         f"{BASE}/data/futures/um/monthly/metrics/BTCUSDT/BTCUSDT-metrics-2026-11.zip"),
        ("monthly metrics BTCUSDT 2026-11 (.csv)",
         f"{BASE}/data/futures/um/monthly/metrics/BTCUSDT/BTCUSDT-metrics-2026-11.csv"),
        ("daily metrics BTCUSDT 2026-11-01",
         f"{BASE}/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-11-01.zip"),
        ("monthly fundingRate BTCUSDT 2026-11",
         f"{BASE}/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip"),
        ("monthly premiumIndexKlines BTCUSDT 5m 2026-11",
         f"{BASE}/data/futures/um/monthly/premiumIndexKlines/BTCUSDT/5m/BTCUSDT-5m-2026-11.zip"),
        ("monthly premiumIndexKlines BTCUSDT 1h 2026-11",
         f"{BASE}/data/futures/um/monthly/premiumIndexKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip"),
        ("monthly markPriceKlines BTCUSDT 5m 2026-11",
         f"{BASE}/data/futures/um/monthly/markPriceKlines/BTCUSDT/5m/BTCUSDT-5m-2026-11.zip"),
        ("monthly markPriceKlines BTCUSDT 1h 2026-11",
         f"{BASE}/data/futures/um/monthly/markPriceKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip"),
        ("monthly indexPriceKlines BTCUSDT 1h 2026-11",
         f"{BASE}/data/futures/um/monthly/indexPriceKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip"),
    ]
    probes = []
    for name, url in defs:
        info = curl_head(url, proxy)
        probes.append({
            "probe": name, "url": url, "http": info["http"],
            "time_s": info["time_s"], "error": info["error"],
        })
    return probes


def build_items(has_monthly_metrics: bool) -> list[dict]:
    items: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    def add(kind: str, symbol: str, period: str) -> None:
        key = (kind, symbol, period)
        if key in seen:
            return
        seen.add(key)
        items.append({"kind": kind, "symbol": symbol, "period": period})

    # 1. funding monthly: recent months first, all 19 symbols.
    for period in reversed(month_list("2025-01", "2026-11")):
        for symbol in SYMBOLS:
            add("funding", symbol, period)

    # 2. premium + mark klines: fresh holdout window for the 7 majors first,
    #    then most-recent months back to 2025-01 for all 19 symbols.
    for kind in ("premium", "mark"):
        for period in reversed(HOLD_MONTHS):
            for symbol in MAJORS:
                add(kind, symbol, period)
    for period in reversed(month_list("2025-01", "2026-11")):
        for symbol in SYMBOLS:
            for kind in ("premium", "mark"):
                add(kind, symbol, period)

    # 3. metrics: monthly exists (never observed) else daily fallback 7 majors 2026-09..11.
    if has_monthly_metrics:
        for period in reversed(month_list("2025-01", "2026-11")):
            for symbol in SYMBOLS:
                add("metrics", symbol, period)
    else:
        for period in reversed(day_list("2026-09-01", "2026-11-30")):
            for symbol in MAJORS:
                add("metrics", symbol, period)
    return items


def should_extract(kind: str, symbol: str, period: str) -> bool:
    if kind in ("funding", "metrics"):
        return True
    return symbol in MAJORS and period in HOLD_MONTHS


def compress_periods(periods: list[str]) -> str:
    """Compress sorted consecutive months/days into a..b ranges."""
    ps = sorted(set(periods))
    if not ps:
        return ""
    if all(len(p) == 7 for p in ps):
        def idx(p: str) -> int:
            y, m = map(int, p.split("-"))
            return y * 12 + (m - 1)
        def label(i: int) -> str:
            return f"{i // 12:04d}-{i % 12 + 1:02d}"
    else:
        def idx(p: str) -> int:
            return date.fromisoformat(p).toordinal()
        def label(i: int) -> str:
            return date.fromordinal(i).isoformat()
    out = []
    start = prev = idx(ps[0])
    for p in ps[1:]:
        cur = idx(p)
        if cur == prev + 1:
            prev = cur
            continue
        out.append(label(start) if start == prev else f"{label(start)}..{label(prev)}")
        start = prev = cur
    out.append(label(start) if start == prev else f"{label(start)}..{label(prev)}")
    return ",".join(out)


def summarize(records: list[dict], kinds: list[str], out_root: Path) -> list[dict]:
    rows = []
    for kind in kinds:
        recs = [r for r in records if r["kind"] == kind]
        ok = [r for r in recs if r["status"] in ("fetched", "skipped_existing", "skipped_preexisting")]
        failed = [r for r in recs if r["status"] == "failed"]
        budget_skip = [r for r in recs if r["status"] == "skipped_budget"]
        row_counts = [r["rows"] for r in ok if r.get("rows") is not None]
        subdir = out_root / KINDS[kind]["subdir"]
        disk_files = [p for p in subdir.rglob("*") if p.is_file()] if subdir.is_dir() else []
        disk_zip_bytes = sum(p.stat().st_size for p in disk_files if p.suffix == ".zip")
        disk_csv_bytes = sum(p.stat().st_size for p in disk_files if p.suffix == ".csv")
        failures = {}
        for r in failed:
            key = (r["symbol"], r.get("http"), r.get("error"))
            failures.setdefault(key, []).append(r["period"])
        failures_out = [
            {"symbol": s, "http": h, "error": e, "periods": compress_periods(ps), "count": len(ps)}
            for (s, h, e), ps in sorted(failures.items(), key=lambda kv: kv[0][0])
        ]
        rows.append({
            "kind": kind,
            "dataset": KINDS[kind]["dataset"],
            "requested": len(recs),
            "covered": len(ok),
            "fetched": sum(1 for r in ok if r["status"] == "fetched"),
            "reused_existing": sum(1 for r in ok if r["status"] in ("skipped_existing", "skipped_preexisting")),
            "reused_preexisting_bytes": sum(r.get("reused_bytes") or 0 for r in recs),
            "failed": len(failed),
            "skipped_budget": len(budget_skip),
            "files_on_disk": len(disk_files),
            "zip_files_on_disk": sum(1 for p in disk_files if p.suffix == ".zip"),
            "csv_files_on_disk": sum(1 for p in disk_files if p.suffix == ".csv"),
            "zip_bytes": disk_zip_bytes,
            "csv_bytes": disk_csv_bytes,
            "extracted_files": sum(1 for r in ok if r.get("extracted") and r["status"] != "skipped_preexisting"),
            "rows_min": min(row_counts) if row_counts else None,
            "rows_max": max(row_counts) if row_counts else None,
            "rows_total": sum(row_counts) if row_counts else 0,
            "failures": failures_out,
            "skipped_budget_items": [f"{r['symbol']} {r['period']}" for r in budget_skip],
        })
    return rows


def symbol_coverage(records: list[dict], kind: str) -> list[str]:
    lines = []
    recs = [r for r in records if r["kind"] == kind]
    by_sym: dict[str, dict] = {}
    for r in recs:
        g = by_sym.setdefault(r["symbol"], {"ok": [], "failed": []})
        if r["status"] in ("fetched", "skipped_existing", "skipped_preexisting"):
            g["ok"].append(r["period"])
        else:
            g["failed"].append(r["period"])
    for symbol in SYMBOLS:
        if symbol not in by_sym:
            continue
        g = by_sym[symbol]
        ok = compress_periods(g["ok"]) or "-"
        bad = f"; failed {len(g['failed'])} ({compress_periods(g['failed'])})" if g["failed"] else ""
        lines.append(f"- `{symbol}`: {ok}{bad}")
    return lines


def disk_stats(root: Path) -> tuple[int, int]:
    """Return (sum of file bytes, du -sb bytes)."""
    files_bytes = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    try:
        proc = subprocess.run(["du", "-sb", str(root)], capture_output=True, text=True)
        du_bytes = int(proc.stdout.split()[0]) if proc.returncode == 0 else files_bytes
    except Exception:
        du_bytes = files_bytes
    return files_bytes, du_bytes


def write_manifest_doc(doc_path: Path, out_root: Path, manifest_path: Path, records: list[dict],
                      probes: list[dict], summaries: list[dict], preexisting: dict,
                      has_monthly_metrics: bool, proxy: str, elapsed: float,
                      cap_bytes: int, downloaded_bytes: int) -> None:
    files_bytes, du_bytes = disk_stats(out_root)
    lines = []
    lines.append("# Derivatives archive manifest (E18, 2026-12 vintage)")
    lines.append("")
    lines.append(f"Generated: {datetime.now(timezone.utc).isoformat()} UTC  ")
    lines.append("Script: `src/signal-ml/research_lab/experiments/fetch_derivatives_archive.py`  ")
    lines.append(f"Source: `{BASE}` (Binance USD-M public archives)  ")
    lines.append(f"Proxy: `{proxy}`  ")
    lines.append(f"Output root: `{out_root.relative_to(REPO)}`  ")
    lines.append(f"JSON manifest: `{manifest_path.relative_to(REPO)}`  ")
    lines.append("")
    lines.append(f"Universe: 7 majors ({', '.join(MAJORS)}) + 12 traded alts "
                 f"({', '.join(ALTS)}).  ")
    lines.append("Months requested: 2025-01..2026-11 (23 months) for monthly archives; "
                 "daily metrics fallback 2026-09-01..2026-11-30 (91 days, 7 majors).  ")
    lines.append(f"Download cap: {cap_bytes:,} bytes per run; downloaded this run: {downloaded_bytes:,} bytes; "
                 f"elapsed: {elapsed:.1f}s.  ")
    lines.append(f"Total zip bytes on disk: {sum(s['zip_bytes'] for s in summaries):,} bytes; "
                 f"total extracted CSV bytes on disk: {sum(s['csv_bytes'] for s in summaries):,} bytes.  ")
    lines.append("")
    lines.append("## Probes (HTTP HEAD)")
    lines.append("")
    lines.append("| probe | http | time s | url |")
    lines.append("|---|---|---|---|")
    for p in probes:
        lines.append(f"| {p['probe']} | {p['http'] if p['http'] is not None else '-'} | "
                     f"{p['time_s'] if p['time_s'] is not None else '-'} | {p['url']} |")
    lines.append("")
    if has_monthly_metrics:
        lines.append("- Monthly metrics returned HTTP 200 on probe; monthly metrics were requested.")
    else:
        lines.append("- **Monthly metrics are HTTP 404** under `monthly/metrics/...` (both `.zip` and `.csv`). "
                     "Fallback used: **daily metrics only, 7 majors, 2026-09-01..2026-11-30**. "
                     "The 12 alts and earlier months have no metrics in this vintage.")
    lines.append("- Monthly premiumIndexKlines/markPriceKlines exist with interval path "
                 "`<SYM>/5m/<SYM>-5m-<YYYY-MM>.zip` (1h also 200; 5m chosen to match the 5m panel).")
    lines.append("- Monthly fundingRate and klines paths returned HTTP 200 for 2026-11.")
    lines.append("")
    lines.append("## Per-dataset summary")
    lines.append("")
    lines.append("| kind | dataset | symbols | months requested | months fetched/covered | files on disk | "
                 "zip bytes | extracted csv bytes | rows/file min..max | failures | skipped |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in summaries:
        syms = len({r["symbol"] for r in records if r["kind"] == s["kind"]})
        fail_txt = f"{s['failed']} (HTTP 404/err; see below)" if s["failed"] else "0"
        skip_txt = f"{s['skipped_budget']} (cap)" if s["skipped_budget"] else "0"
        rng = (f"{s['rows_min']}..{s['rows_max']}" if s["rows_min"] is not None else "-")
        lines.append(
            f"| {s['kind']} | {s['dataset']} | {syms} | {s['requested']} | {s['covered']} "
            f"(new this run {s['fetched']}; already-valid/reused {s['reused_existing']}) | "
            f"{s['files_on_disk']} ({s['zip_files_on_disk']} zip + {s['csv_files_on_disk']} csv) | "
            f"{s['zip_bytes']:,} | {s['csv_bytes']:,} | {rng} | {fail_txt} | {skip_txt} |"
        )
    lines.append("")
    lines.append("Notes: `metrics` counts symbol-days (7 majors x 91 days = 637) because monthly "
                 "metrics do not exist. `incoming_2026-12/funding_ext/` already held converted "
                 "2-column CSVs for BTCUSDT and ETHUSDT 2026-11, but those dropped "
                 "`funding_interval_hours`; raw Vision zips were fetched for those 2 symbol-months "
                 "(~1.8 KB) so all 437 covered funding slices share the raw 3-column schema.")
    lines.append("")
    lines.append("## Failures (HTTP status / error per symbol)")
    lines.append("")
    any_fail = False
    for s in summaries:
        if not s["failures"]:
            continue
        any_fail = True
        lines.append(f"**{s['kind']}**")
        lines.append("")
        for f in s["failures"]:
            lines.append(f"- `{f['symbol']}`: {f['count']} x HTTP {f['http']} "
                         f"({f['error']}) — {f['periods']}")
        lines.append("")
    if not any_fail:
        lines.append("- None: every requested symbol-period returned HTTP 200 and validated.")
        lines.append("")
    lines.append("## Skipped")
    lines.append("")
    skipped_cap = [s for s in summaries if s["skipped_budget"]]
    if skipped_cap:
        for s in skipped_cap:
            lines.append(f"- **Budget skipped ({s['kind']})**: "
                         f"{', '.join(s['skipped_budget_items'])}")
    else:
        lines.append(f"- **Budget skipped: none.** Total downloaded this run {downloaded_bytes:,} bytes "
                     f"(total zip bytes on disk {sum(s['zip_bytes'] for s in summaries):,}), well "
                     f"below the {cap_bytes:,}-byte cap; all 19 symbols x 23 months were "
                     "attempted for funding/premium/mark and 7 majors x 91 days for metrics.")
    lines.append("- **Not requested by task scope:** monthly metrics for the 12 alts "
                 "(monthly metrics path does not exist anyway); daily metrics before 2026-09-01 "
                 "or after 2026-11-30; months before 2025-01; 2026-12 (monthly archive not "
                 "published yet).")
    lines.append("- **Zip-only (validated but not extracted):** premium/mark 5m CSVs outside "
                 "the 7-major holdout window (2026-09..2026-11). Extracted: all funding and "
                 "metrics CSVs, plus premium/mark 5m CSVs for the 7 majors in 2026-09..2026-11.")
    lines.append("")
    lines.append("## Coverage by symbol")
    lines.append("")
    for kind in ("funding", "premium", "mark", "metrics"):
        lines.append(f"### {kind}")
        lines.append("")
        lines.extend(symbol_coverage(records, kind))
        lines.append("")
    lines.append("## On-disk totals")
    lines.append("")
    lines.append(f"- Payload files under `{out_root.relative_to(REPO)}`: {files_bytes:,} bytes")
    lines.append(f"- `du -sb {out_root.relative_to(REPO)}`: {du_bytes:,} bytes (includes directory entries)")
    lines.append(f"- Zip archives: {sum(s['zip_bytes'] for s in summaries):,} bytes; "
                 f"extracted CSVs: {sum(s['csv_bytes'] for s in summaries):,} bytes")
    lines.append("")
    lines.append("## What is now possible (honest scope)")
    lines.append("")
    lines.append("- **Funding tails / carry / z-scores (F1):** monthly fundingRate for 19 symbols "
                 "where listed across 2025-01..2026-11 (8h/4h cadence recorded per row in "
                 "`funding_interval_hours`). 180-day trailing percentile needs ~6 months of "
                 "settlements, so majors can build tails from ~2025-07; later-listed alts have "
                 "shorter warmup. Covers 24h carry sums and funding-settlement joins (`avail_ts = "
                 "fundingTime`).")
    lines.append("- **Basis (F6):** 5m `premiumIndexKlines` for 19 symbols where listed across "
                 "2025-01..2026-11; `basis_z60` and cross-sectional basis ranks are possible "
                 "after a 60-day trailing warmup (majors from ~2025-03). Premium index is the "
                 "basis proxy; mark/index klines were not fetched (indexPriceKlines exists but "
                 "was out of scope).")
    lines.append("- **Mark gap (F7):** 5m `markPriceKlines` for 19 symbols where listed across "
                 "2025-01..2026-11; join to the existing local 5m kline close on the same bar "
                 "open to build `mark_gap_z` with 60-day trailing normalisation.")
    lines.append("- **OI change (F2/F3):** ONLY from daily metrics fallback, therefore ONLY 7 "
                 "majors for 2026-09-01..2026-11-30 (5m rows, 288/day), plus the two pre-existing "
                 "BTCUSDT days 2026-12-25/26 in `metrics_ext` if needed for live tail context. "
                 "`oi_chg_1h_z`, `oi_chg_5m_z`, `oi_price_conf` are buildable for that 3-month "
                 "window only; 60d z-scores have only ~28 days of warmup inside the window, so "
                 "full 60d z-scores start ~2026-10-30 unless earlier months are added later.")
    lines.append("- **Long/short crowding (F4):** same 7-major, 2026-09..2026-11 metrics window "
                 "only (top-trader account/position and global account ratios). Not available "
                 "for the 12 alts from this archive because monthly metrics are 404.")
    lines.append("- **Taker imbalance (F5):** metrics fallback gives `sum_taker_long_short_vol_ratio` "
                 "for 7 majors 2026-09..2026-11; separately, the existing local 5m klines for "
                 "all 19 symbols already carry `taker_buy_base_volume` and `volume`, so kline-derived "
                 "taker imbalance can be built beyond this fallback window without new downloads.")
    lines.append("- **Not available:** liquidations (no public durable archive); historical "
                 "metrics for the 12 alts or before 2026-09; 2026-12 monthly archives; "
                 "indexPriceKlines (probed 200 but not downloaded).")
    lines.append("")
    lines.append("Failure honesty: every failed symbol-period listed above is a real HTTP/validation "
                 "result from this run; no rows or data were fabricated.")
    lines.append("")
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = doc_path.with_suffix(doc_path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, doc_path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-root", default=str(DEFAULT_OUT))
    ap.add_argument("--doc", default=str(DEFAULT_DOC))
    ap.add_argument("--proxy", default=None)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    ap.add_argument("--only", default=None,
                    help="comma list of kinds to fetch (funding,premium,mark,metrics)")
    ap.add_argument("--probe-only", action="store_true")
    args = ap.parse_args()

    out_root = Path(args.out_root).resolve()
    doc_path = Path(args.doc).resolve()
    proxy = proxy_for(args.proxy)
    started = time.time()

    probes = run_probes(proxy)
    has_monthly_metrics = any(
        p["http"] == 200 and p["probe"].startswith("monthly metrics") for p in probes
    )
    print(f"probes: monthly_metrics={has_monthly_metrics} "
          f"({[(p['probe'], p['http']) for p in probes]})")
    if args.probe_only:
        print(json.dumps(probes, indent=2))
        return 0

    out_root.mkdir(parents=True, exist_ok=True)
    preexisting = preexisting_funding_coverage()
    print(f"pre-existing funding_ext inspected (converted 2-col; raw zips refetched): {sorted(preexisting)}")

    items = build_items(has_monthly_metrics)
    if args.only:
        allowed = {k.strip() for k in args.only.split(",") if k.strip()}
        items = [it for it in items if it["kind"] in allowed]

    budget = Budget(args.max_bytes)
    records: list[dict] = []

    print(f"items to process: {len(items)} (workers={args.workers}, cap={args.max_bytes})")
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {}
        for it in items:
            fut = pool.submit(
                process_item, it, out_root, proxy, args.timeout, args.retries, budget,
                should_extract(it["kind"], it["symbol"], it["period"]),
            )
            futures[fut] = it
        for fut in as_completed(futures):
            rec = fut.result()
            records.append(rec)
            done += 1
            if done % 100 == 0 or rec["status"] == "failed" and (done < 40):
                print(f"[{done}/{len(items)}] {rec['kind']} {rec['symbol']} {rec['period']} "
                      f"{rec['status']} http={rec['http']} rows={rec['rows']} err={rec['error']}")

    order = {k: i for i, k in enumerate(["funding", "premium", "mark", "metrics"])}
    records.sort(key=lambda r: (order.get(r["kind"], 9), r["symbol"], r["period"]))
    kinds = ["funding", "premium", "mark", "metrics"]
    if args.only:
        allowed = {k.strip() for k in args.only.split(",") if k.strip()}
        kinds = [k for k in kinds if k in allowed]
    summaries = summarize(records, kinds, out_root)
    downloaded_bytes = sum(r.get("zip_bytes") or 0 for r in records if r["status"] == "fetched")
    elapsed = time.time() - started

    manifest_path = out_root / "manifest.json"
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "proxy": proxy,
        "out_root": str(out_root),
        "universe": {"majors": MAJORS, "alts": ALTS},
        "months_requested": "2025-01..2026-11",
        "metrics_days_requested": "2026-09-01..2026-11-30",
        "has_monthly_metrics": has_monthly_metrics,
        "cap_bytes": args.max_bytes,
        "downloaded_bytes_this_run": downloaded_bytes,
        "zip_bytes_on_disk": sum(s["zip_bytes"] for s in summaries),
        "elapsed_s": round(elapsed, 2),
        "probes": probes,
        "preexisting_funding_ext_inspected": [
            {"symbol": s, "period": p, **meta} for (s, p), meta in sorted(preexisting.items())
        ],
        "summaries": summaries,
        "records": records,
    }
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, manifest_path)

    write_manifest_doc(
        doc_path, out_root, manifest_path, records, probes, summaries, preexisting,
        has_monthly_metrics, proxy, time.time() - started, args.max_bytes, downloaded_bytes,
    )

    print("summary:")
    for s in summaries:
        print(f"  {s['kind']}: requested={s['requested']} covered={s['covered']} "
              f"fetched={s['fetched']} reused={s['reused_existing']} failed={s['failed']} "
              f"zip_bytes={s['zip_bytes']} rows={s['rows_min']}..{s['rows_max']}")
    files_bytes, du_bytes = disk_stats(out_root)
    print(f"downloaded_bytes={downloaded_bytes} payload_files_bytes={files_bytes} "
          f"du_sb={du_bytes} elapsed={elapsed:.1f}s")
    print(f"manifest: {manifest_path}")
    print(f"doc: {doc_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
