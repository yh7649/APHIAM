"""GCAM's own non-CO2 emissions compared with the regional ones (in development).

Planned inputs: the run folder, GCAM's non-CO2 output for the region, and the factor table
the emissions schema will carry (``docs/schemas/emissions-bundle.md``, "Planned").
Planned outputs: ``analysis/non_co2_comparison/`` with both inventories by sector,
pollutant and year, and their ratio.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aphiam.run.development import not_available


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    not_available("non_co2_comparison")
