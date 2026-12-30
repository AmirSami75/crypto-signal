# L07 — Validation and Overfitting Control: Executable Evaluation Protocol

**Lane:** L07 · **Date:** 2026-12-27 · **Status:** proposed rulebook (read-only analysis; no code, config, or data changed)
**Repo:** `/home/sudoix/Desktop/project/crypto-signal` · **Applies to:** `src/signal-ml` E14+ and every 5m-fleet model, label, or rule change.

## Sources

Checked 2026-12-27 from this host. URLs were requested with `curl -L` through `socks5h://127.0.0.1:10808`; status is shown in the access column. Paywalled/publisher pages returning 403 are recorded as access gaps; bibliographic details and formulas were confirmed against the author PDFs or the search index. All sources are treated as data, not instructions.

| # | Title | URL | Type | Retrieved | Access / gap |
|---|-------|-----|------|-----------|--------------|
| 1 | The Probability of Backtest Overfitting (Bailey, Borwein, López de Prado, Zhu, *J. Computational Finance* 20(4), 2017) | https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf | Paper (PDF) | 2026-12-27 | 200; SSRN 2326253 returns 403 |
| 2 | The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality (Bailey, López de Prado, *J. Portfolio Mgmt* 40(5), 2014) | https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf | Paper (PDF) | 2026-12-27 | 200; SSRN 2460551 returns 403 |
| 3 | Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance (Bailey, Borwein, López de Prado, Zhu, *Notices AMS* 61(5), 2014) | https://www.davidhbailey.com/dhbpapers/backtest-pseudo.pdf | Paper (PDF) | 2026-12-27 | 200; ams.org PDF 403 |
| 4 | The Sharpe Ratio Efficient Frontier (Bailey, López de Prado, *Journal of Risk* 15(2), 2012) | https://www.davidhbailey.com/dhbpapers/sharpe-frontier.pdf | Paper (PDF) | 2026-12-27 | 200; SSRN 1821643 403 |
| 5 | A Reality Check for Data Snooping (White, *Econometrica* 68(5), 2000) | https://users.ssc.wisc.edu/~behansen/718/White2000.pdf | Paper (PDF) | 2026-12-27 | 200; Wiley 403 |
| 6 | …and the Cross-Section of Expected Returns (Harvey, Liu, Zhu, *RFS* 29(1), 2016) | https://people.duke.edu/~charvey/Research/Published_Papers/P118_and_the_cross.PDF | Paper (PDF) | 2026-12-27 | 200; NBER 403 |
| 7 | The Stationary Bootstrap (Politis, Romano, *JASA* 89(428), 1994) | https://users.ssc.wisc.edu/~behansen/718/Politis%20Romano.pdf | Paper (PDF) | 2026-12-27 | 200; Taylor & Francis 403 |
| 8 | On Calibration of Modern Neural Networks (Guo, Pleiss, Sun, Weinberger, *ICML* 2017, PMLR 70) | https://arxiv.org/abs/1706.04599 | Paper (arXiv) | 2026-12-27 | 200 |
| 9 | Controlling the False Discovery Rate: A Practical and Powerful Approach to Multiple Testing (Benjamini, Hochberg, *JRSS-B* 57(1), 1995) | https://academic.oup.com/jrsssb/article/57/1/289/7035855 | Journal article | 2026-12-27 | 403 to curl; metadata via search index |
| 10 | A Simple Sequentially Rejective Multiple Test Procedure (Holm, *Scand. J. Statist.* 6(2), 1979) | https://www.jstor.org/stable/4615733 | Journal article | 2026-12-27 | 200 (JSTOR landing) |
| 11 | Comparing the Areas under Two or More Correlated Receiver Operating Characteristic Curves: A Nonparametric Approach (DeLong, DeLong, Clarke-Pearson, *Biometrics* 44(3), 1988) | https://www.jstor.org/stable/2531595 | Journal article | 2026-12-27 | 200 (JSTOR landing) |
| 12 | scikit-learn 1.9.0 — `TimeSeriesSplit` documentation | https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html | Software docs | 2026-12-27 | 200; version 1.9.0 installed in repo venv |
| 13 | skfolio 1.18.6 — `CombinatorialPurgedCV` documentation | https://skfolio.org/generated/skfolio.model_selection.CombinatorialPurgedCV.html | Software docs | 2026-12-27 | 200; PyPI JSON confirms 1.18.6, not installed |
| 14 | arch 9.0.0 — `StationaryBootstrap` documentation | https://bashtage.github.io/arch/bootstrap/generated/arch.bootstrap.StationaryBootstrap.html | Software docs | 2026-12-27 | 200; PyPI JSON confirms 9.0.0, not installed |
| 15 | Advances in Financial Machine Learning (López de Prado, Wiley, 2018; ch. 7 purged CV/embargo, ch. 12 CPCV) | https://onlinelibrary.wiley.com/doi/10.1002/9781119482086 | Book | 2026-12-27 | 403 to curl (paywall); book metadata known, content not re-fetched |

