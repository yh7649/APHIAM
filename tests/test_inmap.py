from __future__ import annotations

import json
from pathlib import Path
from threading import Barrier
import tomllib
from types import SimpleNamespace

import geopandas as gpd
from geopandas.testing import assert_geodataframe_equal
import pytest
from scipy.io import netcdf_file
from shapely.geometry import Point, box

from aphiam.inmap import installation
from aphiam.inmap.emission_inputs import (
    select_supplemental_emissions,
    validate_coards_netcdf,
    validate_emissions_shapefile,
)
from aphiam.inmap.jobs import load_run_jobs, prepare_run_instructions, run_all
from aphiam.inmap.outputs import difference_outputs, read_output
from aphiam.inmap.run_config import write_config
from aphiam.inmap.runner import run_scenario
from aphiam.run.development import InDevelopment

STACK = {"height": 100.0, "diam": 5.0, "temp": 373.15, "velocity": 20.0}


def _stacks(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"VOC": [0.0], "NOx": [10.0], "NH3": [0.0], "SOx": [5.0], "PM2_5": [0.0], **STACK},
        geometry=[Point(127.0, 36.0)],
        crs="EPSG:4326",
    )
    frame.to_file(path)
    return path


def _polygon_emissions(path: Path, *, nox: float = 2.0) -> Path:
    frame = gpd.GeoDataFrame(
        {"NOx": [nox], "NH3": [1.0]},
        geometry=[box(126.0, 35.0, 127.0, 36.0)],
        crs="EPSG:4326",
    )
    frame.to_file(path)
    return path


