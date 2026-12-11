"""The health step: exposure, population, mortality and deaths for every scenario-year.

For each InMAP simulation it averages PM2.5 over every admin unit of the health baseline
(``exposure``), sizes each unit and age band from GCAM's population (``population``), takes
the baseline mortality rates, and applies every concentration-response function whose endpoint
the baseline has (``crf``, ``impact``). Results are reported for each admin unit, for each
parent level the baseline declares (a province, say), and for the whole region, and every
scenario is compared with the reference scenario. ``health/README.md`` explains the method.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from aphiam.health import crf as crf_module
from aphiam.health.baseline import HealthBaseline, pick_year
from aphiam.health.crf import ConcentrationResponseFunction, load_crf
from aphiam.health.exposure import CONCENTRATIONS, admin_exposure
from aphiam.health.impact import _age_band_lower_bound
from aphiam.health.population import BASELINE_WARNING, DEFAULT_SOURCE, unit_population
from aphiam.inmap.jobs import load_run_jobs
from aphiam.inmap.outputs import read_output

PRIMARY_CRF_ID = crf_module.DEFAULT_CRF_ID
DEATH_COLUMNS = ("deaths", "deaths_ci_low", "deaths_ci_high")
ESTIMATES = {"deaths": "central", "deaths_ci_low": "lower", "deaths_ci_high": "upper"}


class HealthStepError(RuntimeError):
    """The InMAP simulations, GCAM activity or health baseline cannot support the health step."""


@dataclass(frozen=True)
class Crf:
    function: ConcentrationResponseFunction
    source: str


def available_crfs(baseline: HealthBaseline) -> list[Crf]:
    """APHIAM's active CRFs, then the region's own from the baseline's ``crfs.csv``."""
    found: list[Crf] = []
    tables = [(crf_module.DEFAULT_CRF_PARAMETERS_PATH, "aphiam")]
    if baseline.crfs_path is not None:
        tables.append((baseline.crfs_path, "health_baseline"))
    for path, source in tables:
        table = pd.read_csv(path)
        if "status" in table:
            table = table.loc[table["status"].fillna("active").eq("active")]
        for crf_id in table["crf_id"]:
            if any(existing.function.crf_id == crf_id for existing in found):
                raise HealthStepError(f"CRF {crf_id!r} is defined by APHIAM and the baseline")
            found.append(Crf(load_crf(crf_id, path), source))
    return found


def gcam_population(activity_dir: Path) -> dict[tuple[str, int], float]:
    """GCAM's population (persons) by scenario and year, from the activity manifest."""
    manifest = json.loads((activity_dir / "manifest.json").read_text(encoding="utf-8"))
    totals = {}
    for scenario in manifest["scenarios"]:
        for year, thousands in (scenario.get("population_thousands") or {}).items():
            totals[(str(scenario["label"]), int(year))] = float(thousands) * 1000
    return totals


