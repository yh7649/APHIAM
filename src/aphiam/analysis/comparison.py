"""Scenario comparison beyond each scenario against the reference.

The health step already compares every scenario with the reference, by year and level.
Planned inputs: the run folder and ``settings`` naming pairs or groups of scenarios and the
summaries wanted (cumulative deaths over years, differences between policies). Planned
outputs: ``analysis/comparison/`` with one table per comparison.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aphiam.run.development import not_available


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    not_available("comparison")
