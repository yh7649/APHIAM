from __future__ import annotations

import json
import os
from pathlib import Path
import shutil

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
from test_correction_fields import regridded_rows, write_netcdf
from test_health_step import _baseline, _cells, _run

from aphiam.correction.evaluation import metrics
from aphiam.correction.fields import grid_fingerprint
from aphiam.correction.settings import CorrectionError, parse
from aphiam.correction.step import build_correction, check_current, read_base, shapefile_sha256
from aphiam.correction.terms import CorrectionTerms, read_terms

COMPONENTS = ("PrimaryPM25", "pSO4", "pNO3", "pNH4", "SOA")
# Four 1-degree cells: (126, 36), (127, 36), (126, 37), (127, 37), west to east, then north.
CELLS = [(126, 36, 127, 37), (127, 36, 128, 37), (126, 37, 127, 38), (127, 37, 128, 38)]
DOMAIN = (126.0, 36.0, 128.0, 38.0)


def _grid(values, cells=CELLS) -> gpd.GeoDataFrame:
    frame = gpd.GeoDataFrame(
        {"TotalPM25": values, "TotalPop": 100.0},
        geometry=[box(*cell) for cell in cells],
        crs="EPSG:4326",
    )
    frame["PrimaryPM25"] = frame["TotalPM25"]
    for name in COMPONENTS[1:]:
        frame[name] = 0.0
    return frame


def _satellite(folder: Path, cell_values: list[float], year: int) -> Path:
    """0.5-degree pixels over 125-129 E, 35-39 N: each cell's four pixels hold its value."""
    values = np.full((8, 8), 50.0)
    for (west, south, _, _), value in zip(CELLS, cell_values):
        column, row = int((west - 125) * 2), int((south - 35) * 2)
        values[row : row + 2, column : column + 2] = value
    folder.mkdir(exist_ok=True)
    return write_netcdf(folder / f"sat_{year}.nc", values, 125.0, 35.0, 0.5)


def _monitors(year: int = 2021) -> pd.DataFrame:
    rows = [
        ("A", 126.5, 36.5, 18.0, "urban"),
        ("B", 127.5, 36.5, 33.0, "urban"),
        ("C", 126.5, 37.5, 24.0, "background"),
        ("D", 127.5, 37.5, 14.0, "urban"),
        ("E", 126.6, 36.6, 40.0, "traffic"),  # left out, as the comparison does
    ]
    return pd.DataFrame(
        [
            {
                "station_id": station,
                "year": year,
                "pollutant": "PM25",
                "unit": "ug/m3",
                "annual_mean": observed,
                "analysis_ready": True,
                "longitude": lon,
                "latitude": lat,
                "station_type": kind,
            }
            for station, lon, lat, observed, kind in rows
        ]
    )


def _block(**changes) -> dict:
    block = {
        "status": "provisional",
        "form": "additive",
        "base": {"kind": "run", "scenario": "ref", "year": 2021},
        "target": {
            "kind": "satellite",
            "files_dir": "unused",
            "file_pattern": "sat_{year}.nc",
            "variable": "PM25",
            "years": [2021],
            "min_valid_share": 0.0,
        },
        "evaluation": {
            "metrics": ["n", "mean_bias", "nmb", "nme", "rmse", "r"],
            "held_out": "external_target",
        },
        "missing": "none",
        "domain_margin_degrees": 0.0,
    }
    return block | changes


RECORD = {"kind": "run", "scenario": "ref", "year": 2021, "path": None, "sha256": {}}


def _build(tmp_path: Path, block: dict, *, base=None, files=None, **kwargs) -> dict:
    base = _grid([5.0, 10.0, 8.0, 12.0]) if base is None else base
    if files is None:
        files = {2021: [_satellite(tmp_path / "sat", [20.0, 30.0, 25.0, np.nan], 2021)]}
    path = build_correction(
        parse(block),
        run_grid=kwargs.pop("run_grid", base),
        base=base,
        base_record=RECORD,
        domain_bounds=DOMAIN,
        output_dir=tmp_path / "correction",
        target_files=files,
        annual=kwargs.pop("annual", _monitors()),
        **kwargs,
    )
    return json.loads(path.read_text())