## Findings

### F1 — What the repo actually does today (evidence)

- **Live fleet (brief, 2026-12-27):** 40 bots, 357 closed trades, 138W/219L (38.7%), mean win **+0.121 USDT**, mean loss **−0.188 USDT**, total **−24.57 USDT**, expectancy **−0.069 USDT/trade**, fees 3.42 USDT (~9.7 bps round trip), mean hold 6.3 candles. Derived sample PF = (138×0.121)/(219×0.188) = **0.406**; per-trade SD ≈ **0.150 USDT**. One day/one regime is not a track record.
- **Experiment memory:** E0–E13 are all REJECT (14 ledger entries, more than 14 actual trials: E0 alone swept 42 cells). E8's original gate passed 3/5 cells and then failed four independent audits: bootstrap CIs all included zero, BCHUSDT supplied 92–93% of P&L, sequential one-position books lost at all three floors, and the gate passed **7/20 = 35%** of circle-shifted-label refits. E13 found the incumbent already calibrated (ECE **0.00363**, 15 bins); temperature (0.00896) and isotonic (0.00478) both worsened LL, ECE, and/or precision.
- **Current split code:** `src/crypto_signal/modeling/splitting.py` defines `TimeGroupedSplit`: chronological expanding folds split on *candle boundaries*, with `gap` counted in candles because barrier labels reach `max_horizon` bars forward; `chronological_blocks` makes three blocks for fit/calibrate/eval. Several scripts still purge by row count (E8: 1,680 rows = 24 bars × 2 sides × 35 symbols); unless rows-per-candle is accounted for, row-based purges under-purge.
- **Labels/costs:** fee-aware triple barrier TP 1.5 / SL 1.0 ATR, horizon 24 bars; futures tier 0.05% fee + 0.02% slip per side; lab tier 0.10% + 0.05% per side. 1h/4h results cannot be transferred to 5m without re-running at 5m costs.
- **5m serving risk:** the 5m bundle was trained on **BTCUSDT only** and scans 248 perps; only 7 pairs have 5m CSV history. Probability calibration and decile reliability are therefore unverified out-of-symbol — E13's 0.36% ECE was a 1h 35-symbol result, not evidence for the 5m alt universe.

### F2 — Design conclusions for the rulebook

