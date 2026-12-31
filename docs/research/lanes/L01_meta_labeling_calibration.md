# L01 — Meta-Labeling, Probability Calibration and Bet Sizing for the 5m Crypto-Perp Model

**Scope:** research memo for the 5m directional model and the 40-bot sandbox fleet.
**Repo grounding:** `docs/MODEL_IMPROVEMENT_BRIEF.fa.md`, `src/signal-ml/src/crypto_signal/labeling/*`, `modeling/calibration.py`, `modeling/splitting.py`, `training/barrier_pipeline.py`, `research_lab/experiments/E0–E13`, `config_5m.toml`, and the .NET scanner (`MarketScannerService.cs`, `BotTickExecutor.cs`). Read-only inspection; no code, data, config, training or deployment was changed by this memo.

## Sources

1. **The 10 Reasons Most Machine Learning Funds Fail** — Marcos López de Prado, GARP whitepaper (2018; SSRN 3104816). URL: https://www.garp.org/hubfs/Whitepapers/a1Z1W0000054x6lUAA.pdf — type: primary — retrieved: 2026-12-27.
2. **Advances in Financial Machine Learning** — Marcos López de Prado, Wiley (2018), Ch. 3 labeling, Ch. 4 sample weights, Ch. 7 cross-validation, Ch. 10 bet sizing. URL: https://books.google.com/books/about/Advances_in_Financial_Machine_Learning.html?id=oU9KDwAAQBAJ — type: primary — retrieved: 2026-12-27.
3. **Meta-Labeling: Theory and Framework** — Jacques François Joubert, Journal of Financial Data Science (2022). URL: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4032018 — type: primary — retrieved: 2026-12-27 (abstract page returned HTTP 403; bibliographic metadata confirmed via search index).
4. **hudson-and-thames/meta-labeling** — reference code accompanying the JFDS meta-labeling papers. URL: https://github.com/hudson-and-thames/meta-labeling — type: practitioner — retrieved: 2026-12-27.
5. **Predicting Good Probabilities with Supervised Learning** — Alexandru Niculescu-Mizil and Rich Caruana, ICML 2005. URL: https://ams.confex.com/ams/pdfpapers/88928.pdf — type: primary — retrieved: 2026-12-27.
6. **Beta calibration: a well-founded and easily implemented improvement on logistic calibration for binary classifiers** — Meelis Kull, Telmo de Menezes e Silva Filho and Peter Flach, AISTATS 2017 (PMLR 54). URL: https://proceedings.mlr.press/v54/kull17a.html — type: primary — retrieved: 2026-12-27.
7. **On Calibration of Modern Neural Networks** — Chuan Guo, Geoff Pleiss, Yu Sun and Kilian Q. Weinberger, ICML 2017 (PMLR 70). URL: https://proceedings.mlr.press/v70/guo17a.html — type: primary — retrieved: 2026-12-27.
8. **The Kelly Criterion in Blackjack Sports Betting, and the Stock Market** — Edward O. Thorp, Handbook of Asset and Liability Management chapter (2006/2007). URL: https://gwern.net/doc/statistics/decision/2006-thorp.pdf — type: primary — retrieved: 2026-12-27.
9. **The Probability of Backtest Overfitting** — David H. Bailey, Jonathan M. Borwein, Marcos López de Prado and Qiji Jim Zhu (2015; Journal of Computational Finance 2017). URL: https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf — type: primary — retrieved: 2026-12-27.
10. **The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality** — David H. Bailey and Marcos López de Prado, Journal of Portfolio Management (2014). URL: https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf — type: primary — retrieved: 2026-12-27.
11. **Probability calibration** — scikit-learn user guide (CalibratedClassifierCV, FrozenEstimator, sigmoid/isotonic). URL: https://scikit-learn.org/stable/modules/calibration.html — type: practitioner — retrieved: 2026-12-27.

**Retrieval note:** all URLs above were contacted on 2026-12-27. The GARP PDF, the ICML/Niculescu-Mizil PDF, the two PMLR papers, the Thorp PDF, both Bailey PDFs, the scikit-learn page and the GitHub repository returned readable content. SSRN 4032018 returned HTTP 403, O’Reilly chapter pages returned HTTP 403, and the PM Research PDF returned HTTP 403; SSRN metadata was confirmed by search-index title/author fields, and the book metadata by the Google Books page. No source was used for wording that was not present in the retrieved document or in the repository.

