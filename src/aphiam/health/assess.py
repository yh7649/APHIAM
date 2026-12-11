"""The health step: exposure, population, mortality and deaths for every scenario-year.

For each InMAP simulation it averages PM2.5 over every admin unit of the health baseline
(``exposure``), sizes each unit and age band from GCAM's population (``population``, which
also joins the baseline's series to GCAM's past the baseline's last year), takes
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
from typing import TYPE_CHECKING, Any

import pandas as pd

from aphiam.health import crf as crf_module
from aphiam.health.baseline import HealthBaseline, pick_year
from aphiam.health.crf import ConcentrationResponseFunction, load_crf
from aphiam.health.exposure import RAW_TOTAL, admin_exposure, concentration_columns
from aphiam.health.impact import _age_band_lower_bound
from aphiam.health.population import (
    BASELINE_WARNING,
    DEFAULT_SOURCE,
    TAU_YEARS,
    unit_population,
)
from aphiam.inmap.jobs import load_run_jobs
from aphiam.inmap.outputs import read_output

if TYPE_CHECKING:
    from aphiam.correction.terms import CorrectionTerms

PRIMARY_CRF_ID = crf_module.DEFAULT_CRF_ID
DEATH_COLUMNS = ("deaths", "deaths_ci_low", "deaths_ci_high")
ESTIMATES = {"deaths": "central", "deaths_ci_low": "lower", "deaths_ci_high": "upper"}
# aphiam-M8 (correction-term-constant-to-2100): with a correction, the central deaths from
# InMAP's own PM2.5 as well, so the report can show them beside the corrected ones.
RAW_DEATHS = "deaths_raw"
# aphiam-M4 (health-uses-bias-corrected-pm25)
UNCORRECTED_WARNING = (
    "the health step used raw InMAP PM2.5, not bias-corrected PM2.5: the region config has "
    "no correction block (aphiam-M4), so these deaths only check that the steps connect"
)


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


def unit_exposures(
    jobs: list[dict[str, Any]],
    baseline: HealthBaseline,
    correction: CorrectionTerms | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Admin unit concentrations of every simulation, and the cells set to zero in each.

    With ``correction``, TotalPM25 is corrected per cell before it is averaged, and InMAP's
    own value is averaged beside it as TotalPM25_raw.
    """
    frames, clamped = [], {}
    for job in jobs:
        cells = read_output(Path(job["output"]))
        if correction is not None:
            cells, clamped[f"{job['scenario']} {job['year']}"] = correction.apply(cells)
        frame = admin_exposure(cells, baseline.units)
        frames.append(frame.assign(scenario=str(job["scenario"]), year=int(job["year"])))
    return pd.concat(frames, ignore_index=True), clamped


def correction_record(
    correction: CorrectionTerms | None, clamped: dict[str, int]
) -> dict[str, Any] | None:
    """What the health manifest says about the correction it applied (None: no correction)."""
    if correction is None:
        return None
    manifest = correction.manifest
    target = manifest.get("target") or {}
    base = manifest.get("base") or {}
    return {
        "status": manifest.get("status"),
        "form": correction.form,
        "target": {key: target.get(key) for key in ("kind", "product", "years")},
        "base": {key: base.get(key) for key in ("kind", "scenario", "year", "path", "converged")},
        "missing": manifest.get("missing"),
        "counts": manifest.get("counts"),
        "config_sha256": manifest.get("config_sha256"),
        "cells_set_to_zero": clamped,
        "decisions": manifest.get("decisions"),
    }


def _deaths(rows: pd.DataFrame, crf: ConcentrationResponseFunction) -> pd.DataFrame:
    lower = rows["age_band"].map(_age_band_lower_bound)
    eligible = lower >= crf.valid_age_min
    if crf.valid_age_max is not None:
        eligible &= lower <= crf.valid_age_max
    rows = rows.loc[eligible].copy()
    estimates = [(column, "TotalPM25", estimate) for column, estimate in ESTIMATES.items()]
    if RAW_TOTAL in rows:
        estimates.append((RAW_DEATHS, RAW_TOTAL, "central"))
    for column, concentration, estimate in estimates:
        fraction = crf.apply(rows[concentration], age_band=rows["age_band"], estimate=estimate)
        rows[column] = fraction * rows["rate_per_person"] * rows["population"]
    return rows.groupby(["scenario", "year", "admin_id"], as_index=False)[
        [column for column, _, _ in estimates]
    ].sum()


def death_columns(frame: pd.DataFrame) -> list[str]:
    """The death columns ``frame`` holds: the three estimates, and the raw central one if kept."""
    return [column for column in (*DEATH_COLUMNS, RAW_DEATHS) if column in frame]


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
    columns = death_columns(deaths)
    base = deaths.loc[deaths["scenario"].eq(reference), [*keys, *columns]]
    others = deaths.loc[~deaths["scenario"].eq(reference)]
    merged = others.merge(base, on=keys, suffixes=("", "_reference"))
    out = merged[[*keys, "scenario"]].copy()
    out.insert(out.columns.get_loc("scenario"), "reference", reference)
    for column in columns:
        out[f"avoided_{column}"] = merged[f"{column}_reference"] - merged[column]
    return out


