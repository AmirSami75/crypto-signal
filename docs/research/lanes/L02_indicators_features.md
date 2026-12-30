# L02 — Technical Indicators and Feature Families for 5-Minute Crypto Perpetual Futures

**Scope:** research lane memo for the next signal-ml model version. Read-only investigation; no code, config, or data changed.
**Decision question:** which classic indicator/feature families deserve a place in a 5m perpetual-futures model, and which parts of the served 42-feature vector should be dropped or rebuilt?

## Sources

All URLs accessed **2026-12-27**. Direct full-text retrieval for ScienceDirect, Wiley, Springer, ACM, AMS, MDPI, preprints.org, and DSpace items was blocked or unavailable (HTTP 403/429/503 or index-only), so evidence from those venues is limited to indexed abstracts and sections returned by search. arXiv abstract pages were fetched directly. Claims below are stated at that evidence strength.

- **[S1]** Eross, A., McGroarty, F., Urquhart, A., & Wolfe, S. (2019). *The intraday dynamics of bitcoin*. Research in International Business and Finance. URL: https://www.sciencedirect.com/science/article/pii/S027553191830552X — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* 5-minute GMT tick-aggregated data; intraday volume/volatility/liquidity seasonality; volume rises through the day and falls from ~16:00 UTC; volatility highest around major equity opens; early-morning illiquidity.
- **[S2]** Shen, D., Urquhart, A., & Wang, P. (2022). *Bitcoin intraday time series momentum*. Financial Review. URL: https://onlinelibrary.wiley.com/doi/full/10.1111/fire.12290 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* first half-hour predicts last half-hour; high-volume/volatility sessions carry strongest predictability; economic gains from intraday momentum.
- **[S3]** Hudson, R., & Urquhart, A. (2021). *Technical trading and cryptocurrencies*. Annals of Operations Research, 297, 191–220. URL: https://link.springer.com/article/10.1007/s10479-019-03357-1 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* 14,919 rules in five families (moving average, filter, support/resistance, oscillator, channel breakout); daily data; significant in-sample returns survive multiple-testing adjustments; profits mostly from buy signals; breakeven costs often >50 bps; **no Bitcoin out-of-sample predictability**, while LTC/ETH/XRP still show predictability.
- **[S4]** Liu, Y., Tsyvinski, A., & Wu, X. (2022). *Common Risk Factors in Cryptocurrency*. Journal of Finance, 77(2), 1133–1177. URL: https://onlinelibrary.wiley.com/doi/10.1111/jofi.13119 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* market, size, and momentum factors explain cross-sectional crypto returns; 1–4 week momentum long-short strategies earn ~2.5–4.1% weekly; volume and volatility characteristics also sort returns; weekly/daily horizon, not intraday.
- **[S5]** Sobreiro, P., Martinho, D., Martins, R., & Vardasca, R. (2026). *Multi-Timeframe Feature Engineering for Bitcoin Market Prediction: A Price-Level-Agnostic Machine Learning Approach*. Forecasting, 8(3), 40. URL: https://www.mdpi.com/2571-9394/8/3/40 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* 37 scale-free features across 15m/4h/1d/3d, 6,951 samples; RF CV ROC-AUC 0.6086, 2025 holdout 0.6087; 4h features contribute 32.84% of XGBoost gain vs 15m 13.43%; 4h Bollinger position top feature; **HTF timestamp alignment leak inflated ROC-AUC by ~0.20 (0.73–0.81 → 0.57–0.61)**; 0.60 AUC does not survive realistic round-trip fees (185 trades × 0.2% ≈ 37 points).
- **[S6]** Islas Anguiano, J. Á., & García-Medina, A. (2025). *Technical Analysis Meets Machine Learning: Bitcoin Evidence*. arXiv:2511.00665. URL: https://arxiv.org/abs/2511.00665 — **Type:** preprint. **Retrieved:** 2026-12-27. *Evidence used:* BTC sample after Jan-2024 spot ETF; LSTM cumulative return ~65.2% in under a year, ahead of LightGBM, EMA crossover, and MACD+ADX. *Caveat:* short single-asset sample; no cost-aware purged holdout visible in abstract; treat as anecdotal, not evidence of durable edge.
- **[S7]** Hasanli, R., & Dursun, M. (2025). *Integrating High-Dimensional Technical Indicators into Machine Learning Models for Predicting Cryptocurrency Price Movements and Trading Performance: Evidence from Bitcoin, Ethereum, and Ripple*. FinTech, 4(4), 77. URL: https://www.mdpi.com/2674-1032/4/4/77 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* 86 technical indicators plus OHLCV on daily BTC/ETH/XRP; 25 PCA components needed for ~90% of variance, evidence of heavy collinearity; scaler and PCA fitted on training data only to prevent leakage; daily direction accuracy 52–56%. *Caveat:* daily horizon and long-only backtest; use for redundancy/leakage design, not for 5m edge claims.
- **[S8]** Saidd, N. (2026). *Do Technical Indicators Improve Deep Learning Forecasts? An Empirical Ablation Study Across Asset Classes*. Preprints.org, doi:10.20944/preprints202602.0692.v1. URL: https://www.preprints.org/manuscript/202602.0692/v1 — **Type:** preprint (not peer-reviewed). **Retrieved:** 2026-12-27. *Evidence used:* 500 daily experiments (10 assets × 5 feature sets × LSTM/GRU × 5 seeds); raw OHLCV baseline has lowest mean RMSE (0.166) and highest directional accuracy (55.7%); adding all indicators degrades RMSE by +34.6%; trend +25.8%, momentum +19.7%, volatility +13.1%; crypto volatility block −7.1% (worse); only FX improved with volatility indicators (+4.2%). *Caveat:* daily and next-day price level, not 5m returns/barriers.
- **[S9]** Hooker, G., Mentch, L., & Zhou, S. (2021). *Unrestricted permutation forces extrapolation: variable importance requires at least one more model, or there is no free variable importance*. Statistics and Computing. URL: https://arxiv.org/abs/1905.03151 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* permute-and-predict importance is misleading when features are dependent; breaking dependence forces extrapolation and inflates/loses importance; alternatives require conditional sampling or refitting/group-aware measurement.
- **[S10]** Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). *Leakage in data mining: Formulation, detection, and avoidance*. ACM Transactions on Knowledge Discovery from Data, 6(4). URL: https://dl.acm.org/doi/10.1145/2382577.2382579 — **Type:** peer-reviewed journal article. **Retrieved:** 2026-12-27. *Evidence used:* leakage taxonomy; normalization/PCA/feature selection fitted before the train/test split leaks future distribution; recommend explicit learn-predict separation and temporal feature construction.
- **[S11]** Bailey, D. H., Borwein, J., López de Prado, M., & Zhu, Q. J. (2014). *Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance*. Notices of the AMS, 61(5), 458–471. URL: https://www.ams.org/notices/201405/rnoti-p458.pdf — **Type:** peer-reviewed mathematics magazine article. **Retrieved:** 2026-12-27. *Evidence used:* with many trials, high in-sample Sharpe/return arises from noise; must count trials and deflate performance; out-of-sample tests are not optional.
- **[S12]** Garaj, H. (2026). *Forecasting short term returns in Cryptocurrency Futures Using Order Book and Trade Dynamics*. Charles University master's thesis. URL: https://dspace.cuni.cz/handle/20.500.11956/213492 — **Type:** master's thesis (not peer-reviewed). **Retrieved:** 2026-12-27. *Evidence used:* BTC/USDT perpetual, 100 ms data, 20-level LOB; OFI/TFI models explain ~7.35% OOS R² at 100 ms, OOS R² falls to a few tenths of a percent at 10 s and hundredths at 30 s; no economically meaningful advantage beyond 30 s, and none at 1–10 min.

