"""Sequential factor decomposition of the change in PM2.5-attributable mortality.

Implements Huang et al. (2025) Equations 3-7 and the "Decomposition analysis" Methods
subsection. Under a climate-policy scenario, the change in PM2.5-attributable deaths between
an analysis start year and an end year (not a calibration year or a target base year) is
attributed in sequence to (1) population growth, (2) population aging, (3) change in the
baseline mortality rate and (4) change in PM2.5 exposure. The baseline mortality rates are the
registered rates for the CRF's endpoint, which include deaths due to PM2.5 (they are not
risk-deleted). The exposure change is split into a reference-scenario exposure component and
a climate-policy component (Huang et al. 2025 call the reference scenario a 'baseline'
scenario). Every effect is a signed change (later minus earlier, policy minus reference), so
the climate-policy effect in the end year equals minus the avoided deaths.

The four socioeconomic and exposure factors enter one at a time, holding the others fixed, so
the five resulting effects depend on their order. A different sequence (exposure before
aging, say) would split the same total change differently. This module fixes the order above
to match the reference study.

Equation 5, as transcribed, subscripts the population ratio by admin unit and age band. That
would already fold the end-year age structure into the population-growth term and force the
aging effect to be exactly zero. This module instead scales the start year's attributable
deaths by the aggregate population ratio (summed across all admin units and age bands),
holding age composition fixed, so that bringing in the true end-year age-specific population
in the next step isolates the aging effect. This is an interpretive reading of the equation,
not a verbatim transcription.

The CRF (see crf.py) is restricted to ages from ``crf.valid_age_min``, so the population
growth factor here is the growth of the restricted population (30+, say), and the aging
factor is the shift in composition within that restricted population. Neither is an all-ages
reading of Equations 5-7. With an aging population the difference is not minor.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from aphiam.health.crf import ConcentrationResponseFunction
from aphiam.health.impact import (
    REQUIRED_COLUMNS,
    _warn_truncated_rows,
    validate_inputs,
)
from aphiam.run.development import not_available

KEY_COLUMNS = ("admin_id", "age_band")
SLICE_COLUMNS = ("pm25_ugm3", "baseline_mortality_rate_per_person", "population")


@dataclass(frozen=True)
class DecompositionResult:
    """The five sequential effects plus the three attributable-death totals they telescope from.

    ``total_effect`` (the sum of the five effects) equals
    ``attributable_deaths_end_year_policy - attributable_deaths_base_year`` to floating-point
    tolerance -- this is the structural invariant tests check.
    """

    base_year: int
    end_year: int
    reference_scenario: str
    policy_scenario: str
    attributable_deaths_base_year: float
    attributable_deaths_end_year_reference: float
    attributable_deaths_end_year_policy: float
    population_growth_effect: float
    population_aging_effect: float
    baseline_mortality_rate_effect: float
    exposure_reference_effect: float
    exposure_climate_policy_effect: float

    @property
    def total_effect(self) -> float:
        return (
            self.population_growth_effect
            + self.population_aging_effect
            + self.baseline_mortality_rate_effect
            + self.exposure_reference_effect
            + self.exposure_climate_policy_effect
        )

    def as_percentages(self) -> dict[str, float]:
        """Each effect as a percentage of attributable_deaths_base_year, as in the paper."""
        denominator = self.attributable_deaths_base_year
        return {
            "population_growth_effect_pct": 100 * self.population_growth_effect / denominator,
            "population_aging_effect_pct": 100 * self.population_aging_effect / denominator,
            "baseline_mortality_rate_effect_pct": (
                100 * self.baseline_mortality_rate_effect / denominator
            ),
            "exposure_reference_effect_pct": 100 * self.exposure_reference_effect / denominator,
            "exposure_climate_policy_effect_pct": (
                100 * self.exposure_climate_policy_effect / denominator
            ),
        }


def _scenario_year_slice(df: pd.DataFrame, year: int, scenario: str) -> pd.DataFrame:
    subset = df.loc[(df["year"] == year) & (df["scenario"] == scenario)]
    if subset.empty:
        raise ValueError(f"No rows found for year={year} scenario={scenario!r}")
    if subset.duplicated(list(KEY_COLUMNS)).any():
        raise ValueError(f"Duplicate admin_id/age_band rows for year={year} scenario={scenario!r}")
    return subset.set_index(list(KEY_COLUMNS))[list(SLICE_COLUMNS)]


def decompose(
    df: pd.DataFrame,
    crf: ConcentrationResponseFunction,
    *,
    base_year: int,
    end_year: int,
    reference_scenario: str,
    policy_scenario: str,
) -> DecompositionResult:
    """Sequential population growth / aging / baseline-mortality / exposure decomposition.

    ``df`` must use the same tidy long schema as ``impact.py``
    (admin_id, year, scenario, age_band, pm25_ugm3,
    baseline_mortality_rate_per_person, population) and must contain
    matching admin_id/age_band combinations for all three of:
    (base_year, reference_scenario), (end_year, reference_scenario), and
    (end_year, policy_scenario).
    """
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Input is missing required columns: {missing}")
    validate_inputs(df, crf)
    _warn_truncated_rows(df, crf)

    base = _scenario_year_slice(df, base_year, reference_scenario)
    end_reference = _scenario_year_slice(df, end_year, reference_scenario)
    end_policy = _scenario_year_slice(df, end_year, policy_scenario)

    if not (set(base.index) == set(end_reference.index) == set(end_policy.index)):
        raise ValueError(
            "admin_id/age_band combinations must match exactly across "
            "(base_year, reference_scenario), (end_year, reference_scenario), and "
            "(end_year, policy_scenario) for the decomposition to be well defined."
        )

    base_age_band = pd.Series(base.index.get_level_values("age_band"), index=base.index)
    end_reference_age_band = pd.Series(
        end_reference.index.get_level_values("age_band"),
        index=end_reference.index,
    )
    end_policy_age_band = pd.Series(
        end_policy.index.get_level_values("age_band"),
        index=end_policy.index,
    )
    af_base = crf.apply(base["pm25_ugm3"], age_band=base_age_band)
    af_end_reference = crf.apply(
        end_reference["pm25_ugm3"],
        age_band=end_reference_age_band,
    )
    af_end_policy = crf.apply(
        end_policy["pm25_ugm3"],
        age_band=end_policy_age_band,
    )

    attributable_deaths_base_year = float(
        (base["baseline_mortality_rate_per_person"] * base["population"] * af_base).sum()
    )
    attributable_deaths_end_year_reference = float(
        (
            end_reference["baseline_mortality_rate_per_person"]
            * end_reference["population"]
            * af_end_reference
        ).sum()
    )
    attributable_deaths_end_year_policy = float(
        (
            end_policy["baseline_mortality_rate_per_person"]
            * end_policy["population"]
            * af_end_policy
        ).sum()
    )

    # A: base-year attributable deaths scaled by the AGGREGATE population-growth ratio only
    # (age composition, Y0, and exposure all held at base-year values).
    population_ratio = end_reference["population"].sum() / base["population"].sum()
    a_term = attributable_deaths_base_year * population_ratio

    # B: introduce the true end-year age-specific population (Y0 and exposure
    # still held at base-year values) -- B - A isolates the aging effect.
    b_term = float(
        (base["baseline_mortality_rate_per_person"] * end_reference["population"] * af_base).sum()
    )

    # C: introduce the end-year baseline mortality rate (exposure still held
    # at base-year values) -- C - B isolates the baseline-mortality-rate effect.
    c_term = float(
        (
            end_reference["baseline_mortality_rate_per_person"]
            * end_reference["population"]
            * af_base
        ).sum()
    )

    population_growth_effect = a_term - attributable_deaths_base_year
    population_aging_effect = b_term - a_term
    baseline_mortality_rate_effect = c_term - b_term
    exposure_reference_effect = attributable_deaths_end_year_reference - c_term
    exposure_climate_policy_effect = (
        attributable_deaths_end_year_policy - attributable_deaths_end_year_reference
    )

    return DecompositionResult(
        base_year=base_year,
        end_year=end_year,
        reference_scenario=reference_scenario,
        policy_scenario=policy_scenario,
        attributable_deaths_base_year=attributable_deaths_base_year,
        attributable_deaths_end_year_reference=attributable_deaths_end_year_reference,
        attributable_deaths_end_year_policy=attributable_deaths_end_year_policy,
        population_growth_effect=population_growth_effect,
        population_aging_effect=population_aging_effect,
        baseline_mortality_rate_effect=baseline_mortality_rate_effect,
        exposure_reference_effect=exposure_reference_effect,
        exposure_climate_policy_effect=exposure_climate_policy_effect,
    )


def run(run_dir: Path, settings: dict[str, Any] | None = None) -> Path:
    """Decompose every scenario's change in deaths between two years (in development).

    :func:`decompose` implements the method for one scenario on tidy inputs. Wiring it to a
    run folder (which years, which scenario is the reference) is still being decided.
    """
    not_available("decomposition")
