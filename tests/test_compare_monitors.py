from __future__ import annotations

import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from aphiam.compare.monitors import (
    OUTPUT_FILES,
    GridConfig,
    compare_inmap,
    interpolate_residuals,
    monitor_grid_comparison,
    read_observations,
    select_monitors,
)
from aphiam.run.methods import build_methods
from aphiam.run.providers import ProviderError, Region, load_region
from aphiam.run.steps import compare, compare_settings

REQUIRED = [
    "station_id",
    "year",
    "pollutant",
    "unit",
    "annual_mean",
    "analysis_ready",
    "latitude",
    "longitude",
]


def _annual() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "station_id": ["A", "B"],
            "year": [2021, 2021],
            "pollutant": ["PM25", "PM25"],
            "unit": ["ug/m3", "ug/m3"],
            "annual_mean": [12.0, 25.0],
            "analysis_ready": [True, True],
            "latitude": [36.5, 36.5],
            "longitude": [126.5, 127.5],
        }
    )


def _grid() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"TotalPM25": [10.0, 20.0]},
        geometry=[box(126.0, 36.0, 127.0, 37.0), box(127.0, 36.0, 128.0, 37.0)],
        crs="EPSG:4326",
    )


def _fine_grid() -> gpd.GeoDataFrame:
    """Eight 0.5-degree cells over 126-128 E, 36-37 N, all at 10 ug/m3."""
    cells = [
        box(x, y, x + 0.5, y + 0.5)
        for x in np.arange(126.0, 128.0, 0.5)
        for y in np.arange(36.0, 37.0, 0.5)
    ]
    return gpd.GeoDataFrame(
        {"TotalPM25": np.full(len(cells), 10.0)}, geometry=cells, crs="EPSG:4326"
    )