## Findings

### 1. Current 42-feature vector: inventory and disposition

The served bundle is the 38-column base vector in `features/builder.py` plus the four barrier/policy columns from `labeling/triple_barrier.py`; the brief's 42 count matches `38 + 4`. (`funding_rate_last`, `funding_rate_chg_3`, `oi_change_1` are conditional builder columns and absent from the BTC-only bundle.)

| Family | Current columns | Count | Assessment | Proposed disposition |
|---|---|---:|---|---|
| Returns | `log_return_{1,3,6,12,24,72}` | 6 | Useful multi-scale returns but unnormalised by volatility | Keep; add vol-normalised versions for tests |
| Momentum | `momentum_{1,3,6,12,24,72}` | 6 | **Exact monotone duplicate**: `momentum_k = exp(log_return_k) − 1`; axis-aligned trees split on order, so these duplicate every `log_return_k` split | **Drop all six** now |
| Volatility | `volatility_{6,24,72,168}` | 4 | Overlapping rolling stds; on 5m, 168 bars = 14h, not 7 days; no asymmetry term | Compress to 2 plus vol ratios; add semivariance skew |
| Trend location | `sma_ratio_{6,24,72,168}`, `ema_ratio_12`, `ema_ratio_26`, `macd_normalized` | 7 | Seven closely related distance-from-MA measures; MACD is a linear combination of EMAs; no trend-quality measure | Keep at most 3 after ablation; add ADX and efficiency ratio |
| Oscillators | `rsi_14`, `stochastic_14`, `bollinger_z_20` | 3 | Stochastic is the close's position in the N-bar range (same family as Donchian); Bollinger z is a mean-reversion position; all can saturate | Keep one mean-reversion position + RSI; avoid stacking near-identical oscillators |
| Volatility level | `atr_14_normalized` | 1 | Scale-free, useful barrier denominator and regime input | Keep; add ATR percentile/ratio |
| Volume | `volume_log_change_1`, `volume_ratio_24`, `volume_ratio_168` | 3 | Volume spike measures, but no signed volume pressure or VWAP; 168-bar window is 14h at 5m | Keep ratios (rescale windows); add CMF/OBV/VWAP candidates |
| Candle anatomy | `candle_body`, `high_low_range`, `upper_shadow`, `lower_shadow` | 4 | All useful raw anatomy; no bounded close-location or body/range ratio | Keep; add CLV and body/range ratios |
| Calendar | `hour_sin`, `hour_cos`, `weekday_sin`, `weekday_cos` | 4 | One 24h harmonic and one 7d harmonic; matches intraday seasonality evidence [S1] but coarse | Keep; test weekend dummy + 2nd daily harmonic |
| Barrier/policy | `take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio`, `direction_sign` | 4 | Not market features; needed to price multiple brackets, but `direction_sign` may let model learn side bias | Keep for multi-bracket model; audit `direction_sign` importance and mirror-test |

