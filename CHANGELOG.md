# Changelog — GigaBTC Model

All notable model versions of **GigaBTC** are documented in this file.
Model versioning (`vX.YZ`) is strictly separated from website and daily data deployments:
- **Patch (`+0.01`)**: Calibration and refinement within the same architecture.
- **Minor (`+0.10`)**: New structural signal or module with verified walk-forward gain.
- **Major (`+1.00`)**: Rare architectural change.

Every release documents:
1. Technical change & walk-forward delta (`python3 benchmark.py --json`).
2. Impact on forecast corridors (`[q10, q90]` across horizons).
3. Impact on long-horizon milestone price/time paths (Road to 1M).

Active candidate experiments for future releases are tracked on the [`experiments/v1.03-candidates`](https://github.com/gigabtc-research/gigabtc-model/tree/experiments/v1.03-candidates) branch.

---

## [v1.02] — 2026-12-19 (Frozen Open-Research Baseline)

### 1. Technical Summary & Walk-Forward Baseline
- First frozen open-source research release of **GigaBTC v1.02**, synchronized across GitHub (`gigabtc-research/gigabtc-model`), the methodology working paper (`https://gigabtc.app/methodology/`), and Hugging Face Hub (`gigabtc/gigabtc-model`).
- Architecture: Equal-weight log-space ensemble (**Ensemble E = 0.5 * Component A + 0.5 * Component B**) with non-parametric walk-forward 80% corridor (`[q10, q90]`).
- Verified strictly out-of-sample across **32 quarterly forecast origins** (`n = 1,326` realized pairs, `h = 1..48M`, last complete month `2026-11`):
  - **Ensemble E (1–48M):** Log-RMSE `0.364`, MdAE `27%`, Median Bias `0%`, Real-Time 80% Coverage `0.73`, Pinball Loss `0.185`.
  - **Component A (1–48M):** Log-RMSE `0.386`, MdAE `26%`, Median Bias `+19%`, Coverage `0.75`, Pinball Loss `0.174`.
  - **Component B (1–48M):** Log-RMSE `0.523`, MdAE `40%`, Median Bias `-15%`, Coverage `0.65`, Pinball Loss `0.274`.
  - **Ensemble E + Mid-Cycle Swings (1–48M):** Log-RMSE `0.426`, MdAE `34%`, Median Bias `-1%`, Coverage `0.77`, Pinball Loss `0.211`.

### 2. Forecast Corridor (`[q10, q90]` Log-Error Offsets)
Baseline empirical corridor offsets (monotone pooled window `[h-2, h+2]`, empirically supported to 72M, diffusive `sqrt(h/72)` capped at `1.5x` beyond 72M):
- **1Y (12M):** `q10_log = -0.415`, `q90_log = +0.678`
- **2Y (24M):** `q10_log = -0.442`, `q90_log = +0.678`
- **3Y (36M):** `q10_log = -0.468`, `q90_log = +0.678`
- **4Y (48M):** `q10_log = -0.639`, `q90_log = +0.678`
- **5Y–6Y (60M–72M):** `q10_log = -0.648`, `q90_log = +0.678`
- **8Y (96M):** `q10_log = -0.648`, `q90_log = +0.727`
- **10Y (120M):** `q10_log = -0.648`, `q90_log = +0.813`
- **15Y (180M):** `q10_log = -0.683`, `q90_log = +0.945`

### 3. Milestone Impact
- Frozen baseline reference for all subsequent releases; future versions (`v1.03+`) will report explicit diffs against this baseline.


---

📡 free trading signals — daily picks → [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
