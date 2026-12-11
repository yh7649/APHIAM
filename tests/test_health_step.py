from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from aphiam.health import assess
from aphiam.health.baseline import BaselineError, load_baseline, pick_year
from aphiam.health.exposure import admin_exposure
from aphiam.health.population import unit_population
from aphiam.health.report import write_report

BANDS = ["0-29", "30-64", "65+"]


def _baseline(directory: Path, *, endpoints=("all_cause",), crfs: bool = False, **manifest):
    """Two districts side by side in one province: west (0-1) and east (1-2)."""
    directory.mkdir(parents=True, exist_ok=True)
    units = gpd.GeoDataFrame(
        {
            "admin_id": ["R-W", "R-E"],
            "admin_name": ["West", "East"],
            "province_id": ["R-P", "R-P"],
            "province_name": ["Province", "Province"],
        },
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
        crs="EPSG:4326",
    )
    units.to_file(directory / "admin_units.geojson", driver="GeoJSON")
    population = pd.DataFrame(
        [
            {"admin_id": unit, "year": year, "age_band": band, "population": count}
            for year in (2020, 2030)
            for unit, count in (("R-W", 100.0), ("R-E", 300.0))
            for band in BANDS
        ]
    )
    population.to_csv(directory / "population.csv", index=False)
    mortality = pd.DataFrame(
        [
            {
                "admin_id": unit,
                "year": 2020,
                "age_band": band,
                "endpoint": endpoint,
                "rate_per_person": 0.01,
            }
            for unit in ("R-W", "R-E")
            for band in BANDS
            for endpoint in endpoints
        ]
    )
    mortality.to_csv(directory / "mortality.csv", index=False)
    files = {
        "admin_units": {"path": "admin_units.geojson"},
        "population": {"path": "population.csv"},
        "mortality": {"path": "mortality.csv"},
    }
    if crfs:
        source = pd.read_csv(assess.crf_module.DEFAULT_CRF_PARAMETERS_PATH).iloc[[0]]
        source.assign(crf_id="regional_cohort").to_csv(directory / "crfs.csv", index=False)
        files["crfs"] = {"path": "crfs.csv"}
    body = {
        "schema": "aphiam/health-baseline/1",
        "region": "Testland",
        "admin_level": "district",
        "parent_levels": ["province"],
        "files": files,
    } | manifest
    (directory / "manifest.json").write_text(json.dumps(body))
    return directory


def _cells(west: float, east: float, *, people=(100.0, 300.0)) -> gpd.GeoDataFrame:
    """Two InMAP cells matching the two districts, plus a far-away cell."""
    return gpd.GeoDataFrame(
        {
            "TotalPM25": [west, east, 50.0],
            "PrimaryPM25": [west, east, 50.0],
            "pSO4": [0.0] * 3,
            "pNO3": [0.0] * 3,
            "pNH4": [0.0] * 3,
            "SOA": [0.0] * 3,
            "TotalPop": [*people, 1e6],
        },
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1), box(50, 50, 51, 51)],
        crs="EPSG:4326",
    )


def test_pick_year_prefers_the_year_then_the_latest_before() -> None:
    assert pick_year({2020, 2030}, 2030) == 2030
    assert pick_year({2020, 2030}, 2050) == 2030
    assert pick_year({2020, 2030}, 2015) == 2020


def test_baseline_refuses_off_schema_bundles(tmp_path: Path) -> None:
    assert load_baseline(_baseline(tmp_path / "ok")).parent_levels == ("province",)
    with pytest.raises(BaselineError, match="admin_level"):
        load_baseline(_baseline(tmp_path / "level", admin_level=""))
    bad = _baseline(tmp_path / "rate")
    mortality = pd.read_csv(bad / "mortality.csv").assign(rate_per_person=1000.0)
    mortality.to_csv(bad / "mortality.csv", index=False)
    with pytest.raises(BaselineError, match="100,000"):
        load_baseline(bad)


