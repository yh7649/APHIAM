"""What the app's screens show, read from the engine, and the app's own small settings.

Nothing here runs the model or changes a run folder. Each function reads what the engine
already keeps (region configs, pins, the InMAP installation, the scenarios folder, a run
folder's manifests and tables, the command history, the in-development list) and shapes it
for one screen. The app's own settings (the chosen region, run and scenarios folders, whether
the data-use notice was accepted) live in ``.cache/app/settings.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from typing import Any

import yaml

from aphiam import __version__
from aphiam.app import demo
from aphiam.config.paths import (
    APP_CACHE_DIR,
    INMAP_CONFIG_DIR,
    PROJECT_ROOT,
    REGIONS_CONFIG_DIR,
    SCENARIO_RUNS_DIR,
    SCENARIOS_DIR,
)
from aphiam.health import crf as crf_module
from aphiam.health.population import BASELINE_WARNING, DEFAULT_SOURCE, SOURCES
from aphiam.inmap import installation
from aphiam.run import credentials, development, history, providers
from aphiam.run.steps import DEFAULT_KEEP, INTERMEDIATE, MAX_ITERATIONS, STEPS, estimate

SETTINGS_FILENAME = "settings.json"
NOTICE = [
    "The data the region's packages download are not APHIAM's to give away: do not "
    "redistribute them, or datasets derived from them (the health baseline and monitor "
    "tables in a run folder), beyond what each source's terms allow.",
    "APHIAM collects nothing about you and sends nothing anywhere, except the downloads "
    "your own run asks for (InMAP's release and data, and each data package's sources). "
    "Checking GitHub for a newer InMAP happens only when you press that button.",
    "Credentials in .env stay on this machine and go only to the data package that needs "
    "them. The app never shows a stored key back.",
]
SYNTHETIC_BANNER = (
    "Synthetic example: a made-up region and run to try the app. Nothing here is a result."
)


# --------------------------------------------------------------------------- settings


@dataclass
class Settings:
    notice_accepted_at: str | None = None
    region: str | None = None
    run_dirs: dict[str, str] | None = None
    scenarios_dirs: dict[str, str] | None = None
    selections: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "notice_accepted_at": self.notice_accepted_at,
            "region": self.region,
            "run_dirs": self.run_dirs or {},
            "scenarios_dirs": self.scenarios_dirs or {},
            "selections": self.selections or {},
        }


def settings_path(directory: Path = APP_CACHE_DIR) -> Path:
    return directory / SETTINGS_FILENAME


def load_settings(directory: Path = APP_CACHE_DIR) -> Settings:
    path = settings_path(directory)
    if not path.is_file():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    return Settings(
        notice_accepted_at=raw.get("notice_accepted_at"),
        region=raw.get("region"),
        run_dirs=dict(raw.get("run_dirs") or {}),
        scenarios_dirs=dict(raw.get("scenarios_dirs") or {}),
        selections=dict(raw.get("selections") or {}),
    )


def save_settings(settings: Settings, directory: Path = APP_CACHE_DIR) -> Path:
    path = settings_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- regions


@dataclass(frozen=True)
class RegionInfo:
    name: str
    label: str
    path: Path
    synthetic: bool
    default_scenarios_dir: Path
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "path": _portable(self.path),
            "synthetic": self.synthetic,
            "error": self.error,
        }


def _portable(path: Path | str) -> str:
    path = Path(path)
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def list_regions(config_dir: Path = REGIONS_CONFIG_DIR) -> list[RegionInfo]:
    found = []
    for path in sorted(config_dir.glob("*.yaml")):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            error = None
            providers.load_region(path)
        except (providers.ProviderError, yaml.YAMLError, OSError) as problem:
            raw, error = {}, str(problem)
        found.append(
            RegionInfo(
                name=str(raw.get("region") or path.stem),
                label=str(raw.get("name") or raw.get("region") or path.stem),
                path=path,
                synthetic=bool(raw.get("synthetic")),
                default_scenarios_dir=SCENARIOS_DIR,
                error=error,
            )
        )
    if demo.exists():
        example = demo.example()
        found.append(
            RegionInfo(
                name=demo.REGION,
                label=demo.LABEL,
                path=example.config,
                synthetic=True,
                default_scenarios_dir=example.scenarios_dir,
            )
        )
    return found


def find_region(name: str | None, regions: list[RegionInfo]) -> RegionInfo | None:
    if not regions:
        return None
    if name:
        for region in regions:
            if region.name == name or str(region.path) == name:
                return region
    return next((r for r in regions if not r.synthetic and r.error is None), regions[0])


def region_argument(info: RegionInfo) -> str:
    """What ``--region`` takes for this region: its name, or its path for the synthetic one.

    The path is relative to the project root, where the app runs every command.
    """
    return info.name if info.path.parent == REGIONS_CONFIG_DIR else _portable(info.path)


# --------------------------------------------------------------------------- setup


def _inmap_settings(name: str) -> dict[str, Any]:
    path = INMAP_CONFIG_DIR / f"{name}.yaml"
    if not path.is_file():
        return {"name": name, "error": f"no configs/inmap/{name}.yaml"}
    try:
        settings = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        return {"name": name, "error": str(error)}
    settings["name"] = name
    settings["in_development"] = bool(settings.get("build_from"))
    settings["notice"] = installation.install_notice(settings) if "version" in settings else ""
    return settings


def inmap_status(region: providers.Region) -> dict[str, Any]:
    name = str(region.settings.get("inmap", "global_inmap"))
    settings = _inmap_settings(name)
    manifest = installation.installed_manifest()
    installed = bool(manifest and manifest.get("files_present"))
    configs = sorted(p.stem for p in INMAP_CONFIG_DIR.glob("*.yaml"))
    latest = None
    record = installation.INMAP_CACHE_DIR / installation.LATEST_RELEASE_FILENAME
    if record.is_file():
        try:
            latest = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            latest = None
    newer = None
    if latest and settings.get("version") and (latest.get("latest") or {}).get("tag"):
        tag = latest["latest"]["tag"]
        newer = installation._version_tuple(tag) > installation._version_tuple(
            str(settings["version"])
        )
    return {
        "name": name,
        "label": settings.get("label", name),
        "version": settings.get("version"),
        "model_data_version": settings.get("model_data_version"),
        "release_url": settings.get("release_url"),
        "disk_gb": settings.get("disk_gb"),
        "download_minutes": settings.get("download_minutes"),
        "notice": settings.get("notice", ""),
        "installed": installed,
        "installed_version": (manifest or {}).get("requested_version"),
        "executable": (manifest or {}).get("executable"),
        "configs": configs,
        "latest_check": latest,
        "newer_available": newer,
        "error": settings.get("error"),
    }


def chain(region: providers.Region, info: RegionInfo) -> list[dict[str, Any]]:
    """The run as a chain of pieces, each filled by a package or method, with alternatives."""
    statuses = {row["role"]: row for row in providers.status(region)}
    inmap = inmap_status(region)
    features = {f["name"]: f for f in development.listed()}

    def package_piece(role: str, title: str, what: str) -> dict[str, Any]:
        if role not in region.providers:
            return {
                "step": role,
                "title": title,
                "kind": "data package",
                "current": "none (optional)",
                "detail": what,
                "status": "optional",
                "alternatives": [],
            }
        provider = region.provider(role)
        row = statuses[role]
        state = "ok" if row["matches_pin"] else ("missing" if not row["installed"] else "unpinned")
        alternatives = []
        if role == "emissions":
            mass = str(region.settings.get("emissions", {}).get("mass", "package"))
            alternatives = [
                {
                    "name": "Emission masses: this package's",
                    "available": True,
                    "selected": mass == "package",
                },
                {
                    "name": "Emission masses: GCAM's own, spatially allocated by this package",
                    "available": bool(provider.gcam_mass_args),
                    "selected": mass == "gcam",
                },
            ]
        return {
            "step": role,
            "title": title,
            "kind": "data package (this region)",
            "current": provider.package,
            "version": row.get("version"),
            "commit": provider.commit[:12],
            "schema": provider.schema,
            "detail": what,
            "status": state,
            "alternatives": alternatives,
        }

    power = str(region.settings.get("activity", {}).get("power_sector", "gcam"))
    crfs = _crf_catalog()
    return [
        {
            "step": "activity",
            "title": "GCAM output",
            "kind": "method (any region)",
            "current": f"APHIAM {__version__} reads GCAM XML or BaseX output",
            "detail": f"GCAM region {region.settings.get('gcam', {}).get('region', '?')}, "
            f"years {region.settings.get('gcam', {}).get('years', [])}",
            "status": "ok",
            "alternatives": [
                {"name": "Power sector: GCAM", "available": True, "selected": power == "gcam"},
                {
                    "name": "Power sector: MACRO",
                    "available": False,
                    "selected": power == "macro",
                    "why": features["macro"]["description"],
                },
            ],
        },
        package_piece("emissions", "Emissions", "activity → InMAP-ready emissions"),
        {
            "step": "inmap",
            "title": "InMAP",
            "kind": "method (any region)",
            "current": f"{inmap['label']} {inmap.get('version') or ''}".strip(),
            "version": f"model data {inmap.get('model_data_version') or '?'}",
            "detail": "installed" if inmap["installed"] else "not installed",
            "status": "ok" if inmap["installed"] else "missing",
            "alternatives": [
                {
                    "name": f"{inmap['label']} (latest public release pinned here)",
                    "available": True,
                    "selected": True,
                },
                {
                    "name": "Use a fork (link)",
                    "available": False,
                    "selected": False,
                    "why": features["inmap_fork"]["description"],
                },
                {
                    "name": "Other InMAP data files",
                    "available": False,
                    "selected": False,
                    "why": features["inmap_data"]["description"],
                },
            ],
        },
        {
            **package_piece(
                "health", "Health", "admin units, population split and baseline mortality rates"
            ),
            "title": "Health",
            "method": (
                "APHIAM's health impact functions (BenMAP-CE form) on the region's health baseline"
            ),
            "alternatives": [
                {"name": f"CRF: {label}", "available": True, "selected": True} for label in crfs
            ]
            + [
                {
                    "name": "Other health methods on the same PM2.5 change",
                    "available": False,
                    "selected": False,
                    "why": "later",
                }
            ],
        },
        package_piece("air_quality", "Air quality", "monitor means to compare InMAP with"),
        {
            "step": "report",
            "title": "Report",
            "kind": "method (any region)",
            "current": f"APHIAM {__version__}: tables, figures, maps, methods paragraph",
            "detail": "",
            "status": "ok",
            "alternatives": [],
        },
    ]


def _crf_catalog() -> list[str]:
    try:
        import pandas as pd

        table = pd.read_csv(crf_module.DEFAULT_CRF_PARAMETERS_PATH)
        if "status" in table:
            table = table.loc[table["status"].fillna("active").eq("active")]
        primary = table.loc[table["crf_id"].eq(crf_module.DEFAULT_CRF_ID), "label"].tolist()
        others = table.loc[~table["crf_id"].eq(crf_module.DEFAULT_CRF_ID), "label"].tolist()
        return [f"{label} (primary)" for label in primary] + others + ["the region's own"]
    except Exception:  # noqa: BLE001 - the catalog is decoration
        return ["Krewski 2009 (primary)", "GEMM 2018", "the region's own"]


def setup(region: providers.Region, info: RegionInfo) -> dict[str, Any]:
    return {
        "region": info.to_dict(),
        "packages": providers.status(region),
        "inmap": inmap_status(region),
        "keys": credentials.status(region),
        "chain": chain(region, info),
        "features": development.listed("setup"),
        "region_argument": region_argument(info),
    }


# --------------------------------------------------------------------------- scenarios


def _entry_name(scenarios_dir: Path, path: Path) -> str:
    """The name, in the scenarios folder, of the entry a scenario comes from."""
    while path.parent != scenarios_dir and path.parent != path:
        path = path.parent
    return path.name


UPLOADS_DIR = APP_CACHE_DIR.parent / "uploads"
BATCH = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def upload_target(batch: str, relative: str, root: Path | None = None) -> Path:
    """Where a file dropped into the app is staged before ``aphiam scenarios add --move``.
    It refuses anything that would land outside its batch folder."""
    if not BATCH.match(batch):
        raise ValueError("bad upload batch")
    parts = PurePosixPath(relative).parts
    if not parts or relative.startswith("/") or any(p in {"", ".", ".."} for p in parts):
        raise ValueError(f"bad upload path {relative!r}")
    folder = ((root or UPLOADS_DIR) / batch).resolve()
    target = folder.joinpath(*parts).resolve()
    if folder not in target.parents:
        raise ValueError(f"bad upload path {relative!r}")
    return target


def choose_path(kind: str, prompt: str) -> dict[str, Any]:
    """Open the system's own file or folder chooser on this machine and return the path.

    The app's page can't learn where a file lives on disk. The server, running on the same
    machine, can open the native chooser and read the answer.
    """
    folder = kind == "folder"
    try:
        if sys.platform == "darwin":
            script = f"POSIX path of (choose {'folder' if folder else 'file'} with prompt {json.dumps(prompt)})"
            done = subprocess.run(
                ["osascript", "-e", "activate", "-e", script],
                capture_output=True,
                text=True,
                timeout=900,
            )
            if done.returncode != 0:
                if "-128" in done.stderr:
                    return {"cancelled": True}
                return {"unavailable": done.stderr.strip() or "the chooser did not open"}
            return {"path": done.stdout.strip().rstrip("/") or "/"}
        code = (
            "import tkinter as tk\nfrom tkinter import filedialog\n"
            "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)\n"
            f"print(filedialog.{'askdirectory' if folder else 'askopenfilename'}(title={prompt!r}) or '')"
        )
        done = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, timeout=900
        )
    except (OSError, subprocess.TimeoutExpired) as problem:
        return {"unavailable": str(problem)}
    if done.returncode != 0:
        return {"unavailable": "no file chooser on this machine, so paste the path instead"}
    path = done.stdout.strip()
    return {"path": path} if path else {"cancelled": True}


def scenarios(
    region: providers.Region, scenarios_dir: Path, selection: dict[str, Any] | None
) -> dict[str, Any]:
    from aphiam.gcam.scenarios import ScenarioError, discover, entries

    default_reference = str(region.settings.get("run", {}).get("reference_scenario", "ref"))
    found, error = [], None
    try:
        for source in discover(scenarios_dir):
            found.append(
                {
                    "label": source.label,
                    "kind": source.kind,
                    "entry": _entry_name(scenarios_dir, source.path),
                    "path": _portable(source.path),
                    "scenario_name": source.scenario_name,
                    "scenario_date": source.scenario_date,
                    "note": source.note,
                }
            )
    except ScenarioError as problem:
        error = str(problem)
    labels = [s["label"] for s in found]
    selection = selection or {}
    selected = [label for label in selection.get("selected", labels) if label in labels]
    reference = selection.get("reference") or default_reference
    if reference not in labels and labels:
        reference = default_reference if default_reference in labels else labels[0]
    return {
        "scenarios_dir": _portable(scenarios_dir),
        "entries": entries(scenarios_dir),
        "scenarios": found,
        "error": error,
        "selected": selected or labels,
        "reference": reference,
        "default_reference": default_reference,
        "reference_in_folder": reference in labels,
        "years": region.settings.get("gcam", {}).get("years", []),
    }


# --------------------------------------------------------------------------- run


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_outputs(run_dir: Path) -> dict[str, Any]:
    """Which step outputs exist in the run folder, for the Run and Results screens."""
    summary = _read_json(run_dir / "inmap" / "run_summary.json") or {}
    jobs = _read_json(run_dir / "inmap" / "run_jobs.json") or {}
    record = _read_json(run_dir / "run_record.json") or {}
    steps = {
        "activity": (run_dir / "activity" / "manifest.json").is_file(),
        "emissions": (run_dir / "emissions" / "manifest.json").is_file(),
        "inmap": bool(summary.get("all_complete")),
        "correct": (run_dir / "correction" / "manifest.json").is_file(),
        "health": (run_dir / "health" / "manifest.json").is_file(),
        "compare": (run_dir / "compare" / "manifest.json").is_file(),
        "report": (run_dir / "figures" / "avoided_deaths.png").is_file(),
    }
    return {
        "run_dir": _portable(run_dir),
        "exists": run_dir.is_dir(),
        "steps": steps,
        "inmap_jobs": {
            "count": jobs.get("job_count"),
            "completed": summary.get("completed_jobs"),
            "scenarios": jobs.get("selected_scenarios"),
            "years": jobs.get("selected_years"),
        },
        "record": record,
        "synthetic": bool(record.get("synthetic")),
    }


def run_screen(
    region: providers.Region,
    info: RegionInfo,
    *,
    run_dir: Path,
    scenarios_dir: Path,
    selection: dict[str, Any] | None,
    workers: int = 1,
) -> dict[str, Any]:
    chosen = scenarios(region, scenarios_dir, selection)
    # gcam.years is the most a scenario can run to. Each scenario runs to its own last period
    # (aphiam-R5), which only the activity step finds, so this count is an upper bound.
    years = len(chosen["years"])
    count = len(chosen["selected"]) * years
    settings = region.settings
    return {
        "region": info.to_dict(),
        "region_argument": region_argument(info),
        "run_dir": _portable(run_dir),
        "default_run_dir": _portable(SCENARIO_RUNS_DIR / region.name),
        "scenarios_dir": _portable(scenarios_dir),
        "default_scenarios_dir": _portable(info.default_scenarios_dir),
        "steps": list(STEPS),
        "outputs": run_outputs(run_dir),
        "estimate": estimate(count or 0, workers) if count else None,
        "scenario_count": len(chosen["selected"]),
        "year_count": years,
        "reference": chosen["reference"],
        "options": {
            "population": {
                "choices": list(SOURCES),
                "default": settings.get("health", {}).get("population", DEFAULT_SOURCE),
                "baseline_warning": BASELINE_WARNING,
            },
            "power_sector": {
                "choices": ["gcam", "macro"],
                "default": settings.get("activity", {}).get("power_sector", "gcam"),
                "unavailable": ["macro"],
            },
            "emissions_mass": {
                "choices": ["package", "gcam"],
                "default": settings.get("emissions", {}).get("mass", "package"),
                "gcam_available": bool(
                    "emissions" in region.providers and region.provider("emissions").gcam_mass_args
                ),
                "note": (
                    "GCAM's own non-CO2 emissions, spatially allocated by the region's package. "
                    "Needs a package release that declares gcam_mass_args in the region config."
                ),
            },
            "keep": {"choices": list(INTERMEDIATE), "default": list(DEFAULT_KEEP)},
            "iterations": 0,
            "workers": 1,
        },
        "features": development.listed("run"),
        "cluster_note": (
            "The app never drives a cluster. `aphiam run inmap --cluster folder` writes the "
            "InMAP jobs as a folder, `make della` copies it to the cluster and submits it, and "
            "`make della-fetch` brings the outputs back (docs/how-to/run_on_a_cluster.md)."
        ),
    }


def _whole_number(value: Any, label: str, maximum: int | None = None) -> int | None:
    """A count from the Run screen, refused unless it is a whole number, 0 or more."""
    if value is None:
        return None
    whole = isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if isinstance(value, bool) or not whole or value < 0:
        raise ValueError(f"{label} must be a whole number, 0 or more")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} must be {maximum} or less")
    return int(value)


def run_command(
    info: RegionInfo,
    step: str,
    *,
    run_dir: Path | None,
    scenarios_dir: Path | None,
    reference: str | None,
    population: str | None,
    power_sector: str | None,
    keep: list[str] | None,
    iterations: int | None,
    workers: int | None,
    rebuild_data: bool,
    allow_unpinned: bool,
    cluster: str | None,
    emissions_mass: str | None = None,
) -> list[str]:
    """The exact ``aphiam run`` arguments the Run screen's button sends."""
    if step not in (*STEPS, "all"):
        raise ValueError(f"unknown step {step!r}")
    argv = ["run", step, "--region", region_argument(info)]
    if scenarios_dir is not None and scenarios_dir != info.default_scenarios_dir:
        argv += ["--scenarios-dir", _portable(scenarios_dir)]
    elif info.synthetic:
        argv += ["--scenarios-dir", _portable(info.default_scenarios_dir)]
    if run_dir is not None and run_dir != SCENARIO_RUNS_DIR / info.name:
        argv += ["--run-dir", _portable(run_dir)]
    if reference:
        argv += ["--reference", reference]
    if population:
        argv += ["--population", population]
    if power_sector and power_sector != "gcam":
        argv += ["--power-sector", power_sector]
    if emissions_mass:
        # Always sent when chosen, so the screen and the run agree whatever the region default.
        argv += ["--emissions-mass", emissions_mass]
    if keep is not None and sorted(keep) != sorted(DEFAULT_KEEP):
        ordered = [step for step in INTERMEDIATE if step in keep]
        argv += ["--keep", ",".join(ordered) if ordered else "none"]
    iterations = _whole_number(iterations, "iterations", MAX_ITERATIONS)
    workers = _whole_number(workers, "workers")
    if iterations:
        argv += ["--iterations", str(iterations)]
    if workers and workers > 1:
        argv += ["--workers", str(workers)]
    if rebuild_data:
        argv.append("--rebuild-data")
    if allow_unpinned or (info.synthetic and _synthetic_unpinned(info)):
        argv.append("--allow-unpinned")
    if cluster:
        argv += ["--cluster", cluster]
    return argv


