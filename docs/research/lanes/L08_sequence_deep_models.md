# L08 — Sequence, deep-learning and modern gradient-boosting options for 5m barrier prediction

**Date:** 2026-12-27 (Asia/Tehran) · **Lane:** L08 · **Mode:** read-only research survey; no code, data, configs or models changed.
**Question:** Which sequence/deep architectures and modern GBMs are worth trying for 5m return/barrier prediction on an i5-13400 (16 threads), 15 GB RAM, CPU-only host, given the failed local attempts?

## Sources

All URLs retrieved **2026-12-27** (UTC). `arXiv` entries are abstract pages fetched by direct `curl`; full texts were read via ar5iv/arXiv HTML where available. `Type` is the source form, not a quality grade.

| # | Title | URL | Type | Retrieved |
|---|---|---|---|---:|
| S1 | An Empirical Evaluation of Generic Convolutional and Recurrent Networks for Sequence Modeling (TCN) | https://arxiv.org/abs/1803.01271 | preprint (arXiv) | 2026-12-27 |
| S2 | Learning Phrase Representations using RNN Encoder–Decoder for Statistical Machine Translation (GRU) | https://arxiv.org/abs/1406.1078 | preprint (arXiv) | 2026-12-27 |
| S3 | Temporal Fusion Transformers for Interpretable Multi-horizon Time Series Forecasting (TFT) | https://arxiv.org/abs/1912.09363 | preprint (arXiv) | 2026-12-27 |
| S4 | N-BEATS: Neural basis expansion analysis for interpretable time series forecasting | https://arxiv.org/abs/1905.10437 | preprint (arXiv) | 2026-12-27 |
| S5 | N-HiTS: Neural Hierarchical Interpolation for Time Series Forecasting | https://arxiv.org/abs/2201.12886 | preprint (arXiv) | 2026-12-27 |
| S6 | A Time Series is Worth 64 Words: Long-term Forecasting with Transformers (PatchTST) | https://arxiv.org/abs/2211.14730 | preprint (arXiv) | 2026-12-27 |
| S7 | iTransformer: Inverted Transformers Are Effective for Time Series Forecasting | https://arxiv.org/abs/2310.06625 | preprint (arXiv) | 2026-12-27 |
| S8 | TabNet: Attentive Interpretable Tabular Learning | https://arxiv.org/abs/1908.07442 | preprint (arXiv) | 2026-12-27 |
| S9 | Revisiting Deep Learning Models for Tabular Data (FT-Transformer) | https://arxiv.org/abs/2106.11959 | preprint (arXiv) | 2026-12-27 |
| S10 | Why do tree-based models still outperform deep learning on tabular data? | https://arxiv.org/abs/2207.08815 | preprint / NeurIPS 2022 | 2026-12-27 |
| S11 | Tabular Data: Deep Learning is Not All You Need | https://arxiv.org/abs/2106.03253 | preprint (arXiv) | 2026-12-27 |
| S12 | When Do Neural Nets Outperform Boosted Trees on Tabular Data? (TabZilla) | https://arxiv.org/abs/2305.02997 | preprint / NeurIPS 2023 | 2026-12-27 |
| S13 | Are Transformers Effective for Time Series Forecasting? (LTSF-Linear / DLinear) | https://arxiv.org/abs/2205.13504 | preprint (arXiv) | 2026-12-27 |
| S14 | Do We Really Need Deep Learning Models for Time Series Forecasting? | https://arxiv.org/abs/2101.02118 | preprint (arXiv) | 2026-12-27 |
| S15 | CatBoost: unbiased boosting with categorical features | https://arxiv.org/abs/1706.09516 | preprint (arXiv) | 2026-12-27 |
| S16 | LightGBM: A Highly Efficient Gradient Boosting Decision Tree | https://papers.nips.cc/paper/6907-lightgbm-a-highly-efficient-gradient-boosting-decision-tree | conference paper (NeurIPS 2017) | 2026-12-27 |
| S17 | DeepLOB: Deep Convolutional Neural Networks for Limit Order Books | https://arxiv.org/abs/1808.03668 | preprint (arXiv) | 2026-12-27 |
| S18 | Deep Learning for Digital Asset Limit Order Books | https://arxiv.org/abs/2010.01241 | preprint (arXiv) | 2026-12-27 |
| S19 | Deep Limit Order Book Forecasting (LOBFrame) | https://arxiv.org/abs/2403.09267 | preprint (arXiv) | 2026-12-27 |
| S20 | Volatility-Aware Extreme Event Detection in High-Frequency Cryptocurrency Markets: A Leakage-Free Evaluation | https://arxiv.org/abs/2607.17555 | preprint (arXiv) | 2026-12-27 |
| S21 | When Does a Crypto Limit Order Book Model Look Predictive? Target Semantics and Oracle-Population Pipeline Specialization | https://dl.acm.org/doi/10.1145/3858063.3858828 | conference paper (ICAIF 2026) | 2026-12-27 |
| S22 | Ascertaining price formation in cryptocurrency markets with Deep Learning | https://arxiv.org/abs/2003.00803 | preprint (arXiv) | 2026-12-27 |
| S23 | Enhancing Time Series Momentum Strategies Using Deep Neural Networks | https://arxiv.org/abs/1904.04912 | preprint (arXiv) | 2026-12-27 |
| S24 | Machine Learning-Based Bitcoin Trading Under Transaction Costs: Evidence From Walk-Forward Forecasting | https://arxiv.org/abs/2606.00060 | preprint (arXiv) | 2026-12-27 |
| S25 | Empirical Asset Pricing via Machine Learning | https://www.nber.org/papers/w25398 | journal article / NBER WP (RFS 2020) | 2026-12-27 |

**Retrieval gaps recorded:** S21's publisher page was Cloudflare-gated; only the indexed title/authors/abstract (and its numeric claims) were available, not the full text. S25's NBER stub and publisher page were not readable in full; it is used only for the qualitative tree-vs-NN finance result, not for exact coefficients. S20's latest abstract (v3) was read; local HTML extraction of an earlier version was partial. S2 is cited as the GRU origin, not as a finance result. Local evidence (`REPORT.md`, E3/E5/E6/E9/E11/E13 results, `ASSESSMENT.md`, `docs/ml-improvement-plan.md`, `docs/HANDOFF.md`) is cited by path in Findings and is not counted in the 25 external sources above.