# aphiam-R5 (korea-years-2021-on-five-year-steps)
def years_without_reference(exposures: pd.DataFrame, reference: str) -> dict[str, list[int]]:
    """Each other scenario's years the reference has no simulation for.

    Scenarios can end at different periods. A year past the reference's last one still gets
    deaths, but ``avoided`` has nothing to compare it with, so it gets no avoided deaths.
    """
    pairs = exposures[["scenario", "year"]].drop_duplicates()
    covered = set(pairs.loc[pairs["scenario"].eq(reference), "year"].astype(int))
    out: dict[str, list[int]] = {}
    for scenario, group in pairs.loc[~pairs["scenario"].eq(reference)].groupby("scenario"):
        years = sorted(int(year) for year in group["year"] if int(year) not in covered)
        if years:
            out[str(scenario)] = years
    return out


def unmatched_warning(unmatched: dict[str, list[int]], reference: str) -> str:
    """The warning for scenario-years with deaths but no avoided deaths."""
    named = ", ".join(f"{label} {years}" for label, years in sorted(unmatched.items()))
    return (
        f"the reference scenario {reference!r} has no simulation for {named}, so those years "
        "have deaths but no avoided deaths. Choose a reference that runs to every other "
        "scenario's last period to compare them."
    )


def run_health(
    job_manifest: Path,
    activity_dir: Path,
    baseline: HealthBaseline,
    output_dir: Path,
    *,
    reference: str,
    population_source: str = DEFAULT_SOURCE,
    correction: CorrectionTerms | None = None,
) -> Path:
    """Write the health step's tables and manifest to ``output_dir`` and return the manifest.

    ``correction`` holds the correct step's terms. Without it the step uses raw InMAP PM2.5
    and its manifest warns (aphiam-M4).
    """
    jobs, run_manifest = _complete_jobs(job_manifest)
    exposures, clamped = unit_exposures(jobs, baseline, correction)
    columns = concentration_columns(exposures)
    if reference not in set(exposures["scenario"]):
        raise HealthStepError(f"the reference scenario {reference!r} has no InMAP simulation")
    gcam = gcam_population(activity_dir)
    last_population_year = int(baseline.population["year"].max())

    rows, years_used = [], {}
    for (scenario, year), exposure in exposures.groupby(["scenario", "year"]):
        totals = {y: value for (label, y), value in gcam.items() if label == scenario}
        total = totals.get(year)
        if population_source == "gcam" and total is None:
            raise HealthStepError(
                f"GCAM gives no population for {scenario} {year}; use the baseline population"
            )
        try:
            population, population_year = unit_population(
                baseline, year, source=population_source, gcam=totals
            )
        except ValueError as error:
            if year <= last_population_year:
                raise
            # aphiam-H7 (population-past-projections-follows-gcam)
            raise HealthStepError(
                f"{scenario} {year} comes after the health baseline's last population year "
                f"({last_population_year}), so its population follows GCAM's: {error}"
            ) from error
        mortality_year = pick_year(set(baseline.mortality["year"]), year)
        rates = baseline.mortality.loc[baseline.mortality["year"].eq(mortality_year)]
        frame = population.merge(exposure[["admin_id", *columns]], on="admin_id")
        rows.append(
            frame.merge(
                rates[["admin_id", "age_band", "endpoint", "rate_per_person"]], how="left"
            ).assign(scenario=scenario, year=year)
        )
        years_used[f"{scenario} {year}"] = {
            "population_year": population_year,
            "mortality_year": mortality_year,
            # GCAM's figure is the total used only with the gcam source.
            "gcam_population": total if population_source == "gcam" else None,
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
        weighted=columns,
        weight="population",
    )
    death_table = by_level(
        unit_deaths, baseline, ["crf_id", "scenario", "year"], death_columns(unit_deaths)
    )
    avoided_table = avoided(death_table, reference)
    unmatched = years_without_reference(exposures, reference)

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
        # aphiam-H7 (population-past-projections-follows-gcam)
        "population_joined_to_gcam": (
            {"after_year": last_population_year, "tau_years": TAU_YEARS}
            if max(exposures["year"]) > last_population_year
            else None
        ),
        "warnings": ([BASELINE_WARNING] if population_source == "baseline" else [])
        + ([UNCORRECTED_WARNING] if correction is None else [])
        + ([unmatched_warning(unmatched, reference)] if unmatched else []),
        "years_without_reference": unmatched,
        "correction": correction_record(correction, clamped),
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
            if correction is None
            else f"Bias-corrected PM2.5 ({correction.form} correction toward "
            f"{(correction.manifest.get('target') or {}).get('kind')} PM2.5, from the correct "
            "step): TotalPM25 is corrected and TotalPM25_raw is InMAP's own. The components "
            "are not corrected. deaths_raw and avoided_deaths_raw are the central estimates "
            "from TotalPM25_raw (aphiam-M8)."
        ),
        "outputs": {name: path.name for name, path in paths.items()},
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return manifest_path
