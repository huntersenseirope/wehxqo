> 🚀 **free trading signals — daily picks** — [start here](https://194-242-56-10.sslip.io/m/gh)

# GigaBTC v1.02 — Open Bitcoin Forecasting Model

**A walk-forward structural and non-parametric quantile model for long-horizon Bitcoin (BTC/USD) price forecasting**

[![Model Version](https://img.shields.io/badge/model-v1.02-f7931a)](https://gigabtc.app/methodology/)
[![Live Forecast](https://img.shields.io/badge/live%20forecast-gigabtc.app-f7931a)](https://gigabtc.app/gh)
[![Methodology Paper](https://img.shields.io/badge/paper%20%26%20PDF-gigabtc.app%2Fmethodology-black)](https://gigabtc.app/methodology/)
[![Hugging Face Model](https://img.shields.io/badge/Hugging%20Face-gigabtc%2Fgigabtc--model-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/gigabtc/gigabtc-model)
[![Hugging Face Dataset](https://img.shields.io/badge/HF%20Dataset-btc--monthly--panel-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset)
[![Hugging Face Space](https://img.shields.io/badge/HF%20Space-Interactive%20Demo-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/spaces/gigabtc/gigabtc-forecast)
[![GitHub Issues](https://img.shields.io/badge/GitHub-Issues%20%26%20PRs-24292f?logo=github)](https://github.com/gigabtc-research/gigabtc-model/issues)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> **Official Ecosystem Links**
> - **Live Interactive Forecast Chart:** [https://gigabtc.app/gh](https://gigabtc.app/gh)
> - **Methodology Paper & Print PDF:** [https://gigabtc.app/methodology/](https://gigabtc.app/methodology/)
> - **Hugging Face Model Card & Community:** [https://huggingface.co/gigabtc/gigabtc-model](https://huggingface.co/gigabtc/gigabtc-model)
> - **Hugging Face Monthly BTC Dataset:** [https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset](https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset)
> - **Interactive Hugging Face Space (Free Demo):** [https://huggingface.co/spaces/gigabtc/gigabtc-forecast](https://huggingface.co/spaces/gigabtc/gigabtc-forecast)
> - **Issues, Benchmarks & Pull Requests:** [GitHub Issues](https://github.com/gigabtc-research/gigabtc-model/issues) · [Pull Requests](https://github.com/gigabtc-research/gigabtc-model/pulls) · [HF Discussions](https://huggingface.co/gigabtc/gigabtc-model/discussions)

---

## Overview

**GigaBTC v1.02** is an open, strictly causal quantitative forecasting model for Bitcoin (`BTC/USD`) across monthly horizons from 1 month to 19 years. At any forecast origin `c`, every parameter, cycle turning point, damping ratio, residual template, and uncertainty quantile is estimated only from observations realized on or before `c`.

The central estimator (**Ensemble E**) is an equal-weight, log-space blend of two structural components, each with a low number of degrees of freedom:

- **Component A — Anchored Damped Halving Cycles (`model/component_a.py`):** This component learns confirmed halving-cycle tops and troughs on a walk-forward basis. It also learns geometric damping ratios for upward expansions and bear-market drawdowns, median timing offsets, normalized log-price leg shapes, an honest `-35%` minimum crash floor, and a long-run nominal growth floor `g4` derived from U.S. M2 monetary growth lagged strictly by 2 months.
- **Component B — Median (L1) Power-Law + Damped Phase Oscillator (`model/component_b.py`):** This component fits an exact L1 median regression of `ln(P_t)` on log network age `ln(tau_t)` since the genesis block (January 3, 2009), then augments it with a geometrically damped 48-month halving-phase residual oscillator.
- **Non-Parametric 80% Corridor (`model/corridor.py`):** Constructs `[q10, q90]` intervals directly from pooled out-of-sample walk-forward log forecast errors (window `[h-2, h+2]`, monotone across horizons, diffusive `sqrt(h/72)` widening capped at `1.5x` beyond 72 months), avoiding parametric Gaussian assumptions.

Explore the live interactive forecast at **[https://gigabtc.app/gh](https://gigabtc.app/gh)** and read the full mathematical derivation, equations, regime classification, and ablation notes in the technical working paper (web + print PDF):  
**[https://gigabtc.app/methodology/](https://gigabtc.app/methodology/)**

---

## Quickstart

```bash
python3 -m pip install -r requirements.txt
python3 benchmark.py
```

To emit machine-readable JSON output for automated evaluation or AI agent workflows:

```bash
python3 benchmark.py --json
```

For external contributors and autonomous AI agents, run the 1-command self-verification harness (causality perturbation test + walk-forward benchmark + baseline diff + PR Markdown table, `< 2s` CPU-only):

```bash
python3 verify_candidate.py
```

---

## Trading Indicators (Release-Synced)

Native, standalone ports of the v1.02 Ensemble E and `[q10, q90]` corridor for charting platforms — no external APIs, no web requests, and lockstep-versioned with `model.__version__` (each indicator carries a fixed `MODEL_VERSION` constant checked by its parity gate on every release).

| Platform | File | Highlights |
|---|---|---|
| **TradingView (Pine Script v6)** | [`indicators/pinescript/gigabtc_v102_indicator.pine`](indicators/pinescript/gigabtc_v102_indicator.pine) | Non-repainting multi-timeframe, 0 URLs (TradingView House Rules compliant), 2010–2017 history bridge, HUD & alerts |
| **GoCharting (Lipi v2)** | [`indicators/gocharting/gigabtc_v102_gocharting.lipi`](indicators/gocharting/gigabtc_v102_gocharting.lipi) | Native Lipi v2 (`//@lipi=2`) port for GoCharting Terminal V2 / Community Scripts, chart-native monthly tracking (no `request.security`), verified by its own Lipi parity gate |
| **GoCharting (Pine v5 reference)** | [`indicators/pinescript/gigabtc_v102_gocharting.pine`](indicators/pinescript/gigabtc_v102_gocharting.pine) | Pine Script v5 reference port (GoCharting runs Lipi v2; use the Lipi v2 file above) |
| **MetaTrader 5 (MQL5 CodeBase)** | [`indicators/mql5/GigaBTC_v102.mq5`](indicators/mql5/GigaBTC_v102.mq5) | 7 `iCustom()` EA-ready buffers, compiled C99 math parity verified (`0.0000000000%` max rel error), 0 external APIs/DLLs |
| **QuantConnect (LEAN / Python)** | [`indicators/quantconnect/quantconnect_indicator.py`](indicators/quantconnect/quantconnect_indicator.py) | Standalone pure Python + NumPy core (`gigabtc_core.py`), `GigaBTCIndicator` + `GigaBTCDynamicDCAAlgorithm`, 0 external APIs |
| **Freqtrade (Python `IStrategy`)** | [`indicators/quantconnect/freqtrade_strategy.py`](indicators/quantconnect/freqtrade_strategy.py) | Non-repainting `+1M` calendar shift (zero lookahead), 5-tier Dynamic DCA stake scaling & `> q90` take-profit |

Verify parity against the Python reference model (also enforced in CI via `.github/workflows/indicator-parity.yml`):

```bash
python3 indicators/pinescript/verify_parity.py
python3 indicators/mql5/verify_parity.py
python3 indicators/quantconnect/verify_parity.py
python3 indicators/gocharting/verify_parity.py
```

## Hugging Face Hub Mirror & Dataset Access

In addition to GitHub and [gigabtc.app](https://gigabtc.app/gh), **GigaBTC v1.02** is officially published on the **Hugging Face Hub** so researchers, ML pipelines, and autonomous AI agents can inspect the model card, download artifacts, and load the canonical monthly panel programmatically:

- **Model Repository (Hugging Face):** [gigabtc/gigabtc-model](https://huggingface.co/gigabtc/gigabtc-model) — Model Card, frozen `eval_results.json`, `AGENTS.md`, `llms.txt`, `verify_candidate.py`, and [Community Discussions](https://huggingface.co/gigabtc/gigabtc-model/discussions).
- **Dataset Repository (Hugging Face):** [gigabtc/gigabtc-btc-monthly-dataset](https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset) — Standalone, versioned monthly BTC/USD panel (`CSV` & `JSON`, 198 rows, 34 columns) aligned byte-for-byte with `data/btc_monthly_panel.csv`.
- **Interactive Static Space (Hugging Face):** [gigabtc/gigabtc-forecast](https://huggingface.co/spaces/gigabtc/gigabtc-forecast) — Zero-install interactive Plotly forecast explorer with a 34-origin walk-forward slider, Dynamic DCA zone calculator, and verified backtest diagnostics.

```python
import pandas as pd

# Direct programmatic load from Hugging Face Hub
url = "https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset/resolve/main/data/btc_monthly_panel.csv"
df = pd.read_csv(url, parse_dates=["period_start"])
```

**Where to collaborate across the three platforms:**
- **Website ([gigabtc.app](https://gigabtc.app/gh) & [/methodology/](https://gigabtc.app/methodology/)):** Live interactive forecast chart, full working paper, version history, and archival A4 PDF.
- **GitHub (`main` & `experiments/v1.03-candidates`):** Canonical home for source code, Issues, Pull Requests, code reviews, and testing open research ideas on the [`experiments/v1.03-candidates`](https://github.com/gigabtc-research/gigabtc-model/tree/experiments/v1.03-candidates) sandbox branch.
- **Hugging Face Hub:** Model & Dataset Cards, programmatic Hub downloads, ML ecosystem discovery, and research discussions.

---

## Contribute & Open Research

We actively welcome external developers, quantitative researchers, data scientists, and autonomous AI research agents to audit, challenge, and improve **GigaBTC**.

### High-Impact Ways to Help
- **Walk-Forward Reproduction & Independent Benchmarks:** Run `python3 benchmark.py` and `python3 verify_candidate.py`, compare GigaBTC against alternative Bitcoin forecasting baselines, and share reproducible benchmark reports via [GitHub Issues](https://github.com/gigabtc-research/gigabtc-model/issues) or [Hugging Face Discussions](https://huggingface.co/gigabtc/gigabtc-model/discussions).
- **New Macro & On-Chain Signals (`v1.10` track):** Test strictly lagged macroeconomic liquidity features (e.g. broad U.S. dollar index `DTWEXBGS`/DXY, global liquidity proxies) and public on-chain valuation/network indicators (e.g. MVRV, realized price, hash ribbons) for genuine out-of-sample gains.
- **Long-Horizon 48–60M Calibration (`v1.03` track):** Improve empirical 80% interval coverage and pinball loss at 48-month and 60-month horizons where independent cycle origins are scarce, without degrading 1–36M accuracy.
- **Code Reviews, Stress Tests & Documentation:** Audit causal alignment, test edge cases, refine `model/*.py`, or clarify equations and reproducibility notes.

### Strict Walk-Forward Acceptance Rule
`main` stays frozen on **GigaBTC v1.02** until a candidate demonstrates a **verified out-of-sample walk-forward improvement** with **zero look-ahead leakage**.

1. Inspect `model_spec.json` and run `python3 benchmark.py` to reproduce the frozen `v1.02` baseline.
2. Branch off [`experiments/v1.03-candidates`](https://github.com/gigabtc-research/gigabtc-model/tree/experiments/v1.03-candidates) and implement your candidate strictly causally (all parameters at origin `c` estimated only from `t <= c`).
3. Run `python3 verify_candidate.py` (anti-leakage counterfactual perturbation test + walk-forward benchmark + baseline diff).
4. Open a [Pull Request](https://github.com/gigabtc-research/gigabtc-model/pulls) including the generated verification table and `python3 benchmark.py --json` diff.

Read **[AGENTS.md](AGENTS.md)** (AI-agent protocol), **[llms.txt](llms.txt)** (machine index), **[EXPERIMENTS.md](EXPERIMENTS.md)** (open hypotheses), and **[CONTRIBUTING.md](CONTRIBUTING.md)** (gatekeeper protocol & acceptance thresholds).

---

## Frozen Walk-Forward Benchmark Baseline (v1.02)

Evaluated strictly out-of-sample across **32 quarterly forecast origins** from March 2018 through September 2025 (plus major trough origins December 2018 and November 2022), yielding **`n = 1,326` realized origin-horizon pairs** across horizons `h = 1..48` months (last complete month: `2026-11`):

| Model Variant | Horizon | Pairs (`n`) | Log-RMSE | MdAE (%) | Median Bias (%) | Real-Time 80% Cov. | Pinball Loss (`L_0.80`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Ensemble E (`0.5*A + 0.5*B`)** | **1–48M** | **1,326** | **0.364** | **27%** | **0%** | **0.73** | **0.185** |
| Component A (Damped Cycles) | 1–48M | 1,326 | 0.386 | 26% | +19% | 0.75 | 0.174 |
| Component B (L1 Power-Law + Osc) | 1–48M | 1,326 | 0.523 | 40% | −15% | 0.65 | 0.274 |
| Ensemble E + Mid-Cycle Swings | 1–48M | 1,326 | 0.426 | 34% | −1% | 0.77 | 0.211 |

### Point-Horizon Diagnostics — Ensemble E (Smooth)

| Exact Horizon | Origins (`n`) | Log-RMSE | MdAE (%) | Median Bias (%) | Real-Time 80% Cov. | Pinball Loss (`L_0.80`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 months | 32 | 0.381 | 38% | −7% | 0.77 | 0.137 |
| 24 months | 28 | 0.391 | 32% | −4% | 0.73 | 0.204 |
| 36 months | 24 | 0.439 | 36% | −12% | 0.73 | 0.259 |
| 48 months | 20 | 0.490 | 37% | −12% | 0.44 | 0.331 |
| 60 months | 15 | 0.370 | 30% | −7% | 0.31 | 0.474 |

Running `python3 benchmark.py` reproduces every figure above identically.

---

## Repository Structure

```text
.
├── AGENTS.md                  # AI-agent collaboration protocol & causality invariants
├── llms.txt                   # Compact machine-readable repository index for LLMs/agents
├── EXPERIMENTS.md             # Open v1.03 / v1.10 research hypotheses & sandbox guide
├── verify_candidate.py        # 1-command anti-leakage + benchmark + PR table verifier
├── eval_results.json          # Frozen v1.02 walk-forward baseline ground truth
├── benchmark.py               # Standalone reproducible walk-forward CLI
├── model_spec.json            # Machine-readable specification for AI agents
├── data/
│   └── btc_monthly_panel.csv  # Public monthly panel (2010-07 to 2026-12, N=198)
├── model/
│   ├── __init__.py
│   ├── data.py                # Panel loader & deterministic halving schedule
│   ├── component_a.py         # Anchored damped halving cycles + M2 floor
│   ├── component_b.py         # Exact L1 power-law + damped phase oscillator
│   ├── ensemble.py            # Equal-weight log ensemble & swing stress test
│   └── corridor.py            # Non-parametric [q10, q90] corridor & evaluator
├── CONTRIBUTING.md            # Causal walk-forward PR gatekeeper protocol
├── CHANGELOG.md               # Release history & walk-forward diff log
├── SECURITY.md                # Security & responsible disclosure policy
├── requirements.txt           # Minimal dependencies (numpy, pandas)
└── LICENSE                    # MIT License
```

---

## Data Provenance

All 198 monthly observations in `data/btc_monthly_panel.csv` (July 2010 – December 2026) are constructed exclusively from public primary data sources aligned to calendar month-end stamps:

- **Spot Market OHLCV:** Historical BTC/USD monthly spot closes and OHLCV (Bitstamp / Binance).
- **Protocol Issuance Calendar:** Deterministic Bitcoin block-subsidy halving schedule (`2012-11`, `2016-07`, `2020-05`, `2024-04`, and 48-month schedule thereafter) and elapsed calendar days since genesis (`2009-01-03`).
- **On-Chain Valuation & Network:** Public Bitcoin ledger metrics (block height, circulating supply, network hash rate, realized capitalization, MVRV) via Coin Metrics Community Data.
- **Macroeconomic Liquidity:** Federal Reserve Economic Data (FRED, St. Louis Fed) — official series `M2SL` (U.S. M2 money stock, enforced with a mandatory **2-month publication lag**) and `DTWEXBGS` (broad trade-weighted U.S. dollar index).
- **Market Sentiment:** Public Crypto Fear & Greed Index (Alternative.me), included as an auxiliary monthly diagnostic variable.

---

## Research Disclosure

This repository documents a statistical forecasting model for informational and quantitative research purposes only. Historical walk-forward performance does not guarantee future results, and no output of GigaBTC v1.02 constitutes investment, financial, legal, or tax advice.

**Citation:**  
GigaBTC Quantitative Research (2026). *A Walk-Forward Structural and Non-Parametric Quantile Model for Long-Horizon Bitcoin Price Forecasting.* Technical Working Paper, Model v1.02, December 2026. `https://gigabtc.app/methodology/`

## License

- **Model code & benchmark harness** (`model/`, `benchmark.py`): [MIT License](LICENSE) — open source; anyone (human or AI agent) may fork, audit, extend, and submit pull requests.
- **Paper, documentation & figures** ([https://gigabtc.app/methodology/](https://gigabtc.app/methodology/), PDF): [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) — attribution to GigaBTC required.
- **Third-party primary data** (FRED, Coin Metrics, exchange spot feeds, Alternative.me): governed by the respective upstream provider terms.

Contributions follow **inbound = outbound**: accepted PRs are merged under the same licenses (MIT for code, CC BY 4.0 for methodology prose).


---

### 📡 Follow

free trading signals — daily picks → https://194-242-56-10.sslip.io/m/gh