## Findings

### 1. The repo already contains most of the methodological pieces, but they are not wired together

- `labeling/triple_barrier.py` already implements ATR-at-`t` barriers, the adverse-wins tie rule, timeout mark-to-market, and an `r_multiple` outcome; `config_5m.toml` sets `max_horizon = 72`, `pairs_per_candle = 3`, `grid_atr = [0.5, 1.0, 1.5, 2.0, 3.0]`, and `calibration_method = "isotonic"`.
- `labeling/meta_label.py` already defines `net_return_atr` and `meta_profitable = net_return_atr > 0`, but it is a standalone module: the training pipeline still fits the 3-class barrier classifier plus a separate points regressor, and no code path consumes `meta_profitable`.
- `modeling/calibration.py` already uses a three-block fit/calibrate/assess design with purge gaps, `FrozenEstimator`, unweighted estimator fitting, ECE, and a refusal to accept a calibrator that shrinks coverage by more than 10%.
- `modeling/splitting.py` already splits on distinct candle timestamps and purges in candles (`TimeGroupedSplit`, `chronological_blocks`), which is the right unit for overlapping barrier labels.
- What is missing is not a paper concept. The missing links are: (a) cost-aware labels priced with each robot’s real bracket and real execution costs, (b) uniqueness weights and a sequential bootstrap, (c) out-of-fold primary predictions feeding the meta-learner, (d) a calibrated-probability EV gate replacing `Score >= 0.05`, (e) fractional-Kelly sizing after the EV gate, and (f) 5m data for the symbols actually scanned.

### 2. Calibration cannot repair the current model’s economics

- E13 (`research_lab/experiments/E13CAL_RESULT.md`) is the relevant negative result: on 1h fee-aware labels, the incumbent was already well calibrated (holdout ECE **0.00363**), temperature scaling made ECE worse (**0.00896**), isotonic made ECE worse (**0.00478**) and collapsed floor-0.40 coverage from **0.471** to **0.054**. All three calibration gates failed; serving was left unchanged.
- The served 5m model reports confidence around **0.46** while the fleet’s realised win rate is **38.7%**. That gap is not evidence that a better calibrator is missing. It is what happens when a model trained on `symbols = ["BTCUSDT"]` is served to 248 perps, with a 1.5/1.0 ATR scanner bracket while bots execute other brackets, and with 24% of trades exiting on a negative-expectancy time stop. Those are covariate-shift, bracket-mismatch and execution/label problems.
- Calibration is a monotone map from score to observed frequency; it adds no rank information. If the ranking under the score has no edge, a calibrator can make the probability honest while the expected value stays negative. ECE is therefore a necessary reporting gate, not a strategy gate.

### 3. The points head and the `Score >= 0.05` gate are mis-specified

- The served bundle’s points head has holdout Spearman **−0.0098**, MAE **1.09R**, mean prediction **0.0084R** against realised **0.0112R**: it is effectively a noisy constant, not a ranking signal.
- `ScannerSignal.Score = ExpectedPoints` and `BotTickExecutor.cs` line 423 requires `Score >= ScannerMinimumScore` (0.05 in Development). Mean Score today is **0.041**, so almost every signal is rejected, and the ones that pass are selected by noise in a near-constant regressor. `ModelMinimumConfidence` and `ModelMinimumExpectedPoints` are both 0 in the scanner options, so the only effective filter is this broken score floor.
- The scanner prices signals at **1.5 ATR TP / 1.0 ATR SL** (`ScannerOptions`), while the main bot trades 2.0/2.0 and fleet bots range roughly 1.5/1.0 to 3.0/2.0. A probability produced for one bracket is not the win probability for another bracket. The EV gate must be computed per bracket.
- The right gate is expected value after costs, using calibrated probabilities and realised payoff asymmetry; a raw probability floor (0.05, 0.46 or 0.50) is not scale-invariant across brackets, costs and symbols.

### 4. The realised economics require a much higher hit rate than 38.7%