def _coards_emissions(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with netcdf_file(path, mode="w") as dataset:
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        latitude = dataset.createVariable("lat", "f", ("lat",))
        longitude = dataset.createVariable("lon", "f", ("lon",))
        nox = dataset.createVariable("NOx", "f", ("lat", "lon"))
        latitude[:] = [35.0, 36.0]
        longitude[:] = [126.0, 127.0]
        nox[:] = [[1.0, 2.0], [3.0, 4.0]]
    return path


def _write_config(tmp_path: Path, **kwargs: object) -> Path:
    return write_config(
        scenario="test",
        year=2030,
        inventory_path=tmp_path / "emissions.shp",
        inmap_data=tmp_path / "InMAPData_v1.0.0.ncf",
        variable_grid_data=tmp_path / "global_inmap_004x003_v1.1.0.gob",
        population_file=tmp_path / "population" / "Pop.ncf",
        mortality_rate_file=tmp_path / "unused_mortality.shp",
        output_path=tmp_path / "output.shp",
        config_path=tmp_path / "config.toml",
        **kwargs,
    )


def test_packaged_settings_pin_global_inmap_and_say_the_size() -> None:
    settings = installation.load_settings("global_inmap")
    assert settings["version"] == "v1.9.6" and settings["model_data_version"] == "v1.1.0"
    notice = installation.install_notice(settings)
    assert "1.3 GB" in notice and "7.4 GB" in notice


def test_a_fork_built_from_source_is_in_development(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "fork.yaml").write_text("build_from: git+https://example.org/inmap.git\n")
    monkeypatch.setattr(installation, "INMAP_CONFIG_DIR", tmp_path)
    with pytest.raises(InDevelopment, match="fork"):
        installation.load_settings("fork")


def test_install_rejects_unexpected_executable_version(tmp_path: Path, monkeypatch) -> None:
    executable = tmp_path / "inmap-v1.9.6-darwin-arm64"
    executable.write_text("placeholder")
    executable.chmod(0o755)
    model_files = {
        "inmap_data": tmp_path / "InMAPData_v1.0.0.ncf",
        "variable_grid_data": tmp_path / "global_inmap_004x003_v1.1.0.gob",
        "population_file": tmp_path / "Pop.ncf",
    }
    for path in model_files.values():
        path.write_text("placeholder")
    monkeypatch.setattr(installation, "detect_executable", lambda *_: executable)
    monkeypatch.setattr(installation, "install_model_data", lambda *_a, **_k: model_files)
    monkeypatch.setattr(installation, "ensure_unused_mortality_file", lambda *_: tmp_path)
    monkeypatch.setattr(installation, "executable_version", lambda *_: "InMAP v0.0.0")
    settings = installation.load_settings("global_inmap")
    with pytest.raises(ValueError, match="Unexpected InMAP executable version"):
        installation.install_global_inmap(settings, cache_path=tmp_path, skip_download=True)


def test_global_config_uses_global_files_and_kg_per_year(tmp_path: Path) -> None:
    text = _write_config(tmp_path).read_text()
    assert "static = true" in text
    assert "NumIterations = 0" in text
    assert 'EmissionUnits = "kg/year"' in text
    assert 'GridProj = "+proj=longlat +units=degrees"' in text
    assert "Xnests = [140, 2, 2, 2, 2, 2, 2, 2]" in text
    assert 'CensusPopColumns = ["TotalPop"]' in text
    assert "[VarGrid.MortalityRateColumns]" in text
    assert 'TotalPM25 = "PrimaryPM25 + pSO4 + pNO3 + pNH4 + SOA"' in text
    assert "NumIterations = 200" in _write_config(tmp_path, num_iterations=200).read_text()


def test_mixed_shapefile_and_coards_inputs_are_selected_and_configured(tmp_path: Path) -> None:
    polygon = _polygon_emissions(tmp_path / "traffic.shp")
    coards = _coards_emissions(tmp_path / "agriculture.nc")
    assert validate_emissions_shapefile(polygon)["geometry_types"] == ["Polygon"]
    assert validate_coards_netcdf(coards)["grid_shape"] == [2, 2]
    selected = select_supplemental_emissions(
        [
            {
                "id": "traffic_grid",
                "sector": "transport",
                "format": "shapefile",
                "path": polygon,
                "units": "kg/year",
                "scenarios": ["policy"],
                "years": [2030],
            },
            {
                "id": "agriculture_grid",
                "sector": "agriculture",
                "format": "coards",
                "path": coards,
                "units": "kg",
                "scenarios": "*",
                "years": [2030],
            },
        ],
        scenario="policy",
        year=2030,
        shapefile_units="kg/year",
    )
    assert [item["id"] for item in selected] == ["traffic_grid", "agriculture_grid"]
    parsed = tomllib.loads(_write_config(tmp_path, supplemental_inputs=selected).read_text())
    assert len(parsed["EmissionsShapefiles"]) == 2
    assert parsed["aep"]["InventoryConfig"]["COARDSFiles"]["agriculture"] == [
        str(coards.resolve())
    ]
    assert parsed["aep"]["InventoryConfig"]["COARDSYear"] == 2030


def test_invalid_or_out_of_scope_emissions_are_rejected(tmp_path: Path) -> None:
    negative = _polygon_emissions(tmp_path / "negative.shp", nox=-1.0)
    with pytest.raises(ValueError, match="non-negative"):
        select_supplemental_emissions(
            [{"id": "traffic", "format": "shapefile", "path": negative}],
            scenario="policy",
            year=2030,
            shapefile_units="kg/year",
        )
    valid = _polygon_emissions(tmp_path / "valid.shp")
    scoped = [{"id": "traffic", "format": "shapefile", "path": valid, "scenarios": ["ref"]}]
    assert (
        select_supplemental_emissions(
            scoped, scenario="policy", year=2030, shapefile_units="kg/year"
        )
        == []
    )
    with pytest.raises(ValueError, match="counted twice"):
        select_supplemental_emissions(
            [
                {"id": "traffic", "format": "shapefile", "path": valid},
                {"id": "industry", "format": "shapefile", "path": valid},
            ],
            scenario="policy",
            year=2030,
            shapefile_units="kg/year",
        )
    # UTM meters labeled as WGS84: a common mistake that would put emissions nowhere.
    mislabeled = gpd.GeoDataFrame(
        {"NOx": [1.0]}, geometry=[box(500_000, 4_000_000, 500_100, 4_000_100)], crs="EPSG:4326"
    )
    mislabeled.to_file(tmp_path / "wrong.shp")
    with pytest.raises(ValueError, match="longitudes/latitudes"):
        validate_emissions_shapefile(tmp_path / "wrong.shp")


def _installation(tmp_path: Path) -> Path:
    executable = tmp_path / "inmap"
    executable.write_text("binary")
    executable.chmod(0o755)
    files = {}
    for key, name in {
        "inmap_data": "InMAPData.ncf",
        "variable_grid_data": "grid.gob",
        "population_file": "Pop.ncf",
        "mortality_rate_file": "mortality.shp",
    }.items():
        (tmp_path / name).write_text("placeholder")
        files[key] = str(tmp_path / name)
    path = tmp_path / "installation.json"
    path.write_text(json.dumps({"executable": str(executable), **files}))
    return path


def test_prepare_writes_one_runnable_toml_per_scenario_year(tmp_path: Path) -> None:
    bundle = tmp_path / "emissions"
    job_dir = bundle / "policy" / "2030"
    point = _stacks(job_dir / "points" / "emissions.shp")
    grid = _coards_emissions(job_dir / "grid" / "emissions.nc")
    inputs = [
        {
            "id": "points",
            "sector": "all",
            "allocation_geometry": "point",
            "format": "shapefile",
            "path": "points/emissions.shp",
            "units": "kg/year",
        },
        {
            "id": "grid",
            "sector": "all",
            "allocation_geometry": "grid",
            "format": "coards",
            "path": "grid/emissions.nc",
            "units": "kg",
            "coards_year": 2030,
        },
    ]
    (job_dir / "emission_inputs.json").write_text(json.dumps({"inputs": inputs}))
    jobs = [
        {"scenario": "policy", "year": 2030, "emission_inputs": "policy/2030/emission_inputs.json"}
    ]
    (bundle / "manifest.json").write_text(
        json.dumps({"schema": "aphiam/emissions-bundle/2", "jobs": jobs})
    )
    jobs_path = prepare_run_instructions(
        bundle, _installation(tmp_path), tmp_path / "run", num_iterations=200
    )
    instructions = json.loads(jobs_path.read_text())
    assert instructions["job_count"] == 1
    assert instructions["solver_mode"] == "fixed_iterations"
    config = (tmp_path / "run" / "configs" / "policy_2030.toml").read_text()
    assert "NumIterations = 200" in config
    assert '[aep.InventoryConfig.COARDSFiles]\n"all" = [' in config
    _, loaded, _ = load_run_jobs(jobs_path)
    assert loaded[0]["emission_files"] == [point.resolve(), grid.resolve()]

    # A version 1 file, which says only the format, is not read.
    for item in inputs:
        del item["allocation_geometry"]
    (job_dir / "emission_inputs.json").write_text(json.dumps({"inputs": inputs}))
    with pytest.raises(ValueError, match="one point input"):
        prepare_run_instructions(bundle, _installation(tmp_path), tmp_path / "run2")


def _fake_inmap(tmp_path: Path, monkeypatch, output: Path, calls: list[dict]) -> None:
    monkeypatch.setattr("aphiam.inmap.runner.executable_version", lambda _: "InMAP v1.9.0")

    def complete_run(*_args, **kwargs):
        calls.append(kwargs["env"])
        output.write_text(f"run {len(calls)}")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("aphiam.inmap.runner.subprocess.run", complete_run)


def test_fixed_iteration_runs_are_not_converged(tmp_path: Path, monkeypatch) -> None:
    executable = tmp_path / "inmap"
    executable.write_text("placeholder")
    config = tmp_path / "config.toml"
    config.write_text("NumIterations = 200\n")
    shapefile = tmp_path / "emissions.shp"
    shapefile.write_text("placeholder")
    output = tmp_path / "output" / "concentrations.shp"
    calls: list[dict] = []
    _fake_inmap(tmp_path, monkeypatch, output, calls)
    job = {
        "scenario": "policy",
        "year": 2030,
        "config": config,
        "shapefile": shapefile,
        "output": output,
        "num_iterations": 200,
    }
    state = run_scenario(executable, job, max_threads=7)
    assert state["status"] == "complete"
    assert state["solver_mode"] == "fixed_iterations"
    assert not state["converged"]
    assert calls[0]["GOMAXPROCS"] == "7"


def test_run_cache_tracks_every_emissions_file(tmp_path: Path, monkeypatch) -> None:
    executable = tmp_path / "inmap"
    executable.write_text("placeholder")
    config = tmp_path / "config.toml"
    config.write_text("NumIterations = 0\n")
    shapefile = tmp_path / "power.shp"
    shapefile.write_text("power")
    supplemental = tmp_path / "traffic.nc"
    supplemental.write_text("first")
    output = tmp_path / "output" / "concentrations.shp"
    calls: list[dict] = []
    _fake_inmap(tmp_path, monkeypatch, output, calls)
    job = {
        "scenario": "policy",
        "year": 2030,
        "config": config,
        "shapefile": shapefile,
        "emission_files": [shapefile, supplemental],
        "output": output,
    }
    first = run_scenario(executable, job)
    cached = run_scenario(executable, job)
    supplemental.write_text("second")
    changed = run_scenario(executable, job)
    assert not first["cache_hit"] and cached["cache_hit"] and not changed["cache_hit"]
    assert len(calls) == 2


def test_runner_bounds_parallel_jobs_and_partitions_cpu_threads(tmp_path: Path, monkeypatch):
    jobs = [
        {"scenario": "ref", "year": 2025, "output": tmp_path / "ref.shp"},
        {"scenario": "policy", "year": 2025, "output": tmp_path / "policy.shp"},
    ]
    manifest = {"solver_mode": "fixed_iterations", "num_iterations": 200}
    monkeypatch.setattr("aphiam.inmap.jobs.load_run_jobs", lambda _: (tmp_path, jobs, manifest))
    monkeypatch.setattr("aphiam.inmap.jobs.os.cpu_count", lambda: 14)
    overlap = Barrier(2)
    threads = []

    def complete_job(_executable, job, **kwargs):
        threads.append(kwargs["max_threads"])
        overlap.wait(timeout=2)
        return {"scenario": job["scenario"], "year": job["year"], "converged": False}

    monkeypatch.setattr("aphiam.inmap.jobs.run_scenario", complete_job)
    monkeypatch.setattr("aphiam.inmap.jobs.read_output", lambda _path: [1, 2])
    summary = json.loads(run_all(tmp_path / "run_jobs.json", max_workers=2).read_text())
    assert threads == [7, 7]
    assert summary["completed_jobs"] == 2 and summary["all_complete"]


def _output(path: Path, total: tuple[float, float]) -> None:
    frame = gpd.GeoDataFrame(
        {
            "PrimPM25": [0.0, 0.0],
            "pSO4": [value * 0.5 for value in total],
            "pNO3": [value * 0.5 for value in total],
            "pNH4": [0.0, 0.0],
            "SOA": [0.0, 0.0],
            "TotalPM25": list(total),
            "TotalPop": [100.0, 300.0],
        },
        geometry=[box(126.0, 35.0, 127.0, 36.0), box(127.0, 35.0, 128.0, 36.0)],
        crs="EPSG:4326",
    )
    frame.to_file(path)


def test_difference_is_reference_minus_policy(tmp_path: Path) -> None:
    _output(tmp_path / "reference.shp", (3.0, 5.0))
    _output(tmp_path / "policy.shp", (1.0, 1.0))
    difference = difference_outputs(
        tmp_path / "reference.shp", tmp_path / "policy.shp", tmp_path / "difference.gpkg"
    )
    assert difference["delta_TotalPM25"].tolist() == [2.0, 4.0]


def test_output_reads_like_a_plain_read(tmp_path: Path) -> None:
    """read_output reads through Arrow. Cell order, dtypes and values match a plain read,
    including an empty value and an integer field."""
    _output(tmp_path / "output.shp", (3.0, 5.0))
    frame = gpd.read_file(tmp_path / "output.shp")
    frame["TotalPop"] = [100.0, float("nan")]
    frame["cells"] = [1, 2]
    frame.to_file(tmp_path / "output.shp")
    plain = gpd.read_file(tmp_path / "output.shp").rename(columns={"PrimPM25": "PrimaryPM25"})
    read = read_output(tmp_path / "output.shp")
    assert list(read.dtypes) == list(plain.dtypes)
    assert_geodataframe_equal(read, plain)
