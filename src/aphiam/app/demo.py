"""A synthetic example: a small fake region and a finished run, to try the app without data.

``aphiam demo`` (or ``aphiam app --demo``) writes these under ``.cache/synthetic/``:

- ``synthetic.yaml``: a region config whose data packages are this module itself
  (``python -m aphiam.app.demo provide <role>``), so ``aphiam run activity``, ``emissions``,
  ``health``, ``compare`` and ``report`` work for real on it. InMAP is not run. Its outputs
  are fabricated.
- ``scenarios/``: two tiny GCAM XML scenarios, ``ref`` and ``nz``.
- ``inmap/``: a placeholder InMAP installation manifest the health step needs to read the
  job list.

It also writes the run folder ``results/runs/aphiam/synthetic/`` in the exact layout the real
steps write: ``activity/``, ``emissions/``, ``inmap/``, ``health_baseline/``,
``observations/``, then ``health/``, ``compare/``, ``tables/``, ``figures/`` and
``methods.md``, which APHIAM's own health, comparison and report code makes from the
fabricated inputs.

Everything is labeled synthetic. The region is called "Synthetic example (not real data)",
every manifest carries ``"synthetic": true``, and the app says so on every screen that shows
it. The numbers mean nothing.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any

import numpy as np

from aphiam import __version__
from aphiam.config.paths import SCENARIO_RUNS_DIR, SYNTHETIC_DIR

REGION = "synthetic"
LABEL = "Synthetic example (not real data)"
GCAM_REGION = "Synthetica"
YEARS = [2021, 2030, 2040, 2050]
SCENARIOS = {"ref": "Reference", "nz": "Net zero"}
BANDS = ["0-29", "30-64", "65+"]
BAND_SHARES = {"0-29": 0.30, "30-64": 0.50, "65+": 0.20}
BAND_RATES = {"0-29": 0.0005, "30-64": 0.004, "65+": 0.04}
PROVINCES = {"north": "North Province", "south": "South Province"}
SYNTHETIC_PIN = "5" * 40
# A square region 1.2° wide with 3×3 districts. The InMAP cells are 6×6 squares over it.
WEST, SOUTH, SIZE = 126.6, 36.0, 0.4
CELL = 0.2
NOTE = "SYNTHETIC: made up to try the app; not a result"


@dataclass(frozen=True)
class Example:
    root: Path
    config: Path
    scenarios_dir: Path
    run_dir: Path
    installation_manifest: Path

    def to_dict(self) -> dict[str, str]:
        return {
            "root": str(self.root),
            "config": str(self.config),
            "scenarios_dir": str(self.scenarios_dir),
            "run_dir": str(self.run_dir),
        }


def example(root: Path = SYNTHETIC_DIR) -> Example:
    return Example(
        root=root,
        config=root / f"{REGION}.yaml",
        scenarios_dir=root / "scenarios",
        run_dir=SCENARIO_RUNS_DIR / REGION,
        installation_manifest=root / "inmap" / "installation_manifest.json",
    )


def exists(root: Path = SYNTHETIC_DIR) -> bool:
    ex = example(root)
    return ex.config.is_file() and (ex.run_dir / "health" / "manifest.json").is_file()


def _producer(role: str) -> dict[str, Any]:
    return {
        "package": "aphiam",
        "version": __version__,
        "commit": _pin(),
        "role": role,
        "synthetic": True,
        "note": NOTE,
    }


def _pin() -> str:
    """APHIAM's own installed commit, so the synthetic packages pass the pin check."""
    from aphiam.run.providers import installed_producer

    commit = installed_producer("aphiam").get("commit")
    return str(commit) if commit and len(str(commit)) == 40 else SYNTHETIC_PIN


