"""What each step of a run produced, summarized for the app's Results screen.

Every summary reads only what APHIAM's schemas define (``docs/schemas/``), so it works for
any region:

- ``activity``: the scenarios read from GCAM, and their activity by sector, flow and year.
- ``emissions``: each scenario-year's emissions by pollutant, from the bundle's stacks and
  ground-level grid, and the other files the package wrote.
- ``inmap``: each InMAP simulation's status and its population-weighted and highest PM2.5.

The emissions and InMAP summaries read large files, so they are kept in ``summaries/`` in the
run folder and rebuilt only when their sources change.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

POLLUTANTS = ("VOC", "NOx", "NH3", "SOx", "PM2_5")
KG_PER_KT = 1e6
SUMMARY_DIR = "summaries"


def _json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _signature(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        stat = path.stat() if path.exists() else None
        digest.update(
            f"{path}:{stat.st_mtime_ns if stat else 0}:{stat.st_size if stat else 0}".encode()
        )
    return digest.hexdigest()


def _cached(run_dir: Path, name: str, sources: list[Path], build) -> dict[str, Any]:
    cache = run_dir / SUMMARY_DIR / f"{name}.json"
    signature = _signature(sources)
    kept = _json(cache)
    if kept.get("signature") == signature:
        return kept
    result = {**build(), "signature": signature}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


# --------------------------------------------------------------------------- activity


def activity_summary(run_dir: Path) -> dict[str, Any]:
    """The scenarios the activity step read, and where they came from."""
    manifest = _json(run_dir / "activity" / "manifest.json")
    if not manifest:
        return {"exists": False}
    keys = (
        "label",
        "kind",
        "source",
        "scenario_name",
        "rows",
        "years_found",
        "years_missing",
        "population_thousands",
        "note",
        "table",
    )
    from aphiam.run.steps import scenario_years

    # Each scenario runs to its own last period (aphiam-R5): "years" is every model year of
    # any scenario, and "model_years" each scenario's own.
    own = scenario_years(manifest)
    return {
        "exists": True,
        "gcam_region": manifest.get("gcam_region"),
        "years": sorted({year for years in own.values() for year in years}),
        "created_at_utc": manifest.get("created_at_utc"),
        "scenarios": [
            {key: s.get(key) for key in keys} | {"model_years": own.get(str(s.get("label")), [])}
            for s in manifest.get("scenarios", [])
        ],
    }


def activity_table(run_dir: Path, scenario: str, sector_type: str | None = None) -> dict[str, Any]:
    """One scenario's GCAM activity summed over subsectors and technologies: a row per
    sector, flow and unit, a column per year."""
    summary = activity_summary(run_dir)
    tables = {s["label"]: s["table"] for s in summary.get("scenarios", []) if s.get("table")}
    if scenario not in tables:
        raise ValueError(f"no activity table for scenario {scenario!r}")
    data = pd.read_csv(
        run_dir / "activity" / tables[scenario], keep_default_na=False, na_values=[""]
    )
    sector_types = sorted(data["sector_type"].dropna().unique().tolist())
    if sector_type:
        data = data[data["sector_type"] == sector_type]
    keys = ["sector_type", "sector", "flow", "flow_name", "unit"]
    wide = data.groupby(keys + ["year"])["value"].sum().unstack("year").reset_index()
    years = [int(column) for column in wide.columns if column not in keys]
    wide.columns = [str(column) for column in wide.columns]
    rows = wide.replace({np.nan: None}).to_dict("records")
    return {"scenario": scenario, "sector_types": sector_types, "years": years, "rows": rows}


# --------------------------------------------------------------------------- emissions


def _stack_totals(path: Path) -> dict[str, float]:
    import shapefile

    with shapefile.Reader(str(path)) as reader:
        names = [field[0] for field in reader.fields[1:]]
        present = [name for name in POLLUTANTS if name in names]
        totals = dict.fromkeys(present, 0.0)
        for record in reader.iterRecords(fields=present):
            for name, value in zip(present, record):
                totals[name] += float(value or 0.0)
    return totals


def _grid_totals(path: Path) -> dict[str, float]:
    from scipy.io import netcdf_file

    totals = {}
    with netcdf_file(path, mode="r", mmap=False) as dataset:
        for name in POLLUTANTS:
            if name in dataset.variables:
                values = np.asarray(dataset.variables[name].data, dtype=float)
                totals[name] = float(np.nansum(values[np.isfinite(values)]))
    return totals


def _package_files(folder: Path, scenario_dirs: set[str]) -> list[dict[str, Any]]:
    """Files the package wrote besides the bundle itself, such as a factor table."""
    files = []
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if not path.is_file() or relative.parts[0] in scenario_dirs:
            continue
        if relative.name == "manifest.json" and len(relative.parts) == 1:
            continue
        files.append(
            {"path": f"{folder.name}/{relative.as_posix()}", "bytes": path.stat().st_size}
        )
    return files


def emissions_summary(run_dir: Path) -> dict[str, Any]:
    """Each scenario-year's emissions by pollutant, in kilotonnes a year."""
    folder = run_dir / "emissions"
    manifest_path = folder / "manifest.json"
    manifest = _json(manifest_path)
    if not manifest:
        return {"exists": False}
    # A bundle of an older schema names its files differently: rerun the emissions step.
    every_job = manifest.get("jobs", [])
    jobs = [job for job in every_job if job.get("emission_inputs")]
    inputs_paths = [folder / job["emission_inputs"] for job in jobs]

    def build() -> dict[str, Any]:
        rows, notes = [], []
        if len(jobs) < len(every_job):
            notes.append(
                f"{len(every_job) - len(jobs)} jobs name no emission_inputs (schema "
                f"{manifest.get('schema')}); rerun the emissions step"
            )
        for job, inputs_path in zip(jobs, inputs_paths):
            stacks_kg, ground_kg = dict.fromkeys(POLLUTANTS, 0.0), dict.fromkeys(POLLUTANTS, 0.0)
            for item in _json(inputs_path).get("inputs", []):
                path = inputs_path.parent / item["path"]
                if item.get("allocation_geometry") == "point":
                    if item.get("units", "kg/year") != "kg/year":
                        notes.append(f"{item['path']}: units {item.get('units')} not summed")
                        continue
                    for name, value in _stack_totals(path).items():
                        stacks_kg[name] += value
                elif item.get("allocation_geometry") == "grid":
                    for name, value in _grid_totals(path).items():
                        ground_kg[name] += value
            for name in POLLUTANTS:
                stacks, ground = stacks_kg[name] / KG_PER_KT, ground_kg[name] / KG_PER_KT
                rows.append(
                    {
                        "scenario": job["scenario"],
                        "year": int(job["year"]),
                        "pollutant": name,
                        "stacks_kt": stacks,
                        "ground_kt": ground,
                        "total_kt": stacks + ground,
                    }
                )
        scenario_dirs = {str(job["scenario"]) for job in jobs}
        return {
            "exists": True,
            "pollutants": list(POLLUTANTS),
            "scenarios": sorted(scenario_dirs),
            "years": sorted({int(job["year"]) for job in jobs}),
            "rows": rows,
            "notes": notes,
            "files": _package_files(folder, scenario_dirs),
            "producer": manifest.get("producer"),
        }

    sources = [manifest_path, *inputs_paths]
    for path in inputs_paths:
        sources += [path.parent / item["path"] for item in _json(path).get("inputs", [])]
    return _cached(run_dir, "emissions", sources, build)


