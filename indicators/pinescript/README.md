# GigaBTC Bitcoin Quantile Forecast Indicator (`v1.02`)

Native, 100% open-source **Pine Script v6** (TradingView) and **Pine Script v5** reference port for GoCharting (GoCharting Community Scripts run native Lipi v2; see [`indicators/gocharting/`](../gocharting/README.md)) implementation of the **GigaBTC v1.02** walk-forward Bitcoin forecasting model — with zero external APIs, zero lookahead bias, and verified numerical parity against the official Python reference implementation.

- **Live Forecasts & Dynamic DCA:** [https://gigabtc.app/gh](https://gigabtc.app/gh)
- **Open-Source Python Reference & Benchmark:** [https://github.com/gigabtc-research/gigabtc-model](https://github.com/gigabtc-research/gigabtc-model)
- **Author:** GigaBTC Quantitative Research
- **License:** MIT

---

## Package Contents

Designed to drop cleanly into `gigabtc-research/gigabtc-model/indicators/pinescript/`:

| File | Purpose |
| :--- | :--- |
| `gigabtc_v102_indicator.pine` | Production **Pine Script v6** indicator for TradingView (shaded forward fan via `linefill.new`, HUD table, alerts, `MODEL_VERSION = "v1.02"`, strictly compliant with TradingView House Rules — 0 URLs/handles). |
| `gigabtc_v102_gocharting.pine` | **Pine Script v5** reference port for GoCharting (identical v1.02 math, scalar `request.security`, `array.new_float` syntax, no `linefill.new`). It is **not** Lipi v2 code: GoCharting runs Lipi v2, so use the native port [`indicators/gocharting/gigabtc_v102_gocharting.lipi`](../gocharting/gigabtc_v102_gocharting.lipi). |
| `verify_parity.py` | Automated numerical parity verifier & release gate comparing the exact Pine bar-by-bar algorithm against the Python `gigabtc-model` reference. |
| `LICENSE` | MIT License (`GigaBTC Quantitative Research`). |

---

## Quick Start

### TradingView (Pine Script v6)
1. Open any BTC/USD chart on TradingView (recommended: `INDEX:BTCUSD`, `BITSTAMP:BTCUSD`, `COINBASE:BTCUSD`, or `BINANCE:BTCUSDT` on **1M**, **1W**, or **1D** with **Log Scale** enabled).
2. Open the **Pine Editor** tab at the bottom of the screen.
3. Copy the entire contents of `gigabtc_v102_indicator.pine` and paste it into the editor.
4. Click **Add to chart** (or **Save**).
5. Optional: Configure **Walk-Forward Evaluation Horizon (1–24M)**, **Forward Forecast Fan (1–24M)**, **Component A / B** overlays, **HUD Position**, and **Alerts** (Deep Value `< q10`, Fair Value `q50`, Overheated `> q90`) in the indicator settings.

### GoCharting (native Lipi v2)
GoCharting Community Scripts execute **Lipi v2**, which is not source-compatible with Pine Script v5. For GoCharting, use the native Lipi v2 port [`indicators/gocharting/gigabtc_v102_gocharting.lipi`](../gocharting/gigabtc_v102_gocharting.lipi) and follow [`indicators/gocharting/README.md`](../gocharting/README.md) (Lipi Editor in GoCharting Terminal V2). `gigabtc_v102_gocharting.pine` remains the Pine Script v5 reference.

---

## Methodology & Non-Repainting Architecture

The indicator faithfully executes the full **GigaBTC v1.02** monthly ensemble directly inside Pine Script arrays:

1. **Component A — Anchored Damped Halving-Cycle Estimator:**
   - Identifies confirmed cycle tops (≥ 30% drawdown ≥ 2 months after peak) and troughs (≥ 50% rebound or next halving) strictly walk-forward.
   - Estimates geometric amplitude damping (`d_up`, `d_dn`), median halving timing offsets (`off_top`, `off_bot`), and 25-point smoothed normalized up/down leg templates.
   - Enforces the honest drawdown floor (`ln(1 / 0.65)`, −35%) and 48-month nominal liquidity floor (`g4 = 0.244945`).
2. **Component B — Exact L1 (Median) Power-Law + Damped Epoch-Phase Oscillator:**
   - Solves univariate L1 median regression `min_{a,b} sum |y_i - (a + b*x_i)|` over log network age since Genesis (`2009-01-03`) via 60-iteration golden-section search with interior-point reuse (`< 3e-12` precision).
   - Adds a 48-month halving-phase residual oscillator averaged over the 2 most recent completed epochs with 5-point circular smoothing, geometric epoch damping, and exponential offset decay (`tau = 24` months).
3. **Ensemble E:**
   - Equal-weight log-space median: `E = 0.5 * A + 0.5 * B`.
4. **Non-Parametric Calibrated Corridor (`[q10, q90]` & `[q25, q75]`):**
   - Historical bands use strictly causal `realtime_band` quantiles over realized walk-forward errors from quarterly benchmark origins `<= t - H`.
   - The forward forecast fan uses the monotone `pooled_corridor` calibrated from all completed walk-forward errors.
5. **Non-Repainting Monthly Aggregation:**
   - Completed calendar-month closes are ingested via `request.security(syminfo.tickerid, "M", close[1], barmerge.gaps_off, barmerge.lookahead_off)`.
   - Works identically on `1M`, `1W`, and `1D` charts without repainting or lookahead bias.
   - Optional **Bridge Pre-Listing History (2010–2017)** seamlessly prepends historical BTC/USD monthly closes strictly *prior* to a chart's first bar so newer exchange tickers (`BINANCE:BTCUSDT`, `COINBASE:BTCUSD`) match full-history estimation.

---

## Numerical Parity Verification (`v1.02`)

Run the release-gate verifier against the official Python v1.02 model:

```bash
python3 verify_parity.py
```

Verified results on `data/btc_monthly_panel.csv` (198 monthly bars, `2010-07` to `2026-12`, 32 walk-forward origins):

| Check | Scope | Max Error vs. Python v1.02 |
| :--- | :--- | :--- |
| **Component A** (pure algorithm) | 32 origins, 1,326 horizon pairs | `0.0000000000%` |
| **Component B** (pure algorithm) | 32 origins, 1,326 horizon pairs | `0.0000000002%` |
| **Ensemble E** (pure algorithm) | 32 origins, 1,326 horizon pairs | `0.0000000001%` |
| **Causal `realtime_band`** `[q10, q90]` | 32 origins, 1–48M horizons | `7.62e-13` log |
| **Forward `pooled_corridor`** `[q10, q90]` | 1–24M forward fan | `2.27e-13` log |
| **Standalone Pine (`g4 = 0.244945`)** | `2026-11` & `2026-12` (1–24M forward) | `0.0000000000%` (A/E), `0.0000000001%` (B) |
| **Standalone Pine (`g4 = 0.244945`)** | Historical 32 origins vs. lagged M2 | `0.3161%` max Ensemble E diff |
| **TradingView House Rules** | Both `.pine` files | **0 URLs, 0 domains, 0 handles** |

### Reference Outputs (Latest Complete Month `2026-11` & Latest Bar `2026-12`)

| Origin | Horizon | Model A | Model B | Ensemble E (`q50`) | `q10` | `q90` |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `2026-11` | +1M | $62,859.31 | $66,425.14 | $64,617.63 | $50,363.46 | $91,159.15 |
| `2026-11` | +12M | $84,780.24 | $117,471.59 | $99,796.14 | $65,879.93 | $196,560.87 |
| `2026-11` | +24M | $142,208.88 | $229,251.40 | $180,559.09 | $116,047.51 | $355,633.51 |
| `2026-12` | +1M | $49,226.71 | $54,702.45 | $51,892.41 | $40,445.32 | $73,207.07 |
| `2026-12` | +12M | $66,844.07 | $102,099.99 | $82,612.22 | $54,536.05 | $162,715.01 |
| `2026-12` | +24M | $116,279.35 | $234,729.04 | $165,209.38 | $106,182.07 | $325,400.35 |

---

## Release Sync & Update Workflow

All GigaBTC trading indicators are versioned in lockstep with `gigabtc-research/gigabtc-model` under `indicators/pinescript/`. On every new `gigabtc-model` release (e.g. `v1.03`):

1. **Bump Version Constant:** Update `MODEL_VERSION = "vX.YY"`, `title`, `shorttitle`, and alert messages in both `gigabtc_v102_indicator.pine` and `gigabtc_v102_gocharting.pine` (or rename files if adopting a new major/minor filename convention).
2. **Sync Parameters & Formulas:** Port any updated constants (e.g. `i_g4Floor`, `OSC_TAU`, `HAL` schedule, or component equations) from `model/component_a.py`, `model/component_b.py`, and `model/corridor.py` into both `.pine` files and `verify_parity.py`.
3. **Run Release Gate:** Execute `python3 indicators/pinescript/verify_parity.py` from the repo root (or CI workflow). Confirm exit code `0`, `< 1e-8` pure algorithm parity, `MODEL_VERSION == model.__version__`, and **0 House Rules violations**.
4. **Tag & Publish:** Commit the updated `indicators/pinescript/` files in the same `gigabtc-model` GitHub Release PR/tag, then copy-paste the updated TradingView `.pine` script to TradingView (Update Published Script). For GoCharting, update the native Lipi v2 port in [`indicators/gocharting/`](../gocharting/README.md) and publish that.

---

## Disclaimer

This indicator is provided strictly for educational and quantitative research purposes. It is **not** financial, investment, or trading advice. Cryptocurrency markets are highly volatile; past walk-forward calibration does not guarantee future performance.