## Findings

### 1. Architecture map and what each is actually good at

| Family | Inductive bias / mechanism | Best documented use | Fit and CPU cost for our 5m setting |
|---|---|---|---|
| **TCN** (S1) | Dilated causal 1-D convolutions + residual blocks; fixed receptive field, parallel over time | Sequence tasks where local patterns and long effective memory matter; paper reports it beats canonical LSTMs/GRUs across diverse benchmarks | Cheapest sequence net; already tried locally (E6) and lost to HGB. Worth revisiting only with new inputs or a changed target. Can enforce causality structurally. |
| **LSTM / GRU** (S2) | Gated recurrence; hidden state is a learned summary of path; GRU has 3 gates vs LSTM's 4 and fewer parameters | Long-order dependence in short sequences; Deep Momentum Networks (S23) and local LSTM v1/v2 | Sequential over lookback → slow on CPU; local builder materialises windows in float64 and already blew memory. Needs lazy loading and a compact channel set. |
| **PatchTST** (S6) | Split each univariate series into patches (default P=16, S=8), tokens = patches, channel-independent encoder | Long lookback, long-horizon forecasting; self-supervised pretraining; patching cuts token count and training time substantially | Sensible attention variant if a sequence attempt is justified. With L=72, P=12, S=6 → only 12 tokens; cheap. But its benchmarks are smooth long-horizon series, not barrier-class probabilities. |
| **iTransformer** (S7) | Invert attention: each variate is a token, attention learns cross-variate correlations; FFN learns series representation | High-dimensional multivariate forecasts where cross-variate structure matters | Could treat the 42 features as variates, but they are heterogeneous engineered indicators, not parallel measurements; no clear advantage over trees. Lower priority. |
| **N-BEATS / N-HiTS** (S4, S5) | Deep stacks of residual FC blocks with basis expansion; N-HiTS adds multi-rate sampling and hierarchical interpolation | M4/M3, ETT, traffic/electricity long-horizon MSE; N-HiTS claims ~20% average gain over transformer baselines and order-of-magnitude lower compute | Built for smooth, seasonal, multi-step point forecasts. A near-zero-mean 5m return is mostly noise; basis expansion adds no sign information. Also univariate unless covariates are bolted on. Low priority. |
| **TFT** (S3) | LSTM encoder-decoder + static covariate encoders + instance-wise variable selection + interpretable attention + quantile loss | Multi-horizon forecasting with static, past-observed and known-future covariates; benchmark tables use 100k–500k samples and 90k–252k parameters | Most feature-complete design, but locally rejected twice (v1/v2) and OOM twice; heavy memory/compute and no edge on current features. Only justified with genuinely new static/time covariates and a lazy dataset. |
| **TabNet** (S8) | Sequential attention selects features at each decision step (sparsemax); instance-wise masks for interpretability | Tabular datasets; interpretable feature masks; semi-supervised pretraining | Can consume our 42 features but has no temporal inductive bias unless fed flattened windows. Benchmarks put it below GBDTs on most tabular tasks and it is iterative/slow. Avoid. |
| **FT-Transformer** (S9) | Feature tokenizer: every feature becomes a token; Transformer attends across features in one row | Best deep tabular model on many tasks in its own benchmark; still "no universally superior solution" vs GBDT | A deep interaction model for one row, not a sequence model. On 42 features it mostly duplicates what GBDT learns, at higher CPU cost and tuning burden. Low priority; avoid flattened-window variants. |
| **CatBoost** (S15) | GBDT with ordered boosting and ordered target statistics; native categorical handling; reduces target-leakage/prediction-shift bias | Tabular data with categorical variables and noisy labels; strong on irregular/heavy-tailed data | Very good fit for pooled 5m with `symbol` as categorical and barrier geometry as features. CPU cost moderate; ordered boosting is a genuine match for noisy, ordered rows. Not yet installed in the local venv. |
| **LightGBM** (S16) | Histogram GBDT; GOSS (gradient-based one-side sampling) + EFB (exclusive feature bundling); leaf-wise growth | Fast CPU training on large tabular data; native categorical and monotone constraints | Best CPU speed/quality trade-off for 1.7M–12M rows × 42 features. Install and test before any deep model. Not yet installed locally. |

### 2. Empirical evidence on financial bars, ticks and tabular data

