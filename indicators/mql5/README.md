# GigaBTC v1.02 — MetaTrader 5 (MQL5) Indicator

Native, standalone **MQL5** implementation of the **GigaBTC v1.02** walk-forward structural and non-parametric quantile Bitcoin forecasting model for **MetaTrader 5** and the **MQL5 CodeBase**.

- **Zero external APIs**, **zero `WebRequest`**, **zero DLLs** — 100% native MQL5 computation directly on MT5 chart data.
- **100% Non-Repainting Multi-Timeframe:** Reads strictly completed calendar-month closes (`PERIOD_MN1`, excluding the live forming bar) and maps causal forecasts onto `MN1`, `W1`, `D1`, `H4`, `H1`, or any chart timeframe.
- **2010–2017 History Bridge (`InpBridgeHistory = true`):** Embeds the 90 pre-listing monthly BTC/USD reference closes (`2010-07` through `2017-12`) strictly prior to your broker's first completed `MN1` bar, so MT5 brokers whose BTCUSD feed starts in 2017–2020 achieve full-history v1.02 parity.
- **EA-Ready `iCustom()` Buffers:** Exposes 7 clean `INDICATOR_DATA` plot buffers for direct algorithmic consumption in MetaTrader 5 Expert Advisors.

Live dashboard & research: **[https://gigabtc.app/gh](https://gigabtc.app/gh)**  
Open-source reference repository: **[https://github.com/gigabtc-research/gigabtc-model](https://github.com/gigabtc-research/gigabtc-model)**

---

## Model Architecture Implemented Natively in MQL5

1. **Component A — Anchored Damped Halving-Cycle Estimator:**
   - Strictly causal detection of confirmed cycle tops (`<= 70%` drawdown, `>= 2M` post-peak) and cycle troughs (`>= +50%` rebound or next halving), plus provisional-top logic.
   - Geometric amplitude damping (`d_up`, `d_dn`), median halving timing offsets with banker's rounding (round-half-to-even), 25-point smoothed normalized leg templates, honest drawdown floor (`-35%`), and configurable 48M liquidity growth floor (`InpG4Floor = 0.244945`).
2. **Component B — L1 Median Power-Law + Damped Epoch-Phase Oscillator:**
   - Exact univariate L1 (median) linear regression of log-price on log-network-age since Genesis (`2009-01-03`) via 80-iteration golden-section search.
   - 48-month 5-point circularly smoothed damped halving-phase residual oscillator with exponential residual-offset decay (`tau = 24` months).
3. **Ensemble E & Non-Parametric Quantile Corridor:**
   - Equal-weight log-space median `E = 0.5 * A + 0.5 * B`.
   - Strictly causal `realtime_band` (`[q10, q25, q75, q90]`) for historical chart plots and monotone `pooled_corridor` (`[q10, q90]`) for the 1–24M forward forecast fan.

---

## Verified Numerical Parity (`verify_parity.py`)

`verify_parity.py` extracts the **exact verbatim MQL5 mathematical core** from `GigaBTC_v102.mq5`, compiles and executes it as native ISO C99 (`gcc -std=c99 -O2 -Wall -Wextra -Werror -lm`), and compares every output against the Python v1.02 reference model (`model/` + `data/btc_monthly_panel.csv`):

| Check | Scope | Max Error vs. Python v1.02 |
| --- | --- | --- |
| **Component A** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Component B** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Ensemble E (`q50`)** | 32 walk-forward origins (1,877 horizon pairs) | **0.0000000000 %** |
| **Causal `realtime_band` `[q10, q90]`** | 1,544 causal origin/horizon checks | **`2.115e-13` log** |
| **Forward `pooled_corridor` (1–24M)** | 24 forward months at `last_complete` | **`3.036e-14` log** |
| **Standalone `g4 = 0.244945`** | `2026-11` & `2026-12` (1–24M) | **0.0000000000 %** |
| **90 Bridge Closes (`2010-07..2017-12`)** | Exact match vs. `btc_monthly_panel.csv` | **`3.26e-10` rel** |

Reference standalone Ensemble E forecasts (`g4 = 0.244945`):
- **`2026-11`:** `+1M = $64,618` | `+12M = $99,796` | `+24M = $180,559`
- **`2026-12`:** `+1M = $51,892` | `+12M = $82,612` | `+24M = $165,209`

Run the verification gate locally:
```bash
python3 indicators/mql5/verify_parity.py
```

---

## MetaTrader 5 Installation Guide

1. In MetaTrader 5, open **File -> Open Data Folder**.
2. Copy `GigaBTC_v102.mq5` into `MQL5/Indicators/`.
3. Open **MetaEditor** (press `F4`), open `MQL5/Indicators/GigaBTC_v102.mq5`, and click **Compile** (`F7`) — compiles cleanly with 0 errors and 0 warnings.
4. Return to MetaTrader 5, open any **BTCUSD** chart (`MN1`, `W1`, `D1`, or `H4`), and drag **GigaBTC_v102** from the **Navigator -> Indicators** panel onto the chart.
5. Keep `InpBridgeHistory = true` (default) if your broker's BTCUSD history begins after 2010-07.

---

## Expert Advisor Integration (`iCustom()`)

All 7 indicator plot buffers are exposed in chronological order and directly readable via `iCustom()`:

| Buffer Index | Plot Name | Description |
| --- | --- | --- |
| `0` | `Ensemble_q50` | Causal Ensemble E Fair Value median (`q50`) |
| `1` | `Band_q90` | Upper non-parametric corridor bound (`q90`, Overheated) |
| `2` | `Band_q75` | Upper quartile (`q75`, Elevated) |
| `3` | `Band_q25` | Lower quartile (`q25`, Accumulate) |
| `4` | `Band_q10` | Lower non-parametric corridor bound (`q10`, Deep Value) |
| `5` | `Model_A` | Component A (populated when `InpShowComponents = true`) |
| `6` | `Model_B` | Component B (populated when `InpShowComponents = true`) |

Example MQL5 Expert Advisor snippet:
```mql5
int g_gbHandle = INVALID_HANDLE;

int OnInit()
{
   // Default parameters: 1M causal horizon, 24M fan, g4=0.244945, history bridge enabled
   g_gbHandle = iCustom(_Symbol, PERIOD_CURRENT, "GigaBTC_v102", 1, 24, 0.244945, true);
   if(g_gbHandle == INVALID_HANDLE)
      return(INIT_FAILED);
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   double fv[1], q10[1], q90[1];
   if(CopyBuffer(g_gbHandle, 0, 1, 1, fv)  != 1) return; // Buffer 0: Ensemble_q50
   if(CopyBuffer(g_gbHandle, 4, 1, 1, q10) != 1) return; // Buffer 4: Band_q10
   if(CopyBuffer(g_gbHandle, 1, 1, 1, q90) != 1) return; // Buffer 1: Band_q90

   double price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(q10[0] != EMPTY_VALUE && price < q10[0])
   {
      // Deep Value zone (< q10)
   }
}

void OnDeinit(const int reason)
{
   if(g_gbHandle != INVALID_HANDLE)
      IndicatorRelease(g_gbHandle);
}
```

---

## MQL5 CodeBase Submission Checklist & Ready-to-Paste Description

### Pre-Submission Checklist
- [ ] Compile `GigaBTC_v102.mq5` in MetaEditor 5 (0 errors, 0 warnings).
- [ ] Attach to a BTCUSD `D1` or `W1` chart and capture a clean screenshot (dark theme, HUD + forward fan visible) for the MQL5 CodeBase preview image.
- [ ] Confirm `python3 verify_parity.py` exits with code `0`.
- [ ] Upload `GigaBTC_v102.mq5` under **CodeBase -> Indicators -> MetaTrader 5** with MIT License.

### Ready-to-Paste MQL5 CodeBase Description
> **GigaBTC v1.02 — Walk-Forward Structural & Quantile Bitcoin Forecast**
>
> GigaBTC v1.02 is an open-source, strictly causal walk-forward Bitcoin valuation and quantile corridor indicator for MetaTrader 5. It combines two independent structural models in log-price space:
> - **Component A:** Anchored damped halving-cycle estimator with walk-forward top/trough confirmation, geometric amplitude damping, 25-point smoothed leg templates, and a 48-month nominal liquidity growth floor.
> - **Component B:** Exact L1 (median) power-law regression on network age since Genesis (2009-01-03) combined with a 48-month circularly smoothed damped epoch-phase oscillator.
> - **Non-Parametric Corridor:** Strictly causal out-of-sample `[q10, q25, q75, q90]` error quantiles and a 1–24M forward forecast fan.
>
> **Key Features:**
> - 100% native MQL5 — zero external APIs, zero WebRequest, zero DLLs.
> - Multi-timeframe non-repainting (reads completed `PERIOD_MN1` closes only).
> - Built-in 2010–2017 BTC/USD monthly reference bridge (`InpBridgeHistory`) for brokers with shorter crypto histories.
> - 7 `iCustom()`-ready plot buffers for Expert Advisors, toggleable HUD info panel with 5-tier Dynamic DCA Zone classification, and optional monthly zone-cross alerts.
>
> Open-source research & verification suite: https://github.com/gigabtc-research/gigabtc-model | Live model: https://gigabtc.app/gh

---

## Release Sync & Update Workflow

This indicator is **release-coupled** to `gigabtc-research/gigabtc-model`:

1. Whenever `model/__version__` is bumped (e.g., `1.02` -> `1.03`), `verify_parity.py` automatically fails CI until `GigaBTC_v102.mq5` is updated in lockstep:
   - Update `#property version` and `#define MODEL_VERSION`.
   - Port any mathematical changes in `model/` into the `GIGABTC_MATH_CORE_BEGIN .. END` block.
   - Re-run `python3 indicators/mql5/verify_parity.py` and confirm exit code `0` (`< 1e-9` parity).
2. Publish the updated `.mq5` file to the MQL5 CodeBase as a new version update on the existing listing so MetaTrader 5 users stay synchronized with the latest GigaBTC release.

---

## License & Disclaimer

Licensed under the **MIT License** — see [`LICENSE`](./LICENSE).

*Disclaimer: This indicator is provided solely for quantitative research and educational purposes. It does not constitute financial, investment, or trading advice. Past walk-forward performance does not guarantee future results.*