def test_cells_are_averaged_over_the_people_in_each_unit(tmp_path: Path) -> None:
    units = load_baseline(_baseline(tmp_path)).units
    # One cell straddling both districts, half in each, with its people split by area.
    straddle = gpd.GeoDataFrame(
        {
            "TotalPM25": [4.0, 10.0],
            "TotalPop": [100.0, 100.0],
            **{column: [0.0, 0.0] for column in ("PrimaryPM25", "pSO4", "pNO3", "pNH4", "SOA")},
        },
        geometry=[box(0, 0, 1.5, 1), box(1.5, 0, 2, 1)],
        crs="EPSG:4326",
    )
    exposure = admin_exposure(straddle, units).set_index("admin_id")
    assert exposure.loc["R-W", "TotalPM25"] == pytest.approx(4.0)
    # East holds a third of the first cell (33.3 people at 4) and all of the second (100 at 10).
    assert exposure.loc["R-E", "TotalPM25"] == pytest.approx((100 / 3 * 4 + 100 * 10) / (400 / 3))
    empty = admin_exposure(_cells(2.0, 6.0, people=(0.0, 0.0)), units)
    assert empty["weighting"].eq("area").all()


def test_gcam_population_is_split_by_the_baseline_shares(tmp_path: Path) -> None:
    baseline = load_baseline(_baseline(tmp_path))
    rows, used = unit_population(baseline, 2050, gcam={2030: 900.0, 2050: 800.0})
    assert used == 2030
    assert rows["population"].sum() == pytest.approx(800.0)
    assert rows.groupby("admin_id")["population"].sum()["R-E"] == pytest.approx(600.0)
    own, _ = unit_population(baseline, 2030, source="baseline")
    assert own["population"].sum() == pytest.approx(1200.0)


def _run(tmp_path: Path, monkeypatch, *, population: dict | None = None) -> Path:
    outputs = {("ref", 2030): _cells(10.0, 20.0), ("policy", 2030): _cells(5.0, 10.0)}
    jobs = [
        {"scenario": scenario, "year": year, "output": tmp_path / f"{scenario}.shp"}
        for scenario, year in outputs
    ]
    monkeypatch.setattr(assess, "_complete_jobs", lambda _path: (jobs, {"num_iterations": 0}))
    monkeypatch.setattr(assess, "read_output", lambda path: outputs[(Path(path).stem, 2030)])
    activity = tmp_path / "activity"
    activity.mkdir()
    totals = population or {"ref": {"2030": 0.4}, "policy": {"2030": 0.4}}
    scenarios = [
        {"label": label, "population_thousands": years} for label, years in totals.items()
    ]
    (activity / "manifest.json").write_text(json.dumps({"scenarios": scenarios}))
    return activity


def test_health_step_reports_every_level_and_compares_with_the_reference(
    tmp_path: Path, monkeypatch
) -> None:
    activity = _run(tmp_path, monkeypatch)
    baseline = load_baseline(_baseline(tmp_path / "baseline", crfs=True))
    manifest = assess.run_health(
        tmp_path / "run_jobs.json", activity, baseline, tmp_path / "health", reference="ref"
    )
    status = pd.read_csv(tmp_path / "health" / "crf_status.csv").set_index("crf_id")["status"]
    assert status["peng_krewski_2009_all_cause"] == "complete"
    assert status["regional_cohort"] == "complete"
    assert status["gemm_2018_ncd_lri_with_china"].startswith("blocked")

    deaths = pd.read_csv(tmp_path / "health" / "deaths.csv")
    assert set(deaths["level"]) == {"district", "province", "region"}
    krewski = deaths.loc[deaths["crf_id"].eq("peng_krewski_2009_all_cause")]
    by_level = krewski.groupby(["level", "scenario"])["deaths"].sum()
    assert by_level["region", "ref"] == pytest.approx(by_level["district", "ref"])
    assert by_level["province", "ref"] == pytest.approx(by_level["region", "ref"])

    avoided = pd.read_csv(tmp_path / "health" / "avoided_deaths.csv")
    region = avoided.loc[
        avoided["level"].eq("region") & avoided["crf_id"].eq(krewski.crf_id.iloc[0])
    ]
    expected = by_level["region", "ref"] - by_level["region", "policy"]
    assert region["avoided_deaths"].iloc[0] == pytest.approx(expected)
    assert expected > 0

    exposure = pd.read_csv(tmp_path / "health" / "exposure.csv")
    ref_region = exposure.loc[exposure["level"].eq("region") & exposure["scenario"].eq("ref")]
    assert ref_region["TotalPM25"].iloc[0] == pytest.approx((100 * 10 + 300 * 20) / 400)
    assert json.loads(manifest.read_text())["inmap_converged"]

    write_report(tmp_path / "health", baseline, tmp_path / "figures", tmp_path / "tables")
    assert (tmp_path / "figures" / "avoided_deaths_map_policy_2030.png").is_file()