**General tabular evidence favours trees, not deep sequence models.**
- S10 (45 datasets, ~10k samples typical) finds tree ensembles remain state of the art; tuned neural nets still trail. Mechanisms: NNs are biased to overly smooth functions, are hurt more by uninformative features, and destroy feature orientation by rotation-invariance. Our 42 features are exactly the "meaningful individual columns" case trees exploit.
- S12 (TabZilla: 19 algorithms, 176 datasets, 538,650 trained models) finds the "NN vs GBDT" debate is overemphasized: GBDTs dominate on average, handle skewed/heavy-tailed distributions and larger data better, and light CatBoost tuning often gains more than switching model family. XGBoost, CatBoost and LightGBM occupy the top ranks; TabNet and FT-Transformer trail.
- S11 finds XGBoost beats the deep tabular models across datasets (including the deep models' own datasets), needs less tuning, and only a deep+XGB ensemble improves slightly. S9 itself concludes there is no universally superior solution versus GBDT.

**Time-series benchmarks do not transfer to 5m return sign.**
- S14 shows a GBRT with windowed input handling outperforms eight state-of-the-art deep forecasters on nine public forecasting datasets. S13 shows a one-layer linear model (DLinear) beats sophisticated Transformer LTSF models on nine datasets. The lesson is that architecture complexity is not the binding constraint on noisy series.
- S3's TFT gains are on datasets with hundreds of thousands of samples plus known-future covariates (holidays, weather, traffic), with quantile loss. Local TFT v1/v2 had neither the covariate structure nor a stable informative target, and scored LL 4.188 / 4.662 with net −26.5% / −38.6% vs buy-and-hold +12.0% in the 1h BTC smoke test (`docs/ml-improvement-plan.md`).
- S6/S5/N-BEATS style benchmark wins are MSE/MAE on long, smooth horizons; they say little about binary/ternary first-touch labels where 0.8% timeout class and 72-bar overlapping labels dominate.

**Finance and crypto evidence: trees are at least as strong, and costs/population definitions dominate.**
- S25 (monthly US equity returns) finds tree ensembles and shallow neural networks are the strong learners; the result does not establish a need for deep sequence architectures. S23 (Deep Momentum Networks) is the strongest pro-LSTM finance result here: on 88 continuous futures, an LSTM trained on Sharpe ratio more than doubled traditional time-series momentum gross, but only survived costs up to ~2–3 bps; turnover regularisation was needed beyond that.
- S24 is closest to our setting: ~70,000 hourly BTC-USDT observations (2018–2026), 27-fold walk-forward, XGBoost vs LSTM vs iTransformer. All three had positive gross performance in selected configurations; naive sign-based strategies fail at 10 bps; a cost-aware execution filter (only trade when forecast magnitude clears a cost threshold) restores profitability in selected configurations. XGBoost was descriptively stronger than the neural alternatives, though bootstraps did not establish formal statistical dominance; loss-function and model-selection effects were secondary and fragile.
- S17 (DeepLOB) reports strong mid-price-direction accuracy on FI-2010 and a year of LSE quotes using CNN+Inception+LSTM; S18 reports 71% walk-forward accuracy on Coinbase BTC order books at a **2-second** horizon, trained in under a day on commodity GPUs, with ~4.2M events downsampled to ~1.68M. These are event-level LOB tasks with millions of raw observations and GPU training, not 42-feature 5m bars on CPU.
- S22 (live tick data, 8 crypto pairs) reports 78% accuracy predicting BTC-USD mid-price movement, but its own sample-size table shows accuracy rising up to ~70–85% of training data and then **decreasing** for several pairs (e.g., ETH-BTC 0.839 → 0.743), a warning that more rows are not monotonically better once labels are overlapping/noisy.
- S19 (LOBFrame) explicitly finds deep models' high ML metrics do **not** necessarily correspond to actionable trading signals; it proposes transaction-completion probabilities as the practical evaluation. S20 shows a volatility-aware target that looked impressive was leaking: 81–85% of positive labels were determined at prediction time; ranking by current volatility with no learning reached PR-AUC ~0.80, above XGBoost. After fixing the target, on a 12-day LOB sample no learned model beat GARCH(1,1) or a persistence rule; on two years of 1-minute Binance data XGBoost with order-flow features beat GARCH by 7–11% PR-AUC, and learned models only overtook GARCH after 3–12 months of training data.
- S21 (OKX BTC/ETH perpetual, 1-second LOB, 14.2M matched observations over 82 days, 180-second horizon) finds the evaluation population matters more than model class: on hindsight-selected "onset" seconds a pipeline predicts direction at 90–92%, while a pipeline trained on all opportunity periods does not improve on those rows; ~80% of onsets are triggered by a quote change at the decision second and a one-line reversal rule nearly matches the learned model. This is a direct warning against evaluating a model on cherry-picked or oracle-defined rows.

**Local evidence (measured, read-only):**
- `src/signal-ml/artifacts_5m/models/REPORT.md`: 5m BTCUSDT, 2024-01-01→2026-08-26, 278,973 candles, 1,672,398 labelled rows, 42 features, 3 pairs/candle × 2 sides = 6 rows/candle. Strict holdout LL **0.6851**, balanced accuracy **40.71%**, macro F1 40.83%; walk-forward LL 0.7712. Label shares: 45.5% take-profit, 0.8% timeout, 53.7% stop-loss. The overall class-mix entropy is **0.7328**, so LL 0.685 corresponds to a modest probability-quality margin (~0.05 nats) if the holdout mix is similar. Points-head Spearman is **−0.0098** (no expected-R ranking). Holdout bracket (1.5 TP / 1.0 SL ATR): 176 trades, 38.6% win rate; break-even asked 40.0%, realised before fees 63.8%, fee alone **1.742 ATR** per round trip, expectancy **−2.479 ATR**.
- `research_lab/experiments/E3_RESULT.md`: at 15m, HGB strict LL 0.5734 vs base 0.6378 → **+0.0644** real signal margin, but every confidence/cell had negative expectancy; `E7_RESULT.md` showed range prediction was real (+12.2% MAE, corr 0.475) yet all 9 grid cells lost because the 15m round-trip cost was 0.55–1.17 ATR against a 1.0-ATR stop. `E5_RESULT.md`: regime conditioning rejected (0/4 buckets positive). `E9_RESULT.md`: 15m trade-flow features gave only +0.0020 LL margin. `E11LITE_RESULT.md`: LOB HGB had negative LL margin, so DeepLOB was correctly not trained; `E13CAL_RESULT.md`: incumbent already well calibrated (LL 0.6586, ECE 0.0036), and temperature/isotonic both failed the gate.
- `research_lab/experiments/E6_RESULT.md`: multi-task TCN (kernel 3, dilations 1-2-4-8, 32 ch, ~50k params, lookback 32, focal loss) scored strict LL **0.6368 vs HGB 0.5979** (+0.0389 worse); validation loss plateaued at epoch 3 while training loss kept falling; the return head was no better than predicting zero (MAE 0.01517 vs 0.01510), while MFE/MAE heads learned ~9% over the mean. TCN traded 90× more at the 0.45 floor (43,286 vs 474) because probabilities were flatter.
- `research_lab/ASSESSMENT.md`: torch is CPU-only (2.13.0+cpu), TFT **proven OOM/dead-end twice**; `docs/HANDOFF.md`/`docs/ml-improvement-plan.md`: LSTM v1/v2 stayed staged/not promoted (v2 1h BTC smoke reported net 0.00% and never cleared the 0.5 floor). Current host at retrieval: 15 GiB RAM, ~12 GiB used and only ~3 GiB available, 16 threads, no GPU; sklearn 1.9.0.
- Data inventory: **seven** 5m CSVs exist locally (ADA, BNB, BTC, DOGE, ETH, SOL, XRP), each ~278,974 candles spanning 2024-01-01→2026-08-26, but `config_5m.toml` trains BTCUSDT only "to keep peak memory bounded". A pooled 5m GBDT across all seven is cheap and increases effective information ~7×; that option has not been run.

### 3. Why earlier local attempts failed, and what must change

1. **Window materialisation was the OOM, not the network weights.** `modeling/lstm.py:build_lstm_sequences` builds a Python list of `(lookback, 46)` windows in float64, then `np.stack`s them; windows duplicate long and short sides and broadcast the four constant barrier columns across every step. For 1.67M rows × 24 steps × 46 float64, the array alone is **14.8 GB** (~30 GB with the list+stack copy) on a 15 GB host. TFT (S3) pays the same sequence-dataset cost plus attention/decoder tensors, hence OOM twice. The fix is engineering, not a new architecture: one window per candle, static barrier vector, float32 memmap, lazy batch indexing.
2. **The 42 features already encode most of the sequence.** They include lags 1/3/6/12/24/72, rolling volatility/SMA over 6–168, EMA/MACD/RSI, ATR, Bollinger/stochastic, volume ratios over 24/168, candle shadows, hour/weekday cycles. E6's TCN saw only 39 of them and 360k strided windows (roughly one third of HGB's rows); it added no incremental information and its focal loss worsened calibration. More capacity on already-summarised inputs overfits noise.
3. **The return direction is close to unlearnable at these horizons; magnitude is learnable.** E6's return head had 0% gain over predicting zero while excursion heads gained ~9%; E7's range model gained 12.2% MAE yet could not produce positive P&L because the same volatility that reaches TP also reaches SL. This matches S18/S24: strong LOB results are at 2-second/event horizons, and even hourly BTC ML only works with cost-aware sizing/filtering.
4. **No head showed ranking skill for the bet we actually price.** The 5m points head has Spearman −0.0098; balanced accuracy 40.7% is worse than the 60.8% plain accuracy because the 0.8% timeout class is essentially unlearned. Macro-F1/balanced accuracy reward predicting rare classes; the serving gate needs calibrated log-loss and expected value.
5. **Label overlap makes 1.67M rows look larger than the information content.** 6 rows per candle and a 72-candle horizon: N_eff ≈ 278,973/72 ≈ **3,875 independent horizon windows** per symbol, i.e. ~430 rows per independent window. Pooling 7 symbols raises this to ~27k, still far below the 100k–500k samples TFT benchmarks use (S3) and the million-event LOB datasets (S17/S18). Purged walk-forward helps, but cannot manufacture independent information.
6. **The 5m cost geometry is closed before any model runs.** At the requested bracket, fee+slippage is 1.742 ATR (0.30% round trip on a 0.172%-of-price ATR) against a 1.0-ATR stop. Break-even asked is 40.0%, realised before fees is 63.8%, and with the fee it exceeds 100% — no probability ranking can fix that. This is why the roadmap says 5m is structurally closed and why E0–E13 all ended REJECT.