def _synthetic_unpinned(info: RegionInfo) -> bool:
    try:
        region = providers.load_region(info.path)
    except providers.ProviderError:
        return True
    return not all(row["matches_pin"] for row in providers.status(region))


# --------------------------------------------------------------------------- results


def _csv_records(path: Path, **filters: Any) -> list[dict[str, Any]]:
    import pandas as pd

    if not path.is_file():
        return []
    table = pd.read_csv(path)
    for column, value in filters.items():
        if value is None or column not in table:
            continue
        table = table.loc[table[column].astype(str).eq(str(value))]
    table = table.replace({float("nan"): None})
    return json.loads(table.to_json(orient="records"))


def results(region: providers.Region, info: RegionInfo, run_dir: Path) -> dict[str, Any]:
    from aphiam.run.methods import build_methods

    outputs = run_outputs(run_dir)
    health = _read_json(run_dir / "health" / "manifest.json") or {}
    compare_manifest = _read_json(run_dir / "compare" / "manifest.json") or {}
    record = outputs["record"]
    status = _csv_records(run_dir / "health" / "crf_status.csv")
    primary = health.get("primary_crf_id") or crf_module.DEFAULT_CRF_ID
    status.sort(key=lambda row: (row["crf_id"] != primary, row.get("source") != "aphiam"))
    labels = {}
    try:
        import pandas as pd

        table = pd.read_csv(crf_module.DEFAULT_CRF_PARAMETERS_PATH)
        labels = dict(zip(table["crf_id"], table["label"]))
    except Exception:  # noqa: BLE001
        pass
    for row in status:
        row["label"] = labels.get(row["crf_id"], row["crf_id"])
        row["primary"] = row["crf_id"] == primary
    avoided = _csv_records(run_dir / "health" / "avoided_deaths.csv", level="region")
    figures = (
        sorted(p.name for p in (run_dir / "figures").glob("*.png")) if outputs["exists"] else []
    )
    tables = (
        sorted(p.name for p in (run_dir / "tables").glob("*.csv")) if outputs["exists"] else []
    )
    methods_path = run_dir / "methods.md"
    methods = (
        methods_path.read_text(encoding="utf-8")
        if methods_path.is_file()
        else (build_methods(run_dir, region)["markdown"] if record else "")
    )
    comparison = _csv_records(run_dir / "compare" / "monitor_model_comparison.csv")
    correction = _read_json(run_dir / "correction" / "manifest.json") or {}
    return {
        "region": info.to_dict(),
        "run_dir": _portable(run_dir),
        "outputs": outputs,
        "synthetic": outputs["synthetic"] or info.synthetic,
        "health": health,
        "crfs": status,
        "primary_crf": primary,
        "levels": health.get("levels") or [],
        "scenarios": sorted({row["scenario"] for row in avoided}),
        "reference": health.get("reference_scenario"),
        "years": sorted({int(row["year"]) for row in avoided}),
        "region_avoided": avoided,
        "figures": figures,
        "tables": tables,
        "compare": {
            "manifest": compare_manifest,
            "comparison": comparison[:500],
        },
        "correction": {
            "manifest": correction,
            "evaluation": _csv_records(run_dir / "correction" / "evaluation.csv"),
        },
        "record": record,
        "methods": methods,
        "features": development.listed("results"),
    }


