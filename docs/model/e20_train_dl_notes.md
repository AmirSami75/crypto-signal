# E20 Deep-Learning Training Kit — Notes

Script (server): `/var/cs/scripts/e20_train_dl.py`
Local copy: `src/signal-ml/research_lab/experiments/e20_train_dl.py`
Runs / checkpoints / TensorBoard logs: `/var/cs/runs/<run_name>/`
Logs: `/var/cs/logs/e20_train*.log`

## Data and splits

Panels: `/var/cs/data/e20/panels/<TF>/<SYM>.npz` (105 symbols). Arrays: `ts int64[N]`
(open time, **milliseconds UTC**), `X float16[N,36]`, `close`, `atr`, `cost_atr`
float32, `label_long/label_short int8`, `r_gross_*`, `r_net_*`, `exit_bar_long/short int32`
(`exit_bar` is the **absolute** bar index of the exit within the symbol's trimmed array).

Splits strictly by `ts` (converted to ns), cut points read from
`panels/feature_columns.json` (`split.cuts_utc`, fallback defaults):
dev `ts < 2025-07-01T00:00:00Z`, reuse `2025-07-01..2026-03-01`, holdout `>= 2026-03-01`.
Feature standardization uses dev-only mean/std, then clips to ±10, stored float16.

### Sample counts (1h, 105 symbols)
- total bars: 2,389,302
- dev samples: 2,439,002 → capped to 2,000,000 random samples per epoch (fresh subsample each epoch)
- reuse samples: 974,406 → fixed 500,000 subsample (seed 20261228) for validation
- holdout samples: 1,346,926 → all rows evaluated

For tf other than 1h: if dev samples < 2M all are used each epoch; reuse capped at 500k; holdout all.

## Input encoding `[B, 37, L=64]`

- Window = bars `t-63..t` (L=64, ends at bar t).
- Channels `0..35` = the 36 panel features, standardized with dev stats, laid out over time
  (`[64,36]` window transposed to `[36,64]`).
- Channel `36` = direction indicator broadcast over all 64 bars: `+1` for the long side,
  `-1` for the short side.
- Each bar yields two samples, `(bar, long)` and `(bar, short)`, each with its own target from
  `label_long` / `label_short`: `-1 -> class 0 (SL)`, `0 -> class 1 (timeout)`, `+1 -> class 2 (TP)`.
  Rows with label `-2` (unresolved) for that side, and bars with `t < 63` inside the symbol, are skipped.

## Models

(a) **TCN** (`--model tcn`, 101,443 params): 1x1 stem Conv1d(37→64), 4 causal residual blocks
    (two Conv1d k=3, dilations 1/2/4/8, left padding chomp, ReLU, dropout 0.1), head `Linear(64→3)`
    on the last (causal) timestep.
(b) **InceptionTime** (`--model inception`, 244,643 params): 3 Inception modules with bottleneck 32,
    branches Conv1d k=9/19/39 + MaxPool(3)+1x1 branch, concat 128 → Conv1d(128→64) projection,
    BatchNorm, residual shortcut; GlobalAvgPool → `Linear(64→3)`.
(c) **MLP baseline** (`--model mlp`, 43,011 params): mean-pool over L=64 → Linear(37→256)→ReLU→
    Dropout(0.1)→Linear(256→128)→ReLU→Dropout(0.1)→Linear(128→3).

## Training

- AdamW lr 3e-4, weight_decay 1e-4; linear warmup 200 steps then cosine to 1% of lr; grad clip 1.0.
- batch 512, `torch.set_num_threads(8)`, seed 20261228 (torch/numpy), 8 threads on 8 vCPU box.
- Epoch caps by tf: 1d/4h 30, 1h 25, 30m/15m/5m 20 (others default 25).
- Early stopping patience 4 on reuse log-loss; best checkpoint `best.pt` in the run dir.
- Final holdout evaluation uses `best.pt`.

## Holdout evaluation (decision rule / gate)

Per symbol on holdout rows `t >= 63`: compute `p_TP(side) = softmax(logits)[class 2]` for both sides.
Fire if `p_TP(side) >= p_star = (1 + cost_atr) / 3`; if both fire take the higher `p_TP`.
Sequential non-overlap: after entry at bar t, skip until the timestamp of bar `exit_bar` (absolute,
inclusive) is passed (`searchsorted(side='right')`). Trade return = `r_net_long/short`.
Metrics: trades, win rate, mean net R, PF, LB95 from day-block bootstrap (2000 resamples of UTC-day
groups, 2.5th percentile of mean net R), ECE (15 equal-width bins of `p_TP` vs `label==TP` on all
valid holdout side samples). Gate: mean net R > 0, LB95 > 0, PF >= 1.10, trades >= 300, ECE < 0.02.

## TensorBoard

- Server: http://<training-server>:6006/ (logdir `/var/cs/runs`; run list at `/data/runs`).
- Scalars per epoch: `loss/train`, `loss/val` (reuse), `acc/val`, `ece_tp/val`, `lr`, `time/epoch_s`.
- End of run: `holdout/trades`, `holdout/win_rate`, `holdout/mean_net_r`, `holdout/profit_factor`,
  `holdout/lb95`, `holdout/ece_tp`, `holdout/gate_*`.
- Text: `dataset_stats` (counts/splits/config) and `summary` (best epoch + holdout result).
- Run artifacts: `best.pt`, `config.json`, `metrics.json`, `events.out.tfevents.*`.

## Smoke test (1h TCN, 3 symbols, 3 epochs, 30k samples/epoch)

Run `e20_1h_tcn_smoke`, warmup 30, log `/var/cs/logs/e20_train_1h_tcn_smoke.log`:
- epoch 1: train 0.8559, val 0.7697, acc 0.6494, ece_tp 0.0164
- epoch 2: train 0.7574, val 0.7589, acc 0.6494, ece_tp 0.0221
- epoch 3: train 0.7503, val 0.7569, acc 0.6494, ece_tp 0.0081
Loss decreased (`train 0.8559 -> 0.7503`, `val 0.7697 -> 0.7569`); events file written.
Holdout on the 3-symbol subset: trades 3767, win_rate 0.357, mean_net_r -0.0416, PF 0.94,
LB95 -0.0935, ECE 0.0054 (not a gate pass; smoke only, 3 symbols, 3 epochs).

## Real run

- Command: `/var/cs/venv/bin/python /var/cs/scripts/e20_train_dl.py --tf 1h --model tcn --run-name e20_1h_tcn`
- PID: 3805272 (nohup + setsid), log `/var/cs/logs/e20_train_1h_tcn.log`, run dir `/var/cs/runs/e20_1h_tcn`.
- 3,907 steps/epoch (2M samples / batch 512), 25 epoch cap, patience 4.
- Speed estimate: ~0.2 s/step at 8 threads idle → ~13–15 min/epoch (panel builder contention can
  stretch this), so max ~5.5–6 h if all 25 epochs run; early stopping typically earlier (~2–3 h).

## Other commands

```bash
# InceptionTime on 1h
/var/cs/venv/bin/python /var/cs/scripts/e20_train_dl.py --tf 1h --model inception --run-name e20_1h_inception
# quick smoke on any tf
/var/cs/venv/bin/python /var/cs/scripts/e20_train_dl.py --tf 1h --model tcn --max-symbols 3 \
  --epochs 3 --max-train-samples 30000 --val-samples 5000 --warmup 30 --run-name e20_1h_tcn_smoke
```
