"""Turn an emissions bundle into Global InMAP jobs, one per scenario-year, and run them."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from aphiam.config.paths import INMAP_CACHE_DIR
from aphiam.inmap.emission_inputs import select_supplemental_emissions
from aphiam.inmap.outputs import read_output
from aphiam.inmap.run_config import write_config
from aphiam.inmap.runner import run_scenario

DEFAULT_INSTALLATION_MANIFEST = INMAP_CACHE_DIR / "installation_manifest.json"
# The layout every region's emissions package writes (docs/schemas/emissions-bundle.md).
EMISSIONS_BUNDLE_SCHEMA = "aphiam/emissions-bundle/2"
# The format each allocation geometry is written in.
GEOMETRY_FORMATS = {"point": "shapefile", "grid": "coards"}
INSTALLATION_FIELDS = {
    "executable",
    "inmap_data",
    "variable_grid_data",
    "population_file",
    "mortality_rate_file",
}


def _relative_path(path: Path, base: Path) -> str:
    return os.path.relpath(path.resolve(), start=base.resolve())


def _resolve_relative(path: str | Path, base: Path) -> Path:
    candidate = Path(path)
    return candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()


def load_installation_manifest(path: Path) -> dict[str, Any]:
    """Load and check the paths of the installed InMAP and its data."""
    if not path.is_file():
        raise FileNotFoundError(f"InMAP is not installed ({path} is missing): run `aphiam inmap`.")
    installation = json.loads(path.read_text(encoding="utf-8"))
    missing = sorted(INSTALLATION_FIELDS - set(installation))
    if missing:
        raise ValueError(f"InMAP installation manifest is missing fields: {missing}")
    absent = [
        Path(installation[field])
        for field in sorted(INSTALLATION_FIELDS)
        if not Path(installation[field]).is_file()
    ]
    if absent:
        raise FileNotFoundError(f"InMAP installation files are missing: {absent}")
    if not os.access(installation["executable"], os.X_OK):
        raise PermissionError(f"InMAP executable is not executable: {installation['executable']}")
    installation["manifest_path"] = path.resolve()
    return installation


def _load_bundle_manifest(bundle_dir: Path) -> dict[str, Any]:
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"No emissions bundle in {bundle_dir}: run the emissions step first."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != EMISSIONS_BUNDLE_SCHEMA:
        raise ValueError(
            f"{manifest_path} has schema {manifest.get('schema')!r}, not "
            f"{EMISSIONS_BUNDLE_SCHEMA!r}; see docs/schemas/emissions-bundle.md."
        )
    if not manifest.get("jobs"):
        raise ValueError(f"Emissions bundle manifest contains no jobs: {manifest_path}")
    return manifest


def _job_inputs(bundle_dir: Path, job: dict[str, Any]) -> tuple[dict[str, Any], Path]:
    """The job's point and grid inputs, chosen by ``allocation_geometry``, with full paths."""
    inputs_path = _resolve_relative(job["emission_inputs"], bundle_dir)
    inputs = json.loads(inputs_path.read_text(encoding="utf-8")).get("inputs", [])
    resolved: dict[str, Any] = {}
    for geometry, file_format in GEOMETRY_FORMATS.items():
        found = [item for item in inputs if item.get("allocation_geometry") == geometry]
        if len(found) != 1 or found[0].get("format") != file_format:
            raise ValueError(
                f"Expected one {geometry} input in {file_format} format in {inputs_path}; "
                f"found {[item.get('format') for item in found]}."
            )
        item = dict(found[0])
        item["path"] = _resolve_relative(item["path"], inputs_path.parent)
        resolved[geometry] = item
    return resolved, inputs_path


def grid_inputs(
    resolved: dict[str, Any], scenario: str, year: int, path: Path | None = None
) -> list[dict[str, Any]]:
    """The job's ground-level grid as InMAP's supplemental input, checked.

    ``path`` names where the config will find the file, when that is not where it is now.
    """
    point, grid = resolved["point"], resolved["grid"]
    selected = select_supplemental_emissions(
        [
            {
                "id": grid["id"],
                "sector": grid["sector"],
                "format": "coards",
                "path": grid["path"],
                "units": grid["units"],
                "coards_year": grid["coards_year"],
                "scenarios": [scenario],
                "years": [year],
            }
        ],
        scenario=scenario,
        year=year,
        shapefile_units=str(point["units"]),
    )
    return [item | {"path": path} for item in selected] if path is not None else selected


