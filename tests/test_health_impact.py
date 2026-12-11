from __future__ import annotations

import logging
import math
from pathlib import Path

import pandas as pd
import pytest

from aphiam.health import impact
from aphiam.health.crf import LogLinearCRF

CRF = LogLinearCRF(
    crf_id="test_crf",
    label="test",
    beta=0.01,
    ci_low=0.005,
    ci_high=0.02,
    valid_age_min=30,
    counterfactual_ugm3=10.0,
    lowest_measured_ugm3=10.0,
)


def _row(
    admin_id: str = "D1",
    year: int = 2020,
    scenario: str = "baseline",
    age_band: str = "30-59",
    pm25_ugm3: float = 25.0,
    baseline_mortality_rate_per_person: float = 0.005,
    population: float = 100_000.0,
) -> dict[str, object]:
    return {
        "admin_id": admin_id,
        "year": year,
        "scenario": scenario,
        "age_band": age_band,
        "pm25_ugm3": pm25_ugm3,
        "baseline_mortality_rate_per_person": baseline_mortality_rate_per_person,
        "population": population,
    }


def test_compute_attributable_deaths_matches_manual_calculation() -> None:
    df = pd.DataFrame(
        [
            _row(admin_id="D1", pm25_ugm3=25.0),
            _row(admin_id="D2", pm25_ugm3=30.0),
        ]
    )
    totals = impact.compute_attributable_deaths(df, CRF)
    assert len(totals) == 1

    af_d1 = 1 - math.exp(-0.01 * (25.0 - 10.0))
    af_d2 = 1 - math.exp(-0.01 * (30.0 - 10.0))
    expected = af_d1 * 0.005 * 100_000.0 + af_d2 * 0.005 * 100_000.0
    assert totals.loc[0, "attributable_deaths"] == pytest.approx(expected)


def test_attributable_deaths_ci_bounds_bracket_central_estimate() -> None:
    df = pd.DataFrame([_row()])
    totals = impact.compute_attributable_deaths(df, CRF)
    row = totals.iloc[0]
    assert row["attributable_deaths_ci_low"] < row["attributable_deaths"]
    assert row["attributable_deaths"] < row["attributable_deaths_ci_high"]


def test_monotonicity_higher_concentration_change_gives_more_attributable_deaths() -> None:
    low_pm = pd.DataFrame([_row(scenario="low", pm25_ugm3=20.0)])
    high_pm = pd.DataFrame([_row(scenario="high", pm25_ugm3=40.0)])
    low_total = impact.compute_attributable_deaths(low_pm, CRF)["attributable_deaths"].iloc[0]
    high_total = impact.compute_attributable_deaths(high_pm, CRF)["attributable_deaths"].iloc[0]
    assert high_total > low_total


def test_a_difference_of_totals_is_not_the_fraction_of_a_concentration_difference() -> None:
    """Non-linearity guard: avoided deaths difference two totals, never apply the
    attributable fraction to a concentration difference."""
    df = pd.DataFrame(
        [
            _row(scenario="scenario_a", pm25_ugm3=12.0),
            _row(scenario="scenario_b", pm25_ugm3=30.0),
        ]
    )
    totals = impact.compute_attributable_deaths(df, CRF).set_index("scenario")
    difference = (
        totals.loc["scenario_b", "attributable_deaths"]
        - totals.loc["scenario_a", "attributable_deaths"]
    )
    shortcut = (1 - math.exp(-CRF.beta * (30.0 - 12.0))) * 0.005 * 100_000.0
    assert difference != pytest.approx(shortcut)


def test_rejects_per_100000_mortality_rate() -> None:
    df = pd.DataFrame([_row(baseline_mortality_rate_per_person=500.0)])
    with pytest.raises(ValueError, match="100,000"):
        impact.compute_attributable_deaths(df, CRF)


def test_rejects_age_band_below_valid_age_min() -> None:
    df = pd.DataFrame([_row(age_band="25-29")])
    with pytest.raises(ValueError, match="age_band"):
        impact.compute_attributable_deaths(df, CRF)


def test_rejects_negative_pm25() -> None:
    df = pd.DataFrame([_row(pm25_ugm3=-1.0)])
    with pytest.raises(ValueError, match="pm25_ugm3"):
        impact.compute_attributable_deaths(df, CRF)


def test_rejects_negative_population() -> None:
    df = pd.DataFrame([_row(population=-10.0)])
    with pytest.raises(ValueError):
        impact.compute_attributable_deaths(df, CRF)


def test_rejects_missing_required_column() -> None:
    df = pd.DataFrame([_row()]).drop(columns=["population"])
    with pytest.raises(ValueError, match="missing required columns"):
        impact.compute_attributable_deaths(df, CRF)


def test_truncation_below_counterfactual_is_zeroed_and_warned(
    caplog: pytest.LogCaptureFixture,
) -> None:
    df = pd.DataFrame([_row(admin_id="D_low", pm25_ugm3=5.0)])
    with caplog.at_level(logging.WARNING, logger="aphiam.health.impact"):
        totals = impact.compute_attributable_deaths(df, CRF)
    assert totals.loc[0, "attributable_deaths"] == pytest.approx(0.0)
    assert any("D_low" in message for message in caplog.messages)
    assert any("counterfactual" in message for message in caplog.messages)


def test_cli_writes_totals_csv(tmp_path: Path) -> None:
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "output.csv"
    crf_path = tmp_path / "crf_parameters.csv"
    pd.DataFrame(
        [
            {
                "crf_id": "synthetic_crf",
                "label": "synthetic",
                "beta_per_ugm3": 0.01,
                "beta_ci_low_per_ugm3": 0.005,
                "beta_ci_high_per_ugm3": 0.02,
                "valid_age_min": 30,
                "lowest_measured_ugm3": 10.0,
                "counterfactual_ugm3": 10.0,
            }
        ]
    ).to_csv(crf_path, index=False)
    pd.DataFrame([_row()]).to_csv(input_path, index=False)

    impact.main(
        [
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--crf-id",
            "synthetic_crf",
            "--crf-parameters",
            str(crf_path),
        ]
    )

    result = pd.read_csv(output_path)
    assert "attributable_deaths" in result.columns
    assert len(result) == 1