**Headline audit results**
- **6 of 42 columns are exact duplicates** for tree models (`momentum_*`). They dilute feature subsampling and inflate importance counts without adding partitions. Drop before any new features are tested.
- **Bar-count windows are interval-relative.** The 1h config's `*_168` is one week; at 5m it is 14 hours. The 5m model's `volatility_168`, `sma_ratio_168`, and `volume_ratio_168` therefore do not represent daily/weekly context. Define windows in hours/days and convert per interval (5m: 12 bars/hour, 288 bars/day, 2,016 bars/week).
- **7 trend-location columns** are largely redundant representations of the recent path; adding more moving-average variants is the lowest-value direction.
- **No multi-timeframe context is in the served 42.** `features/mtf.py` exists (causal `close_time` as-of join, H4 `trend_ema_ratio`, `atr_pct`, `close_vs_ema20`) but `config.toml` has `mtf_context = false`; it was not trained/served.
- **No trend-quality, volatility-regime, signed-volume, or VWAP features** are present in the 42.

### 2. Family-level evidence and verdict for 5m decisions

| Family | Published evidence | What it means for this 5m system | Priority |
|---|---|---|---|
| Trend: EMA/SMA ratios, MACD | Moving-average rules are historically profitable in sample across crypto, but Bitcoin OOS showed no predictability; mutual correlation with time-series momentum is high [S3]. Multi-timeframe 4h Bollinger position/RSI dominate importance in a 15m BTC model [S5]. | Trend context at a **higher timeframe** is better supported than adding more 5m MA variants. ADX/efficiency ratio measure *quality*, which the current vector lacks; they are not more price-level lags. | Medium; MTF high |
| Momentum: RSI, Stochastic, ROC, momentum | RSI/Stochastic are bounded transforms of the same path; RSI appears in top features only alongside 4h context [S5]. Intraday momentum exists in BTC at 30-min boundaries and depends on volume/volatility sessions [S2]. | Keep one 5m RSI/Stochastic; do not add RSI/Stochastic/Williams %R/CCI variants. Prefer vol-normalised returns and session-conditioned momentum tests. | Low for new oscillators; medium for vol-normalised returns |
| Volatility: ATR, Bollinger, Keltner, Donchian | Volatility indicators degrade least in the daily ablation (still −7.1% RMSE for crypto) [S8]; ATR/BB/Donchian measure related range quantities; BB position is strongest MTF feature [S5]. | Volatility information is real (especially magnitude/regime), but only a **compact regime block** is justified: ATR percentile, vol ratio, semivariance skew, squeeze. Do not add Donchian as a duplicate of stochastic. | High (regime features), low (new names for same range) |
| Volume: OBV, CMF, MFI, VWAP, profile | OBV/CMF/MFI are cumulative or rolling transforms of signed volume; VWAP is a volume-weighted price reference. They are OHLCV-only except true profile. Aggregated trade flow at 15m/12h added only +0.0020 log-loss margin [internal E9], and 100ms order-flow signal decays by 30s [S12]. | OHLCV volume proxies are cheap but have a weak prior at 5m; test **one compact signed-volume/VWAP block**, not all indicators. Do not expect true volume-profile or aggressor-flow edge from OHLCV alone. | Medium-low |
| Candlestick anatomy | No strong independent crypto evidence; body/shadows are intra-bar price geometry and are strongly related to range/volatility. | Keep existing anatomy; add only bounded CLV/body-range ratios that trees cannot derive by division. Avoid hand-crafted named candle patterns. | Low |
| Time-of-day | 5m Bitcoin data show intraday volume/volatility/liquidity seasonality [S1]; intraday momentum depends on high-volume/volatility sessions [S2]. | Keep cyclical hour features; test weekend dummy and second harmonic. Do not assume a stable hour effect across regimes without walk-forward validation. | Medium-low |
| Multi-timeframe | 15m/4h/daily/3d pipeline shows 4h contributes 32.8% of gain vs 15m 13.4% [S5]; naive HTF alignment inflated AUC by ~0.20 [S5]. | Highest-value structural addition, **if** alignment uses closed-candle `close_time` (already implemented in `mtf.py`). For ~30min holds, test 15m+1h before 4h. | High |

### 3. Redundant or harmful patterns for tree models

