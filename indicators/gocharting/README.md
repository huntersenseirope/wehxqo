# GigaBTC Bitcoin Quantile Forecast Indicator — GoCharting (Lipi v2, `v1.02`)

Native, 100% open-source **Lipi v2** (`//@lipi=2`) implementation of the **GigaBTC v1.02** walk-forward Bitcoin forecasting model for **GoCharting Terminal V2**.

- **Live Forecasts & Dynamic DCA:** [https://gigabtc.app/gh](https://gigabtc.app/gh)
- **Open-Source Python Reference & Benchmark:** [https://github.com/gigabtc-research/gigabtc-model](https://github.com/gigabtc-research/gigabtc-model)
- **Author:** GigaBTC Quantitative Research
- **License:** MIT

> **Why a separate Lipi port?** GoCharting Community Scripts run **Lipi v2**, not Pine Script. Lipi v2 differs from Pine Script v5 in syntax and semantics (curly-brace blocks, `static` instead of `var`, `array.length` instead of `array.size`, `color.new` opacity `0..1`, no `request.security` / other-symbol access, loops and `and`/`or` behave differently). The file `indicators/pinescript/gigabtc_v102_gocharting.pine` is Pine Script v5 and is kept only as the Pine reference.

---

## Package Contents

| File | Purpose |
| :--- | :--- |
| `gigabtc_v102_gocharting.lipi` | Native **Lipi v2** indicator (`//@lipi=2`): Component A, Component B, Ensemble `E = 0.5 * A + 0.5 * B`, causal realtime band `[q10, q25, q75, q90]`, 1–24M forward fan, 2010–2017 history bridge, HUD panel. |
| `verify_parity.py` | Release gate: static Lipi v2 syntax & hygiene checks plus numerical parity of the executed Lipi v2 source against the Python `gigabtc-model` reference. Auto-discovered by `.github/workflows/indicator-parity.yml`. |
| `_lipi_interp.py` | Small Lipi v2 subset interpreter used by `verify_parity.py` to execute the `.lipi` source (chart simulation + direct calls of the math-core functions). |
| `LICENSE` | MIT License (`GigaBTC Quantitative Research`). |

---

## Quick Start (GoCharting Terminal V2 Lipi Editor)

1. Open a **BTC/USD** chart on GoCharting Terminal V2. Recommended timeframe: **1M** with **Log Scale** enabled (**1W** and **1D** are supported as well).
2. Open the **Lipi Editor** (Indicators / Lipi Scripts).
3. Create a new script, delete the template, and paste the entire contents of `gigabtc_v102_gocharting.lipi` (the first line must be `//@lipi=2`).
4. Click **Save**, then **Add to chart**.
5. Optional settings: **Walk-Forward Evaluation Horizon (1–24M)**, **Forward Forecast Fan (1–24M)**, Component A / B overlays, quantile bands, HUD position.

---

## Methodology & Non-Repainting Architecture

1. **Component A — Anchored Damped Halving-Cycle Estimator:** confirmed cycle tops and troughs detected strictly walk-forward; geometric amplitude damping, median halving timing offsets and normalized leg templates; honest drawdown floor and 48-month nominal liquidity floor (`g4 = 0.244945`).
2. **Component B — Exact L1 (Median) Power-Law + Damped Epoch-Phase Oscillator:** golden-section L1 regression over log network age since Genesis (`2009-01-03`) plus a damped 48-month halving-phase residual oscillator.
3. **Ensemble E:** equal-weight log-space median `E = 0.5 * A + 0.5 * B`.
4. **Corridors:** strictly causal `realtime_band` quantiles `[q10, q25, q75, q90]` over realized walk-forward errors from benchmark origins `<= t - H`, and the pooled corridor for the forward fan.
5. **Chart-native monthly tracking:** because Lipi v2 has no `request.security`, completed monthly closes are tracked from the chart's own bars. When the calendar month (UTC) changes, the close of the previous bar is committed as the completed monthly close. Forecasts therefore use only completed months and do not repaint. On 1W charts, a week that crosses a month boundary is attributed to the month of its last bar, so weekly month-end closes can differ slightly from the monthly panel.
6. **2010–2017 history bridge:** early monthly closes before the chart history are seeded so the model has the full causal history.

---

## Lipi v2 Port Notes

| Pine Script v5 | Lipi v2 in this port |
| :--- | :--- |
| indentation blocks | curly-brace blocks `{ }` |
| `var` | `static` |
| `array.size` | `array.length` |
| `color.new(c, transparency 0..100)` | `color.new(c, opacity 0..1)` |
| `request.security` monthly feed | chart-native month-change tracking |
| `for i = a to b` (Lipi: `a == b` runs zero times) | guarded `while` loops with explicit step and inclusive Pine bounds |
| `and` / `or` guards before array access | nested `if` statements |
| `switch` | `if` / `else` |
| table `text_color`, `text_halign`, `text_size` | `textcolor`, `texthalign`, `size`; `"left"` / `"right"` |

---

## Parity Verification

```bash
python3 indicators/gocharting/verify_parity.py
```

The gate checks:

- **Static Lipi v2 hygiene:** starts with `//@lipi=2`; 0 `request.*`, 0 `syminfo.tickerid`, 0 `array.size`, 0 Pine `var` declarations, 0 `text.align_*`, 0 `switch`; balanced braces; `color.new` opacity within `0..1`; Pine-compatible loops; safe `and`/`or` guards; `MODEL_VERSION == model.__version__`; author attribution `GigaBTC Quantitative Research`.
- **Numerical parity:** the Lipi v2 source is executed and compared with the `gigabtc-model` v1.02 reference across all 32 walk-forward origins (Component A, Component B, Ensemble E, `realtime_band`, `pooled_corridor`) and the standalone 2026-11 / 2026-12 origins.

Reference values (standalone default `g4 = 0.244945`), origin **2026-12**:

| Horizon | A | B | E |
| :--- | :--- | :--- | :--- |
| +1M | $49,226.71 | $54,702.45 | $51,892.41 |
| +12M | $66,844.07 | $102,099.99 | $82,612.22 |
| +24M | $116,279.35 | $234,729.04 | $165,209.38 |

Note: the interpreter executes the Lipi subset used by this indicator; it does not replace compiling the script in the GoCharting Lipi Editor.

---

## Release Sync

On every new `gigabtc-model` release (e.g. `v1.03`): update `MODEL_VERSION`, title and short title in `gigabtc_v102_gocharting.lipi`, port changed constants/formulas, run `python3 indicators/gocharting/verify_parity.py` (exit code `0`), commit in the same release PR, then update the published GoCharting script in place.

---

## Disclaimer

GigaBTC is a quantitative research model, not financial advice. Forecasts are probabilistic and can deviate substantially from realized prices.
