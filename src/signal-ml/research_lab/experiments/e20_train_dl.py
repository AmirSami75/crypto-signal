#!/usr/bin/env python3
"""E20 deep-learning training kit on panels under /var/cs/data/e20/panels.

Panels: /var/cs/data/e20/panels/<TF>/<SYM>.npz with arrays
  ts int64[N], X float16[N,36], close/atr/cost_atr float32[N],
  label_long/label_short int8[N] (1 TP, -1 SL, 0 timeout, -2 unresolved),
  r_gross_long/short, r_net_long/short float32[N],
  exit_bar_long/short int32[N].

Input encoding (model layout [B, 37, L=64]):
  channels 0..35 = standardized features X[t-63..t] transposed from [64, 36];
  channel 36    = direction indicator broadcast over all 64 bars:
                  +1 for the long side, -1 for the short side.
  Each bar yields up to two samples: (bar, long) and (bar, short), each with its
  own 3-class target from label_long/label_short.  label -1 -> class 0 (SL),
  0 -> class 1 (timeout), +1 -> class 2 (TP); rows where that side's label is
  -2, or t < 63, are skipped.

Splits strictly by ts (ns): dev < 2025-07-01T00:00Z, reuse 2025-07-01..2026-03-01,
holdout >= 2026-03-01 (overridable from feature_columns.json if it defines cuts).

Models: --model tcn (causal dilated residual TCN, 4 blocks, 64 ch, k=3,
dilations 1/2/4/8, dropout 0.1), --model inception (3 InceptionTime modules,
bottleneck 32, kernels 9/19/39, max-pool branch, residual, GAP), --model mlp
(mean-pool window -> MLP baseline).

Training: AdamW lr 3e-4 wd 1e-4, 200-step warmup + cosine, grad clip 1.0,
batch 512, 8 CPU threads, early stopping on reuse log-loss, best checkpoint.
Holdout evaluation after training: p_TP(side) >= p_star = (1+cost_atr)/3,
sequential non-overlap per symbol via exit_bar, day-block bootstrap LB95 (2.5%).

Writes only under the run directory (default /var/cs/runs/e20_<tf>_<model>).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import time
from datetime import datetime, timezone

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.tensorboard import SummaryWriter

DAY_NS = 86_400 * 1_000_000_000
TP_CLASS = 2
SEED = 20261228
N_BOOT = 2000

EPOCH_CAPS = {
    "1d": 30, "12h": 30, "8h": 30, "6h": 30, "4h": 30, "2h": 25,
    "1h": 25, "30m": 20, "15m": 20, "5m": 20, "3m": 20, "1m": 20,
}

DEFAULT_DEV_END = "2025-07-01T00:00:00Z"
DEFAULT_REUSE_END = "2026-03-01T00:00:00Z"


# ----------------------------------------------------------------------------
# helpers: time, splits, metrics
# ----------------------------------------------------------------------------
def iso_to_ns(s: str) -> int:
    s = str(s).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1_000_000_000)


def ts_multiplier(ts: np.ndarray) -> int:
    if len(ts) == 0:
        return 1
    m = int(np.max(np.abs(ts)))
    if m > 10**17:
        return 1          # ns
    if m > 10**14:
        return 1_000      # us -> ns
    if m > 10**11:
        return 1_000_000  # ms -> ns
    return 1_000_000_000  # s -> ns


def bar_ns_of(tf: str) -> int:
    m = re.fullmatch(r"(\d+)([mhd])", tf)
    if not m:
        raise ValueError(f"bad tf {tf}")
    n, u = int(m.group(1)), m.group(2)
    sec = n * {"m": 60, "h": 3600, "d": 86400}[u]
    return sec * 1_000_000_000


def find_split_cuts(panel_dir: str):
    """Look for optional split cut info in feature_columns.json; return (dev_end, reuse_end)."""
    path = os.path.join(panel_dir, "feature_columns.json")
    dev_end, reuse_end = DEFAULT_DEV_END, DEFAULT_REUSE_END
    if not os.path.exists(path):
        return dev_end, reuse_end, {}
    try:
        with open(path) as f:
            meta = json.load(f)
    except Exception as e:
        print(f"[warn] could not parse {path}: {e}", flush=True)
        return dev_end, reuse_end, {}

    iso_re = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?")

    def walk(obj, key_hint=""):
        nonlocal dev_end, reuse_end
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = (key_hint + "." + str(k)).lower()
                if isinstance(v, str) and iso_re.search(v):
                    isos = iso_re.findall(v)
                    if "dev" in kl:
                        dev_end = isos[-1]
                    elif "reuse" in kl:
                        if len(isos) >= 2:
                            dev_end = isos[0]
                            reuse_end = isos[-1]
                        elif "end" in kl:
                            reuse_end = isos[-1]
                        elif "start" in kl:
                            dev_end = isos[-1]
                    elif "holdout" in kl:
                        reuse_end = isos[0]
                        if "end" in kl and len(isos) >= 2:
                            pass
                else:
                    walk(v, kl)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, key_hint)
    walk(meta)
    return dev_end, reuse_end, meta


def ece_equal_width(p: np.ndarray, y: np.ndarray, n_bins: int = 15) -> float:
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = len(p)
    if n == 0:
        return float("nan")
    bins = np.minimum((p * n_bins).astype(np.int64), n_bins - 1)
    ece = 0.0
    for k in range(n_bins):
        mask = bins == k
        cnt = int(mask.sum())
        if cnt:
            ece += cnt / n * abs(float(p[mask].mean()) - float(y[mask].mean()))
    return float(ece)


def summarize_trades(r: np.ndarray, trade_day: np.ndarray, day_min: int, day_max: int) -> dict:
    n = len(r)
    if n == 0:
        return {"trades": 0, "win_rate": None, "mean_net_r": None, "profit_factor": None,
                "total_net_r": 0.0, "lb95": None}
    pos = float(r[r > 0].sum())
    neg = float(r[r < 0].sum())
    if neg < 0:
        pf = pos / abs(neg)
    else:
        pf = float("inf") if pos > 0 else None
    n_days = int(day_max - day_min + 1)
    if n_days <= 0:
        n_days = 1
    sums = np.zeros(n_days, dtype=np.float64)
    cnts = np.zeros(n_days, dtype=np.int64)
    di = np.clip(trade_day - day_min, 0, n_days - 1)
    np.add.at(sums, di, r)
    np.add.at(cnts, di, 1)
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, n_days, size=(N_BOOT, n_days))
    boot_sums = sums[pick].sum(axis=1)
    boot_cnts = cnts[pick].sum(axis=1)
    valid = boot_cnts > 0
    lb = float(np.percentile(boot_sums[valid] / boot_cnts[valid], 2.5)) if valid.any() else None
    return {
        "trades": int(n),
        "win_rate": float((r > 0).mean()),
        "mean_net_r": float(r.mean()),
        "profit_factor": pf,
        "total_net_r": float(r.sum()),
        "lb95": lb,
    }


# ----------------------------------------------------------------------------
# dataset
# ----------------------------------------------------------------------------
class PanelDataset:
    def __init__(self, panels_dir, tf, max_symbols=None, verbose=True):
        self.tf = tf
        self.bar_ns = bar_ns_of(tf)
        panel_dir = os.path.join(panels_dir, tf)
        self.dev_end_s, self.reuse_end_s, meta = find_split_cuts(panels_dir)
        self.dev_end = iso_to_ns(self.dev_end_s)
        self.reuse_end = iso_to_ns(self.reuse_end_s)
        files = sorted(glob.glob(os.path.join(panel_dir, "*.npz")))
        if not files:
            raise FileNotFoundError(f"no panels in {panel_dir}")
        if max_symbols:
            files = files[:max_symbols]
        self.files = files
        self.symbols = [os.path.splitext(os.path.basename(f))[0] for f in files]
        if verbose:
            print(f"[data] tf={tf} symbols={len(files)} dev_end={self.dev_end_s} "
                  f"reuse_end={self.reuse_end_s} meta_keys={list(meta)[:6]}", flush=True)

        # Pass 1: dev standardisation stats on raw features.
        F = None
        s1 = None
        s2 = None
        cnt = 0
        for f in files:
            with np.load(f, allow_pickle=False) as z:
                ts = z["ts"].astype(np.int64)
                ts_ns = ts * ts_multiplier(ts)
                X = z["X"]
                F = X.shape[1]
                if s1 is None:
                    s1 = np.zeros(F, dtype=np.float64)
                    s2 = np.zeros(F, dtype=np.float64)
                mask = ts_ns < self.dev_end
                if mask.any():
                    Xd = np.nan_to_num(X[mask].astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
                    s1 += Xd.sum(0, dtype=np.float64)
                    s2 += (Xd.astype(np.float64) ** 2).sum(0)
                    cnt += len(Xd)
        if cnt == 0:
            raise RuntimeError("no dev rows for feature standardization")
        self.n_feat = F
        self.mu = (s1 / cnt).astype(np.float32)
        sd = np.sqrt(np.maximum(s2 / cnt - (s1 / cnt) ** 2, 0.0))
        sd[sd < 1e-8] = 1.0
        self.sd = sd.astype(np.float32)

        # Pass 2: load arrays, normalize, concatenate globally.
        X_list, ts_ns_list, label_l_list, label_s_list = [], [], [], []
        cost_list, rnl_list, rns_list, exl_list, exs_list = [], [], [], [], []
        self.sym_slice = {}  # symbol -> (start, end) in global row space
        off = 0
        for sym, f in zip(self.symbols, files):
            with np.load(f, allow_pickle=False) as z:
                keys = set(z.files)
                ts = z["ts"].astype(np.int64)
                m = ts_multiplier(ts)
                ts_ns = ts * m
                X = np.nan_to_num(z["X"].astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
                Xn = np.clip((X - self.mu) / self.sd, -10.0, 10.0).astype(np.float16)
                n = len(ts_ns)
                X_list.append(Xn)
                ts_ns_list.append(ts_ns)
                label_l_list.append(z["label_long"].astype(np.int8))
                label_s_list.append(z["label_short"].astype(np.int8))
                cost_list.append(z["cost_atr"].astype(np.float32) if "cost_atr" in keys
                                 else np.full(n, 0.14, dtype=np.float32))
                rnl_list.append(z["r_net_long"].astype(np.float32))
                rns_list.append(z["r_net_short"].astype(np.float32))
                exl_list.append(z["exit_bar_long"].astype(np.int32))
                exs_list.append(z["exit_bar_short"].astype(np.int32))
            self.sym_slice[sym] = (off, off + n)
            off += n

        self.X_all = np.concatenate(X_list, axis=0)  # float16 [N_total, F]
        self.ts_ns = np.concatenate(ts_ns_list)
        self.label_l = np.concatenate(label_l_list)
        self.label_s = np.concatenate(label_s_list)
        self.cost_atr = np.concatenate(cost_list)
        self.rnl = np.concatenate(rnl_list)
        self.rns = np.concatenate(rns_list)
        self.exl = np.concatenate(exl_list)
        self.exs = np.concatenate(exs_list)
        self.N = off
        self.X_t = torch.from_numpy(self.X_all)

        # class maps: -1 -> 0 (SL), 0 -> 1 (timeout), +1 -> 2 (TP); -2 -> invalid
        self.y_l = self._to_class(self.label_l)
        self.y_s = self._to_class(self.label_s)
        # global row indices per split
        dev_mask = self.ts_ns < self.dev_end
        reuse_mask = (self.ts_ns >= self.dev_end) & (self.ts_ns < self.reuse_end)
        hold_mask = self.ts_ns >= self.reuse_end
        self.split_rows = {}
        for name, mask in (("dev", dev_mask), ("reuse", reuse_mask), ("holdout", hold_mask)):
            rows = np.flatnonzero(mask)
            rows = rows[rows % 1 == 0]
            # drop rows whose flat index is before bar 63 inside its symbol
            ok = self._t_ge_63(rows)
            self.split_rows[name] = rows[ok]
        # sample triplets per split (sym_idx, bar_global, side)
        self._arange64 = torch.arange(64, dtype=torch.long)
        self.train_samples = self._build_samples(self.split_rows["dev"])
        self.val_samples = self._build_samples(self.split_rows["reuse"])
        self.hold_samples = self._build_samples(self.split_rows["holdout"])
        if verbose:
            print(f"[data] total_bars={self.N} syms={len(self.symbols)} F={self.n_feat} "
                  f"dev_samples={len(self.train_samples[0])} "
                  f"reuse_samples={len(self.val_samples[0])} "
                  f"holdout_samples={len(self.hold_samples[0])}", flush=True)

    @staticmethod
    def _to_class(lbl: np.ndarray) -> np.ndarray:
        y = np.full(len(lbl), -1, dtype=np.int8)
        y[lbl == -1] = 0
        y[lbl == 0] = 1
        y[lbl == 1] = 2
        return y

    def _t_ge_63(self, rows: np.ndarray) -> np.ndarray:
        """Mask rows whose within-symbol bar index >= 63."""
        edges = self._sym_edges()
        sym = np.searchsorted(edges, rows, side="right") - 1
        return (rows - edges[sym]) >= 63

    def _build_samples(self, rows: np.ndarray):
        edges = self._sym_edges()
        sym = (np.searchsorted(edges, rows, side="right") - 1).astype(np.int32)
        gl_long = rows[self.y_l[rows] >= 0]
        sym_l = sym[self.y_l[rows] >= 0]
        gl_short = rows[self.y_s[rows] >= 0]
        sym_s = sym[self.y_s[rows] >= 0]
        g = np.concatenate([gl_long, gl_short])
        sy = np.concatenate([sym_l, sym_s])
        sd = np.concatenate([np.zeros(len(gl_long), dtype=np.int8),
                             np.ones(len(gl_short), dtype=np.int8)])
        return g, sy, sd

    def _sym_edges(self):
        edges = np.array([self.sym_slice[s][0] for s in self.symbols] +
                         [self.X_all.shape[0]], dtype=np.int64)
        return edges

    def make_batch(self, g: np.ndarray, side: np.ndarray):
        """g = global bar indices, side: 0 long, 1 short -> X [B,37,64], y [B], g."""
        g_t = torch.from_numpy(g.astype(np.int64))
        idx = g_t[:, None] - 63 + self._arange64[None, :]  # [B,64]
        x = self.X_t[idx].float().permute(0, 2, 1).contiguous()        # [B,F,64]
        s_t = torch.from_numpy(side.astype(np.int64))
        d = torch.where(s_t == 0, 1.0, -1.0).float()[:, None, None].expand(-1, 1, 64)
        x = torch.cat([x, d], dim=1)
        yn = np.where(side == 0, self.y_l[g], self.y_s[g]).astype(np.int64)
        return x, torch.from_numpy(yn)

    def n_samples(self, split: str) -> int:
        return {"train": len(self.train_samples[0]),
                "val": len(self.val_samples[0]),
                "holdout": len(self.hold_samples[0])}[split]


# ----------------------------------------------------------------------------
# models
# ----------------------------------------------------------------------------
class CausalBlock(nn.Module):
    def __init__(self, ch, kernel, dilation, dropout):
        super().__init__()
        self.pad = (kernel - 1) * dilation
        self.conv1 = nn.Conv1d(ch, ch, kernel, dilation=dilation)
        self.conv2 = nn.Conv1d(ch, ch, kernel, dilation=dilation)
        self.drop = nn.Dropout(dropout)

    def forward(self, x):
        y = F.relu(self.conv1(F.pad(x, (self.pad, 0))))
        y = self.drop(y)
        y = self.conv2(F.pad(y, (self.pad, 0)))
        return F.relu(x + self.drop(y))


class TCN(nn.Module):
    def __init__(self, in_ch=37, ch=64, blocks=4, kernel=3, dropout=0.1, n_classes=3):
        super().__init__()
        self.stem = nn.Conv1d(in_ch, ch, 1)
        self.blocks = nn.ModuleList([CausalBlock(ch, kernel, 2**i, dropout) for i in range(blocks)])
        self.head = nn.Linear(ch, n_classes)

    def forward(self, x):
        x = self.stem(x)
        for b in self.blocks:
            x = b(x)
        return self.head(x[:, :, -1])


class InceptionModule(nn.Module):
    def __init__(self, in_ch, nf=32, kernels=(9, 19, 39)):
        super().__init__()
        self.bottleneck = nn.Conv1d(in_ch, nf, 1)
        self.branches = nn.ModuleList([
            nn.Conv1d(nf, nf, k, padding=k // 2) for k in kernels
        ])
        self.pool_branch = nn.Sequential(
            nn.MaxPool1d(3, stride=1, padding=1),
            nn.Conv1d(in_ch, nf, 1),
        )
        self.out_ch = nf * (len(kernels) + 1)
        self.proj = nn.Conv1d(self.out_ch, 64, 1)
        self.shortcut = nn.Conv1d(in_ch, 64, 1) if in_ch != 64 else nn.Identity()
        self.bn = nn.BatchNorm1d(64)

    def forward(self, x):
        b = F.relu(self.bottleneck(x))
        outs = [br(b) for br in self.branches]
        outs.append(self.pool_branch(x))
        y = self.proj(torch.cat(outs, dim=1))
        y = self.bn(y + self.shortcut(x))
        return F.relu(y)


class InceptionTime(nn.Module):
    def __init__(self, in_ch=37, nf=32, n_classes=3):
        super().__init__()
        self.blocks = nn.Sequential(
            InceptionModule(in_ch, nf),
            InceptionModule(64, nf),
            InceptionModule(64, nf),
        )
        self.head = nn.Linear(64, n_classes)

    def forward(self, x):
        x = self.blocks(x)
        x = x.mean(dim=2)
        return self.head(x)


class MLPBaseline(nn.Module):
    def __init__(self, in_ch=37, n_classes=3):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_ch, 256), nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(256, 128), nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(128, n_classes),
        )

    def forward(self, x):
        return self.net(x.mean(dim=2))


def build_model(name: str) -> nn.Module:
    if name == "tcn":
        return TCN()
    if name == "inception":
        return InceptionTime()
    if name == "mlp":
        return MLPBaseline()
    raise ValueError(f"unknown model {name}")


# ----------------------------------------------------------------------------
# evaluation
# ----------------------------------------------------------------------------
@torch.no_grad()
def eval_loss_acc_ece(model, ds, samples, cap, batch=2048):
    g_all, _, side_all = samples
    rng = np.random.default_rng(SEED)
    if cap is not None and len(g_all) > cap:
        pick = np.sort(rng.choice(len(g_all), size=cap, replace=False))
    else:
        pick = np.arange(len(g_all))
    model.eval()
    loss_sum, n = 0.0, 0
    probs = []
    ys = []
    for start in range(0, len(pick), batch):
        p_idx = pick[start:start + batch]
        g = g_all[p_idx]
        side = side_all[p_idx]
        x, y = ds.make_batch(g, side)
        logits = model(x)
        loss = F.cross_entropy(logits, y, reduction="sum").item()
        loss_sum += loss
        n += len(y)
        probs.append(torch.softmax(logits, -1).numpy())
        ys.append(y.numpy())
    proba = np.concatenate(probs)
    yy = np.concatenate(ys)
    p_tp = proba[:, TP_CLASS]
    acc = float((proba.argmax(1) == yy).mean())
    ece = ece_equal_width(p_tp, (yy == TP_CLASS).astype(np.float64), 15)
    return {"log_loss": loss_sum / max(n, 1), "acc": acc, "ece_tp": ece, "n": n}


@torch.no_grad()
def predict_side(model, ds, rows, side_val, batch=4096):
    model.eval()
    out = np.empty(len(rows), dtype=np.float32)
    side = np.full(len(rows), side_val, dtype=np.int8)
    for start in range(0, len(rows), batch):
        g = rows[start:start + batch]
        x, _ = ds.make_batch(g, side[start:start + batch])
        logits = model(x)
        out[start:start + batch] = torch.softmax(logits, -1)[:, TP_CLASS].numpy()
    return out


@torch.no_grad()
def eval_holdout_book(model, ds):
    """Sequential non-overlap book on holdout with p_TP(side) >= p_star."""
    model.eval()
    r_vals, days = [], []
    ece_p, ece_y = [], []
    for sym in ds.symbols:
        a, b = ds.sym_slice[sym]
        rows = np.arange(a, b, dtype=np.int64)
        # keep t >= 63 within symbol only
        rows = rows[(rows - a) >= 63]
        rows = rows[ds.ts_ns[rows] >= ds.reuse_end]
        if len(rows) == 0:
            continue
        ts = ds.ts_ns[rows]
        order = np.argsort(ts, kind="stable")
        rows = rows[order]
        ts = ts[order]
        p_long = predict_side(model, ds, rows, 0)
        p_short = predict_side(model, ds, rows, 1)
        y_l = ds.y_l[rows]
        y_s = ds.y_s[rows]
        p_star = (1.0 + ds.cost_atr[rows]) / 3.0

        # calibration rows: all valid holdout side samples
        v_l = y_l >= 0
        v_s = y_s >= 0
        if v_l.any():
            ece_p.append(p_long[v_l]); ece_y.append((y_l[v_l] == TP_CLASS).astype(np.float64))
        if v_s.any():
            ece_p.append(p_short[v_s]); ece_y.append((y_s[v_s] == TP_CLASS).astype(np.float64))

        fire_l = v_l & (p_long >= p_star)
        fire_s = v_s & (p_short >= p_star)
        fired = fire_l | fire_s
        if not fired.any():
            continue
        gidx = np.flatnonzero(fired)
        pick_l = fire_l[gidx] & (~fire_s[gidx] | (p_long[gidx] >= p_short[gidx]))
        r_net = np.where(pick_l, ds.rnl[rows[gidx]], ds.rns[rows[gidx]]).astype(np.float64)
        # exit_bar_* is the ABSOLUTE bar index within this symbol's trimmed array
        exit_idx = np.where(pick_l, ds.exl[rows[gidx]], ds.exs[rows[gidx]]).astype(np.int64)
        n_sym = b - a
        bad_exit = (exit_idx < 0) | (exit_idx >= n_sym)
        exit_idx = np.where(bad_exit, (rows[gidx] - a) + 1, exit_idx)
        exit_ts = ds.ts_ns[a + np.clip(exit_idx, 0, n_sym - 1)]
        ts_f = ts[gidx]
        pos = 0
        nf = len(ts_f)
        while pos < nf:
            r_vals.append(float(r_net[pos]))
            days.append(int(ts_f[pos] // DAY_NS))
            pos = int(np.searchsorted(ts_f, int(exit_ts[pos]), side="right"))

    r = np.asarray(r_vals, dtype=np.float64)
    day_arr = np.asarray(days, dtype=np.int64)
    day_min = int(ds.ts_ns.min() // DAY_NS) if ds.N else 0
    day_max = int(ds.ts_ns.max() // DAY_NS) if ds.N else 0
    res = summarize_trades(r, day_arr, day_min, day_max)
    p_all = np.concatenate(ece_p) if ece_p else np.array([])
    y_all = np.concatenate(ece_y) if ece_y else np.array([])
    res["ece_tp"] = ece_equal_width(p_all, y_all, 15) if len(p_all) else None
    res["n_eval_samples"] = int(len(p_all))
    tb = res["trades"]
    pf = res["profit_factor"]
    lb = res["lb95"]
    ee = res["ece_tp"]
    res["gate"] = {
        "expectancy_pos": res["mean_net_r"] is not None and res["mean_net_r"] > 0,
        "lb95_pos": lb is not None and lb > 0,
        "pf_ge_1_10": pf is not None and pf >= 1.10,
        "trades_ge_300": tb >= 300,
        "ece_lt_0_02": ee is not None and ee < 0.02,
    }
    res["gate_pass"] = all(res["gate"].values())
    return res


# ----------------------------------------------------------------------------
# training
# ----------------------------------------------------------------------------
def lr_lambda(step, warmup, total):
    if step < warmup:
        return (step + 1) / max(warmup, 1)
    prog = min(max((step - warmup) / max(total - warmup, 1), 0.0), 1.0)
    return max(0.01, 0.5 * (1.0 + math.cos(math.pi * prog)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="1h")
    ap.add_argument("--model", default="tcn", choices=["tcn", "inception", "mlp"])
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--runs-dir", default="/var/cs/runs")
    ap.add_argument("--panels-dir", default="/var/cs/data/e20/panels")
    ap.add_argument("--epochs", type=int, default=None)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--wd", type=float, default=1e-4)
    ap.add_argument("--warmup", type=int, default=200)
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--max-train-samples", type=int, default=2_000_000)
    ap.add_argument("--val-samples", type=int, default=500_000)
    ap.add_argument("--max-symbols", type=int, default=None)
    ap.add_argument("--no-holdout", action="store_true")
    args = ap.parse_args()

    torch.set_num_threads(8)
    torch.manual_seed(SEED)
    np.random.seed(SEED)

    tf = args.tf
    run_name = args.run_name or f"e20_{tf}_{args.model}"
    run_dir = os.path.join(args.runs_dir, run_name)
    os.makedirs(run_dir, exist_ok=True)
    epochs = args.epochs if args.epochs is not None else EPOCH_CAPS.get(tf, 25)

    t_load = time.time()
    ds = PanelDataset(args.panels_dir, tf, max_symbols=args.max_symbols)
    print(f"[data] loaded in {time.time() - t_load:.1f}s", flush=True)

    model = build_model(args.model)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"[model] {args.model} params={n_params:,}", flush=True)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.wd)
    lossf = nn.CrossEntropyLoss()
    n_train = len(ds.train_samples[0])
    n_used = min(n_train, args.max_train_samples)
    steps_per_epoch = max(1, math.ceil(n_used / args.batch))
    total_steps = steps_per_epoch * epochs
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: lr_lambda(s, args.warmup, total_steps))

    stats = {
        "tf": tf, "model": args.model, "params": n_params,
        "run_name": run_name, "symbols": len(ds.symbols),
        "total_bars": int(ds.N), "n_feat": int(ds.n_feat),
        "input_layout": "[B,37,64]: 36 standardized features + direction channel (+1 long / -1 short)",
        "dev_end": ds.dev_end_s, "reuse_end": ds.reuse_end_s,
        "dev_samples": int(len(ds.train_samples[0])),
        "reuse_samples": int(len(ds.val_samples[0])),
        "holdout_samples": int(len(ds.hold_samples[0])),
        "train_samples_per_epoch": int(n_used),
        "val_samples_eval": int(min(len(ds.val_samples[0]), args.val_samples)),
        "epochs_cap": int(epochs), "batch": args.batch, "lr": args.lr,
        "weight_decay": args.wd, "warmup_steps": args.warmup,
        "patience": args.patience, "steps_per_epoch": steps_per_epoch,
    }
    print("[stats] " + json.dumps(stats), flush=True)

    writer = SummaryWriter(run_dir)
    writer.add_text("dataset_stats", json.dumps(stats, indent=1), 0)
    with open(os.path.join(run_dir, "config.json"), "w") as f:
        json.dump(stats, f, indent=1)

    rng = np.random.default_rng(SEED)
    tr_g, tr_side = ds.train_samples[0], ds.train_samples[2]
    best_val = float("inf")
    best_epoch = 0
    bad_epochs = 0
    global_step = 0
    epoch_history = []

    for ep in range(1, epochs + 1):
        t0 = time.time()
        model.train()
        # fresh random subsample per epoch
        if n_train > n_used:
            order = rng.choice(n_train, size=n_used, replace=False)
        else:
            order = rng.permutation(n_train)
        loss_sum, n_seen = 0.0, 0
        for start in range(0, n_used, args.batch):
            idx = order[start:start + args.batch]
            x, y = ds.make_batch(tr_g[idx], tr_side[idx])
            opt.zero_grad(set_to_none=True)
            logits = model(x)
            loss = lossf(logits, y)
            loss.backward()
            gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            global_step += 1
            bs = len(y)
            loss_sum += loss.item() * bs
            n_seen += bs
        train_loss = loss_sum / max(n_seen, 1)
        val = eval_loss_acc_ece(model, ds, ds.val_samples, args.val_samples)
        lr_now = opt.param_groups[0]["lr"]
        ep_s = time.time() - t0

        writer.add_scalar("loss/train", train_loss, ep)
        writer.add_scalar("loss/val", val["log_loss"], ep)
        writer.add_scalar("acc/val", val["acc"], ep)
        writer.add_scalar("ece_tp/val", val["ece_tp"], ep)
        writer.add_scalar("lr", lr_now, ep)
        writer.add_scalar("time/epoch_s", ep_s, ep)
        improved = val["log_loss"] < best_val - 1e-6
        if improved:
            best_val = val["log_loss"]
            best_epoch = ep
            bad_epochs = 0
            torch.save(model.state_dict(), os.path.join(run_dir, "best.pt"))
        else:
            bad_epochs += 1
        epoch_history.append({"epoch": ep, "train_loss": train_loss,
                              "val_loss": val["log_loss"], "val_acc": val["acc"],
                              "val_ece_tp": val["ece_tp"], "lr": lr_now,
                              "epoch_s": ep_s, "improved": bool(improved)})
        print(f"[ep {ep:02d}/{epochs}] train={train_loss:.4f} val={val['log_loss']:.4f} "
              f"acc={val['acc']:.4f} ece_tp={val['ece_tp']:.4f} lr={lr_now:.2e} "
              f"{ep_s:.1f}s{' *' if improved else ''}", flush=True)
        if bad_epochs >= args.patience:
            print(f"[early-stop] no val improvement for {bad_epochs} epochs "
                  f"(best ep {best_epoch} val={best_val:.4f})", flush=True)
            break

    # final holdout evaluation with best checkpoint
    holdout = None
    if not args.no_holdout:
        best_path = os.path.join(run_dir, "best.pt")
        if os.path.exists(best_path):
            model.load_state_dict(torch.load(best_path, map_location="cpu", weights_only=True))
        holdout = eval_holdout_book(model, ds)
        print("[holdout] " + json.dumps(holdout), flush=True)
        for k in ("trades", "win_rate", "mean_net_r", "profit_factor", "lb95", "ece_tp"):
            v = holdout.get(k)
            if v is not None:
                writer.add_scalar(f"holdout/{k}", float(v), best_epoch or epochs)
        for k, v in holdout["gate"].items():
            writer.add_scalar(f"holdout/gate_{k}", float(bool(v)), best_epoch or epochs)

    summary = {
        "run_name": run_name, "tf": tf, "model": args.model, "params": n_params,
        "epochs_run": len(epoch_history), "best_epoch": best_epoch,
        "best_val_loss": best_val, "epoch_history": epoch_history,
        "holdout": holdout, "config": stats,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(os.path.join(run_dir, "metrics.json"), "w") as f:
        json.dump(summary, f, indent=1)
    writer.add_text("summary", json.dumps({"best_epoch": best_epoch,
                                           "best_val_loss": best_val,
                                           "holdout": holdout}, indent=1))
    writer.flush()
    writer.close()
    print(f"[done] run={run_name} best_ep={best_epoch} val={best_val:.4f} "
          f"dir={run_dir}", flush=True)


if __name__ == "__main__":
    main()
