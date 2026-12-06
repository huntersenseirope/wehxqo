#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""GigaBTC GoCharting Lipi v2 Parity Verifier & Release Gate.

1. Static Lipi v2 syntax & hygiene checks on gigabtc_v102_gocharting.lipi.
2. Executes the Lipi v2 source itself in a small Lipi subset interpreter
   (chart simulation on monthly bars + direct calls of the math-core functions)
   and compares Component A, Component B, Ensemble E, the causal realtime_band
   and the pooled_corridor against the official gigabtc-model v1.02 reference.

Auto-discovered by .github/workflows/indicator-parity.yml via indicators/*/verify_parity.py.
"""

from __future__ import annotations

import datetime as dtm
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lipi_interp as L  # noqa: E402

CANDIDATE_ROOTS = [HERE.parent.parent, Path("/workspace/gigabtc-hf-space")]
MODEL_ROOT = next((p for p in CANDIDATE_ROOTS if (p / "model" / "component_a.py").exists()), None)
if MODEL_ROOT is None:
    raise FileNotFoundError("Could not locate gigabtc-model Python package (../../model/).")
sys.path.insert(0, str(MODEL_ROOT))

import pandas as pd  # noqa: E402
from model import (  # noqa: E402
    __version__ as PY_MODEL_VERSION,
    load_panel,
    pooled_corridor,
    project_component_a,
    project_component_b,
    realtime_band,
)

LIPI_FILE = HERE / "gigabtc_v102_gocharting.lipi"
DEFAULT_G4 = 0.244945
C_START_IDX, IDX_2018_12, IDX_2022_11 = 92, 101, 148
TOL_ALGO = 1e-8
TOL_LATEST = 1e-6

# 2026-12 origin reference outputs (standalone default g4 = 0.244945)
REF_2026_12 = {
    1: {"A": 49226.71, "B": 54702.45, "E": 51892.41},
    12: {"A": 66844.07, "B": 102099.99, "E": 82612.22},
    24: {"A": 116279.35, "B": 234729.04, "E": 165209.38},
}


def split_top_level(expr: str):
    """Split expr on top-level ' and ' / ' or ' (outside brackets)."""
    parts, depth, start, idx, n = [], 0, 0, 0, len(expr)
    while idx < n:
        ch = expr[idx]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth == 0:
            m = re.match(r"\s(and|or)\s", expr[idx:])
            if m:
                parts.append(expr[start:idx])
                idx += m.end()
                start = idx
                continue
        idx += 1
    parts.append(expr[start:])
    return parts


def static_checks() -> None:
    raw = LIPI_FILE.read_text(encoding="utf-8")
    code = "\n".join(L.strip_comment(line) for line in raw.split("\n"))
    errs = []

    if not raw.split("\n")[0].startswith("//@lipi=2"):
        errs.append("file must start with //@lipi=2")
    if len(re.findall(r"^\s*indicator\(", code, re.M)) != 1:
        errs.append("exactly one indicator() declaration required")

    forbidden = {
        "request.*": r"\brequest\s*\.",
        "syminfo.tickerid": r"syminfo\s*\.\s*tickerid",
        "array.size": r"\barray\s*\.\s*size\b",
        "Pine var declaration": r"(^|[^\w.])var(ip)?\s+",
        "text.align_*": r"text\s*\.\s*align_",
        "Pine type syntax float[]": r"\b(float|int|bool|string|line)\[\]",
        "plot.style_*": r"\bplot\s*\.\s*style_",
        "Pine table arg text_color/text_halign/text_size": r"\btext_(color|halign|valign|size)\s*=",
        "block comment": r"/\*",
        "switch": r"\bswitch\b",
        "Pine //@version": r"//@version",
    }
    for label, pat in forbidden.items():
        hits = re.findall(pat, code, re.M)
        if hits:
            errs.append("forbidden construct %s: %d occurrence(s)" % (label, len(hits)))

    personal = re.findall(r"(?i)\b(" + "matt" + "hias|sch" + "mid)\b", raw)
    if personal:
        errs.append("personal names found: %s" % personal)
    if "GigaBTC Quantitative Research" not in raw:
        errs.append("author attribution 'GigaBTC Quantitative Research' missing")

    no_str = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
    for op, cl in (("{", "}"), ("(", ")"), ("[", "]")):
        depth, bad = 0, False
        for ch in no_str:
            depth += (ch == op) - (ch == cl)
            if depth < 0:
                bad = True
                break
        if depth != 0 or bad:
            errs.append("unbalanced '%s%s'" % (op, cl))

    for m in re.finditer(r"color\.new\((.*),\s*([0-9.]+)\s*\)", no_str):
        alpha = float(m.group(2))
        if not (0.0 <= alpha <= 1.0):
            errs.append("color.new opacity outside 0..1: " + m.group(0))

    if re.search(r"^\s*for\s+\w+\s*=", code, re.M):
        errs.append("counted 'for i = a to b' loop found (Lipi skips a == b)")
    n_while = len(re.findall(r"L[0-9]*Step\s*=", code))
    n_guard = len(re.findall(r"while\s+\w+L[0-9]*Step\s*>\s*0\s*\?", code))
    if n_while == 0 or n_while != n_guard:
        errs.append("loop conversion incomplete: %d step vars vs %d guarded while loops" % (n_while, n_guard))

    for ln, line in enumerate(code.split("\n"), 1):
        if not re.search(r"\b(and|or)\b", line):
            continue
        parts = split_top_level(line)
        for k in range(1, len(parts)):
            left = " ".join(parts[:k])
            right = parts[k]
            if ("array.get(" in right or "array.set(" in right) and re.search(r"(<|>|<=|>=)", left):
                errs.append("line %d: array access guarded only by non-short-circuiting and/or: %s" % (ln, line.strip()[:90]))
                break

    expected_ver = "v" + PY_MODEL_VERSION
    if ('MODEL_VERSION = "%s"' % expected_ver) not in raw:
        errs.append("MODEL_VERSION mismatch, expected " + expected_ver)

    assert not errs, "Static Lipi v2 checks failed:\n  - " + "\n  - ".join(errs)
    print("[PASS] Static Lipi v2 syntax & hygiene checks (%s): header //@lipi=2, balanced braces, "
          "0 request.*, 0 syminfo.tickerid, 0 array.size, 0 var, 0 text.align_*, 0 switch, opacity 0..1, "
          "Pine-compatible loops (%d), safe and/or guards, MODEL_VERSION = %s, author GigaBTC Quantitative Research"
          % (LIPI_FILE.name, n_guard, expected_ver))


def call(ip, name, args):
    params, body = ip.funcs[name]
    local = L.Env(None)
    for p, v in zip(params, args):
        local[p] = v
    try:
        ip.exec_block(body, local)
    except L.ReturnSignal as r:
        return r.v
    return None


def flat(rows):
    return L.LipiArray([x for row in rows for x in row])


def main() -> None:
    static_checks()
    panel = load_panel()
    prices = [float(v) for v in panel.prices]
    log_prices = [float(v) for v in panel.log_prices]
    ku = panel.last_complete
    cuts = sorted(set(list(range(C_START_IDX, ku - 11, 3)) + [IDX_2018_12, IDX_2022_11]))

    df = pd.read_csv(MODEL_ROOT / "data" / "btc_monthly_panel.csv", parse_dates=["period_start"])
    ip = L.Interp(LIPI_FILE.read_text(encoding="utf-8"))
    for i, r in df.iterrows():
        t = int(r.period_start.replace(tzinfo=dtm.timezone.utc).timestamp() * 1000)
        ip.set_bar(i, time=t, close=float(r.close), open=float(r.close), high=float(r.close), low=float(r.close))
        L.CONSTS["barstate.islast"] = i == len(df) - 1
        ip.run_bar()
    g = ip.glob
    recorded = list(g["mPrices"])
    assert len(recorded) == len(prices) - 1, "monthly tracking recorded %d months, expected %d" % (len(recorded), len(prices) - 1)
    feed_err = max(abs(recorded[i] / prices[i] - 1.0) for i in range(len(recorded)))
    assert feed_err == 0.0, "monthly close tracking differs from panel"
    last_complete_month = panel.period_start.iloc[ku]
    assert (g["curLastY"], g["curLastM"]) == (last_complete_month.year, last_complete_month.month), \
        "latest committed month must be the last complete month"
    print("[PASS] Chart-native monthly tracking: %d completed months committed, max rel diff %.1e, latest origin %d-%02d, "
          "%d benchmark origins stored" % (len(recorded), feed_err, g["curLastY"], g["curLastM"], len(g["benchOrigC"])))

    log_days = list(g["mLogDays"])
    if len(log_days) < len(prices):
        # the incomplete latest month is not committed by the chart feed; use the panel date_last age (as the reference does)
        log_days.append(float(panel.log_days[-1]))

    P, LP, LD = L.LipiArray(prices), L.LipiArray(log_prices), L.LipiArray(log_days)

    max_rel_a = max_rel_b = max_rel_e = 0.0
    py_err_map = {}
    oc, op = [], []
    for c in cuts:
        h = ku - c
        dt = panel.period_start.iloc[c]
        g4_c = panel.m2_cycle_floor(c)
        py_a, _, _ = project_component_a(panel, c, h, g4=g4_c)
        py_b = project_component_b(panel, c, h)
        py_e = 0.5 * (py_a + py_b)
        la = call(ip, "f_projectComponentA", [P, LP, c, h, g4_c])
        lb = call(ip, "f_projectComponentB", [LD, LP, c, dt.year, dt.month, h])[0]
        for k in range(h):
            le = 0.5 * (la[k] + lb[k])
            max_rel_a = max(max_rel_a, abs(math.exp(la[k]) / math.exp(py_a[k]) - 1.0))
            max_rel_b = max(max_rel_b, abs(math.exp(lb[k]) / math.exp(py_b[k]) - 1.0))
            max_rel_e = max(max_rel_e, abs(math.exp(le) / math.exp(py_e[k]) - 1.0))
            py_err_map.setdefault(k + 1, []).append((c, float(panel.log_prices[c + k + 1] - py_e[k])))
        la72 = call(ip, "f_projectComponentA", [P, LP, c, 72, g4_c])
        lb72 = call(ip, "f_projectComponentB", [LD, LP, c, dt.year, dt.month, 72])[0]
        oc.append(c)
        op.append([0.5 * (la72[k] + lb72[k]) for k in range(72)])

    max_q10 = max_q90 = 0.0
    for c in cuts:
        for h in range(1, min(48, ku - c) + 1):
            py_band = realtime_band(py_err_map, c, h)
            li_band = call(ip, "f_realtimeBand", [L.LipiArray(oc), flat(op), LP, c, h])
            if py_band is None or L.is_na(li_band[0]):
                continue
            max_q10 = max(max_q10, abs(li_band[0] - py_band[0]))
            max_q90 = max(max_q90, abs(li_band[3] - py_band[1]))

    py_lo, py_hi, _ = pooled_corridor(py_err_map, max_horizon=24)
    li_lo, li_hi = call(ip, "f_pooledCorridor", [L.LipiArray(oc), flat(op), LP, ku, 24])
    max_pool_q10 = max(abs(li_lo[k] - float(py_lo[k])) for k in range(24))
    max_pool_q90 = max(abs(li_hi[k] - float(py_hi[k])) for k in range(24))

    print("\n=== MODE 1: Lipi v2 algorithm parity (%d origins, 2018-03..2025-09, horizons to 2026-11) ===" % len(cuts))
    print("  Component A max rel error : %.10f%%" % (max_rel_a * 100))
    print("  Component B max rel error : %.10f%%" % (max_rel_b * 100))
    print("  Ensemble E  max rel error : %.10f%%" % (max_rel_e * 100))
    print("  realtime_band max |dq10|  : %.2e log | max |dq90|: %.2e log" % (max_q10, max_q90))
    print("  pooled_corr   max |dq10|  : %.2e log | max |dq90|: %.2e log" % (max_pool_q10, max_pool_q90))
    assert max(max_rel_a, max_rel_b, max_rel_e) <= TOL_ALGO, "Algorithm parity failed!"
    assert max(max_q10, max_q90) <= TOL_ALGO, "realtime_band parity failed!"
    assert max(max_pool_q10, max_pool_q90) <= TOL_ALGO, "pooled_corridor parity failed!"

    print("\n=== MODE 2: Standalone Lipi default mode (g4=0.244945, 24M forward) ===")
    for label, c in [("Last Complete 2026-11", ku), ("Latest Bar 2026-12", panel.n_obs - 1)]:
        dt = panel.period_start.iloc[c]
        py_a, _, _ = project_component_a(panel, c, 24)
        py_b = project_component_b(panel, c, 24)
        py_e = 0.5 * (py_a + py_b)
        la = call(ip, "f_projectComponentA", [P, LP, c, 24, DEFAULT_G4])
        lb = call(ip, "f_projectComponentB", [LD, LP, c, dt.year, dt.month, 24])[0]
        le = [0.5 * (la[k] + lb[k]) for k in range(24)]
        ra = max(abs(math.exp(la[k]) / math.exp(py_a[k]) - 1.0) for k in range(24))
        rb = max(abs(math.exp(lb[k]) / math.exp(py_b[k]) - 1.0) for k in range(24))
        re_ = max(abs(math.exp(le[k]) / math.exp(py_e[k]) - 1.0) for k in range(24))
        print("  [%s] max rel err -> A: %.10f%% | B: %.10f%% | E: %.10f%%" % (label, ra * 100, rb * 100, re_ * 100))
        for h in (1, 12, 24):
            vals = {"A": math.exp(la[h - 1]), "B": math.exp(lb[h - 1]), "E": math.exp(le[h - 1])}
            q10 = math.exp(le[h - 1] + li_lo[h - 1])
            q90 = math.exp(le[h - 1] + li_hi[h - 1])
            print("    +%2dM: A=$%s | B=$%s | E=$%s | [q10=$%s, q90=$%s]" % (
                h, format(vals["A"], ",.2f"), format(vals["B"], ",.2f"), format(vals["E"], ",.2f"),
                format(q10, ",.2f"), format(q90, ",.2f")))
            if label.endswith("2026-12"):
                for key, ref in REF_2026_12[h].items():
                    assert abs(vals[key] - ref) <= 0.011, "2026-12 +%dM %s = %.2f != reference %.2f" % (h, key, vals[key], ref)
        assert max(ra, rb, re_) <= TOL_LATEST, "Latest-bar parity failed for %s!" % label
    print("  [PASS] 2026-12 origin reference values match (A, B, E at +1M/+12M/+24M)")
    print("\n[ALL GOCHARTING LIPI V2 PARITY & RELEASE-GATE CHECKS PASSED]")


if __name__ == "__main__":
    main()
