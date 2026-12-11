"""The emission factor table GCAM developers can feed back (in development).

Planned inputs: the factor table the emissions schema will carry
(``docs/schemas/emissions-bundle.md``, "Planned"), by GCAM sector, subsector, technology,
pollutant and year. Planned outputs: ``analysis/factor_inventory/`` in a layout GCAM's
data system can read.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aphiam.run.development import not_available


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    not_available("factor_inventory")