def prepare_run_instructions(
    bundle_dir: Path,
    installation_manifest_path: Path,
    run_dir: Path,
    *,
    num_iterations: int = 0,
    scenarios: Sequence[str] | None = None,
    years: Sequence[int] | None = None,
) -> Path:
    """Write one runnable TOML per scenario-year and a resumable job manifest."""
    if num_iterations < 0:
        raise ValueError("num_iterations must be zero or positive.")
    bundle_dir = bundle_dir.resolve()
    run_dir = run_dir.resolve()
    installation = load_installation_manifest(installation_manifest_path.resolve())
    bundle = _load_bundle_manifest(bundle_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    instructions: list[dict[str, Any]] = []

    selected_scenarios = set(scenarios or ())
    selected_years = {int(year) for year in years or ()}
    selected_jobs = [
        job
        for job in bundle["jobs"]
        if (not selected_scenarios or str(job["scenario"]) in selected_scenarios)
        and (not selected_years or int(job["year"]) in selected_years)
    ]
    if not selected_jobs:
        raise ValueError(
            "No bundle jobs match the requested scenario/year filters: "
            f"scenarios={sorted(selected_scenarios)}, years={sorted(selected_years)}"
        )

    for job in selected_jobs:
        scenario = str(job["scenario"])
        year = int(job["year"])
        label = f"{scenario}_{year}"
        resolved, inputs_path = _job_inputs(bundle_dir, job)
        point = resolved["point"]
        grid = resolved["grid"]
        supplemental = grid_inputs(resolved, scenario, year)
        output_path = run_dir / "outputs" / scenario / str(year) / "concentrations.shp"
        config_path = run_dir / "configs" / f"{label}.toml"
        write_config(
            scenario=scenario,
            year=year,
            inventory_path=Path(point["path"]),
            inmap_data=Path(installation["inmap_data"]),
            variable_grid_data=Path(installation["variable_grid_data"]),
            population_file=Path(installation["population_file"]),
            mortality_rate_file=Path(installation["mortality_rate_file"]),
            output_path=output_path,
            config_path=config_path,
            num_iterations=num_iterations,
            supplemental_inputs=supplemental,
            emission_units=str(point["units"]),
        )
        instructions.append(
            {
                "scenario": scenario,
                "year": year,
                "label": label,
                "config": _relative_path(config_path, run_dir),
                "output": _relative_path(output_path, run_dir),
                "shapefile": _relative_path(Path(point["path"]), run_dir),
                "emission_files": [
                    _relative_path(Path(point["path"]), run_dir),
                    _relative_path(Path(grid["path"]), run_dir),
                ],
                "emission_inputs": _relative_path(inputs_path, run_dir),
                "num_iterations": num_iterations,
            }
        )

    job_manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bundle_manifest": _relative_path(bundle_dir / "manifest.json", run_dir),
        "installation_manifest": _relative_path(installation["manifest_path"], run_dir),
        "solver_mode": "automatic_convergence" if num_iterations == 0 else "fixed_iterations",
        "num_iterations": num_iterations,
        "selected_scenarios": sorted({str(job["scenario"]) for job in selected_jobs}),
        "selected_years": sorted({int(job["year"]) for job in selected_jobs}),
        "job_count": len(instructions),
        "path_resolution": "relative_to_this_manifest",
        "jobs": instructions,
    }
    path = run_dir / "run_jobs.json"
    path.write_text(
        json.dumps(job_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def load_run_jobs(path: Path) -> tuple[Path | None, list[dict[str, Any]], dict[str, Any]]:
    """Resolve a portable run manifest into runner-ready paths."""
    manifest_path = path.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = manifest_path.parent
    # Jobs collected from a cluster name no local InMAP: their outputs are already here.
    executable = None
    if manifest.get("installation_manifest"):
        installation_path = _resolve_relative(manifest["installation_manifest"], base)
        executable = Path(load_installation_manifest(installation_path)["executable"])
    jobs: list[dict[str, Any]] = []
    for raw in manifest["jobs"]:
        job = dict(raw)
        for field in ("config", "output", "shapefile", "emission_inputs"):
            job[field] = _resolve_relative(job[field], base)
        job["emission_files"] = [_resolve_relative(item, base) for item in job["emission_files"]]
        jobs.append(job)
    return executable, jobs, manifest


def run_all(
    job_manifest_path: Path,
    *,
    force: bool = False,
    resume: bool = True,
    max_workers: int = 1,
    threads_per_job: int | None = None,
) -> Path:
    """Run configured jobs with bounded parallelism and cache-aware resumption."""
    if max_workers < 1:
        raise ValueError("max_workers must be positive.")
    if threads_per_job is not None and threads_per_job < 1:
        raise ValueError("threads_per_job must be positive when provided.")
    executable, jobs, manifest = load_run_jobs(job_manifest_path)
    if executable is None:
        raise ValueError(
            f"{job_manifest_path} lists InMAP jobs collected from a cluster; "
            "run `aphiam run inmap` to prepare local jobs instead."
        )
    worker_count = min(max_workers, len(jobs))
    detected_cpus = os.cpu_count() or 1
    resolved_threads = threads_per_job or max(1, detected_cpus // worker_count)
    summary_path = job_manifest_path.resolve().parent / "run_summary.json"
    states_by_index: dict[int, dict[str, Any]] = {}
    print(
        f"Launching {len(jobs)} jobs with {worker_count} concurrent worker(s) "
        f"and {resolved_threads} InMAP thread(s) per worker.",
        flush=True,
    )
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {}
        for index, job in enumerate(jobs, start=1):
            future = executor.submit(
                run_scenario,
                executable,
                job,
                force=force,
                resume=resume,
                max_threads=resolved_threads,
            )
            futures[future] = (index, job)
        for completed_count, future in enumerate(as_completed(futures), start=1):
            index, job = futures[future]
            state = future.result()
            output = read_output(Path(job["output"]))
            state["validated_output_cells"] = int(len(output))
            states_by_index[index] = state
            states = [states_by_index[key] for key in sorted(states_by_index)]
            what = "Reused the saved run of" if state.get("cache_hit") else "Completed"
            note = "; nothing that fed it changed" if state.get("cache_hit") else ""
            print(
                f"[{completed_count}/{len(jobs)}] {what} {job['scenario']} {job['year']}{note}",
                flush=True,
            )
            summary = {
                "updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "solver_mode": manifest["solver_mode"],
                "num_iterations": manifest["num_iterations"],
                "max_workers": worker_count,
                "threads_per_job": resolved_threads,
                "job_count": len(jobs),
                "completed_jobs": len(states),
                "all_complete": len(states) == len(jobs),
                "runs": states,
            }
            summary_path.write_text(
                json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
    return summary_path