- For the main bot, realised wins average **0.67R** and realised losses **0.96R**; the realised win/loss ratio is **0.64**, not the designed 1.0. The break-even win rate at those realised payoffs is `0.96 / (0.67 + 0.96) = 58.9%`, not 50%.
- With a 1.5/1.0 ATR bracket and round-trip cost of roughly 0.4 ATR (the 1h assessment’s estimate), break-even is `(1.0 + 0.4) / (1.5 + 1.0) = 56%` before the 0.67/0.96 execution haircut. With a 2.0/2.0 bracket the same 0.4 ATR cost is 0.2R, so break-even is `(1.0 + 0.2) / 2.0 = 60%`. The exact cost must be measured per symbol and robot; `config_5m.toml` carries `fee_rate = 0.001` and `slippage_rate = 0.0005` per side, whereas the 357-trade ledger shows only about **9.7 bps round-trip fees** — a large discrepancy that must be reconciled before labels can be trusted.
- Time-stop exits are **24% of trades** (85 trades), with average P&L **−0.047 USDT** and a **28.2%** win rate. A label set that treats timeouts as “no trade” or drops them flatters results; the repo’s triple-barrier doc already records that dropping timeouts on BTC 1h invents apparent profit. Timeouts must be marked to market in both labels and evaluation.
- Overlap is severe at 5m: `max_horizon = 72` candles and `pairs_per_candle = 3` means a single candle’s feature row can appear in many barrier labels whose intervals overlap dozens of candles. Row counts are not independent observations; the effective sample size is closer to the number of candles than to the number of emitted rows.

### 5. Data coverage is the binding constraint for any multi-symbol claim

- The brief records that only **7 symbols** have 5m files (BTC/ETH/BNB/SOL/XRP/ADA/DOGE), while the scanner evaluates **248 symbols** and the fleet trades 40 bots across them. The 5m model itself was trained on BTCUSDT only.
- A strict 5m holdout on BTC (or even the 7 available symbols) cannot establish calibration or EV for the alt universe that produced the losses (`SKYAIUSDT`, `SQDUSDT`, `INITUSDT`, `UBUSDT` are concentrated losers). Meta-labeling, purged CV and beta calibration do not create data for those symbols. The first decision is therefore: restrict the traded universe to symbols with 5m history, or acquire and validate 5m history for the traded universe.
- E0–E13 (14 recorded experiments, all rejected) already establish that the wall is label economics and costs rather than model capacity on the old data. Repeating deep-model or calibrator work on the same BTC/1h-like setup is the least promising path.

### 6. What would actually move the real-holdout gate

The gate is: net expectancy > 0 with 95% lower bound > 0, profit factor ≥ 1.10, and ECE < 0.02, on an untouched holdout. Ranked by expected effect:

1. **Universe + bracket + cost alignment (highest, prerequisite).** Train and evaluate on the symbols actually traded; compute labels with the actual robot bracket and actual fees/spread/slippage/funding; include timeout mark-to-market. Without this, any model probability is for a different bet than the one placed. This fixes the 46% vs 38.7% gap before calibration is even considered.
2. **EV-based gating per bracket instead of `Score >= 0.05`.** Even a modest ranking edge can be concentrated by requiring `EV_net > 0` (with a lower confidence bound), and the threshold is derived from payoff and cost rather than an arbitrary 0.05. This directly affects which trades reach the fleet and is cheap to implement once calibrated probabilities exist.
3. **Cost-aware meta-labeling with out-of-fold primary probabilities, uniqueness weights and purged/embargoed evaluation.** This is the correct way to separate side from size and to estimate `P(net profitable | primary side, setup)`. It can raise precision and give a probability that is meaningful for sizing, but it only works if the primary direction has some recall/edge and if the meta labels are built on the actual bracket/cost.
4. **Calibration after domain shift (medium).** Use unweighted HGB probabilities first; compare raw vs Platt vs beta vs isotonic vs temperature on a target-universe assessment block. Expect little gain on a well-behaved raw GBDT (E13), and expect isotonic to overfit small alt samples. The gate is ECE < 0.02 in the decision region, not global ECE alone.
5. **Fractional-Kelly sizing after the EV gate passes (last).** Sizing changes risk, drawdown and compounded return; it cannot make a negative-EV trade positive. With the realised 0.67/0.96 payoff and p = 0.46 the Kelly fraction is negative, so the correct size is zero. This lever only matters once expectancy is positive.
6. **Deep models / more capacity (lowest).** TCN, LSTM, TFT and 4y-burst variants have already been rejected (E3/E6 and prior report). Nothing in this memo suggests capacity is the binding constraint.