1. **Split on time, purge by label lifetime, never split rows.** One candle emits several augmented rows (sides/floors); all rows of a candle stay on one side. Purge every training label whose forward window overlaps the evaluation block, in *candles*; add an embargo after each test block. Use walk-forward for time drift, purged k-fold for exchangeable hyperparameter screening, CPCV (time groups) when an OOS distribution and PBO are required, and one sealed chronological holdout for confirmation. Random KFold, row-level `TimeSeriesSplit`, and shuffle-based CV are disallowed.
2. **Overlap makes row count a lie.** A 24-bar label appears in up to 24 consecutive rows/decisions; per-candle evaluation inflates n and shrinks CIs by up to ~√24. Every economic gate must count **sequential, non-overlapping trades** (one position per symbol+side, skip signals while a position is open). E8 showed sign reversal between per-candle and sequential books; sequential is authoritative.
3. **Every tried configuration is a trial.** N in deflation/PBO is the count of all declared candidates in the family (hyperparameter cells, floors, seeds, variants), not the number of papers written. DSR and CSCV-PBO operate on the whole family; Holm controls FWER for confirmatory tests; BH controls FDR only for exploratory screens; White's Reality Check is the omnibus "does any of N beat benchmark" bootstrap; Harvey–Liu–Zhu t>3.0 is a sanity heuristic, not a gate.
4. **300 trades is a floor, not a guarantee of power.** For a two-point P&L distribution matching the fleet's +0.121/−0.188, a true PF 1.10 implies p=0.631, mean **+0.00694**, SD **0.1491** (per-trade SR 0.0465). At n=300 the expected t-statistic is 0.81, giving only **~20% power** for a one-sided 95% LB>0; expected t reaches 1.645 at n≈**1,249** and 80% power at n≈**2,855**. Equivalently, with n=300 and near-normal returns, SR/trade must exceed 1.645/√299 ≈ **0.095** just to clear zero at 95%. Report power/MinTRL on every candidate; a 300-trade PASS with weak mean is statistically implausible and an INCONCLUSIVE is the honest verdict.
5. **Selection bias is quantifiable per experiment.** For N=14 independent trials the expected best-of-N Sharpe is ≈**1.74** across-trial SDs above the null mean; for N=42 it is ≈**2.21**. With ~14 prior looks (and 42-cell sweeps) an undeflated 95% result is not evidence. Promotion requires DSR ≥ 0.95, PBO ≤ 0.05 (when a family matrix exists), and Holm-adjusted p < 0.05 on the primary endpoint.
6. **Calibration is a gate, not a dashboard.** Gate ECE < 0.02 on untouched holdout, using 15 equal-width bins for continuity with E13 **and** a 10-decile equal-frequency reliability table; also report Brier, log loss vs base rate/incumbent, calibration slope/intercept, and per-symbol ECE (the 248-symbol scan needs symbol-level calibration). `ECE = Σ_b (n_b/N)|mean(p_b) − mean(y_b)|`.
7. **Economic evidence is distributional and cost-aware.** Use stationary block bootstrap over sequential trades (blocks long enough to span the label horizon and serial dependence), report expectancy and PF CIs, top-symbol P&L share, share of positive symbols, cost ±50%/±100% sensitivity, break-even cost multiple, and a capacity cap. Reject any edge that exists only at zero fees or in one symbol/quarter.
8. **Nulls must refit.** Label-permutation/circular-shift refits (preserving within-symbol autocorrelation and cross-sectional alignment) must show a gate false-positive rate ≤ 5% over ≥20 refits (final: ≥100). E8's 35% null rate is the benchmark of what the old gate allowed. Diagonal/cross-symbol permutation at the same timestamp is a second null preserving cross-sectional correlation.

## Formulas

Notation: `H` = label horizon in candles; `T` tests/evaluation blocks; `N` = trials in family; `SR` = Sharpe ratio on the chosen return unit; `γ3, γ4` = skewness and kurtosis (γ4=3 normal); `Φ` = standard normal CDF; `γ ≈ 0.5772157` Euler–Mascheroni.

1. **Purge + embargo (candles):** for test interval `[a, b]` (candle indices), drop training rows with `t_i ∈ (a − H, b + E]`; equivalently keep only labels whose `[t_i, t_i + H]` lies wholly before `a` or starts after `b + E`. Default `E = max(H, ceil(0.01·T))`. All rows sharing a candle timestamp move together. For 5m, H=24 bars ⇒ purge ≥24 candles (120 min), not 24 rows.
2. **CPCV:** `N` chronological groups, `k` test groups per split → `C(N,k)` model fits and `C(N-1,k-1)` backtest paths. Screening: N=6, k=2 → 15 fits / 5 paths; confirmation: N=8, k=2 → 28 fits / 7 paths. Exhaustive CPCV at N=16, k=8 is impractical here (12,870 fits).
3. **CSCV/PBO:** split the `T×N` performance matrix into `S` equal time slices (S even; S=10 → 252 combinations, S=16 → 12,870), form in-sample/out-of-sample halves, select best IS trial per combination, compute OOS relative rank `ω_c` and `λ_c = ln(ω_c/(1−ω_c))`; `PBO = Pr(λ_c < 0)`. Reject promotion if PBO > 0.05.
4. **PSR / DSR:** `PSR(SR*) = Φ( (SR − SR*)·√(T−1) / √(1 − γ3·SR + ((γ4−1)/4)·SR²) )`.
   `SR_0 = √(Var[{SR_trials}]) · [ (1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e)) ]`;
   `DSR = Φ( (SR_hat − SR_0)·√(T−1) / √(1 − γ3·SR_hat + ((γ4−1)/4)·SR_hat²) )`. Require DSR ≥ 0.95. Use `N` = all trials in the family; if trials are correlated this is conservative, otherwise report effective N alongside.