**What would have to change to justify another deep attempt (all are gates, check in order):**
- (a) A cost/geometry cell clears expectancy > 0, PF > 1 and ≥30 trades on existing predictions or a documented cheaper execution assumption (maker fills, wider bracket, longer horizon).
- (b) New information not already in the 42 features is available (sub-minute/order-flow, cross-asset/cross-sectional, funding/OI at a longer horizon, or explicitly engineered path features) and shows incremental value in a cheap tabular test first.
- (c) Effective sample is raised deliberately: pooled 7-symbol 5m or longer history, per-candle uniqueness weights, lazy windowing so peak RSS stays under ~8 GB.
- (d) A simple deep model beats a **tuned** GBDT on identical rows/folds/target by a predeclared margin (ΔLL ≥ 0.01 with block-bootstrap CI > 0) and passes the economic gate — not merely "learns something".
- (e) A one-epoch timing measurement on 100k rows projects a full fit inside the CPU budget (≤8 h single fit; otherwise stop).

### 4. Practical design for the setting

**Input construction**
- Build features once per symbol with `features/builder.py` (42 scale-free columns). Store float32; remove the 4 barrier columns from the sequence channels and pass `[take_profit_atr, stop_loss_atr, risk_reward_ratio, direction_sign]` as a static vector concatenated to the pooled representation (or condition each head). This cuts channels 46→42 and removes constants broadcast across time.
- Feed one window per candle (not one per side); the long and short labels share the same input window and differ only by `direction_sign`. That halves rows and memory.
- Prefer a compact sequence channel set (10–16): `log_return_1`, `log_return_3`, `high_low_range`, `candle_body`, `upper_shadow`, `lower_shadow`, `volume_log_change_1`, `volume_ratio_24`, `rsi_14`, `atr_14_normalized`, `volatility_6`, `volatility_168`, plus the direction/barrier static vector. Compare against the full 42 only after a sequence signal is established.
- L = 48–96 bars (default 72; one 6-hour session, 4–12 hours of context). Going to 200 multiplies memory and adds mostly redundant long-window information already in `volatility_168`/`sma_ratio_168`. If 200 is tried, use lazy indexing only.
- Normalise per feature using development-block mean/std only (features are already scale-free but have different scales), winsorise at ±5, keep NaNs masked rather than zero-filled. Sequence ends at candle t; label uses bars t+1…t+H, so purge at least H=72 (plus L for window overlap) between folds.

**Targets, weights, and losses**
- Multiclass 3-class softmax: −1 stop-first, 0 timeout, +1 take-profit-first; use unweighted cross-entropy for the probability gate. Use per-row sample weight 1/(pairs_per_candle × 2) = 1/6 (or AFML-style uniqueness weight) so each candle contributes equally, and report metrics unweighted. Do not use `class_weight="balanced"` for the gate: the repo's own measurement (`modeling/estimator.py`) shows balanced weighting raises ECE from 0.010 to 0.039 and cuts rows above 0.60 from 9.4% to 0.04%. Focal loss (E6) flattened probabilities and hurt LL; if used at all, only for an auxiliary argmax head.
- Expected-R regressor: predict realised R (TP = +risk_reward, SL = −1, timeout = mark-to-market/stop distance). Start with squared error (repo default); try Huber/pseudo-Huber around δ=1–2 ATR to limit tail influence. Alternatively compute EV directly from probabilities: `EV = p_tp·TP_ATR − p_sl·SL_ATR + p_to·R_to`; check Spearman and decile monotonicity rather than MSE alone.
- Early stopping on the last ~15% of the development block in chronological order (not random); patience 3–5 epochs; restore best validation LL. Keep the strict holdout sealed until one final score. Fit calibration on a separate chronological block only if ECE fails.