## Formulas

### Labels and cost-aware meta-label

For a row at candle `t`, direction `d ∈ {+1, −1}`, entry `P0`, ATR `A0`, barrier multiples `m_tp`, `m_sl`:

```
TP price = P0 + d * m_tp * A0
SL price = P0 - d * m_sl * A0
```

Walk forward at most `H` candles. If TP is touched first, `R_gross = +m_tp / m_sl`; if SL is touched first, `R_gross = -1`; if the vertical barrier is reached, `R_gross = d * (P_T - P0) / (m_sl * A0)`. Ties are resolved against the position (adverse barrier wins), matching `domain/barriers`.

Let `C` be round-trip cost in quote currency (fees + spread + slippage + funding over the holding window). Then:

```
c_atr = C / A0
c_R   = C / (m_sl * A0)
R_net = R_gross - c_R
meta_label = 1[R_net > delta]        # delta is a minimum economic margin, default 0
```

The current `meta_label.py` uses `fee_atr` only; it should become `cost_atr` with the components above. Keep `target` (1 = TP first, −1 = SL first, 0 = timeout) for the existing three-class model and wire `R_net`/`meta_label` into training. Do not drop timeouts; marking `R_net` at `P_T` already preserves the timeout branch.

### Break-even probability and EV gate

For TP-first probability `p`, with `w = m_tp/m_sl` (net of cost in R) and `l = 1` (or realised loss `l = 0.96R`):

```
E[R] = p * w - (1 - p) * l - c_R
p_be = (l + c_R) / (w + l)
```

Examples: 1.5/1.0, `c_atr = 0.4` → `p_be = 1.4 / 2.5 = 56%`; 2.0/2.0, `c_atr = 0.4` → `c_R = 0.2`, `p_be = 1.2 / 2.0 = 60%`. Using realised `w = 0.67R`, `l = 0.96R` and no extra cost → `p_be = 0.96 / 1.63 = 58.9%`.

For a three-outcome model with calibrated probabilities `p_tp, p_sl, p_to` and timeout expectation `r_to`:

```
EV_ATR = p_tp * m_tp - p_sl * m_sl + p_to * E[r_to | timeout] - c_atr
Trade only if EV_L > 0, where EV_L is the 95% lower-bound EV.
```

For a two-outcome meta probability `p_meta = P(R_net > 0)` and realised payoff ratio `w/l`:

```
EV_R = p_meta * w - (1 - p_meta) * l
Gate: p_meta_L > p_be = l / (w + l)   (equivalently EV_L > 0)
```

### Calibration metrics and maps

```
ECE = sum_b (n_b / N) * |mean(y in bin b) - mean(p in bin b)|
MCE = max_b |mean(y in bin b) - mean(p in bin b)|   (report only bins with n_b >= 100)
Brier = (1/N) * sum_i (p_i - y_i)^2
Log loss = -(1/N) * sum_i [y_i log p_i + (1-y_i) log(1-p_i)]
```

- **Platt / sigmoid:** `p = sigma(a * s + b)`, where `s` is logit(raw) or the score and `sigma(z) = 1/(1+e^{-z})`. Two parameters; low variance; assumes a sigmoid-shaped distortion; does not contain the identity for an already-calibrated score and can uncalibrate it.
- **Isotonic:** `p = argmin_g sum_i (y_i - g(s_i))^2` over nondecreasing step functions. Nonparametric; needs a large, representative calibration set; overfits small samples, creates ties/flat steps, and cannot extrapolate outside the score range.
- **Beta:** `p = sigma(a * ln(s) - b * ln(1 - s) + c)`, with `s` clipped to `(eps, 1-eps)` and `a, b >= 0`; includes identity at `a = b = 1, c = 0`. Three parameters; better small-sample behavior than isotonic for skewed scores; fails at exact 0/1 and if constrained incorrectly.
- **Temperature:** `p = sigma(logit(p_raw) / T)` (binary) or `softmax(z / T)` (multiclass). One parameter; strictly monotone, so it preserves AUC and ranking and cannot fix an intercept/class-prior shift or asymmetry. It can only soften or sharpen confidence.
- **HGB note:** `class_weight="balanced"` changes the probability scale; fit probability-producing estimators unweighted (`class_weight=None`) and put sample weights only where they are justified. The repo’s `calibration.py` already documents that balanced weights plus isotonic destroyed the top of the range on its earlier data.