- **Monotone duplicates are free losses.** For axis-aligned trees, any strictly monotone transform of one column produces identical split thresholds; z-scoring a tree feature changes nothing except numerical convenience. Duplicate columns waste feature-subsampling slots and make importance ranks look more diverse than they are.
- **Collinearity is measurable in this domain.** 86 daily indicators requiring 25 PCs for ~90% variance [S7]; 37 MTF features show only a narrow model band and moderate AUC [S5]. Adding indicators does not monotonically add information.
- **Indicator augmentation can hurt out-of-sample.** The strongest controlled ablation found raw OHLCV beat all four indicator-augmented blocks; all-indicators worst (+34.6% RMSE) [S8]. That study is daily, but it is a direct warning against dumping 80+ TA-Lib columns into a tree.
- **Oscillator saturation and regime drift.** RSI/Stochastic hit 0/1 bounds; a tree can split them, but their economic meaning changes across bull/bear/high-vol regimes. Use bounded positions only as one input and validate per fold.
- **Don't add named duplicates:** Keltner/Donchian/stochastic are all range-position transforms; OBV/CMF/MFI are all volume-price transforms; MACD/EMA ratios/SMA ratios are all path-location transforms. Choose one compact representative per mechanism.

### 4. Look-ahead and normalisation traps (must be fixed before testing features)

1. **Higher-timeframe open-time leakage.** A 4h candle timestamped 08:00 only closes at 12:00. Joining on open timestamps gives 15m rows at 08:00–11:59 future information; measured inflation ~0.20 AUC [S5]. Use `close_time = timestamp + ΔT` and backward `merge_asof` on `close_time`; `features/mtf.py` implements this. Add a unit test that mutates an unclosed higher candle and asserts no change to earlier lower-TF rows.
2. **Scaler/PCA/quantile leakage.** Fit means, stds, medians, ranks, winsorisation, PCA, and feature selection on training blocks only; apply to validation/test [S7][S10]. Full-series z-scores or full-series PCA are leakage even if the model never sees test labels.
3. **Centered or backwards-looking rolling statistics.** Every `rolling(...).mean()/std()/min()/max()` must be backward-only with `min_periods` matching warm-up; never use `center=True`, negative shifts, or full-sample expanding statistics that include future rows. Current tests pin the causal contract; keep and extend them.
4. **Global decompositions.** Wavelet/EMD/Hurst/PCA fitted on the whole series makes basis functions depend on future observations [S5][S10]. Compute only within causal windows or fit on train only.
5. **Warm-up and serving parity.** `WARMUP_COLUMNS` and `LONGEST_WINDOW = 168` are shared by training and serving. If 288/2,016-bar features are added, serving must fetch that much history or the row must remain NaN; do not fill forward across a NaN warm-up. Avoid creating a feature whose first valid value appears only after the label horizon starts.
6. **Interval semantics.** Reusing 1h-tuned windows on 5m silently changes meaning (168 bars = 14h vs 168h). Parameterise by hours, not by bars, and version the feature metadata with the interval.
7. **Volume/VWAP anchors.** Rolling VWAP and anchored-from-session VWAP are causal if the anchor time is known at the bar. Full-day VWAP using the final day's volume is not available intraday; do not compute daily VWAP from the completed day and merge it backward.
8. **Barrier columns are policy, not market state.** `take_profit_atr`, `stop_loss_atr`, `risk_reward_ratio`, `direction_sign` must match the exact bet being priced. If a model is fitted with a 1.5/1.0 bracket and served for 2.0/2.0 bots, its features and labels are misaligned.
9. **Feature-name stability.** Column order is part of the serving contract (`FeatureFrame.columns`); version features and metadata, and reject silently renamed/reordered columns.

### 5. Feature selection and importance that survive non-stationarity

- **Use out-of-sample decision metrics, not impurity importance.** Score with purged/embargoed chronological holdout or CPCV (barrier labels overlap; uniqueness weights). Report log-loss, ECE, and fee-aware net expectancy in R or ATR. Feature work that cannot move these is not promoted.
- **Group correlated features before importance.** Unrestricted permutation of one member of a correlated group forces extrapolation and misattributes importance [S9]. Block-permute whole families (e.g., trend block, volatility block, volume block) or use conditional permutation; if the block drop hurts, the family matters, not one arbitrary column.
- **Stability selection over walk-forward folds.** Keep features selected in ≥60–70% of time folds; report Jaccard overlap of top-10 features across folds. A feature that is important in one regime only is a regime indicator, not a stable alpha source.
- **Count every trial.** The repo already has E0–E13 all rejected; feature sweeps add multiple-testing debt. Log each candidate as a trial and apply deflated Sharpe / PBO discipline when reporting strategy performance [S11].
- **Prefer simple baselines and linear probes.** The MTF study's holdout logistic regression matched or beat tree ensembles [S5]. Always test a small linear/logistic model on the candidate block; if it cannot rank, trees are unlikely to rescue it.
- **Placebo test.** Shuffle labels (or block-shuffle future returns), repeat the exact selection pipeline, and confirm false-selected features are near the nominal rate before believing any importance ranking.

## Formulas

