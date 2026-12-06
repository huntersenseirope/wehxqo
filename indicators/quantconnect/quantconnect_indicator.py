# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""GigaBTC v1.02 — QuantConnect (LEAN) Custom Indicator & Dynamic DCA Algorithm.

Ready to paste directly into QuantConnect Cloud or LEAN CLI projects alongside
``gigabtc_core.py``. Falls back cleanly when ``AlgorithmImports`` is absent so
local unit tests and ``verify_parity.py`` can import and verify it without LEAN.

Author:  GigaBTC Quantitative Research
License: MIT
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

try:
    from AlgorithmImports import *  # type: ignore[import-not-found]
    _HAS_LEAN = True
except ImportError:
    _HAS_LEAN = False

    class PythonIndicator:  # type: ignore[no-redef]
        """Minimal local stub when QuantConnect LEAN is not installed."""

        def __init__(self) -> None:
            self.Name: str = ""
            self.Time: datetime = datetime.min
            self.Value: float = 0.0

    class QCAlgorithm:  # type: ignore[no-redef]
        """Minimal local stub when QuantConnect LEAN is not installed."""
        pass

try:
    from .gigabtc_core import (
        DEFAULT_G4_FLOOR,
        MODEL_VERSION,
        ZONE_DCA_MULTIPLIERS,
        ZONE_OVERHEATED,
        GigaBTCEngine,
        GigaBTCResult,
    )
except ImportError:
    from gigabtc_core import (  # type: ignore[no-redef]
        DEFAULT_G4_FLOOR,
        MODEL_VERSION,
        ZONE_DCA_MULTIPLIERS,
        ZONE_OVERHEATED,
        GigaBTCEngine,
        GigaBTCResult,
    )


class GigaBTCIndicator(PythonIndicator):
    """Non-repainting QuantConnect PythonIndicator for GigaBTC v1.02.

    Feed completed monthly ``TradeBar`` / ``IndicatorDataPoint`` bars (e.g. via
    ``TradeBarConsolidator(Calendar.Monthly)``). ``Value`` tracks the causal
    Ensemble E Fair Value median (``q50`` in USD); full corridor bounds and
    valuation zone are exposed as attributes.
    """

    def __init__(
        self,
        name: str = "GigaBTC_v102",
        g4_floor: float = DEFAULT_G4_FLOOR,
        bridge_history: bool = True,
        eval_horizon: int = 1,
        forecast_months: int = 24,
    ) -> None:
        super().__init__()
        self.Name = name
        self.Time = datetime.min
        self.Value = 0.0
        self.ModelVersion = MODEL_VERSION

        self._engine = GigaBTCEngine(
            g4_floor=g4_floor,
            bridge_history=bridge_history,
            eval_horizon=eval_horizon,
            forecast_months=forecast_months,
        )
        self.Result: Optional[GigaBTCResult] = None
        self.ModelA: Optional[float] = None
        self.ModelB: Optional[float] = None
        self.Q10: Optional[float] = None
        self.Q25: Optional[float] = None
        self.Q75: Optional[float] = None
        self.Q90: Optional[float] = None
        self.Zone: str = "Fair Value"
        self.DCAMultiplier: float = 1.0
        self.Forecast12M: Optional[float] = None
        self.Forecast24M: Optional[float] = None

    @property
    def IsReady(self) -> bool:
        return self._engine.is_ready

    def Update(self, input_data: Any) -> bool:
        """Process one completed monthly TradeBar or IndicatorDataPoint."""
        bar_time: datetime = getattr(input_data, "Time", None) or getattr(input_data, "EndTime")
        raw_close = getattr(input_data, "Close", None)
        if raw_close is None:
            raw_close = getattr(input_data, "Value")
        close_val = float(raw_close)
        # For monthly consolidated TradeBars, Time is the bar open (1st of month)
        res = self._engine.update_month(bar_time.year, bar_time.month, close_val)
        self.Result = res
        self.Time = getattr(input_data, "EndTime", bar_time)
        self.ModelA = res.model_a
        self.ModelB = res.model_b
        self.Q10 = res.q10
        self.Q25 = res.q25
        self.Q75 = res.q75
        self.Q90 = res.q90
        self.Zone = res.zone
        self.DCAMultiplier = res.dca_multiplier
        self.Forecast12M = res.forecast_12m
        self.Forecast24M = res.forecast_24m
        if res.ensemble_q50 is not None:
            self.Value = float(res.ensemble_q50)
        return res.ready