**CPU budget estimates (16 threads, CPU-only; "measured" only where stated)**
| Model | Measured / estimated cost | 5-fold CV (same rows/folds) |
|---|---|---|
| sklearn HGB (current: 42f, 250 iters, 15 leaves) | **Measured 169 s** for the whole 5m pipeline (fit classifier + regressor, calibration, backtest) at 1.34M dev rows | n/a (already the baseline) |
| LightGBM (hist, 31–127 leaves, 500–1500 trees, early stop) | Estimate 1–5 min per fit | ~15–40 min |
| CatBoost (depth 6–8, ordered boosting) | Estimate 3–15 min per fit | ~30–90 min |
| TCN (4 blocks, 24–32 ch, L=72, 10–15 epochs) | **Measured E6: 576 s on ~360k windows**. Scaling to 1.34M rows with lazy batching: roughly 35–60 min/fit | ~3–5 h |
| GRU/LSTM (h=32–64, 1–2 layers, L=72) | Estimate 1.5–4 h/fit (sequential over 72 steps; slower than TCN) | ~8–20 h (1–2 days) |
| PatchTST (P=12, S=6, 2–3 layers, d=64) | Estimate 1–3 h/fit (12 tokens; attention cheap) | ~6–15 h |
| TFT (small hidden 32–64, L=72) | Estimate ≥5–20 h/fit and high memory risk; not viable without lazy dataset | not recommended |

All deep estimates are extrapolations, not measurements; run a 100k-row one-epoch smoke test and replace them with measured seconds before committing.

**Memory**
- Full window tensor: `4 · N · L · C` bytes. At N=1.34M, L=72, C=42 → **16.2 GB** (C=12 → 4.6 GB); at L=200, C=42 → 45 GB. Therefore never materialise all windows: keep the 278,973×42 float32 feature matrix (≈47 MB), index `[t−L+1:t]` per batch on the fly. A batch of 1024×72×42 float32 is only 12.4 MB.
- Peak process target ≤8 GB given 15 GB total and only ~3 GB currently free on the workstation; stop other services or check `free -g` before any training. Use `torch.set_num_threads(12–16)`, batch 512–1024, float32, checkpoint per epoch, and avoid extra copies (no list-of-arrays then stack).

**Realistic recommendation**
- For 5m specifically: **do not make a sequence model the next experiment.** First clear the 5m economics (or accept that 5m is research-only), then pool the seven 5m symbols and run tuned LightGBM/CatBoost/HGB with barrier-geometry monotonic constraints and compact lag features. If those show a real LL and expected-R gain, a small TCN or GRU with lazy windows is the only deep model worth one honest attempt; PatchTST/iTransformer/TFT are second-tier, and TabNet/FT-Transformer/N-BEATS/N-HiTS are not justified.

### 5. Cheap GBM improvements that likely matter more than a new architecture

- **Objective choice.** Use unweighted multiclass log loss for the probability gate (calibration is what the serving threshold consumes); use squared error or Huber for the expected-R head. Choose the gate on LL and EV, never on balanced accuracy. The repo already documents that balanced class weights destroy probability calibration.
- **Monotone constraints.** With `take_profit_atr` and `stop_loss_atr` already in the row, the label of "take-profit first" should be non-increasing in `take_profit_atr` and non-decreasing in `stop_loss_atr` (at fixed features and direction). HGB/LightGBM/CatBoost all accept monotonic constraints; apply only where the sign is economically certain, and verify with partial dependence and LL impact. Direction-signed versions of momentum/trend features (multiply by `direction_sign`) can also be constrained non-decreasing in p_tp.
- **Feature interactions / explicit axes.** Trees split axis-aligned; give them the ratios and spreads directly: `volatility_6/volatility_168`, `momentum_3−momentum_12`, `rsi_14−0.5`, `high_low_range/atr`, `volume_ratio_24×volatility_24`, direction-signed returns, and a small set of lagged returns/ranges (last 3–6 bars) flattened into columns. This is the cheapest way to give a GBDT the sequence information a neural net would otherwise learn. Test it with HGB/LightGBM before any sequence net.
- **Categorical symbol handling.** Pool all seven locally available 5m symbols (each ~278,974 candles, same 2024-01-01→2026-08-26 range). CatBoost's ordered target statistics and native categorical handling, or LightGBM's native categorical, can take `symbol` as a feature. Use equal per-symbol sample weights so BTC's dominance does not swamp the objective; validate with time-grouped splits and, for a generality check, leave-one-symbol-out. This is the single largest cheap increase in effective sample (~7×) and also tests whether the model learns cross-asset structure rather than BTC-specific noise.
- **Tree capacity and ordering.** Current config is very conservative (250 iters, lr 0.05, 15 leaves, min_samples_leaf 40, L2 1.0). Sweep modestly with chronological early stopping: LightGBM `num_leaves` 31/63/127, `min_data_in_leaf` 100–500, feature/bagging fraction 0.7–0.9, `lambda_l2`; CatBoost depth 6–8, `l2_leaf_reg`, `rsm`, `subsample`; HGB `max_leaf_nodes` 31–63, `min_samples_leaf` 40–200, `l2_regularization`. CatBoost's ordered boosting is specifically designed to reduce the prediction shift that noisy overlapping labels amplify. Do not tune on the strict holdout; use the development folds only.
- **Sample weights and uniqueness.** Weight each row by inverse number of barrier variants sharing the candle (and optionally inverse overlap count over the horizon), so the loss is not dominated by 6× duplicated rows. Report both weighted training and unweighted evaluation. Keep the trial count in the experiment ledger; every extra configuration consumes multiple-testing budget.
- **Calibration.** Local evidence says the incumbent is already well calibrated (E13: ECE 0.0036; 5m report shipped identity because isotonic reduced decision-region error only 0.0048→0.0036 and emptied the top). For new GBMs, check reliability/Brier/ECE on a separate chronological assess block; only ship temperature/isotonic if it improves LL, ECE and decision-region precision together. Never fit calibration on the strict holdout.