Notation: `C_t, O_t, H_t, L_t, V_t` are close/open/high/low/volume at bar `t` (5m unless stated); `r_t = ln(C_t/C_{t-1})`; all rolling windows are trailing inclusive of `t`; `EMA_n` is an exponential moving average with `adjust=False`; `ATR_n` is Wilder's ATR; `TP_t = (H_t+L_t+C_t)/3`.

- **Log return / momentum (existing):** `log_return_k = C_t / C_{t-k}` in log form `ln(C_t/C_{t-k})`; `momentum_k = C_t/C_{t-k} - 1 = exp(log_return_k) - 1`.
- **Volatility (existing):** `σ_w = std(r_{t-w+1..t})`.
- **RSI (existing):** Wilder `RS = EWMA(alpha=1/14, gains) / EWMA(alpha=1/14, losses)`, `RSI = 100 - 100/(1+RS)`; builder divides by 100.
- **Bollinger z (existing):** `z_BB = (C_t - SMA_20) / std_20(C)`.
- **Stochastic %K (existing):** `K_14 = (C_t - min_14(L)) / (max_14(H) - min_14(L))`.
- **ATR (existing):** `TR_t = max(H_t-L_t, |H_t-C_{t-1}|, |L_t-C_{t-1}|)`; `ATR_14 = Wilder_14(TR)`; `atr_norm = ATR_14/C_t`.
- **ADX / DI (candidate):** `+DM = max(H_t-H_{t-1},0)` if `> -DM`, else 0; `-DM = max(L_{t-1}-L_t,0)` if `> +DM`, else 0; `DI± = 100*Wilder_14(±DM)/ATR_14`; `DX = 100*|DI+ - DI-|/(DI+ + DI-)`; `ADX = Wilder_14(DX)`. Use `DI_spread = (DI+ - DI-)/(DI+ + DI-)`.
- **Kaufman efficiency ratio (candidate):** `ER_n = |C_t - C_{t-n}| / Σ_{i=t-n+1}^{t} |C_i - C_{i-1}|`, bounded 0–1.
- **Realised semivariance skew (candidate):** `RS+ = Σ_{w} max(r_i,0)^2`, `RS- = Σ_w max(-r_i,0)^2`, `skew_w = (RS+ - RS-)/(RS+ + RS-)`.
- **ATR percentile (candidate):** `pct_ATR = rank of ATR_14/C_t among trailing W bars / W` (trailing only, W=720 or 2,016).
- **Volatility ratio (candidate):** `vr = σ_6/σ_168` or `σ_24/σ_168` (short/long trailing vol).
- **Bollinger/Keltner squeeze (candidate):** `squeeze = (BB_upper_20 - BB_lower_20) / (2*k*ATR_14)` with `k=1.5` or 2; lower values mean compressed range.
- **Close location value / body-range (candidate):** `CLV_t = ((C_t-L_t) - (H_t-C_t))/(H_t-L_t)` (0 if H=L); `body_range = |C_t-O_t|/(H_t-L_t)`; `wick_asym = ((H_t-max(O,C)) - (min(O,C)-L_t))/(H_t-L_t)`.
- **Chaikin Money Flow (candidate):** `MFM_t = ((C_t-L_t)-(H_t-C_t))/(H_t-L_t)` (0 if H=L); `MFV_t = MFM_t * V_t`; `CMF_n = Σ_n MFV / Σ_n V`.
- **MFI (candidate):** on typical price `TP_t`; `MFI_14 = 100 - 100/(1 + Σ_n(TP_t*V_t for TP up) / Σ_n(TP_t*V_t for TP down))`.
- **OBV slope (candidate):** `OBV_t = Σ_{i≤t} sign(C_i-C_{i-1}) V_i`; feature = `(OBV_t - OBV_{t-n}) / std_n(ΔOBV)` (z-slope over n=24/72; avoids raw volume scale).
- **VWAP deviation (candidate):** `VWAP_{t,W} = Σ_{i=t-W+1}^{t} TP_i V_i / Σ_{i=t-W+1}^{t} V_i`; `vwap_dev = (C_t - VWAP_{t,W}) / ATR_14`. Anchored variant resets `T` at a known clock start (e.g., 00:00 UTC or Monday 00:00 UTC) and uses only bars since the reset.
- **Volume seasonal z (candidate):** `z_vol = (ln(1+V_t) - median(ln(1+V_{t-7d, same hour}))) / MAD(...)`; uses trailing 7 days at the same hour/day bucket, requires 2,016+ bars of warm-up.
- **MTF context (candidate):** on closed higher-timeframe candles (15m/1h/4h), `trend_ratio = EMA_20/EMA_50`, `close_vs_ema20 = C/EMA_20 - 1`, `atr_pct = ATR_14/C`, `bb_pos = (C - SMA_20)/(2*std_20)`, `rsi_14`; join with `close_time = higher.timestamp + interval` via backward as-of.

### Group A — OHLCV-only candidates for the next model version

Cost key: **S** <0.5 engineer-day; **M** 0.5–2 days incl. data plumbing/tests; all require a retrain and holdout gate.

