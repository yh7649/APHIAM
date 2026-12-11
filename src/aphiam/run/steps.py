"""The steps of a run: GCAM scenarios in, air quality and health impacts out.

Each step reads the region config (``configs/regions/<region>.yaml``) and writes under one
run folder (default ``results/runs/aphiam/<region>/``):

- ``activity``: reads every scenario in scenarios/ for the region's GCAM region and writes
  one activity table per scenario (``activity/``, ``aphiam/gcam-activity/1``).
- ``emissions``: the region's emissions package turns that activity into InMAP-ready
  emissions (``emissions/``, ``aphiam/emissions-bundle/2``).
- ``inmap``: one InMAP simulation per scenario-year (``inmap/``).
- ``health``: the region's health package builds its baseline (``health_baseline/``), then
  exposure, population and deaths for every scenario against the reference (``health/``).
- ``compare`` (the comparison step): the region's air quality package supplies monitor data
  (``observations/``) and the reference scenario's InMAP simulation for the evaluation year
  is compared with it (``compare/``). The ``compare`` options of the region config decide
  which monitors count and how many may be lost. A region without an air quality package
  skips this step.
- ``report``: tables and figures (``tables/``, ``figures/``).

``run_record.json`` records the region config, every data package's release and the
options used. The command line is ``aphiam`` (``run/cli.py``), and these functions are what
it calls.

The health, comparison and report outputs are the run's results and always stay. The
intermediate ones (``activity/``, ``emissions/``, ``inmap/``) all stay by default. Naming
fewer in ``keep`` removes the others once every step of the invocation that reads them has
finished. A kept output is reused when nothing that fed it changed, and the log says so.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
from typing import Any

from aphiam.config.paths import SCENARIOS_DIR
from aphiam.run.development import not_available
from aphiam.run.providers import (
    RECORD_FILENAME,
    ProviderError,
    Region,
    default_workspace,
    plugin_pins,
    read_manifest,
    record,
    run,
    withheld_credentials,
)

STEPS = ("activity", "emissions", "inmap", "health", "compare", "report")
FIXED_DATA = {"health": "health_baseline", "air_quality": "observations"}
# The intermediate outputs a user can choose to keep. The results always stay.
INTERMEDIATE = ("activity", "emissions", "inmap")
DEFAULT_KEEP = INTERMEDIATE  # nothing is deleted unless the user asks
# Which steps read which earlier step's folder, to know when an unkept one can go.
READS = {
    "emissions": ("activity",),
    "inmap": ("emissions",),
    "health": ("inmap", "activity"),
    "compare": ("inmap",),
    "report": (),
}
# About how long one InMAP simulation of one scenario-year takes to convergence.
MINUTES_PER_INMAP_RUN = 30
# From this long, the time estimate suggests a cluster.
CLUSTER_SUGGESTION_MINUTES = 120
CLUSTER_MODES = ("submit", "folder")
EMISSIONS_STAMP = "aphiam_inputs.json"


@dataclass(frozen=True)
class RunOptions:
    run_dir: Path
    scenarios_dir: Path = SCENARIOS_DIR
    reference: str | None = None
    iterations: int = 0
    workers: int = 1
    population: str | None = None
    power_sector: str | None = None
    emissions_workspace: Path | None = None
    allow_unpinned: bool = False
    rebuild_data: bool = False
    keep: tuple[str, ...] = DEFAULT_KEEP
    cluster: str | None = None
    # Where emission masses come from: the region's emissions package (``package``) or
    # GCAM's own non-CO2 output, spatially allocated by the package (``gcam``).
    emissions_mass: str | None = None


def parse_keep(values: list[str] | None) -> tuple[str, ...]:
    """``--keep`` values: step names, ``all`` or ``none``. The default keeps them all."""
    if not values:
        return DEFAULT_KEEP
    chosen: list[str] = []
    for value in values:
        for part in str(value).split(","):
            part = part.strip()
            if not part:
                continue
            if part == "all":
                chosen.extend(INTERMEDIATE)
            elif part == "none":
                chosen.clear()
            elif part in INTERMEDIATE:
                chosen.append(part)
            elif part in STEPS:
                continue  # results always stay, and accepting the name keeps scripts simple
            else:
                raise ValueError(
                    f"--keep takes {', '.join(INTERMEDIATE)}, all or none, not {part!r}"
                )
    return tuple(step for step in INTERMEDIATE if step in chosen)


def estimate(scenario_years: int, workers: int = 1, iterations: int = 0) -> dict[str, Any]:
    """How long the InMAP step will take, and whether a cluster is worth it.

    The time per simulation is for a run to convergence. A run with a fixed number of
    iterations stops early, so it gets no estimate, and the note says it is not converged.
    """
    workers = max(1, int(workers))
    if iterations > 0:
        return {
            "scenario_years": scenario_years,
            "workers": workers,
            "minutes_per_run": None,
            "minutes": None,
            "text": "not estimated",
            "suggest_cluster": False,
            "note": (
                f"{scenario_years} InMAP simulations stopped after {iterations} iterations, "
                "not converged, so their results only check that the steps connect"
            ),
        }
    minutes = scenario_years * MINUTES_PER_INMAP_RUN / workers
    hours = minutes / 60
    if minutes < 60:
        text = f"about {minutes:.0f} minutes"
    else:
        text = f"about {hours:.1f} hours" if hours < 48 else f"about {hours / 24:.1f} days"
    suggest = minutes >= CLUSTER_SUGGESTION_MINUTES
    return {
        "scenario_years": scenario_years,
        "workers": workers,
        "minutes_per_run": MINUTES_PER_INMAP_RUN,
        "minutes": minutes,
        "text": text,
        "suggest_cluster": suggest,
        "note": (
            f"{scenario_years} InMAP simulations at about {MINUTES_PER_INMAP_RUN} minutes each"
            + (f", {workers} in parallel" if workers > 1 else "")
            + (
                ". Consider a cluster for runs this long (cluster modes are in development)."
                if suggest
                else "."
            )
        ),
    }


def _record_options(run_dir: Path, **options: object) -> None:
    path = run_dir / RECORD_FILENAME
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    existing.setdefault("options", {}).update(options)
    run_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def reference_scenario(region: Region, options: RunOptions) -> str:
    return options.reference or str(
        region.settings.get("run", {}).get("reference_scenario", "ref")
    )


def bundle_scenarios(run_dir: Path) -> list[str]:
    manifest = json.loads((run_dir / "emissions" / "manifest.json").read_text(encoding="utf-8"))
    return sorted({str(job["scenario"]) for job in manifest["jobs"]})


def require_reference(run_dir: Path, reference: str) -> None:
    scenarios = bundle_scenarios(run_dir)
    if reference not in scenarios:
        raise ProviderError(
            f"every scenario is compared with {reference!r}, which is not among {scenarios}. "
            f"Name that scenario's file {reference}.xml (or .zip, or a folder) in scenarios/, "
            "or choose another reference."
        )


EMISSIONS_MASS = ("package", "gcam")


def emissions_mass(region: Region, options: RunOptions) -> str:
    """``package`` (the region's factors on GCAM's activity) or ``gcam`` (GCAM's own masses)."""
    mass = options.emissions_mass or str(
        region.settings.get("emissions", {}).get("mass", "package")
    )
    if mass not in EMISSIONS_MASS:
        raise ProviderError(
            f"emission masses come from {' or '.join(EMISSIONS_MASS)}, not {mass!r}"
        )
    return mass


def activity(region: Region, options: RunOptions) -> None:
    from aphiam.gcam.scenarios import ScenarioError, build_activity

    power = options.power_sector or region.settings.get("activity", {}).get("power_sector", "gcam")
    if power == "macro":
        not_available("macro")
    gcam = region.settings.get("gcam", {})
    if not gcam.get("region") or not gcam.get("years"):
        raise ProviderError(f"{region.path} needs gcam.region and gcam.years")
    mass = emissions_mass(region, options)
    try:
        manifest = build_activity(
            options.run_dir / "activity",
            scenarios_dir=options.scenarios_dir,
            region=str(gcam["region"]),
            years=[int(year) for year in gcam["years"]],
            emissions=mass == "gcam",
        )
    except ScenarioError as error:
        raise ProviderError(str(error)) from error
    path = options.run_dir / RECORD_FILENAME
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    existing["activity"] = {
        key: manifest[key] for key in ("schema", "producer", "gcam_region", "years")
    } | {
        "power_sector": power,
        "gcam_emissions": mass == "gcam",
        "scenarios": {
            s["label"]: {"source": s["source"], "source_sha256": s["source_sha256"]}
            for s in manifest["scenarios"]
        },
    }
    options.run_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for scenario in manifest["scenarios"]:
        state = "cached" if scenario["cached"] else "read"
        print(f"{scenario['label']}: {scenario['rows']} activity rows ({state})")


# aphiam-R1 (record-package-command-and-plugin-pins)
def _emissions_inputs(region: Region, options: RunOptions) -> dict[str, Any]:
    """What fed the emissions step: the activity's sources, the package's pin, its command
    (which carries options such as the factors it uses) and its plug-ins' pins."""
    activity_manifest = options.run_dir / "activity" / "manifest.json"
    if not activity_manifest.is_file():
        raise ProviderError(f"no activity in {options.run_dir}: run the activity step first")
    manifest = json.loads(activity_manifest.read_text(encoding="utf-8"))
    mass = emissions_mass(region, options)
    return {
        "emissions_mass": mass,
        "gcam_mass_args": list(region.provider("emissions").gcam_mass_args)
        if mass == "gcam"
        else [],
        "activity_sha256": hashlib.sha256(activity_manifest.read_bytes()).hexdigest(),
        "scenarios": {
            str(s["label"]): s.get("source_sha256") for s in manifest.get("scenarios", [])
        },
        "years": manifest.get("years"),
        "gcam_region": manifest.get("gcam_region"),
        "package_commit": region.provider("emissions").commit,
        "command": list(region.provider("emissions").command),
        "plugins": plugin_pins(region.provider("emissions")),
    }


def _gcam_mass_args(region: Region, options: RunOptions) -> tuple[str, ...]:
    """The extra arguments for a run on GCAM's own masses, after checking it can be done."""
    provider = region.provider("emissions")
    if emissions_mass(region, options) != "gcam":
        return ()
    if not provider.gcam_mass_args:
        raise ProviderError(
            f"{provider.package} (pinned for {region.name}) does not take GCAM's own emission "
            f"masses: {region.path} gives it no gcam_mass_args. Use --emissions-mass package, "
            "or pin a release of the package that can and add its arguments (docs/regions.md)."
        )
    manifest = json.loads((options.run_dir / "activity" / "manifest.json").read_text("utf-8"))
    scenarios = manifest.get("scenarios", [])
    missing = [s["label"] for s in scenarios if not s.get("emissions_table")]
    if missing:
        raise ProviderError(
            f"the activity has no GCAM emissions for {missing}: run the activity step again "
            "with --emissions-mass gcam"
        )
    gaps = {
        s["label"]: s["emissions_years_missing"]
        for s in scenarios
        if s.get("emissions_years_missing") or not s.get("emissions_rows")
    }
    if gaps:
        raise ProviderError(
            f"GCAM reports no non-CO2 emissions for some model years {gaps}; a run on GCAM's "
            "masses would place nothing there"
        )
    return provider.gcam_mass_args


def _check_mass_source(manifest: dict[str, Any], mass: str) -> None:
    """The emissions bundle's manifest says where the masses came from.

    It must agree with what was asked.
    """
    recorded = manifest.get("mass_source")
    expected = "gcam" if mass == "gcam" else "package"
    if recorded is None:
        if mass == "gcam":
            raise ProviderError(
                "the emissions package did not record mass_source in its manifest, so the "
                "emissions bundle may not be on GCAM's masses"
            )
        return
    if recorded != expected:
        raise ProviderError(
            f"asked for {expected} emission masses, but the emissions bundle says {recorded!r}"
        )


def emissions(region: Region, options: RunOptions) -> None:
    provider = region.provider("emissions")
    output_dir = options.run_dir / "emissions"
    inputs = _emissions_inputs(region, options)
    extra = _gcam_mass_args(region, options)
    inputs["command"] += list(extra)
    stamp = output_dir / EMISSIONS_STAMP
    if (
        "emissions" in options.keep
        and stamp.is_file()
        and (output_dir / "manifest.json").is_file()
    ):
        if json.loads(stamp.read_text(encoding="utf-8")) == inputs:
            try:
                manifest = read_manifest(
                    provider, output_dir, allow_unpinned=options.allow_unpinned
                )
            except ProviderError:
                manifest = None
            if manifest is not None:
                record(options.run_dir, region, provider, manifest, command=inputs["command"])
                print(f"emissions: reusing {output_dir}; nothing that fed it changed")
                return
    # A failed or interrupted run must not leave an older stamp that would reuse its emissions
    # bundle.
    stamp.unlink(missing_ok=True)
    manifest = run(
        provider,
        output_dir=output_dir,
        workspace=(options.emissions_workspace or default_workspace(region, provider)).resolve(),
        # {years} is the activity's years, which are the region config's gcam.years.
        values={
            "activity_dir": str(options.run_dir / "activity"),
            "years": [str(int(year)) for year in inputs["years"] or ()],
        },
        allow_unpinned=options.allow_unpinned,
        withhold=withheld_credentials(region, provider),
        extra_args=extra,
    )
    _check_mass_source(manifest, inputs["emissions_mass"])
    stamp.write_text(json.dumps(inputs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    path = record(options.run_dir, region, provider, manifest, command=inputs["command"])
    _record_options(options.run_dir, emissions_mass=inputs["emissions_mass"])
    print(f"{len(manifest['jobs'])} jobs in the emissions bundle; package recorded in {path}")


def fixed_data(region: Region, role: str, options: RunOptions, **values: str) -> Path:
    """A data package's fixed dataset: reused when already built by the pinned release."""
    provider = region.provider(role)
    output_dir = options.run_dir / FIXED_DATA[role]
    if not options.rebuild_data and (output_dir / "manifest.json").is_file():
        try:
            manifest = read_manifest(provider, output_dir, allow_unpinned=options.allow_unpinned)
        except ProviderError:
            manifest = None
        if manifest is not None:
            record(options.run_dir, region, provider, manifest)
            print(f"{role}: reusing {output_dir}; the pinned release built it")
            return output_dir
    manifest = run(
        provider,
        output_dir=output_dir,
        workspace=default_workspace(region, provider).resolve(),
        values=values,
        allow_unpinned=options.allow_unpinned,
        withhold=withheld_credentials(region, provider),
    )
    record(options.run_dir, region, provider, manifest)
    return output_dir


def inmap(region: Region, options: RunOptions) -> None:
    from aphiam.inmap.jobs import DEFAULT_INSTALLATION_MANIFEST, prepare_run_instructions, run_all

    if options.cluster:
        not_available(f"cluster_{options.cluster}")
    bundles = read_manifest(
        region.provider("emissions"), options.run_dir / "emissions", allow_unpinned=True
    )
    if options.emissions_mass is not None:
        # Asked for explicitly: the emissions bundle on disk must be the one asked for.
        _check_mass_source(bundles, options.emissions_mass)
    require_reference(options.run_dir, reference_scenario(region, options))
    jobs = prepare_run_instructions(
        options.run_dir / "emissions",
        DEFAULT_INSTALLATION_MANIFEST,
        options.run_dir / "inmap",
        num_iterations=options.iterations,
    )
    _record_options(
        options.run_dir,
        inmap=region.settings.get("inmap", "global_inmap"),
        keep=list(options.keep),
    )
    print(f"prepared {jobs}")
    count = int(json.loads(jobs.read_text(encoding="utf-8")).get("job_count", 1))
    guess = estimate(count or 1, options.workers, options.iterations)
    print(f"estimated time: {guess['text']} ({guess['note']}); saved runs are reused.")
    run_all(jobs, max_workers=options.workers, force="inmap" not in options.keep)


def health(region: Region, options: RunOptions) -> None:
    from aphiam.health.assess import run_health
    from aphiam.health.baseline import load_baseline
    from aphiam.health.population import BASELINE_WARNING, DEFAULT_SOURCE

    reference = reference_scenario(region, options)
    require_reference(options.run_dir, reference)
    population = options.population or region.settings.get("health", {}).get(
        "population", DEFAULT_SOURCE
    )
    if population == "baseline":
        print(f"warning: {BASELINE_WARNING}")
    baseline = load_baseline(fixed_data(region, "health", options))
    manifest = run_health(
        options.run_dir / "inmap" / "run_jobs.json",
        options.run_dir / "activity",
        baseline,
        options.run_dir / "health",
        reference=reference,
        population_source=population,
    )
    _record_options(options.run_dir, reference_scenario=reference, population=population)
    written = json.loads(manifest.read_text(encoding="utf-8"))
    if not written.get("inmap_converged", True):
        print(f"warning: {written['inmap_note']}")
    print(f"health outputs in {manifest.parent}")


def compare_settings(region: Region) -> dict[str, Any]:
    """The region config's ``compare`` options ``compare_inmap`` takes, with its defaults.

    ``max_unlocated_share``: the largest share of analysis-ready monitors the check may lose
    for want of coordinates or a grid cell. ``exclude_station_types``: station types left out of
    the comparison (used only when the monitor table has a ``station_type`` column).
    ``observed_column``: the table column compared with InMAP.
    """
    from aphiam.compare.monitors import (
        DEFAULT_EXCLUDED_STATION_TYPES,
        DEFAULT_MAX_UNLOCATED_SHARE,
        STATION_TYPES,
    )

    if "validation" in region.settings:
        raise ProviderError(f"{region.path}: the validation: section is now compare:")
    settings = region.settings.get("compare") or {}
    if "exclude_site_types" in settings:
        raise ProviderError(
            f"{region.path}: compare.exclude_site_types is now exclude_station_types "
            "(aphiam/airquality-obs/2)"
        )
    share = settings.get("max_unlocated_share", DEFAULT_MAX_UNLOCATED_SHARE)
    if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 <= share <= 1:
        raise ProviderError(
            f"{region.path}: compare.max_unlocated_share must be a number from 0 to 1, "
            f"not {share!r}"
        )
    types = settings.get("exclude_station_types", list(DEFAULT_EXCLUDED_STATION_TYPES))
    if types is None:
        types = []
    if isinstance(types, str) or not all(isinstance(t, str) for t in types):
        raise ProviderError(
            f"{region.path}: compare.exclude_station_types must be a list of station types, "
            f"not {types!r}"
        )
    unknown = [t for t in types if t not in STATION_TYPES]
    if unknown:
        raise ProviderError(
            f"{region.path}: compare.exclude_station_types names {unknown}; station types are "
            f"{list(STATION_TYPES)} (docs/schemas/airquality-obs.md)"
        )
    column = settings.get("observed_column", "annual_mean")
    if not isinstance(column, str) or not column:
        raise ProviderError(f"{region.path}: compare.observed_column must be a column name")
    return {
        "max_unlocated_share": float(share),
        "exclude_station_types": tuple(types),
        "observed_column": column,
    }


def compare(region: Region, options: RunOptions) -> None:
    from aphiam.compare.monitors import compare_inmap

    if "air_quality" not in region.providers:
        print(f"compare: {region.label} has no air quality package; skipped")
        return
    settings = compare_settings(region)
    year = int(region.settings.get("compare", {}).get("year", 0))
    if not year:
        raise ProviderError(f"{region.path} names no compare.year")
    reference = reference_scenario(region, options)
    output = options.run_dir / "inmap" / "outputs" / reference / str(year) / "concentrations.shp"
    if not output.is_file():
        raise ProviderError(f"no InMAP simulation of {reference} {year} to compare: {output}")
    observations = fixed_data(region, "air_quality", options, evaluation_year=str(year))
    jobs = options.run_dir / "inmap" / "run_jobs.json"
    iterations = (
        int(json.loads(jobs.read_text(encoding="utf-8")).get("num_iterations", 0))
        if jobs.is_file()
        else None
    )
    manifest = compare_inmap(
        observations_dir=observations,
        inmap_output=output,
        year=year,
        output_dir=options.run_dir / "compare",
        inmap_iterations=iterations,
        **settings,
    )
    selection = json.loads(manifest.read_text(encoding="utf-8"))["selection"]
    print(
        f"comparison: {selection['used']} of {selection['analysis_ready']} analysis-ready "
        f"monitors compared; monitors_excluded.csv lists the others and why"
    )
    if iterations:
        print(
            f"warning: InMAP stopped after {iterations} iterations, so the comparison is a "
            "diagnostic, not a result"
        )
    print(f"comparison outputs in {manifest.parent}")


def report(region: Region, options: RunOptions) -> None:
    from aphiam.health.baseline import load_baseline
    from aphiam.health.report import write_report
    from aphiam.run.methods import write_methods

    if not (options.run_dir / "health" / "manifest.json").is_file():
        raise ProviderError(
            f"no health results in {options.run_dir / 'health'}: the report is built from "
            "them, so run the health step first (aphiam run health)"
        )
    baseline = load_baseline(options.run_dir / FIXED_DATA["health"])
    path = write_report(
        options.run_dir / "health",
        baseline,
        options.run_dir / "figures",
        options.run_dir / "tables",
    )
    methods = write_methods(options.run_dir, region)
    print(f"report in {path.parent}; methods paragraph in {methods['path']}")


def discard_unkept(run_dir: Path, steps: tuple[str, ...], keep: tuple[str, ...]) -> list[str]:
    """Remove the intermediate outputs this invocation made, read, and was not asked to keep."""
    removed = []
    for step in INTERMEDIATE:
        if step in keep or step not in steps:
            continue
        readers = [later for later, reads in READS.items() if step in reads]
        if not any(reader in steps for reader in readers):
            continue  # nothing of this invocation read it, so it is the result the user wanted
        folder = run_dir / step
        if folder.is_dir():
            shutil.rmtree(folder)
            removed.append(step)
    return removed


def run_steps(region: Region, steps: tuple[str, ...], options: RunOptions) -> None:
    functions = {
        "activity": activity,
        "emissions": emissions,
        "inmap": inmap,
        "health": health,
        "compare": compare,
        "report": report,
    }
    for step in steps:
        functions[step](region, options)
        if step == "emissions" and len(steps) > 1:
            require_reference(options.run_dir, reference_scenario(region, options))
    removed = discard_unkept(options.run_dir, steps, options.keep)
    if removed:
        print(
            f"removed {', '.join(removed)} outputs, as --keep did not name them "
            f"(kept: {', '.join(options.keep) or 'none'})"
        )
