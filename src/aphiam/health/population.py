"""How many people live in each admin unit and age band in a model year.

Following Huang et al. (2025), the national total comes from the GCAM scenario (its
population assumption, e.g. an SSP), so population moves with the activity that produced the
emissions. The health baseline supplies only how that total splits across units and age
bands::

    population(unit, age) = GCAM total × baseline(unit, age) / Σ baseline

The other option, ``baseline``, uses the baseline's own counts. It separates population
from GCAM's, which drives the scenario's activity, so APHIAM warns when it is chosen.

Past the baseline's last population year T, each unit and age band follows GCAM's
population (aphiam-H7, ``join_to_gcam``). A series starts from its own value and log growth
at T and moves to GCAM's growth over a time constant of ``TAU_YEARS``. The national total
starts from the baseline's total and slope at T and converges to GCAM's own total over the
same time constant, and every series is rescaled to it. Both sources use the joined series
past T:

- ``gcam`` takes only their shares and multiplies them by GCAM's total, as it does before T.
- ``baseline`` takes them as they are, so its total moves from the baseline's to GCAM's.
  This assumes the baseline's age bands cover every age, as GCAM's total does.

Either way the population is continuous at T, with no step and no kink. Years at or before T
are as above.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

from aphiam.health.baseline import HealthBaseline, pick_year

SOURCES = ("gcam", "baseline")
# aphiam-H5 (gcam-population-split-by-baseline)
DEFAULT_SOURCE = "gcam"
BASELINE_WARNING = (
    "Population comes from the health baseline, not GCAM: up to the baseline's last year it "
    "no longer moves with the population behind the scenario's activity and emissions."
)
# aphiam-H7 (population-past-projections-follows-gcam): the time constant, in years, over
# which a series moves from its own growth to GCAM's. The project owner's choice, 2026-12-11.
TAU_YEARS = 10.0
SERIES = ["admin_id", "age_band"]


def gcam_curve(totals: Mapping[int, float]) -> PchipInterpolator:
    """ln of GCAM's national population, a monotone cubic through its model years.

    ``totals`` holds only the scenario's model years (``gcam.years`` up to its last period), so
    the curve, and the join past the baseline's last year, change when that list drops a period.
    """
    points = sorted((int(year), float(value)) for year, value in totals.items())
    if len(points) < 2 or any(value <= 0 for _, value in points):
        raise ValueError("GCAM's population needs positive values for two or more years")
    years, values = zip(*points)
    return PchipInterpolator(np.array(years, float), np.log(values), extrapolate=False)


# aphiam-H7 (population-past-projections-follows-gcam)
def join_to_gcam(
    population: pd.DataFrame,
    gcam: Mapping[int, float],
    years: Iterable[float],
    *,
    tau: float = TAU_YEARS,
) -> pd.DataFrame:
    """``admin_id, age_band, year, population`` for years after the baseline's last year.

    With T the baseline's last year, G GCAM's national population (``gcam_curve``) and
    g = d ln G/dt at T, each series i (admin unit and age band) is::

        ln P_i(t) = ln B_i(T) + ln G(t) − ln G(T) + (s_i − g) τ (1 − exp(−(t − T)/τ))

    where s_i is its own log growth a year over the baseline's last step (from the year before
    T, whatever the gap). The national target is::

        ln N(t) = ln G(t) + (a + b (t − T)) exp(−(t − T)/τ)
        a = ln B_N(T) − ln G(T),  b = s_N − g + a/τ,  s_N = Σ B_i(T) s_i / B_N(T)

    which starts at the baseline's total B_N(T) with the slope s_N and converges to G. Every
    series in year t is multiplied by N(t) / Σ P_i(t). That factor is 1 at T with zero slope,
    so each series keeps its value and growth at T. A series with no people at T keeps none.
    One with no people, or no row, in the year before T has no growth of its own and follows
    GCAM's (s_i = g).
    """
    known = sorted(int(year) for year in population["year"].unique())
    last = known[-1]
    wanted = np.array(sorted({float(year) for year in years}))
    if wanted.size == 0:
        return pd.DataFrame(columns=[*SERIES, "year", "population"])
    if (wanted <= last).any():
        raise ValueError(f"join_to_gcam covers years after {last} only")
    curve = gcam_curve(gcam)
    if not curve.x[0] <= last or wanted[-1] > curve.x[-1]:
        raise ValueError(
            f"GCAM's population covers {int(curve.x[0])} to {int(curve.x[-1])}, which must "
            f"reach from {last} to {int(wanted[-1])}"
        )
    ln_g_last = float(curve(last))
    g = float(curve.derivative()(last))

    wide = population.pivot_table(index=SERIES, columns="year", values="population")
    at_last = wide[last].fillna(0.0).to_numpy()
    growth = np.full(at_last.shape, g)
    if len(known) > 1:
        before = known[-2]
        earlier = wide[before].fillna(0.0).to_numpy()
        has_growth = (at_last > 0) & (earlier > 0)
        growth[has_growth] = (np.log(at_last[has_growth]) - np.log(earlier[has_growth])) / (
            last - before
        )

    total = at_last.sum()
    s_national = float((at_last * growth).sum() / total)
    a = np.log(total) - ln_g_last
    b = s_national - g + a / tau

    dt = wanted - last
    decay = np.exp(-dt / tau)
    ln_g = curve(wanted)
    with np.errstate(divide="ignore"):
        ln_base = np.log(at_last)
    # Rows are series, columns are years.
    ln_series = (
        ln_base[:, None]
        + (ln_g - ln_g_last)[None, :]
        + (growth - g)[:, None] * tau * (1 - decay)[None, :]
    )
    series = np.exp(ln_series)
    national = np.exp(ln_g + (a + b * dt) * decay)
    series *= national / series.sum(axis=0)

    labels = [int(year) if year.is_integer() else float(year) for year in wanted]
    frame = pd.DataFrame(series, index=wide.index, columns=labels)
    long = frame.rename_axis(columns="year").stack().rename("population").reset_index()
    return long[[*SERIES, "year", "population"]]


# aphiam-H5 (gcam-population-split-by-baseline)
# aphiam-H7 (population-past-projections-follows-gcam)
def unit_population(
    baseline: HealthBaseline,
    year: int,
    *,
    source: str = DEFAULT_SOURCE,
    gcam: Mapping[int, float] | None = None,
) -> tuple[pd.DataFrame, int]:
    """``admin_id, age_band, population`` for ``year``, and the baseline year used.

    ``gcam`` is the scenario's national population (persons) by model year. The ``gcam``
    source needs it for ``year``. Both sources need it past the baseline's last year, where
    the series are joined to GCAM's (``join_to_gcam``) and the baseline year used is that
    last year.
    """
    if source not in SOURCES:
        raise ValueError(f"population source must be one of {SOURCES}, not {source!r}")
    gcam = {int(key): float(value) for key, value in (gcam or {}).items() if value}
    if source == "gcam" and gcam.get(year, 0.0) <= 0:
        raise ValueError(f"GCAM gives no population for {year}")
    last = int(baseline.population["year"].max())
    if year > last:
        rows = join_to_gcam(baseline.population, gcam, [year]).drop(columns="year")
        used = last
    else:
        used = pick_year(set(baseline.population["year"]), year)
        rows = baseline.population.loc[
            baseline.population["year"].eq(used), [*SERIES, "population"]
        ].copy()
    if source == "gcam":
        rows["population"] = gcam[year] * rows["population"] / rows["population"].sum()
    return rows.reset_index(drop=True), used
