"""The steps of a run: GCAM scenarios in, air quality and health impacts out.

Each step reads the region config (``configs/regions/<region>.yaml``) and writes under one
run folder (default ``results/runs/aphiam/<region>/``):

- ``activity``: reads every scenario in scenarios/ for the region's GCAM region and writes
  one activity table per scenario (``activity/``, ``aphiam/gcam-activity/1``).
- ``emissions``: the region's emissions package turns that activity into InMAP-ready
  emissions (``emissions/``, ``aphiam/emissions-bundle/2``).
- ``inmap``: one InMAP simulation per scenario-year (``inmap/``). With ``--cluster folder`` it
  writes a folder for a Slurm cluster instead (``inmap/cluster/<run ID>/``, inmap/cluster.py),
  and the run stops there until ``aphiam cluster collect`` brings the outputs in. A later
  local ``inmap`` step reuses the collected outputs while it asks for the same
  ``--iterations`` and the emissions bundle is unchanged, and says why when it does not.
- ``correct``: correction terms per InMAP cell, from a base run and a target such as
  satellite PM2.5, with their evaluation against monitors (``correction/``). It runs only
  when the region config has a ``correction`` block (``correction/README.md``).
- ``health``: the region's health package builds its baseline (``health_baseline/``), then
  exposure, population and deaths for every scenario against the reference (``health/``).
  With a ``correction`` block it uses the corrected PM2.5. Without one it uses raw InMAP
  PM2.5 and warns (aphiam-M4 (health-uses-bias-corrected-pm25)).
- ``compare`` (the comparison step): the region's air quality package supplies monitor data
  (``observations/``) and the reference scenario's InMAP simulation for the evaluation year
  is compared with it (``compare/``). The ``compare`` options of the region config decide
  which monitors count and how many may be lost. A region without an air quality package
  skips this step.
- ``report``: tables and figures (``tables/``, ``figures/``).

``run_record.json`` records the region config, every data package's release and the
options used. One command at a time writes a run folder: it holds ``.aphiam.lock`` there
while it works, and a second one stops with an error. The command line is ``aphiam``
(``run/cli.py``), and these functions are what it calls.

The health, comparison and report outputs are the run's results and always stay. The
intermediate ones (``activity/``, ``emissions/``, ``inmap/``) all stay by default. Naming
fewer in ``keep`` removes the others once every step of the invocation that reads them has
finished. A kept output is reused when nothing that fed it changed, and the log says so.
"""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
from dataclasses import dataclass
import errno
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

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None

STEPS = ("activity", "emissions", "inmap", "correct", "health", "compare", "report")
# What runs after InMAP, in order, as after `aphiam cluster collect`.
AFTER_INMAP = STEPS[STEPS.index("inmap") + 1 :]
FIXED_DATA = {"health": "health_baseline", "air_quality": "observations"}
# The intermediate outputs a user can choose to keep. The results always stay.
INTERMEDIATE = ("activity", "emissions", "inmap")
DEFAULT_KEEP = INTERMEDIATE  # nothing is deleted unless the user asks
# InMAP reads its iteration count from a TOML config, whose integers stop here.
MAX_ITERATIONS = 2**63 - 1
# Which steps read which earlier step's folder, to know when an unkept one can go.
READS = {
    "emissions": ("activity",),
    "inmap": ("emissions",),
    "correct": ("inmap",),
    "health": ("inmap", "activity"),
    "compare": ("inmap",),
    "report": (),
}
# About how long one InMAP simulation of one scenario-year takes to convergence. Korea's
# reference 2021 took 30,259 iterations, about 0.58 s each on a 14-core laptop, so about
# five hours (2026-12-11).
MINUTES_PER_INMAP_RUN = 300
# A run of more than this many scenario-years suggests a cluster, whatever the workers
# (project owner, 2026-12-11): at about five hours each, any longer run is a cluster job.
CLUSTER_SUGGESTION_SCENARIO_YEARS = 1
CLUSTER_MODES = ("submit", "folder")
EMISSIONS_STAMP = "aphiam_inputs.json"
# Held by the command writing a run folder. A hidden name, so no screen lists it as an output.
LOCK_NAME = ".aphiam.lock"
# What flock raises on a file system that cannot lock, where the run goes on unlocked.
CANNOT_LOCK = {errno.ENOLCK, errno.EOPNOTSUPP, errno.ENOTSUP}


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
    # The cluster in configs/clusters/ a --cluster folder is written for.
    cluster_config: str = "della"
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
    suggest = scenario_years > CLUSTER_SUGGESTION_SCENARIO_YEARS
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
                ". Consider a cluster for more than one scenario-year (--cluster folder)."
                if suggest
                else "."
            )
        ),
    }