### 6. Ranked list: what to try first, what to avoid, and the decision metric

| Rank | Action | Decision metric | Cost |
|---:|---|---|---|
| 1 | **Economics/geometry audit first**: walk existing 5m holdout predictions through wider TP/SL, longer horizon, and maker-fee assumptions; confirm whether any cell has positive expectancy after fees. | Best cell expectancy ATR > 0, PF > 1, ≥30 trades, bootstrap CI lower > 0; if none, stop model work on 5m. | Minutes from existing artifacts |
| 2 | **Pooled 7-symbol 5m GBDT**: LightGBM and CatBoost with `symbol` categorical, per-candle uniqueness weights, barrier monotone constraints; HGB as control. | Δ strict-holdout LL vs BTC-only HGB 0.6851 (paired block bootstrap CI > 0), expected-R Spearman > 0, economic gate on holdout. | 1–2 h total; 5–15 min/fit |
| 3 | **Compact path features for GBDT**: lagged returns/ranges, vol ratios, momentum spreads, direction-signed terms, session×vol interactions. | ΔLL ≥ 0.005–0.01 vs rank-2 GBDT; Spearman improvement; calibration ECE not worse. | 1–3 h feature work + 15–30 min fits |
| 4 | **Direct EV from probabilities vs separate expected-R head**: compare `EV = p_tp·TP − p_sl·SL` with the points regressor. | Spearman(predicted EV, realised R) > 0.02 and positive top-decile realised R net of fees; beats points-head −0.0098. | Minutes per fit |
| 5 | **Calibration audit** on the best GBM (temperature/isotonic on chronological assess block). | LL lower, ECE lower, floor precision not worse; else ship identity. | ~15 min |
| 6 | **One small sequence challenger**: TCN or GRU, compact 10–16 channels, L=48–96, lazy windows, float32, unweighted CE + expected-R head, early stopping; identical rows/folds to rank 2–3. | ΔLL(seq − tuned GBDT) ≥ 0.01 with CI > 0 AND economic cell positive; otherwise archive and keep the simpler model. | ~1–4 h/fit; ~1–2 days for 5 folds |
| 7 | **PatchTST / iTransformer / TFT only if rank 6 shows genuine sequence residual** and new covariates exist; TFT requires a proven lazy-dataset memory fix. | Same gate as rank 6, plus sequence-residual diagnostic (ΔLL on identical windows vs flattened-feature GBDT). | 0.5–2+ days per config |
| — | **Avoid**: TabNet; FT-Transformer on flattened windows; N-BEATS/N-HiTS for return sign; TFT on current 42 features; focal loss or class weights for probability gates; materialising 200-bar × 42-channel windows; oracle/onset-selected evaluation; claiming success on accuracy/balanced accuracy or in-sample metrics. | — | — |

## Formulas

**1. Base-rate log loss and skill margin** — for class shares \(p_k\) and model probability \(\hat p_{k,i}\) on labels \(y_i\):

\[
H(p) = -\sum_k p_k \ln p_k,\qquad
LL = -\frac{1}{N}\sum_i \ln \hat p_{y_i,i},\qquad
\text{margin} = H(p)-LL.
\]

For the 5m label mix (0.4545 / 0.0085 / 0.5370), \(H(p)=0.7328\); strict holdout \(LL=0.6851\) gives a margin of ~0.048 nats (assuming a similar holdout mix; the report does not print the holdout base rate).

**2. Barrier bet EV and break-even win rate** — for a row's bracket \((TP_{ATR}, SL_{ATR})\) and direction-conditioned class probabilities:

\[
EV_{ATR}=p_{TP}\,TP_{ATR}-p_{SL}\,SL_{ATR}+p_{TO}\,R_{TO}-c_{ATR},
\]

\[
c_{ATR}=\frac{2(\text{fee\_rate}+\text{slippage\_rate})\,P}{ATR},\qquad
p^*_{TP}=\frac{SL_{ATR}+c_{ATR}}{TP_{ATR}+SL_{ATR}}\ \text{(ignoring timeout)}.
\]

With 5m `fee=0.001`, `slippage=0.0005`, \(c_{ATR}=1.742\) at the actual ATR: requested \(p^*=0.40\); including the fee \((1+1.742)/2.5=1.097\) (>100%). Realised gross win/loss (+1.053 / −1.863 ATR) gives before-fee break-even \(1.863/(1.053+1.863)=0.639\), matching the report's 63.8%.

**3. Effective independent sample** — with \(C\) candles, horizon \(H\) candles, \(P\) barrier pairs and both sides:

\[
N_{\text{eff}}\approx \frac{C}{H},\qquad
\text{rows per independent window}=\frac{P\cdot 2\cdot C}{C/H}=2PH.
\]

For 5m: \(278{,}973/72\approx 3{,}875\) independent horizon windows per symbol; 6 rows/candle × 72 = 432 rows per window. Seven pooled symbols ≈ 27k windows.

**4. TCN receptive field** — for kernel \(k\) and dilations \(d_i=2^i\), \(i=0,\dots,D-1\):

\[
RF=1+(k-1)\sum_{i=0}^{D-1}2^i=1+(k-1)(2^D-1).
\]

For \(k=3\): D=4 → 31 bars, D=6 → 127, D=7 → 255. E6 used D=4 (31 bars) with lookback 32.

**5. Patch token count** — for lookback \(L\), patch length \(P\), stride \(S\):

\[
N_{\text{patch}}=\left\lfloor\frac{L-P}{S}\right\rfloor+2.
\]

L=72, P=12, S=6 → 12 tokens; L=96, P=12, S=6 → 16; L=200, P=16, S=8 → 25.

