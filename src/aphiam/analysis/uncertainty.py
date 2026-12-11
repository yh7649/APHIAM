"""Uncertainty: Monte Carlo confidence intervals across the inputs, not only the CRF.

Today ``health/`` reports the CRF's own lower and upper bounds. Planned inputs: the run
folder and ``settings`` with the distributions to draw (CRF coefficient, baseline rates,
concentrations) and the number of draws. Planned outputs: ``analysis/uncertainty/`` with
percentiles of deaths and avoided deaths at every level.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aphiam.run.development import not_available


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    not_available("uncertainty")
