"""GigaBTC v1.02 — Standalone Pure-Python + NumPy Structural & Quantile Engine.

Zero external APIs, zero network calls, zero pandas/scipy dependencies.
Implements the exact walk-forward GigaBTC v1.02 model:
  - Component A: Anchored Damped Halving-Cycle Estimator
  - Component B: L1 Median Power-Law Regression + Damped Epoch-Phase Oscillator
  - Ensemble E:  Equal-weight log-space median (0.5 * A + 0.5 * B)
  - Corridor:    Causal realtime_band [q10, q25, q75, q90] and monotone pooled_corridor
  - 5-Tier Dynamic DCA Valuation Zone (Deep Value .. Overheated)

Author:  GigaBTC Quantitative Research
License: MIT
"""

from __future__ import annotations

import calendar
import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# Release-synced model version (verified automatically against model.__version__)
MODEL_VERSION = "v1.02"

# Standalone 48-month US M2 nominal cycle growth floor default (matches 2026-11 panel)
DEFAULT_G4_FLOOR = 0.244945

# Structural constants (exact match to model/component_a.py and model/data.py)
GENESIS_DATE = date(2009, 1, 3)
FLOOR_DD = float(np.log(1.0 / 0.65))  # Honest drawdown floor (-35% minimum crash)
BOTTOM_REBOUND_RATIO = 1.50           # >= +50% rebound confirms a cycle trough
TOP_DRAWDOWN_RATIO = 0.70             # <= 70% of peak (>= 2M later) confirms a top

# Deterministic Bitcoin halving schedule (index 0 = 2010-07)
# 2012-11 (28), 2016-07 (72), 2020-05 (118), 2024-04 (165), then +48M increments
HALVING_INDICES: Tuple[int, ...] = (
    28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597
)
EPOCH_STARTS: Tuple[int, ...] = (
    -20, 28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597,
    645, 693, 741, 789, 837, 885, 933, 981, 1029,
)

# Frozen quarterly walk-forward protocol indices (matching model/corridor.py)
WF_START_IDX = 92                 # 2018-03
WF_EXTRA_ORIGINS = (101, 148)     # 2018-12, 2022-11

# 90 reference monthly BTC/USD closes (2010-07 through 2017-12) for pre-listing bridge
BRIDGE_CLOSES_2010_2017: Tuple[float, ...] = (
    0.0675457989479836, 0.06, 0.0619, 0.1925, 0.2082,
    0.3, 0.525136870251315, 0.860220923436587, 0.78461, 3.5,
    8.72157642197545, 16.1852627808299, 13.3729061022794, 8.19915176446523, 5.14368590999416,
    3.26509821274109, 2.9660415458796, 4.71430633138515, 5.53822029573349, 4.87274875569842,
    4.88977687317358, 4.9421168100526, 5.18163972121566, 6.68042762302747, 9.32099840210403,
    10.1024098205728, 12.3916224728229, 11.1460718381064, 12.5861389275278, 13.5455524436002,
    20.5116430306838, 33.3752939365868, 93.8992384231444, 139.129647545295, 127.816488895383,
    89.4809076563413, 98.0244199298656, 128.377978959673, 126.090261835184, 203.283649912332,
    1119.29671478667, 729.557582910579, 803.237598784921, 551.29477030976, 455.355354056108,
    448.875715514009, 627.892420689655, 638.94611396844, 581.975561952075, 478.511425482174,
    389.264040411455, 337.182912624196, 378.690397136178, 320.662287258913, 217.332156049094,
    254.948448568089, 244.712485680888, 236.327976037405, 229.45054792519, 263.854356864991,
    284.597324371712, 230.689466101695, 236.739848042081, 314.119508182349, 377.389839859731,
    429.677153419053, 366.341687609585, 437.775872589129, 415.956811221508, 449.900484511981,
    530.943692811221, 674.284814728229, 624.804487142022, 572.272758328463, 608.865840736412,
    698.897727995325, 742.20445131502, 968.970597019287, 968.499105669199, 1188.39994073641,
    1081.74353109293, 1381.9563722969, 2299.43261025716, 2452.71206428989, 2862.61129088252,
    4740.35621770894, 4334.54461250731, 6428.51463705435, 9996.71497194623, 13921.4806414378,
)

