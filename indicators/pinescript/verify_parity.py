#!/usr/bin/env python3
# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""GigaBTC Pine Script v6 Numerical Parity Verifier & Release Gate.

Executes the exact bar-by-bar algorithm implemented in gigabtc_v102_indicator.pine
on the public monthly BTC/USD panel and compares Model A, Model B, Ensemble E,
and the non-parametric [q10, q90] corridor against the official Python reference.

Works both standalone (referencing /workspace/gigabtc-hf-space) and when placed
inside gigabtc-research/gigabtc-model/indicators/pinescript/.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

# ── Locate gigabtc-model Python reference ────────────────────────────────────
HERE = Path(__file__).resolve().parent
CANDIDATE_ROOTS = [
    HERE.parent.parent,                   # gigabtc-model/indicators/pinescript -> gigabtc-model/
    Path("/workspace/gigabtc-hf-space"),  # local workspace reference
]
MODEL_ROOT = next((p for p in CANDIDATE_ROOTS if (p / "model" / "component_a.py").exists()), None)
if MODEL_ROOT is None:
    raise FileNotFoundError(
        "Could not locate gigabtc-model Python package. Expected ../../model/ or /workspace/gigabtc-hf-space/model/."
    )
sys.path.insert(0, str(MODEL_ROOT))

from model import (  # noqa: E402
    __version__ as PY_MODEL_VERSION,
    load_panel,
    pooled_corridor,
    project_component_a,
    project_component_b,
    realtime_band,
)

# ── Exact Mirror of Pine Script v6 Constants & Helpers ───────────────────────
FLOOR_DD = math.log(1.0 / 0.65)
BOTTOM_REBOUND_RATIO = 1.50
TOP_DRAWDOWN_RATIO = 0.70
OSC_TAU = 24.0
GRID_N = 25
CORR_MAX_H = 72
C_START_IDX = 92
IDX_2018_12 = 101
IDX_2022_11 = 148
DEFAULT_G4 = 0.244945

HAL = [28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597]
EPOCH_STARTS = [-20, 28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597]


def f_jdn(y: int, m: int, d: int) -> int:
    a = math.floor((14 - m) / 12.0)
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return (
        d
        + math.floor((153 * mm + 2) / 5.0)
        + 365 * yy
        + math.floor(yy / 4.0)
        - math.floor(yy / 100.0)
        + math.floor(yy / 400.0)
        - 32045
    )


GENESIS_JDN = f_jdn(2009, 1, 3)


def f_month_end_day(y: int, m: int) -> int:
    leap = (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)
    if m == 2:
        return 29 if leap else 28
    return 30 if m in (4, 6, 9, 11) else 31


def f_log_days_month_end(y: int, m: int) -> float:
    return math.log(float(f_jdn(y, m, f_month_end_day(y, m)) - GENESIS_JDN))


def f_add_months(y: int, m: int, delta: int) -> Tuple[int, int]:
    tot = y * 12 + (m - 1) + delta
    ny = math.floor(tot / 12.0)
    nm = tot - ny * 12 + 1
    return ny, nm


def f_round_half_even(x: float) -> int:
    fl = math.floor(x)
    diff = x - fl
    if diff > 0.5:
        return fl + 1
    if diff < 0.5:
        return fl
    return fl if fl % 2 == 0 else fl + 1


def f_epoch_phase(t: int) -> Tuple[int, int]:
    k = 0
    for i, es in enumerate(EPOCH_STARTS):
        if es <= t:
            k = i
    return k, t - EPOCH_STARTS[k]


def pine_median(arr: List[float]) -> float:
    s = sorted(arr)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])


