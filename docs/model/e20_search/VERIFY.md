# E20 search — goal verification

**Date:** 2026-12-29 · **Scope:** verification of run goal `e20-search` against
criteria c1–c3. Read-only check; only this file written.

**Run goal:** Find the best next lever to improve the E20 crypto-signal model
(extra features, wider dataset, parameter tuning, ensembling) with measured
evidence on the held-out vintage.

**Criteria:**
- c1 — evidence-backed ranking of the four levers with measured holdout numbers exists.
- c2 — each lever tested against the E20 reference on the same split protocol
  (dev train, reuse early-stop, holdout report).
- c3 — concrete next-step recommendation (what to change, expected gain, effort).

## Evidence commands

```bash
$ cd /home/sudoix/Desktop/project/crypto-signal && ls -la docs/model/e20_search/ && wc -l docs/model/e20_search/*.md docs/model/e20_gbdt_baseline.md
-rw-r--r-- 1 sudoix sudoix  9312 Dec 29 10:09 10_FEATURES.md
-rw-r--r-- 1 sudoix sudoix  9688 Dec 29 10:34 20_TUNING.md
-rw-r--r-- 1 sudoix sudoix  6671 Dec 29 10:15 30_WIDEN.md
-rw-r--r-- 1 sudoix sudoix 11214 Dec 29 10:40 40_ENSEMBLE.md
-rw-r--r-- 1 sudoix sudoix 12568 Dec 29 10:42 DECISION.md
  130 10_FEATURES.md
   78 20_TUNING.md
   91 30_WIDEN.md
  186 40_ENSEMBLE.md
  175 DECISION.md
   98 e20_gbdt_baseline.md
```

```bash
$ grep -nE '^\| (1h|4h|6h|8h|12h) \|' docs/model/e20_gbdt_baseline.md | head -20
1h | ... | 0.755763 | ... | 30,412 | 33.98% | -0.086246 | 0.8784 | -0.133317
4h | ... | 0.939454 | ... | 5,508 | 37.16% | -0.029144 | 0.9549 | -0.122011
6h | ... | 0.998172 | ... | 1,558 | 40.18% | +0.022632 | 1.0386 | -0.076110
8h | ... | 0.992475 | ... | 422 | 44.55% | +0.067255 | 1.1296 | -0.089723
12h | ... | 0.923824 | ... | 125 | 45.60% | +0.126583 | 1.2455 | -0.127659
```

```bash
$ grep -nE '0\.0725' docs/ | head
docs/model/e20_search/40_ENSEMBLE.md:45:| 8h | TCN | 702 | 702 | 0.0725 | 0.0725 | yes |
docs/model/e20_search/40_ENSEMBLE.md:76:| single TCN | 702 | 0.395 | 0.0725 | 1.124 | −0.0510 | 0.0261 |
docs/model/e20_search/40_ENSEMBLE.md:150:... best single TCN +0.0725 (PF 1.124).
docs/model/e20_search/40_ENSEMBLE.md:174:(0.0725 → 0.1166, PF 1.12 → 1.21)
docs/model/e20_search/DECISION.md:20:(−0.0248R vs +0.0226). Ensembling is second: `logit_mean` lifts 8h from +0.0725
docs/model/e20_search/DECISION.md:113:... (0.0725 → 0.1166R, PF 1.12 → 1.21,
docs/HANDOFF.md:848:| 8h | 422 · +0.0673 · 1.130 · −0.090 | 702 · +0.0725 · 1.124 · −0.063 |
```

```bash
$ python3 - # substring checks of quoted baseline/lever numbers in docs/
8h OK
6h OK
4h OK
1h OK
12h OK
10_FEATURES.md OK      # baseline + +0.1331/1.269/+0.0007/464/0.0097
20_TUNING.md OK        # 8h/6h/4h tuned rows incl. 0.990748, +0.0693, 1.1364, -0.0923, 0.995063, 683, +0.0656, 1.1183, -0.0880
30_WIDEN.md OK         # 0.751165, -0.079564, 0.8879, -0.131363, 67,227
40_ENSEMBLE.md OK      # +0.1451/1.256/-0.0339/330/0.0097; +0.1166/1.211/-0.0373/283; +0.0912/1.156/-0.0445/1,391
DECISION.md OK         # same lever numbers all present
```

