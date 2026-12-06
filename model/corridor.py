# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Non-Parametric [q10, q90] Corridor Calibration and Causal Walk-Forward Evaluator."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .component_a import project_component_a
from .component_b import project_component_b
from .data import PanelData
from .ensemble import mid_cycle_swing_overlay

ErrorMap = Dict[int, List[Tuple[int, float]]]


def pinball_loss_80(x: float, lo: float, hi: float) -> float:
    """Strictly proper sum of pinball losses at quantiles alpha=0.10 and 1-alpha=0.90."""
    return float(
        max(0.1 * (x - lo), -0.9 * (x - lo)) + max(0.9 * (x - hi), -0.1 * (x - hi))
    )


def realtime_band(
    err_map: ErrorMap, origin: int, horizon: int, n_min: int = 8
) -> Optional[Tuple[float, float]]:
    """Construct causal [q10, q90] log-error bounds strictly from errors realized <= origin."""
    w = max(2, horizon // 6)
    e = [
        val
        for hh in range(horizon - w, horizon + w + 1)
        for c_, val in err_map.get(hh, [])
        if c_ + hh <= origin
    ]
    if len(e) >= n_min:
        return float(np.quantile(e, 0.1)), float(np.quantile(e, 0.9))

    for hh in range(horizon - 1, 0, -1):
        e = [
            val
            for g in range(max(1, hh - 2), hh + 3)
            for c_, val in err_map.get(g, [])
            if c_ + g <= origin
        ]
        if len(e) >= n_min:
            scale = float(np.sqrt(horizon / hh))
            return float(np.quantile(e, 0.1)) * scale, float(np.quantile(e, 0.9)) * scale
    return None


def pooled_corridor(
    err_map: ErrorMap, max_horizon: int = 240, h_supported: int = 72, n_min: int = 8
) -> Tuple[np.ndarray, np.ndarray, int]:
    """Build monotone [q10, q90] log-error corridor with capped sqrt widening beyond h_supported."""
    hs = np.arange(1, max_horizon + 1)
    lo = np.full(max_horizon, np.nan, dtype=float)
    hi = np.full(max_horizon, np.nan, dtype=float)

    for k, h in enumerate(hs):
        e = np.array(
            [val for hh in range(int(h) - 2, int(h) + 3) for _, val in err_map.get(hh, [])],
            dtype=float,
        )
        if len(e) >= n_min and int(h) <= h_supported:
            lo[k] = float(np.quantile(e, 0.1))
            hi[k] = float(np.quantile(e, 0.9))

    ok = np.where(np.isfinite(lo))[0]
    h_max_ok = int(hs[ok[-1]])
    for k in range(max_horizon):
        if not np.isfinite(lo[k]):
            factor = min(1.5, float(np.sqrt(hs[k] / h_max_ok)))
            lo[k] = lo[ok[-1]] * factor
            hi[k] = hi[ok[-1]] * factor

    return (
        np.minimum.accumulate(np.minimum(lo, 0.0)),
        np.maximum.accumulate(np.maximum(hi, 0.0)),
        h_max_ok,
    )


def score_horizon_range(err_map: ErrorMap, h0: int, h1: int) -> Dict[str, Any]:
    """Compute walk-forward accuracy and real-time interval calibration metrics."""
    pairs = [
        (c, h, x)
        for h in range(h0, h1 + 1)
        for c, x in err_map.get(h, [])
    ]
    e = np.array([x for _, _, x in pairs], dtype=float)
    cov_flags: List[bool] = []
    pinballs: List[float] = []

    for c, h, x in pairs:
        band = realtime_band(err_map, c, h)
        if band is not None:
            cov_flags.append(band[0] <= x <= band[1])
            pinballs.append(pinball_loss_80(x, band[0], band[1]))

    return {
        "n": int(len(e)),
        "rmse_log": round(float(np.sqrt(np.mean(e ** 2))), 3),
        "mdae_pct": round((float(np.exp(np.median(np.abs(e)))) - 1.0) * 100.0),
        "bias_pct": round((float(np.exp(np.median(e))) - 1.0) * 100.0),
        "cov_80": round(float(np.mean(cov_flags)), 2) if cov_flags else None,
        "pinball_80": round(float(np.mean(pinballs)), 3) if pinballs else None,
    }


def evaluate_walk_forward(
    panel: PanelData,
    start_month: str = "2018-03",
    extra_origins: Tuple[str, ...] = ("2018-12", "2022-11"),
    swing_test_amp: float = 0.8,
) -> Dict[str, Any]:
    """Run the frozen quarterly causal walk-forward benchmark protocol."""
    c_start = panel.month_index(start_month)
    ku = panel.last_complete
    cuts = sorted(
        set(
            list(range(c_start, ku - 11, 3))
            + [panel.month_index(m) for m in extra_origins if m in panel.months]
        )
    )

    variants = ("Component_A", "Component_B", "Ensemble_E", "Ensemble_E_Swings")
    errors: Dict[str, ErrorMap] = {k: {} for k in variants}

    for c in cuts:
        horizon = ku - c
        path_a, _, _ = project_component_a(panel, c, horizon)
        path_b = project_component_b(panel, c, horizon)
        path_e = 0.5 * (path_a + path_b)
        path_sw = path_e + mid_cycle_swing_overlay(panel, c, horizon, amp=swing_test_amp)

        for name, pred in zip(variants, (path_a, path_b, path_e, path_sw)):
            for h in range(1, horizon + 1):
                err = float(panel.log_prices[c + h] - pred[h - 1])
                errors[name].setdefault(h, []).append((c, err))

    buckets = {
        "1-12M": (1, 12),
        "13-24M": (13, 24),
        "25-36M": (25, 36),
        "37-48M": (37, 48),
        "1-48M": (1, 48),
    }
    aggregate = {
        v: {label: score_horizon_range(errors[v], h0, h1) for label, (h0, h1) in buckets.items()}
        for v in variants
    }
    point_horizons = {
        v: {str(h): score_horizon_range(errors[v], h, h) for h in (12, 24, 36, 48, 60)}
        for v in variants
    }
    q10_log, q90_log, h_ok = pooled_corridor(errors["Ensemble_E"])
    corridor_years = {
        str(y): {
            "q10_log": round(float(q10_log[12 * y - 1]), 3),
            "q90_log": round(float(q90_log[12 * y - 1]), 3),
        }
        for y in (1, 2, 3, 4, 5, 6, 8, 10, 15)
    }

    return {
        "origins_evaluated": len(cuts),
        "first_origin": panel.months[cuts[0]],
        "last_origin": panel.months[cuts[-1]],
        "last_complete_month": panel.months[ku],
        "aggregate": aggregate,
        "point_horizons": point_horizons,
        "corridor_supported_months": h_ok,
        "corridor_by_year": corridor_years,
    }
