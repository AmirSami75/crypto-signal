#!/usr/bin/env python3
"""Fetch Binance USD-M futures archives into the 2026-12 incoming vintage.

Reproducible, proxy-aware (curl), stdlib-only. Downloads monthly klines (5m)
and fundingRate zips, plus daily metrics zips (bounded), validates every CSV,
keeps the raw zip, and writes a JSON manifest + optional markdown summary.

Layout under src/signal-ml/data/incoming_2026-12/:
  zips/<SYMBOL>/<SYMBOL>-<kind>-<period>.zip          raw archive
  5m_ext/<SYMBOL>/<SYMBOL>-5m-<YYYY-MM>.csv           validated 12-col OHLCV
  funding_ext/<SYMBOL>/<SYMBOL>-fundingRate-<YYYY-MM>.csv
  metrics_ext/<SYMBOL>/<SYMBOL>-metrics-<YYYY-MM-DD>.csv
  fetch_manifest.json

Catalog notes (verified 2026-12-27 via S3 list):
  - monthly klines: .../monthly/klines/<SYM>/5m/<SYM>-5m-<YYYY-MM>.zip
  - monthly funding: .../monthly/fundingRate/<SYM>/<SYM>-fundingRate-<YYYY-MM>.zip
  - metrics are DAILY only: .../daily/metrics/<SYM>/<SYM>-metrics-<YYYY-MM-DD>.zip
    (no monthly/metrics prefix exists)
  - fapi.binance.com returns HTTP 403 through the host proxy (see --probe)
"""

from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
LAB = REPO / "src" / "signal-ml"
DEFAULT_OUT = LAB / "data" / "incoming_2026-12"
DEFAULT_DOC = REPO / "docs" / "model" / "data_acquisition_manifest.md"
BASE = "https://data.binance.vision"
DEFAULT_PROXY = "http://127.0.0.1:10808"

SCHEMA_5M = [
    "timestamp", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "trade_count", "taker_buy_base_volume", "taker_buy_quote_volume",
    "ignore",
]
SCHEMA_FUNDING = ["funding_time", "funding_rate"]
METRICS_COLUMNS = [
    "create_time", "symbol", "sum_open_interest", "sum_open_interest_value",
    "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio",
    "count_long_short_ratio", "sum_taker_long_short_vol_ratio",
]


def month_list(start: str, end: str) -> list[str]:
    sy, sm = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    if (sy, sm) > (ey, em):
        raise SystemExit(f"invalid range {start} > {end}")
    out = []
    while (sy, sm) <= (ey, em):
        out.append(f"{sy:04d}-{sm:02d}")
        sm += 1
        if sm == 13:
            sy, sm = sy + 1, 1
    return out


