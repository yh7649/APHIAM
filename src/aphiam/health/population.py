"""How many people live in each admin unit and age band in a model year.

Following Huang et al. (2025), the national total comes from the GCAM scenario (its
population assumption, e.g. an SSP), so population moves with the activity that produced the
emissions. The health baseline supplies only how that total splits across units and age
bands::

    population(unit, age) = GCAM total × baseline(unit, age) / Σ baseline

The other option, ``baseline``, uses the baseline's own counts. It separates population
from GCAM's, which drives the scenario's activity, so APHIAM warns when it is chosen.
"""

from __future__ import annotations

import pandas as pd

from aphiam.health.baseline import HealthBaseline, pick_year

SOURCES = ("gcam", "baseline")
# aphiam-H5 (gcam-population-split-by-baseline)
DEFAULT_SOURCE = "gcam"
BASELINE_WARNING = (
    "Population comes from the health baseline, not GCAM: it no longer moves with the "
    "population behind the scenario's activity and emissions."
)


# aphiam-H5 (gcam-population-split-by-baseline)
def unit_population(
    baseline: HealthBaseline,
    year: int,
    *,
    source: str = DEFAULT_SOURCE,
    gcam_total: float | None = None,
) -> tuple[pd.DataFrame, int]:
    """``admin_id, age_band, population`` for ``year``, and the baseline year used."""
    if source not in SOURCES:
        raise ValueError(f"population source must be one of {SOURCES}, not {source!r}")
    used = pick_year(set(baseline.population["year"]), year)
    rows = baseline.population.loc[
        baseline.population["year"].eq(used), ["admin_id", "age_band", "population"]
    ].copy()
    if source == "gcam":
        if gcam_total is None or gcam_total <= 0:
            raise ValueError(f"GCAM gives no population for {year}")
        rows["population"] = gcam_total * rows["population"] / rows["population"].sum()
    return rows.reset_index(drop=True), used
