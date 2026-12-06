#!/usr/bin/env python3
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""One-command self-verification harness for human researchers and AI agents.

Runs:
  1. Strict counterfactual causality / anti-leakage test:
     Perturbs all panel observations strictly after cutoff `c` (`t > c`) and
     verifies that Component A, Component B, and Ensemble E forecasts at `c`
     remain bit-for-bit identical (max abs diff == 0.0).
  2. Unmodified walk-forward benchmark (`evaluate_walk_forward`).
  3. Automatic metric diff against the frozen baseline in `eval_results.json`.
  4. Ready-to-paste Markdown summary block for GitHub PRs / HF Discussions.

Usage:
    python3 verify_candidate.py
    python3 verify_candidate.py --json
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import numpy as np

from model import __version__, evaluate_walk_forward, load_panel
from model.component_a import project_component_a
from model.component_b import project_component_b
from model.ensemble import project_ensemble


def run_causality_test(panel) -> dict:
    """Perturb all rows t > c and verify zero look-ahead leakage at multiple cutoffs."""
    test_cutoffs = [c for c in (96, 120, 144, 168) if c + 12 < len(panel.months)]
    horizon = 48
    max_diff = 0.0
    checked = []

    for c in test_cutoffs:
        base_a, _, _ = project_component_a(panel, c, horizon)
        base_b = project_component_b(panel, c, horizon)
        base_e = project_ensemble(panel, c, horizon)

        perturbed = copy.deepcopy(panel)
        # Aggressively mutate all future prices & macro values strictly after c
        perturbed.prices[c + 1 :] = perturbed.prices[c + 1 :] * 7.31 + 12345.0
        perturbed.log_prices[c + 1 :] = np.log(perturbed.prices[c + 1 :])
        if hasattr(perturbed, "m2_lag2") and perturbed.m2_lag2 is not None:
            perturbed.m2_lag2[c + 1 :] = perturbed.m2_lag2[c + 1 :] * 2.5 + 999.0
        if hasattr(perturbed, "df") and perturbed.df is not None:
            num_cols = perturbed.df.select_dtypes(include=[np.number]).columns
            perturbed.df.iloc[c + 1 :, perturbed.df.columns.get_indexer(num_cols)] = 999999.0

        pert_a, _, _ = project_component_a(perturbed, c, horizon)
        pert_b = project_component_b(perturbed, c, horizon)
        pert_e = project_ensemble(perturbed, c, horizon)

        diff = float(
            max(
                np.max(np.abs(base_a - pert_a)),
                np.max(np.abs(base_b - pert_b)),
                np.max(np.abs(base_e - pert_e)),
            )
        )
        max_diff = max(max_diff, diff)
        checked.append({"cutoff_idx": c, "date": str(panel.months[c]), "max_abs_diff": diff})

    return {
        "passed": max_diff == 0.0,
        "max_abs_diff": max_diff,
        "cutoffs_checked": checked,
    }


def compare_against_baseline(current: dict, baseline_path: Path) -> dict:
    base_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
    base = base_doc["benchmark"]["aggregate"]["Ensemble_E"]["1-48M"]
    curr = current["aggregate"]["Ensemble_E"]["1-48M"]

    deltas = {
        "rmse_log": round(curr["rmse_log"] - base["rmse_log"], 4),
        "mdae_pct": curr["mdae_pct"] - base["mdae_pct"],
        "bias_pct": curr["bias_pct"] - base["bias_pct"],
        "cov_80": round(curr["cov_80"] - base["cov_80"], 4),
        "pinball_80": round(curr["pinball_80"] - base["pinball_80"], 4),
    }

    improved = (deltas["rmse_log"] < 0 or deltas["pinball_80"] < 0) and (
        deltas["rmse_log"] <= 0.002 and deltas["pinball_80"] <= 0.002
    )
    identical = all(v == 0 for v in deltas.values())

    verdict = "BASELINE_IDENTICAL" if identical else ("IMPROVED_CANDIDATE" if improved else "MIXED_OR_REGRESSION")
    return {
        "baseline_version": base_doc.get("version", "v1.02"),
        "baseline": base,
        "candidate": curr,
        "deltas": deltas,
        "verdict": verdict,
    }


def format_pr_markdown(causality: dict, diff: dict) -> str:
    b, c, d = diff["baseline"], diff["candidate"], diff["deltas"]
    return "\n".join(
        [
            "### Automated Verification (`python3 verify_candidate.py`)",
            f"- **Causality / Anti-Leakage Check:** `{'PASS' if causality['passed'] else 'FAIL'}` (max_abs_diff = `{causality['max_abs_diff']}` across {len(causality['cutoffs_checked'])} cutoffs)",
            f"- **Verdict vs. {diff['baseline_version']}:** `{diff['verdict']}`",
            "",
            "| Metric (Ensemble E, 1-48M, n=" + str(c["n"]) + ") | Baseline | Candidate | Delta |",
            "| --- | ---: | ---: | ---: |",
            f"| Log-RMSE | {b['rmse_log']:.3f} | {c['rmse_log']:.3f} | {d['rmse_log']:+.4f} |",
            f"| MdAE (%) | {b['mdae_pct']}% | {c['mdae_pct']}% | {d['mdae_pct']:+d}% |",
            f"| Median Bias (%) | {b['bias_pct']:+d}% | {c['bias_pct']:+d}% | {d['bias_pct']:+d}% |",
            f"| Real-Time 80% Cov. | {b['cov_80']:.2f} | {c['cov_80']:.2f} | {d['cov_80']:+.4f} |",
            f"| Pinball Loss (L_0.80) | {b['pinball_80']:.3f} | {c['pinball_80']:.3f} | {d['pinball_80']:+.4f} |",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a GigaBTC candidate model for causality and walk-forward gain.")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON only.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    panel = load_panel()
    causality = run_causality_test(panel)
    results = evaluate_walk_forward(panel)
    diff = compare_against_baseline(results, repo_root / "eval_results.json")

    payload = {
        "model_version": f"v{__version__}",
        "causality": causality,
        "comparison": diff,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(format_pr_markdown(causality, diff))

    return 0 if causality["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
