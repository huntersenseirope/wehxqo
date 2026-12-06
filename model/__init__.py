"""GigaBTC v1.02 — Walk-Forward Structural and Non-Parametric Quantile Model."""

from .data import PanelData, load_panel
from .component_a import learn_cycles, project_component_a
from .component_b import fit_l1_line, project_component_b
from .ensemble import project_ensemble, mid_cycle_swing_overlay
from .corridor import (
    pinball_loss_80,
    realtime_band,
    pooled_corridor,
    evaluate_walk_forward,
)

__version__ = "1.02"

__all__ = [
    "__version__",
    "PanelData",
    "load_panel",
    "learn_cycles",
    "project_component_a",
    "fit_l1_line",
    "project_component_b",
    "project_ensemble",
    "mid_cycle_swing_overlay",
    "pinball_loss_80",
    "realtime_band",
    "pooled_corridor",
    "evaluate_walk_forward",
]