ErrorMap = Dict[int, List[Tuple[int, float]]]

# 5-Tier Dynamic DCA Valuation Zones
ZONE_DEEP_VALUE = "Deep Value"
ZONE_ACCUMULATE = "Accumulate"
ZONE_FAIR_VALUE = "Fair Value"
ZONE_ELEVATED = "Elevated"
ZONE_OVERHEATED = "Overheated"

ZONE_DCA_MULTIPLIERS: Dict[str, float] = {
    ZONE_DEEP_VALUE: 2.00,
    ZONE_ACCUMULATE: 1.50,
    ZONE_FAIR_VALUE: 1.00,
    ZONE_ELEVATED: 0.50,
    ZONE_OVERHEATED: 0.00,
}


def ym_to_index(year: int, month: int) -> int:
    """Convert (year, month) to 0-based monthly index where 2010-07 == 0."""
    return (year - 2010) * 12 + (month - 7)


def index_to_ym(idx: int) -> Tuple[int, int]:
    """Convert 0-based monthly index (2010-07 == 0) back to (year, month)."""
    total = 2010 * 12 + 6 + idx
    year, month0 = divmod(total, 12)
    return year, month0 + 1


def log_days_month_end(year: int, month: int) -> float:
    """Natural log of elapsed days since Genesis (2009-01-03) at calendar month-end."""
    last_day = calendar.monthrange(year, month)[1]
    return float(math.log((date(year, month, last_day) - GENESIS_DATE).days))


def log_days_at(origin: int, horizon: int) -> float:
    """Log elapsed days since Genesis at month-end of (origin + horizon)."""
    y, m = index_to_ym(origin + horizon)
    return log_days_month_end(y, m)


def epoch_phase(t: int) -> Tuple[int, int]:
    """Return (epoch_index, phase_in_months) for monthly index t."""
    k = 0
    for i, h in enumerate(EPOCH_STARTS):
        if h <= t:
            k = i
        else:
            break
    return k, t - EPOCH_STARTS[k]


# ---------------------------------------------------------------------------
# Component A — Anchored Damped Halving-Cycle Estimator
# ---------------------------------------------------------------------------

def _confirmed_tops(prices: np.ndarray, c: int) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for j, h in enumerate(HALVING_INDICES[:4]):
        a, b = h + 6, min(h + 24, c)
        if b <= a:
            break
        t = a + int(np.argmax(prices[a : b + 1]))
        cf = next(
            (
                k
                for k in range(t + 2, c + 1)
                if prices[k] <= TOP_DRAWDOWN_RATIO * prices[t]
                and float(prices[t : k + 1].max()) <= float(prices[t])
            ),
            None,
        )
        if cf is None or t != a + int(np.argmax(prices[a : min(h + 24, cf) + 1])):
            break
        out.append({"j": j, "top": t, "conf": cf})
    return out


def _cycle_bottom(
    prices: np.ndarray, top_idx: int, next_halving: Optional[int], c: int
) -> Tuple[int, bool]:
    end = min(c, next_halving) if next_halving else c
    s = top_idx + 1 + int(np.argmin(prices[top_idx + 1 : end + 1]))
    confirmed = bool(float(prices[s : c + 1].max()) >= BOTTOM_REBOUND_RATIO * float(prices[s])) or (
        c >= next_halving if next_halving else False
    )
    return s, confirmed


def _interp_template(shape: np.ndarray, tau: float) -> float:
    return float(np.interp(np.clip(tau, 0.0, 1.0), np.linspace(0.0, 1.0, len(shape)), shape))