def results_table(run_dir: Path, name: str, **filters: Any) -> list[dict[str, Any]]:
    files = {
        "deaths": run_dir / "health" / "deaths.csv",
        "avoided": run_dir / "health" / "avoided_deaths.csv",
        "exposure": run_dir / "health" / "exposure.csv",
        "crf_status": run_dir / "health" / "crf_status.csv",
        "compare": run_dir / "compare" / "monitor_model_comparison.csv",
    }
    if name not in files:
        raise ValueError(f"no table {name!r}; one of {sorted(files)}")
    return _csv_records(files[name], **filters)


def safe_file(run_dir: Path, relative: str) -> Path:
    """A file inside the run folder, refusing anything that escapes it or is hidden (.env)."""
    if any(part.startswith(".") for part in Path(relative).parts):
        raise FileNotFoundError(relative)
    root, target = run_dir.resolve(), (run_dir / relative).resolve()
    if root not in target.parents or not target.is_file():
        raise FileNotFoundError(relative)
    # A link with a plain name may still point at a hidden file.
    if any(part.startswith(".") for part in target.relative_to(root).parts):
        raise FileNotFoundError(relative)
    return target


# --------------------------------------------------------------------------- history, settings


def history_rows(limit: int = 200) -> list[dict[str, Any]]:
    return [entry.to_dict() for entry in history.read(limit)]


def settings_screen(region: providers.Region, info: RegionInfo, run_dir: Path) -> dict[str, Any]:
    return {
        "region": info.to_dict(),
        "keys": credentials.status(region),
        "inmap": inmap_status(region),
        "run_dir": _portable(run_dir),
        "default_run_dir": _portable(SCENARIO_RUNS_DIR / region.name),
        "results_root": _portable(SCENARIO_RUNS_DIR),
        "cache_dir": _portable(PROJECT_ROOT / ".cache"),
        "history_file": _portable(history.history_file()),
        "env_file": ".env",
        "version": __version__,
    }
