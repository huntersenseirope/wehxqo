# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Component B — Median (L1) Power-Law Regression + Damped Epoch-Phase Oscillator.

Fits a strictly causal L1 median regression of log price on log network age
and adds a geometrically damped 48-month halving-phase residual oscillator with
exponential decay of the initial residual offset (tau = 24 months).
"""

from __future__ import annotations

from typing import Tuple

import numpy as np

from .data import PanelData


def fit_l1_line(x: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    """Exact univariate L1 (median) linear regression: min_{a,b} sum |y_i - (a + b*x_i)|.

    Uses convex golden-section search over slope b with exact closed-form
    intercept a(b) = median(y - b*x). Matches linear-programming quantile
    regression (quantile=0.5, alpha=0) to < 1e-11 precision with zero external
    solver dependencies.
    """
    def _loss(b: float) -> Tuple[float, float]:
        r = y - b * x
        a = float(np.median(r))
        return float(np.sum(np.abs(r - a))), a

    b_ols = float(np.polyfit(x, y, 1)[0])
    lo, hi = b_ols - 5.0, b_ols + 5.0
    phi = (np.sqrt(5.0) - 1.0) / 2.0
    for _ in range(80):
        m1 = hi - phi * (hi - lo)
        m2 = lo + phi * (hi - lo)
        if _loss(m1)[0] < _loss(m2)[0]:
            hi = m2
        else:
            lo = m1
    b_opt = 0.5 * (lo + hi)
    _, a_opt = _loss(b_opt)
    return a_opt, b_opt


def _damped_phase_oscillator(
    panel: PanelData, c: int, horizon: int, resid: np.ndarray, tau: float = 24.0
) -> np.ndarray:
    epochs = np.array([panel.epoch_phase(t) for t in range(c + 1)])
    cur_epoch = panel.epoch_phase(c)[0]

    profiles = {}
    amplitudes = {}
    for e in sorted(set(epochs[:, 0])):
        mask = epochs[:, 0] == e
        phases = epochs[mask, 1]
        if int(mask.sum()) >= 24 and e != cur_epoch:
            v = resid[mask]
            profiles[e] = (phases, (v - v.mean()) / max(float(v.std()), 1e-6))
            amplitudes[e] = float(v.std())

    recent_epochs = sorted(profiles)[-2:]
    shape = np.zeros(48, dtype=float)
    for e in recent_epochs:
        ph, v = profiles[e]
        shape += np.interp(np.arange(48), ph, v) / len(recent_epochs)
    shape = np.convolve(np.r_[shape[-2:], shape, shape[:2]], np.ones(5) / 5.0, "valid")

    a_seq = [amplitudes[e] for e in sorted(amplitudes)]
    if len(a_seq) > 1:
        dmp = min(
            float(np.exp(np.mean(np.log(np.array(a_seq[1:]) / np.array(a_seq[:-1]))))),
            1.0,
        )
    else:
        dmp = 1.0
    last_e = sorted(amplitudes)[-1]

    def _dev(t: int) -> float:
        e, f = panel.epoch_phase(t)
        return a_seq[-1] * (dmp ** max(0, e - last_e)) * shape[min(f, 47)]

    offset = float(resid[c]) - _dev(c)
    return np.array(
        [_dev(c + h) + offset * np.exp(-h / tau) for h in range(1, horizon + 1)],
        dtype=float,
    )


def project_component_b(panel: PanelData, c: int, horizon: int) -> np.ndarray:
    """Project Component B log-price path for h = 1..horizon from origin c."""
    x = panel.log_days[: c + 1]
    y = panel.log_prices[: c + 1]
    a, b = fit_l1_line(x, y)
    trend = np.array(
        [a + b * panel.log_days_at(c, h) for h in range(1, horizon + 1)],
        dtype=float,
    )
    resid = y - (a + b * x)
    return trend + _damped_phase_oscillator(panel, c, horizon, resid)