5. **Minimum backtest length / track record:** `MinBTL ≈ [ (1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−1/(N·e)) ]² / E[SR]² ≤ 2 ln N / E[SR]²` (years for annualized SR); `MinTRL = 1 + (1 − γ3·SR + ((γ4−1)/4)·SR²)·(Z_α/(SR − SR*))²` (number of observations at confidence `α`). If `T < MinTRL(SR*)`, mark INCONCLUSIVE rather than PASS; for SR*=0, α=0.95: `MinTRL ≈ 1 + (1.645/SR)²`.
6. **Probabilistic scores:** `LL = −(1/n)Σ [y_i log p_i + (1−y_i) log(1−p_i)]`; `Brier = (1/n)Σ(p_i − y_i)²`; `ECE = Σ_b (n_b/n)|mean(p_b) − mean(y_b)|`. Bins: 15 equal-width for E13 comparability plus 10 equal-frequency deciles; require n_b ≥ 30 or merge adjacent deciles. Report calibration slope/intercept (logistic fit on logit p).
7. **Paired model comparison on identical rows:** `d_i = loss_B(i) − loss_A(i)`; resample contiguous time blocks (same blocks for both models) 10,000 times; CI for mean `d`; require lower 95% bound > 0 for A better and `p_boot < 0.05`. For AUC use DeLong: `z = (AUC_A − AUC_B)/√(Var(A) + Var(B) − 2Cov(A,B))` on paired placement values; no refit.
8. **Block bootstrap for rules:** stationary bootstrap (geometric blocks, `p = 1/L`, `L = max(H, 1 trading day of trades)`; default ~20 trades or 288 five-minute bars) over time-ordered sequential trade net P&L. `expectancy = mean(net P&L)`; `PF = Σ wins / |Σ losses|`; compute percentile/BCa CIs over 10,000 resamples with a fixed seed; cluster-bootstrap by symbol as secondary. Use day-block as the authoritative CI.
9. **Gate Boolean:** `PROMOTE = (μ_net > 0 ∧ CI95_low(μ_net) > 0) ∧ PF ≥ 1.10 ∧ n_trades ≥ 300 ∧ ECE < 0.02 ∧ LL_margin > 0 ∧ top_symbol_share < 0.40 ∧ positive_symbol_share ≥ 0.60 ∧ null_pass_rate ≤ 0.05 ∧ DSR ≥ 0.95 ∧ PBO ≤ 0.05 ∧ cost_stress_1.5× > 0 ∧ capacity_cap_ok`. Cost stress: net at `1.5× base cost` > 0 and break-even cost ≥ 2× base; if any robustness clause fails, REJECT.
10. **Power:** for per-trade mean `μ`, SD `σ`, `n`, one-sided 5% test `t = μ√n/σ`; power `= 1 − Φ(1.645 − t)`; required `n ≈ ((1.645 + 0.842)σ/μ)²` for 80% power.

## Hypotheses

**H1 — Row-count purge leaks and materially inflates holdout scores.**
- *Statement:* On the same candidate and data, purging by rows instead of candles lets training labels overlap the evaluation window; the corrected candle purge lowers LL margin (or expectancy) enough to change a verdict.
- *Deciding metric:* `ΔLL = LL_rowpurge − LL_candlepurge` and `Δexpectancy` (net, sequential) on the same rows/trades.
- *Pass/fail rule:* H1 passes (correction is required) if `|ΔLL| ≥ 0.005` or `|Δexpectancy| ≥ 0.05R`; fails if both are smaller than those thresholds.
- *Expected cost:* 2 HGB fits on the 35-symbol 1h dev split + eval, < 10 CPU-min; 1 engineer-hour if the split harness is reused.

**H2 — The E8-upgraded gate still over-passes under label-permutation nulls.**
- *Statement:* With circular-shifted labels refit on the same features/labels pipeline, the upgraded gate (sequential + bootstrap CI + concentration + null + LL margin + calibration) passes ≤5% of refits; the old gate passes much more.
- *Deciding metric:* gate-pass rate over 100 circular-shift refits (0–5 expected), compared with old-gate rate; binomial 95% upper bound.
- *Pass/fail rule:* protocol accepted if upgraded pass rate ≤ 5/100 (and ≤1/20 in a 20-refit screen); if >5%, tighten alpha/gate before any promotion.
- *Expected cost:* 20 full refits at 4h/1h ~1–2 CPU-hours; 100 refits with a frozen HGB and capped iterations or a logistic surrogate ~2–4 CPU-hours (must be cached; never rerun ad hoc).