| Name | Formula | Window (5m bars / time) | Expected mechanism | Cost |
|---|---|---|---|---:|
| `volnorm_ret_{6,24,72}` | `log_return_k / (σ_168 * sqrt(k/12))` | k=6/24/72; σ over 168 bars (14h) or 288 bars (24h) | Momentum normalised by prevailing vol, comparable across coins | S |
| `vol_ratio_short_long` | `σ_24 / σ_288` | 24 (2h) and 288 (24h) | Volatility term structure/regime; replaces raw level stack | S |
| `atr_pct_rank_720` | trailing percentile rank of `ATR_14/C` | 720 (2.5d) or 2,016 (7d) | Volatility regime; gates size/expectancy in high-vol states | S |
| `semivar_skew_24` | `(RS+ - RS-)/(RS+ + RS-)` | 24 bars (2h) | Directional volatility asymmetry; crash/risk-pressure proxy | S |
| `squeeze_bb_atr` | `(BB_upper - BB_lower)/(2*ATR_14)` | 20 (1h40m) + ATR14 | Volatility compression preceding expansion; distinct from direction | S |
| `adx_14`, `di_spread_14` | Wilder ADX/DI formulas above | 14 bars (70m) | Trend quality rather than more lagged price; low values identify chop | M |
| `er_24` | Kaufman efficiency ratio | 24 (2h) | Trendiness/path efficiency; cheap regime separator | S |
| `clv`, `body_range` | CLV/body-range formulas | single bar | Bounded candle anatomy; trees cannot divide body by range | S |
| `cmf_20` | Chaikin money flow | 20 (1h40m) and/or 48 (4h) | Signed volume pressure; volume confirmation | S |
| `obv_slope_z_24` | OBV z-slope | 24 (2h) / 72 (6h) | Accumulation/distribution trend in volume | S |
| `vwap_dev_24h` | deviation from rolling 288-bar VWAP / ATR | 288 (24h) | Mean-reversion vs extrapolation around volume-weighted fair value | S/M |
| `avwap_dev_week` | anchored VWAP from Monday 00:00 UTC / ATR | up to 2,016 (7d) | Anchor-VWAP institutional reference; strict causal anchor | M |
| `vol_seasonal_z_7d` | log-volume z vs same-hour trailing 7d | 2,016 warm-up | Volume surprise after removing intraday seasonality [S1] | M |
| `hour_sin_2`, `hour_cos_2`, `weekend` | `sin/cos(4πh/24)`, Saturday/Sunday dummy | 1 bar | Second daily harmonic + weekend regime; captures finer session shape | S |
| `mtf_1h_*` (5 cols) | 1h `trend_ratio`, `close_vs_ema20`, `atr_pct`, `bb_pos`, `rsi_14` | closed 1h candles, aligned by close_time | Higher-timeframe trend/vol regime; strongest external support [S5] | M (code exists) |
| `mtf_15m_*` (3–5 cols) | same on closed 15m candles (resample 5m) | closed 15m candles | Intermediate context closer to ~30min holding horizon | M |
| `mtf_4h_*` (3 cols) | `trend_ratio`, `atr_pct`, `close_vs_ema20` | closed 4h candles | Regime context; optional after 1h test; exact `mtf.py` columns | S/M (data exists for 7 symbols) |
| `vwap_session_dev` | `(C_t - session_VWAP)/ATR_14`, session resets 00:00 UTC | day-to-date | Intraday fair-value stretch; causal reset | S |

**Recommended first tranche (minimal, high-signal-to-cost):** drop 6 momentum duplicates; add `volnorm_ret` (3), `vol_ratio` (1), `atr_pct_rank` (1), `semivar_skew` (1), `squeeze` (1), `adx`/`di_spread` (2), `er_24` (1), `clv`/`body_range` (2), `mtf_1h_*` (5), `vwap_dev_24h` (1), `hour_sin_2`/`hour_cos_2`/`weekend` (3): **42 − 6 + 21 = 57 columns** (before compression of the 7 trend-location columns). Do not add all candidate columns at once; test in blocks to keep multiple-testing debt visible.

### Group B — needs-extra-data (explicitly NOT in the OHLCV-only next version)

These are listed only to mark the boundary; they cannot be computed from standard OHLCV bars alone and should be handled in the derivatives/microstructure lane with point-in-time rules.

| Candidate | Required data | Why it is outside OHLCV-only | Cost/priority |
|---|---|---|---:|
| Funding rate level, change, z-score | Binance fapi funding rate history (8h) | Funding values are exchange-published derivatives data, not in OHLCV | M / high (orthogonal) |
| Open interest change, OI z-score | fapi openInterestHist | Exchange derivative state | M / high |
| Basis (perp mark/index vs spot), premium | mark price / index / spot klines | Requires extra price series | M / medium |
| Taker buy/sell imbalance, CVD, trade count, large-trade share | aggTrades or extended kline fields (taker buy volume) | Standard OHLCV has only total volume; E9 tested aggregated flow at 15m/12h with tiny margin | L / low at 5m |
| Long/short ratio, top-trader ratio, liquidation events | exchange public endpoints | Not derivable from OHLCV | M / medium |
| Order book imbalance / depth / OFI | LOB snapshots at 100ms–1s | [S12]: signal largely gone beyond ~30s; not viable for 5m | L / very low |
| True volume profile (POC/VAH/VAL) | trade-by-price or 1m execution data | OHLCV 5m cannot uniquely identify volume-at-price; approximating from candle range would be a fake precision | L / low |

