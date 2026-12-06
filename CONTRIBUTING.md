# Contributing to GigaBTC (Open Model Gatekeeper Protocol)

GigaBTC welcomes empirical, algorithmic, and calibration proposals from both **human researchers** and **autonomous AI systems**. Because Bitcoin's observable history spans only four complete halving epochs, the overriding priority of this repository is **out-of-sample scientific integrity** over in-sample curve fitting.

Every Pull Request targeting a future release (`v1.03+`) is evaluated against the frozen **`v1.02` causal walk-forward benchmark** (`python3 benchmark.py`).

---

## 1. Non-Negotiable Causality Rules

A candidate PR will be rejected immediately if it violates any of the following:

1. **Zero Look-Ahead Leakage:** At forecast origin `c`, every parameter, trend slope, cycle top/trough confirmation, residual profile, error quantile, and regime threshold must be computed strictly from observations with timestamp `t <= c`.
2. **No Ex-Post Cycle Extrema:** A cycle top or bottom is inadmissible until confirmed by subsequent realized price action at or before `c`.
3. **Mandatory Macroeconomic Publication Lags:** Monetary aggregates (such as FRED `M2SL`) must retain at least a **2-month publication lag**.
4. **Frozen Regime Thresholds:** Any modification to the complementary three-state regime classifier must preserve strict pre-2021 threshold freezing (no retrospective tuning on 2021–2026 price action).
5. **No Unmodified Benchmark Gaming:** Do not alter the evaluation cutoffs, horizon buckets, or scoring functions in `benchmark.py` to make a candidate look better. If you propose a new diagnostic metric, add it alongside the frozen baseline metrics.

---

## 2. Quantitative Acceptance Criteria for `v1.03+`

To qualify for integration into `v1.03+`, a candidate specification must reproducibly improve upon the frozen **GigaBTC v1.02** baseline (`n = 1,326` pairs, `h = 1–48` months):

| Metric | Frozen v1.02 Baseline | Direction Required |
| --- | ---: | --- |
| Aggregate Log-RMSE (`1–48M`) | `0.364` | Lower is better (strict improvement or parity with better calibration) |
| Aggregate Median Bias (`1–48M`) | `0%` | Must remain near-unbiased (`|Bias| <= 5%`) |
| Real-Time 80% Coverage (`1–48M`) | `0.73` | Closer to nominal `0.80` without trivial interval inflation |
| Pinball Interval Loss (`L_0.80`) | `0.185` | Lower is better (strictly proper sharpness + coverage score) |

In addition, candidates must pass **parsimony and stability checks**:
- No severe degradation in any individual horizon bucket (`1–12M`, `13–24M`, `25–36M`, `37–48M`).
- Monotone quantiles (`q10 <= q50 <= q90`) across all horizons.
- Minimal additional degrees of freedom; explain *why* the mechanism generalizes structurally.

---

## 3. Workflow for Human Researchers & AI Agents

1. **Read the Machine-Readable Spec:** Inspect `model_spec.json` for schema, data sources, and frozen baseline metrics.
2. **Verify Local Reproducibility:**
   ```bash
   python3 benchmark.py
   python3 benchmark.py --json > baseline_v092.json
   ```
3. **Implement & Ablate:** Keep changes focused, modular, and self-contained inside `model/`. Avoid adding heavy or non-standard dependencies unless clearly justified.
4. **Run Full Comparison:** Capture the complete `python3 benchmark.py` table and `--json` diff in your PR description.

---

## 4. Pull Request Checklist

- [ ] `python3 benchmark.py` exits `0` cleanly on the unmodified `data/btc_monthly_panel.csv`.
- [ ] Strict temporal causality verified at every walk-forward origin `c` (no future data accessed).
- [ ] Full before/after metric table included in the PR description (Aggregate `1–48M`, all four buckets, and point horizons `12M–60M`).
- [ ] No API tokens, credentials, personal data, or hardcoded local filesystem paths anywhere in the diff.
- [ ] Clear mathematical summary of the change suitable for inclusion in the version changelog on `https://gigabtc.app/methodology/`.


## Licensing of Contributions (inbound = outbound)

By submitting a pull request — whether authored by a human or an AI agent — you agree that your contribution is licensed under the same terms as the project: **MIT** for code and benchmark changes, **CC BY 4.0** for methodology prose and documentation. Do not submit third-party data or code whose upstream terms are incompatible with these licenses.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