def learn_cycles(prices: np.ndarray, c: int) -> Dict[str, Any]:
    """Learn cycle amplitudes, geometric damping, timing offsets, and leg shapes <= c."""
    tops = _confirmed_tops(prices, c)
    state: Dict[str, Any] = {"tops": tops, "c": c}

    # Pre-2013 cycle 0 (2011 peak-to-trough): 2011-01 = idx 6, 2011-09 = idx 14
    i_2011_01 = 6
    i_2011_09 = 14
    t11 = i_2011_01 + int(np.argmax(prices[i_2011_01 : i_2011_09 + 1]))
    b11 = t11 + 1 + int(np.argmin(prices[t11 + 1 : HALVING_INDICES[0] + 1]))

    prev_b = b11
    up_legs: List[float] = []
    dn_legs: List[Tuple[int, int, float]] = [(t11, b11, float(np.log(prices[t11] / prices[b11])))]

    for x in tops:
        x["U"] = float(np.log(prices[x["top"]] / prices[prev_b]))
        up_legs.append(x["U"])
        s, ok = _cycle_bottom(prices, x["top"], HALVING_INDICES[x["j"] + 1], c)
        x["bot"] = s
        x["bot_ok"] = ok
        x["Dd_obs"] = float(np.log(prices[x["top"]] / prices[s]))
        if ok:
            dn_legs.append((x["top"], s, x["Dd_obs"]))
        prev_b = s

    jn = len(tops)
    if jn < 4 and tops and tops[-1]["bot_ok"] and c >= HALVING_INDICES[jn] + 14:
        a_, b_ = HALVING_INDICES[jn] + 6, min(HALVING_INDICES[jn] + 24, c)
        t = a_ + int(np.argmax(prices[a_ : b_ + 1]))
        if prices[t] > prices[tops[-1]["bot"]]:
            prov: Dict[str, Any] = {
                "j": jn,
                "top": t,
                "conf": None,
                "prov": True,
                "U": float(np.log(prices[t] / prices[tops[-1]["bot"]])),
            }
            s_ = t + 1 + int(np.argmin(prices[t + 1 : c + 1])) if t + 1 <= c else c
            prov.update(bot=s_, bot_ok=False, Dd_obs=float(np.log(prices[t] / prices[s_])))
            state["prov"] = prov

    u_ratios = [up_legs[i + 1] / up_legs[i] for i in range(len(up_legs) - 1)]
    d_ratios = [dn_legs[i + 1][2] / dn_legs[i][2] for i in range(len(dn_legs) - 1)]

    state["U"] = up_legs
    state["Dd"] = [d[2] for d in dn_legs]
    state["d_up"] = float(np.exp(np.mean(np.log(u_ratios)))) if u_ratios else 1.0
    state["d_dn"] = float(np.exp(np.mean(np.log(d_ratios)))) if d_ratios else 1.0
    state["off_top"] = float(np.median([x["top"] - HALVING_INDICES[x["j"]] for x in tops]))
    state["off_bot"] = float(
        np.median([x["bot"] - HALVING_INDICES[x["j"]] for x in tops if x["bot_ok"]] or [29])
    )

    grid_n = 25

    def _leg_shape(a: int, b: int, is_up: bool) -> np.ndarray:
        vals = []
        for k in range(grid_n + 1):
            f = a + (b - a) * k / grid_n
            lo = int(np.floor(f))
            hi = min(lo + 1, len(prices) - 1)
            v = np.log(prices[lo]) * (1.0 - (f - lo)) + np.log(prices[hi]) * (f - lo)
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
    prices: np.ndarray,
    log_prices: np.ndarray,
    c: int,
    horizon: int,
    state: Optional[Dict[str, Any]] = None,
    g4: float = DEFAULT_G4_FLOOR,
) -> Tuple[np.ndarray, Dict[str, Any], List[Tuple[int, float, str, int]]]:
    """Project Component A log-price path for h = 1..horizon from origin c."""
    L = state if state is not None else learn_cycles(prices, c)
    tops = L["tops"]
    x = L.get("prov") or tops[-1]
    j = x["j"]
    d_up, d_dn = L["d_up"], L["d_dn"]
    lt = float(np.log(prices[x["top"]]))

    ot = int(round(L["off_top"]))
    ob = int(round(L["off_bot"]))
    lc = float(log_prices[c])
    tb = HALVING_INDICES[j] + ob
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
        last_b_lv = float(np.log(prices[x["bot"]]))

    jj = j + 1
    prev_top_lv = float(np.log(prices[x["top"]]))
    while True:
        u_j = u_prev * d_up
        tt = HALVING_INDICES[jj] + ot
        ltop = max(last_b_lv + u_j, prev_top_lv + g4, last_b_lv + g4 + FLOOR_DD)
        if tt <= c:
            break
        if tt <= (anchors[-1][0] if anchors else c):
            tt = (anchors[-1][0] if anchors else c) + 12
        anchors.append((tt, ltop, "up", last_b_idx))

        d_j = min(max(FLOOR_DD, d_prev * d_dn), ltop - (last_b_lv + g4))
        tb2 = max(HALVING_INDICES[jj] + ob, tt + 6)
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


