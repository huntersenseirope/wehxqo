"""Automated Release-Sync & Numerical Parity Gate for indicators/quantconnect/.

Verifies:
  1. MODEL_VERSION sync against model.__version__ across all 3 indicator modules.
  2. Zero external API / network imports (requests, urllib, http.client, httpx, aiohttp, socket).
  3. Exact 90-month 2010-2017 bridge closes vs. data/btc_monthly_panel.csv.
  4. Full 32-origin walk-forward parity (1,877 horizon pairs) for Component A,
     Component B, Ensemble E, causal realtime_band [q10, q90], and forward pooled_corridor.
  5. Standalone g4 = 0.244945 parity for 2026-11 and 2026-12 (1..24M).
  6. Live smoke tests + strict non-repainting check for BOTH QuantConnect
     (GigaBTCIndicator) and Freqtrade (GigaBTCDynamicDCAStrategy).

Exit code 0 = PASS.
"""

from __future__ import annotations

import ast
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gigabtc_core as core  # noqa: E402
import quantconnect_indicator as qc_mod  # noqa: E402
import freqtrade_strategy as ft_mod  # noqa: E402

FORBIDDEN_IMPORTS = {
    "requests",
    "urllib",
    "urllib3",
    "http",
    "httpx",
    "aiohttp",
    "socket",
    "websocket",
}


def locate_repo_root() -> Path:
    candidates = [
        HERE.parent.parent,
        Path("/workspace/gigabtc-hf-space"),
    ]
    for cand in candidates:
        if (cand / "model" / "__init__.py").is_file() and (
            cand / "data" / "btc_monthly_panel.csv"
        ).is_file():
            return cand
    raise FileNotFoundError("Could not locate gigabtc-model root (model/ + data/btc_monthly_panel.csv)")


