#!/usr/bin/env python3
"""Parity & Hygiene Verification Gate for GigaBTC_v102.mq5 (MetaTrader 5).

Extracts the verbatim MQL5 mathematical core from GigaBTC_v102.mq5, compiles
and executes it as native ISO C99 via gcc (-O2 -Wall -Wextra -Werror -lm),
and verifies exact numerical parity against the Python v1.02 reference model
across:
  1. All 32 walk-forward origins (1,326 horizon pairs) — Component A, B, Ensemble E
  2. Causal realtime_band [q10, q90] and forward pooled_corridor (1-24M)
  3. Standalone g4 = 0.244945 at 2026-11 and 2026-12 (1-24M)
  4. Static MQL5 hygiene, buffer/plot integrity, and release-version lockstep.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

HERE = Path(__file__).resolve().parent
MQ5_PATH = HERE / "GigaBTC_v102.mq5"


def _find_repo_root() -> Path:
    """Locate repo root containing model/ and data/btc_monthly_panel.csv."""
    candidates = [
        HERE.parent.parent,                   # indicators/mql5/ inside gigabtc-model repo
        HERE.parent,
        Path("/workspace/gigabtc-hf-space"),  # local workspace reference
    ]
    for cand in candidates:
        if (cand / "model" / "__init__.py").is_file() and (
            cand / "data" / "btc_monthly_panel.csv"
        ).is_file():
            return cand
    raise FileNotFoundError(
        "Could not locate model/ and data/btc_monthly_panel.csv in parent dirs or /workspace/gigabtc-hf-space"
    )


REPO_ROOT = _find_repo_root()
sys.path.insert(0, str(REPO_ROOT))

import model as gigabtc_model  # noqa: E402
from model.component_a import project_component_a  # noqa: E402
from model.component_b import project_component_b  # noqa: E402
from model.corridor import pooled_corridor, realtime_band  # noqa: E402
from model.data import load_panel  # noqa: E402


def _strip_comments_and_strings(src: str) -> str:
    """Single-pass removal of comments and string/char literals (preserves URLs in strings)."""
    pattern = re.compile(
        r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|/\*.*?\*/|//[^\n]*',
        flags=re.S,
    )
    return pattern.sub(lambda m: '""' if m.group(0).startswith('"') else ("''" if m.group(0).startswith("'") else ""), src)


def run_static_checks(src: str, panel) -> None:
    """Verify MQL5 CodeBase hygiene, buffer/plot count, seed data, and release sync."""
    py_ver = gigabtc_model.__version__
    expected_prop_ver = py_ver
    expected_define_ver = f"v{py_ver}"

    m_prop = re.search(r'#property\s+version\s+"([^"]+)"', src)
    assert m_prop and m_prop.group(1) == expected_prop_ver, (
        f"#property version mismatch: got {m_prop.group(1) if m_prop else None}, expected {expected_prop_ver}"
    )

    m_def = re.search(r'#define\s+MODEL_VERSION\s+"([^"]+)"', src)
    assert m_def and m_def.group(1) == expected_define_ver, (
        f"#define MODEL_VERSION mismatch: got {m_def.group(1) if m_def else None}, expected {expected_define_ver}"
    )

    assert '#property copyright   "GigaBTC Quantitative Research"' in src
    assert '#property link        "https://gigabtc.app"' in src
    assert "#property indicator_chart_window" in src
    assert "#property indicator_buffers 7" in src
    assert "#property indicator_plots   7" in src

    for idx in range(7):
        assert f"SetIndexBuffer({idx}," in src, f"Missing SetIndexBuffer({idx}, ...)"

    # Zero external network / DLL / deprecated MQL4 APIs
    forbidden = [
        r"\bWebRequest\b",
        r"\bSocketCreate\b",
        r"#import\b",
        r"\bIndicatorBuffers\b",
        r"\biClose\s*\(",
        r"\biTime\s*\(",
        r"\bint\s+init\s*\(",
        r"\bint\s+deinit\s*\(",
        r"\bint\s+start\s*\(",
    ]
    cleaned = _strip_comments_and_strings(src)
    for pat in forbidden:
        assert not re.search(pat, cleaned), f"Forbidden MQL4/network/DLL pattern found: {pat}"

    # Required MQL5 lifecycle & cleanup
    assert re.search(r"\bint\s+OnInit\s*\(", cleaned), "Missing OnInit()"
    assert re.search(r"\bvoid\s+OnDeinit\s*\(", cleaned), "Missing OnDeinit()"
    assert re.search(r"\bint\s+OnCalculate\s*\(", cleaned), "Missing OnCalculate()"
    assert "ObjectsDeleteAll(0, GB_OBJ_PREFIX)" in src, "Missing ObjectsDeleteAll cleanup in OnDeinit"

    # Balanced delimiters
    for open_ch, close_ch in (("{", "}"), ("(", ")"), ("[", "]")):
        depth = 0
        for ch in cleaned:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                assert depth >= 0, f"Unbalanced delimiter {open_ch}{close_ch}"
        assert depth == 0, f"Unclosed delimiter {open_ch}{close_ch} (depth={depth})"

    # Verify 90 pre-listing bridge closes (2010-07..2017-12) against panel CSV
    m_seed = re.search(
        r"const\s+double\s+GB_SEED_CLOSES\[GB_SEED_COUNT\]\s*=\s*\{([^}]+)\}",
        src,
        flags=re.S,
    )
    assert m_seed, "Could not locate GB_SEED_CLOSES array"
    seed_vals = [float(x.strip()) for x in m_seed.group(1).split(",") if x.strip()]
    assert len(seed_vals) == 90, f"Expected 90 seed closes, got {len(seed_vals)}"
    max_seed_err = 0.0
    for i, sv in enumerate(seed_vals):
        ref = float(panel.prices[i])
        rel = abs(sv - ref) / ref
        max_seed_err = max(max_seed_err, rel)
    assert max_seed_err < 1e-8, f"Bridge history mismatch: max_rel_err={max_seed_err:.3e}"

    print(
        f"[OK] Static MQL5 hygiene & release lockstep passed "
        f"(version={expected_prop_ver}, MODEL_VERSION={expected_define_ver}, "
        f"7 buffers/plots, 0 external APIs/DLLs, 90 bridge closes max_rel_err={max_seed_err:.2e})"
    )


def compile_mql5_math_core(src: str, tmpdir: Path) -> Path:
    """Extract verbatim math core from GigaBTC_v102.mq5 and compile with gcc."""
    compiler = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not compiler:
        raise RuntimeError("No C compiler (gcc/cc/clang) found on PATH for compiled parity test.")

    m_core = re.search(
        r"// >>> GIGABTC_MATH_CORE_BEGIN(.*?)// <<< GIGABTC_MATH_CORE_END",
        src,
        flags=re.S,
    )
    assert m_core, "Could not find GIGABTC_MATH_CORE_BEGIN / END markers in GigaBTC_v102.mq5"
    core = m_core.group(1)

    # MQL5 array reference syntax (type &name[]) -> ISO C99 array parameter (type name[])
    core_c = re.sub(r"(\b(?:int|double|bool)\s*)&(\w+\[\])", r"\1\2", core)

    harness_c = r"""