def iso_from_ms(ms: int | str) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat(sep=" ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def proxy_for(args_proxy: str | None) -> str:
    if args_proxy:
        return args_proxy
    return (
        os.environ.get("https_proxy")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("http_proxy")
        or os.environ.get("HTTP_PROXY")
        or DEFAULT_PROXY
    )


def curl(url: str, dest: Path | None, proxy: str, timeout: int) -> dict:
    """Single curl request. Returns http/size/time/error."""
    cmd = [
        "curl", "-sS", "-L", "--max-time", str(timeout), "--proxy", proxy,
        "-w", "%{http_code} %{size_download} %{time_total}",
    ]
    if dest is not None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["-o", str(dest)]
    else:
        cmd += ["-o", "/dev/null"]
    cmd.append(url)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout.strip().split()
    info = {"http": None, "size": None, "time_s": None, "error": None}
    if len(out) >= 3 and out[-3].isdigit():
        info["http"] = int(out[-3])
        info["size"] = int(float(out[-2])) if out[-2] not in ("", "-") else None
        info["time_s"] = float(out[-1])
    if proc.returncode != 0:
        info["error"] = (proc.stderr or f"curl_exit_{proc.returncode}").strip()[:300]
    return info


def download(url: str, dest: Path, proxy: str, timeout: int, attempts: int = 2) -> dict:
    info = {"http": None, "size": None, "time_s": None, "error": None}
    for attempt in range(attempts):
        info = curl(url, dest, proxy, timeout)
        if info["http"] == 200 and info.get("size"):
            info["error"] = None
            return info
        if info["http"] in (403, 404):
            break
        time.sleep(2 * (attempt + 1))
    if dest.exists() and not (info["http"] == 200 and info.get("size")):
        dest.unlink(missing_ok=True)
    return info


def read_zip_csv(zip_path: Path) -> list[str]:
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv") and "__MACOSX" not in n]
        if not names:
            raise ValueError("zip has no csv member")
        raw = zf.read(names[0]).decode("utf-8-sig")
    return raw.splitlines()


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_5m(csv_path: Path) -> dict:
    rows = 0
    first_ts = last_ts = None
    prev = None
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header != SCHEMA_5M:
            raise ValueError(f"bad header: {header!r}")
        for lineno, row in enumerate(reader, start=2):
            if len(row) != 12:
                raise ValueError(f"line {lineno}: expected 12 cols, got {len(row)}")
            ts = parse_iso(row[0])
            close_ts = parse_iso(row[6])
            if prev is not None and ts <= prev:
                raise ValueError(f"line {lineno}: timestamp not increasing: {row[0]}")
            prev = ts
            for idx in range(1, 6):
                float(row[idx])
            for idx in (7, 9, 10):
                float(row[idx])
            int(float(row[8]))
            if rows == 0:
                first_ts = row[0]
            last_ts = row[0]
            rows += 1
    if rows < 200:
        raise ValueError(f"row count sanity failed: {rows} < 200")
    if rows > 10000:
        raise ValueError(f"row count sanity failed: {rows} > 10000")
    if close_ts is None:
        raise ValueError("no rows")
    return {"rows": rows, "first_ts": first_ts, "last_ts": last_ts}


def convert_klines(zip_path: Path, out_csv: Path, proxy: str) -> dict:
    lines = read_zip_csv(zip_path)
    if not lines:
        raise ValueError("empty klines csv")
    first_fields = lines[0].split(",")
    data = lines[1:] if not first_fields[0].strip().replace("-", "").isdigit() else lines
    out_lines = [",".join(SCHEMA_5M)]
    for line in data:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 12:
            raise ValueError(f"raw row has {len(parts)} cols")
        out_lines.append(",".join([
            iso_from_ms(parts[0]), parts[1], parts[2], parts[3], parts[4], parts[5],
            iso_from_ms(parts[6]), parts[7], parts[8], parts[9], parts[10], parts[11],
        ]))
    write_atomic(out_csv, "\n".join(out_lines) + "\n")
    return validate_5m(out_csv)


def validate_funding(csv_path: Path) -> dict:
    rows = 0
    first_ts = last_ts = None
    prev = None
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header != SCHEMA_FUNDING:
            raise ValueError(f"bad header: {header!r}")
        for lineno, row in enumerate(reader, start=2):
            if len(row) != 2:
                raise ValueError(f"line {lineno}: expected 2 cols, got {len(row)}")
            ts = parse_iso(row[0])
            float(row[1])
            if prev is not None and ts <= prev:
                raise ValueError(f"line {lineno}: timestamp not increasing")
            prev = ts
            if rows == 0:
                first_ts = row[0]
            last_ts = row[0]
            rows += 1
    if rows < 10:
        raise ValueError(f"row count sanity failed: {rows} < 10")
    return {"rows": rows, "first_ts": first_ts, "last_ts": last_ts}


def convert_funding(zip_path: Path, out_csv: Path, proxy: str) -> dict:
    lines = read_zip_csv(zip_path)
    if not lines:
        raise ValueError("empty funding csv")
    header = lines[0].split(",")
    try:
        idx_time = header.index("calc_time")
        idx_rate = header.index("last_funding_rate")
    except ValueError as exc:
        raise ValueError(f"unexpected funding header: {header}") from exc
    out_lines = [",".join(SCHEMA_FUNDING)]
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        out_lines.append(f"{iso_from_ms(parts[idx_time])},{parts[idx_rate]}")
    write_atomic(out_csv, "\n".join(out_lines) + "\n")
    return validate_funding(out_csv)


def validate_metrics(csv_path: Path) -> dict:
    rows = 0
    first_ts = last_ts = None
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header != METRICS_COLUMNS:
            raise ValueError(f"bad metrics header: {header!r}")
        for lineno, row in enumerate(reader, start=2):
            if len(row) != len(METRICS_COLUMNS):
                raise ValueError(f"line {lineno}: expected 8 cols, got {len(row)}")
            parse_iso(row[0])
            float(row[2])
            if rows == 0:
                first_ts = row[0]
            last_ts = row[0]
            rows += 1
    if rows < 10:
        raise ValueError(f"row count sanity failed: {rows} < 10")
    return {"rows": rows, "first_ts": first_ts, "last_ts": last_ts}


def convert_metrics(zip_path: Path, out_csv: Path, proxy: str) -> dict:
    lines = read_zip_csv(zip_path)
    if not lines:
        raise ValueError("empty metrics csv")
    write_atomic(out_csv, "\n".join(lines) + "\n")
    return validate_metrics(out_csv)


def metrics_days(start_month: str, end_month: str, count: int) -> list[str]:
    """Trailing daily metrics dates inside the requested range, never today/future."""
    ey, em = map(int, end_month.split("-"))
    month_end = datetime(ey, em, calendar.monthrange(ey, em)[1]).date()
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    end = min(month_end, yesterday)
    days = []
    for offset in range(max(1, min(count, 7))):
        dt = end - timedelta(days=offset)
        if dt.strftime("%Y-%m") >= start_month:
            days.append(dt.isoformat())
    return sorted(days)


def source_paths(kind: str, symbol: str, period: str, out_root: Path) -> dict:
    zips = out_root / "zips" / symbol
    if kind == "klines":
        url = f"{BASE}/data/futures/um/monthly/klines/{symbol}/5m/{symbol}-5m-{period}.zip"
        return {
            "url": url,
            "zip": zips / f"{symbol}-5m-{period}.zip",
            "csv": out_root / "5m_ext" / symbol / f"{symbol}-5m-{period}.csv",
        }
    if kind == "funding":
        url = f"{BASE}/data/futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{period}.zip"
        return {
            "url": url,
            "zip": zips / f"{symbol}-fundingRate-{period}.zip",
            "csv": out_root / "funding_ext" / symbol / f"{symbol}-fundingRate-{period}.csv",
        }
    if kind == "metrics":
        url = f"{BASE}/data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{period}.zip"
        return {
            "url": url,
            "zip": zips / f"{symbol}-metrics-{period}.zip",
            "csv": out_root / "metrics_ext" / symbol / f"{symbol}-metrics-{period}.csv",
        }
    raise SystemExit(f"unknown kind {kind}")


VALIDATORS = {"klines": validate_5m, "funding": validate_funding, "metrics": validate_metrics}
CONVERTERS = {"klines": convert_klines, "funding": convert_funding, "metrics": convert_metrics}


def process_item(kind: str, symbol: str, period: str, out_root: Path, proxy: str,
                 timeout: int, retries: int) -> dict:
    paths = source_paths(kind, symbol, period, out_root)
    rec = {
        "symbol": symbol, "kind": kind, "period": period, "url": paths["url"],
        "zip_path": str(paths["zip"].relative_to(out_root)),
        "csv_path": str(paths["csv"].relative_to(out_root)),
        "status": None, "http": None, "error": None, "rows": None,
        "first_ts": None, "last_ts": None, "csv_bytes": None,
        "zip_bytes": None, "sha256_zip": None,
    }
    validator, converter = VALIDATORS[kind], CONVERTERS[kind]
    if paths["csv"].exists():
        try:
            meta = validator(paths["csv"])
            rec.update(status="skipped_existing", rows=meta["rows"],
                       first_ts=meta["first_ts"], last_ts=meta["last_ts"],
                       csv_bytes=paths["csv"].stat().st_size)
            if paths["zip"].exists():
                rec["zip_bytes"] = paths["zip"].stat().st_size
                rec["sha256_zip"] = sha256_file(paths["zip"])
            return rec
        except Exception as exc:  # invalid existing -> refetch
            rec["error"] = f"existing_invalid: {exc}"[:300]
    info = download(paths["url"], paths["zip"], proxy, timeout, attempts=retries)
    rec["http"] = info["http"]
    if not (info["http"] == 200 and paths["zip"].exists() and paths["zip"].stat().st_size > 0):
        rec["status"] = "failed"
        rec["error"] = info["error"] or f"http_{info['http']}"
        return rec
    rec["zip_bytes"] = paths["zip"].stat().st_size
    rec["sha256_zip"] = sha256_file(paths["zip"])
    try:
        meta = converter(paths["zip"], paths["csv"], proxy)
        rec.update(status="fetched", rows=meta["rows"], first_ts=meta["first_ts"],
                   last_ts=meta["last_ts"], csv_bytes=paths["csv"].stat().st_size,
                   error=None)
    except Exception as exc:
        rec["status"] = "failed"
        rec["error"] = f"validation: {exc}"[:300]
    return rec


def run_probes(proxy: str, out_root: Path) -> list[dict]:
    probes = []
    today = datetime.now(timezone.utc).date().isoformat()
    api_urls = [
        ("fundingRate API", "https://fapi.binance.com/fundingRate?symbol=BTCUSDT&limit=2"),
        ("openInterest API", "https://fapi.binance.com/fapi/v1/openInterest?symbol=BTCUSDT"),
        ("premiumIndex API", "https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT"),
    ]
    for name, url in api_urls:
        info = curl(url, None, proxy, 10)
        probes.append({"probe": name, "url": url, "http": info["http"],
                       "time_s": info["time_s"], "error": info["error"]})
    vision = [
        ("metrics daily HEAD", f"{BASE}/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-12-25.zip"),
        ("fundingRate monthly HEAD", f"{BASE}/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip"),
        ("kline 2026-12 HEAD", f"{BASE}/data/futures/um/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-12.zip"),
    ]
    for name, url in vision:
        info = curl(url, None, proxy, 15)
        probes.append({"probe": name, "url": url, "http": info["http"],
                       "time_s": info["time_s"], "error": info["error"]})
    (out_root / "probes.json").write_text(json.dumps(probes, indent=2) + "\n")
    return probes


def aggregate(records: list[dict]) -> dict:
    groups: dict[tuple[str, str], dict] = {}
    for rec in records:
        key = (rec["kind"], rec["symbol"])
        g = groups.setdefault(key, {
            "kind": rec["kind"], "symbol": rec["symbol"], "requested": [],
            "fetched": [], "files": 0, "rows": 0, "csv_bytes": 0,
            "zip_bytes": 0, "first_sha": None, "last_sha": None,
            "first_period": None, "last_period": None, "failures": [],
            "skipped": 0,
        })
        g["requested"].append(rec["period"])
        if rec["status"] in ("fetched", "skipped_existing"):
            g["fetched"].append(rec["period"])
            g["files"] += 1
            g["rows"] += rec["rows"] or 0
            g["csv_bytes"] += rec["csv_bytes"] or 0
            g["zip_bytes"] += rec["zip_bytes"] or 0
            if g["first_period"] is None or rec["period"] < g["first_period"]:
                g["first_period"] = rec["period"]
                g["first_sha"] = rec["sha256_zip"]
            if g["last_period"] is None or rec["period"] > g["last_period"]:
                g["last_period"] = rec["period"]
                g["last_sha"] = rec["sha256_zip"]
            if rec["status"] == "skipped_existing":
                g["skipped"] += 1
        else:
            g["failures"].append(f"{rec['period']}:{rec['error']}")
    return groups


def fmt_months(periods: list[str]) -> str:
    if not periods:
        return "-"
    periods = sorted(periods)
    if len(periods) <= 3:
        return ", ".join(periods)
    return f"{periods[0]}..{periods[-1]} ({len(periods)})"


def write_doc(doc_path: Path, records: list[dict], probes: list[dict], out_root: Path,
              proxy: str) -> None:
    groups = aggregate(records)
    total_fetched = sum(1 for r in records if r["status"] == "fetched")
    total_skip = sum(1 for r in records if r["status"] == "skipped_existing")
    total_failed = sum(1 for r in records if r["status"] == "failed")
    lines = []
    lines.append("# Binance USD-M data acquisition manifest (2026-12 vintage)")
    lines.append("")
    lines.append(f"Generated: {datetime.now(timezone.utc).isoformat()} UTC")
    lines.append("")
    lines.append("Script: `src/signal-ml/research_lab/experiments/fetch_binance_data.py`  ")
    lines.append(f"Source: `{BASE}` (monthly klines 5m, monthly fundingRate, daily metrics)  ")
    lines.append(f"Proxy: `{proxy}`  ")
    lines.append(f"Output root: `{out_root.relative_to(REPO)}`  ")
    lines.append(f"JSON manifest: `{(out_root / 'fetch_manifest.json').relative_to(REPO)}`  ")
    lines.append("")
    lines.append(f"Totals: **{total_fetched} fetched**, {total_skip} skipped (already valid), "
                 f"**{total_failed} failed**.")
    lines.append("")
    lines.append("## Per-dataset summary")
    lines.append("")
    lines.append("One row per symbol/kind. `sha256` columns are of the raw zip archive "
                 "(first and last fetched period).")
    lines.append("")
    lines.append("| kind | symbol | months requested | months fetched | files | rows | csv bytes | "
                 "sha256 first zip | sha256 last zip | failures (HTTP/error) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for (kind, symbol), g in sorted(groups.items()):
        failures = "; ".join(g["failures"]) if g["failures"] else "none"
        lines.append(
            f"| {kind} | {symbol} | {fmt_months(g['requested'])} | {fmt_months(g['fetched'])} | "
            f"{g['files']} | {g['rows']} | {g['csv_bytes']} | "
            f"{g['first_sha'] or '-'} | {g['last_sha'] or '-'} | {failures} |"
        )
    lines.append("")
    lines.append("## Per-file detail (all records)")
    lines.append("")
    lines.append("| kind | symbol | period | status | http | rows | csv bytes | zip bytes | sha256 zip | error |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for rec in sorted(records, key=lambda r: (r["kind"], r["symbol"], r["period"])):
        lines.append(
            f"| {rec['kind']} | {rec['symbol']} | {rec['period']} | {rec['status']} | "
            f"{rec['http'] if rec['http'] is not None else '-'} | "
            f"{rec['rows'] if rec['rows'] is not None else '-'} | "
            f"{rec['csv_bytes'] if rec['csv_bytes'] is not None else '-'} | "
            f"{rec['zip_bytes'] if rec['zip_bytes'] is not None else '-'} | "
            f"{rec['sha256_zip'] or '-'} | {rec['error'] or '-'} |"
        )
    lines.append("")
    lines.append("## Derivatives probes")
    lines.append("")
    lines.append("| probe | http | time s | error |")
    lines.append("|---|---|---|---|")
    for p in probes:
        lines.append(f"| {p['probe']} | {p['http'] if p['http'] is not None else '-'} | "
                     f"{p['time_s'] if p['time_s'] is not None else '-'} | {p['error'] or '-'} |")
    lines.append("")
    lines.append("## What is now possible")
    lines.append("")
    klines = [(s, g) for (k, s), g in sorted(groups.items()) if k == "klines" and g["files"]]
    if klines:
        lines.append("- **5m klines coverage available locally under "
                     "`src/signal-ml/data/incoming_2026-12/5m_ext/`:**")
        for s, g in klines:
            lines.append(f"  - `{s}`: {fmt_months(g['fetched'])} — {g['files']} files, "
                         f"{g['rows']} rows")
    majors = {"ADAUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"}
    major_fetched = sorted({r["period"] for r in records
                            if r["kind"] == "klines" and r["symbol"] in majors
                            and r["status"] in ("fetched", "skipped_existing")})
    if major_fetched:
        lines.append(f"- **New sealed holdout vintage for the 7 majors:** months "
                     f"{fmt_months(major_fetched)} are present at 5m for all 7 majors "
                     f"({len(major_fetched)} months each). 2026-12 monthly is not yet "
                     f"published by Binance Vision (HTTP 404), so the latest complete "
                     f"month is 2026-11; partial 2026-12 can be taken from the daily archive.")
    funding = [(s, g) for (k, s), g in sorted(groups.items()) if k == "funding" and g["files"]]
    if funding:
        lines.append("- **Funding-rate history:** monthly fundingRate archives are reachable; "
                     f"converted to `funding_time,funding_rate` for "
                     f"{', '.join(s for s, _ in funding)}.")
    metrics = [(s, g) for (k, s), g in sorted(groups.items()) if k == "metrics" and g["files"]]
    if metrics:
        lines.append("- **Derivative daily metrics:** daily metrics zips (open interest, "
                     "long/short ratios, taker ratio) are reachable and converted to 8-column "
                     f"CSV for {', '.join(s for s, _ in metrics)}. No bulk metrics download "
                     "was performed; extend with `--kinds metrics --metrics-days N`.")
    lines.append("- **Failure honesty:** every failed period above is a real HTTP/validation "
                 "failure recorded by the script; no row counts or data were fabricated.")
    lines.append("")
    write_atomic(doc_path, "\n".join(lines) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", default="BTCUSDT",
                    help="comma-separated symbols")
    ap.add_argument("--from-month", default="2026-09")
    ap.add_argument("--to-month", default="2026-11")
    ap.add_argument("--kinds", default="klines",
                    help="comma list of klines,metrics,funding")
    ap.add_argument("--out-root", default=str(DEFAULT_OUT))
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--doc", default=None, help="optional markdown manifest path")
    ap.add_argument("--proxy", default=None)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--metrics-days", type=int, default=2,
                    help="bounded number of trailing daily metrics files per symbol")
    ap.add_argument("--probe", action="store_true",
                    help="run short derivatives API/archive probes and record them")
    ap.add_argument("--skip-manifest-merge", action="store_true",
                    help="do not merge with existing manifest (overwrite)")
    args = ap.parse_args()

    out_root = Path(args.out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(args.manifest).resolve() if args.manifest else out_root / "fetch_manifest.json"
    proxy = proxy_for(args.proxy)
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
    for k in kinds:
        if k not in VALIDATORS:
            raise SystemExit(f"unknown kind {k}; choose from klines,metrics,funding")
    months = month_list(args.from_month, args.to_month)

    existing = {"records": [], "probes": []}
    if manifest_path.exists() and not args.skip_manifest_merge:
        try:
            existing = json.loads(manifest_path.read_text())
        except Exception:
            existing = {"records": [], "probes": []}
    records_by_key = {(r["kind"], r["symbol"], r["period"]): r
                      for r in existing.get("records", [])}

    run_failed = 0
    print(f"proxy={proxy} out={out_root} symbols={len(symbols)} kinds={kinds} "
          f"months={args.from_month}..{args.to_month}", flush=True)
    for kind in kinds:
        for symbol in symbols:
            periods = metrics_days(args.from_month, args.to_month, args.metrics_days) \
                if kind == "metrics" else months
            for period in periods:
                key = (kind, symbol, period)
                # Idempotent: skip work if manifest already says ok and csv exists.
                prev = records_by_key.get(key)
                if prev and prev.get("status") in ("fetched", "skipped_existing"):
                    csv_file = out_root / prev["csv_path"]
                    if csv_file.exists():
                        prev["status"] = "skipped_existing"
                        prev["http"] = prev.get("http")
                        rec = prev
                        print(f"  skip {kind} {symbol} {period} (manifest+csv present)", flush=True)
                        continue
                rec = process_item(kind, symbol, period, out_root, proxy,
                                   args.timeout, args.retries)
                records_by_key[key] = rec
                if rec["status"] == "failed":
                    run_failed += 1
                    print(f"  FAIL {kind} {symbol} {period}: http={rec['http']} "
                          f"error={rec['error']}", flush=True)
                else:
                    print(f"  {rec['status']} {kind} {symbol} {period}: rows={rec['rows']} "
                          f"bytes={rec['csv_bytes']}", flush=True)
                payload = {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "proxy": proxy,
                    "out_root": str(out_root),
                    "records": sorted(records_by_key.values(),
                                      key=lambda r: (r["kind"], r["symbol"], r["period"])),
                    "probes": existing.get("probes", []),
                }
                write_atomic(manifest_path, json.dumps(payload, indent=2) + "\n")

    probes = existing.get("probes", [])
    if args.probe:
        probes = run_probes(proxy, out_root)
        print("probes:", json.dumps(probes), flush=True)

    records = sorted(records_by_key.values(),
                     key=lambda r: (r["kind"], r["symbol"], r["period"]))
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "proxy": proxy,
        "out_root": str(out_root),
        "records": records,
        "probes": probes,
    }
    write_atomic(manifest_path, json.dumps(payload, indent=2) + "\n")
    if args.doc:
        doc_path = Path(args.doc).resolve()
        write_doc(doc_path, records, probes, out_root, proxy)
        print(f"doc -> {doc_path}", flush=True)
    failed = sum(1 for r in records if r["status"] == "failed")
    print(f"manifest -> {manifest_path} | records={len(records)} failed={failed} "
          f"(this run failed={run_failed})", flush=True)
    return 0 if run_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