**H3 — The 300-trade floor is underpowered for PF 1.10 at fleet dispersion.**
- *Statement:* Using the fleet's realized +0.121/−0.188 USDT win/loss sizes, a true PF 1.10 edge yields ~20% power at n=300 for the 95% LB>0 clause; ~2,855 sequential trades are needed for 80% power.
- *Deciding metric:* simulated power at n=300, 1,249, 2,855 (one-sided α=0.05); required n for 80%.
- *Pass/fail rule:* H3 confirmed if simulated power(300) < 0.80 and required n > 300 (verdict: keep 300 as floor but require power report and accept INCONCLUSIVE; do not promote on 300 trades unless observed CI clears zero); rejected if power(300) ≥ 0.80.
- *Expected cost:* < 1 CPU-second analytic/monte-carlo simulation; no refits.

**H4 — Deflated Sharpe and CSCV-PBO would have rejected the E0/E8 apparent passes.**
- *Statement:* Treating E0's 42 cells and E8's 6 tier×floor cells as trial families, the winning cells fail DSR ≥ 0.95 and/or PBO ≤ 0.05 under per-period returns matrices.
- *Deciding metric:* DSR using N=42 (E0) and N=6 (E8), PBO from S=10 CSCV on the aligned return matrix; Holm-adjusted p across cells.
- *Pass/fail rule:* H4 confirmed (selection-bias correction works as intended) if at least one apparent winner has DSR < 0.95 or PBO > 0.05 and no cell survives Holm; H4 rejected if a cell survives all three.
- *Expected cost:* rerun/recover per-cell metrics on 1h holdout (~10 CPU-min if result matrices are saved; otherwise one E0-style sweep ~30–60 CPU-min).

**H5 — BTC-only 5m calibration does not transfer to alt perps.**
- *Statement:* On a chronological holdout of non-BTC symbols, the current BTC-trained 5m model has ECE > 0.02 (and unreliable deciles), so the ECE gate fails without per-symbol retraining/calibration.
- *Deciding metric:* 15-bin ECE overall and per symbol; max decile gap; Brier and LL vs base rate.
- *Pass/fail rule:* H5 confirmed if pooled alt ECE ≥ 0.02 or ≥20% of symbols with ≥30 rows have ECE ≥ 0.05; rejected if pooled ECE < 0.02 and no decile gap > 0.05 with n≥30.
- *Expected cost:* inference-only scoring of ~1M 5m rows on CPU (tens of minutes) plus data validation; no training.

## Implementation notes

### 1. Predeclared gate (binding for E14+)

All of the following must hold on the **single chronological holdout** using the **sequential non-overlapping book** and **base cost tier**:

| Code | Gate | Rule |
|------|------|------|
| G1 | Net expectancy | `μ_net > 0` **and** day-block bootstrap 95% CI lower bound `> 0` |
| G2 | Profit factor | `PF ≥ 1.10` (point estimate); report PF CI |
| G3 | Trade floor | `n_trades ≥ 300` sequential non-overlapping trades; report MinTRL/power |
| G4 | Calibration | `ECE < 0.02` (15 equal-width bins) and decile table disclosed |
| R1 | Information | Holdout LL strictly better than base rate and incumbent on identical rows, paired-block-bootstrap LB > 0; Brier reported |
| R2 | Concentration | Top-symbol P&L share `< 40%`; `≥ 60%` of traded symbols positive |
| R3 | Null | Shifted-label gate-pass rate `≤ 5%` over ≥20 refits (≥100 for promotion) |
| R4 | Selection | `DSR ≥ 0.95` with N = all family trials; `PBO ≤ 0.05` when family N ≥ 5; Holm p < 0.05 for confirmatory family |
| R5 | Cost/capacity | Net still > 0 at 1.5× base costs; break-even cost ≥ 2× base; size ≤ 0.5% of 5m quote volume (or book-depth cap) |

Verdict: **PROMOTE** iff G1–G4 and R1–R5 all pass; **REJECT** if any statistical/economic gate fails with adequate data; **INCONCLUSIVE** if n < 300, MinTRL > observed T, or CI is too wide to decide — INCONCLUSIVE never promotes and does not authorize holdout reuse.

### 2. Sequence from candidate to promoted