# --------------------------------------------------------------------------- InMAP


def inmap_summary(run_dir: Path) -> dict[str, Any]:
    """Each InMAP simulation's status, and its population-weighted and highest PM2.5."""
    folder = run_dir / "inmap"
    summary_path = folder / "run_summary.json"
    summary = _json(summary_path)
    if not summary and not (folder / "run_jobs.json").is_file():
        return {"exists": False}
    runs = summary.get("runs", [])

    def build() -> dict[str, Any]:
        import shapefile

        rows = []
        for run in runs:
            row = {
                key: run.get(key)
                for key in ("scenario", "year", "status", "converged", "runtime_seconds")
            }
            output = Path(str(run.get("output") or ""))
            if run.get("status") == "complete" and output.is_file():
                with shapefile.Reader(str(output)) as reader:
                    names = [field[0] for field in reader.fields[1:]]
                    if {"TotalPM25", "TotalPop"} <= set(names):
                        records = np.array(
                            reader.records(fields=["TotalPM25", "TotalPop"]), dtype=float
                        )
                        pm, pop = records[:, 0], records[:, 1]
                        row["pop_weighted_pm25"] = (
                            float((pm * pop).sum() / pop.sum()) if pop.sum() > 0 else None
                        )
                        row["max_pm25"] = float(pm.max()) if len(pm) else None
                        row["cells"] = int(len(pm))
            rows.append(row)
        return {
            "exists": True,
            "job_count": summary.get("job_count"),
            "completed_jobs": summary.get("completed_jobs"),
            "all_complete": bool(summary.get("all_complete")),
            "rows": rows,
        }

    sources = [summary_path] + [Path(str(r.get("output") or "")) for r in runs if r.get("output")]
    return _cached(run_dir, "inmap", sources, build)