def _monitors(count: int = 20, *, unlocated: int = 0, outside: int = 0) -> pd.DataFrame:
    """``count`` ready PM25 monitors inside the fine grid. The first ``unlocated`` have no
    coordinates and the next ``outside`` sit east of the grid."""
    rows = []
    for index in range(count):
        lon = 126.05 + (index % 5) * 0.4
        lat = 36.05 + (index // 5 % 4) * 0.2
        if unlocated <= index < unlocated + outside:
            lon = 129.5
        has_place = index >= unlocated
        rows.append(
            {
                "station_id": f"M{index:02d}",
                "year": 2021,
                "pollutant": "PM25",
                "unit": "ug/m3",
                "annual_mean": 20.0 + index,
                "analysis_ready": True,
                "latitude": lat if has_place else np.nan,
                "longitude": lon if has_place else np.nan,
            }
        )
    return pd.DataFrame(rows)


def _mixed() -> pd.DataFrame:
    """24 monitors, one left out for each reason: M00 not ready, M01 without a mean, M02
    without coordinates, M03 traffic, and M04, selected but east of the grid."""
    table = _monitors(24)
    table["station_type"] = "background"
    table.loc[0, ["analysis_ready", "annual_mean"]] = [False, np.nan]
    table.loc[1, "annual_mean"] = np.nan
    table.loc[2, ["latitude", "longitude"]] = np.nan
    table.loc[3, "station_type"] = "traffic"
    table.loc[4, "longitude"] = 129.5
    return table


def _observations(
    directory: Path,
    schema: str = "aphiam/airquality-obs/2",
    table: pd.DataFrame | None = None,
    **manifest_keys: object,
) -> Path:
    directory.mkdir()
    table = _annual() if table is None else table
    path = directory / "annual.parquet"
    table.to_parquet(path)
    manifest = {
        "schema": schema,
        "table": {
            "path": "annual.parquet",
            "rows": len(table),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
        "required_columns": REQUIRED,
    } | manifest_keys
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return directory


def _compare(tmp_path: Path, table: pd.DataFrame, name: str = "compare", **options):
    shapefile = tmp_path / "concentrations.shp"
    if not shapefile.is_file():
        _fine_grid().to_file(shapefile)
    path = compare_inmap(
        observations_dir=_observations(tmp_path / f"obs_{name}", table=table),
        inmap_output=shapefile,
        year=2021,
        output_dir=tmp_path / name,
        **options,
    )
    return json.loads(path.read_text())


def test_residual_not_observed_surface_is_interpolated() -> None:
    comparison, grid = monitor_grid_comparison(_annual(), _grid(), year=2021)
    fused = interpolate_residuals(comparison, grid, GridConfig(neighbor_count=1))
    assert sorted(comparison["residual_ugm3"]) == [2.0, 5.0]
    assert fused["fused_pm25_ugm3"].tolist() == [12.0, 25.0]


def test_comparison_reads_the_observations_and_writes_diagnostics(tmp_path: Path) -> None:
    _grid().to_file(tmp_path / "concentrations.shp")
    manifest = compare_inmap(
        observations_dir=_observations(tmp_path / "obs"),
        inmap_output=tmp_path / "concentrations.shp",
        year=2021,
        output_dir=tmp_path / "compare",
    )
    payload = json.loads(manifest.read_text())
    assert payload["diagnostics"]["monitor_count"] == 2
    assert payload["diagnostics"]["mean_residual_ugm3"] == pytest.approx(3.5)
    assert (tmp_path / "compare" / "monitor_model_comparison.csv").is_file()
    with pytest.raises(ValueError, match="no 2030"):
        compare_inmap(
            observations_dir=tmp_path / "obs",
            inmap_output=tmp_path / "concentrations.shp",
            year=2030,
            output_dir=tmp_path / "v2",
        )


def test_comparison_refuses_another_schema(tmp_path: Path) -> None:
    _grid().to_file(tmp_path / "concentrations.shp")
    with pytest.raises(ValueError, match="schema"):
        compare_inmap(
            observations_dir=_observations(tmp_path / "obs", "other/1"),
            inmap_output=tmp_path / "concentrations.shp",
            year=2021,
            output_dir=tmp_path / "compare",
        )


def test_read_observations_rejects_sha256_mismatch(tmp_path: Path) -> None:
    directory = _observations(tmp_path / "obs")
    manifest = json.loads((directory / "manifest.json").read_text())
    actual = manifest["table"]["sha256"]
    manifest["table"]["sha256"] = "0" * 64
    (directory / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=f"sha256 {actual}, but manifest.json says 0000"):
        read_observations(directory)
    annual, _ = read_observations(directory, verify=False)
    assert len(annual) == 2


def test_read_observations_rejects_row_count_mismatch(tmp_path: Path) -> None:
    directory = _observations(tmp_path / "obs")
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["table"]["rows"] = 3
    (directory / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="has 2 rows, but manifest.json says 3"):
        read_observations(directory)


def test_select_monitors_counts_each_exclusion_reason() -> None:
    selected, summary, excluded = select_monitors(_mixed(), year=2021)
    assert dict(zip(excluded["station_id"], excluded["reason"])) == {
        "M00": "not_analysis_ready",
        "M01": "no_annual_mean",
        "M02": "no_coordinates",
        "M03": "station_type_excluded",
    }
    counts = {
        "rows": 24,
        "analysis_ready": 23,
        "with_annual_mean": 22,
        "with_coordinates": 21,
        "station_type_excluded": 1,
        "selected": 20,
        "ready_unlocated": 1,
    }
    assert {key: summary[key] for key in counts} == counts
    assert summary["ready_unlocated_share"] == pytest.approx(1 / 23)
    assert len(selected) == 20 and "M04" in set(selected["station_id"])
    # A missing or "unknown" station type is kept, and counted.
    table = _mixed()
    table.loc[5, "station_type"] = None
    table.loc[6, "station_type"] = "unknown"
    _, summary, _ = select_monitors(table, year=2021)
    assert summary["selected"] == 20 and summary["station_type_unknown"] == 2
    # Excluding unknown leaves out the missing type with the written one.
    _, summary, excluded = select_monitors(
        table, year=2021, exclude_station_types=("traffic", "unknown")
    )
    assert summary["station_type_excluded"] == 3 and summary["selected"] == 18
    assert set(excluded.loc[excluded["reason"].eq("station_type_excluded"), "station_id"]) == {
        "M03",
        "M05",
        "M06",
    }


def test_compare_fails_above_unlocated_share_and_passes_below(tmp_path: Path) -> None:
    # 1 of 20 (5%) is at the limit and passes, but 2 of 20 (10%) is above it.
    payload = _compare(tmp_path, _monitors(20, unlocated=1), "one")
    assert payload["selection"]["ready_unlocated_share"] == pytest.approx(0.05)
    with pytest.raises(ValueError, match=r"2 of 20 analysis-ready PM25 .* \(10\.0%\).*M00, M01"):
        _compare(tmp_path, _monitors(20, unlocated=2), "two")
    # A region config can accept a larger loss, explicitly.
    payload = _compare(tmp_path, _monitors(20, unlocated=6), "six", max_unlocated_share=0.3)
    assert payload["selection"]["ready_unlocated"] == 6
    assert payload["selection"]["threshold"] == 0.3
    with pytest.raises(ValueError, match="6 of 20"):
        _compare(tmp_path, _monitors(20, unlocated=6), "six_default")
    # Ready monitors without a mean as well as coordinates are counted and named too.
    table = _monitors(40, unlocated=4)
    table.loc[0:2, "annual_mean"] = np.nan
    with pytest.raises(ValueError, match=r"4 of 40 .*Without coordinates: M00, M01, M02, M03$"):
        _compare(tmp_path, table, "no_mean_either")


def test_a_comparison_that_stops_leaves_no_earlier_result(tmp_path: Path) -> None:
    # A first run succeeds. The same folder is then compared with a stricter share, which
    # stops. The methods paragraph, the report and the app must not find the first result.
    run_dir = tmp_path / "run"
    _fine_grid().to_file(tmp_path / "concentrations.shp")
    arguments = {
        "observations_dir": _observations(tmp_path / "obs", table=_monitors(20, unlocated=1)),
        "inmap_output": tmp_path / "concentrations.shp",
        "year": 2021,
        "output_dir": run_dir / "compare",
    }
    compare_inmap(**arguments)
    written = sorted(path.name for path in (run_dir / "compare").iterdir())
    assert written == sorted(OUTPUT_FILES.values())
    assert "compared with 19 of 20" in build_methods(run_dir)["paragraph"]

    with pytest.raises(ValueError, match="1 of 20 analysis-ready"):
        compare_inmap(**arguments, max_unlocated_share=0.01)
    assert not any((run_dir / "compare").iterdir())
    assert "compared with" not in build_methods(run_dir)["paragraph"]


def test_compare_fails_when_too_many_monitors_fall_outside_the_grid(tmp_path: Path) -> None:
    payload = _compare(tmp_path, _monitors(20, outside=1), "one")
    assert payload["selection"]["outside_grid"] == 1 and payload["selection"]["used"] == 19
    with pytest.raises(ValueError, match="2 of 20 selected PM25 monitors in 2021 fall outside"):
        _compare(tmp_path, _monitors(20, outside=2), "two")


def test_compare_refuses_a_monitor_repeated_in_the_year(tmp_path: Path) -> None:
    # A second M00 east of the grid would be neither compared nor counted outside the grid.
    table = _monitors(20)
    repeat = table.iloc[[0]].assign(longitude=129.5)
    with pytest.raises(ValueError, match=r"repeats 1 PM25 monitors in 2021: M00"):
        _compare(tmp_path, pd.concat([table, repeat], ignore_index=True))
    # The same monitor in another year is not a repeat.
    other_year = table.iloc[[0]].assign(year=2020)
    payload = _compare(tmp_path, pd.concat([table, other_year], ignore_index=True), "years")
    selection = payload["selection"]
    assert selection["used"] + selection["outside_grid"] == selection["selected"] == 20


def test_compare_writes_selection_and_monitors_excluded_csv(tmp_path: Path) -> None:
    payload = _compare(tmp_path, _mixed())
    selection = payload["selection"]
    assert {key: selection[key] for key in ("analysis_ready", "selected", "outside_grid")} == {
        "analysis_ready": 23,
        "selected": 20,
        "outside_grid": 1,
    }
    assert selection["used"] == payload["diagnostics"]["monitor_count"] == 19
    assert selection["threshold"] == 0.05
    assert selection["exclude_station_types"] == ["traffic", "industrial"]
    excluded = pd.read_csv(tmp_path / "compare" / payload["outputs"]["excluded"])
    assert excluded.set_index("station_id")["reason"].to_dict() == {
        "M00": "not_analysis_ready",
        "M01": "no_annual_mean",
        "M02": "no_coordinates",
        "M03": "station_type_excluded",
        "M04": "outside_grid",
    }
    observations = payload["observations"]
    assert observations["table_rows"] == 24 and observations["table_sha256_checked"] is True
    assert len(observations["table_sha256"]) == 64


def test_compare_copies_the_observation_manifest_provenance(tmp_path: Path) -> None:
    _fine_grid().to_file(tmp_path / "concentrations.shp")
    observations = _observations(
        tmp_path / "obs",
        table=_monitors(20),
        qc={"masking": "hard-invalid values only"},
        coverage=[{"year": 2021, "pollutant": "PM25", "rows": 20}],
        inputs={"archives": {"2021": {"sha256": "ab"}}},
    )
    path = compare_inmap(
        observations_dir=observations,
        inmap_output=tmp_path / "concentrations.shp",
        year=2021,
        output_dir=tmp_path / "compare",
    )
    copied = json.loads(path.read_text())["observations"]
    assert copied["qc"] == {"masking": "hard-invalid values only"}
    assert copied["coverage"][0]["rows"] == 20
    assert copied["inputs"]["archives"]["2021"]["sha256"] == "ab"


def test_traffic_and_industrial_excluded_by_default_and_all_sites_sensitivity_reported(
    tmp_path: Path,
) -> None:
    table = _monitors(20)
    table["station_type"] = ["traffic", "traffic", "industrial", None] + ["background"] * 16
    payload = _compare(tmp_path, table)
    selection, diagnostics = payload["selection"], payload["diagnostics"]
    assert selection["station_type_excluded"] == 3 and selection["used"] == 17
    assert selection["station_type_unknown"] == 1
    assert set(diagnostics["by_station_type"]) == {"background", "unknown"}
    every = diagnostics["all_stations"]
    assert every["monitor_count"] == 20
    assert every["by_station_type"]["traffic"]["monitor_count"] == 2
    assert every["by_station_type"]["industrial"]["mean_residual_ugm3"] == pytest.approx(
        22.0 - 10.0
    )
    # Nothing excluded, so no sensitivity case.
    payload = _compare(tmp_path, table, "every", exclude_station_types=())
    assert payload["selection"]["used"] == 20 and payload["diagnostics"]["all_stations"] is None


def test_output_without_station_type_column_is_still_compared(tmp_path: Path) -> None:
    payload = _compare(tmp_path, _monitors(20))
    selection = payload["selection"]
    assert selection["station_type_column"] is False and selection["station_type_unknown"] is None
    assert selection["station_type_excluded"] == 0 and selection["used"] == 20
    assert payload["diagnostics"]["by_station_type"] is None
    assert payload["diagnostics"]["all_stations"] is None


def test_per_cell_statistics_average_monitors_sharing_a_cell(tmp_path: Path) -> None:
    # Two monitors share the west cell (residuals 2 and 4), and one is alone in the east (15).
    table = pd.DataFrame(
        {
            "station_id": ["A", "B", "C"],
            "year": 2021,
            "pollutant": "PM25",
            "unit": "ug/m3",
            "annual_mean": [12.0, 14.0, 35.0],
            "analysis_ready": True,
            "latitude": [36.4, 36.6, 36.5],
            "longitude": [126.4, 126.6, 127.5],
        }
    )
    _grid().to_file(tmp_path / "concentrations.shp")
    path = compare_inmap(
        observations_dir=_observations(tmp_path / "obs", table=table),
        inmap_output=tmp_path / "concentrations.shp",
        year=2021,
        output_dir=tmp_path / "compare",
    )
    diagnostics = json.loads(path.read_text())["diagnostics"]
    assert diagnostics["mean_residual_ugm3"] == pytest.approx(7.0)
    assert diagnostics["per_cell"] == {
        "cell_count": 2,
        "mean_residual_ugm3": pytest.approx(9.0),
        "rmse_ugm3": pytest.approx(np.sqrt((3.0**2 + 15.0**2) / 2)),
    }
    assert diagnostics["cells_with_multiple_monitors"] == 1
    assert diagnostics["monitors_in_shared_cells"] == 2
    cells = pd.read_csv(tmp_path / "compare" / "cell_residuals.csv")
    assert sorted(cells["monitor_count"]) == [1, 2]


def test_region_compare_settings_have_defaults_and_refuse_bad_values(tmp_path: Path) -> None:
    def settings(**compare: object) -> dict:
        region = Region("x", "X", tmp_path / "x.yaml", {}, {"compare": compare})
        return compare_settings(region)

    defaults = {
        "max_unlocated_share": 0.05,
        "exclude_station_types": ("traffic", "industrial"),
        "observed_column": "annual_mean",
    }
    assert settings(year=2021) == defaults
    assert settings(exclude_station_types=[])["exclude_station_types"] == ()
    with pytest.raises(ProviderError, match="max_unlocated_share"):
        settings(max_unlocated_share=5)
    with pytest.raises(ProviderError, match=r"names \['roadside'\]"):
        settings(exclude_station_types=["roadside"])
    with pytest.raises(ProviderError, match="now exclude_station_types"):
        settings(exclude_site_types=["traffic"])
    # The compare step itself refuses an old validation: section, before it looks for a year.
    old = Region(
        "x", "X", tmp_path / "x.yaml", {"air_quality": None}, {"validation": {"year": 2021}}
    )
    with pytest.raises(ProviderError, match="validation: section is now compare:"):
        compare(old, None)
    with pytest.raises(ProviderError, match="list of station types"):
        settings(exclude_station_types="traffic")
    # Korea writes the defaults out.
    assert compare_settings(load_region("korea")) == defaults


def test_run_compare_passes_the_region_compare_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from aphiam.run import steps as run

    # 6 of 20 ready monitors unlocated (30%), a traffic monitor, and a companion column.
    table = _monitors(20, unlocated=6)
    table["station_type"] = "background"
    table.loc[10, "station_type"] = "traffic"
    table["annual_mean_excl_dust"] = table["annual_mean"] - 5.0
    observations = _observations(tmp_path / "obs", table=table)
    monkeypatch.setattr(run, "fixed_data", lambda *args, **kwargs: observations)
    run_dir = tmp_path / "run"
    shapefile = run_dir / "inmap" / "outputs" / "ref" / "2021" / "concentrations.shp"
    shapefile.parent.mkdir(parents=True)
    _fine_grid().to_file(shapefile)

    def region(**compare: object) -> Region:
        settings = {"compare": {"year": 2021} | compare}
        return Region("x", "X", tmp_path / "x.yaml", {"air_quality": None}, settings)

    options = run.RunOptions(run_dir=run_dir)
    with pytest.raises(ValueError, match=r"6 of 20 .*\(30\.0%\)"):
        run.compare(region(), options)
    run.compare(
        region(
            max_unlocated_share=0.3,
            exclude_station_types=[],
            observed_column="annual_mean_excl_dust",
        ),
        options,
    )
    selection = json.loads((run_dir / "compare" / "manifest.json").read_text())["selection"]
    assert selection["threshold"] == 0.3
    assert selection["exclude_station_types"] == [] and selection["station_type_excluded"] == 0
    assert selection["observed_column"] == "annual_mean_excl_dust" and selection["used"] == 14
    comparison = pd.read_csv(run_dir / "compare" / "monitor_model_comparison.csv")
    assert sorted(comparison["observed_pm25_ugm3"]) == [float(15 + i) for i in range(6, 20)]


def test_run_compare_records_whether_inmap_converged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from aphiam.run import steps as run

    observations = _observations(tmp_path / "obs", table=_monitors(20))
    monkeypatch.setattr(run, "fixed_data", lambda *args, **kwargs: observations)
    run_dir = tmp_path / "run"
    shapefile = run_dir / "inmap" / "outputs" / "ref" / "2021" / "concentrations.shp"
    shapefile.parent.mkdir(parents=True)
    _fine_grid().to_file(shapefile)
    region = Region(
        "x", "X", tmp_path / "x.yaml", {"air_quality": None}, {"compare": {"year": 2021}}
    )
    for iterations, converged in ((2, False), (0, True)):
        (run_dir / "inmap" / "run_jobs.json").write_text(
            json.dumps({"num_iterations": iterations})
        )
        run.compare(region, run.RunOptions(run_dir=run_dir))
        manifest = json.loads((run_dir / "compare" / "manifest.json").read_text())
        assert manifest["inmap_converged"] is converged
        printed = capsys.readouterr().out
        assert ("stopped after 2 iterations" in printed) is not converged
        assert (manifest["inmap_note"] is None) is converged


def test_methods_say_how_many_monitors_were_compared(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    payload = _compare(tmp_path, _mixed())
    (run_dir / "compare").mkdir(parents=True)
    (run_dir / "compare" / "manifest.json").write_text(json.dumps(payload))
    assert (
        "InMAP PM2.5 for 2021 was compared with 19 of 23 analysis-ready monitors (1 without an "
        "annual mean; 1 without coordinates; 1 traffic or industrial monitor excluded; 1 outside "
        "the InMAP grid)." in build_methods(run_dir)["paragraph"]
    )
    payload["selection"]["observed_column"] = "annual_mean_excl_dust"
    (run_dir / "compare" / "manifest.json").write_text(json.dumps(payload))
    assert (
        "InMAP PM2.5 for 2021 was compared with the annual_mean_excl_dust of 19 of 23 "
        "analysis-ready monitors (1 without a value in annual_mean_excl_dust;"
        in build_methods(run_dir)["paragraph"]
    )