def commands_for(steps: tuple[str, ...]) -> str:
    """The commands that run these steps one at a time, for a message."""
    return ", then ".join(f"`aphiam run {step}`" for step in steps)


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


# aphiam-R5 (korea-years-2021-on-five-year-steps)
def scenario_years(manifest: dict[str, Any]) -> dict[str, list[int]]:
    """Each scenario's model years: the activity's listed years (gcam.years) it holds."""
    listed = sorted(int(year) for year in manifest.get("years") or ())
    own = {}
    for scenario in manifest.get("scenarios", []):
        missing = {int(year) for year in scenario.get("years_missing") or ()}
        own[str(scenario["label"])] = [year for year in listed if year not in missing]
    return own


# aphiam-R5 (korea-years-2021-on-five-year-steps)
def check_activity_years(manifest: dict[str, Any], region: Region) -> None:
    """Stop when a scenario has a gap in its model years, before any later step.

    gcam.years lists the periods a run reads, and each scenario runs from the first of them
    to its own last period. A scenario that ends sooner is fine. One that lacks the first
    year, or a listed period before its own last one, is a gap.
    """
    listed = sorted(int(year) for year in manifest.get("years") or ())
    if not listed:
        raise ProviderError(
            f"the activity lists no model years: check gcam.years in {region.path}"
        )
    gaps = []
    for label, years in sorted(scenario_years(manifest).items()):
        if not years:
            gaps.append(f"{label} has none of the listed years")
            continue
        missing = [y for y in listed if y not in years and (y == listed[0] or y < years[-1])]
        if missing:
            gaps.append(f"{label} lacks {missing} (its last period is {years[-1]})")
    if gaps:
        named = ", ".join(gaps)
        raise ProviderError(
            f"some scenarios have gaps in their model years: {named}. Each scenario must hold "
            f"{listed[0]} and every period of gcam.years in {region.path} up to its own last "
            "one. Nothing after the activity step was run."
        )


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
    check_activity_years(manifest, region)
    years = scenario_years(manifest)
    path = options.run_dir / RECORD_FILENAME
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    # "years" is gcam.years, the periods read. Each scenario's own model years are recorded
    # with it, since a scenario can end before the last listed period (aphiam-R5).
    existing["activity"] = {
        key: manifest[key] for key in ("schema", "producer", "gcam_region", "years")
    } | {
        "power_sector": power,
        "gcam_emissions": mass == "gcam",
        "scenarios": {
            s["label"]: {
                "source": s["source"],
                "source_sha256": s["source_sha256"],
                "years": years[str(s["label"])],
            }
            for s in manifest["scenarios"]
        },
    }
    options.run_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for scenario in manifest["scenarios"]:
        state = "cached" if scenario["cached"] else "read"
        own = years[str(scenario["label"])]
        print(
            f"{scenario['label']}: {scenario['rows']} activity rows ({state}), "
            f"{len(own)} model years from {own[0]} to {own[-1]}"
        )