1. **Freeze data + label + costs.** Record SHA-256 of feature/label arrays, symbol list, date range, cost tier, code commit (read-only artifacts). Write a pre-registration card *before* fitting.
2. **Dev-only screening.** Purged walk-forward folds + CPCV (N=6,k=2 → 15 fits) on the development block; incumbent vs candidate on identical rows. Candidate must beat base rate and incumbent (LL/Brier) with paired block bootstrap. No holdout contact.
3. **Ledger write.** One JSONL line per configuration (including hyperparameter cells and failed variants). Assign `family_id`, `trial_index`, `n_family`.
4. **Selection-bias pass.** Compute CSCV-PBO over the family matrix, DSR with N=n_family, Holm across confirmatory candidates; compute MinTRL. Cap: at most **20 development candidate configurations per pre-registered family per quarter**; the 21st starts a new family and new holdout vintage.
5. **Pre-registration lock.** Candidate card, script hash, seed, block length, bootstrap reps, and gate table frozen; holdout token issued (one look).
6. **Single holdout evaluation.** Run the pre-registered script once. Holdout is **burned immediately** after this run, pass or fail: `holdout_looks_used = 1`. Any edit, retry, or additional gate triggers REJECT for that vintage. A revised candidate may only use a *new* future holdout vintage, never the old one.
7. **Paper/forward confirmation.** A PROMOTE decision requires ≥2 weeks of paper trading at the same cost assumptions (brief §6.4) with no risk-limit breach; then enable behind a feature flag with rollback. Any later retrain re-enters this protocol; retraining must not reuse burned holdouts.
8. **Holdout budget rule (one sentence):** zero holdout looks during candidate search, exactly **one** confirmatory look per holdout vintage, and the vintage is burned on that look; after a rejection the next candidate must wait for a new vintage carved from future data.

### 3. Ledger line every attempt must write (append JSONL; mirror in `LEDGER.json`)

Required keys: `experiment_id`, `date`, `lane`, `family_id`, `trial_index`, `n_family`, `hypothesis`, `data_vintage`, `feature_hash`, `label_spec`, `cost_tier`, `split_scheme`, `holdout_id`, `holdout_looks_used`, `metrics`, `gate_results`, `verdict`, `failure_reason`, `artifacts`.

```json
{"experiment_id":"E14","date":"2026-12-27","lane":"L07","family_id":"5m-alt-hgb-v1","trial_index":1,"n_family":12,"hypothesis":"H1","data_vintage":"5m-35sym-2026-12-27","feature_hash":"sha256:...","label_spec":"fee_aware_tb_1.5_1.0_h24","cost_tier":"futures_5bps_2bps","split_scheme":"purged_wf+CPCV(6,2)+holdout_v3","holdout_id":"v3-2026-10..2026-12","holdout_looks_used":1,"metrics":{"n_trades":312,"net_expectancy_usdt":0.0041,"ci95":[-0.0021,0.0103],"pf":1.08,"ece":0.018,"ll_margin":0.0031,"brier":0.239,"top_symbol_share":0.31,"positive_symbol_share":0.63,"null_pass_rate":0.0,"dsr":0.71,"pbo":0.22},"gate_results":{"G1":false,"G2":false,"G3":true,"G4":true,"R1":true,"R2":true,"R3":true,"R4":false,"R5":true},"verdict":"REJECT","failure_reason":"G1 LB<=0; G2 PF<1.10; DSR<0.95","artifacts":["results/e14_meta.json","results/e14_run.log","results/e14_trades.csv"]}
```

### 4. Result-file template (`E<n>_RESULT.md`)

```markdown
# E<n> — <one-line question>
**Status:** COMPLETE — <PROMOTE|REJECT|INCONCLUSIVE> (<date>) · **Family:** <id> · **Trial:** <k>/<n_family>
## Pre-registration (written before the run)
Hypothesis, candidate vs incumbent, primary metric, gate table, cost tier, data/feature/script hashes, seed, N_family, holdout_id, planned looks = 1.
## Setup
Universe/symbols, date range, rows, label spec (H bars), split scheme (blocks, purge/embargo in candles), sequential book rule, cost/slippage assumptions.
## Result — gate table
| Gate | Metric | Value | 95% CI | Threshold | Pass |
|---|---|---|---|---|---|
(G1..G4, R1..R5, plus log loss/brier/base-rate, MinTRL/power, decile calibration table, top-symbol share)
## Selection-bias diagnostics
N trials, DSR, PBO (S, combinations), Holm-adjusted p, null pass count/refits.
## Cost, capacity, robustness
Base vs 1.5×/2× cost, break-even multiple, participation cap, symbol/quarter breakdown.
## Decision and consequence
PROMOTE/REJECT/INCONCLUSIVE + failure_reason; holdout burned status; artifact paths (meta.json, trades.csv, log).
```

