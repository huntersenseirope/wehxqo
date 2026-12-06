"""Public monthly panel loader and deterministic halving schedule."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
import pandas as pd

GENESIS = pd.Timestamp("2009-01-03")
DEFAULT_PANEL_PATH = Path(__file__).resolve().parent.parent / "data" / "btc_monthly_panel.csv"
HISTORICAL_HALVING_MONTHS = ("2012-11", "2016-07", "2020-05", "2024-04")


@dataclass(frozen=True)
class PanelData:
    """In-memory representation of the monthly BTC/USD estimation panel."""

    df: pd.DataFrame
    period_start: pd.Series
    months: List[str]
    prices: np.ndarray
    log_prices: np.ndarray
    log_days: np.ndarray
    m2_lag2: np.ndarray
    last_complete: int
    halving_indices: List[int]
    epoch_starts: List[int]

    @property
    def n_obs(self) -> int:
        return len(self.months)

    def month_index(self, ym: str) -> int:
        return self.months.index(ym)

    def epoch_phase(self, t: int) -> tuple[int, int]:
        """Return (epoch_index, phase_in_months) for monthly index t."""
        k = max(i for i, h in enumerate(self.epoch_starts) if h <= t)
        return k, t - self.epoch_starts[k]

    def log_days_at(self, origin: int, horizon: int) -> float:
        """Log elapsed days since genesis at month-end of (origin + horizon)."""
        target_end = (
            self.period_start.iloc[origin] + pd.DateOffset(months=horizon + 1)
        ) - pd.Timedelta(days=1)
        return float(np.log((target_end - GENESIS).days))

    def m2_cycle_floor(self, origin: int, cycle_months: int = 48) -> float:
        """Long-run nominal cycle growth floor g4 from strictly lagged US M2."""
        s = self.m2_lag2[: origin + 1]
        s = s[np.isfinite(s)]
        if len(s) < 2:
            return 0.0
        return float(np.log(s[-1] / s[0]) / (len(s) - 1) * cycle_months)


def load_panel(path: Optional[Path | str] = None) -> PanelData:
    """Load the sanitized public monthly panel CSV."""
    csv_path = Path(path) if path is not None else DEFAULT_PANEL_PATH
    df = pd.read_csv(csv_path, parse_dates=["period_start", "date_last"])
    df = df[df["close"].notna()].reset_index(drop=True)

    period_start = df["period_start"]
    months = [p.strftime("%Y-%m") for p in period_start]
    prices = df["close"].astype(float).values
    log_prices = np.log(prices)
    log_days = np.log((df["date_last"] - GENESIS).dt.days.astype(float).values)
    m2_lag2 = df["m2_lag2"].astype(float).values
    last_complete = int(np.where(df["complete"].astype(bool).values)[0][-1])

    halving_indices = [months.index(m) for m in HISTORICAL_HALVING_MONTHS]
    halving_indices += [halving_indices[-1] + 48 * k for k in range(1, 10)]
    epoch_starts = (
        [halving_indices[0] - 48]
        + halving_indices
        + [halving_indices[-1] + 48 * k for k in range(1, 10)]
    )

    return PanelData(
        df=df,
        period_start=period_start,
        months=months,
        prices=prices,
        log_prices=log_prices,
        log_days=log_days,
        m2_lag2=m2_lag2,
        last_complete=last_complete,
        halving_indices=halving_indices,
        epoch_starts=epoch_starts,
    )