def _complete_jobs(job_manifest: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    _executable, jobs, manifest = load_run_jobs(job_manifest)
    incomplete = []
    for job in jobs:
        state_path = Path(job["output"]).parent / "run_state.json"
        state = json.loads(state_path.read_text()) if state_path.is_file() else {}
        if state.get("status") != "complete" or not Path(job["output"]).is_file():
            incomplete.append(f"{job['scenario']} {job['year']}")
    if incomplete:
        raise HealthStepError(
            f"InMAP simulations are not complete: {incomplete}; run the InMAP step"
        )
    return jobs, manifest


def unit_exposures(jobs: list[dict[str, Any]], baseline: HealthBaseline) -> pd.DataFrame:
    frames = []
    for job in jobs:
        frame = admin_exposure(read_output(Path(job["output"])), baseline.units)
        frames.append(frame.assign(scenario=str(job["scenario"]), year=int(job["year"])))
    return pd.concat(frames, ignore_index=True)


def _deaths(rows: pd.DataFrame, crf: ConcentrationResponseFunction) -> pd.DataFrame:
    lower = rows["age_band"].map(_age_band_lower_bound)
    eligible = lower >= crf.valid_age_min
    if crf.valid_age_max is not None:
        eligible &= lower <= crf.valid_age_max
    rows = rows.loc[eligible].copy()
    for column, estimate in ESTIMATES.items():
        fraction = crf.apply(rows["TotalPM25"], age_band=rows["age_band"], estimate=estimate)
        rows[column] = fraction * rows["rate_per_person"] * rows["population"]
    return rows.groupby(["scenario", "year", "admin_id"], as_index=False)[
        list(DEATH_COLUMNS)
    ].sum()


def _levels(baseline: HealthBaseline) -> list[tuple[str, str | None, str | None]]:
    """(level, id column, name column) from finest to the whole region."""
    levels: list[tuple[str, str | None, str | None]] = [
        (baseline.admin_level, "admin_id", "admin_name")
    ]
    for level in baseline.parent_levels:
        name = f"{level}_name" if f"{level}_name" in baseline.units else None
        levels.append((level, f"{level}_id", name))
    levels.append(("region", None, None))
    return levels


def by_level(
    frame: pd.DataFrame,
    baseline: HealthBaseline,
    keys: list[str],
    sums: list[str],
    *,
    weighted: list[str] | None = None,
    weight: str | None = None,
) -> pd.DataFrame:
    """Unit rows summed (``sums``) or ``weight``-averaged (``weighted``) at every level."""
    units = pd.DataFrame(baseline.units.drop(columns="geometry"))
    region = str(baseline.manifest.get("region", "region"))
    data = frame.merge(units, on="admin_id", how="left")
    out = []
    for level, id_column, name_column in _levels(baseline):
        if id_column is None:
            data["area_id"], data["area_name"] = region, region
        else:
            data["area_id"] = data[id_column].astype(str)
            data["area_name"] = data[name_column] if name_column else data["area_id"]
        group_keys = ["area_id", "area_name", *keys]
        if weighted:
            products = [f"_{column}" for column in weighted]
            for column, product in zip(weighted, products):
                data[product] = data[column] * data[weight]
            result = data.groupby(group_keys, as_index=False)[[*products, weight]].sum()
            for column, product in zip(weighted, products):
                result[column] = result.pop(product) / result[weight]
            values = [*weighted, weight]
        else:
            result = data.groupby(group_keys, as_index=False)[sums].sum()
            values = sums
        result.insert(0, "level", level)
        out.append(result[["level", *group_keys, *values]])
    return pd.concat(out, ignore_index=True)


def avoided(deaths: pd.DataFrame, reference: str) -> pd.DataFrame:
    """Reference minus scenario, same year and area.

    Positive means fewer deaths than the reference.
    """
    keys = ["level", "area_id", "area_name", "crf_id", "year"]
    base = deaths.loc[deaths["scenario"].eq(reference), [*keys, *DEATH_COLUMNS]]
    others = deaths.loc[~deaths["scenario"].eq(reference)]
    merged = others.merge(base, on=keys, suffixes=("", "_reference"))
    out = merged[[*keys, "scenario"]].copy()
    out.insert(out.columns.get_loc("scenario"), "reference", reference)
    for column in DEATH_COLUMNS:
        out[f"avoided_{column}"] = merged[f"{column}_reference"] - merged[column]
    return out


def run_health(
    job_manifest: Path,
    activity_dir: Path,
    baseline: HealthBaseline,
    output_dir: Path,
    *,
    reference: str,
    population_source: str = DEFAULT_SOURCE,
) -> Path:
    """Write the health step's tables and manifest to ``output_dir`` and return the manifest."""
    jobs, run_manifest = _complete_jobs(job_manifest)
    exposures = unit_exposures(jobs, baseline)
    if reference not in set(exposures["scenario"]):
        raise HealthStepError(f"the reference scenario {reference!r} has no InMAP simulation")
    gcam = gcam_population(activity_dir) if population_source == "gcam" else {}

    rows, years_used = [], {}
    for (scenario, year), exposure in exposures.groupby(["scenario", "year"]):
        total = gcam.get((scenario, year)) if population_source == "gcam" else None
        if population_source == "gcam" and total is None:
            raise HealthStepError(
                f"GCAM gives no population for {scenario} {year}; use the baseline population"
            )
        population, population_year = unit_population(
            baseline, year, source=population_source, gcam_total=total
        )
        mortality_year = pick_year(set(baseline.mortality["year"]), year)
        rates = baseline.mortality.loc[baseline.mortality["year"].eq(mortality_year)]
        frame = population.merge(exposure[["admin_id", *CONCENTRATIONS]], on="admin_id")
        rows.append(
            frame.merge(
                rates[["admin_id", "age_band", "endpoint", "rate_per_person"]], how="left"
            ).assign(scenario=scenario, year=year)
        )
        years_used[f"{scenario} {year}"] = {
            "population_year": population_year,
            "mortality_year": mortality_year,
            "gcam_population": total,
        }
    inputs = pd.concat(rows, ignore_index=True)

    deaths, status = [], []
    for crf in available_crfs(baseline):
        function = crf.function
        record = {"crf_id": function.crf_id, "endpoint": function.endpoint, "source": crf.source}
        if function.endpoint not in baseline.endpoints:
            status.append(record | {"status": f"blocked: no {function.endpoint} mortality"})
            continue
        subset = inputs.loc[inputs["endpoint"].eq(function.endpoint)]
        deaths.append(_deaths(subset, function).assign(crf_id=function.crf_id))
        status.append(record | {"status": "complete"})
    if not deaths:
        raise HealthStepError("no CRF could run: the baseline has none of their endpoints")
    unit_deaths = pd.concat(deaths, ignore_index=True)

    population = inputs.drop_duplicates(["scenario", "year", "admin_id", "age_band"])
    people = population.groupby(["scenario", "year", "admin_id"], as_index=False)[
        "population"
    ].sum()
    exposure_table = by_level(
        exposures.merge(people, on=["scenario", "year", "admin_id"]),
        baseline,
        ["scenario", "year"],
        [],
        weighted=list(CONCENTRATIONS),
        weight="population",
    )
    death_table = by_level(
        unit_deaths, baseline, ["crf_id", "scenario", "year"], list(DEATH_COLUMNS)
    )
    avoided_table = avoided(death_table, reference)

    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "exposure": output_dir / "exposure.csv",
        "deaths": output_dir / "deaths.csv",
        "avoided_deaths": output_dir / "avoided_deaths.csv",
        "crf_status": output_dir / "crf_status.csv",
    }
    exposure_table.to_csv(paths["exposure"], index=False)
    death_table.to_csv(paths["deaths"], index=False)
    avoided_table.to_csv(paths["avoided_deaths"], index=False)
    pd.DataFrame(status).to_csv(paths["crf_status"], index=False)

    iterations = int(run_manifest.get("num_iterations", 0))
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reference_scenario": reference,
        "primary_crf_id": PRIMARY_CRF_ID,
        "levels": [level for level, _, _ in _levels(baseline)],
        "population_source": population_source,
        "warnings": [BASELINE_WARNING] if population_source == "baseline" else [],
        "inmap_converged": iterations == 0,
        "inmap_note": (
            "InMAP ran to convergence."
            if iterations == 0
            else f"InMAP stopped after {iterations} iterations: a diagnostic, not a result."
        ),
        "health_baseline": {
            "producer": baseline.manifest.get("producer"),
            "admin_level": baseline.admin_level,
            "admin_units": len(baseline.units),
        },
        "years_used": years_used,
        "concentration": (
            "In-region PM2.5 in each scenario (InMAP, from the region's own emissions), not "
            "total ambient PM2.5: deaths are those attributable to in-region PM2.5."
        ),
        "outputs": {name: path.name for name, path in paths.items()},
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return manifest_path