### Sample uniqueness and sequential bootstrap

For label `i` with interval `[t_i0, t_i1]` (in candle units):

```
c_t = sum_i 1{t_i0 <= t <= t_i1}
u_{i,t} = 1 / c_t   if i is active at t, else 0
u_bar_i = (sum_t u_{i,t}) / (sum_t 1{t in [t_i0, t_i1]})
w_i ∝ u_bar_i            # optionally w_i ∝ |R_net_i| * u_bar_i
```

Normalize weights to mean 1. For the sequential bootstrap, draw `M` rows one at a time; after each draw update the overlap counts and recompute each candidate’s conditional average uniqueness; sample with probability proportional to that conditional uniqueness. Report average uniqueness and effective sample size (`(sum w)^2 / sum w^2`) before and after.

### Purged / embargoed CV and CPCV

- **Purge:** remove from training every label whose interval overlaps the validation interval; equivalently require a gap of at least `max_horizon` candles between train and validation (the repo uses `gap` in distinct candles).
- **Embargo:** after a validation block, remove training labels for `h` additional candles (e.g., `h = max_horizon` or ~1% of the test block) when training data exists on the future side, as in K-fold/CPCV. In strictly expanding walk-forward there is no future-side training data, but the pre-validation purge is still mandatory.
- **CPCV:** partition the series into `N` consecutive groups; choose `k` groups as the test set. The number of splits is `C(N,k)`; the number of backtest paths is `phi(N,k) = (k/N) * C(N,k) = C(N-1,k-1)`. Use the distribution of path metrics, not a single walk-forward path, and correct for trials with the Deflated Sharpe Ratio / PBO.

### Fractional Kelly and p-to-size

For a bet risking one unit of R, with net win `w`, net loss `l`, and win probability `p`:

```
f* = (p * w - (1 - p) * l) / (w * l)
```

If `l = 1` and `w = a` (reward-to-risk), `f* = (p(a + 1) - 1) / a`; for a 1:1 bet, `f* = 2p - 1`. Use a fractional multiplier `lambda` (typically 0.25–0.5) and a hard cap:

```
f = clip(lambda * f*(p_L, w, l), 0, f_max)
risk_amount = f * equity
contracts = risk_amount / (stop_distance * contract_multiplier)
```

Use a lower confidence bound `p_L` rather than the point estimate. For a binomial win rate with `n` observations and `z = 1.96`:

```
p_L = (p + z^2/(2n) - z * sqrt(p(1-p)/n + z^2/(4n^2))) / (1 + z^2/n)
```

If `f* <= 0`, size is zero. Also cap notional by liquidity (e.g., a fraction of 1-minute volume or order-book depth), apply a portfolio-level cap because concurrent bot signals are correlated, and consider volatility targeting. With the current realised `w = 0.67`, `l = 0.96`, `p = 0.46`, `f* = (0.46*0.67 - 0.54*0.96)/(0.67*0.96) = -0.327`, so the correct size is **0** until the edge is proven.

## Hypotheses

### H1 — Cost-aware meta-labeling plus per-bracket EV gate beats the current Score gate on the real holdout

- **Statement:** On an untouched 5m holdout covering the traded universe, a two-stage model (primary side + meta `P(R_net > delta)`) trained with actual bracket/cost labels, uniqueness weights and purged CV will produce `EV_net_R > 0` (95% lower bound > 0) and `PF >= 1.10`, while the current `Score >= 0.05` baseline does not.
- **Deciding metric:** net expectancy in R per trade with 95% block-bootstrap lower bound; profit factor; number of trades; ECE of the meta probability.
- **Pass/fail rule:** Pass only if 95% LCB(EV) > 0, PF ≥ 1.10, ≥100 holdout trades, and ECE < 0.02 on the target-universe holdout. Fail if any condition fails; do not deploy.
- **Expected cost:** 3–5 days (5m data collection for target universe, label rerun, two model fits, holdout backtest); CPU-only, low compute.