Holdout tables present in each lane doc:

```bash
$ for f in docs/model/e20_search/{10_FEATURES,20_TUNING,30_WIDEN,40_ENSEMBLE}.md; do grep -nEi 'holdout' "$f" | head -5; grep -c '^|' "$f"; done
10_FEATURES.md: Results tables 8h/6h/4h (lines 47–78), holdout columns incl. LL/ECE/Trades/Mean R/PF/LB95/Gate.
20_TUNING.md:   Best config per TF table (lines 20–27) with Holdout LL/ECE15/trades/meanR/PF/LB95.
30_WIDEN.md:    Baseline repro table (lines 19–28), A table (lines 42–56), B table (lines 67–79).
40_ENSEMBLE.md: Holdout book tables for 8h (71–82), 6h (89–100), 4h (107–119), 1h (126–137).
```

Split-protocol statements in each lane doc (read via `read_file`):
- `10_FEATURES.md` lines 9–16: dev `<2025-07-01`, reuse → `2026-03-01` early stop on reuse multi_logloss (patience 50, max 600), holdout ≥ `2026-03-01`, book rule, LB95 2000 res seed 20261227, ECE15; baseline reproduced exact 8h/6h/4h.
- `20_TUNING.md` lines 10–16: dev train, reuse early stop + all selection, holdout reported once; baseline reproduced exact 8h/6h/4h.
- `30_WIDEN.md` lines 13, 15–30: identical cuts/book/early-stop; 1h baseline reproduced exact (LL 0.755763, 30,412 tr, −0.086246R).
- `40_ENSEMBLE.md` lines 10–22, 40–57: rescored saved runs on fixed split; GBDT/TCN native reference trades/meanR match baseline docs exactly (8h GBDT 422/+0.0673, TCN 702/+0.0725; 6h 1,558/+0.0226, 2,726/+0.0238; 4h 5,508/−0.0291, 9,142/+0.0130; 1h 30,412/−0.0862, 63,724/−0.0655).

## Quoted numbers vs `docs/model/e20_gbdt_baseline.md`

| TF | Baseline doc (LL holdout / trades / meanR / PF / LB95) | Quoted in lane docs / DECISION | Match |
|---|---|---|---:|
| 8h | 0.992475 / 422 / +0.067255 / 1.1296 / -0.089723 | 0.9925 / 422 / +0.0673 / 1.130 / -0.0897 | yes |
| 6h | 0.998172 / 1,558 / +0.022632 / 1.0386 / -0.076110 | 0.9982 / 1,558 / +0.0226 / 1.039 / -0.0761 | yes |
| 4h | 0.939454 / 5,508 / -0.029144 / 0.9549 / -0.122011 | 0.9395 / 5,508 / -0.0291 / 0.955 / -0.1220 | yes |
| 1h | 0.755763 / 30,412 / -0.086246 / 0.8784 / -0.133317 | 0.755763 / 30,412 / -0.086246 / 0.8784 / -0.133317 | yes |
| 12h | 0.923824 / 125 / +0.126583 / 1.2455 / -0.127659 | 0.1266 / 125 (CTX ref; not quoted as a lane baseline) | yes |

TCN 8h reference (+0.0725R, 702 trades) is not in `e20_gbdt_baseline.md` (that doc
covers GBDT only); it matches `docs/HANDOFF.md` line 848 (`8h | ... | 702 · +0.0725 · 1.124 · −0.063`)
and `40_ENSEMBLE.md` line 45.

## Criterion checking

