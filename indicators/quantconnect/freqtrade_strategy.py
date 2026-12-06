# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""GigaBTC v1.02 — Freqtrade IStrategy Plugin (Non-Repainting Dynamic DCA).

Drop ``gigabtc_core.py`` and ``freqtrade_strategy.py`` into Freqtrade's
``user_data/strategies/`` directory. Strictly aggregates completed calendar-month
closes and shifts the valuation corridor by +1 calendar month so backtesting,
hyperopt, dry-run, and live trading have ZERO lookahead bias.

Falls back cleanly when ``freqtrade`` is not installed locally so
``verify_parity.py`` can run a full synthetic DataFrame smoke test.

Author:  GigaBTC Quantitative Research
License: MIT
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

try:
    from freqtrade.persistence import Trade  # type: ignore[import-not-found]
    from freqtrade.strategy import IStrategy  # type: ignore[import-not-found]
    _HAS_FREQTRADE = True
except ImportError:
    _HAS_FREQTRADE = False

    class Trade:  # type: ignore[no-redef]
        """Minimal local stub when freqtrade is not installed."""
        pass

    class IStrategy:  # type: ignore[no-redef]
        """Minimal local stub when freqtrade is not installed."""
        INTERFACE_VERSION = 3

        def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
            self.config = config or {}

try:
    from .gigabtc_core import (
        DEFAULT_G4_FLOOR,
        MODEL_VERSION,
        ZONE_ACCUMULATE,
        ZONE_DCA_MULTIPLIERS,
        ZONE_DEEP_VALUE,
        ZONE_FAIR_VALUE,
        ZONE_OVERHEATED,
        GigaBTCEngine,
    )
except ImportError:
    from gigabtc_core import (  # type: ignore[no-redef]
        DEFAULT_G4_FLOOR,
        MODEL_VERSION,
        ZONE_ACCUMULATE,
        ZONE_DCA_MULTIPLIERS,
        ZONE_DEEP_VALUE,
        ZONE_FAIR_VALUE,
        ZONE_OVERHEATED,
        GigaBTCEngine,
    )


