"""Component A — Anchored Damped Halving-Cycle Estimator.

All cycle tops, bear-market troughs, damping ratios, timing offsets, and
normalized leg templates are estimated strictly walk-forward from observations
realized on or before forecast origin c.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .data import PanelData

FLOOR_DD = float(np.log(1.0 / 0.65))  # Honest drawdown floor (-35% minimum crash)
BOTTOM_REBOUND_RATIO = 1.50           # >= +50% rebound confirms a cycle trough
TOP_DRAWDOWN_RATIO = 0.70             # <= 70% of peak (>= 2M later) confirms a top


def _confirmed_tops(panel: PanelData, c: int) -> List[Dict[str, Any]]:
    P = panel.prices
    HAL = panel.halving_indices
    out: List[Dict[str, Any]] = []
    for j, h in enumerate(HAL[:4]):
        a, b = h + 6, min(h + 24, c)
        if b <= a:
            break
        t = a + int(np.argmax(P[a : b + 1]))
        cf = next(
            (
                k
                for k in range(t + 2, c + 1)
                if P[k] <= TOP_DRAWDOWN_RATIO * P[t] and P[t : k + 1].max() <= P[t]
            ),
            None,
        )
        if cf is None or t != a + int(np.argmax(P[a : min(h + 24, cf) + 1])):
            break
        out.append({"j": j, "top": t, "conf": cf})
    return out


def _cycle_bottom(
    panel: PanelData, top_idx: int, next_halving: Optional[int], c: int
) -> Tuple[int, bool]:
    P = panel.prices
    end = min(c, next_halving) if next_halving else c
    s = top_idx + 1 + int(np.argmin(P[top_idx + 1 : end + 1]))
    confirmed = bool(P[s : c + 1].max() >= BOTTOM_REBOUND_RATIO * P[s]) or (
        c >= next_halving if next_halving else False
    )
    return s, confirmed


def _interp_template(shape: np.ndarray, tau: float) -> float:
    return float(np.interp(np.clip(tau, 0.0, 1.0), np.linspace(0.0, 1.0, len(shape)), shape))


def learn_cycles(panel: PanelData, c: int) -> Dict[str, Any]:
    """Learn cycle amplitudes, geometric damping, timing offsets, and leg shapes <= c."""
    P = panel.prices
    HAL = panel.halving_indices
    tops = _confirmed_tops(panel, c)
    state: Dict[str, Any] = {"tops": tops, "c": c}

    # Pre-2013 cycle 0 (2011 peak-to-trough) used for crash depth damping only
    i_2011_01 = panel.month_index("2011-01")
    i_2011_09 = panel.month_index("2011-09")
    t11 = i_2011_01 + int(np.argmax(P[i_2011_01 : i_2011_09 + 1]))
    b11 = t11 + 1 + int(np.argmin(P[t11 + 1 : HAL[0] + 1]))

    prev_b = b11
    up_legs: List[float] = []
    dn_legs: List[Tuple[int, int, float]] = [(t11, b11, float(np.log(P[t11] / P[b11])))]

    for x in tops:
        x["U"] = float(np.log(P[x["top"]] / P[prev_b]))
        up_legs.append(x["U"])
        s, ok = _cycle_bottom(panel, x["top"], HAL[x["j"] + 1], c)
        x["bot"] = s
        x["bot_ok"] = ok
        x["Dd_obs"] = float(np.log(P[x["top"]] / P[s]))
        if ok:
            dn_legs.append((x["top"], s, x["Dd_obs"]))
        prev_b = s

    # Provisional top if expected top window has elapsed without formal confirmation
    jn = len(tops)
    if jn < 4 and tops and tops[-1]["bot_ok"] and c >= HAL[jn] + 14:
        a_, b_ = HAL[jn] + 6, min(HAL[jn] + 24, c)
        t = a_ + int(np.argmax(P[a_ : b_ + 1]))
        if P[t] > P[tops[-1]["bot"]]:
            prov = {
                "j": jn,
                "top": t,
                "conf": None,
                "prov": True,
                "U": float(np.log(P[t] / P[tops[-1]["bot"]])),
            }
            s_ = t + 1 + int(np.argmin(P[t + 1 : c + 1])) if t + 1 <= c else c
            prov.update(bot=s_, bot_ok=False, Dd_obs=float(np.log(P[t] / P[s_])))
            state["prov"] = prov

    u_ratios = [up_legs[i + 1] / up_legs[i] for i in range(len(up_legs) - 1)]
    d_ratios = [dn_legs[i + 1][2] / dn_legs[i][2] for i in range(len(dn_legs) - 1)]

    state["U"] = up_legs
    state["Dd"] = [d[2] for d in dn_legs]
    state["d_up"] = float(np.exp(np.mean(np.log(u_ratios)))) if u_ratios else 1.0
    state["d_dn"] = float(np.exp(np.mean(np.log(d_ratios)))) if d_ratios else 1.0
    state["off_top"] = float(np.median([x["top"] - HAL[x["j"]] for x in tops]))
    state["off_bot"] = float(
        np.median([x["bot"] - HAL[x["j"]] for x in tops if x["bot_ok"]] or [29])
    )

    grid_n = 25

    def _leg_shape(a: int, b: int, is_up: bool) -> np.ndarray:
        vals = []
        for k in range(grid_n + 1):
            f = a + (b - a) * k / grid_n
            lo = int(np.floor(f))
            hi = min(lo + 1, len(P) - 1)
            v = np.log(P[lo]) * (1.0 - (f - lo)) + np.log(P[hi]) * (f - lo)
            vals.append(v)
        arr = np.array(vals, dtype=float)
        if is_up:
            return (arr - arr[0]) / (arr[-1] - arr[0])
        return (arr[0] - arr) / (arr[0] - arr[-1])

    ups, dns = [], []
    pb = b11
    for x in tops:
        ups.append(_leg_shape(pb, x["top"], True))
        if x["bot_ok"]:
            dns.append(_leg_shape(x["top"], x["bot"], False))
        pb = x["bot"]

    su = np.mean(ups, axis=0)
    sd = np.mean(dns, axis=0) if dns else np.linspace(0.0, 1.0, grid_n + 1)

    def _smooth(s: np.ndarray) -> np.ndarray:
        return np.r_[0.0, np.convolve(s, [0.25, 0.5, 0.25], "same")[1:-1], 1.0]

    state["s_up"] = _smooth(su)
    state["s_dn"] = _smooth(sd)
    return state


def project_component_a(
    panel: PanelData,
    c: int,
    horizon: int,
    state: Optional[Dict[str, Any]] = None,
    g4: Optional[float] = None,
) -> Tuple[np.ndarray, Dict[str, Any], List[Tuple[int, float, str, int]]]:
    """Project Component A log-price path for h = 1..horizon from origin c."""
    P = panel.prices
    lp = panel.log_prices
    HAL = panel.halving_indices

    g4_val = panel.m2_cycle_floor(c) if g4 is None else g4
    L = state if state is not None else learn_cycles(panel, c)
    tops = L["tops"]
    x = L.get("prov") or tops[-1]
    j = x["j"]
    d_up, d_dn = L["d_up"], L["d_dn"]
    lt = float(np.log(P[x["top"]]))

    ot = int(round(L["off_top"]))
    ob = int(round(L["off_bot"]))
    lc = float(lp[c])
    tb = HAL[j] + ob
    anchors: List[Tuple[int, float, str, int]] = []

    if not x["bot_ok"]:
        d_dn_pred = (
            max(x["Dd_obs"], min(max(FLOOR_DD, L["Dd"][-1] * d_dn), x["U"]))
            if tb > c
            else x["Dd_obs"]
        )
        tb = max(tb, c)
        lb = lt - d_dn_pred if tb > c else lt - x["Dd_obs"]
        if tb == c:
            lb = min(lc, lt - x["Dd_obs"])
        anchors.append((tb, lb, "dn", x["top"]))
        d_prev = lt - lb
        u_prev = x["U"]
        last_b_idx, last_b_lv = tb, lb
    else:
        d_prev = x["Dd_obs"]
        u_prev = x["U"]
        last_b_idx = x["bot"]
        last_b_lv = float(np.log(P[x["bot"]]))

    jj = j + 1
    prev_top_lv = float(np.log(P[x["top"]]))
    while True:
        u_j = u_prev * d_up
        tt = HAL[jj] + ot
        ltop = max(last_b_lv + u_j, prev_top_lv + g4_val, last_b_lv + g4_val + FLOOR_DD)
        if tt <= c:
            break
        if tt <= (anchors[-1][0] if anchors else c):
            tt = (anchors[-1][0] if anchors else c) + 12
        anchors.append((tt, ltop, "up", last_b_idx))

        d_j = min(max(FLOOR_DD, d_prev * d_dn), ltop - (last_b_lv + g4_val))
        tb2 = max(HAL[jj] + ob, tt + 6)
        lb2 = ltop - d_j
        prev_top_lv = ltop
        anchors.append((tb2, lb2, "dn", tt))
        last_b_idx, last_b_lv = tb2, lb2
        d_prev, u_prev = d_j, u_j
        jj += 1
        if tb2 > c + horizon + 24:
            break

    out = np.full(horizon + 1, np.nan, dtype=float)
    out[0] = lc
    prev_i, prev_v = c, lc

    for n, (ai, av, kind, st) in enumerate(anchors):
        sh = L["s_up"] if kind == "up" else L["s_dn"]
        if n == 0:
            tau_c = (c - st) / max(1, ai - st)
            s_c = _interp_template(sh, tau_c)
        else:
            tau_c = 0.0
            s_c = 0.0
        for t in range(prev_i + 1, ai + 1):
            if t - c > horizon:
                break
            tau = tau_c + (1.0 - tau_c) * (t - prev_i) / max(1, ai - prev_i)
            frac = (_interp_template(sh, tau) - s_c) / max(1e-9, 1.0 - s_c)
            out[t - c] = prev_v + (av - prev_v) * frac
        prev_i, prev_v = ai, av
        if ai - c >= horizon:
            break

    return out[1:], L, anchors