#include <float.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

#define EMPTY_VALUE DBL_MAX
#define MathLog     log
#define MathExp     exp
#define MathAbs     fabs
#define MathFloor   floor
#define MathSqrt    sqrt
#define MathPow     pow

""" + core_c + r"""

static int    g_origC[GB_MAX_ORIGINS];
static double g_origPreds[GB_MAX_ORIGINS * GB_CORR_MAX_H];
static double g_errScratch[GB_MAX_ORIGINS * GB_CORR_MAX_H];

int main(void)
{
   int nPrices = 0;
   if(scanf("%d", &nPrices) != 1 || nPrices <= 0 || nPrices > GB_MAX_MONTHS)
      return 2;

   double prices[GB_MAX_MONTHS];
   double logPrices[GB_MAX_MONTHS];
   double logDays[GB_MAX_MONTHS];
   for(int i = 0; i < nPrices; i++)
   {
      if(scanf("%lf %lf %lf", &prices[i], &logPrices[i], &logDays[i]) != 3)
         return 3;
   }

   int nTasks = 0;
   if(scanf("%d", &nTasks) != 1)
      return 4;

   int nBench = 0;
   double pA[GB_MAX_H];
   double pB[GB_MAX_H];
   double pE[GB_MAX_H];

   for(int ti = 0; ti < nTasks; ti++)
   {
      int mode = 0, c = 0, horizon = 0, addBench = 0;
      double g4 = 0.0;
      if(scanf("%d %d %d %d %lf", &mode, &c, &horizon, &addBench, &g4) != 5)
         return 5;

      if(mode == 1)
      {
         GB_ProjectComponentA(prices, logPrices, nPrices, c, horizon, g4, pA);
         GB_ProjectComponentB(logDays, logPrices, c, horizon, pB);
         for(int h = 0; h < horizon; h++)
            pE[h] = 0.5 * (pA[h] + pB[h]);

         if(addBench && nBench < GB_MAX_ORIGINS)
         {
            g_origC[nBench] = c;
            int base = nBench * GB_CORR_MAX_H;
            for(int h = 0; h < GB_CORR_MAX_H; h++)
               g_origPreds[base + h] = (h < horizon) ? pE[h] : EMPTY_VALUE;
            nBench++;
         }

         printf("PROJ %d %d", c, horizon);
         for(int h = 0; h < horizon; h++)
            printf(" %.17g %.17g %.17g", pA[h], pB[h], pE[h]);
         printf("\n");
      }
      else if(mode == 2)
      {
         double outQ[4];
         bool ok = GB_RealtimeBand(
            g_origC, nBench, g_origPreds, logPrices, nPrices, c, horizon, g_errScratch, outQ
         );
         if(ok)
            printf("BAND %d %d 1 %.17g %.17g\n", c, horizon, outQ[0], outQ[3]);
         else
            printf("BAND %d %d 0 0 0\n", c, horizon);
      }
      else if(mode == 3)
      {
         double outLo[GB_MAX_H], outHi[GB_MAX_H];
         GB_PooledCorridor(
            g_origC, nBench, g_origPreds, logPrices, nPrices, c, horizon, g_errScratch, outLo, outHi
         );
         printf("POOL %d %d", c, horizon);
         for(int h = 0; h < horizon; h++)
            printf(" %.17g %.17g", outLo[h], outHi[h]);
         printf("\n");
      }
   }
   return 0;
}
"""

    c_file = tmpdir / "mql5_parity_harness.c"
    bin_file = tmpdir / "mql5_parity_harness"
    c_file.write_text(harness_c, encoding="utf-8")

    cmd = [compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", str(c_file), "-lm", "-o", str(bin_file)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Compilation failed:\n{proc.stderr}")
    print(f"[OK] Compiled verbatim MQL5 math core with {Path(compiler).name} (-std=c99 -O2 -Wall -Wextra -Werror)")
    return bin_file


def main() -> int:
    panel = load_panel(REPO_ROOT / "data" / "btc_monthly_panel.csv")
    src = MQ5_PATH.read_text(encoding="utf-8")

    run_static_checks(src, panel)

    c_start = panel.month_index("2018-03")
    ku = panel.last_complete
    cuts = sorted(
        set(
            list(range(c_start, ku - 11, 3))
            + [panel.month_index(m) for m in ("2018-12", "2022-11") if m in panel.months]
        )
    )

    standalone_g4 = 0.244945
    standalone_months = [m for m in ("2026-11", "2026-12") if m in panel.months]

    lines: List[str] = [str(panel.n_obs)]
    for i in range(panel.n_obs):
        lines.append(f"{panel.prices[i]:.17g} {panel.log_prices[i]:.17g} {panel.log_days[i]:.17g}")

    tasks: List[Tuple[int, int, int, int, float]] = []
    for c in cuts:
        horizon = ku - c
        g4_c = panel.m2_cycle_floor(c)
        tasks.append((1, c, horizon, 1, g4_c))
    band_queries: List[Tuple[int, int]] = []
    for c in cuts:
        horizon = ku - c
        for h in range(1, min(horizon, 72) + 1):
            tasks.append((2, c, h, 0, 0.0))
            band_queries.append((c, h))
    tasks.append((3, ku, 24, 0, 0.0))
    for ym in standalone_months:
        c_idx = panel.month_index(ym)
        tasks.append((1, c_idx, 24, 0, standalone_g4))

    lines.append(str(len(tasks)))
    for t in tasks:
        lines.append(f"{t[0]} {t[1]} {t[2]} {t[3]} {t[4]:.17g}")
    stdin_payload = "\n".join(lines) + "\n"

    with tempfile.TemporaryDirectory() as td:
        bin_path = compile_mql5_math_core(src, Path(td))
        proc = subprocess.run(
            [str(bin_path)],
            input=stdin_payload,
            capture_output=True,
            text=True,
            check=True,
        )

    out_lines = proc.stdout.strip().splitlines()
    assert len(out_lines) == len(tasks), f"Output line count mismatch: {len(out_lines)} vs {len(tasks)}"

    py_err_map: Dict[int, List[Tuple[int, float]]] = {}
    max_rel_a = 0.0
    max_rel_b = 0.0
    max_rel_e = 0.0
    total_pairs = 0

    idx_out = 0
    for c in cuts:
        horizon = ku - c
        py_a, _, _ = project_component_a(panel, c, horizon)
        py_b = project_component_b(panel, c, horizon)
        py_e = 0.5 * (py_a + py_b)

        for h in range(1, horizon + 1):
            py_err_map.setdefault(h, []).append((c, float(panel.log_prices[c + h] - py_e[h - 1])))

        toks = out_lines[idx_out].split()
        idx_out += 1
        assert toks[0] == "PROJ" and int(toks[1]) == c and int(toks[2]) == horizon
        vals = [float(x) for x in toks[3:]]
        for h in range(horizon):
            ma, mb, me = vals[3 * h], vals[3 * h + 1], vals[3 * h + 2]
            ra = abs(math.exp(ma) - math.exp(py_a[h])) / math.exp(py_a[h])
            rb = abs(math.exp(mb) - math.exp(py_b[h])) / math.exp(py_b[h])
            re_ = abs(math.exp(me) - math.exp(py_e[h])) / math.exp(py_e[h])
            max_rel_a = max(max_rel_a, ra)
            max_rel_b = max(max_rel_b, rb)
            max_rel_e = max(max_rel_e, re_)
            total_pairs += 1

    max_band_diff = 0.0
    band_checked = 0
    for c, h in band_queries:
        toks = out_lines[idx_out].split()
        idx_out += 1
        assert toks[0] == "BAND" and int(toks[1]) == c and int(toks[2]) == h
        c_ok = int(toks[3]) == 1
        py_band = realtime_band(py_err_map, c, h)
        assert c_ok == (py_band is not None), f"Band availability mismatch at c={c}, h={h}"
        if py_band is not None:
            c_q10, c_q90 = float(toks[4]), float(toks[5])
            max_band_diff = max(max_band_diff, abs(c_q10 - py_band[0]), abs(c_q90 - py_band[1]))
            band_checked += 1

    toks = out_lines[idx_out].split()
    idx_out += 1
    assert toks[0] == "POOL"
    pool_vals = [float(x) for x in toks[3:]]
    py_lo, py_hi, _ = pooled_corridor(py_err_map, max_horizon=24)
    max_pool_diff = 0.0
    for h in range(24):
        c_lo, c_hi = pool_vals[2 * h], pool_vals[2 * h + 1]
        max_pool_diff = max(max_pool_diff, abs(c_lo - py_lo[h]), abs(c_hi - py_hi[h]))

    standalone_summary = {}
    max_standalone_rel = 0.0
    for ym in standalone_months:
        c_idx = panel.month_index(ym)
        py_a, _, _ = project_component_a(panel, c_idx, 24, g4=standalone_g4)
        py_b = project_component_b(panel, c_idx, 24)
        py_e = 0.5 * (py_a + py_b)

        toks = out_lines[idx_out].split()
        idx_out += 1
        assert toks[0] == "PROJ" and int(toks[1]) == c_idx and int(toks[2]) == 24
        vals = [float(x) for x in toks[3:]]
        for h in range(24):
            me = vals[3 * h + 2]
            rel = abs(math.exp(me) - math.exp(py_e[h])) / math.exp(py_e[h])
            max_standalone_rel = max(max_standalone_rel, rel)

        standalone_summary[ym] = {
            "+1M": round(math.exp(vals[3 * 0 + 2]), 2),
            "+12M": round(math.exp(vals[3 * 11 + 2]), 2),
            "+24M": round(math.exp(vals[3 * 23 + 2]), 2),
        }

    print(
        f"[OK] Walk-forward parity ({len(cuts)} origins, {total_pairs} horizon pairs):\n"
        f"     Component A max rel err : {max_rel_a * 100:.10f}%\n"
        f"     Component B max rel err : {max_rel_b * 100:.10f}%\n"
        f"     Ensemble E  max rel err : {max_rel_e * 100:.10f}%\n"
        f"     realtime_band ({band_checked} checks) max abs log diff : {max_band_diff:.3e}\n"
        f"     pooled_corridor (1-24M) max abs log diff            : {max_pool_diff:.3e}"
    )
    print(
        f"[OK] Standalone g4={standalone_g4} parity ({', '.join(standalone_months)}, 1-24M):\n"
        f"     max rel err : {max_standalone_rel * 100:.10f}%\n"
        f"     forecasts   : {json.dumps(standalone_summary)}"
    )

    assert max_rel_a < 1e-9, f"Component A parity exceeded 1e-9: {max_rel_a}"
    assert max_rel_b < 1e-9, f"Component B parity exceeded 1e-9: {max_rel_b}"
    assert max_rel_e < 1e-9, f"Ensemble E parity exceeded 1e-9: {max_rel_e}"
    assert max_band_diff < 1e-10, f"realtime_band diff exceeded 1e-10: {max_band_diff}"
    assert max_pool_diff < 1e-10, f"pooled_corridor diff exceeded 1e-10: {max_pool_diff}"
    assert max_standalone_rel < 1e-9, f"Standalone parity exceeded 1e-9: {max_standalone_rel}"

    print("[PASS] GigaBTC_v102.mq5 passed ALL compiled parity and hygiene gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
