# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Equal-Weight Log-Space Ensemble E and Scenario Swing Stress-Test Overlay."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .component_a import project_component_a
from .component_b import project_component_b
from .data import PanelData

SWING_DAMP = 0.85


def project_ensemble(panel: PanelData, c: int, horizon: int) -> np.ndarray:
    """Smooth production median: E = 0.5 * A + 0.5 * B in log-price space."""
    path_a, _, _ = project_component_a(panel, c, horizon)
    path_b = project_component_b(panel, c, horizon)
    return 0.5 * (path_a + path_b)


def mid_cycle_swing_overlay(
    panel: PanelData, c: int, horizon: int, amp: float = 0.8
) -> np.ndarray:
    """Data-based mid-cycle residual swing overlay (used solely for scenario stress tests).

    Walk-forward evaluation demonstrates that any nonzero amplitude degrades
    point-forecast accuracy; the calibrated corridor always remains anchored to
    the smooth ensemble median.
    """
    if amp == 0.0:
        return np.zeros(horizon, dtype=float)
    lp_c = panel.log_prices[: c + 1]
    rolling_mean = pd.Series(lp_c).rolling(13, center=True, min_periods=7).mean().values
    resid = lp_c - rolling_mean

    hs = panel.epoch_starts
    completed = [
        k for k in range(len(hs) - 1) if hs[k] >= 0 and hs[k] + 47 + 6 <= c
    ]
    if not completed:
        return np.zeros(horizon, dtype=float)

    es = completed[-1]
    profile = resid[hs[es] : hs[es] + 48]
    out = np.zeros(horizon, dtype=float)
    for h in range(1, horizon + 1):
        e, p = panel.epoch_phase(c + h)
        taper = min(1.0, abs(p - 16) / 4.0, abs(p - 30) / 4.0, h / 4.0)
        out[h - 1] = amp * (SWING_DAMP ** max(0, e - es)) * profile[p] * taper
    return out