def pine_percentile_linear(arr: List[float], pct: float) -> float:
    s = sorted(arr)
    n = len(s)
    if n == 1:
        return s[0]
    pos = (pct / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def pine_stdev_biased(arr: List[float]) -> float:
    mu = sum(arr) / len(arr)
    return math.sqrt(sum((v - mu) ** 2 for v in arr) / len(arr))


def f_argmax(arr: List[float], a: int, b: int) -> int:
    best_i, best_v = a, arr[a]
    for i in range(a + 1, b + 1):
        if arr[i] > best_v:
            best_v, best_i = arr[i], i
    return best_i


def f_argmin(arr: List[float], a: int, b: int) -> int:
    best_i, best_v = a, arr[a]
    for i in range(a + 1, b + 1):
        if arr[i] < best_v:
            best_v, best_i = arr[i], i
    return best_i


def f_max_slice(arr: List[float], a: int, b: int) -> float:
    return max(arr[a : b + 1])


def f_interp_template(shape: List[float], tau: float) -> float:
    tc = max(0.0, min(1.0, tau))
    n = len(shape)
    pos = tc * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return shape[lo] * (1.0 - frac) + shape[hi] * frac


def f_leg_shape(prices: List[float], a: int, b: int, is_up: bool) -> List[float]:
    out = [0.0] * (GRID_N + 1)
    max_idx = len(prices) - 1
    for k in range(GRID_N + 1):
        f = a + (b - a) * k / GRID_N
        lo = int(math.floor(f))
        hi = min(lo + 1, max_idx)
        frac = f - lo
        out[k] = math.log(prices[lo]) * (1.0 - frac) + math.log(prices[hi]) * frac
    v0, vn = out[0], out[GRID_N]
    denom = (vn - v0) if is_up else (v0 - vn)
    return [((v - v0) / denom if is_up else (v0 - v) / denom) for v in out]


def f_smooth_template(s: List[float]) -> List[float]:
    n = len(s)
    out = [0.0] * n
    out[0] = 0.0
    out[-1] = 1.0
    for i in range(1, n - 1):
        out[i] = 0.25 * s[i - 1] + 0.5 * s[i] + 0.25 * s[i + 1]
    return out


def f_project_component_a(
    prices: List[float], log_prices: List[float], c: int, horizon: int, g4_val: float
) -> List[float]:
    top_j, top_idx, top_conf = [], [], []
    for j in range(4):
        h = HAL[j]
        a, b = h + 6, min(h + 24, c)
        if b <= a:
            break
        t = f_argmax(prices, a, b)
        cf = -1
        if t + 2 <= c:
            pt = prices[t]
            for k in range(t + 2, c + 1):
                if prices[k] <= TOP_DRAWDOWN_RATIO * pt and f_max_slice(prices, t, k) <= pt:
                    cf = k
                    break
        if cf == -1 or t != f_argmax(prices, a, min(h + 24, cf)):
            break
        top_j.append(j)
        top_idx.append(t)
        top_conf.append(cf)

    n_tops = len(top_idx)
    out = [math.nan] * horizon
    if n_tops == 0:
        return out

    t11 = f_argmax(prices, 6, 14)
    b11 = f_argmin(prices, t11 + 1, HAL[0])

    prev_b = b11
    up_legs: List[float] = []
    dn_depth: List[float] = [math.log(prices[t11] / prices[b11])]
    top_u, top_bot, top_bot_ok, top_dd_obs = [], [], [], []

    for i in range(n_tops):
        tj, ti = top_j[i], top_idx[i]
        u_val = math.log(prices[ti] / prices[prev_b])
        top_u.append(u_val)
        up_legs.append(u_val)
        next_hal = HAL[tj + 1]
        end_idx = min(c, next_hal)
        s = f_argmin(prices, ti + 1, end_idx)
        ok = (f_max_slice(prices, s, c) >= BOTTOM_REBOUND_RATIO * prices[s]) or (c >= next_hal)
        dd_val = math.log(prices[ti] / prices[s])
        top_bot.append(s)
        top_bot_ok.append(ok)
        top_dd_obs.append(dd_val)
        if ok:
            dn_depth.append(dd_val)
        prev_b = s

    has_prov = False
    prov_j = prov_top = prov_bot = 0
    prov_u = prov_dd = 0.0
    if n_tops < 4 and top_bot_ok[-1] and c >= HAL[n_tops] + 14:
        a_p, b_p = HAL[n_tops] + 6, min(HAL[n_tops] + 24, c)
        t_p = f_argmax(prices, a_p, b_p)
        last_bot_idx = top_bot[-1]
        if prices[t_p] > prices[last_bot_idx]:
            has_prov = True
            prov_j, prov_top = n_tops, t_p
            prov_u = math.log(prices[t_p] / prices[last_bot_idx])
            prov_bot = f_argmin(prices, t_p + 1, c) if t_p + 1 <= c else c
            prov_dd = math.log(prices[t_p] / prices[prov_bot])

    d_up = (
        math.exp(sum(math.log(up_legs[i + 1] / up_legs[i]) for i in range(len(up_legs) - 1)) / (len(up_legs) - 1))
        if len(up_legs) > 1
        else 1.0
    )
    d_dn = (
        math.exp(sum(math.log(dn_depth[i + 1] / dn_depth[i]) for i in range(len(dn_depth) - 1)) / (len(dn_depth) - 1))
        if len(dn_depth) > 1
        else 1.0
    )

    top_offs = [float(top_idx[i] - HAL[top_j[i]]) for i in range(n_tops)]
    bot_offs = [float(top_bot[i] - HAL[top_j[i]]) for i in range(n_tops) if top_bot_ok[i]] or [29.0]
    ot = f_round_half_even(pine_median(top_offs))
    ob = f_round_half_even(pine_median(bot_offs))

    su = [0.0] * (GRID_N + 1)
    sd = [0.0] * (GRID_N + 1)
    n_dn_tpl = 0
    pb = b11
    for i in range(n_tops):
        ti = top_idx[i]
        leg_u = f_leg_shape(prices, pb, ti, True)
        for k in range(GRID_N + 1):
            su[k] += leg_u[k] / n_tops
        if top_bot_ok[i]:
            leg_d = f_leg_shape(prices, ti, top_bot[i], False)
            for k in range(GRID_N + 1):
                sd[k] += leg_d[k]
            n_dn_tpl += 1
        pb = top_bot[i]

    if n_dn_tpl > 0:
        sd = [v / n_dn_tpl for v in sd]
    else:
        sd = [k / GRID_N for k in range(GRID_N + 1)]

    s_up = f_smooth_template(su)
    s_dn = f_smooth_template(sd)

    x_j = prov_j if has_prov else top_j[-1]
    x_top = prov_top if has_prov else top_idx[-1]
    x_bot = prov_bot if has_prov else top_bot[-1]
    x_bot_ok = False if has_prov else top_bot_ok[-1]
    x_u = prov_u if has_prov else top_u[-1]
    x_dd_obs = prov_dd if has_prov else top_dd_obs[-1]

    lt = math.log(prices[x_top])
    lc = log_prices[c]
    tb = HAL[x_j] + ob
    anchors: List[Tuple[int, float, bool, int]] = []

    if not x_bot_ok:
        d_dn_pred = max(x_dd_obs, min(max(FLOOR_DD, dn_depth[-1] * d_dn), x_u)) if tb > c else x_dd_obs
        tb_adj = max(tb, c)
        lb = (lt - d_dn_pred) if tb_adj > c else min(lc, lt - x_dd_obs)
        anchors.append((tb_adj, lb, False, x_top))
        d_prev = lt - lb
        last_b_idx, last_b_lv = tb_adj, lb
    else:
        d_prev = x_dd_obs
        last_b_idx, last_b_lv = x_bot, math.log(prices[x_bot])

    u_prev = x_u
    jj = x_j + 1
    prev_top_lv = lt
    guard = 0
    while jj < len(HAL) and guard < 12:
        guard += 1
        u_j = u_prev * d_up
        tt = HAL[jj] + ot
        ltop = max(last_b_lv + u_j, max(prev_top_lv + g4_val, last_b_lv + g4_val + FLOOR_DD))
        if tt <= c:
            break
        last_anc = anchors[-1][0] if anchors else c
        if tt <= last_anc:
            tt = last_anc + 12
        anchors.append((tt, ltop, True, last_b_idx))

        d_j = min(max(FLOOR_DD, d_prev * d_dn), ltop - (last_b_lv + g4_val))
        tb2 = max(HAL[jj] + ob, tt + 6)
        lb2 = ltop - d_j
        prev_top_lv = ltop
        anchors.append((tb2, lb2, False, tt))
        last_b_idx, last_b_lv = tb2, lb2
        d_prev, u_prev = d_j, u_j
        jj += 1
        if tb2 > c + horizon + 24:
            break

    prev_i, prev_v = c, lc
    for n_idx, (ai, av, is_up, st) in enumerate(anchors):
        sh = s_up if is_up else s_dn
        tau_c = (c - st) / max(1, ai - st) if n_idx == 0 else 0.0
        s_c = f_interp_template(sh, tau_c) if n_idx == 0 else 0.0
        for t in range(prev_i + 1, ai + 1):
            if t - c > horizon:
                break
            tau = tau_c + (1.0 - tau_c) * (t - prev_i) / max(1, ai - prev_i)
            frac = (f_interp_template(sh, tau) - s_c) / max(1e-9, 1.0 - s_c)
            out[t - c - 1] = prev_v + (av - prev_v) * frac
        prev_i, prev_v = ai, av
        if ai - c >= horizon:
            break
    return out


def f_fit_l1_line(x: List[float], y: List[float], c: int) -> Tuple[float, float]:
    n = c + 1
    mx = sum(x[:n]) / n
    my = sum(y[:n]) / n
    num = sum((x[i] - mx) * (y[i] - my) for i in range(n))
    den = sum((x[i] - mx) ** 2 for i in range(n))
    b_ols = num / den if den > 0.0 else 5.8

    lo, hi = b_ols - 5.0, b_ols + 5.0
    phi = (math.sqrt(5.0) - 1.0) / 2.0

    def loss(b: float) -> Tuple[float, float]:
        r = [y[i] - b * x[i] for i in range(n)]
        a = pine_median(r)
        return sum(abs(v - a) for v in r), a

    m1 = hi - phi * (hi - lo)
    m2 = lo + phi * (hi - lo)
    f1, _ = loss(m1)
    f2, _ = loss(m2)
    for _ in range(60):
        if f1 < f2:
            hi, m2, f2 = m2, m1, f1
            m1 = hi - phi * (hi - lo)
            f1, _ = loss(m1)
        else:
            lo, m1, f1 = m1, m2, f2
            m2 = lo + phi * (hi - lo)
            f2, _ = loss(m2)
    b_opt = 0.5 * (lo + hi)
    _, a_opt = loss(b_opt)
    return a_opt, b_opt


def f_interp_phase(phases: List[int], vals: List[float], p: int) -> float:
    if p <= phases[0]:
        return vals[0]
    if p >= phases[-1]:
        return vals[-1]
    for i in range(len(phases) - 1):
        p0, p1 = phases[i], phases[i + 1]
        if p0 <= p <= p1:
            frac = (p - p0) / max(1, p1 - p0)
            return vals[i] * (1.0 - frac) + vals[i + 1] * frac
    return 0.0


def f_project_component_b(
    log_days: List[float], log_prices: List[float], c: int, orig_y: int, orig_m: int, horizon: int
) -> List[float]:
    a_opt, b_opt = f_fit_l1_line(log_days, log_prices, c)
    n = c + 1
    resid = [log_prices[i] - (a_opt + b_opt * log_days[i]) for i in range(n)]
    cur_epoch, _ = f_epoch_phase(c)

    comp_epochs, comp_amps, comp_profs = [], [], []
    for e in range(cur_epoch):
        e_ph, e_v = [], []
        for t in range(n):
            ep, ph = f_epoch_phase(t)
            if ep == e:
                e_ph.append(ph)
                e_v.append(resid[t])
        if len(e_v) >= 24:
            mu = sum(e_v) / len(e_v)
            sd = pine_stdev_biased(e_v)
            denom = max(sd, 1e-6)
            z_v = [(v - mu) / denom for v in e_v]
            comp_epochs.append(e)
            comp_amps.append(sd)
            comp_profs.append([f_interp_phase(e_ph, z_v, p) for p in range(48)])

    n_comp = len(comp_epochs)
    start_idx = max(0, n_comp - 2)
    used_cnt = n_comp - start_idx
    raw_shape = [
        sum(comp_profs[idx][p] for idx in range(start_idx, n_comp)) / used_cnt
        for p in range(48)
    ]
    shape = [sum(raw_shape[(p + d + 48) % 48] for d in range(-2, 3)) / 5.0 for p in range(48)]

    if n_comp > 1:
        dmp = min(
            math.exp(
                sum(math.log(comp_amps[i + 1] / comp_amps[i]) for i in range(n_comp - 1))
                / (n_comp - 1)
            ),
            1.0,
        )
    else:
        dmp = 1.0

    last_amp, last_epoch = comp_amps[-1], comp_epochs[-1]
    ec, fc = f_epoch_phase(c)
    dev_c = last_amp * (dmp ** max(0, ec - last_epoch)) * shape[min(fc, 47)]
    offset = resid[c] - dev_c

    out = [0.0] * horizon
    for h in range(1, horizon + 1):
        ty, tm = f_add_months(orig_y, orig_m, h)
        tr = a_opt + b_opt * f_log_days_month_end(ty, tm)
        eh, fh = f_epoch_phase(c + h)
        dev_h = last_amp * (dmp ** max(0, eh - last_epoch)) * shape[min(fh, 47)]
        out[h - 1] = tr + dev_h + offset * math.exp(-h / OSC_TAU)
    return out


def f_realtime_band(
    orig_c: List[int], orig_preds: List[List[float]], log_prices: List[float], origin: int, horizon: int
) -> Optional[Tuple[float, float]]:
    w = max(2, horizon // 6)
    errs = []
    for oi, c_ in enumerate(orig_c):
        for hh in range(max(1, horizon - w), min(CORR_MAX_H, horizon + w) + 1):
            if c_ + hh <= origin and c_ + hh < len(log_prices):
                pr = orig_preds[oi][hh - 1]
                if not math.isnan(pr):
                    errs.append(log_prices[c_ + hh] - pr)
    if len(errs) >= 8:
        return pine_percentile_linear(errs, 10.0), pine_percentile_linear(errs, 90.0)
    for hh in range(horizon - 1, 0, -1):
        errs = []
        for oi, c_ in enumerate(orig_c):
            for g in range(max(1, hh - 2), min(CORR_MAX_H, hh + 2) + 1):
                if c_ + g <= origin and c_ + g < len(log_prices):
                    pr = orig_preds[oi][g - 1]
                    if not math.isnan(pr):
                        errs.append(log_prices[c_ + g] - pr)
        if len(errs) >= 8:
            sc = math.sqrt(horizon / hh)
            return pine_percentile_linear(errs, 10.0) * sc, pine_percentile_linear(errs, 90.0) * sc
    return None


def f_pooled_corridor(
    orig_c: List[int], orig_preds: List[List[float]], log_prices: List[float], last_complete: int, max_h: int
) -> Tuple[List[float], List[float]]:
    lo10 = [math.nan] * max_h
    hi90 = [math.nan] * max_h
    h_max_ok = 0
    for h in range(1, max_h + 1):
        errs = []
        for oi, c_ in enumerate(orig_c):
            for hh in range(max(1, h - 2), min(CORR_MAX_H, h + 2) + 1):
                if c_ + hh <= last_complete and c_ + hh < len(log_prices):
                    pr = orig_preds[oi][hh - 1]
                    if not math.isnan(pr):
                        errs.append(log_prices[c_ + hh] - pr)
        if len(errs) >= 8 and h <= CORR_MAX_H:
            lo10[h - 1] = pine_percentile_linear(errs, 10.0)
            hi90[h - 1] = pine_percentile_linear(errs, 90.0)
            h_max_ok = h
    ref_lo, ref_hi = lo10[h_max_ok - 1], hi90[h_max_ok - 1]
    for h in range(1, max_h + 1):
        if math.isnan(lo10[h - 1]):
            fac = min(1.5, math.sqrt(h / h_max_ok))
            lo10[h - 1] = ref_lo * fac
            hi90[h - 1] = ref_hi * fac
    run_lo, run_hi = 0.0, 0.0
    for h in range(max_h):
        run_lo = min(run_lo, min(lo10[h], 0.0))
        run_hi = max(run_hi, max(hi90[h], 0.0))
        lo10[h], hi90[h] = run_lo, run_hi
    return lo10, hi90


def check_house_rules_and_version() -> None:
    forbidden = re.compile(
        r"(https?://|www\.|\.app\b|\.com\b|\.org\b|\.io\b|github|huggingface|twitter|@[a-z0-9_]+)",
        re.IGNORECASE,
    )
    expected_ver = f"v{PY_MODEL_VERSION}"
    for fname in ("gigabtc_v102_indicator.pine", "gigabtc_v102_gocharting.pine"):
        fpath = HERE / fname
        assert fpath.exists(), f"Missing {fpath}"
        txt = fpath.read_text(encoding="utf-8")
        hits = [m.group(0) for m in forbidden.finditer(txt) if m.group(0).lower() != "@version"]
        assert not hits, f"TradingView House Rules violation in {fname}: {hits}"
        assert f'MODEL_VERSION = "{expected_ver}"' in txt, (
            f"Version mismatch in {fname}: expected MODEL_VERSION = {expected_ver}"
        )
    print(f"[PASS] House Rules (0 URLs/handles) & Version Sync (MODEL_VERSION = {expected_ver})")


def main() -> None:
    check_house_rules_and_version()
    panel = load_panel()
    prices = [float(v) for v in panel.prices]
    log_prices = [float(v) for v in panel.log_prices]
    log_days_py = [float(v) for v in panel.log_days]
    log_days_pine = [
        f_log_days_month_end(panel.period_start.iloc[i].year, panel.period_start.iloc[i].month)
        if i <= panel.last_complete
        else log_days_py[i]
        for i in range(panel.n_obs)
    ]

    ku = panel.last_complete
    cuts = sorted(set(list(range(C_START_IDX, ku - 11, 3)) + [IDX_2018_12, IDX_2022_11]))

    # 1. Exact Algorithm Parity (g4 = panel.m2_cycle_floor(c))
    max_rel_a = max_rel_b = max_rel_e = 0.0
    py_err_map = {}
    pine_orig_c: List[int] = []
    pine_orig_preds: List[List[float]] = []

    for c in cuts:
        h = ku - c
        dt = panel.period_start.iloc[c]
        g4_c = panel.m2_cycle_floor(c)

        py_a, _, _ = project_component_a(panel, c, h, g4=g4_c)
        py_b = project_component_b(panel, c, h)
        py_e = 0.5 * (py_a + py_b)

        pi_a = f_project_component_a(prices, log_prices, c, h, g4_c)
        pi_b = f_project_component_b(log_days_pine, log_prices, c, dt.year, dt.month, h)
        pi_e = [0.5 * (pi_a[k] + pi_b[k]) for k in range(h)]

        for k in range(h):
            max_rel_a = max(max_rel_a, abs(math.exp(pi_a[k]) / math.exp(py_a[k]) - 1.0))
            max_rel_b = max(max_rel_b, abs(math.exp(pi_b[k]) / math.exp(py_b[k]) - 1.0))
            max_rel_e = max(max_rel_e, abs(math.exp(pi_e[k]) / math.exp(py_e[k]) - 1.0))
            py_err_map.setdefault(k + 1, []).append((c, float(panel.log_prices[c + k + 1] - py_e[k])))

        pi_a72 = f_project_component_a(prices, log_prices, c, CORR_MAX_H, g4_c)
        pi_b72 = f_project_component_b(log_days_pine, log_prices, c, dt.year, dt.month, CORR_MAX_H)
        pine_orig_c.append(c)
        pine_orig_preds.append([0.5 * (pi_a72[k] + pi_b72[k]) for k in range(CORR_MAX_H)])

    max_abs_q10 = max_abs_q90 = 0.0
    for c in cuts:
        for h in range(1, min(48, ku - c) + 1):
            py_band = realtime_band(py_err_map, c, h)
            pi_band = f_realtime_band(pine_orig_c, pine_orig_preds, log_prices, c, h)
            if py_band is not None and pi_band is not None:
                max_abs_q10 = max(max_abs_q10, abs(pi_band[0] - py_band[0]))
                max_abs_q90 = max(max_abs_q90, abs(pi_band[1] - py_band[1]))

    py_lo, py_hi, _ = pooled_corridor(py_err_map, max_horizon=24)
    pi_lo, pi_hi = f_pooled_corridor(pine_orig_c, pine_orig_preds, log_prices, ku, 24)
    max_pool_q10 = max(abs(pi_lo[k] - float(py_lo[k])) for k in range(24))
    max_pool_q90 = max(abs(pi_hi[k] - float(py_hi[k])) for k in range(24))

    print("\n=== MODE 1: Pure Algorithm Parity (all 32 origins, 2018-03..2026-11) ===")
    print(f"  Component A max rel error : {max_rel_a * 100:.10f}%")
    print(f"  Component B max rel error : {max_rel_b * 100:.10f}%")
    print(f"  Ensemble E  max rel error : {max_rel_e * 100:.10f}%")
    print(f"  realtime_band max |dq10|  : {max_abs_q10:.2e} log | max |dq90|: {max_abs_q90:.2e} log")
    print(f"  pooled_corr   max |dq10|  : {max_pool_q10:.2e} log | max |dq90|: {max_pool_q90:.2e} log")

    assert max_rel_a < 1e-8 and max_rel_b < 1e-8 and max_rel_e < 1e-8, "Algorithm parity failed!"
    assert max_abs_q10 < 1e-8 and max_abs_q90 < 1e-8, "realtime_band parity failed!"
    assert max_pool_q10 < 1e-8 and max_pool_q90 < 1e-8, "pooled_corridor parity failed!"

    # 2. Standalone Pine Default Mode (constant g4 = 0.244945, zero FRED)
    print("\n=== MODE 2: Standalone Pine Mode (default g4=0.244945, 24M forward) ===")
    for label, c in [("Last Complete 2026-11", ku), ("Latest Bar 2026-12", panel.n_obs - 1)]:
        dt = panel.period_start.iloc[c]
        py_a, _, _ = project_component_a(panel, c, 24)
        py_b = project_component_b(panel, c, 24)
        py_e = 0.5 * (py_a + py_b)

        pi_a = f_project_component_a(prices, log_prices, c, 24, DEFAULT_G4)
        pi_b = f_project_component_b(log_days_pine, log_prices, c, dt.year, dt.month, 24)
        pi_e = [0.5 * (pi_a[k] + pi_b[k]) for k in range(24)]

        ra = max(abs(math.exp(pi_a[k]) / math.exp(py_a[k]) - 1.0) for k in range(24))
        rb = max(abs(math.exp(pi_b[k]) / math.exp(py_b[k]) - 1.0) for k in range(24))
        re_ = max(abs(math.exp(pi_e[k]) / math.exp(py_e[k]) - 1.0) for k in range(24))
        print(f"  [{label}] max rel err -> A: {ra*100:.10f}% | B: {rb*100:.10f}% | E: {re_*100:.10f}%")
        for h in (1, 12, 24):
            q10_p = math.exp(pi_e[h - 1] + pi_lo[h - 1])
            q50_p = math.exp(pi_e[h - 1])
            q90_p = math.exp(pi_e[h - 1] + pi_hi[h - 1])
            print(
                f"    +{h:2d}M: A=${math.exp(pi_a[h-1]):,.2f} | B=${math.exp(pi_b[h-1]):,.2f} "
                f"| E=${q50_p:,.2f} | [q10=${q10_p:,.2f}, q90=${q90_p:,.2f}]"
            )
        assert ra < 1e-6 and rb < 1e-6 and re_ < 1e-6, f"Latest-bar parity failed for {label}!"

    hist_const_e = 0.0
    for c in cuts:
        h = ku - c
        dt = panel.period_start.iloc[c]
        py_e = 0.5 * (project_component_a(panel, c, h)[0] + project_component_b(panel, c, h))
        pi_a = f_project_component_a(prices, log_prices, c, h, DEFAULT_G4)
        pi_b = f_project_component_b(log_days_pine, log_prices, c, dt.year, dt.month, h)
        for k in range(h):
            hist_const_e = max(hist_const_e, abs(math.exp(0.5 * (pi_a[k] + pi_b[k])) / math.exp(py_e[k]) - 1.0))
    print(f"\n  Historical 32-origin max Ensemble E diff (const g4=0.244945 vs lagged M2): {hist_const_e*100:.4f}%")
    print("\n[ALL PARITY & RELEASE-GATE CHECKS PASSED]")


if __name__ == "__main__":
    main()