class GigaBTCDynamicDCAAlgorithm(QCAlgorithm):
    """Reference QuantConnect LEAN algorithm using GigaBTC v1.02 Dynamic DCA.

    - Consolidates BTCUSD daily bars into strictly completed calendar-month bars.
    - Updates ``GigaBTCIndicator`` only on completed monthly closes (zero lookahead).
    - Plots "GigaBTC Corridor" (Price, Fair Value q50, q10, q90).
    - Scales monthly BTC allocation across the 5 non-parametric valuation zones
      and trims exposure when price closes above Overheated (> q90).
    """

    def Initialize(self) -> None:
        self.SetStartDate(2019, 1, 1)
        self.SetEndDate(2026, 11, 30)
        self.SetAccountCurrency("USD")
        self.SetCash(100_000)

        self.btc = self.AddCrypto("BTCUSD", Resolution.Daily, Market.Coinbase).Symbol
        self.base_monthly_weight = 0.08  # Base 8% portfolio step scaled by DCA zone
        self.overheated_target_weight = 0.50

        self.gigabtc = GigaBTCIndicator(
            name="GigaBTC_v102",
            g4_floor=DEFAULT_G4_FLOOR,
            bridge_history=True,
            eval_horizon=1,
            forecast_months=24,
        )

        # Strictly completed calendar-month consolidation (non-repainting)
        self.monthly_consolidator = TradeBarConsolidator(Calendar.Monthly)
        self.monthly_consolidator.DataConsolidated += self.OnMonthlyBar
        self.SubscriptionManager.AddConsolidator(self.btc, self.monthly_consolidator)

        corridor_chart = Chart("GigaBTC Corridor")
        corridor_chart.AddSeries(Series("Price", SeriesType.Line, "$"))
        corridor_chart.AddSeries(Series("FairValue_q50", SeriesType.Line, "$"))
        corridor_chart.AddSeries(Series("Band_q10", SeriesType.Line, "$"))
        corridor_chart.AddSeries(Series("Band_q90", SeriesType.Line, "$"))
        self.AddChart(corridor_chart)

        self.SetWarmUp(365, Resolution.Daily)

    def OnMonthlyBar(self, sender: Any, bar: Any) -> None:
        ready = self.gigabtc.Update(bar)
        if not ready or self.IsWarmingUp:
            return

        price = float(bar.Close)
        self.Plot("GigaBTC Corridor", "Price", price)
        self.Plot("GigaBTC Corridor", "FairValue_q50", self.gigabtc.Value)
        if self.gigabtc.Q10 is not None:
            self.Plot("GigaBTC Corridor", "Band_q10", self.gigabtc.Q10)
        if self.gigabtc.Q90 is not None:
            self.Plot("GigaBTC Corridor", "Band_q90", self.gigabtc.Q90)

        current_weight = (
            self.Portfolio[self.btc].HoldingsValue / self.Portfolio.TotalPortfolioValue
            if self.Portfolio.TotalPortfolioValue > 0
            else 0.0
        )

        if self.gigabtc.Zone == ZONE_OVERHEATED:
            if current_weight > self.overheated_target_weight:
                self.SetHoldings(self.btc, self.overheated_target_weight)
            return

        mult = ZONE_DCA_MULTIPLIERS.get(self.gigabtc.Zone, 1.0)
        target_weight = min(0.95, current_weight + self.base_monthly_weight * mult)
        if target_weight > current_weight + 0.005:
            self.SetHoldings(self.btc, target_weight)