**6. Window memory and batch footprint** — float32:

\[
\text{bytes}=4\cdot N\cdot L\cdot C,\qquad
\text{batch bytes}=4\cdot B\cdot L\cdot C.
\]

At \(N=1.34\)M, L=72, C=42 → 16.2 GB (C=12 → 4.6 GB); \(B=1024\) → 12.4 MB. Peak RSS must stay below ~8 GB on this host.

**7. Parameter counts (order of magnitude)** — LSTM per layer \(4(hd+h^2+h)\); GRU per layer \(3(hd+h^2+2h)\); TCN block \(2kC^2\) (two dilated convs). LSTM h=64, d=42, 2 layers ≈ 60k params; GRU h=32, d=12, 2 layers ≈ 15k; TCN 4 blocks, 32 ch, k=3 ≈ 25k.

**8. Expected-R and calibration metrics**

\[
R=\begin{cases}+\dfrac{TP_{ATR}}{SL_{ATR}} & \text{TP first}\\ -1 & \text{SL first}\\ \dfrac{\text{mark-to-market at }H}{ATR_{t}\cdot SL_{ATR}} & \text{timeout}\end{cases}
\]

\[
ECE=\sum_b \frac{n_b}{N}\left|\operatorname{acc}(b)-\operatorname{conf}(b)\right|,\qquad
\rho_S=\operatorname{Spearman}(\hat R, R).
\]

The gate should require LL improvement (bootstrap CI by candle block > 0), \(\rho_S>0.02\), ECE not worse, and an economic cell with ≥30 trades, PF>1, expectancy>0 and bootstrap CI lower bound >0.

**9. Sample weight** — equalise candle contribution and horizon overlap:

\[
w_i=\frac{1}{P\cdot 2}\quad\text{or}\quad w_i\propto \frac{1}{\text{overlap count of window }i},
\]

then normalise to mean 1 for optimisation; evaluate unweighted.

## Hypotheses

**H1 — Cost geometry, not model class, is the binding constraint at 5m.**
- **Statement:** Under the shipped 5m bracket costs (0.10% fee + 0.05% slippage per side) and the 1.5/1.0 ATR bracket, no model class can produce a positive-expectancy cell on the existing 5m strict holdout.
- **Deciding metric:** Best cell expectancy ATR, profit factor, trade count and block-bootstrap 95% CI across the geometry/bracket sweep on existing predictions.
- **Pass/fail rule:** H1 is **supported** if every cell has expectancy ≤ 0 or PF ≤ 1 or <30 trades; then stop deep training on 5m. H1 is **rejected** (proceed to models) if any cell has expectancy > 0, PF > 1, ≥30 trades and CI lower > 0.
- **Expected cost:** 10–20 minutes reusing existing artifacts; no training.

**H2 — Pooled 5m GBDT with modern boosting beats the BTC-only HGB.**
- **Statement:** Pooling the seven local 5m symbols with LightGBM/CatBoost, `symbol` categorical, per-candle uniqueness weights and barrier monotonicity improves strict-holdout LL and expected-R ranking over the BTC-only HGB (`LL 0.6851`, Spearman −0.0098) while keeping calibration acceptable.
- **Deciding metric:** ΔLL on a common chronological strict holdout (paired candle-block bootstrap 95% CI), expected-R Spearman, ECE, and best economic cell after fees.
- **Pass/fail rule:** **Pass** if ΔLL ≥ 0.01 with CI lower > 0, Spearman > 0.02, ECE ≤ 0.02 and an economic cell passes (≥30 trades, PF > 1, expectancy > 0, CI lower > 0); **fail/inconclusive** otherwise. Any pass still requires a fresh holdout, not reuse of the scored 5m holdout.
- **Expected cost:** 1–2 h CPU (1.3–12M rows × 42 features; 5–15 min per fit), plus a data/split harness.

**H3 — Compact lag/path features add more than a new architecture.**
- **Statement:** Adding a small set of lagged path features (last 3–6 bars of returns, ranges, shadows, volume surprise, vol ratios, direction-signed terms) to the 42-feature GBDT yields a strict-holdout LL gain and improves expected-R ranking without a sequence model.
- **Deciding metric:** ΔLL vs the best rank-2 GBDT, Spearman, and economic-cell gate; feature ablations on development folds only.
- **Pass/fail rule:** **Pass** if ΔLL ≥ 0.005 (CI > 0) or Spearman improves by ≥0.02 while LL is not worse, and no calibration degradation; **fail** otherwise.
- **Expected cost:** 1–3 h feature engineering + 15–30 min per fit, 3–5 fits.

**H4 — A small TCN/GRU adds incremental value over a tuned GBDT.**
- **Statement:** On identical rows, folds and targets, a lazy-window small TCN or GRU (10–16 channels, L=48–96, float32, unweighted CE + expected-R head, chronological early stopping) beats the rank-2/3 tuned GBDT by at least 0.01 strict-holdout LL.
- **Deciding metric:** ΔLL(sequence − best GBDT) with candle-block bootstrap 95% CI; expected-R Spearman; ECE; economic cell.
- **Pass/fail rule:** **Pass** only if ΔLL ≥ 0.01 AND CI lower > 0 AND an economic cell passes AND peak RSS ≤ 8 GB. Otherwise **reject the sequence class** for this feature set; do not spend on TFT/PatchTST.
- **Expected cost:** ~1–4 h per fit on 1.34M rows after a 100k-row smoke; ~1–2 days for 5 folds; engineering time for lazy loader.