# ---------------------------------------------------------------------------
# Component B — L1 Median Power-Law + Damped Epoch-Phase Oscillator
# ---------------------------------------------------------------------------

def fit_l1_line(x: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    """Exact univariate L1 (median) linear regression via 80-iter golden-section search."""
    def _loss(b: float) -> Tuple[float, float]:
        r = y - b * x
        a = float(np.median(r))
        return float(np.sum(np.abs(r - a))), a

    b_ols = float(np.polyfit(x, y, 1)[0])
    lo, hi = b_ols - 5.0, b_ols + 5.0
    phi = (math.sqrt(5.0) - 1.0) / 2.0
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
    c: int, horizon: int, resid: np.ndarray, tau: float = 24.0
) -> np.ndarray:
    epochs = np.array([epoch_phase(t) for t in range(c + 1)])
    cur_epoch = epoch_phase(c)[0]

    profiles: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
    amplitudes: Dict[int, float] = {}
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
        e, f = epoch_phase(t)
        return a_seq[-1] * (dmp ** max(0, e - last_e)) * shape[min(f, 47)]

    offset = float(resid[c]) - _dev(c)
    return np.array(
        [_dev(c + h) + offset * math.exp(-h / tau) for h in range(1, horizon + 1)],
        dtype=float,
    )


def project_component_b(
    log_days: np.ndarray, log_prices: np.ndarray, c: int, horizon: int
) -> np.ndarray:
    """Project Component B log-price path for h = 1..horizon from origin c."""
    x = log_days[: c + 1]
    y = log_prices[: c + 1]
    a, b = fit_l1_line(x, y)
    trend = np.array(
        [a + b * log_days_at(c, h) for h in range(1, horizon + 1)],
        dtype=float,
    )
    resid = y - (a + b * x)
    return trend + _damped_phase_oscillator(c, horizon, resid)