# aphiam-R1 (record-package-command-and-plugin-pins)
def _emissions_inputs(region: Region, options: RunOptions) -> dict[str, Any]:
    """What fed the emissions step: the activity's sources, the package's pin, its command
    (which carries options such as the factors it uses) and its plug-ins' pins."""
    activity_manifest = options.run_dir / "activity" / "manifest.json"
    if not activity_manifest.is_file():
        raise ProviderError(f"no activity in {options.run_dir}: run the activity step first")
    manifest = json.loads(activity_manifest.read_text(encoding="utf-8"))
    check_activity_years(manifest, region)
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
        "years": scenario_years(manifest),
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
    # Only a scenario's own model years need GCAM's emissions (aphiam-R5).
    years = scenario_years(manifest)
    gaps = {}
    for s in scenarios:
        missing = sorted(set(s.get("emissions_years_missing") or ()) & set(years[str(s["label"])]))
        if missing or not s.get("emissions_rows"):
            gaps[s["label"]] = missing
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
        values={"activity_dir": str(options.run_dir / "activity")},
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

    if options.cluster == "submit":
        not_available("cluster_submit")
    bundles = read_manifest(
        region.provider("emissions"), options.run_dir / "emissions", allow_unpinned=True
    )
    if options.emissions_mass is not None:
        # Asked for explicitly: the emissions bundle on disk must be the one asked for.
        _check_mass_source(bundles, options.emissions_mass)
    require_reference(options.run_dir, reference_scenario(region, options))
    if options.cluster == "folder":
        cluster_folder(region, options)
        return
    from aphiam.inmap.cluster import collected_run, retire_record

    # Collected outputs are reused unless the user forces InMAP by leaving it out of --keep.
    # Their run_key hashes the cluster's paths, so the local cache would never match them.
    collected, why_not = collected_run(options.run_dir, options.iterations)
    if collected and "inmap" not in options.keep:
        why_not = "--keep leaves InMAP out"
    if collected and why_not is None:
        print(f"inmap: reusing the outputs collected from {collected}")
        return
    if collected:
        print(
            f"inmap: not reusing the outputs collected from {collected}: {why_not}. Running "
            "InMAP here and moving its record to inmap_cluster_earlier in run_record.json."
        )
    retire_record(options.run_dir)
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


def cluster_folder(region: Region, options: RunOptions) -> Path:
    """Write the InMAP jobs as a folder to copy to a Slurm cluster and submit there."""
    from aphiam.inmap.cluster import load_cluster_settings, write_folder
    from aphiam.inmap.installation import load_settings

    inmap_name = str(region.settings.get("inmap", "global_inmap"))
    cluster = load_cluster_settings(options.cluster_config)
    folder = write_folder(
        options.run_dir / "emissions",
        options.run_dir,
        region=region.name,
        inmap_settings=load_settings(inmap_name),
        cluster=cluster,
        num_iterations=options.iterations,
    )
    _record_options(
        options.run_dir,
        inmap=inmap_name,
        keep=list(options.keep),
        inmap_cluster_folder=str(folder.relative_to(options.run_dir)),
    )
    jobs = len(json.loads((folder / "cluster_manifest.json").read_text("utf-8"))["jobs"])
    print(
        f"wrote {jobs} InMAP jobs for {cluster.get('label', cluster['name'])} to {folder}\n"
        "Next: `make della` copies it to the cluster and submits it "
        f"(docs/how-to/run_on_a_cluster.md). {folder / 'README.md'} gives the same steps by "
        "hand."
    )
    return folder


# aphiam-M4 (health-uses-bias-corrected-pm25), aphiam-M5 (where-the-correction-runs)
def correction_settings(region: Region):
    """The region config's ``correction`` block, checked, or None when it has none."""
    from aphiam.correction.settings import CorrectionError, parse

    block = region.settings.get("correction")
    if block is None:
        return None
    try:
        return parse(block, where=f"{region.path}: correction")
    except CorrectionError as error:
        raise ProviderError(str(error)) from error


def correction_terms(region: Region, options: RunOptions):
    """The correction terms the health step applies, or None without a ``correction`` block.

    Refuses terms that are missing, made with another ``correction`` block, made from a
    base run or target files that have changed since, or made from a monitor target
    (``correction.step.check_current``).
    """
    from aphiam.correction.settings import CorrectionError
    from aphiam.correction.step import check_current
    from aphiam.correction.terms import read_terms

    settings = correction_settings(region)
    if settings is None:
        return None
    try:
        terms = read_terms(options.run_dir / "correction")
        check_current(terms, settings, options.run_dir)
    except CorrectionError as error:
        raise ProviderError(str(error)) from error
    return terms