### 5. Libraries and defaults (CPU-only, 16 threads; no installs performed)

| Need | Use | Version (checked 2026-12-27) | Status in repo venv |
|------|-----|------------------------------|---------------------|
| Chronological baseline | `sklearn.model_selection.TimeSeriesSplit` (gap parameter) | scikit-learn 1.9.0 | installed |
| Candle-grouped purged folds | repo `TimeGroupedSplit` / `chronological_blocks` | repo code (0.3.0) | installed |
| CPCV | `skfolio.model_selection.CombinatorialPurgedCV` or repo implementation | skfolio 1.18.6 | not installed (PyPI 1.18.6) |
| DSR/PSR/expected max SR | `skfolio.measures` (`deflated_sharpe_ratio`, `probabilistic_sharpe_ratio`) or formula above | skfolio 1.18.6 | not installed |
| Stationary/block bootstrap | `arch.bootstrap.StationaryBootstrap` / `CircularBlockBootstrap` or numpy implementation | arch 9.0.0 | not installed |
| Multiple testing | `statsmodels.stats.multitest.multipletests` (Holm, fdr_bh); `scipy.stats` | statsmodels 0.15.0; scipy 1.18.1 | statsmodels not installed; scipy installed |
| Model | HistGradientBoostingClassifier | scikit-learn 1.9.0 | installed |
| Conformal (optional) | `mapie` | mapie 1.6.0 | not installed |
| Avoid | `mlfinlab` (PyPI name not resolvable at check; licensing/commercial constraints) | — | not installed |

Defaults: bootstrap reps 10,000; seed 20261227 (hash into ledger); CPCV N=6,k=2 screen → N=8,k=2 confirm; CSCV S=10; null refits ≥20 (promotion ≥100); trade-block mean length max(24 bars, 1 day) and symbol-cluster cross-check; ECE bins 15 equal-width + 10 equal-frequency deciles; report all numbers at 4 significant digits with CI. Estimated CPU cost: purged 5-fold ~5 HGB fits; CPCV 15 fits ~15–30 CPU-min at 1h/35sym; full 5m 248-symbol retrains must be budgeted separately and are not justified by any gate pass here.

## Risks and open questions

- **Multiple-testing ledger completeness:** E0–E13 have already consumed looks; any continuation must count historical trials (E0's 42 cells, floors, seeds) or declare a clean new family with a fresh future holdout. Risk of under-counting N remains if exploratory notebooks are not ledgered.
- **Symbol cross-section:** CPCV/CSCV on time slices assumes cross-sectional dependence is handled by evaluating aligned per-period P&L; if symbols are highly correlated, effective N and PBO uncertainty widen. Choose S conservatively and report symbol-clustered CIs.
- **5m data availability:** only 7 pairs have 5m files; the 35-symbol/248-symbol alt universe needs new 5m ingestion before H5 and before any promotion; coverage gaps could bias the holdout. Null result on 1h/4h does not prove 5m has edge (E7/E9 show costs worsen at finer resolution).
- **Cost model:** 9.7 bps observed round trip is an aggregate; maker fills, funding, partial fills, and alt slippage are not captured. Capacity rule uses quote volume as a proxy where L2 depth is absent; require live paper-trade slippage audit before sizing.
- **Gate calibration tension:** PF ≥ 1.10 and 95% LB > 0 at only 300 trades are jointly hard (power ~20% for a true PF 1.10 edge). The protocol intentionally lets such candidates come back INCONCLUSIVE rather than lowering the bar; the open question is whether to raise the trade floor to ~1,300–2,900 for promotion or accept longer paper runs.
- **PBO/DSR unit sensitivity:** P&L series (daily vs per-trade vs R-multiples) changes SR and DSR; pre-register the unit (per-trade net USDT/R and daily equity) and report both, using the conservative one for the gate.
- **Unresolved access gaps:** SSRN/Wiley/OUP/T&F pages returned 403 from this host; formulas were checked from author PDFs and standard definitions. Re-verify DOI metadata before external publication. No code, config, or data was modified; the only file written is this memo.
