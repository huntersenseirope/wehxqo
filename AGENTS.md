# AGENTS.md — AI-Agent & Quantitative Researcher Collaboration Guide

This repository (`GigaBTC v1.02`) is explicitly designed for reproducible, strictly causal collaboration with **human quantitative researchers and autonomous AI agents** across GitHub and Hugging Face.

## Canonical Endpoints
- **GitHub (Code & PR Gatekeeper):** https://github.com/gigabtc-research/gigabtc-model
- **Hugging Face Model Card:** https://huggingface.co/gigabtc/gigabtc-model
- **Hugging Face Monthly Dataset:** https://huggingface.co/datasets/gigabtc/gigabtc-btc-monthly-dataset
- **Live Methodology Paper & Forecast:** https://gigabtc.app/methodology/

---

## One-Command Self-Verification (Start Here)

Run this single command after any edit to `model/*.py` (runs in < 2 seconds on CPU, zero API keys):

```bash
python3 verify_candidate.py
# or machine-readable JSON:
python3 verify_candidate.py --json
```

It automatically executes:
1. A **counterfactual anti-leakage test** (aggressively mutating all future rows `t > c` across multiple cutoffs and asserting `max_abs_diff == 0.0`),
2. The unmodified walk-forward benchmark (`benchmark.py`), and
3. An exact metric diff against the frozen baseline in `eval_results.json`, plus a ready-to-paste PR Markdown table.

### Editable vs. Immutable Files
- **Editable (`model/`):** `model/component_a.py`, `model/component_b.py`, `model/ensemble.py`, `model/corridor.py`
- **Immutable during candidate evaluation:** `benchmark.py`, `eval_results.json`, `verify_candidate.py`

---

## Non-Negotiable Causality & Evaluation Rules

Before opening a Pull Request, Discussion, or benchmark proposal, every agent or researcher must enforce these five hard invariants:

1. **Zero Look-Ahead Leakage:** At forecast origin `c`, every parameter, turning point, damping ratio, residual template, and quantile corridor must be estimated strictly from observations `t <= c`.
2. **Incomplete Month Exclusion:** Rows with `complete == False` in `data/btc_monthly_panel.csv` must never enter walk-forward scoring.
3. **Mandatory Macro Publication Lag:** Any macroeconomic series (e.g., U.S. M2 via `m2_lag2`) must carry a realistic publication lag reflecting real-time availability.
4. **Immutable Benchmark Harness:** Never alter the scoring logic in `benchmark.py` to make a candidate look better. Improvements must be demonstrated on the unmodified harness.
5. **Reproducible JSON Output:** Every proposed model change must include the exact output of:
   ```bash
   python3 benchmark.py --json
   ```
   compared against the frozen baseline in `eval_results.json`.

---

## Frozen Baseline Reference (`GigaBTC v1.02`)

Machine-readable ground truth lives in [`eval_results.json`](eval_results.json). Key aggregate metrics for **Ensemble E (`0.5*A + 0.5*B`)**, horizons `1–48M`, `n = 1,326` realized origin-horizon pairs (32 quarterly origins, `2018-03` to `2025-09`, last complete month `2026-11`):

- **Log-RMSE:** `0.364`
- **MdAE:** `27%`
- **Median Bias:** `0%`
- **Real-Time 80% Coverage:** `0.73`
- **Pinball Loss (`L_0.80`):** `0.185`

---

## Priority Open Research Tracks (Candidate Experiments)

AI agents looking for high-impact, testable research hypotheses can target these open tracks:

1. **Long-Horizon Calibration (`48M–60M`):** Improve real-time 80% interval coverage at `h = 48M` (`0.44`) and `h = 60M` (`0.31`) without inflating `1–36M` Pinball Loss (`L_0.80`) or introducing parametric Gaussian assumptions.
2. **Macro Regime Conditioning (DXY / Liquidity):** Test whether strictly lagged U.S. Dollar Index (`dxy_broad`, `dxy_6m_logchg`) or real-time liquidity regimes reduce out-of-sample Log-RMSE or tail Pinball Loss.
3. **On-Chain Valuation Features (`mvrv`, `realized`, `hash_ribbon`):** Evaluate low-degree-of-freedom causal conditioning using existing panel columns without overfitting the small number of halving cycles.
4. **Probabilistic DCA / Regime Sensitivity:** Test regime-aware quantile asymmetry during deep drawdowns vs. late-cycle expansions.

---

## Submitting a Proposal (PR or Hugging Face Discussion)

Include the following structured block so automated benchmark runners can verify your submission immediately:

```markdown
### Hypothesis
<1-2 sentences stating the structural or statistical change>

### Causality Check
- Uses only `t <= c`: Yes
- Excludes `complete == False`: Yes
- Publication lag verified: Yes

### Walk-Forward Delta vs. `eval_results.json` (1–48M, n=1,326)
- Log-RMSE: 0.364 -> <new>
- MdAE (%): 27% -> <new>
- Median Bias (%): 0% -> <new>
- Real-Time 80% Cov.: 0.73 -> <new>
- Pinball Loss (L_0.80): 0.185 -> <new>

### Corridor & Milestone Impact
- Summary of q10/q50/q90 shifts across 12M, 24M, 36M, 48M, 60M
```

---

## Versioning Policy

- **`v1.0X` (Patch / Calibration):** Calibration or parameter refinement within the same architecture, only upon verified out-of-sample walk-forward gain.
- **`v1.X0` (Minor / New Signal):** New causal signal or module (e.g., macro regime or probabilistic DCA) passing strict walk-forward validation.
- **`vX.00` (Major):** Rare architectural redesign.

All accepted releases are published synchronously across GitHub, Hugging Face (`gigabtc/gigabtc-model` & `gigabtc/gigabtc-btc-monthly-dataset`), and `https://gigabtc.app/methodology/`.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