def _inmap_run(run_dir: Path, scenario: str, year: int) -> tuple[Path, dict[str, Any]]:
    """One of the run's InMAP simulations, which must be complete, and its record.

    The record's path is relative to the run folder, so it still holds when the folder is
    copied from a cluster to a laptop.
    """
    from aphiam.correction.step import shapefile_sha256

    output = run_dir / "inmap" / "outputs" / scenario / str(year) / "concentrations.shp"
    state_path = output.parent / "run_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if state.get("status") != "complete" or not output.is_file():
        raise ProviderError(
            f"no complete InMAP simulation of {scenario} {year} in {run_dir / 'inmap'}: run "
            "the InMAP step for it first"
        )
    jobs = run_dir / "inmap" / "run_jobs.json"
    iterations = (
        int(json.loads(jobs.read_text(encoding="utf-8")).get("num_iterations", 0))
        if jobs.is_file()
        else None
    )
    return output, {
        "kind": "run",
        "scenario": scenario,
        "year": int(year),
        "path": output.relative_to(run_dir).as_posix(),
        "sha256": shapefile_sha256(output),
        "iterations": iterations,
        "converged": None if iterations is None else iterations == 0,
        "run_state": state,
    }


def correct(region: Region, options: RunOptions) -> None:
    from aphiam.compare.monitors import file_sha256, observation_table, read_observations
    from aphiam.correction import settings as correction
    from aphiam.correction.step import build_correction, read_base, shapefile_sha256
    from aphiam.health.baseline import load_baseline
    from aphiam.inmap.outputs import read_output

    settings = correction_settings(region)
    if settings is None:
        print(
            f"correct: {region.label} has no correction block, so it is skipped. The health step will "
            "use raw InMAP PM2.5 and say so (aphiam-M4)."
        )
        return
    if settings.status == "provisional":
        print(
            "warning: the correction settings are provisional (aphiam-M5 is open), so results "
            "built on them are provisional too"
        )
    try:
        scenario, year = settings.evaluation_run()
        evaluated_path, evaluated_record = _inmap_run(options.run_dir, scenario, year)
        evaluated = read_output(evaluated_path)
        if settings.base.kind == "run":
            base_scenario, base_year = str(settings.base.scenario), int(settings.base.year or 0)
            if (base_scenario, base_year) == (scenario, year):
                base, base_record = evaluated, evaluated_record
            else:
                base_file, base_record = _inmap_run(options.run_dir, base_scenario, base_year)
                base = read_output(base_file)
        else:
            base_file = correction.base_path(settings.base)
            base = read_base(base_file, settings.base.column)
            base_record = {
                "kind": "shapefile",
                "path": str(base_file),
                "sha256": shapefile_sha256(base_file),
            }
        files = None
        if settings.target.kind != "monitors":
            years = sorted(
                {
                    *settings.target.years,
                    *(y for alt in settings.evaluation.alternative_years for y in alt),
                }
            )
            files = correction.target_files(settings.target, tuple(years))
        units = load_baseline(fixed_data(region, "health", options)).units
        bounds = tuple(float(value) for value in units.to_crs("EPSG:4326").total_bounds)
        annual, observations = None, None
        if "air_quality" in region.providers:
            compare_year = int(region.settings.get("compare", {}).get("year", year))
            folder = fixed_data(region, "air_quality", options, evaluation_year=str(compare_year))
            annual, source = read_observations(folder)
            observations = {
                "producer": source.get("producer"),
                "table_sha256": file_sha256(observation_table(folder, source)),
            }
        manifest_path = build_correction(
            settings,
            run_grid=evaluated,
            base=base,
            base_record=base_record,
            domain_bounds=bounds,
            output_dir=options.run_dir / "correction",
            target_files=files,
            annual=annual,
            observations=observations,
            compare=compare_settings(region),
            evaluated=evaluated,
            evaluated_record=evaluated_record,
        )
    except correction.CorrectionError as error:
        raise ProviderError(str(error)) from error
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tally = manifest["counts"]
    path = options.run_dir / RECORD_FILENAME
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    existing["correction"] = {
        key: manifest[key]
        for key in ("status", "form", "missing", "grid_mismatch", "config_sha256", "counts")
    } | {
        "base": {k: v for k, v in manifest["base"].items() if k != "run_state"},
        "target": manifest["target"],
        "manifest_sha256": file_sha256(manifest_path),
    }
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"correction ({settings.form}, target {settings.target.kind}): {tally['corrected']} of "
        f"{manifest['domain']['cells']} cells in the domain corrected, {tally['no_target']} "
        f"without a target value and {tally['no_base']} without a base value left raw, "
        f"{tally['nearest']} from the nearest cell, {tally['base_clamped_to_zero']} base cells "
        "set to zero"
    )
    if settings.target.kind == "monitors":
        print(
            "note: a monitor target makes the monitor residual surface, which never feeds the "
            "health step (aphiam-M3), so these terms are a diagnostic and health will refuse them"
        )
    if manifest["base"].get("converged") is False:
        print(
            f"warning: the base run stopped after {manifest['base']['iterations']} iterations, "
            "so its correction terms are a diagnostic, not a result"
        )
    print(f"correction outputs in {manifest_path.parent}")