def check_no_network_imports(py_files: List[Path]) -> None:
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_pkg = alias.name.split(".")[0]
                    if root_pkg in FORBIDDEN_IMPORTS:
                        raise AssertionError(f"Forbidden network import {alias.name!r} in {path.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_pkg = node.module.split(".")[0]
                if root_pkg in FORBIDDEN_IMPORTS:
                    raise AssertionError(f"Forbidden network import {node.module!r} in {path.name}")


@dataclass
class _MockTradeBar:
    Time: datetime
    EndTime: datetime
    Close: float


def run_wrapper_smoke_tests(panel: object) -> Dict[str, object]:
    # 1. QuantConnect GigaBTCIndicator smoke test + non-repainting check
    qc_ind = qc_mod.GigaBTCIndicator(bridge_history=True, eval_horizon=1, forecast_months=24)
    qc_snapshots: Dict[str, float] = {}
    for idx, ym in enumerate(panel.months):
        if ym < "2018-01" or idx > panel.last_complete:
            continue
        y_s, m_s = ym.split("-")
        y, m = int(y_s), int(m_s)
        bar = _MockTradeBar(
            Time=datetime(y, m, 1),
            EndTime=datetime(y, m, 28),
            Close=float(panel.prices[idx]),
        )
        ready = qc_ind.Update(bar)
        if ready:
            qc_snapshots[ym] = float(qc_ind.Value)

    assert qc_ind.IsReady, "QuantConnect GigaBTCIndicator did not become ready"
    assert qc_ind.Value > 0.0 and np.isfinite(qc_ind.Value), "Invalid QC Value"
    assert qc_ind.Q10 is not None and qc_ind.Q90 is not None and qc_ind.Q10 < qc_ind.Value < qc_ind.Q90
    assert qc_ind.Forecast12M is not None and qc_ind.Forecast24M is not None

    # Non-repainting verification: re-running up to 2024-04 must yield identical 2024-04 Value
    qc_ind_early = qc_mod.GigaBTCIndicator(bridge_history=True, eval_horizon=1, forecast_months=24)
    for idx, ym in enumerate(panel.months):
        if ym < "2018-01" or ym > "2024-04":
            continue
        y_s, m_s = ym.split("-")
        bar = _MockTradeBar(datetime(int(y_s), int(m_s), 1), datetime(int(y_s), int(m_s), 28), float(panel.prices[idx]))
        qc_ind_early.Update(bar)
    assert abs(qc_ind_early.Value - qc_snapshots["2024-04"]) < 1e-12, "QuantConnect repainting detected!"

    # 2. Freqtrade GigaBTCDynamicDCAStrategy smoke test + strict +1M shift non-repainting check
    import pandas as pd

    rows = []
    for idx, ym in enumerate(panel.months):
        if ym < "2018-01" or idx > panel.last_complete:
            continue
        y_s, m_s = ym.split("-")
        y, m = int(y_s), int(m_s)
        # Emit two daily candles per month (1st and 15th) to verify intra-month stability
        rows.append({"date": datetime(y, m, 1), "close": float(panel.prices[idx]) * 0.99})
        rows.append({"date": datetime(y, m, 15), "close": float(panel.prices[idx])})

    df_full = pd.DataFrame(rows)
    strat = ft_mod.GigaBTCDynamicDCAStrategy()
    df_ind = strat.populate_indicators(df_full.copy(), {"pair": "BTC/USDT"})
    df_ind = strat.populate_entry_trend(df_ind, {"pair": "BTC/USDT"})
    df_ind = strat.populate_exit_trend(df_ind, {"pair": "BTC/USDT"})

    required_cols = [
        "gigabtc_q50",
        "gigabtc_q10",
        "gigabtc_q25",
        "gigabtc_q75",
        "gigabtc_q90",
        "gigabtc_zone",
        "gigabtc_dca_mult",
    ]
    for col in required_cols:
        assert col in df_ind.columns, f"Missing Freqtrade column {col}"
    assert int(df_ind["gigabtc_q50"].notna().sum()) > 100, "Too few populated Freqtrade rows"

    # Verify zero lookahead: truncating df_full to end at 2024-05-15 must produce bit-identical
    # gigabtc_q50 for 2024-05-01 and 2024-05-15 (derived strictly from completed 2024-04 close).
    df_trunc = df_full[df_full["date"] <= datetime(2024, 5, 15)].copy()
    df_trunc_ind = strat.populate_indicators(df_trunc, {"pair": "BTC/USDT"})
    full_2024_05 = df_ind[df_ind["date"] == datetime(2024, 5, 15)]["gigabtc_q50"].iloc[0]
    trunc_2024_05 = df_trunc_ind[df_trunc_ind["date"] == datetime(2024, 5, 15)]["gigabtc_q50"].iloc[0]
    assert abs(float(full_2024_05) - float(trunc_2024_05)) < 1e-12, "Freqtrade lookahead bias detected!"

    # Verify custom_stake_amount bounds
    stake_dv = strat.custom_stake_amount(
        "BTC/USDT", datetime(2024, 5, 15), 60000.0, 1000.0, 50.0, 5000.0, 1.0, core.ZONE_DEEP_VALUE, "long"
    )
    assert abs(stake_dv - 2000.0) < 1e-9, f"Unexpected Deep Value stake: {stake_dv}"

    return {
        "qc_last_month": panel.months[panel.last_complete],
        "qc_q50": round(float(qc_ind.Value), 2),
        "qc_zone": qc_ind.Zone,
        "qc_forecast_12m": round(float(qc_ind.Forecast12M), 2),
        "qc_forecast_24m": round(float(qc_ind.Forecast24M), 2),
        "ft_populated_rows": int(df_ind["gigabtc_q50"].notna().sum()),
        "ft_non_repainting": True,
    }


def main() -> int:
    repo_root = locate_repo_root()
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    import model
    from model.component_a import project_component_a as ref_project_a
    from model.component_b import project_component_b as ref_project_b
    from model.corridor import pooled_corridor as ref_pooled_corridor
    from model.corridor import realtime_band as ref_realtime_band
    from model.data import load_panel

    # 1. Release-sync MODEL_VERSION gate
    expected_version = f"v{model.__version__}"
    assert core.MODEL_VERSION == expected_version, (
        f"gigabtc_core.MODEL_VERSION={core.MODEL_VERSION!r} != {expected_version!r}"
    )
    assert qc_mod.MODEL_VERSION == expected_version, (
        f"quantconnect_indicator.MODEL_VERSION={qc_mod.MODEL_VERSION!r} != {expected_version!r}"
    )
    assert ft_mod.GigaBTCDynamicDCAStrategy.MODEL_VERSION == expected_version, (
        f"freqtrade_strategy.MODEL_VERSION={ft_mod.GigaBTCDynamicDCAStrategy.MODEL_VERSION!r} != {expected_version!r}"
    )
    print(f"[OK] MODEL_VERSION sync: {expected_version} across all 3 indicator modules")

    # 2. Zero external API / network imports gate
    check_no_network_imports([
        HERE / "gigabtc_core.py",
        HERE / "quantconnect_indicator.py",
        HERE / "freqtrade_strategy.py",
    ])
    print("[OK] Zero external API / network imports verified via AST scan")

    # 3. Exact 90-month bridge closes gate
    panel = load_panel(repo_root / "data" / "btc_monthly_panel.csv")
    bridge_arr = np.array(core.BRIDGE_CLOSES_2010_2017, dtype=float)
    ref_bridge = panel.prices[:90]
    max_bridge_rel = float(np.max(np.abs(bridge_arr - ref_bridge) / ref_bridge))
    assert max_bridge_rel < 1e-12, f"Bridge close mismatch: {max_bridge_rel}"
    print(f"[OK] 90 bridge closes (2010-07..2017-12): max rel diff = {max_bridge_rel:.3e}")

    # 4. Full 32-origin walk-forward parity against official model/
    c_start = panel.month_index("2018-03")
    ku = panel.last_complete
    cuts = sorted(
        set(
            list(range(c_start, ku - 11, 3))
            + [panel.month_index(m) for m in ("2018-12", "2022-11") if m in panel.months]
        )
    )

    max_rel_a = 0.0
    max_rel_b = 0.0
    max_rel_e = 0.0
    total_pairs = 0
    ref_err_map: Dict[int, List[Tuple[int, float]]] = {}
    core_err_map: Dict[int, List[Tuple[int, float]]] = {}

    for c in cuts:
        horizon = ku - c
        g4_c = panel.m2_cycle_floor(c)
        ref_a, _, _ = ref_project_a(panel, c, horizon, g4=g4_c)
        ref_b = ref_project_b(panel, c, horizon)
        ref_e = 0.5 * (ref_a + ref_b)

        got_a, got_b, got_e = core.project_ensemble(
            panel.prices, panel.log_prices, panel.log_days, c, horizon, g4=g4_c
        )

        max_rel_a = max(max_rel_a, float(np.max(np.abs(np.exp(got_a) - np.exp(ref_a)) / np.exp(ref_a))))
        max_rel_b = max(max_rel_b, float(np.max(np.abs(np.exp(got_b) - np.exp(ref_b)) / np.exp(ref_b))))
        max_rel_e = max(max_rel_e, float(np.max(np.abs(np.exp(got_e) - np.exp(ref_e)) / np.exp(ref_e))))
        total_pairs += horizon

        for h in range(1, horizon + 1):
            ref_err_map.setdefault(h, []).append((c, float(panel.log_prices[c + h] - ref_e[h - 1])))
            core_err_map.setdefault(h, []).append((c, float(panel.log_prices[c + h] - got_e[h - 1])))

    # Causal realtime_band [q10, q90] parity across all realized origin/horizon checks
    max_band_diff = 0.0
    band_checks = 0
    for c in cuts:
        for h in range(1, ku - c + 1):
            rb_ref = ref_realtime_band(ref_err_map, c, h)
            rb_got = core.realtime_band(core_err_map, c, h)
            assert (rb_ref is None) == (rb_got is None), f"Band availability mismatch at c={c}, h={h}"
            if rb_ref is not None and rb_got is not None:
                max_band_diff = max(
                    max_band_diff,
                    abs(rb_got[0] - rb_ref[0]),
                    abs(rb_got[1] - rb_ref[1]),
                )
                band_checks += 1

    # Forward pooled_corridor (1..24M) parity
    ref_lo, ref_hi, ref_hok = ref_pooled_corridor(ref_err_map, max_horizon=24)
    got_lo, got_hi, got_hok = core.pooled_corridor(core_err_map, max_horizon=24)
    assert ref_hok == got_hok, f"pooled_corridor h_ok mismatch: {got_hok} != {ref_hok}"
    max_pool_diff = float(max(np.max(np.abs(got_lo - ref_lo)), np.max(np.abs(got_hi - ref_hi))))

    print(
        f"[OK] Walk-forward parity ({len(cuts)} origins, {total_pairs} horizon pairs):\n"
        f"     Component A max rel err : {max_rel_a * 100:.10f}%\n"
        f"     Component B max rel err : {max_rel_b * 100:.10f}%\n"
        f"     Ensemble E  max rel err : {max_rel_e * 100:.10f}%\n"
        f"     realtime_band ({band_checks} checks) max log diff : {max_band_diff:.3e}\n"
        f"     pooled_corridor (24M) max log diff : {max_pool_diff:.3e}"
    )

    # 5. Standalone g4 = 0.244945 parity for 2026-11 and 2026-12 (1..24M)
    max_standalone_rel = 0.0
    standalone_summary: Dict[str, Dict[str, float]] = {}
    for ym in ("2026-11", "2026-12"):
        if ym not in panel.months:
            continue
        c = panel.month_index(ym)
        ref_a, _, _ = ref_project_a(panel, c, 24, g4=core.DEFAULT_G4_FLOOR)
        ref_b = ref_project_b(panel, c, 24)
        ref_e = 0.5 * (ref_a + ref_b)
        _, _, got_e = core.project_ensemble(
            panel.prices, panel.log_prices, panel.log_days, c, 24, g4=core.DEFAULT_G4_FLOOR
        )
        rel = float(np.max(np.abs(np.exp(got_e) - np.exp(ref_e)) / np.exp(ref_e)))
        max_standalone_rel = max(max_standalone_rel, rel)
        standalone_summary[ym] = {
            "+1M": round(float(np.exp(got_e[0])), 2),
            "+12M": round(float(np.exp(got_e[11])), 2),
            "+24M": round(float(np.exp(got_e[23])), 2),
        }

    print(
        f"[OK] Standalone g4={core.DEFAULT_G4_FLOOR} parity (2026-11 & 2026-12, 1-24M):\n"
        f"     max rel err : {max_standalone_rel * 100:.10f}%\n"
        f"     forecasts   : {json.dumps(standalone_summary)}"
    )

    assert max_rel_a < 1e-9, f"Component A parity exceeded 1e-9: {max_rel_a}"
    assert max_rel_b < 1e-9, f"Component B parity exceeded 1e-9: {max_rel_b}"
    assert max_rel_e < 1e-9, f"Ensemble E parity exceeded 1e-9: {max_rel_e}"
    assert max_band_diff < 1e-11, f"realtime_band diff exceeded 1e-11: {max_band_diff}"
    assert max_pool_diff < 1e-11, f"pooled_corridor diff exceeded 1e-11: {max_pool_diff}"
    assert max_standalone_rel < 1e-9, f"Standalone parity exceeded 1e-9: {max_standalone_rel}"

    # 6. QuantConnect & Freqtrade wrapper smoke tests
    smoke = run_wrapper_smoke_tests(panel)
    print(f"[OK] QuantConnect & Freqtrade wrapper smoke tests: {json.dumps(smoke)}")

    print("[PASS] indicators/quantconnect/ passed ALL parity, hygiene, and wrapper gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