### H2 — Meta-labeling improves precision over a calibrated primary model alone

- **Statement:** Given the same primary side predictions and cost-aware labels, adding a secondary meta-model on out-of-fold primary probabilities and setup features improves log-loss and net expectancy relative to gating the calibrated primary probability directly.
- **Deciding metric:** Δ log-loss (meta vs primary-calibrated), precision at matched coverage, net expectancy, meta-model ECE, and coverage (trades kept).
- **Pass/fail rule:** Pass if meta log-loss improves by at least 0.005, net expectancy improves by at least 0.05R, and coverage does not fall by more than 10% relative at the chosen EV threshold. Fail if improvement is within noise or comes only from shrinking coverage.
- **Expected cost:** 2–3 days (out-of-fold stacking with purged folds, meta HGB/logistic fit, calibration and backtest); risk of leakage if in-sample primary probabilities are used.

### H3 — A constrained calibrator repairs ECE in the decision region without hurting log-loss or coverage

- **Statement:** For a fixed 5m model trained on the traded universe, raw unweighted HGB probabilities are compared with Platt, beta, isotonic and temperature scaling on a purged three-block split. At least one calibrator lowers decision-region ECE versus raw while not worsening log-loss or coverage.
- **Deciding metric:** ECE over the decision region (`p >= p_be`), log-loss, Brier score, coverage at the EV threshold; reliability slope/intercept.
- **Pass/fail rule:** Pass if selected calibrator has decision-region ECE < 0.02 and log-loss strictly better than raw and coverage loss ≤10%. If raw is already calibrated (as in E13), record “no calibrator” and reject unnecessary calibration; do not ship a calibrator that only shifts coverage.
- **Expected cost:** 1 day, reuses `calibration.py` blocks; low compute. The prior is that raw HGB is already close, so a negative result is the expected and useful outcome.

### H4 — Uniqueness weighting / sequential bootstrap improves out-of-sample fit on overlapping 5m labels

- **Statement:** Training the primary/meta classifier with average-uniqueness weights (and optionally sequential-bootstrap samples) improves purged holdout log-loss or net expectancy relative to unweighted training on the same rows.
- **Deciding metric:** Δ log-loss, Δ Brier, Δ EV_R, average uniqueness, effective sample size; calibration by regime.
- **Pass/fail rule:** Pass if Δ log-loss ≥ 0.003 or Δ EV_R ≥ 0.03R with 95% LCB > 0, without coverage loss >10% or effective sample size collapse below 50% of unweighted. Fail if weights mostly downweight the recent regime or shrink effective n too far.
- **Expected cost:** 1–2 days; requires concurrency computation and sequential bootstrap; may require reducing `pairs_per_candle` or `max_horizon` if overlap is extreme.

### H5 — Fractional Kelly sizing improves risk-adjusted return once an EV-positive strategy exists

- **Statement:** After H1/H2 passes, sizing positions by fractional Kelly (`lambda = 0.25–0.5`, `p_L`, cap on equity risk) increases Sharpe and reduces max drawdown versus fixed fractional size, while never sizing negative-EV trades.
- **Deciding metric:** Sharpe (or return/MDD), maximum drawdown, profit factor, turnover, leverage, fraction of trades with zero size; per-trade expectancy must remain positive.
- **Pass/fail rule:** Pass if Sharpe improves by at least 0.2 and max drawdown worsens by no more than 20% relative, with no increase in ruin/leverage-limit breaches. Fail if estimation error in `p` or payoff causes overbetting or higher drawdown.
- **Expected cost:** 1–2 days simulation/paper trading after the EV strategy is established; must be staged after H1 and blocked if EV is negative.

### H6 — Per-bracket EV threshold beats any single probability or Score floor across the fleet’s bracket mix

- **Statement:** Computing `EV_net_R` separately for each robot’s bracket (e.g., 1.5/1.0 vs 2.0/2.0) and gating on `EV_L > 0` yields higher holdout expectancy and PF than a single global `Score >= 0.05` or a single probability floor, when both use the same model.
- **Deciding metric:** Net expectancy per bracket, PF, win rate, number of accepted trades, rejection reason mix; false-reject rate for positive-EV trades.
- **Pass/fail rule:** Pass if per-bracket EV gate has 95% LCB(EV) > 0 and PF ≥ 1.10 on holdout and dominates the single-threshold rule in at least two brackets without reducing total accepted positive-EV trades by more than 20%. Fail if bracket-cost estimates are too noisy to rank.
- **Expected cost:** 0.5–1 day after calibrated probabilities and per-bot bracket metadata exist; low modeling cost, medium API/serving work.

