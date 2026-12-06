#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""Reproducible Walk-Forward Benchmark CLI for GigaBTC v1.02.

Usage:
    python3 benchmark.py
    python3 benchmark.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from model import __version__, evaluate_walk_forward, load_panel


def _fmt_pct(val: int) -> str:
    return f"+{val}%" if val > 0 else f"{val}%"


def _fmt_opt(val: float | None, digits: int) -> str:
    return "n/a" if val is None else f"{val:.{digits}f}"


def print_report(results: dict) -> None:
    print(f"GigaBTC v{__version__} — Strict Causal Walk-Forward Benchmark")
    print(
        f"Origins: {results['origins_evaluated']} quarterly cutoffs "
        f"({results['first_origin']} to {results['last_origin']}) | "
        f"Last complete month: {results['last_complete_month']}"
    )
    print()

    header = (
        f"{'Model Variant':<24} {'Horizon':<8} {'n':>5} "
        f"{'Log-RMSE':>9} {'MdAE':>6} {'Bias':>6} {'80% Cov':>8} {'Pinball':>8}"
    )
    sep = "-" * len(header)

    print("1. Aggregate Comparison (Horizons 1-48 Months)")
    print(sep)
    print(header)
    print(sep)
    labels = [
        ("Ensemble_E", "Ensemble E (0.5A+0.5B)"),
        ("Component_A", "Component A (Cycles)"),
        ("Component_B", "Component B (PL+Osc)"),
        ("Ensemble_E_Swings", "Ensemble E + Swings"),
    ]
    for key, label in labels:
        m = results["aggregate"][key]["1-48M"]
        print(
            f"{label:<24} {'1-48M':<8} {m['n']:>5d} "
            f"{m['rmse_log']:>9.3f} {m['mdae_pct']:>5d}% {_fmt_pct(m['bias_pct']):>6} "
            f"{_fmt_opt(m['cov_80'], 2):>8} {_fmt_opt(m['pinball_80'], 3):>8}"
        )
    print(sep)
    print()

    print("2. Horizon-Bucket Breakdown (Ensemble E vs Component A)")
    print(sep)
    print(header)
    print(sep)
    for key, label in (("Ensemble_E", "Ensemble E (Smooth)"), ("Component_A", "Component A (Cycles)")):
        for bucket in ("1-12M", "13-24M", "25-36M", "37-48M", "1-48M"):
            m = results["aggregate"][key][bucket]
            print(
                f"{label:<24} {bucket:<8} {m['n']:>5d} "
                f"{m['rmse_log']:>9.3f} {m['mdae_pct']:>5d}% {_fmt_pct(m['bias_pct']):>6} "
                f"{_fmt_opt(m['cov_80'], 2):>8} {_fmt_opt(m['pinball_80'], 3):>8}"
            )
        print(sep)
    print()

    print("3. Point-Horizon Diagnostics — Ensemble E (Smooth)")
    p_hdr = (
        f"{'Exact Horizon':<16} {'Origins (n)':>11} {'Log-RMSE':>9} "
        f"{'MdAE':>6} {'Bias':>6} {'80% Cov':>8} {'Pinball':>8}"
    )
    p_sep = "-" * len(p_hdr)
    print(p_sep)
    print(p_hdr)
    print(p_sep)
    for h in ("12", "24", "36", "48", "60"):
        m = results["point_horizons"]["Ensemble_E"][h]
        print(
            f"{h + ' months':<16} {m['n']:>11d} {m['rmse_log']:>9.3f} "
            f"{m['mdae_pct']:>5d}% {_fmt_pct(m['bias_pct']):>6} "
            f"{_fmt_opt(m['cov_80'], 2):>8} {_fmt_opt(m['pinball_80'], 3):>8}"
        )
    print(p_sep)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the GigaBTC v1.02 causal walk-forward benchmark."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="Optional path to monthly panel CSV (defaults to data/btc_monthly_panel.csv).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full benchmark results as formatted JSON.",
    )
    args = parser.parse_args(argv)

    panel = load_panel(args.data)
    results = evaluate_walk_forward(panel)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_report(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