def _next_ym(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


class GigaBTCDynamicDCAStrategy(IStrategy):
    """Freqtrade strategy powered by GigaBTC v1.02 non-parametric valuation zones.

    - Strictly non-repainting: every daily candle in month M reads ONLY the
      GigaBTC v1.02 corridor computed from completed calendar month (M - 1).
    - Populates: ``gigabtc_q50``, ``gigabtc_q10``, ``gigabtc_q25``, ``gigabtc_q75``,
      ``gigabtc_q90``, ``gigabtc_zone``, and ``gigabtc_dca_mult``.
    - Enters on ``Deep Value`` / ``Accumulate`` (or below ``q50``), scales stake
      via ``custom_stake_amount`` and ``adjust_trade_position``, and exits on
      ``Overheated`` (``close > q90``).
    """

    INTERFACE_VERSION = 3
    MODEL_VERSION = MODEL_VERSION

    timeframe = "1d"
    can_short = False
    process_only_new_candles = True
    startup_candle_count = 60
    position_adjustment_enable = True
    max_entry_position_adjustment = 4

    # Wide structural ROI & protective stoploss (cycle-horizon DCA)
    minimal_roi = {"0": 10.0}
    stoploss = -0.99

    # GigaBTC v1.02 model parameters
    g4_floor: float = DEFAULT_G4_FLOOR
    bridge_history: bool = True
    eval_horizon: int = 1
    forecast_months: int = 24

    def populate_indicators(self, dataframe: Any, metadata: Dict[str, Any]) -> Any:
        """Attach non-repainting GigaBTC v1.02 corridor columns to a Freqtrade DataFrame."""
        n = len(dataframe)
        q50 = np.full(n, np.nan, dtype=float)
        q10 = np.full(n, np.nan, dtype=float)
        q25 = np.full(n, np.nan, dtype=float)
        q75 = np.full(n, np.nan, dtype=float)
        q90 = np.full(n, np.nan, dtype=float)
        dca_mult = np.full(n, 1.0, dtype=float)
        zones = [ZONE_FAIR_VALUE] * n

        if n == 0:
            dataframe["gigabtc_q50"] = q50
            dataframe["gigabtc_q10"] = q10
            dataframe["gigabtc_q25"] = q25
            dataframe["gigabtc_q75"] = q75
            dataframe["gigabtc_q90"] = q90
            dataframe["gigabtc_zone"] = zones
            dataframe["gigabtc_dca_mult"] = dca_mult
            return dataframe

        dates = dataframe["date"].tolist()
        closes = dataframe["close"].astype(float).to_numpy()

        # Collect last observed close per (year, month) in chronological order
        month_order: list[tuple[int, int]] = []
        month_close: Dict[tuple[int, int], float] = {}
        row_ym: list[tuple[int, int]] = []
        for dt, cl in zip(dates, closes):
            ym = (int(dt.year), int(dt.month))
            row_ym.append(ym)
            if ym not in month_close:
                month_order.append(ym)
            month_close[ym] = float(cl)

        # Strictly completed calendar months: drop the final (potentially still-forming) month
        # when mapping onto future candles by shifting every completed month (y, m) -> next_ym(y, m).
        engine = GigaBTCEngine(
            g4_floor=self.g4_floor,
            bridge_history=self.bridge_history,
            eval_horizon=self.eval_horizon,
            forecast_months=self.forecast_months,
        )

        # Map each *active* month (y_next, m_next) strictly to results computed from completed (y, m)
        shifted_results: Dict[tuple[int, int], Any] = {}
        for ym in month_order[:-1]:
            res = engine.update_month(ym[0], ym[1], month_close[ym])
            shifted_results[_next_ym(ym[0], ym[1])] = res

        for i, ym in enumerate(row_ym):
            res = shifted_results.get(ym)
            if res is None or not res.ready:
                continue
            q50[i] = res.ensemble_q50 if res.ensemble_q50 is not None else np.nan
            q10[i] = res.q10 if res.q10 is not None else np.nan
            q25[i] = res.q25 if res.q25 is not None else np.nan
            q75[i] = res.q75 if res.q75 is not None else np.nan
            q90[i] = res.q90 if res.q90 is not None else np.nan
            zones[i] = res.zone
            dca_mult[i] = res.dca_multiplier

        dataframe["gigabtc_q50"] = q50
        dataframe["gigabtc_q10"] = q10
        dataframe["gigabtc_q25"] = q25
        dataframe["gigabtc_q75"] = q75
        dataframe["gigabtc_q90"] = q90
        dataframe["gigabtc_zone"] = zones
        dataframe["gigabtc_dca_mult"] = dca_mult
        return dataframe

    def populate_entry_trend(self, dataframe: Any, metadata: Dict[str, Any]) -> Any:
        """Enter long when price is in Deep Value or Accumulate (or below q50 Fair Value)."""
        cond = (
            dataframe["gigabtc_q50"].notna()
            & (
                dataframe["gigabtc_zone"].isin([ZONE_DEEP_VALUE, ZONE_ACCUMULATE])
                | (dataframe["close"] < dataframe["gigabtc_q50"])
            )
        )
        dataframe.loc[cond, "enter_long"] = 1
        dataframe.loc[cond, "enter_tag"] = dataframe.loc[cond, "gigabtc_zone"]
        return dataframe

    def populate_exit_trend(self, dataframe: Any, metadata: Dict[str, Any]) -> Any:
        """Take profit when price closes in the Overheated zone (> q90)."""
        cond = (
            dataframe["gigabtc_q90"].notna()
            & ((dataframe["gigabtc_zone"] == ZONE_OVERHEATED) | (dataframe["close"] > dataframe["gigabtc_q90"]))
        )
        dataframe.loc[cond, "exit_long"] = 1
        dataframe.loc[cond, "exit_tag"] = "gigabtc_overheated_q90"
        return dataframe

    def custom_stake_amount(
        self,
        pair: str,
        current_time: datetime,
        current_rate: float,
        proposed_stake: float,
        min_stake: Optional[float],
        max_stake: float,
        leverage: float,
        entry_tag: Optional[str],
        side: str,
        **kwargs: Any,
    ) -> float:
        """Scale initial stake by the 5-tier Dynamic DCA multiplier."""
        mult = ZONE_DCA_MULTIPLIERS.get(entry_tag or ZONE_FAIR_VALUE, 1.0)
        stake = proposed_stake * mult
        if min_stake is not None:
            stake = max(stake, min_stake)
        return float(min(stake, max_stake))

    def adjust_trade_position(
        self,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        min_stake: Optional[float],
        max_stake: float,
        current_entry_rate: float,
        current_exit_rate: float,
        current_entry_profit: float,
        current_exit_profit: float,
        **kwargs: Any,
    ) -> Optional[float]:
        """Add a Dynamic DCA tranche if price drops further into Deep Value (< q10)."""
        if not hasattr(self, "dp") or self.dp is None:
            return None
        dataframe, _ = self.dp.get_analyzed_dataframe(trade.pair, self.timeframe)
        if dataframe is None or len(dataframe) == 0:
            return None
        last = dataframe.iloc[-1]
        if last.get("gigabtc_zone") == ZONE_DEEP_VALUE and current_profit <= -0.10:
            add_stake = float(trade.stake_amount) * 0.5
            if min_stake is not None and add_stake < min_stake:
                return None
            return float(min(add_stake, max_stake))
        return None