def test_satellite_terms_correct_the_base_run_and_are_evaluated_by_hand(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    manifest = _build(tmp_path, _block())
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert terms["term"].tolist()[:3] == pytest.approx([15.0, 20.0, 17.0])
    assert np.isnan(terms["term"].iloc[3])
    assert terms["term_status"].tolist() == ["target", "target", "target", "no_target"]
    assert terms["target_valid_share"].tolist() == pytest.approx([1.0, 1.0, 1.0, 0.0])
    assert manifest["counts"]["corrected"] == 3 and manifest["counts"]["no_target"] == 1
    assert manifest["target"]["files"][0]["sha256"]
    assert manifest["status"] == "provisional" and manifest["decisions"] == [
        "aphiam-M4",
        "aphiam-M5",
        "aphiam-M6",
        "aphiam-M7",
    ]

    table = pd.read_csv(tmp_path / "correction" / "evaluation.csv")
    overall = table.loc[table["monitors"].eq("all")].set_index("field")
    observed = np.array([18.0, 33.0, 24.0, 14.0])
    raw = np.array([5.0, 10.0, 8.0, 12.0])
    corrected = np.array([20.0, 30.0, 25.0, 12.0])  # D's cell has no satellite value
    for field, modeled in (("raw", raw), ("corrected", corrected)):
        difference = modeled - observed
        assert overall.loc[field, "n"] == 4
        assert overall.loc[field, "mean_bias"] == pytest.approx(difference.mean())
        assert overall.loc[field, "nmb"] == pytest.approx(difference.sum() / 89 * 100)
        assert overall.loc[field, "nme"] == pytest.approx(np.abs(difference).sum() / 89 * 100)
        assert overall.loc[field, "rmse"] == pytest.approx(np.sqrt((difference**2).mean()))
        m, o = modeled - modeled.mean(), observed - observed.mean()
        r = (m * o).sum() / np.sqrt((m**2).sum() * (o**2).sum())
        assert overall.loc[field, "r"] == pytest.approx(r)
    assert overall.loc["raw", "rmse"] == pytest.approx(np.sqrt(239.5))
    assert overall.loc["corrected", "rmse"] == pytest.approx(np.sqrt(4.5))
    assert set(table["monitors"]) == {"all", "station_type:urban", "station_type:background"}
    assert manifest["evaluation"]["selection"]["station_type_excluded"] == 1


def test_metrics_skip_pairs_without_a_value() -> None:
    values = metrics([1.0, 3.0, np.nan], [2.0, 2.0, 5.0], ["n", "mean_bias", "nmb", "r"])
    assert values == {"n": 2, "mean_bias": 0.0, "nmb": 0.0, "r": None}


def test_cells_without_a_satellite_value_can_take_the_nearest_term(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    manifest = _build(tmp_path, _block(missing="nearest"))
    assert manifest["counts"]["nearest"] == 1 and manifest["counts"]["corrected"] == 4
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert terms["term"].iloc[3] in (pytest.approx(20.0), pytest.approx(17.0))


def test_ratio_terms_and_years_averaged_with_an_alternative_evaluated(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    files = {
        2020: [_satellite(tmp_path / "sat", [10.0, 20.0, 16.0, np.nan], 2020)],
        2021: [_satellite(tmp_path / "sat", [20.0, 30.0, 24.0, 6.0], 2021)],
    }
    block = _block(form="ratio")
    block["target"] = block["target"] | {"years": [2020, 2021]}
    block["evaluation"] = block["evaluation"] | {"alternative_years": [[2021]]}
    _build(tmp_path, block, files=files)
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    # The mean of the years with a value, over the base.
    assert terms["term"].tolist() == pytest.approx([15 / 5, 25 / 10, 20 / 8, 6 / 12])
    assert terms["target_years_with_value"].tolist() == [2, 2, 2, 1]
    fields = set(pd.read_csv(tmp_path / "correction" / "evaluation.csv")["field"])
    assert fields == {"raw", "corrected", "corrected_years_2021"}
    monitors = pd.read_csv(tmp_path / "correction" / "evaluation_monitors.csv")
    assert monitors["corrected_years_2021"].tolist() == pytest.approx([20.0, 30.0, 24.0, 6.0])


def test_a_base_on_another_grid_is_refused_unless_regridding_is_asked_for(tmp_path) -> None:
    pytest.importorskip("rasterio")
    coarse = _grid([10.0], cells=[(126, 36, 128, 38)])
    run_grid = _grid([1.0, 1.0, 1.0, 1.0])
    with pytest.raises(CorrectionError, match="another grid"):
        _build(tmp_path, _block(), base=coarse, run_grid=run_grid)
    manifest = _build(
        tmp_path, _block(grid_mismatch="area_weighted"), base=coarse, run_grid=run_grid
    )
    assert manifest["grid"]["base_regridded"] and manifest["grid"]["method"]
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert terms["base_pm25"].tolist() == pytest.approx([10.0] * 4)
    # Without the run's own simulation to evaluate, the evaluation says why it was skipped.
    assert "skipped" in manifest["evaluation"]


def test_an_external_inmap_output_can_be_the_base(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    external = gpd.GeoDataFrame(
        {"TotalPM25": [4.0, 4.0, 4.0, 4.0]},
        geometry=[box(*cell) for cell in CELLS],
        crs="EPSG:4326",
    )
    external.to_file(tmp_path / "external_base_2021.shp")
    base = read_base(tmp_path / "external_base_2021.shp", "TotalPM25")
    own = _grid([5.0, 10.0, 8.0, 12.0])
    block = _block(base={"kind": "shapefile", "path": str(tmp_path / "external_base_2021.shp")})
    block["evaluation"] |= {"scenario": "ref", "year": 2021}
    manifest = _build(
        tmp_path,
        block,
        base=base,
        run_grid=own,
        evaluated=own,
        evaluated_record=RECORD,
    )
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert terms["term"].tolist()[:3] == pytest.approx([16.0, 26.0, 21.0])
    monitors = pd.read_csv(tmp_path / "correction" / "evaluation_monitors.csv")
    # The run's own simulation plus the external run's offset.
    assert monitors["raw"].tolist() == pytest.approx([5.0, 10.0, 8.0, 12.0])
    assert monitors["corrected"].tolist()[:3] == pytest.approx([21.0, 36.0, 29.0])
    assert manifest["evaluated_run"]["scenario"] == "ref"
    with pytest.raises(CorrectionError, match="has no TotalPM2 column"):
        read_base(tmp_path / "external_base_2021.shp", "TotalPM2")


def test_a_regridded_table_on_the_run_grid_is_a_target(tmp_path: Path) -> None:
    regridded_rows(
        CELLS, {2019: [20.0, 30.0, 25.0, np.nan], 2020: [20.0, 30.0, 25.0, np.nan]}
    ).to_csv(tmp_path / "satellite_InMAP_grid.csv", index=False)
    block = _block()
    block["target"] = {
        "kind": "regridded_csv",
        "files_dir": str(tmp_path),
        "file_pattern": "*InMAP_grid*.csv",
        "years": [2019, 2020],
        "min_valid_share": 0.0,
    }
    files = {year: [tmp_path / "satellite_InMAP_grid.csv"] for year in (2019, 2020)}
    manifest = _build(tmp_path, block, files=files)
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert terms["term"].tolist()[:3] == pytest.approx([15.0, 20.0, 17.0])
    assert not manifest["target"]["regridded"]
    assert not manifest["target"]["min_valid_share_applied"]
    # A table on the run grid has no valid share per cell, so a threshold is refused.
    block["target"]["min_valid_share"] = 0.5
    with pytest.raises(CorrectionError, match="min_valid_share cannot be applied"):
        _build(tmp_path, block, files=files)


def test_monitor_targets_are_evaluated_leave_one_out(tmp_path: Path) -> None:
    block = _block(target={"kind": "monitors", "years": [2021]})
    block["evaluation"] = {"metrics": ["n", "rmse"], "held_out": "leave_one_out"}
    manifest = _build(tmp_path, block, files={})
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    # Each monitor sits at its cell's center, so the residual surface there is its residual.
    assert (terms["base_pm25"] + terms["term"]).tolist() == pytest.approx([18.0, 33.0, 24.0, 14.0])
    overall = manifest["evaluation"]["overall"]
    assert overall["corrected"]["rmse"] == pytest.approx(0.0, abs=1e-6)
    assert overall["corrected_loo"]["rmse"] > 0 and overall["corrected_loo"]["n"] == 4


def test_terms_from_another_config_base_run_or_target_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("rasterio")
    from aphiam.correction.settings import target_files

    run_dir = tmp_path / "run"
    shapefile = run_dir / "inmap" / "base.shp"
    shapefile.parent.mkdir(parents=True)
    base = _grid([5.0, 10.0, 8.0, 12.0])
    base[["TotalPM25", "geometry"]].to_file(shapefile)
    # A run base is recorded relative to the run folder, as steps._inmap_run does.
    record = RECORD | {"path": "inmap/base.shp", "sha256": shapefile_sha256(shapefile)}
    satellite = tmp_path / "sat"
    _satellite(satellite, [20.0, 30.0, 25.0, 1.0], 2021)
    block = _block()
    block["target"] = {k: v for k, v in block["target"].items() if k != "files_dir"} | {
        "files_setting": "APHIAM_TEST_SATELLITE_DIR"
    }
    monkeypatch.setenv("APHIAM_TEST_SATELLITE_DIR", str(satellite))
    settings = parse(block)
    build_correction(
        settings,
        run_grid=base,
        base=base,
        base_record=record,
        domain_bounds=DOMAIN,
        output_dir=run_dir / "correction",
        target_files=target_files(settings.target),
        annual=None,
    )
    terms = read_terms(run_dir / "correction")
    check_current(terms, settings, run_dir)
    assert "skipped" in terms.manifest["evaluation"]
    with pytest.raises(CorrectionError, match="another correction"):
        check_current(terms, parse(block | {"form": "ratio"}), run_dir)

    # A run folder copied elsewhere (from the cluster, say) checks against its own base run.
    copied = tmp_path / "copied"
    shutil.copytree(run_dir, copied)
    shutil.rmtree(run_dir)
    terms = read_terms(copied / "correction")
    check_current(terms, settings, copied)
    _grid([6.0, 10.0, 8.0, 12.0])[["TotalPM25", "geometry"]].to_file(copied / "inmap" / "base.shp")
    with pytest.raises(CorrectionError, match="not the one its terms were made from"):
        check_current(terms, settings, copied)
    base[["TotalPM25", "geometry"]].to_file(copied / "inmap" / "base.shp")
    check_current(terms, settings, copied)

    # The setting now names another folder, then a file is replaced under the same name.
    other = tmp_path / "other"
    _satellite(other, [1.0, 1.0, 1.0, 1.0], 2021)
    monkeypatch.setenv("APHIAM_TEST_SATELLITE_DIR", str(other))
    with pytest.raises(CorrectionError, match="target files are not the ones"):
        check_current(terms, settings, copied)
    monkeypatch.setenv("APHIAM_TEST_SATELLITE_DIR", str(satellite))
    _satellite(satellite, [21.0, 30.0, 25.0, 1.0], 2021)
    with pytest.raises(CorrectionError, match="target files are not the ones"):
        check_current(terms, settings, copied)


def test_a_shapefile_base_is_found_again_through_its_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("rasterio")
    from aphiam.correction.settings import base_path, target_files

    for name, value in (("first", 4.0), ("second", 100.0)):
        _grid([value] * 4)[["TotalPM25", "geometry"]].to_file(tmp_path / f"{name}.shp")
    satellite = tmp_path / "sat"
    _satellite(satellite, [20.0, 30.0, 25.0, 1.0], 2021)
    block = _block(base={"kind": "shapefile", "path_setting": "APHIAM_TEST_BASE"})
    block["target"] = block["target"] | {"files_dir": str(satellite)}
    block["evaluation"] |= {"scenario": "ref", "year": 2021}
    monkeypatch.setenv("APHIAM_TEST_BASE", str(tmp_path / "first.shp"))
    settings = parse(block)
    path = base_path(settings.base)
    build_correction(
        settings,
        run_grid=_grid([5.0, 10.0, 8.0, 12.0]),
        base=read_base(path, "TotalPM25"),
        base_record={"kind": "shapefile", "path": str(path), "sha256": shapefile_sha256(path)},
        domain_bounds=DOMAIN,
        output_dir=tmp_path / "correction",
        target_files=target_files(settings.target),
        annual=None,
    )
    terms = read_terms(tmp_path / "correction")
    check_current(terms, settings, tmp_path)
    monkeypatch.setenv("APHIAM_TEST_BASE", str(tmp_path / "second.shp"))
    with pytest.raises(CorrectionError, match="not the one its terms were made from"):
        check_current(terms, settings, tmp_path)


def test_terms_from_a_monitor_target_never_reach_the_health_step(tmp_path: Path) -> None:
    block = _block(target={"kind": "monitors", "years": [2021]})
    block["evaluation"] = {"metrics": ["n", "rmse"], "held_out": "leave_one_out"}
    _build(tmp_path, block, files={})
    with pytest.raises(CorrectionError, match="aphiam-M3"):
        check_current(read_terms(tmp_path / "correction"), parse(block), tmp_path)


def test_a_base_cell_without_a_value_or_full_cover_is_flagged(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    # The base grid covers the western cells fully and 80% of the south-east one.
    base = _grid(
        [4.0, 6.0, np.nan],
        cells=[(126, 36, 127, 38), (127, 36.2, 128, 38), (126, 38, 128, 39)],
    )
    run_grid = _grid([1.0, 1.0, 1.0, 1.0])
    block = _block(grid_mismatch="area_weighted", missing="nearest")
    manifest = _build(tmp_path, block, base=base, run_grid=run_grid)
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    coverage = terms["base_coverage"].to_numpy()
    assert coverage[[0, 2]] == pytest.approx([1.0, 1.0]) and 0.75 < coverage[1] < 0.85
    # The partly covered cell gets no base value and borrows its nearest cell's term.
    assert terms["base_pm25"].iloc[1] != terms["base_pm25"].iloc[1]  # NaN
    assert terms["term_status"].tolist() == ["target", "nearest", "target", "nearest"]
    assert manifest["counts"]["no_base"] == 0 and manifest["counts"]["nearest"] == 2
    assert manifest["grid"]["base_min_coverage"] == pytest.approx(0.999)
    # Without nearest, both stay raw and are counted apart.
    manifest = _build(
        tmp_path, _block(grid_mismatch="area_weighted"), base=base, run_grid=run_grid
    )
    assert manifest["counts"]["no_base"] == 1 and manifest["counts"]["no_target"] == 1
    assert manifest["counts"]["corrected"] == 2


def test_a_manifest_without_any_corrected_cell_is_strict_json(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    base = _grid([np.nan] * 4)
    files = {2021: [_satellite(tmp_path / "sat", [np.nan] * 4, 2021)]}
    _build(tmp_path, _block(), base=base, files=files, annual=None)
    text = (tmp_path / "correction" / "manifest.json").read_text()

    def refuse(value: str) -> None:
        raise ValueError(value)

    manifest = json.loads(text, parse_constant=refuse)
    assert manifest["base_corrected_mean_pm25"] is None


def test_the_health_step_uses_corrected_pm25_and_keeps_the_raw(
    tmp_path: Path, monkeypatch
) -> None:
    from aphiam.health import assess
    from aphiam.health.baseline import load_baseline

    activity = _run(tmp_path, monkeypatch)
    baseline = load_baseline(_baseline(tmp_path / "baseline"))
    grid = _cells(10.0, 20.0)
    terms = CorrectionTerms(
        form="additive",
        cells=np.array([0, 1]),
        term=np.array([10.0, -15.0]),
        grid=grid_fingerprint(grid),
        manifest={"status": "provisional", "target": {"kind": "satellite", "years": [2021]}},
    )
    corrected = assess.run_health(
        tmp_path / "run_jobs.json",
        activity,
        baseline,
        tmp_path / "corrected",
        reference="ref",
        correction=terms,
    )
    exposure = pd.read_csv(tmp_path / "corrected" / "exposure.csv")
    ref = exposure.loc[exposure["level"].eq("district") & exposure["scenario"].eq("ref")]
    ref = ref.set_index("area_id")
    assert ref.loc["R-W", "TotalPM25"] == pytest.approx(20.0)  # 10 + 10
    assert ref.loc["R-E", "TotalPM25"] == pytest.approx(5.0)  # 20 - 15
    assert ref.loc["R-W", "TotalPM25_raw"] == pytest.approx(10.0)
    policy = exposure.loc[exposure["level"].eq("district") & exposure["scenario"].eq("policy")]
    assert policy.set_index("area_id").loc["R-E", "TotalPM25"] == pytest.approx(0.0)  # 10 - 15
    written = json.loads(corrected.read_text())
    assert written["correction"]["form"] == "additive"
    assert written["correction"]["cells_set_to_zero"] == {"ref 2030": 0, "policy 2030": 1}
    assert assess.UNCORRECTED_WARNING not in written["warnings"]

    raw = assess.run_health(
        tmp_path / "run_jobs.json", activity, baseline, tmp_path / "raw", reference="ref"
    )
    written = json.loads(raw.read_text())
    assert written["correction"] is None and assess.UNCORRECTED_WARNING in written["warnings"]
    assert "TotalPM25_raw" not in pd.read_csv(tmp_path / "raw" / "exposure.csv")

    # aphiam-M8: the corrected run also gives the deaths from raw InMAP, which match the
    # uncorrected run's, beside its own.
    keys = ["level", "area_id", "crf_id", "scenario", "year"]
    with_raw = pd.read_csv(tmp_path / "corrected" / "deaths.csv").set_index(keys)
    without = pd.read_csv(tmp_path / "raw" / "deaths.csv").set_index(keys)
    assert "deaths_raw" not in without
    assert with_raw["deaths_raw"].to_numpy() == pytest.approx(
        without.loc[with_raw.index, "deaths"].to_numpy()
    )
    assert not np.allclose(with_raw["deaths"], with_raw["deaths_raw"])
    avoided = pd.read_csv(tmp_path / "corrected" / "avoided_deaths.csv").set_index(keys)
    avoided_raw = pd.read_csv(tmp_path / "raw" / "avoided_deaths.csv").set_index(keys)
    assert avoided["avoided_deaths_raw"].to_numpy() == pytest.approx(
        avoided_raw.loc[avoided.index, "avoided_deaths"].to_numpy()
    )

    from aphiam.health.report import write_report

    write_report(tmp_path / "corrected", baseline, tmp_path / "figures", tmp_path / "tables")
    table = pd.read_csv(tmp_path / "tables" / "deaths_region.csv")
    assert {"deaths", "deaths_raw"} <= set(table.columns)
    assert "avoided_deaths_raw" in pd.read_csv(tmp_path / "tables" / "avoided_deaths_region.csv")


def test_a_region_with_a_correction_block_needs_its_terms(tmp_path: Path) -> None:
    from aphiam.run import steps
    from aphiam.run.providers import ProviderError, load_region

    region = load_region("korea")
    assert region.settings.get("correction"), "korea.yaml has a correction block"
    with pytest.raises(ProviderError, match="run the correct step first"):
        steps.correction_terms(region, steps.RunOptions(run_dir=tmp_path))


EXTERNAL = os.environ.get("APHIAM_EXTERNAL_CORRECTION_FILES")


@pytest.mark.skipif(not EXTERNAL, reason="APHIAM_EXTERNAL_CORRECTION_FILES points to no folder")
def test_an_external_offset_rebuilds_from_its_own_files(tmp_path: Path) -> None:
    """An offset made outside APHIAM, from its base run and a satellite table on that grid.

    Set APHIAM_EXTERNAL_CORRECTION_FILES to a folder holding one InMAP output shapefile (the
    base run, with TotalPM25) and the regridded satellite tables as CSV files. Nothing from it
    is written outside the test's own folder.
    """
    folder = Path(str(EXTERNAL))
    shapefiles = sorted(folder.glob("*.shp"))
    tables = sorted(folder.glob("*.csv"))
    assert len(shapefiles) == 1 and tables
    shapefile = shapefiles[0]
    base = read_base(shapefile, "TotalPM25")
    years = sorted({int(y) for t in tables for y in pd.read_csv(t, usecols=["year"])["year"]})
    sample = pd.read_csv(tables[0], usecols=["xmin", "xmax", "ymin", "ymax"])
    bounds = (sample.xmin.min(), sample.ymin.min(), sample.xmax.max(), sample.ymax.max())
    block = _block(base={"kind": "shapefile", "path": str(shapefile)})
    block["target"] = {
        "kind": "regridded_csv",
        "files_dir": str(folder),
        "file_pattern": "*.csv",
        "years": years,
        "min_valid_share": 0.0,
    }
    block["evaluation"] |= {"scenario": "external", "year": 2021}
    path = build_correction(
        parse(block),
        run_grid=base,
        base=base,
        base_record={"kind": "shapefile", "path": str(shapefile)},
        domain_bounds=bounds,
        output_dir=tmp_path / "correction",
        target_files={year: tables for year in years},
        annual=None,
    )
    manifest = json.loads(path.read_text())
    terms = gpd.read_file(tmp_path / "correction" / "terms.gpkg")
    assert not manifest["target"]["regridded"], "the table is on the base run's grid"
    assert manifest["counts"]["corrected"] > 0.5 * manifest["domain"]["cells"]
    valid = terms.loc[terms["term_status"].eq("target")]
    assert np.isfinite(valid["term"]).all()
    assert (valid["target_pm25"] > 0).mean() > 0.99
    assert -100 < valid["term"].median() < 100


def test_the_correct_step_reads_the_run_and_records_what_it_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("rasterio")
    from types import SimpleNamespace

    from aphiam.health import baseline
    from aphiam.run import steps
    from aphiam.run.providers import load_region

    run_dir = tmp_path / "run"
    output = run_dir / "inmap" / "outputs" / "ref" / "2021"
    output.mkdir(parents=True)
    grid = _grid([5.0, 10.0, 8.0, 12.0]).rename(columns={"PrimaryPM25": "PrimPM25"})
    grid.to_file(output / "concentrations.shp")
    (output / "run_state.json").write_text(json.dumps({"status": "complete"}))
    (run_dir / "inmap" / "run_jobs.json").write_text(json.dumps({"num_iterations": 0}))
    observations = tmp_path / "observations"
    observations.mkdir()
    _monitors().to_csv(observations / "annual.csv", index=False)
    (observations / "manifest.json").write_text(
        json.dumps({"schema": "aphiam/airquality-obs/2", "table": {"path": "annual.csv"}})
    )
    _satellite(tmp_path / "sat", [20.0, 30.0, 25.0, np.nan], 2021)
    block = _block()
    block["target"] = block["target"] | {"files_dir": str(tmp_path / "sat")}
    region = load_region("korea")
    region.settings["correction"] = block
    units = gpd.GeoDataFrame(geometry=[box(*DOMAIN)], crs="EPSG:4326")
    monkeypatch.setattr(baseline, "load_baseline", lambda folder: SimpleNamespace(units=units))
    monkeypatch.setattr(
        steps,
        "fixed_data",
        lambda region, role, options, **values: (
            observations if role == "air_quality" else tmp_path
        ),
    )
    options = steps.RunOptions(run_dir=run_dir)
    steps.correct(region, options)
    printed = capsys.readouterr().out
    assert "provisional" in printed and "3 of 4 cells in the domain corrected" in printed
    record = json.loads((run_dir / "run_record.json").read_text())["correction"]
    assert record["form"] == "additive" and record["base"]["converged"] is True
    assert record["base"]["sha256"]["concentrations.dbf"]
    terms = steps.correction_terms(region, options)
    assert terms.term[:3] == pytest.approx([15.0, 20.0, 17.0])
    # Without a correction block the step is skipped and says so.
    del region.settings["correction"]
    steps.correct(region, options)
    assert "no correction block" in capsys.readouterr().out
    assert steps.correction_terms(region, options) is None