def test_health_step_needs_gcam_population_unless_told_otherwise(
    tmp_path: Path, monkeypatch
) -> None:
    activity = _run(tmp_path, monkeypatch, population={"ref": {}, "policy": {}})
    baseline = load_baseline(_baseline(tmp_path / "baseline"))
    with pytest.raises(assess.HealthStepError, match="GCAM gives no population"):
        assess.run_health(
            tmp_path / "run_jobs.json", activity, baseline, tmp_path / "h", reference="ref"
        )
    manifest = assess.run_health(
        tmp_path / "run_jobs.json",
        activity,
        baseline,
        tmp_path / "h",
        reference="ref",
        population_source="baseline",
    )
    assert json.loads(manifest.read_text())["warnings"]


def test_years_used_records_gcam_population_only_when_it_is_the_total_used(
    tmp_path: Path, monkeypatch
) -> None:
    activity = _run(tmp_path, monkeypatch)
    baseline = load_baseline(_baseline(tmp_path / "baseline"))
    for source, expected in (("gcam", 400.0), ("baseline", None)):
        manifest = assess.run_health(
            tmp_path / "run_jobs.json",
            activity,
            baseline,
            tmp_path / source,
            reference="ref",
            population_source=source,
        )
        used = json.loads(manifest.read_text())["years_used"]["ref 2030"]
        assert used["gcam_population"] == expected


def test_check_package_warns_on_a_crf_role_other_than_primary_or_sensitivity(
    tmp_path: Path,
) -> None:
    from aphiam.run.check_package import check_package

    directory = _baseline(tmp_path / "baseline", crfs=True, region="Testland")
    crfs = pd.read_csv(directory / "crfs.csv")
    assert set(crfs["specification_role"]) == {"primary"}
    assert not any("specification_role" in w for w in check_package(directory)["warnings"])
    crfs.assign(specification_role="korea_lower_sensitivity").to_csv(
        directory / "crfs.csv", index=False
    )
    warnings = check_package(directory)["warnings"]
    assert any("specification_role holds ['korea_lower_sensitivity']" in w for w in warnings)


def test_years_past_the_reference_are_named_not_dropped_silently() -> None:
    """aphiam-R5: a scenario can run past the reference's last period, with no comparison."""
    exposures = pd.DataFrame(
        {
            "scenario": ["ref", "ref", "nz", "nz", "nz", "nz"],
            "year": [2021, 2050, 2021, 2050, 2075, 2100],
            "admin_id": ["R-W"] * 6,
        }
    )
    unmatched = assess.years_without_reference(exposures, "ref")
    assert unmatched == {"nz": [2075, 2100]}
    assert assess.years_without_reference(exposures, "nz") == {}
    warning = assess.unmatched_warning(unmatched, "ref")
    assert "'ref' has no simulation for nz [2075, 2100]" in warning
    deaths = exposures.assign(level="region", area_id="R", area_name="R", crf_id="c", deaths=1.0)
    compared = assess.avoided(deaths.drop(columns="admin_id"), "ref")
    assert sorted(compared["year"]) == [2021, 2050]