**H5 — Post-hoc calibration does not improve the already-calibrated bundle.**
- **Statement:** Temperature scaling or isotonic calibration fitted on a chronological 5m assess block will not improve LL, ECE and decision-region precision together over the identity mapping.
- **Deciding metric:** LL, ECE (15 bins), decision-region error/precision above 0.50, and coverage above 0.50/0.60.
- **Pass/fail rule:** **Pass (no change)** if no calibrator improves LL and ECE and preserves decision-region precision; **reject identity** only if all three improve outside bootstrap noise. (This mirrors E13's result on the 1h incumbent.)
- **Expected cost:** ~15–30 minutes on existing holdout/calibration rows, CPU-only.

## Implementation notes

- **No code changes made** (scope). The following are read-only integration points for a future trial: `src/crypto_signal/features/builder.py` (42 features, scale-free, causal), `src/crypto_signal/modeling/estimator.py` (HGB classifier/regressor; balanced-weight warning), `src/crypto_signal/modeling/lstm.py` (`build_lstm_sequences` — lazy-window rewrite is the main prerequisite), `src/crypto_signal/training/barrier_pipeline.py` (barrier dataset, walk-forward, calibration), `src/crypto_signal/training/lstm_pipeline.py` / `tft_pipeline.py` (staged sequence pipelines), `src/signal-ml/config_5m.toml` (BTC-only, 250 iters, 15 leaves), and `src/signal-ml/research_lab/experiments/E6_RESULT.md` (TCN baseline).
- **Suggested pooled 5m recipe (future, not run):** load the 7 `data/*_5m.csv` frames; call `build_features` per symbol with `atr_window=14`; build barrier rows with `pairs_per_candle=3`, both sides, `max_horizon=72`, grid `[0.5,1,1.5,2,3]`; carry `symbol` as a categorical string and the four barrier columns; define one global chronological split on `timestamp` (strict holdout = latest 20% of common time range, with a 72+L candle purge); fit LightGBM/CatBoost on the development block with per-candle weights `1/6`; evaluate only after all variants are frozen. Use the same split for all model families so comparisons are paired.
- **Lazy sequence loader design:** store feature matrix as float32 `numpy.memmap` or a contiguous array (~47 MB per symbol); build `(B, L, C)` batches with advanced indexing `X[t-L+1:t+1]`; concatenate the static barrier vector after the sequence encoder; construct labels by indexing precomputed label arrays aligned to candle t; shuffle batch order within the training block only, never across candles; keep a separate chronological validation array. Compute `RF` and assert it does not exceed `L`.
- **Sequence model starting points if rank 4 passes:** TCN 4 residual blocks (dilations 1,2,4,8; kernel 3; 24–32 channels; dropout 0.1–0.2; head = global last-step representation + static barrier vector → 3-class softmax and expected-R output); GRU 1–2 layers h=32–64 with last hidden state + static vector; AdamW lr 1e-3, weight decay 1e-5–1e-4, batch 512–1024, max 20 epochs, early stopping patience 3–5 on validation LL. Fix seeds and report mean ± spread over 3 seeds (but count each as a trial). Do not use focal loss or class weights for the gate.
- **Validation protocol:** 5 chronological walk-forward folds inside development (group by candle, purge gap ≥ max(H, L) candles), then one strict holdout score. Use candle-level block bootstrap (not row bootstrap) for confidence intervals, because rows within a candle and nearby candles are correlated. Report LL, macro F1, balanced accuracy, plain accuracy, Brier/ECE, expected-R Spearman, and the full bracket backtest ladder (asked / before fees / net). Choose thresholds only from development; never tune on holdout.
- **Compute hygiene:** check `free -g` before launch (only ~3 GiB free at retrieval on this host); cap threads to 12–16; set `OMP_NUM_THREADS`/torch threads explicitly; write checkpoints and artifact metadata; keep trial log with predeclared hypothesis and metric; stop a sweep at the first failed gate rather than trying to salvage a cell.
- **Early stopping split:** last 15% of the development block in time (same convention as LSTM v2 and E6), with a 72-candle purge between fit and validation; never use the strict holdout or calibration blocks for early stopping.

## Risks and open questions

- **Evidence transfer risk:** almost all deep-learning wins cited are on event-level LOB (2-second horizons, millions of events, GPUs) or smooth long-horizon forecasting benchmarks; there is no direct 5m crypto-bar sequence benchmark. Applying those results to 42 engineered features on CPU is an extrapolation.
- **Publication and leakage bias:** high reported accuracies in finance DL often come from leakage-free-as-claimed targets, oracle population selection, or non-tradeable labels (S19, S20, S21). The local lab's own E13 calibration and E11 LOB checks show how easy it is to overstate skill.
- **Very small effective sample:** 3,875 independent horizon windows per symbol (even pooled ~27k) means deep models have little room to generalise; overlapping labels and a single 2.7-year period make walk-forward estimates noisy. The 5m report does not print the strict-holdout base-rate entropy or per-period class balance, so the true LL margin is uncertain.
- **Economics dominate:** at 5m, observed fee is 1.742 ATR and the requested bracket's before-fee break-even is 63.8% versus a 38.6% observed win rate. Unless execution becomes maker-only, fees fall, or brackets/horizons widen, even a genuinely better probability model has no positive-EV cell. Confirm actual venue fees and fill assumptions before spending compute.
- **Machine state:** at retrieval, 12 of 15 GiB RAM was already used (~3 GiB free) and there is no GPU; any training run risks swapping/thrashing or interfering with the serving stack. Timing estimates are extrapolations from one 576s E6 TCN run and one 169s HGB run, not measured on the proposed pooled dataset.
- **Dependency/policy boundaries:** LightGBM and CatBoost are **not installed** in the current venv (`lightgbm`/`catboost` import fail); adding them is an environment change outside this read-only task. The seven 5m CSVs are present, but pooling them changes the data contract and should be reviewed before use. No git, Docker, installs or training were performed here.
- **Serving contract risk:** any sequence bundle must return probabilities in `[-1, 0, 1]` class order, handle missing warmup bars, enforce causality at serving time, and stay within the existing artifact/registry promotion path; a sequence model also changes retraining and latency characteristics versus the tree bundle.
- **Open questions:** What is the exact strict-holdout class distribution and base-rate LL for 5m? Can the product accept a longer horizon or wider bracket than 1.5/1.0 ATR? Are maker fills achievable at the venue and what is the realistic fee tier? Is sub-minute/order-flow or cross-asset data obtainable within the lab's constraints? Would a cross-sectional label (relative return across the seven symbols) be in scope? Is a GPU or larger-memory host available for a one-off deep comparison, or must the answer remain CPU-bound? How many trials has the program already spent (multiple-testing budget) before adding another?