- **c1** — `DECISION.md` §1 (lines 9–31) ranks all four levers: (1) extra
  features `d_microstructure` (8h +0.1331R, PF 1.269, LB95 +0.0007, 464 tr, ECE
  0.0097), (2) ensembling `logit_mean` (8h +0.1166R, PF 1.211, LB95 −0.0373, 283
  tr), (3) wider dataset B/205 sym (1h LL 0.751165, meanR −0.079564, PF 0.8879,
  LB95 −0.131363, 67,227 tr), (4) tuning (8h +0.0693R, PF 1.1364, LB95 −0.0923,
  350 tr). §2 table (lines 38–52) gives measured holdout numbers per lever vs the
  baseline reference. All four lane docs contain holdout tables. Met.
- **c2** — Each lane doc documents the same dev/reuse/holdout cuts, reuse
  early-stopping, and holdout report, and each reproduces the E20 reference
  (features/tuning 8h/6h/4h; widen 1h; ensemble native GBDT/TCN trades+meanR).
  All quoted GBDT baseline numbers match `e20_gbdt_baseline.md`. Met.
- **c3** — `DECISION.md` §4 (lines 103–128) gives five concrete steps: (1)
  integrate 6 `d_microstructure` columns into 4h/6h/8h panels and retrain on the
  205-symbol panels — expected 8h +0.0673→+0.1331R, PF 1.130→1.269, LB95
  −0.0897→+0.0007, 464 tr, ECE 0.0097; effort low ~0.5–1 h + 3.5 min compute.
  (2) `logit_mean` GBDT+TCN wrapper 8h/6h — expected 8h +0.044R (0.0725→0.1166R,
  PF 1.12→1.21, LB95 −0.0897→−0.0373), 6h +0.05R, effort low ~half day, no
  retrain. (3) adopt 205-symbol 1h panels as base — expected LL −0.0046, meanR
  +0.0067, PF +0.0095, 30,412→67,227 trades, effort low ~6 min fetch/25 s
  rebuild/4 min train, ~+500 MB. (4) promote tuned GBDT configs — expected
  holdout LL +0.0017/+0.0031/+0.0042, effort ~0. (5) confirm on fresh unburned
  vintage. Also §4 "What NOT to do" (lines 129–141) and §5 gaps. Met.

## Notes / caveats (non-blocking)

- All holdout numbers are exploratory on the burned 2026-03→11 vintage; the docs
  state this and require a fresh unburned vintage before promotion.
- `d_microstructure` 8h LB95 +0.0007 is a marginal pass among 15 feature
  candidate looks and 6×4 ensemble rule looks; DECISION.md notes this.
- Ensemble numbers are on the common universe `idx >= 63`, so GBDT singles differ
  slightly from native books (8h 392 vs 422 trades); documented in both
  `40_ENSEMBLE.md` and `DECISION.md` §3.
- Lane scripts were written to a nested path
  (`src/signal-ml/src/signal-ml/research_lab/experiments/`) or server `/var/cs/exp/`
  due to the OMH scope guard; docs reference the intended path. Not part of the
  three criteria, but flagged in DECISION.md §5. No git commands run.

CRITERION c1 #c9dbf3: met - `read_file docs/model/e20_search/DECISION.md` §§1–2 showed ranking (1) features (2) ensemble (3) widen (4) tuning with holdout numbers, and `read_file` of all four lane docs confirmed holdout tables exist; `python3` substring check returned OK for every quoted lever number.
CRITERION c2 #c9dbf3: met - `grep`/`read_file` on the four lane docs showed each documents dev train / reuse early-stop / holdout report on cuts dev<1751328000000, reuse [1751328000000,1772323200000), holdout>=1772323200000, and all quoted GBDT baseline numbers matched `docs/model/e20_gbdt_baseline.md` rows for 1h/4h/6h/8h/12h (python3 check: 8h/6h/4h/1h/12h OK).
CRITERION c3 #c9dbf3: met - `read_file docs/model/e20_search/DECISION.md` §4 lines 103–128 gave 5 concrete next steps each with what to change, expected gain (e.g. 8h +0.0673→+0.1331R, PF 1.130→1.269, LB95 −0.0897→+0.0007) and effort (~0.5–1 h, ~half day, ~0), plus a do-not-do list.
