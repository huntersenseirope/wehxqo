# GigaBTC v1.02 — QuantConnect (LEAN) & Freqtrade Python Modules

Standalone, release-synced **Python + NumPy** implementation of the **GigaBTC v1.02** walk-forward structural and non-parametric quantile Bitcoin valuation model for **QuantConnect (LEAN)** and **Freqtrade**.

- **Zero external APIs, zero network calls, zero `pandas`/`scipy` in the core engine (`gigabtc_core.py`)** — runs 100% locally inside QuantConnect Cloud, LEAN CLI, Freqtrade backtesting/hyperopt/dry-run/live, or any Python 3.10+ environment.
- **100% Non-Repainting & Zero Lookahead Bias:** Consumes strictly completed calendar-month BTC/USD closes. The QuantConnect wrapper uses `TradeBarConsolidator(Calendar.Monthly)`, and the Freqtrade strategy shifts completed monthly closes strictly by `+1` calendar month.
- **2010–2017 History Bridge (`bridge_history=True`):** Embeds the 90 pre-listing reference monthly BTC/USD closes (`2010-07` through `2017-12`) prior to your exchange feed's first completed month so Binance/Coinbase feeds starting in 2017–2020 achieve full-history v1.02 parity.
- **5-Tier Dynamic DCA Valuation Zones:** Classifies price against the causal non-parametric `[q10, q25, q75, q90]` corridor (`Deep Value`, `Accumulate`, `Fair Value`, `Elevated`, `Overheated`) with built-in stake/weight multipliers.

Live dashboard & research: **[https://gigabtc.app/gh](https://gigabtc.app/gh)**  
Open-source reference repository: **[https://github.com/gigabtc-research/gigabtc-model](https://github.com/gigabtc-research/gigabtc-model)**

---

## Files Included

| File | Purpose |
| --- | --- |
| `gigabtc_core.py` | Pure Python + NumPy GigaBTC v1.02 engine (`GigaBTCEngine`, `GigaBTCResult`, `MODEL_VERSION = "v1.02"`) |
| `quantconnect_indicator.py` | QuantConnect LEAN `GigaBTCIndicator(PythonIndicator)` + `GigaBTCDynamicDCAAlgorithm(QCAlgorithm)` |
| `freqtrade_strategy.py` | Freqtrade `GigaBTCDynamicDCAStrategy(IStrategy)` with non-repainting `+1M` shift, `custom_stake_amount`, and `adjust_trade_position` |
| `verify_parity.py` | Automated release gate verifying `MODEL_VERSION`, 0 network imports, 32-origin parity, standalone `2026-11`/`2026-12` forecasts, and QC/Freqtrade smoke tests |
| `LICENSE` | MIT License (`GigaBTC Quantitative Research`) |

---

## Verified Numerical Parity (`verify_parity.py`)

Run the automated release gate locally or in CI:
```bash
python3 indicators/quantconnect/verify_parity.py
```

| Check | Scope | Max Error vs. Python `model/` v1.02 |
| --- | --- | --- |
| **Component A** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Component B** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Ensemble E (`q50`)** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Causal `realtime_band` `[q10, q90]`** | 1,670 causal origin/horizon checks | **`0.000e+00` log** |
| **Forward `pooled_corridor` (1–24M)** | 24 forward months at `last_complete` | **`0.000e+00` log** |
| **Standalone `g4 = 0.244945`** | `2026-11` & `2026-12` (1–24M) | **0.0000000000 %** |
| **90 Bridge Closes (`2010-07..2017-12`)** | Exact match vs. `btc_monthly_panel.csv` | **`0.000e+00` rel** |
| **QC & Freqtrade Wrapper Smoke Tests** | Non-repainting + zero lookahead verified | **PASS** |

Reference standalone Ensemble E forecasts (`g4 = 0.244945`):
- **`2026-11`:** `+1M = $64,617.63` | `+12M = $99,796.14` | `+24M = $180,559.09`
- **`2026-12`:** `+1M = $51,892.41` | `+12M = $82,612.22` | `+24M = $165,209.38`

---

## QuantConnect (LEAN) Setup Guide

### QuantConnect Cloud
1. Create a new Python project in **QuantConnect Cloud**.
2. Add `gigabtc_core.py` as a project file.
3. Paste `quantconnect_indicator.py` into `main.py` (or import `GigaBTCIndicator` into your own `QCAlgorithm`).
4. Run a backtest on `BTCUSD` (`Market.Coinbase` or `Market.Binance`, `Resolution.Daily`) — the custom **GigaBTC Corridor** chart renders Price, `FairValue_q50`, `Band_q10`, and `Band_q90` automatically.

### LEAN CLI (Local)
```bash
lean project-create --language python GigaBTC_v102
cp indicators/quantconnect/gigabtc_core.py GigaBTC_v102/
cp indicators/quantconnect/quantconnect_indicator.py GigaBTC_v102/main.py
lean backtest GigaBTC_v102
```

### Publishing to the QuantConnect Strategy Library / Research Forum
1. Run a clean multi-year backtest (`2019-01-01` to present) in QuantConnect Cloud.
2. Click **Share -> Community Forum** (or **Research -> Publish**) and attach the completed backtest.
3. Include the non-repainting walk-forward methodology summary, parity metrics, and reference links to `https://gigabtc.app/gh` and `https://github.com/gigabtc-research/gigabtc-model`.

---

## Freqtrade Setup Guide

1. Copy both files into your Freqtrade strategies folder:
   ```bash
   cp indicators/quantconnect/gigabtc_core.py user_data/strategies/
   cp indicators/quantconnect/freqtrade_strategy.py user_data/strategies/
   ```
2. Verify that Freqtrade loads the strategy cleanly:
   ```bash
   freqtrade list-strategies --strategy-path user_data/strategies
   ```
3. Run a daily-timeframe backtest on `BTC/USDT` (or `BTC/USD`):
   ```bash
   freqtrade backtesting --strategy GigaBTCDynamicDCAStrategy --timeframe 1d --pairs BTC/USDT
   ```

### 5-Tier Dynamic DCA Valuation Zones

| Zone | Condition | Default DCA Multiplier |
| --- | --- | --- |
| `Deep Value` | `close < q10` | `2.00x` |
| `Accumulate` | `q10 <= close < q25` | `1.50x` |
| `Fair Value` | `q25 <= close <= q75` | `1.00x` |
| `Elevated` | `q75 < close <= q90` | `0.50x` |
| `Overheated` | `close > q90` | `0.00x` (take-profit / trim signal) |

---

## Release Sync & Update Workflow

All GigaBTC indicators are **strictly release-synced** with `model/__init__.py` (`__version__`):
1. Whenever a new model release (e.g., `v1.03`) lands in `model/`, `verify_parity.py` automatically fails CI until `MODEL_VERSION` and the mathematical core in `indicators/quantconnect/` are updated to match.
2. Update `gigabtc_core.py` (and `quantconnect_indicator.py` / `freqtrade_strategy.py` if parameters change), then run `python3 indicators/quantconnect/verify_parity.py`.
3. Publish the updated version on QuantConnect and Freqtrade once CI passes.

---

## Disclaimer

This software is provided for educational, quantitative research, and informational purposes only. Nothing in this repository constitutes financial, investment, or trading advice. Past walk-forward performance does not guarantee future results.
