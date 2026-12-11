"""Attributable deaths from PM2.5, population and baseline mortality.

Implements Huang et al. (2025) Equations 2-4:

    PAF = 1 - exp(-beta * max(0, C - C0))     (population attributable fraction)
    attributable deaths = PAF * Y0 * Pop, summed over admin unit c and age band a

where C is the scenario's in-region PM2.5.

This module stands alone on purpose. It takes PM2.5 concentrations, population and baseline
mortality rates as arguments, in the tidy long input schema below, and does not run, call or
depend on any air quality model.

Input schema (tidy long, one row per admin unit x age band x scenario x year)::

    admin_id, year, scenario, age_band, pm25_ugm3,
    baseline_mortality_rate_per_person, population

``baseline_mortality_rate_per_person`` is an annual rate per person (deaths per person per
year), not the rate per 100,000 that statistics offices often report. Divide such rates by
100,000 before calling anything here. A rate above 1 is rejected as a probable per-100,000
mix-up, never silently rescaled.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import re

import pandas as pd

from aphiam.health.crf import (
    DEFAULT_CRF_ID,
    DEFAULT_CRF_PARAMETERS_PATH,
    ConcentrationResponseFunction,
    load_crf,
)

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = (
    "admin_id",
    "year",
    "scenario",
    "age_band",
    "pm25_ugm3",
    "baseline_mortality_rate_per_person",
    "population",
)

TOTAL_COLUMNS = (
    "attributable_deaths",
    "attributable_deaths_ci_low",
    "attributable_deaths_ci_high",
)


def _age_band_lower_bound(age_band: object) -> int:
    match = re.match(r"(\d+)", str(age_band))
    if not match:
        raise ValueError(f"Cannot parse a lower age bound from age_band={age_band!r}")
    return int(match.group(1))


def validate_inputs(df: pd.DataFrame, crf: ConcentrationResponseFunction) -> None:
    """Reject inputs that are missing columns, out of range, or wrong units.

    Raises on: missing required columns, negative pm25_ugm3, negative or
    implausible (>1, i.e. likely per-100,000) baseline_mortality_rate_per_person,
    negative population, and age_band values below crf.valid_age_min.
    """
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Input is missing required columns: {missing}")

    if (df["pm25_ugm3"] < 0).any():
        bad = df.loc[df["pm25_ugm3"] < 0, ["admin_id", "year", "scenario", "age_band"]]
        raise ValueError(f"Negative pm25_ugm3 found:\n{bad}")

    mortality = df["baseline_mortality_rate_per_person"]
    if (mortality > 1).any():
        raise ValueError(
            "baseline_mortality_rate_per_person > 1 found. This function requires an "
            "annual per-person rate. Statistics offices often report deaths per "
            "100,000 -- divide by 100,000 before calling, do not pass the raw rate."
        )
    if (mortality < 0).any():
        raise ValueError("Negative baseline_mortality_rate_per_person found.")

    if (df["population"] < 0).any():
        raise ValueError("Negative population found.")

    lower_bounds = df["age_band"].map(_age_band_lower_bound)
    below_min = lower_bounds < crf.valid_age_min
    if below_min.any():
        bad_bands = sorted(df.loc[below_min, "age_band"].unique())
        raise ValueError(
            f"age_band values below crf.valid_age_min={crf.valid_age_min} found: "
            f"{bad_bands}. Restrict Pop and Y0 to bands at or above valid_age_min "
            "before calling -- this module does not drop or include them silently."
        )
    if crf.valid_age_max is not None:
        above_max = lower_bounds > crf.valid_age_max
        if above_max.any():
            bad_bands = sorted(df.loc[above_max, "age_band"].unique())
            raise ValueError(
                f"age_band values above crf.valid_age_max={crf.valid_age_max} found: {bad_bands}."
            )


def _warn_truncated_rows(df: pd.DataFrame, crf: ConcentrationResponseFunction) -> None:
    truncated = crf.is_truncated(df["pm25_ugm3"])
    if not truncated.any():
        return
    rows = df.loc[truncated, ["admin_id", "year"]].drop_duplicates()
    for _, row in rows.iterrows():
        logger.warning(
            "pm25_ugm3 below counterfactual_ugm3=%.4f for admin_id=%s year=%s; "
            "PAF truncated to 0 (max(0, pm25 - counterfactual)) for that unit-year.",
            crf.counterfactual_ugm3,
            row["admin_id"],
            row["year"],
        )


def _attributable_deaths(
    df: pd.DataFrame, crf: ConcentrationResponseFunction, estimate: str
) -> pd.Series:
    attributable_fraction = crf.apply(
        df["pm25_ugm3"],
        age_band=df["age_band"],
        estimate=estimate,
    )
    return attributable_fraction * df["baseline_mortality_rate_per_person"] * df["population"]


def compute_attributable_deaths(
    df: pd.DataFrame, crf: ConcentrationResponseFunction
) -> pd.DataFrame:
    """Total attributable deaths in each scenario-year (Equations 2-4).

    Sums PAF * Y0 * Pop over admin unit and age band for every (scenario, year)
    present in ``df``: one scenario-year's total. The run's estimand, avoided deaths, is
    the difference of two such totals (``aphiam.health.assess``), never the attributable
    fraction of a concentration difference, because the fraction is non-linear in PM2.5.

    Returns one row per (scenario, year) with the central attributable-death
    estimate plus CI bounds obtained by substituting crf.ci_low / crf.ci_high
    for beta. This propagates uncertainty in the CRF coefficient only -- not
    uncertainty in PM2.5, population, or baseline mortality inputs.
    """
    validate_inputs(df, crf)
    _warn_truncated_rows(df, crf)

    working = df.copy()
    working["attributable_deaths"] = _attributable_deaths(working, crf, "central")
    working["attributable_deaths_ci_low"] = _attributable_deaths(working, crf, "lower")
    working["attributable_deaths_ci_high"] = _attributable_deaths(working, crf, "upper")

    totals = (
        working.groupby(["scenario", "year"], as_index=False)[list(TOTAL_COLUMNS)]
        .sum()
        .sort_values(["scenario", "year"])
        .reset_index(drop=True)
    )
    return totals


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help=(
            "Tidy long CSV with columns: admin_id, year, scenario, age_band, "
            "pm25_ugm3, baseline_mortality_rate_per_person, population"
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--crf-id", default=DEFAULT_CRF_ID)
    parser.add_argument("--crf-parameters", type=Path, default=DEFAULT_CRF_PARAMETERS_PATH)
    return parser


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    df = pd.read_csv(args.input)
    crf = load_crf(args.crf_id, args.crf_parameters)

    result = compute_attributable_deaths(df, crf)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()