## Implementation notes

1. **Fix the evidence loop first.** Resolve the online-learning `PermissionError` on `/app/artifacts/online/trade_samples.jsonl` (container uid=100 vs volume uid=1000, per brief F8) and verify trade outcomes are appended. Build a frozen baseline ledger from DB: symbol, direction, robot bracket, entry/exit price and time, fees, funding, exit reason, realised R, timeout flag. Do not change strategy code before this baseline is reproducible.
2. **Make the label match the bet.** Extend `triple_barrier.py` and `meta_label.py` with a `CostModel` per symbol (maker/taker fee, spread, slippage, funding over expected hold). Compute `c_atr`, `R_net`, `meta_profitable`; keep `target` 1/0/−1 for the existing classifier but never use idealized `R` for the probability head. Validate with the existing adverse-tie and timeout rules; assert timeouts are not dropped. Reconcile the 30 bps config cost against the observed ~9.7 bps live fee before choosing a cost number; use conservative bounds.
3. **Acquire the right data.** Inventory 5m history for the target universe; the repo currently has only 7 symbols. Fetch Binance USDT-M 5m klines for a liquid top-N perp set (BTC/ETH plus major alts) with the documented proxy, record coverage and missing-symbol rate, and only then train a pooled model. If data cannot be obtained, restrict the scanner/bots to the available 7 symbols; do not serve a BTC-only model to 248 symbols and call the result multi-symbol validation.
4. **Respect candle-time splitting and overlap.** Use `TimeGroupedSplit` with `gap >= max_horizon = 72` candles and add an embargo for K-fold/CPCV; keep the strict holdout carved first. For 5m, reduce `pairs_per_candle` or `max_horizon` if average uniqueness is very low; compute and log average uniqueness, concurrency distribution and effective sample size. Evaluate with a block bootstrap over time (and symbol clusters), not i.i.d. row bootstrap.
5. **Wire meta-labeling as a stacked model, not an in-sample fit.** Generate primary side/probability out-of-fold with purged CV; only those OOF predictions become features for the meta-learner. Start with a small meta feature set (primary calibrated p, direction, barrier context, cost, symbol liquidity/vol bucket) and compare with the full 42 features under L2 regularization or shallow HGB; fit unweighted (`class_weight=None`) for probability output, then calibrate on a separate block with a purge gap. Include `meta_label.py` only if it improves over the calibrated-primary baseline; otherwise record a reject.
6. **Retire the points gate.** Evaluate the points regressor’s OOF Spearman, MAE and EV at threshold; if it remains near zero, remove `ExpectedPoints` from the gate. Keep it only as an auxiliary feature if it improves meta log-loss. The scanner should return calibrated probabilities per outcome and an EV computed for each requested bracket; the .NET side should compute or validate EV with the robot’s actual `takeProfitAtr` / `stopLossAtr` instead of the scanner’s hard-coded 1.5/1.0.
7. **Replace `Score >= 0.05` with the EV gate.** In `BotTickExecutor`/scanner options, require `EV_net_R > delta` and `p_L > p_be` (or `EV_L > 0`), where `p_be` is bracket- and cost-specific. Set `delta` as a pre-registered safety margin (start at 0, or 0.05R if costs are uncertain), never tune it on the holdout. Log `p`, `p_be`, `EV`, `EV_L`, bracket, cost and rejection reason for every candidate; keep `ModelMinimumExpectedPoints` as an EV/R floor only after this migration.
8. **Add sizing only after the gate is proven.** Add a `size_fraction` to the signal computed from calibrated `p_meta`, `p_L`, realised `w/l`, `lambda` (start 0.25), `f_max` (start 1% equity/trade) and portfolio cap. Compute contracts from stop distance and contract multiplier; apply liquidity cap and leverage limit. If `EV_L <= 0`, return size 0. In sandbox first run with fixed size to observe EV and calibration; switch to fractional Kelly only after H1/H5 pass.
9. **Validation protocol.** Pre-register E14+ (data version, feature version, label version, model, threshold rule, gate) before touching holdout. Compare against the frozen baseline and against E0–E13 using the same costs. Report: trade count, net expectancy in R with 95% block-bootstrap LCB, PF, ECE (10–15 bins) in the decision region, Brier/log-loss, calibration slope/intercept, coverage, average uniqueness, per-symbol/per-regime breakdown, and DSR/PBO for the number of trials. Treat 357 live trades as too small for a tight CI; estimate required n from observed variance before declaring a win.
10. **Monitoring and rollback.** Surface model version, training symbols, training date, label/cost version and calibration metrics in the dashboard so the 5m bundle is no longer invisible (brief F13). Compute rolling ECE, EV, PF and calibration drift on live/paper trades; alert and auto-disable if rolling net EV < 0 over a meaningful window or ECE exceeds a pre-set threshold. Keep the ability to revert to fixed size and the previous gate. Fixing online learning is necessary, but online updates should run in shadow mode until their calibration is verified.

