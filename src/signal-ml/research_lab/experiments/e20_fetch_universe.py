#!/usr/bin/env python3
"""E20 expanded-universe kline fetch (Binance USD-M Vision monthly archives).

Steps:
  1. Build U100 / U40 universes from Binance USD-M API (exchangeInfo TRADING
     PERPETUAL USDT joined with 24h quoteVolume), unioned with the 19 existing
     local symbols. Written to <data>/universe_100.json / universe_40.json.
  2. Download monthly kline zips 2021-12..2026-11:
       1m  on U40, 5m / 1h / 1d on U100
     via the data.binance.vision mirror (proxy via env vars). 16 workers,
     3 retries with backoff on 5xx/timeout, 404 = not listed (skipped), fully
     resumable via <data>/_state and <data>/_work.
  3. Convert per (tf, symbol) to <data>/klines/<tf>/<SYMBOL>.parquet:
     open_time int64 ms, OHLCV float64, sorted, deduped, strictly increasing,
     zstd. Intermediates are deleted once the symbol/tf is complete.
  4. Write <data>/fetch_summary.json and a markdown manifest.

Only pyarrow/pandas are needed for conversion (inside functions), so the
universe and manifest steps run on stdlib.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

FAPI = "https://fapi.binance.com"
VISION = "https://data.binance.vision/data/futures/um"

EXISTING_19 = [
    "ADAUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT",
    "XMRUSDT", "BRUSDT", "INITUSDT", "SKYAIUSDT", "HUSDT", "SQDUSDT", "ICNTUSDT",
    "IDOLUSDT", "TAGUSDT", "AKEUSDT", "BLESSUSDT", "HANAUSDT",
]

START_YM = (2021, 12)
END_YM = (2026, 11)
TF_UNIVERSE = {"1m": "U40", "5m": "U100", "1h": "U100", "1d": "U100"}
TF_STEP_MS = {"1m": 60_000, "5m": 300_000, "1h": 3_600_000, "1d": 86_400_000}
CSV_COLS = ["open_time", "open", "high", "low", "close", "volume"]


def months_range(start=START_YM, end=END_YM):
    out = []
    y, m = start
    while (y, m) <= end:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


MONTHS = months_range()


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_ms(ms):
    if ms is None:
        return "-"
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def atomic_write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def atomic_write_json(path: Path, obj):
    atomic_write_text(path, json.dumps(obj, indent=2, sort_keys=False) + "\n")


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #
def _urlopen(req: urllib.request.Request, timeout: int):
    return urllib.request.urlopen(req, timeout=timeout)


def http_get_json(url: str, timeout: int = 60, attempts: int = 3):
    last_err = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 e20-fetch"})
            with _urlopen(req, timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}"
            if e.code == 404:
                raise
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
        if attempt < attempts:
            time.sleep(min(2 ** attempt, 12))
    raise RuntimeError(f"GET {url} failed: {last_err}")


def http_get_to_file(url: str, dest: Path, timeout: int = 60, attempts: int = 3):
    """Return (status, error). 200 writes dest; 404 = not listed; retry 5xx/timeout."""
    last_err = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 e20-fetch"})
            with _urlopen(req, timeout) as resp:
                status = resp.status
                if status != 200:
                    last_err = f"HTTP {status}"
                    if 500 <= status < 600 or status == 429:
                        raise urllib.error.HTTPError(url, status, last_err, resp.headers, None)
                    return status, last_err
                part = dest.with_name(dest.name + ".part")
                with open(part, "wb") as out:
                    shutil.copyfileobj(resp, out, length=1 << 16)
                os.replace(part, dest)
                return 200, None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, None
            last_err = f"HTTP {e.code}"
            if e.code not in (429,) and not (500 <= e.code < 600):
                return e.code, last_err
        except Exception as e:  # timeouts, connection reset, incomplete read
            last_err = f"{type(e).__name__}: {e}"
        if attempt < attempts:
            time.sleep(min(2 ** attempt, 12))
    return 0, last_err or "unknown error"


def month_zip_url(sym: str, tf: str, month: str) -> str:
    q = urllib.parse.quote(sym, safe="")
    return f"{VISION}/monthly/klines/{q}/{tf}/{q}-{tf}-{month}.zip"


# --------------------------------------------------------------------------- #
# Universe
# --------------------------------------------------------------------------- #
def build_universe(data_dir: Path, refresh: bool = False):
    p100 = data_dir / "universe_100.json"
    p40 = data_dir / "universe_40.json"
    if p100.exists() and p40.exists() and not refresh:
        u100 = json.loads(p100.read_text())
        u40 = json.loads(p40.read_text())
        print(f"universe: reusing existing ({len(u100)} U100, {len(u40)} U40)", flush=True)
        return u100, u40

    print("universe: fetching exchangeInfo + ticker/24hr from Binance USD-M API", flush=True)
    info = http_get_json(f"{FAPI}/fapi/v1/exchangeInfo")
    tickers = http_get_json(f"{FAPI}/fapi/v1/ticker/24hr")
    vol = {}
    for t in tickers:
        try:
            vol[t["symbol"]] = float(t.get("quoteVolume") or 0.0)
        except Exception:
            vol[t["symbol"]] = 0.0

    trading = [
        s["symbol"] for s in info.get("symbols", [])
        if s.get("contractType") == "PERPETUAL"
        and s.get("quoteAsset") == "USDT"
        and s.get("status") == "TRADING"
    ]
    trading_set = set(trading)
    # Fallback quoteVolume from tickers for legacy symbols not TRADING anymore.
    ranked = sorted(
        ((sym, vol.get(sym, 0.0)) for sym in trading),
        key=lambda x: (-x[1], x[0]),
    )
    top100 = ranked[:100]
    top40 = ranked[:40]

    def union_with_existing(top, label):
        seen = set()
        out = []
        rank = 0
        for sym, qv in top:
            rank += 1
            seen.add(sym)
            out.append({"symbol": sym, "quoteVolume": float(qv), "rank": rank,
                        "existing": sym in EXISTING_19})
        missing = [s for s in EXISTING_19 if s not in seen]
        for sym in missing:
            out.append({
                "symbol": sym,
                "quoteVolume": float(vol.get(sym, 0.0)),
                "rank": None,
                "existing": True,
            })
        missing_api = [e["symbol"] for e in out if e["symbol"] not in trading_set]
        print(f"universe {label}: {len(out)} symbols "
              f"(top {len(top)} + {len(missing)} existing-added); "
              f"not TRADING/unknown on API: {missing_api}", flush=True)
        return out

    def normalize_order(entries):
        # keep top-N order then appended existing; stable and deterministic
        return entries

    u100 = normalize_order(union_with_existing(top100, "U100"))
    u40 = normalize_order(union_with_existing(top40, "U40"))

    data_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(p100, u100)
    atomic_write_json(p40, u40)
    print(f"universe: wrote {p100} ({len(u100)}) and {p40} ({len(u40)})", flush=True)
    return u100, u40


def load_universe(data_dir: Path, name: str):
    p = data_dir / f"universe_{name.replace('U', '')}.json"
    if not p.exists():
        raise SystemExit(f"missing universe file: {p}")
    entries = json.loads(p.read_text())
    return [e["symbol"] for e in entries]


# --------------------------------------------------------------------------- #
# Parsing / conversion
# --------------------------------------------------------------------------- #
def parse_open_time_series(s, pd, np):
    cleaned = s.astype("string").str.strip().str.strip('"').str.strip("'").str.strip()
    num_mask = cleaned.str.match(r"^\d+(?:\.\d+)?$", na=False)
    result = pd.Series(pd.NA, index=s.index, dtype="Int64")
    if num_mask.any():
        vals = pd.to_numeric(cleaned[num_mask], errors="coerce")
        mx = float(np.nanmax(np.abs(vals.to_numpy(dtype="float64")))) if len(vals) else 0.0
        if mx >= 1e16:       # ns
            vals = vals / 1_000_000
        elif mx >= 1e14:     # us
            vals = vals / 1_000
        elif mx >= 1e11:     # ms
            pass
        elif mx >= 1e8:      # s
            vals = vals * 1000
        result.loc[num_mask] = vals.round().astype("int64")
    other = ~num_mask & cleaned.notna()
    if other.any():
        dtv = pd.to_datetime(cleaned[other], utc=True, errors="coerce", format="mixed")
        ok = dtv.notna()
        if ok.any():
            ms = dtv[ok].astype("int64") // 1_000_000
            result.loc[ms.index] = ms.astype("int64")
    return result


def parse_zip_to_frame(zip_path: Path, pd):
    """Parse one 12-col kline zip into a DataFrame with open_time + OHLCV."""
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if not names:
            raise ValueError(f"no csv in {zip_path}")
        with zf.open(names[0]) as fh:
            payload = fh.read()
    text_head = payload[:4096].decode("utf-8", "replace").lstrip("\ufeff")
    first_line = text_head.splitlines()[0] if text_head else ""
    first_tok = first_line.split(",")[0].strip().strip('"').strip("'") if first_line else ""
    has_header = not bool(re.match(r"^\d", first_tok))

    df = pd.read_csv(
        io.BytesIO(payload),
        header=0 if has_header else None,
        usecols=[0, 1, 2, 3, 4, 5],
        names=None if has_header else CSV_COLS,
        dtype="string",
        on_bad_lines="skip",
    )
    if has_header:
        # Map whatever the header names are to our canonical first-six columns.
        cols = list(df.columns)
        if len(cols) < 6:
            return None
        df = df.iloc[:, :6]
        df.columns = CSV_COLS
    else:
        df.columns = CSV_COLS
    if df.empty:
        return None

    import numpy as np
    ts = parse_open_time_series(df["open_time"], pd, np)
    out = pd.DataFrame({"open_time": ts})
    for c in ["open", "high", "low", "close", "volume"]:
        out[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    out = out.dropna(subset=["open", "high", "low", "close", "volume", "open_time"])
    out["open_time"] = out["open_time"].astype("int64")
    return out


def convert_symbol(tf: str, sym: str, zip_labels, work_dir: Path, out_path: Path):
    """Parse available zips, sort/dedupe/assert, write zstd parquet."""
    import numpy as np
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq

    frames = []
    parse_errors = []
    for label in zip_labels:
        zp = work_dir / f"{label}.zip"
        if not zp.exists() or zp.stat().st_size == 0:
            continue
        try:
            f = parse_zip_to_frame(zp, pd)
            if f is not None and len(f):
                frames.append(f)
        except Exception as e:
            parse_errors.append({"label": label, "error": f"{type(e).__name__}: {e}"})

    if not frames:
        return {"rows": 0, "first_ms": None, "last_ms": None, "gaps": 0,
                "parse_errors": parse_errors, "bytes": 0}

    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values("open_time", kind="mergesort")
    df = df.drop_duplicates(subset=["open_time"], keep="first").reset_index(drop=True)

    ts = df["open_time"].to_numpy(dtype=np.int64)
    if len(ts) > 1 and not bool(np.all(np.diff(ts) > 0)):
        raise AssertionError(f"timestamps not strictly increasing: {out_path}")

    table = pa.table({
        "open_time": pa.array(ts, type=pa.int64()),
        "open": pa.array(df["open"].to_numpy(dtype=np.float64), type=pa.float64()),
        "high": pa.array(df["high"].to_numpy(dtype=np.float64), type=pa.float64()),
        "low": pa.array(df["low"].to_numpy(dtype=np.float64), type=pa.float64()),
        "close": pa.array(df["close"].to_numpy(dtype=np.float64), type=pa.float64()),
        "volume": pa.array(df["volume"].to_numpy(dtype=np.float64), type=pa.float64()),
    })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, out_path)

    step = TF_STEP_MS[tf]
    gaps = int((int(ts[-1]) - int(ts[0])) // step + 1 - len(ts))
    return {
        "rows": int(len(ts)),
        "first_ms": int(ts[0]),
        "last_ms": int(ts[-1]),
        "gaps": gaps,
        "parse_errors": parse_errors,
        "bytes": out_path.stat().st_size,
    }


# --------------------------------------------------------------------------- #
# Fetch pipeline
# --------------------------------------------------------------------------- #
class Fetcher:
    def __init__(self, data_dir: Path, workers: int, budget_minutes: float):
        self.data_dir = data_dir
        self.workers = workers
        self.start = time.time()
        self.deadline = self.start + budget_minutes * 60.0
        self.budget_minutes = budget_minutes
        self.stop_event = threading.Event()
        self.state_dir = data_dir / "_state"
        self.tasks_state_dir = self.state_dir / "tasks"
        self.work_root = data_dir / "_work"
        self.klines_dir = data_dir / "klines"
        self.tasks_state_dir.mkdir(parents=True, exist_ok=True)
        self.work_root.mkdir(parents=True, exist_ok=True)
        self.klines_dir.mkdir(parents=True, exist_ok=True)

    def task_state_path(self, tf: str, sym: str) -> Path:
        return self.tasks_state_dir / f"{tf}_{sym}.json"

    def out_path(self, tf: str, sym: str) -> Path:
        return self.klines_dir / tf / f"{sym}.parquet"

    def work_dir(self, tf: str, sym: str) -> Path:
        return self.work_root / tf / sym

    def load_state(self, tf: str, sym: str):
        p = self.task_state_path(tf, sym)
        if p.exists():
            try:
                return json.loads(p.read_text())
            except Exception:
                return None
        return None

    def run_task(self, tf: str, sym: str, universe_name: str):
        out_path = self.out_path(tf, sym)
        old = self.load_state(tf, sym) or {}
        if old.get("status") == "complete" and old.get("rows", 0) > 0 and out_path.exists():
            return old
        if old.get("status") == "empty" and old.get("rows", 0) == 0 and old.get("http_404", 0) == len(MONTHS):
            return old

        work = self.work_dir(tf, sym)
        work.mkdir(parents=True, exist_ok=True)

        missing_404 = list(old.get("missing_404", []))
        known404 = set(missing_404)
        errors = []
        uploaded_labels = []  # labels available as zips now (fetched or reused)
        skipped_budget = []

        for label in MONTHS:
            zp = work / f"{label}.zip"
            if label in known404:
                continue
            if zp.exists() and zp.stat().st_size > 0:
                uploaded_labels.append(label)
                continue
            if self.stop_event.is_set() or time.time() >= self.deadline:
                self.stop_event.set()
                skipped_budget.append(label)
                continue
            url = month_zip_url(sym, tf, label)
            status, err = http_get_to_file(url, zp)
            if status == 200:
                uploaded_labels.append(label)
            elif status == 404:
                missing_404.append(label)
                known404.add(label)
            else:
                errors.append({"label": label, "error": err})

        # persist per-file progress before conversion so a crash costs nothing
        progress = {
            "tf": tf, "symbol": sym, "universe": universe_name,
            "status": "in_progress", "http_404": len(missing_404),
            "missing_404": sorted(missing_404),
            "skipped_budget": skipped_budget,
            "errors": errors, "requested_files": len(MONTHS),
            "updated_at_utc": now_utc(),
        }
        atomic_write_json(self.task_state_path(tf, sym), progress)

        labels_to_parse = [l for l in MONTHS if (work / f"{l}.zip").exists()]
        conv = convert_symbol(tf, sym, labels_to_parse, work, out_path)

        partial = bool(skipped_budget or errors or conv["parse_errors"])
        status = "partial" if partial else ("complete" if conv["rows"] > 0 else "empty")
        result = {
            "tf": tf,
            "symbol": sym,
            "universe": universe_name,
            "status": status,
            "requested_files": len(MONTHS),
            "fetched_files": len(uploaded_labels),
            "http_200": len(uploaded_labels),
            "http_404": len(missing_404),
            "missing_404": sorted(missing_404),
            "skipped_budget": skipped_budget,
            "errors": errors,
            "parse_errors": conv["parse_errors"],
            "rows": conv["rows"],
            "first_ms": conv["first_ms"],
            "last_ms": conv["last_ms"],
            "gaps": conv["gaps"],
            "parquet_bytes": conv["bytes"],
            "parquet": str(out_path),
            "updated_at_utc": now_utc(),
        }
        atomic_write_json(self.task_state_path(tf, sym), result)
        if status in ("complete", "empty"):
            shutil.rmtree(work, ignore_errors=True)
        return result

    def build_tasks(self):
        u40 = load_universe(self.data_dir, "U40")
        u100 = load_universe(self.data_dir, "U100")
        tasks = []
        for tf in ["1m", "5m", "1h", "1d"]:
            uname = TF_UNIVERSE[tf]
            syms = u40 if uname == "U40" else u100
            for sym in syms:
                tasks.append((tf, sym, uname))
        return tasks

    def run(self):
        tasks = self.build_tasks()
        total = len(tasks)
        print(f"fetch: {total} symbol-tasks, {len(MONTHS)} months each, "
              f"{self.workers} workers, budget {self.budget_minutes} min", flush=True)
        results = []
        done = 0
        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            futs = {ex.submit(self.run_task, tf, sym, uni): (tf, sym)
                    for tf, sym, uni in tasks}
            for fut in as_completed(futs):
                tf, sym = futs[fut]
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"tf": tf, "symbol": sym, "status": "failed",
                           "error": f"{type(e).__name__}: {e}"}
                results.append(res)
                done += 1
                if done % 10 == 0 or done == total:
                    print(f"[{done}/{total}] {tf} {sym}: {res.get('status')} "
                          f"rows={res.get('rows', '?')} 404={res.get('http_404', '?')} "
                          f"elapsed={time.time() - self.start:.0f}s", flush=True)
        run_meta = {
            "started_at_utc": dt.datetime.fromtimestamp(self.start, dt.timezone.utc).isoformat(),
            "finished_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "elapsed_seconds": round(time.time() - self.start, 1),
            "budget_minutes": self.budget_minutes,
            "budget_exhausted": self.stop_event.is_set() or time.time() >= self.deadline,
            "workers": self.workers,
            "tasks": total,
        }
        atomic_write_json(self.state_dir / "run.json", run_meta)
        return results


# --------------------------------------------------------------------------- #
# Summary + manifest
# --------------------------------------------------------------------------- #
def compress_labels(labels):
    """Compress sorted YYYY-MM labels into ranges."""
    if not labels:
        return ""
    labs = sorted(set(labels))
    out = []
    start = prev = labs[0]
    for cur in labs[1:]:
        y1, m1 = map(int, prev.split("-"))
        y2, m2 = map(int, cur.split("-"))
        nxt = (y1 + (1 if m1 == 12 else 0), 1 if m1 == 12 else m1 + 1)
        if (y2, m2) == nxt:
            prev = cur
            continue
        out.append(start if start == prev else f"{start}..{prev}")
        start = prev = cur
    out.append(start if start == prev else f"{start}..{prev}")
    return ", ".join(out)


def build_summary(data_dir: Path):
    p100 = data_dir / "universe_100.json"
    p40 = data_dir / "universe_40.json"
    u100 = json.loads(p100.read_text()) if p100.exists() else []
    u40 = json.loads(p40.read_text()) if p40.exists() else []
    run_meta = {}
    rp = data_dir / "_state/run.json"
    if rp.exists():
        try:
            run_meta = json.loads(rp.read_text())
        except Exception:
            run_meta = {}

    universes = {}
    for name, entries in (("U100", u100), ("U40", u40)):
        universes[name] = {
            "count": len(entries),
            "symbols": [e["symbol"] for e in entries],
            "entries": entries,
        }

    summary = {
        "generated_at_utc": now_utc(),
        "data_dir": str(data_dir),
        "range": {"start_month": MONTHS[0], "end_month": MONTHS[-1], "months": len(MONTHS)},
        "url_pattern": "https://data.binance.vision/data/futures/um/monthly/klines/"
                       "{SYMBOL}/{TF}/{SYMBOL}-{TF}-{YYYY-MM}.zip",
        "run": run_meta,
        "universes": {k: {"count": v["count"], "symbols": v["symbols"]}
                      for k, v in universes.items()},
        "timeframes": {},
    }

    task_dir = data_dir / "_state/tasks"
    states = {}
    if task_dir.exists():
        for p in sorted(task_dir.glob("*.json")):
            try:
                s = json.loads(p.read_text())
                states[(s.get("tf"), s.get("symbol"))] = s
            except Exception:
                continue

    for tf, uname in TF_UNIVERSE.items():
        entries = universes[uname]["entries"]
        syms = [e["symbol"] for e in entries]
        per_symbol = {}
        requested_files = len(syms) * len(MONTHS)
        total_200 = total_404 = 0
        total_rows = 0
        total_errors = 0
        skipped_404 = {}
        skipped_budget = {}
        error_list = []
        rows_list = []
        firsts, lasts = [], []
        gaps_total = 0
        syms_with_data = 0

        parquet_dir = data_dir / "klines" / tf
        actual_files = list(parquet_dir.glob("*.parquet")) if parquet_dir.exists() else []
        actual_bytes = sum(f.stat().st_size for f in actual_files)

        for sym in syms:
            st = states.get((tf, sym), {})
            rows = int(st.get("rows", 0) or 0)
            b = int(st.get("parquet_bytes", 0) or 0)
            n200 = int(st.get("http_200", 0) or 0)
            n404 = int(st.get("http_404", 0) or 0)
            errs = st.get("errors", []) or []
            perrs = st.get("parse_errors", []) or []
            m404 = st.get("missing_404", []) or []
            sbud = st.get("skipped_budget", []) or []
            total_200 += n200
            total_404 += n404
            total_rows += rows
            total_errors += len(errs) + len(perrs)
            rows_list.append(rows)
            gaps_total += int(st.get("gaps", 0) or 0)
            if rows > 0:
                syms_with_data += 1
                if st.get("first_ms") is not None:
                    firsts.append(st["first_ms"])
                if st.get("last_ms") is not None:
                    lasts.append(st["last_ms"])
            if m404:
                skipped_404[sym] = sorted(m404)
            if sbud:
                skipped_budget[sym] = sbud
            if errs or perrs:
                error_list.append({"symbol": sym, "errors": errs, "parse_errors": perrs})
            per_symbol[sym] = {
                "status": st.get("status", "missing"),
                "rows": rows,
                "first_ms": st.get("first_ms"),
                "last_ms": st.get("last_ms"),
                "first_utc": iso_ms(st.get("first_ms")),
                "last_utc": iso_ms(st.get("last_ms")),
                "bytes": b,
                "http_200": n200,
                "http_404": n404,
                "missing_404": sorted(m404),
                "skipped_budget": sbud,
                "gaps": int(st.get("gaps", 0) or 0),
                "errors": errs,
                "parse_errors": perrs,
            }

        resolved_files = total_200 + total_404
        tf_summary = {
            "universe": uname,
            "symbols_requested": len(syms),
            "symbols_with_parquet": len(actual_files),
            "symbols_with_rows": syms_with_data,
            "total_rows": total_rows,
            "rows_min_per_symbol": min(rows_list) if rows_list else 0,
            "rows_median_per_symbol": statistics.median(rows_list) if rows_list else 0,
            "rows_max_per_symbol": max(rows_list) if rows_list else 0,
            "first_ts_ms": min(firsts) if firsts else None,
            "last_ts_ms": max(lasts) if lasts else None,
            "first_ts_utc": iso_ms(min(firsts)) if firsts else None,
            "last_ts_utc": iso_ms(max(lasts)) if lasts else None,
            "bytes": actual_bytes,
            "requested_symbol_months": requested_files,
            "http_200": total_200,
            "http_404": total_404,
            "http_200_share": round(total_200 / requested_files, 6) if requested_files else 0.0,
            "http_404_share": round(total_404 / requested_files, 6) if requested_files else 0.0,
            "resolved_share": round(resolved_files / requested_files, 6) if requested_files else 0.0,
            "errors_total": total_errors,
            "errors": error_list,
            "skipped_404": skipped_404,
            "skipped_budget": skipped_budget,
            "gaps_total": gaps_total,
            "per_symbol": per_symbol,
        }
        summary["timeframes"][tf] = tf_summary

    return summary


def render_manifest(summary):
    lines = []
    lines.append("# E20 expanded-universe data manifest\n\n")
    lines.append(f"Generated (UTC): {summary.get('generated_at_utc')}\n\n")
    lines.append(
        "Binance USD-M perpetual futures monthly kline archives from "
        "`data.binance.vision` (fetched through the workstation proxy), ranged "
        f"`{summary['range']['start_month']}` .. `{summary['range']['end_month']}` "
        f"({summary['range']['months']} monthly files per symbol/timeframe), converted to "
        "per-symbol parquet (`open_time` int64 ms UTC, OHLCV float64, sorted, "
        "deduplicated, strictly increasing, zstd).\n\n"
    )
    run = summary.get("run") or {}
    if run:
        lines.append(
            f"- Fetch run: {run.get('started_at_utc')} -> {run.get('finished_at_utc')} "
            f"({run.get('elapsed_seconds')}s, budget {run.get('budget_minutes')} min, "
            f"{run.get('workers')} workers, budget_exhausted={run.get('budget_exhausted')})\n"
        )
    lines.append("- Universes (top quoteVolume UNION 19 existing symbols): "
                 f"U100={summary['universes']['U100']['count']}, "
                 f"U40={summary['universes']['U40']['count']}\n")
    lines.append("- Download mapping: 1m on U40; 5m, 1h, 1d on U100.\n")
    lines.append("- Destination: `/var/cs/data/e20/klines/<tf>/<SYMBOL>.parquet`; "
                 "summary: `/var/cs/data/e20/fetch_summary.json`.\n\n")

    lines.append("## Timeframe summary\n\n")
    lines.append("| tf | universe | symbols | with parquet | requested symbol-months | 200 | 404 | "
                 "200% | rows total | rows min/med/max | first ts (UTC) | last ts (UTC) | bytes | gaps |\n")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|\n")
    for tf in ["1m", "5m", "1h", "1d"]:
        s = summary["timeframes"][tf]
        lines.append(
            f"| {tf} | {s['universe']} | {s['symbols_requested']} | {s['symbols_with_parquet']} | "
            f"{s['requested_symbol_months']} | {s['http_200']} | {s['http_404']} | "
            f"{100 * s['http_200_share']:.2f}% | {s['total_rows']:,} | "
            f"{s['rows_min_per_symbol']:,} / {int(s['rows_median_per_symbol']):,} / "
            f"{s['rows_max_per_symbol']:,} | {s['first_ts_utc'] or '-'} | "
            f"{s['last_ts_utc'] or '-'} | {s['bytes']:,} | {s['gaps_total']:,} |\n"
        )

    lines.append("\n## Per-timeframe detail\n")
    for tf in ["1m", "5m", "1h", "1d"]:
        s = summary["timeframes"][tf]
        lines.append(f"\n### {tf} (universe {s['universe']})\n\n")
        lines.append(
            f"- Symbols requested: {s['symbols_requested']} | parquet files: "
            f"{s['symbols_with_parquet']} | with rows: {s['symbols_with_rows']}\n"
        )
        lines.append(
            f"- Requested symbol-months: {s['requested_symbol_months']} | HTTP 200: "
            f"{s['http_200']} ({100 * s['http_200_share']:.2f}%) | HTTP 404: {s['http_404']} "
            f"({100 * s['http_404_share']:.2f}%) | resolved: {100 * s['resolved_share']:.2f}% | "
            f"errors: {s['errors_total']}\n"
        )
        lines.append(
            f"- Rows per symbol: min {s['rows_min_per_symbol']:,} | median "
            f"{int(s['rows_median_per_symbol']):,} | max {s['rows_max_per_symbol']:,} | total "
            f"{s['total_rows']:,}\n"
        )
        lines.append(
            f"- Date range across symbols: {s['first_ts_utc'] or '-'} .. "
            f"{s['last_ts_utc'] or '-'} | total gaps: {s['gaps_total']:,}\n"
        )
        lines.append(f"- Total parquet bytes: {s['bytes']:,} ({s['bytes'] / 1e6:.2f} MB)\n")

        lines.append("\n#### 404 (not listed) months\n\n")
        sk = s.get("skipped_404") or {}
        if not sk:
            lines.append("None.\n")
        else:
            for sym, months in sorted(sk.items()):
                lines.append(f"- **{sym}** ({len(months)}): {compress_labels(months)}\n")

        sb = s.get("skipped_budget") or {}
        if sb:
            lines.append("\n#### Budget-skipped months\n\n")
            for sym, months in sorted(sb.items()):
                lines.append(f"- **{sym}** ({len(months)}): {compress_labels(months)}\n")

        errs = s.get("errors") or []
        lines.append("\n#### Errors\n\n")
        if not errs:
            lines.append("None.\n")
        else:
            for e in errs:
                lines.append(f"- {e}\n")

        lines.append("\n#### Per-symbol coverage\n\n")
        lines.append("| symbol | status | requested | 200 | 404 | rows | first (UTC) | last (UTC) | "
                     "gaps | bytes |\n|---|---|---:|---:|---:|---:|---|---|---:|---:|\n")
        for sym, ps in s["per_symbol"].items():
            lines.append(
                f"| {sym} | {ps['status']} | {summary['range']['months']} | {ps['http_200']} | "
                f"{ps['http_404']} | {ps['rows']:,} | {ps['first_utc']} | {ps['last_utc']} | "
                f"{ps['gaps']} | {ps['bytes']:,} |\n"
            )

    lines.append("\n## Notes\n\n")
    lines.append("- HTTP 404 means the monthly archive is not listed on Binance Vision "
                 "(typically months before a symbol was listed, or future/unpublished months).\n")
    lines.append("- `gaps` counts missing expected bars within each symbol's first..last range "
                 "(exchange downtime, maintenance, or sparse trading days).\n")
    lines.append("- Per-symbol data is built only from months whose zip returned HTTP 200; "
                 "the list of 404 months per symbol is in `fetch_summary.json` "
                 "(`timeframes.<tf>.skipped_404`).\n")
    return "".join(lines)


def main():
    ap = argparse.ArgumentParser(description="E20 Binance USD-M kline fetch -> parquet")
    ap.add_argument("--data-dir", default="/var/cs/data/e20")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--budget-minutes", type=float, default=85.0)
    ap.add_argument("--refresh-universe", action="store_true")
    ap.add_argument("--universe-only", action="store_true")
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--fetch-only", action="store_true")
    ap.add_argument("--manifest-out", default="")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)

    if args.summary_only:
        summary = build_summary(data_dir)
        atomic_write_json(data_dir / "fetch_summary.json", summary)
        if args.manifest_out:
            atomic_write_text(Path(args.manifest_out), render_manifest(summary))
        print(f"summary written: {data_dir / 'fetch_summary.json'}", flush=True)
        return

    build_universe(data_dir, refresh=args.refresh_universe)
    if args.universe_only:
        return

    fetcher = Fetcher(data_dir, args.workers, args.budget_minutes)
    results = fetcher.run()
    failed = [r for r in results if r.get("status") == "failed"]
    if failed:
        print(f"failed tasks: {len(failed)}", flush=True)

    if not args.fetch_only:
        summary = build_summary(data_dir)
        atomic_write_json(data_dir / "fetch_summary.json", summary)
        if args.manifest_out:
            atomic_write_text(Path(args.manifest_out), render_manifest(summary))
        print(f"summary written: {data_dir / 'fetch_summary.json'}", flush=True)


if __name__ == "__main__":
    main()