## Hypotheses

Each hypothesis must be tested on the same frozen baseline, with purged chronological holds and fee-aware labels. A failed hypothesis is recorded as REJECT like E0–E13.

- **H1 — De-duplicate and rescale windows without losing discrimination.**
  - *Statement:* Removing the six `momentum_*` duplicates and replacing 168-bar windows with interval-aware 288/2,016-bar windows preserves or improves holdout log-loss and fee-aware expectancy while reducing feature count.
  - *Deciding metric:* Purged holdout log-loss (primary); fee-aware net expectancy in ATR (secondary); top-10 feature-importance Jaccard stability across walk-forward folds.
  - *Pass/fail rule:* PASS if holdout log-loss is no worse than the 42-feature baseline (Δ ≤ 0), fee-aware net expectancy is not lower, and feature count/importance dilution is reduced. FAIL if either metric degrades beyond its fold noise.
  - *Expected cost:* 0.5 engineer-day; one CPU retrain (~10–30 min).

- **H2 — Closed higher-timeframe context improves 5m ranking.**
  - *Statement:* Adding 1h (and then 15m/4h) `close_time`-aligned scale-free context features (trend ratio, close-vs-EMA20, ATR%, BB position, RSI) improves holdout log-loss and fee-aware expectancy versus the best 5m-only set.
  - *Deciding metric:* Pairwise holdout log-loss delta; fee-aware expectancy/PF across folds; explicit future-mutation alignment test.
  - *Pass/fail rule:* PASS if Δlog-loss ≤ −0.005 nats AND fee-aware expectancy improves in ≥2 of 3 chronological folds AND alignment test passes. FAIL if the gain disappears after correcting alignment (cf. [S5]) or is absent on ≥2 folds.
  - *Expected cost:* 1–2 engineer-days; existing `mtf.py` and `config.toml` gate; need closed 15m/1h/4h frames for training universe; retrain.

- **H3 — A compact volatility-regime block adds value without sign leakage.**
  - *Statement:* Adding `atr_pct_rank`, `vol_ratio`, `semivar_skew`, `squeeze`, and `volnorm_ret` improves calibration/log-loss and does not worsen the high-volatility slice; it is not expected to flip expectancy by itself.
  - *Deciding metric:* ECE and log-loss; fee-aware expectancy by ex-ante vol tercile; block-permutation importance.
  - *Pass/fail rule:* PASS if ECE improves and log-loss is no worse overall, and high-vol tercile expectancy is not worse than baseline. FAIL if gains are confined to one fold/regime or if high-vol expectancy degrades.
  - *Expected cost:* 1 engineer-day; retrain; requires trailing percentile computation and causal tests.