def _json(path: Path, body: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- region


def _units():
    import geopandas as gpd
    from shapely.geometry import box

    rows, shapes = [], []
    for row in range(3):
        for column in range(3):
            x0, y0 = WEST + column * SIZE, SOUTH + row * SIZE
            province = "north" if row == 2 else "south"
            number = row * 3 + column + 1
            rows.append(
                {
                    "admin_id": f"SYN-{number:02d}",
                    "admin_name": f"District {number}",
                    "province_id": f"SYN-P-{province}",
                    "province_name": PROVINCES[province],
                    "synthetic": True,
                }
            )
            shapes.append(box(x0, y0, x0 + SIZE, y0 + SIZE))
    return gpd.GeoDataFrame(rows, geometry=shapes, crs="EPSG:4326")


def _population_of(number: int) -> float:
    # A city in the middle, suburbs around it, countryside at the edges.
    return {5: 900_000.0, 2: 350_000.0, 4: 300_000.0, 6: 280_000.0, 8: 320_000.0}.get(
        number, 120_000.0
    )


def write_health_baseline(output_dir: Path) -> Path:
    import pandas as pd

    output_dir.mkdir(parents=True, exist_ok=True)
    units = _units()
    units.to_file(output_dir / "admin_units.geojson", driver="GeoJSON")
    population, mortality = [], []
    for unit in units.itertuples():
        number = int(unit.admin_id.split("-")[1])
        base = _population_of(number)
        for year in (2021, 2030, 2040):
            growth = 1 + 0.004 * (year - 2021)
            aging = 1 + 0.01 * (year - 2021)
            for band in BANDS:
                share = BAND_SHARES[band] * (aging if band == "65+" else 1.0)
                population.append(
                    {
                        "admin_id": unit.admin_id,
                        "year": year,
                        "age_band": band,
                        "population": round(base * growth * share),
                        "source": "synthetic",
                    }
                )
        for band in BANDS:
            mortality.append(
                {
                    "admin_id": unit.admin_id,
                    "year": 2021,
                    "age_band": band,
                    "endpoint": "all_cause",
                    "rate_per_person": BAND_RATES[band] * (1.1 if number in (1, 3, 9) else 1.0),
                }
            )
    pd.DataFrame(population).to_csv(output_dir / "population.csv", index=False)
    pd.DataFrame(mortality).to_csv(output_dir / "mortality.csv", index=False)
    files = {
        name: {"path": f"{name}.{ext}", "sha256": _sha256(output_dir / f"{name}.{ext}")}
        for name, ext in (
            ("admin_units", "geojson"),
            ("population", "csv"),
            ("mortality", "csv"),
        )
    }
    _json(
        output_dir / "manifest.json",
        {
            "schema": "aphiam/health-baseline/1",
            "producer": _producer("health"),
            "region": LABEL,
            "admin_level": "district",
            "parent_levels": ["province"],
            "admin_level_local": "synthetic district",
            "files": files,
            "notes": [NOTE, "9 square districts in 2 provinces; all-cause rates only"],
            "sources": ["made up by aphiam.app.demo"],
            "citations": ["APHIAM synthetic example (no source; made up to try the app)"],
            "synthetic": True,
        },
    )
    return output_dir


def write_observations(output_dir: Path, evaluation_year: int = 2021) -> Path:
    import pandas as pd

    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    rng = np.random.default_rng(7)
    for index in range(12):
        row, column = divmod(index, 4)
        lon = WEST + 0.15 + column * 0.3
        lat = SOUTH + 0.2 + row * 0.4
        modeled = _concentration("ref", evaluation_year, lon, lat)
        rows.append(
            {
                "station_id": f"SYN-M{index + 1:02d}",
                "year": evaluation_year,
                "pollutant": "PM25",
                "unit": "ug/m3",
                "annual_mean": round(float(modeled + 9 + rng.normal(0, 1.5)), 2),
                "analysis_ready": True,
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "synthetic": True,
            }
        )
    table = pd.DataFrame(rows)
    table.to_csv(output_dir / "annual.csv", index=False)
    _json(
        output_dir / "manifest.json",
        {
            "schema": "aphiam/airquality-obs/2",
            "producer": _producer("air_quality"),
            "table": {
                "path": "annual.csv",
                "format": "csv",
                "rows": len(table),
                "sha256": _sha256(output_dir / "annual.csv"),
            },
            "required_columns": [
                "station_id",
                "year",
                "pollutant",
                "unit",
                "annual_mean",
                "analysis_ready",
                "latitude",
                "longitude",
            ],
            "region": LABEL,
            "dataset": "synthetic monitors",
            "years": [evaluation_year],
            "pollutant_units": {"PM25": "ug/m3"},
            "sources": ["made up by aphiam.app.demo"],
            "citations": ["APHIAM synthetic example (no source; made up to try the app)"],
            "synthetic": True,
        },
    )
    return output_dir


# --------------------------------------------------------------------------- scenarios


def _gcam_xml(label: str) -> str:
    cut = {"ref": 0.97, "nz": 0.80}[label]
    pop = {2021: 5_000, 2030: 5_150, 2040: 5_250, 2050: 5_200}
    lines = [
        f'<scenario name="SYNTHETIC_{label.upper()}" date="2026-10-27T00:00:00">',
        "  <model-version>synthetic</model-version>",
        "  <world>",
        f'    <region name="{GCAM_REGION}">',
        "      <demographics>",
    ]
    for year, thousands in pop.items():
        lines.append(
            f'        <populationMiniCAM year="{year}"><total-population unit="thous">'
            f"{thousands}</total-population></populationMiniCAM>"
        )
    lines += ["      </demographics>", '      <supplysector name="electricity">']
    for subsector, technology, base in (
        ("coal", "coal (conv pul)", 1.2),
        ("gas", "gas (CC)", 0.8),
        ("solar", "PV", 0.1),
    ):
        lines.append(f'        <subsector name="{subsector}">')
        lines.append(f'          <technology name="{technology}" year="2021">')
        lines.append(f'            <input-energy name="elec_{subsector}">')
        for i, year in enumerate(YEARS):
            factor = cut**i if subsector != "solar" else (1 / cut) ** i
            lines.append(
                f'              <demand-physical unit="EJ" vintage="{year}">'
                f"{base * factor:.4f}</demand-physical>"
            )
        lines.append("            </input-energy>")
        lines.append("          </technology>")
        lines.append("        </subsector>")
    lines += ["      </supplysector>", "    </region>", "  </world>", "</scenario>", ""]
    return "\n".join(lines)


def write_scenarios(scenarios_dir: Path) -> Path:
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    for label in SCENARIOS:
        (scenarios_dir / f"{label}.xml").write_text(_gcam_xml(label), encoding="utf-8")
    return scenarios_dir


# --------------------------------------------------------------------------- emissions, inmap


def _scale(scenario: str, year: int) -> float:
    years_on = YEARS.index(year) if year in YEARS else 0
    return {"ref": 0.97, "nz": 0.80}[scenario] ** years_on


def _concentration(scenario: str, year: int, lon: float, lat: float) -> float:
    """A smooth plume: highest over the central city, falling off with distance."""
    cx, cy = WEST + 1.5 * SIZE, SOUTH + 1.5 * SIZE
    distance = np.hypot((lon - cx) * 0.8, lat - cy)
    return float((4.0 + 10.0 * np.exp(-((distance / 0.45) ** 2))) * _scale(scenario, year))


def _cells():
    import geopandas as gpd
    from shapely.geometry import box

    shapes, lons, lats = [], [], []
    for row in range(6):
        for column in range(6):
            x0, y0 = WEST + column * CELL, SOUTH + row * CELL
            shapes.append(box(x0, y0, x0 + CELL, y0 + CELL))
            lons.append(x0 + CELL / 2)
            lats.append(y0 + CELL / 2)
    return gpd.GeoDataFrame({"lon": lons, "lat": lats}, geometry=shapes, crs="EPSG:4326")


def _cell_population(lon: float, lat: float) -> float:
    column = int((lon - WEST) // SIZE)
    row = int((lat - SOUTH) // SIZE)
    number = min(max(row, 0), 2) * 3 + min(max(column, 0), 2) + 1
    return _population_of(number) / 4


def write_inmap_output(path: Path, scenario: str, year: int) -> Path:
    cells = _cells()
    concentrations = np.array(
        [_concentration(scenario, year, lon, lat) for lon, lat in zip(cells.lon, cells.lat)]
    )
    cells["PrimPM25"] = concentrations * 0.45
    cells["pSO4"] = concentrations * 0.20
    cells["pNO3"] = concentrations * 0.15
    cells["pNH4"] = concentrations * 0.12
    cells["SOA"] = concentrations * 0.08
    cells["TotalPM25"] = cells[["PrimPM25", "pSO4", "pNO3", "pNH4", "SOA"]].sum(axis=1)
    cells["TotalPop"] = [_cell_population(lon, lat) for lon, lat in zip(cells.lon, cells.lat)]
    path.parent.mkdir(parents=True, exist_ok=True)
    cells.drop(columns=["lon", "lat"]).to_file(path)
    return path


def write_emissions(output_dir: Path, activity_dir: Path | None = None) -> Path:
    """An emissions bundle in the schema's layout: one stack shapefile and one grid per job."""
    import geopandas as gpd
    from scipy.io import netcdf_file
    from shapely.geometry import Point

    labels = list(SCENARIOS)
    years = YEARS
    if activity_dir is not None and (activity_dir / "manifest.json").is_file():
        manifest = json.loads((activity_dir / "manifest.json").read_text(encoding="utf-8"))
        labels = [str(s["label"]) for s in manifest.get("scenarios", [])] or labels
        years = [int(y) for y in manifest.get("years", years)] or years
    output_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for scenario in labels:
        for year in years:
            job_dir = output_dir / scenario / str(year)
            job_dir.mkdir(parents=True, exist_ok=True)
            scale = _scale(scenario if scenario in SCENARIOS else "ref", year)
            stacks = gpd.GeoDataFrame(
                {
                    "VOC": [50_000.0 * scale],
                    "NOx": [900_000.0 * scale],
                    "NH3": [0.0],
                    "SOx": [600_000.0 * scale],
                    "PM2_5": [80_000.0 * scale],
                    "height": [150.0],
                    "diam": [6.0],
                    "temp": [400.0],
                    "velocity": [15.0],
                },
                geometry=[Point(WEST + 1.5 * SIZE, SOUTH + 1.5 * SIZE)],
                crs="EPSG:4326",
            )
            stacks.to_file(job_dir / "stacks.shp")
            grid = job_dir / "ground.nc"
            with netcdf_file(grid, mode="w") as dataset:
                dataset.createDimension("lat", 6)
                dataset.createDimension("lon", 6)
                lat = dataset.createVariable("lat", "f", ("lat",))
                lon = dataset.createVariable("lon", "f", ("lon",))
                lat[:] = [SOUTH + CELL / 2 + i * CELL for i in range(6)]
                lon[:] = [WEST + CELL / 2 + i * CELL for i in range(6)]
                for pollutant in ("VOC", "NOx", "NH3", "SOx", "PM2_5"):
                    variable = dataset.createVariable(pollutant, "f", ("lat", "lon"))
                    variable[:] = np.full((6, 6), 2_000.0 * scale, dtype="f")
            _json(
                job_dir / "emission_inputs.json",
                {
                    "scenario": scenario,
                    "year": year,
                    "synthetic": True,
                    "inputs": [
                        {
                            "id": "stacks",
                            "sector": "synthetic",
                            "allocation_geometry": "point",
                            "format": "shapefile",
                            "path": "stacks.shp",
                            "units": "kg/year",
                        },
                        {
                            "id": "ground",
                            "sector": "synthetic",
                            "allocation_geometry": "grid",
                            "format": "coards",
                            "path": "ground.nc",
                            "units": "kg",
                            "coards_year": year,
                        },
                    ],
                },
            )
            jobs.append(
                {
                    "scenario": scenario,
                    "year": year,
                    "emission_inputs": f"{scenario}/{year}/emission_inputs.json",
                }
            )
    _json(
        output_dir / "manifest.json",
        {
            "schema": "aphiam/emissions-bundle/2",
            "producer": _producer("emissions"),
            "jobs": jobs,
            "sources": ["made up by aphiam.app.demo"],
            "citations": ["APHIAM synthetic example (no source; made up to try the app)"],
            "synthetic": True,
            "note": NOTE,
        },
    )
    return output_dir


def write_installation_manifest(path: Path) -> Path:
    """Placeholder files in the shape of an InMAP installation, so job lists can be read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    for key, name in (
        ("executable", "inmap-synthetic"),
        ("inmap_data", "InMAPData_synthetic.ncf"),
        ("variable_grid_data", "grid_synthetic.gob"),
        ("population_file", "Pop_synthetic.ncf"),
        ("mortality_rate_file", "mortality_synthetic.shp"),
    ):
        file = path.parent / name
        file.write_text(f"{NOTE}\n", encoding="utf-8")
        files[key] = str(file)
    os.chmod(files["executable"], 0o755)
    _json(
        path,
        {
            **files,
            "settings": "synthetic",
            "requested_version": "none (synthetic)",
            "executable_version_output": "synthetic",
            "synthetic": True,
            "note": NOTE,
        },
    )
    return path


def write_inmap_runs(run_dir: Path, installation_manifest: Path, emissions_dir: Path) -> Path:
    """Fabricated InMAP outputs with the job list and run states the health step reads."""
    inmap_dir = run_dir / "inmap"
    bundle = json.loads((emissions_dir / "manifest.json").read_text(encoding="utf-8"))
    instructions, states = [], []
    for job in bundle["jobs"]:
        scenario, year = str(job["scenario"]), int(job["year"])
        output = inmap_dir / "outputs" / scenario / str(year) / "concentrations.shp"
        write_inmap_output(output, scenario if scenario in SCENARIOS else "ref", year)
        config = inmap_dir / "configs" / f"{scenario}_{year}.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(f"# {NOTE}\nstatic = true\nNumIterations = 0\n", encoding="utf-8")
        job_dir = emissions_dir / scenario / str(year)
        instructions.append(
            {
                "scenario": scenario,
                "year": year,
                "label": f"{scenario}_{year}",
                "config": os.path.relpath(config, inmap_dir),
                "output": os.path.relpath(output, inmap_dir),
                "shapefile": os.path.relpath(job_dir / "stacks.shp", inmap_dir),
                "emission_files": [
                    os.path.relpath(job_dir / "stacks.shp", inmap_dir),
                    os.path.relpath(job_dir / "ground.nc", inmap_dir),
                ],
                "emission_inputs": os.path.relpath(job_dir / "emission_inputs.json", inmap_dir),
                "num_iterations": 0,
            }
        )
        state = {
            "scenario": scenario,
            "year": year,
            "run_key": "synthetic",
            "status": "complete",
            "returncode": 0,
            "command": ["(synthetic: no InMAP was run)"],
            "runtime_seconds": 0.0,
            "output": str(output),
            "cache_hit": False,
            "solver_mode": "automatic_convergence",
            "num_iterations": 0,
            "converged": True,
            "synthetic": True,
        }
        _json(output.parent / "run_state.json", state)
        states.append(state)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _json(
        inmap_dir / "run_jobs.json",
        {
            "created_utc": now,
            "bundle_manifest": os.path.relpath(emissions_dir / "manifest.json", inmap_dir),
            "installation_manifest": os.path.relpath(installation_manifest, inmap_dir),
            "solver_mode": "automatic_convergence",
            "num_iterations": 0,
            "selected_scenarios": sorted({j["scenario"] for j in instructions}),
            "selected_years": sorted({j["year"] for j in instructions}),
            "job_count": len(instructions),
            "path_resolution": "relative_to_this_manifest",
            "jobs": instructions,
            "synthetic": True,
            "note": NOTE,
        },
    )
    _json(
        inmap_dir / "run_summary.json",
        {
            "updated_utc": now,
            "solver_mode": "automatic_convergence",
            "num_iterations": 0,
            "max_workers": 1,
            "threads_per_job": 1,
            "job_count": len(states),
            "completed_jobs": len(states),
            "all_complete": True,
            "runs": states,
            "synthetic": True,
        },
    )
    return inmap_dir


# --------------------------------------------------------------------------- the whole example


def write_config(path: Path, scenarios_dir: Path) -> Path:
    import yaml

    python = sys.executable
    pin = _pin()
    source = f"git+https://github.com/yh7649/APHIAM.git@{pin}"

    def provider(role: str, *extra: str) -> dict[str, Any]:
        return {
            "package": "aphiam",
            "source": source,
            "commit": pin,
            "command": [python, "-m", "aphiam.app.demo", "provide", role, *extra],
            "home_env": "APHIAM_SYNTHETIC_HOME",
            "schema": {
                "emissions": "aphiam/emissions-bundle/2",
                "health": "aphiam/health-baseline/1",
                "air_quality": "aphiam/airquality-obs/2",
            }[role],
            "citations": ["APHIAM synthetic example (no source; made up to try the app)"],
        }

    body = {
        "region": REGION,
        "name": LABEL,
        "synthetic": True,
        "note": NOTE,
        "gcam": {"region": GCAM_REGION, "years": YEARS},
        "activity": {"power_sector": "gcam"},
        "inmap": "global_inmap",
        "providers": {
            "emissions": provider(
                "emissions", "--activity", "{activity_dir}", "--output-dir", "{output_dir}"
            ),
            "health": provider("health", "--output-dir", "{output_dir}"),
            "air_quality": provider(
                "air_quality",
                "--evaluation-year",
                "{evaluation_year}",
                "--output-dir",
                "{output_dir}",
            ),
        },
        "health": {"population": "gcam"},
        "compare": {"year": 2021},
        "run": {"reference_scenario": "ref", "scenarios_dir": str(scenarios_dir)},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"# {NOTE}. Written by `aphiam demo`; its data packages are aphiam.app.demo itself.\n"
    path.write_text(header + yaml.safe_dump(body, sort_keys=False), encoding="utf-8")
    return path


def refresh_pin(ex: Example) -> bool:
    """Rewrite the config when APHIAM's own commit moved, so the synthetic pins stay true.

    The synthetic packages are APHIAM itself, pinned to the installed commit. After a
    commit, the old pin would read as "installed at another commit". The run folder keeps
    the commit that made it, as a real run would.
    """
    import yaml

    try:
        body = yaml.safe_load(ex.config.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return False
    pinned = {str(p.get("commit")) for p in (body.get("providers") or {}).values()}
    if pinned == {_pin()}:
        return False
    write_config(ex.config, ex.scenarios_dir)
    return True


def write_example(root: Path = SYNTHETIC_DIR, *, force: bool = False) -> Example:
    """Write the synthetic region and its finished run, and return where things are."""
    from aphiam.compare.monitors import compare_inmap
    from aphiam.gcam.scenarios import build_activity
    from aphiam.health.assess import run_health
    from aphiam.health.baseline import load_baseline
    from aphiam.health.report import write_report
    from aphiam.run import providers
    from aphiam.run.methods import write_methods

    ex = example(root)
    if exists(root) and not force:
        refresh_pin(ex)
        return ex
    for folder in (ex.root, ex.run_dir):
        if folder.exists():
            shutil.rmtree(folder)
    write_scenarios(ex.scenarios_dir)
    write_config(ex.config, ex.scenarios_dir)
    write_installation_manifest(ex.installation_manifest)
    region = providers.load_region(ex.config)
    run_dir = ex.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)

    activity_manifest = build_activity(
        run_dir / "activity",
        scenarios_dir=ex.scenarios_dir,
        region=GCAM_REGION,
        years=YEARS,
        cache_dir=root / "gcam_activity",
    )
    record_path = run_dir / "run_record.json"
    record = {
        "synthetic": True,
        "note": NOTE,
        "activity": {
            key: activity_manifest[key] for key in ("schema", "producer", "gcam_region", "years")
        }
        | {
            "power_sector": "gcam",
            "scenarios": {
                s["label"]: {"source": s["source"], "source_sha256": s["source_sha256"]}
                for s in activity_manifest["scenarios"]
            },
        },
        "options": {
            "inmap": "global_inmap",
            "keep": ["inmap"],
            "reference_scenario": "ref",
            "population": "gcam",
        },
    }
    _json(record_path, record)

    emissions_dir = write_emissions(run_dir / "emissions", run_dir / "activity")
    emissions_manifest = json.loads((emissions_dir / "manifest.json").read_text())
    providers.record(run_dir, region, region.provider("emissions"), emissions_manifest)
    write_inmap_runs(run_dir, ex.installation_manifest, emissions_dir)

    baseline_dir = write_health_baseline(run_dir / "health_baseline")
    providers.record(
        run_dir,
        region,
        region.provider("health"),
        json.loads((baseline_dir / "manifest.json").read_text()),
    )
    baseline = load_baseline(baseline_dir)
    run_health(
        run_dir / "inmap" / "run_jobs.json",
        run_dir / "activity",
        baseline,
        run_dir / "health",
        reference="ref",
        population_source="gcam",
    )
    health_manifest = json.loads((run_dir / "health" / "manifest.json").read_text())
    health_manifest["synthetic"] = True
    health_manifest["note"] = NOTE
    _json(run_dir / "health" / "manifest.json", health_manifest)

    observations_dir = write_observations(run_dir / "observations", 2021)
    providers.record(
        run_dir,
        region,
        region.provider("air_quality"),
        json.loads((observations_dir / "manifest.json").read_text()),
    )
    compare_inmap(
        observations_dir=observations_dir,
        inmap_output=run_dir / "inmap" / "outputs" / "ref" / "2021" / "concentrations.shp",
        year=2021,
        output_dir=run_dir / "compare",
    )
    comparison_manifest = json.loads((run_dir / "compare" / "manifest.json").read_text())
    comparison_manifest["synthetic"] = True
    _json(run_dir / "compare" / "manifest.json", comparison_manifest)

    write_report(run_dir / "health", baseline, run_dir / "figures", run_dir / "tables")
    write_methods(run_dir, region)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["synthetic"] = True
    record["note"] = NOTE
    _json(record_path, record)
    (run_dir / "SYNTHETIC.txt").write_text(NOTE + "\n", encoding="utf-8")
    return ex


# --------------------------------------------------------------------------- as a provider


def provide(argv: list[str] | None = None) -> None:
    """Act as the synthetic region's data package: ``provide <role> --output-dir DIR``."""
    parser = argparse.ArgumentParser(prog="python -m aphiam.app.demo")
    commands = parser.add_subparsers(dest="command", required=True)
    write = commands.add_parser("write", help="write the synthetic example")
    write.add_argument("--force", action="store_true")
    provider = commands.add_parser("provide", help="act as one of the synthetic packages")
    provider.add_argument("role", choices=("emissions", "health", "air_quality"))
    provider.add_argument("--output-dir", type=Path, required=True)
    provider.add_argument("--activity", type=Path)
    provider.add_argument("--evaluation-year", type=int, default=2021)
    args = parser.parse_args(argv)
    if args.command == "write":
        ex = write_example(force=args.force)
        print(f"synthetic example in {ex.root}")
        return
    print(f"{NOTE}: writing the synthetic {args.role} package output")
    if args.role == "emissions":
        write_emissions(args.output_dir, args.activity)
    elif args.role == "health":
        write_health_baseline(args.output_dir)
    else:
        write_observations(args.output_dir, args.evaluation_year)
    print(f"wrote {args.output_dir / 'manifest.json'}")


if __name__ == "__main__":
    provide()