def project_ensemble(
    prices: np.ndarray,
    log_prices: np.ndarray,
    log_days: np.ndarray,
    c: int,
    horizon: int,
    g4: float = DEFAULT_G4_FLOOR,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (path_a, path_b, path_e) log-price projections for h = 1..horizon."""
    path_a, _, _ = project_component_a(prices, log_prices, c, horizon, g4=g4)
    path_b = project_component_b(log_days, log_prices, c, horizon)
    path_e = 0.5 * (path_a + path_b)
    return path_a, path_b, path_e


# ---------------------------------------------------------------------------
# Non-Parametric Quantile Corridor (Causal realtime_band + pooled_corridor)
# ---------------------------------------------------------------------------

def realtime_band(
    err_map: ErrorMap, origin: int, horizon: int, n_min: int = 8
) -> Optional[Tuple[float, float]]:
    """Causal [q10, q90] log-error bounds strictly from errors realized <= origin."""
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
            scale = float(math.sqrt(horizon / hh))
            return float(np.quantile(e, 0.1)) * scale, float(np.quantile(e, 0.9)) * scale
    return None


def realtime_quartiles(
    err_map: ErrorMap, origin: int, horizon: int, n_min: int = 8
) -> Optional[Tuple[float, float, float, float]]:
    """Causal (q10, q25, q75, q90) log-error bounds strictly from errors realized <= origin."""
    w = max(2, horizon // 6)
    e = [
        val
        for hh in range(horizon - w, horizon + w + 1)
        for c_, val in err_map.get(hh, [])
        if c_ + hh <= origin
    ]
    if len(e) >= n_min:
        q = np.quantile(e, [0.10, 0.25, 0.75, 0.90])
        return float(q[0]), float(q[1]), float(q[2]), float(q[3])

    for hh in range(horizon - 1, 0, -1):
        e = [
            val
            for g in range(max(1, hh - 2), hh + 3)
            for c_, val in err_map.get(g, [])
            if c_ + g <= origin
        ]
        if len(e) >= n_min:
            scale = float(math.sqrt(horizon / hh))
            q = np.quantile(e, [0.10, 0.25, 0.75, 0.90]) * scale
            return float(q[0]), float(q[1]), float(q[2]), float(q[3])
    return None


def pooled_corridor(
    err_map: ErrorMap, max_horizon: int = 240, h_supported: int = 72, n_min: int = 8
) -> Tuple[np.ndarray, np.ndarray, int]:
    """Monotone [q10, q90] log-error corridor with capped sqrt widening beyond h_supported."""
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
    if len(ok) == 0:
        return np.full(max_horizon, np.nan), np.full(max_horizon, np.nan), 0
    h_max_ok = int(hs[ok[-1]])
    for k in range(max_horizon):
        if not np.isfinite(lo[k]):
            factor = min(1.5, float(math.sqrt(hs[k] / h_max_ok)))
            lo[k] = lo[ok[-1]] * factor
            hi[k] = hi[ok[-1]] * factor

    return (
        np.minimum.accumulate(np.minimum(lo, 0.0)),
        np.maximum.accumulate(np.maximum(hi, 0.0)),
        h_max_ok,
    )


def classify_valuation_zone(
    price: float,
    q50: Optional[float],
    q10: Optional[float],
    q25: Optional[float],
    q75: Optional[float],
    q90: Optional[float],
) -> str:
    """Classify spot/monthly close into the 5-tier Dynamic DCA valuation zone."""
    if q10 is not None and math.isfinite(q10) and price < q10:
        return ZONE_DEEP_VALUE
    if q25 is not None and math.isfinite(q25) and price < q25:
        return ZONE_ACCUMULATE
    if q75 is not None and math.isfinite(q75) and price <= q75:
        return ZONE_FAIR_VALUE
    if q90 is not None and math.isfinite(q90) and price <= q90:
        return ZONE_ELEVATED
    if q90 is not None and math.isfinite(q90) and price > q90:
        return ZONE_OVERHEATED
    if q50 is not None and math.isfinite(q50):
        return ZONE_ACCUMULATE if price < q50 else ZONE_FAIR_VALUE
    return ZONE_FAIR_VALUE


# ---------------------------------------------------------------------------
# Stateful Non-Repainting Monthly Engine
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ForwardPoint:
    horizon: int
    year: int
    month: int
    ensemble_q50: float
    model_a: float
    model_b: float
    q10: Optional[float]
    q90: Optional[float]


@dataclass(frozen=True)
class GigaBTCResult:
    """Typed non-repainting output for one completed calendar month."""

    year: int
    month: int
    close: float
    model_version: str
    ready: bool
    ensemble_q50: Optional[float]
    model_a: Optional[float]
    model_b: Optional[float]
    q10: Optional[float]
    q25: Optional[float]
    q75: Optional[float]
    q90: Optional[float]
    zone: str
    dca_multiplier: float
    forecast_1m: Optional[float]
    forecast_12m: Optional[float]
    forecast_24m: Optional[float]
    forward_fan: Tuple[ForwardPoint, ...]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class GigaBTCEngine:
    """Strictly causal, non-repainting GigaBTC v1.02 monthly valuation engine.

    Feed completed calendar-month closes sequentially via ``update_month(year, month, close)``.
    With ``bridge_history=True`` (default), the 90 historical monthly BTC/USD reference closes
    (2010-07..2017-12) are pre-loaded strictly prior to your first supplied month so exchanges
    starting in 2017-2020 achieve full-history v1.02 numerical parity.
    """

    def __init__(
        self,
        g4_floor: float = DEFAULT_G4_FLOOR,
        bridge_history: bool = True,
        eval_horizon: int = 1,
        forecast_months: int = 24,
    ) -> None:
        if eval_horizon < 1 or eval_horizon > 24:
            raise ValueError("eval_horizon must be in [1, 24]")
        if forecast_months < 1 or forecast_months > 60:
            raise ValueError("forecast_months must be in [1, 60]")

        self.g4_floor = float(g4_floor)
        self.bridge_history = bool(bridge_history)
        self.eval_horizon = int(eval_horizon)
        self.forecast_months = int(forecast_months)

        self._closes_by_idx: Dict[int, float] = {}
        if self.bridge_history:
            for i, p in enumerate(BRIDGE_CLOSES_2010_2017):
                self._closes_by_idx[i] = float(p)

        self._last_idx: Optional[int] = None
        self._last_result: Optional[GigaBTCResult] = None
        # Cache walk-forward Ensemble E log-paths by origin c so sequential backtests stay fast
        self._wf_path_cache: Dict[int, np.ndarray] = {}

    @property
    def last_result(self) -> Optional[GigaBTCResult]:
        return self._last_result

    @property
    def is_ready(self) -> bool:
        return self._last_result is not None and self._last_result.ready

    def _build_contiguous_arrays(self, cur_idx: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        prices = np.empty(cur_idx + 1, dtype=float)
        log_days = np.empty(cur_idx + 1, dtype=float)
        last_known = BRIDGE_CLOSES_2010_2017[0]
        for idx in range(cur_idx + 1):
            if idx in self._closes_by_idx:
                last_known = self._closes_by_idx[idx]
            prices[idx] = last_known
            y, m = index_to_ym(idx)
            log_days[idx] = log_days_month_end(y, m)
        return prices, np.log(prices), log_days

    def _causal_error_map(
        self, prices: np.ndarray, log_prices: np.ndarray, log_days: np.ndarray, max_realized_idx: int
    ) -> ErrorMap:
        # Quarterly walk-forward origins strictly before max_realized_idx
        cuts = sorted(
            set(
                list(range(WF_START_IDX, max_realized_idx, 3))
                + [m for m in WF_EXTRA_ORIGINS if WF_START_IDX <= m < max_realized_idx]
            )
        )
        err_map: ErrorMap = {}
        for c in cuts:
            need_h = max_realized_idx - c
            cached = self._wf_path_cache.get(c)
            if cached is None or len(cached) < need_h:
                # Project at least max(need_h, 72) once per origin to avoid recomputing each month
                proj_h = max(need_h, 72)
                _, _, path_e = project_ensemble(
                    prices, log_prices, log_days, c, proj_h, g4=self.g4_floor
                )
                self._wf_path_cache[c] = path_e
                cached = path_e
            for h in range(1, need_h + 1):
                err = float(log_prices[c + h] - cached[h - 1])
                err_map.setdefault(h, []).append((c, err))
        return err_map

    def update_month(self, year: int, month: int, close: float) -> GigaBTCResult:
        """Ingest one completed calendar-month BTC/USD close and return causal valuation."""
        if close <= 0.0 or not math.isfinite(close):
            raise ValueError(f"close must be finite and > 0, got {close!r}")
        if month < 1 or month > 12:
            raise ValueError(f"month must be in 1..12, got {month!r}")

        cur_idx = ym_to_index(year, month)
        if cur_idx < 0:
            raise ValueError("GigaBTC v1.02 monthly timeline starts at 2010-07")

        # If an earlier month is overwritten, invalidate cached walk-forward paths >= cur_idx
        prev_val = self._closes_by_idx.get(cur_idx)
        if prev_val is None or prev_val != float(close):
            self._closes_by_idx[cur_idx] = float(close)
            for k in [k for k in self._wf_path_cache if k >= cur_idx]:
                del self._wf_path_cache[k]

        self._last_idx = cur_idx if self._last_idx is None else max(self._last_idx, cur_idx)

        # Minimum history required: through at least 2018-03 (idx 92) for stable cycle learning
        if cur_idx < WF_START_IDX or len(self._closes_by_idx) < WF_START_IDX + 1:
            res = GigaBTCResult(
                year=year,
                month=month,
                close=float(close),
                model_version=MODEL_VERSION,
                ready=False,
                ensemble_q50=None,
                model_a=None,
                model_b=None,
                q10=None,
                q25=None,
                q75=None,
                q90=None,
                zone=ZONE_FAIR_VALUE,
                dca_multiplier=ZONE_DCA_MULTIPLIERS[ZONE_FAIR_VALUE],
                forecast_1m=None,
                forecast_12m=None,
                forecast_24m=None,
                forward_fan=(),
            )
            self._last_result = res
            return res

        prices, log_prices, log_days = self._build_contiguous_arrays(cur_idx)

        # 1. Causal valuation for current month from origin = cur_idx - eval_horizon
        origin_eval = cur_idx - self.eval_horizon
        ensemble_q50: Optional[float] = None
        model_a_usd: Optional[float] = None
        model_b_usd: Optional[float] = None
        q10_usd: Optional[float] = None
        q25_usd: Optional[float] = None
        q75_usd: Optional[float] = None
        q90_usd: Optional[float] = None

        if origin_eval >= WF_START_IDX:
            pa, pb, pe = project_ensemble(
                prices, log_prices, log_days, origin_eval, self.eval_horizon, g4=self.g4_floor
            )
            log_a = float(pa[-1])
            log_b = float(pb[-1])
            log_e = float(pe[-1])
            model_a_usd = float(math.exp(log_a))
            model_b_usd = float(math.exp(log_b))
            ensemble_q50 = float(math.exp(log_e))

            err_eval = self._causal_error_map(prices, log_prices, log_days, origin_eval)
            quart = realtime_quartiles(err_eval, origin_eval, self.eval_horizon)
            if quart is not None:
                dq10, dq25, dq75, dq90 = quart
                q10_usd = float(math.exp(log_e + dq10))
                q25_usd = float(math.exp(log_e + dq25))
                q75_usd = float(math.exp(log_e + dq75))
                q90_usd = float(math.exp(log_e + dq90))

        # 2. Forward 1..forecast_months projection fan from origin = cur_idx
        fwd_a, fwd_b, fwd_e = project_ensemble(
            prices, log_prices, log_days, cur_idx, self.forecast_months, g4=self.g4_floor
        )
        err_now = self._causal_error_map(prices, log_prices, log_days, cur_idx)
        lo_pool, hi_pool, h_ok = pooled_corridor(err_now, max_horizon=self.forecast_months)

        fan: List[ForwardPoint] = []
        for h in range(1, self.forecast_months + 1):
            fy, fm = index_to_ym(cur_idx + h)
            le = float(fwd_e[h - 1])
            fq10: Optional[float] = None
            fq90: Optional[float] = None
            if h_ok > 0 and math.isfinite(lo_pool[h - 1]) and math.isfinite(hi_pool[h - 1]):
                fq10 = float(math.exp(le + float(lo_pool[h - 1])))
                fq90 = float(math.exp(le + float(hi_pool[h - 1])))
            fan.append(
                ForwardPoint(
                    horizon=h,
                    year=fy,
                    month=fm,
                    ensemble_q50=float(math.exp(le)),
                    model_a=float(math.exp(float(fwd_a[h - 1]))),
                    model_b=float(math.exp(float(fwd_b[h - 1]))),
                    q10=fq10,
                    q90=fq90,
                )
            )

        zone = classify_valuation_zone(
            float(close), ensemble_q50, q10_usd, q25_usd, q75_usd, q90_usd
        )
        res = GigaBTCResult(
            year=year,
            month=month,
            close=float(close),
            model_version=MODEL_VERSION,
            ready=ensemble_q50 is not None,
            ensemble_q50=ensemble_q50,
            model_a=model_a_usd,
            model_b=model_b_usd,
            q10=q10_usd,
            q25=q25_usd,
            q75=q75_usd,
            q90=q90_usd,
            zone=zone,
            dca_multiplier=ZONE_DCA_MULTIPLIERS[zone],
            forecast_1m=fan[0].ensemble_q50 if len(fan) >= 1 else None,
            forecast_12m=fan[11].ensemble_q50 if len(fan) >= 12 else None,
            forecast_24m=fan[23].ensemble_q50 if len(fan) >= 24 else None,
            forward_fan=tuple(fan),
        )
        self._last_result = res
        return res