def health(region: Region, options: RunOptions) -> None:
    from aphiam.health.assess import UNCORRECTED_WARNING, run_health, unmatched_warning
    from aphiam.health.baseline import load_baseline
    from aphiam.health.population import BASELINE_WARNING, DEFAULT_SOURCE

    reference = reference_scenario(region, options)
    require_reference(options.run_dir, reference)
    population = options.population or region.settings.get("health", {}).get(
        "population", DEFAULT_SOURCE
    )
    if population == "baseline":
        print(f"warning: {BASELINE_WARNING}")
    terms = correction_terms(region, options)
    if terms is None:
        print(f"warning: {UNCORRECTED_WARNING}")
    baseline = load_baseline(fixed_data(region, "health", options))
    manifest = run_health(
        options.run_dir / "inmap" / "run_jobs.json",
        options.run_dir / "activity",
        baseline,
        options.run_dir / "health",
        reference=reference,
        population_source=population,
        correction=terms,
    )
    _record_options(options.run_dir, reference_scenario=reference, population=population)
    written = json.loads(manifest.read_text(encoding="utf-8"))
    if not written.get("inmap_converged", True):
        print(f"warning: {written['inmap_note']}")
    if written.get("years_without_reference"):
        print(f"warning: {unmatched_warning(written['years_without_reference'], reference)}")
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


@contextlib.contextmanager
def run_folder_lock(run_dir: Path) -> Iterator[None]:
    """Keep a second command from writing the run folder at the same time (aphiam-R9,
    run-folder-lock).

    The system releases the lock when its holder ends, even when it is killed. Without fcntl
    (Windows), or on a file system that cannot lock (some network drives), the folder is not
    locked.
    """
    if fcntl is None:  # pragma: no cover - Windows
        yield
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / LOCK_NAME).open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ProviderError(
                f"another aphiam command is writing {run_dir}; wait for it or cancel it"
            ) from None
        except OSError as error:
            if error.errno not in CANNOT_LOCK:
                raise
        yield


def run_steps(region: Region, steps: tuple[str, ...], options: RunOptions) -> None:
    with run_folder_lock(options.run_dir):
        _run_steps(region, steps, options)


def _run_steps(region: Region, steps: tuple[str, ...], options: RunOptions) -> None:
    functions = {
        "activity": activity,
        "emissions": emissions,
        "inmap": inmap,
        "correct": correct,
        "health": health,
        "compare": compare,
        "report": report,
    }
    for position, step in enumerate(steps):
        functions[step](region, options)
        if step == "emissions" and len(steps) > 1:
            require_reference(options.run_dir, reference_scenario(region, options))
        if step == "inmap" and options.cluster == "folder":
            # The later steps read InMAP's outputs, which the cluster has not made yet. Nothing
            # is removed either, since health still needs the activity.
            later = steps[position + 1 :]
            if later:
                print(
                    f"stopped before {', '.join(later)}: InMAP runs on the cluster. After "
                    f"`make della-fetch`, run {commands_for(later)}."
                )
            return
    removed = discard_unkept(options.run_dir, steps, options.keep)
    if removed:
        print(
            f"removed {', '.join(removed)} outputs, as --keep did not name them "
            f"(kept: {', '.join(options.keep) or 'none'})"
        )