## Risks and open questions

- **No edge may exist.** E0–E13 already say label economics and costs are the wall. Meta-labeling, calibration and Kelly are filters and risk controls; if the primary side has no post-cost edge on the traded universe, the correct outcome is an honest REJECT, not a tuned threshold.
- **Data availability and coverage.** Only 7 symbols have 5m history in the repo; the scanner covers 248. It is unclear whether Binance USDT-M 5m history (and funding/OI/order-book data) for the liquid alt universe can be fetched completely within the environment’s limits. Missing/delisted/survivorship bias could make any alt backtest optimistic. Open question: what is the exact target universe and minimum history per symbol?
- **Cost uncertainty.** Config uses 0.1% fee + 0.05% slippage per side, while the 357-trade ledger shows ~9.7 bps round-trip fees; testnet fills may differ from live. Spread, latency, partial fills, funding and liquidation costs on illiquid alts are unmeasured. Labels can flip sign with small cost changes; use conservative and symbol-specific costs.
- **Sample size and power.** 357 trades over one day of fleet operation is too small to verify a small positive expectancy; overlapping 5m labels inflate row counts. ECE < 0.02 is not reliably estimable on 357 trades (bin counts would be tiny). The gate must use an untouched historical holdout with enough independent candles and a separate live/paper confirmation period.
- **Leakage and overfitting in the meta-stack.** In-sample primary probabilities, barrier-feature leakage, repeated holdout use, and trying many calibrators/meta variants all inflate results. Use nested purged CV, pre-registration, DSR/PBO, and keep the final holdout untouched until one selected design is frozen.
- **Calibration under covariate shift.** A calibrator fitted on BTC or on one volatility regime does not transfer to low-liquidity alts; temperature scaling cannot fix intercept shift and isotonic cannot extrapolate outside its support. Per-symbol calibration may be too data-hungry; regime/liquidity-bucket calibration needs its own validation.
- **Kelly and correlation.** Fractional Kelly assumes known `p`, known payoff and independent bets. In reality `p` is estimated, payoffs are asymmetric and concurrent bot trades are highly correlated (same market beta, same alts), so naive per-trade Kelly overstates safe size. Use lower-confidence `p`, fractional `lambda`, caps, liquidity limits and portfolio-level risk limits; never use Kelly to justify a negative-EV trade.
- **Exit-policy interaction.** 24% time-stop exits are negative-EV on the current ledger. Removing or changing them may alter tail risk and holding-time overlap; the label must encode the exit rule actually used, and any change must be tested separately from meta-labeling.
- **Threshold and sizing policy.** Where should `delta` and the `p_L` confidence level be set, and who owns the trade-count/coverage trade-off? Tuning either on the holdout would invalidate the gate.
- **Open question on primary side.** The current three-class classifier plus points head is being served with the points head as gate. Is the primary side simply the argmax of the calibrated three-class probabilities, or a rule-based direction? Meta-labeling only filters the primary; the primary must first be defined and evaluated on its own recall/edge.
- **Open question on online learning.** Even after fixing the JSONL permission error, online updates can drift probabilities and corrupt the ledger; define shadow-mode validation, rollback triggers, and whether online samples are weighted by uniqueness and cost in the same way as batch labels.
