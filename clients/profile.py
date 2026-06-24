"""
ClientProfile — everything a notebook run needs beyond the generic engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from src.config import ClientConfig


@dataclass
class ClientProfile:
    """
    One client's full run context.

    Used by the playbook and calibration scripts. The engine (``src/``) only
    sees ``config``; everything else is notebook / campaign layer.
    """

    name: str
    config: ClientConfig
    data_path: str   # path relative to ``notebooks/`` directory
    v0_floor: Dict[str, Dict[str, float]]
    cv_cutoffs: List[pd.Timestamp]
    budget: int = 75_000
    days: int = 84
    attribution_windows: Dict[str, str] = field(default_factory=dict)
    notes: Optional[str] = None