- **H4 — OHLCV volume/VWAP proxies have incremental OOS value beyond existing volume ratios.**
  - *Statement:* Adding `cmf_20`, `obv_slope_z_24`, `vwap_dev_24h`, and `vol_seasonal_z_7d` to the current volume block improves holdout log-loss in at least two symbols/folds.
  - *Deciding metric:* Holdout Δlog-loss vs matched baseline; grouped conditional permutation; symbol-level sign consistency.
  - *Pass/fail rule:* PASS if Δlog-loss ≤ −0.003 nats AND improvement appears in ≥2 symbols and ≥2 folds. FAIL if only one symbol or one fold drives it (given E9's tiny aggregated-flow margin and [S12] decay, a FAIL is the base case).
  - *Expected cost:* 1–2 engineer-days; retrain; 7d volume-seasonal warm-up adds serving-history constraint.

- **H5 — Grouped, stability-aware selection outperforms raw permutation importance.**
  - *Statement:* Replacing raw permute-and-predict importance with pre-registered feature blocks, conditional/grouped permutation, walk-forward stability selection, and a trial ledger reduces false selections on placebo labels without worsening holdout log-loss.
  - *Deciding metric:* False-selection rate on block-shuffled/placebo labels; number of selected features; holdout log-loss; Jaccard stability of selected set across folds.
  - *Pass/fail rule:* PASS if placebo false-selection ≤5% AND holdout log-loss no worse AND selected feature count ≤15. FAIL if selection remains unstable or placebo selects the same count as real labels.
  - *Expected cost:* 1 engineer-day plus permutation/refit compute; no new data.

## Implementation notes

- **Files for a future implementation (not changed here):** add pure indicator functions to `src/signal-ml/src/crypto_signal/features/indicators.py`; add columns/causal tests in `features/builder.py`; extend `features/mtf.py` for extra 15m/1h context columns; expose knobs in `config.toml`; add tests alongside existing feature tests. Keep `FeatureFrame.columns` tuple semantics and metadata feature list.
- **Window registry:** define `bars_per_hour = interval_minutes`-derived (5m → 12, 15m → 4, 1h → 1); specify windows in hours/days (`W24 = 24*bars_per_hour`, `W7D = 168*bars_per_hour`) and record actual bar counts in model metadata. Update `WARMUP_COLUMNS`/`LONGEST_WINDOW` accordingly; do not keep `LONGEST_WINDOW = 168` if a 2,016-bar feature is added.
- **Warm-up policy:** for 7d features, require 2,016 prior bars; serving refuses shorter history rather than fabricating context. Prefer 24h features first to avoid making the 5m scanner dependent on a week of history for low-history listings.
- **Strict causality tests:** (1) mutate candle `t+1` and assert features at `≤ t` are byte-identical; (2) mutate a not-yet-closed higher-TF candle and assert lower-TF rows before its close are unchanged; (3) assert every rolling stat equals a manual trailing computation; (4) assert scaler/PCA fits see only training rows in test harness.
- **Evaluation protocol:** build fee-aware barrier labels with the actual bracket(s) the bots trade; purge by `max_horizon`; use uniqueness weights for overlapping barrier rows; score holdout log-loss, ECE, and net expectancy in ATR/R. Log every tested feature block and seed in the trial ledger; compute deflated Sharpe/PBO for strategy-level claims [S11].
- **Importance reporting:** report grouped permutation (families) plus conditional/leave-one-block-out refit on holdout; show top-10 Jaccard across folds. Do not report only split gain/impurity importance for correlated features [S9].
- **Rollout sequence:** (0) freeze current baseline + metadata; (1) H1 de-dup/rescale; (2) H2 MTF; (3) H3 vol-regime; (4) H4 volume/VWAP; (5) H5 selection protocol. Each step is a separate experiment, not a combined kitchen-sink change.
- **Do not ship extra-data features in the OHLCV-only model.** Group B items require point-in-time ingestion, missing-data handling, and separate holdout evidence.
- **Keep barrier/policy features aligned with the traded bracket.** If per-bot brackets differ (current fleet 1.5/1.0 to 3.0/2.0), either train the model across the barrier grid and include exact geometry or price each bot's bracket separately; never serve a model trained on 1.5/1.0 as if it described 2.0/2.0.

## Risks and open questions

- **Costs dominate the label wall.** Every external crypto study reviewed either uses daily bars or explicitly shows that gross classification gains disappear after realistic fees [S5][S3]. No indicator family should be expected to turn the current negative expectancy positive by itself; feature work only helps if the label/bracket/execution economics are fixed in parallel.
- **Evidence transfer risk.** The strongest feature-level evidence is daily [S7][S8] or 15m [S5]; the strongest microstructure evidence says order-flow alpha is gone by 30s [S12]. The 5m perp regime sits between these and is sparse in peer-reviewed literature. Conclusions here are necessarily weighted toward structural principles (redundancy, leakage, alignment) rather than point estimates of edge.
- **Publication and extraction gaps.** Several sources were available only as indexed abstracts/sections due to 403/429/503 blocks (recorded under Sources); especially [S4], [S5], [S7], and [S8] details should be re-checked against PDFs before any promotion decision. The [S8] ablation is a preprint and daily; [S3] is daily and shows no Bitcoin OOS edge; [S6] is a very short single-asset preprint.
- **Non-stationarity and importance instability.** Feature importance rankings can vary nearly as much within a bootstrap/window as across windows in non-stationary financial data; treat any single-fold importance ranking as provisional. Use stability selection, regime-stratified reporting, and regular retraining with drift alarms.
- **Window/interval mismatch is a live bug risk.** The 5m bundle currently inherits 1h-tuned bar counts (168 bars = 14h). Adding 2,016-bar features raises warm-up/serving-history requirements and could silently NaN-out early rows for newly listed alts; resolve before serving.
- **5m coverage and symbol shift.** Only seven symbols have 5m files; the scanner prices hundreds of perps. Pooled scale-free features help only if training covers the symbols/liquidity regimes being served; alt low-liquidity behavior (SKYAI, SQD, INIT, UB) is not represented. This is a data-lane prerequisite, not a feature fix.
- **Side bias and policy leakage.** `direction_sign` and bracket columns can encode fleet policy (long/short bias) rather than market information; observed long win rate (31%) vs short (45.7%) suggests the model may be learning a regime-specific side effect. Test mirror-augmented training and side-split calibration.
- **Open questions for the next lane:** (1) Is 1h or 4h MTF the right context for ~30min holds, and does 4h help only in trend regimes? (2) Should volatility features be model inputs or a serving-time regime gate? (3) Does adding a 24h VWAP/seasonal volume baseline change calibration for newly listed alts? (4) Which features are stable across BTC/ETH/SOL vs BTC-only training? (5) Can Binance public archives fill 5m history for the top 30–50 perps without survivorship/listing leakage?
