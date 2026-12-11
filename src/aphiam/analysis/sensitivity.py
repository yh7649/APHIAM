"""Sensitivity analysis: how results move when one assumption changes.

Planned inputs: the run folder and ``settings`` naming each assumption and its values
(emission factors scaled, a different CRF, population source, held-constant rates).
Planned outputs: ``analysis/sensitivity/`` with avoided deaths per assumption and value, in
the layout of ``health/avoided_deaths.csv`` plus ``assumption`` and ``value`` columns.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aphiam.run.development import not_available


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    not_available("sensitivity")
