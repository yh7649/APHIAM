"""Population past the health baseline's last year follows GCAM's (aphiam-H7)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from aphiam.health.baseline import HealthBaseline
from aphiam.health.population import TAU_YEARS, gcam_curve, join_to_gcam, unit_population

LAST = 2042
# GCAM falls about 0.5% a year, a little faster later on, as Korea's does.
GCAM = {
    year: 50e6 * np.exp(-0.005 * (year - 2021) - 2e-5 * (year - 2021) ** 2)
    for year in [2021, *range(2025, 2101, 5)]
}


def _population() -> pd.DataFrame:
    """Five series over the baseline's last two years (2041 and 2042).

    A grows 0.9% a year (a growing new town), B falls 1% a year, C is flat, D has no people,
    and E has no row in 2041.
    """
    rows = []
    for unit, band, start, growth in (
        ("A", "30-64", 500_000.0, 0.009),
        ("A", "65+", 100_000.0, 0.009),
        ("B", "30-64", 20e6, -0.010),
        ("C", "30-64", 25e6, 0.0),
        ("D", "30-64", 0.0, 0.0),
    ):
        rows.append({"admin_id": unit, "age_band": band, "year": LAST - 1, "population": start})
        rows.append(
            {
                "admin_id": unit,
                "age_band": band,
                "year": LAST,
                "population": start * np.exp(growth),
            }
        )
    rows.append({"admin_id": "E", "age_band": "30-64", "year": LAST, "population": 3e6})
    return pd.DataFrame(rows)


def _series(frame: pd.DataFrame, unit: str, band: str = "30-64") -> pd.Series:
    rows = frame.loc[frame["admin_id"].eq(unit) & frame["age_band"].eq(band)]
    return rows.set_index("year")["population"]


def _national_target(population: pd.DataFrame, years: np.ndarray) -> np.ndarray:
    """ln N(t) written out from the decision's formula, apart from the code."""
    curve = gcam_curve(GCAM)
    g = float(curve.derivative()(LAST))
    wide = population.pivot_table(
        index=["admin_id", "age_band"], columns="year", values="population"
    )
    now, before = wide[LAST].fillna(0).to_numpy(), wide[LAST - 1].fillna(0).to_numpy()
    growth = np.where(
        (now > 0) & (before > 0), np.log(np.maximum(now, 1) / np.maximum(before, 1)), g
    )
    total = now.sum()
    a = np.log(total) - float(curve(LAST))
    b = (now * growth).sum() / total - g + a / TAU_YEARS
    dt = years - LAST
    return np.exp(curve(years) + (a + b * dt) * np.exp(-dt / TAU_YEARS))


def test_each_series_keeps_its_value_and_growth_at_the_join() -> None:
    population = _population()
    h = 1e-4
    joined = join_to_gcam(population, GCAM, [LAST + h, LAST + 2 * h])
    for unit, band in (("A", "30-64"), ("A", "65+"), ("B", "30-64"), ("C", "30-64")):
        own = _series(population, unit, band)
        after = _series(joined, unit, band)
        assert after[LAST + h] == pytest.approx(own[LAST], rel=1e-3)
        slope_before = np.log(own[LAST]) - np.log(own[LAST - 1])
        slope_after = (np.log(after[LAST + 2 * h]) - np.log(after[LAST + h])) / h
        assert slope_after == pytest.approx(slope_before, abs=1e-4)
    total_before = population.loc[population["year"].eq(LAST), "population"].sum()
    assert joined.groupby("year")["population"].sum()[LAST + h] == pytest.approx(
        total_before, rel=1e-3
    )


def test_the_national_sum_is_the_target_and_converges_to_gcam() -> None:
    population = _population()
    years = np.array([2045, 2050, 2075, 2092, 2100])
    joined = join_to_gcam(population, GCAM, years)
    sums = joined.groupby("year")["population"].sum().loc[years].to_numpy()
    assert sums == pytest.approx(_national_target(population, years), rel=1e-9)
    gcam = np.exp(gcam_curve(GCAM)(years))
    assert abs(sums[-2] / gcam[-2] - 1) < 0.01  # by T + 50
    assert abs(sums[-1] / gcam[-1] - 1) < abs(sums[0] / gcam[0] - 1)


def test_a_growing_district_keeps_growing_then_follows_gcam() -> None:
    joined = join_to_gcam(_population(), GCAM, [2043, 2044, 2090, 2091])
    district = _series(joined, "A")
    own = _series(_population(), "A")
    assert own[LAST] < district[2043] < district[2044]
    curve = gcam_curve(GCAM)
    gcam_growth = float(curve(2091) - curve(2090))
    assert gcam_growth < 0
    assert np.log(district[2091] / district[2090]) == pytest.approx(gcam_growth, abs=1e-3)


def test_series_without_people_or_without_a_year_before_hold_their_place() -> None:
    joined = join_to_gcam(_population(), GCAM, [2050, 2060])
    assert _series(joined, "D").eq(0).all()
    # E has no growth of its own, so it follows GCAM's, then the national rescaling.
    share = _series(joined, "E") / joined.groupby("year")["population"].sum()
    assert share.notna().all() and (share > 0).all()


def test_both_sources_join_past_the_baseline_and_gcam_keeps_its_total() -> None:
    baseline = HealthBaseline(Path("."), {}, None, _population(), None, None)
    shares, used = unit_population(baseline, 2050, gcam=GCAM)
    assert used == LAST
    assert shares["population"].sum() == pytest.approx(GCAM[2050])
    own, _ = unit_population(baseline, 2050, source="baseline", gcam=GCAM)
    joined = join_to_gcam(_population(), GCAM, [2050])
    assert own["population"].to_numpy() == pytest.approx(joined["population"].to_numpy())
    assert (own["population"] / own["population"].sum()).to_numpy() == pytest.approx(
        (shares["population"] / shares["population"].sum()).to_numpy()
    )
    at_last, _ = unit_population(baseline, LAST, source="baseline")
    assert at_last["population"].sum() == pytest.approx(
        _population().query("year == @LAST")["population"].sum()
    )
    with pytest.raises(ValueError, match="two or more years"):
        unit_population(baseline, 2050, source="baseline")
    with pytest.raises(ValueError, match="must reach"):
        unit_population(baseline, 2050, gcam={2045: 1.0, 2050: 1.0})
