"""Run the InMAP step's jobs on a Slurm cluster, from a folder APHIAM writes.

Three parts, one for each place they run (docs/how-to/run_on_a_cluster.md):

- ``write_folder`` (laptop, ``aphiam run inmap --cluster folder``) copies every job's
  emission files into one folder, with an InMAP config per job, a Slurm job-array script, a
  README with the commands, and ``cluster_manifest.json`` with the SHA-256 of every file.
- ``run_task`` (cluster, ``aphiam cluster task``, run by each array task) checks the job's
  files against the manifest and the cluster's InMAP against the pins, fills in the config's
  paths, runs InMAP and checks its output.
- ``collect`` (laptop, ``aphiam cluster collect``) checks every task's output and log once
  the folder is back, then places the outputs in the run folder as a local InMAP step
  would, with the hosts and Slurm job IDs in the run record.

The configs hold placeholders (``FOLDER_TOKEN`` and ``INSTALLATION_TOKENS``) that each task
fills in on the cluster, where the folder's path and the InMAP install are known.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from typing import Any

import yaml

from aphiam import __version__
from aphiam.config.paths import CLUSTER_CONFIG_DIR, PROJECT_ROOT
from aphiam.inmap.emission_inputs import emission_dependency_files
from aphiam.inmap.installation import file_checksum
from aphiam.inmap.jobs import (
    DEFAULT_INSTALLATION_MANIFEST,
    _job_inputs,
    _load_bundle_manifest,
    grid_inputs,
    load_installation_manifest,
)
from aphiam.inmap.outputs import read_output
from aphiam.inmap.run_config import config_text
from aphiam.inmap.runner import run_scenario
from aphiam.run.providers import RECORD_FILENAME
from aphiam.run.steps import AFTER_INMAP, run_folder_lock

FOLDER_FORMAT = "aphiam/cluster-folder/1"
MANIFEST_NAME = "cluster_manifest.json"
SCRIPT_NAME = "inmap_array.sbatch"
README_NAME = "README.md"
OUTPUT_NAME = "concentrations.shp"
CONFIG_NAME = "inmap_config.toml"
FOLDER_TOKEN = "@APHIAM_FOLDER@"
INSTALLATION_TOKENS = {
    "inmap_data": "@INMAP_DATA@",
    "variable_grid_data": "@INMAP_VARIABLE_GRID@",
    "population_file": "@INMAP_POPULATION@",
    "mortality_rate_file": "@INMAP_MORTALITY@",
}
# What a task checks the cluster's InMAP install against: the pins the folder was written with.
PINNED_INSTALLATION_FIELDS = {
    "version": "requested_version",
    "source_commit": "source_commit",
    "model_data_version": "model_data_version",
}
RESOURCE_PATTERNS = {
    "mem": re.compile(r"^\d+[KMGT]?$"),
    "time": re.compile(r"^(\d+-)?\d{1,3}:\d{2}:\d{2}$"),
}
# InMAP's log lines (inmap v1.9.6, run.go and inmaputil/inmap.go). InMAP logs an iteration
# only when its 2-second log timer fires, so the last logged iteration is usually a few short
# of the last one run. It exits with 0 only after its last iteration and its output are done.
ITERATION_LINE = re.compile(r"iteration (\d+)\s+walltime=")
ELAPSED_LINE = re.compile(r"Elapsed time: ([0-9.]+) hours")
CONVERGENCE_CHECK = "Percent change since last convergence check"


class ClusterError(RuntimeError):
    """A cluster folder that cannot be written, run or collected, and why."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _posix(path: Path) -> str:
    return path.as_posix()


def _relative(path: Path, base: Path) -> str:
    return Path(os.path.relpath(path.resolve(), start=base.resolve())).as_posix()


def load_cluster_settings(name: str) -> dict[str, Any]:
    """The cluster in ``configs/clusters/<name>.yaml``, with its resources checked."""
    path = Path(name) if name.endswith((".yaml", ".yml")) else CLUSTER_CONFIG_DIR / f"{name}.yaml"
    if not path.is_file():
        known = sorted(p.stem for p in CLUSTER_CONFIG_DIR.glob("*.yaml"))
        raise ClusterError(f"no cluster config {path}. Known: {known}")
    settings = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if settings.get("scheduler") != "slurm":
        raise ClusterError(f"{path}: scheduler must be slurm, the only one APHIAM writes for")
    resources = settings.get("resources") or {}
    cpus = resources.get("cpus_per_task")
    if isinstance(cpus, bool) or not isinstance(cpus, int) or cpus < 1:
        raise ClusterError(f"{path}: resources.cpus_per_task must be a whole number from 1")
    for key, pattern in RESOURCE_PATTERNS.items():
        if not pattern.match(str(resources.get(key, ""))):
            raise ClusterError(
                f"{path}: resources.{key} must be in Slurm's form (mem 32G, time 24:00:00), "
                f"not {resources.get(key)!r}"
            )
    for key in ("account", "partition"):
        value = resources.get(key)
        if value is not None and not (isinstance(value, str) and re.match(r"^[\w.-]+$", value)):
            raise ClusterError(f"{path}: resources.{key} must be a name or null")
    setup = settings.get("setup") or []
    if not isinstance(setup, list) or not all(isinstance(line, str) for line in setup):
        raise ClusterError(f"{path}: setup must be a list of shell lines")
    return settings | {"name": path.stem, "setup": setup}


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(PROJECT_ROOT), *args], capture_output=True, text=True, check=check
    )


def code_version() -> dict[str, Any]:
    """This APHIAM's version and, in a Git checkout, its commit, its tag (or None) and
    whether the files that change a result have uncommitted changes."""
    found: dict[str, Any] = {"aphiam_version": __version__, "commit": None, "tag": None}
    try:
        commit = _git("rev-parse", "HEAD").stdout.strip()
        tag = _git("describe", "--tags", "--exact-match", "HEAD", check=False)
        # The code, its configs and its pins. Untracked files count: a new module is a change.
        changes = _git("status", "--porcelain", "--", "src", "configs", "pyproject.toml").stdout
    except (OSError, subprocess.CalledProcessError):
        return found
    return found | {
        "commit": commit,
        "tag": tag.stdout.strip() or None if tag.returncode == 0 else None,
        "uncommitted_changes": bool(changes.strip()),
    }


# --------------------------------------------------------------------------- the folder


def _file_hashes(folder: Path) -> dict[str, str]:
    return {
        _relative(path, folder): file_checksum(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.name != MANIFEST_NAME
    }


def sbatch_script(run_id: str, job_count: int, cluster: dict[str, Any]) -> str:
    """The Slurm job-array script: one task per job, run from the folder it sits in."""
    resources = cluster["resources"]
    optional = [
        f"#SBATCH --{key}={resources[key]}"
        for key in ("account", "partition")
        if resources.get(key)
    ]
    setup = list(cluster.get("setup") or [])
    lines = [
        "#!/bin/bash",
        f"# Written by APHIAM {__version__} for run {run_id}: one InMAP simulation per array",
        "# task. Submit it from this folder with `sbatch inmap_array.sbatch` (see README.md).",
        f"#SBATCH --job-name=aphiam-inmap-{run_id}",
        f"#SBATCH --array=0-{job_count - 1}",
        "#SBATCH --nodes=1",
        "#SBATCH --ntasks=1",
        f"#SBATCH --cpus-per-task={resources['cpus_per_task']}",
        f"#SBATCH --mem={resources['mem']}",
        f"#SBATCH --time={resources['time']}",
        "#SBATCH --output=logs/%A_%a.out",
        "#SBATCH --error=logs/%A_%a.err",
        *optional,
        "set -euo pipefail",
        "# What the job writes is readable by the group, never by everyone.",
        "umask 027",
        'cd "${SLURM_SUBMIT_DIR:?submit this script with sbatch}"',
        f"if [ ! -f {MANIFEST_NAME} ]; then",
        f'  echo "Submit from the folder that holds {MANIFEST_NAME}." >&2',
        "  exit 2",
        "fi",
        'if [ -z "${APHIAM_HOME:-}" ]; then',
        '  echo "Set APHIAM_HOME to the APHIAM checkout on this cluster before sbatch." >&2',
        "  exit 2",
        "fi",
        *setup,
        "# InMAP runs as many threads as GOMAXPROCS, set to the cores Slurm gave this task.",
        'export GOMAXPROCS="${SLURM_CPUS_PER_TASK:-1}"',
        'exec "$APHIAM_HOME/.venv/bin/aphiam" cluster task "$PWD" "$SLURM_ARRAY_TASK_ID"',
    ]
    return "\n".join(lines) + "\n"


def _laptop_path(folder: Path, unknown: str = "<this folder on the laptop>") -> str:
    """The folder as the README names it: relative to the APHIAM checkout, so no path of this
    machine (and its user name) goes to the cluster."""
    root = PROJECT_ROOT.resolve()
    if folder.is_relative_to(root):
        return _relative(folder, root)
    return unknown


def _readme(folder: Path, manifest: dict[str, Any], cluster: dict[str, Any]) -> str:
    run_id = manifest["run_id"]
    local = _laptop_path(folder)
    # CLUSTER_LOGIN and CLUSTER_ROOT are the user's own (.env), so the README names them.
    root = "<CLUSTER_ROOT>"
    home = f"{root}/{cluster.get('aphiam_home', 'APHIAM')}"
    remote = f"{root}/{cluster.get('run_root', 'aphiam_runs')}/{run_id}"
    run_dir = _laptop_path(folder.parents[2], "<the run folder on the laptop>")
    later = "\n".join(
        f"aphiam run {step} --region {manifest['region']} --run-dir {run_dir}"
        for step in AFTER_INMAP
    )
    rows = "\n".join(
        f"| {job['index']} | {job['scenario']} | {job['year']} |" for job in manifest["jobs"]
    )
    resources = cluster["resources"]
    return f"""# InMAP jobs of run {run_id}

APHIAM {__version__} wrote this folder on {manifest["created_utc"][:10]} for the region
{manifest["region"]}. It holds {len(manifest["jobs"])} InMAP simulations, one Slurm array task
each, with {resources["cpus_per_task"]} cores, {resources["mem"]} and {resources["time"]} per
task ({cluster.get("label", cluster["name"])}, `configs/clusters/{cluster["name"]}.yaml`).
`{MANIFEST_NAME}` lists every file with its SHA-256. Each task checks its files against it.

Run the laptop commands from the APHIAM checkout. With `CLUSTER_LOGIN` and `CLUSTER_ROOT`
in `.env`, three commands do everything below:

```bash
make della FOLDER={local}          # copy to the cluster and submit
make della-status FOLDER={local}   # how each task stands
make della-fetch FOLDER={local}    # copy the outputs back and collect them
```

The steps below do the same by hand. Replace `<CLUSTER_LOGIN>` and `<CLUSTER_ROOT>` with
the values in `.env`.

## 1. Copy the folder to the cluster (on the laptop)

```bash
rsync -a --chmod=o-rwx {local}/ <CLUSTER_LOGIN>:{remote}/
```

## 2. Submit the job array (on the cluster)

The cluster needs an APHIAM checkout at the same release, with `make install` and `aphiam
inmap` run in it (docs/how-to/run_on_a_cluster.md).

```bash
ssh <CLUSTER_LOGIN>
umask 027
export APHIAM_HOME={home}
cd {remote}
sbatch {SCRIPT_NAME}
squeue --me
```

Each task writes `outputs/<scenario>/<year>/` and its Slurm log to `logs/<job>_<task>.out`
and `.err`. To run failed tasks again in this folder, before `collect` has accepted the run,
name them: `sbatch --array=3,7 {SCRIPT_NAME}`. A run that `collect` has accepted is not run
again here: write a new folder, with a new run ID.

## 3. Bring the results back and collect them (on the laptop)

```bash
rsync -a --exclude inputs/ <CLUSTER_LOGIN>:{remote}/ {local}/
aphiam cluster collect {local}
```

`collect` checks every task's output and log, then places the outputs in the run folder.
The steps after InMAP then run as after a local InMAP step:

```bash
{later}
```

`correct` needs the files the region's correction block names on this machine, and it is
skipped for a region without a correction block. A later `aphiam run inmap` reuses the
collected outputs while it asks for the same `--iterations` ({manifest["num_iterations"]}) and
the emissions bundle is the one this folder was written from. This folder is not needed for
that once `collect` has placed the outputs.

## Tasks

| task | scenario | year |
|---|---|---|
{rows}
"""


# aphiam-R6 (cluster-runs-from-github-pins)
def write_folder(
    bundle_dir: Path,
    run_dir: Path,
    *,
    region: str,
    inmap_settings: dict[str, Any],
    cluster: dict[str, Any],
    num_iterations: int = 0,
    run_id: str | None = None,
) -> Path:
    """Write ``<run_dir>/inmap/cluster/<run ID>/``, ready to copy to the cluster and submit.

    A folder is never written twice: each call makes a new run ID.
    """
    if num_iterations < 0:
        raise ValueError("num_iterations must be zero or positive.")
    bundle_dir, run_dir = bundle_dir.resolve(), run_dir.resolve()
    bundle = _load_bundle_manifest(bundle_dir)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = run_id or f"{re.sub(r'[^A-Za-z0-9_-]+', '_', region)}_{stamp}"
    folder = run_dir / "inmap" / "cluster" / run_id
    if folder.exists():
        raise ClusterError(f"{folder} exists already: a new run needs a new run ID")
    jobs = sorted(bundle["jobs"], key=lambda job: (str(job["scenario"]), int(job["year"])))
    folder.mkdir(parents=True)
    entries = []
    for index, job in enumerate(jobs):
        scenario, year = str(job["scenario"]), int(job["year"])
        resolved, inputs_path = _job_inputs(bundle_dir, job)
        inputs_dir = Path("inputs") / scenario / str(year)
        copied = {}
        for geometry in ("point", "grid"):
            source = Path(resolved[geometry]["path"])
            target = folder / inputs_dir / geometry
            target.mkdir(parents=True, exist_ok=True)
            for path in emission_dependency_files([source]):
                shutil.copy2(path, target / path.name)
            copied[geometry] = inputs_dir / geometry / source.name
        output = Path("outputs") / scenario / str(year) / OUTPUT_NAME
        config = Path("configs") / f"{scenario}_{year}.toml"
        text = config_text(
            scenario=scenario,
            year=year,
            inventory_path=Path(FOLDER_TOKEN) / copied["point"],
            output_path=Path(FOLDER_TOKEN) / output,
            num_iterations=num_iterations,
            supplemental_inputs=grid_inputs(
                resolved, scenario, year, Path(FOLDER_TOKEN) / copied["grid"]
            ),
            emission_units=str(resolved["point"]["units"]),
            **{key: Path(token) for key, token in INSTALLATION_TOKENS.items()},
        )
        (folder / config).parent.mkdir(parents=True, exist_ok=True)
        (folder / config).write_text(text, encoding="utf-8")
        entries.append(
            {
                "index": index,
                "scenario": scenario,
                "year": year,
                "label": f"{scenario}_{year}",
                "config": _posix(config),
                "output": _posix(output),
                "emission_files": [_posix(copied["point"]), _posix(copied["grid"])],
                "input_files": sorted(
                    _relative(path, folder)
                    for path in (folder / inputs_dir).rglob("*")
                    if path.is_file()
                ),
                "emission_inputs": _relative(inputs_path, run_dir),
                "emission_inputs_sha256": file_checksum(inputs_path),
                "num_iterations": num_iterations,
            }
        )
    # Slurm does not make the log folder, and a job whose log folder is missing fails unseen.
    (folder / "logs").mkdir()
    manifest: dict[str, Any] = {
        "format": FOLDER_FORMAT,
        "run_id": run_id,
        "created_utc": _now(),
        "region": region,
        "cluster": {key: cluster.get(key) for key in ("name", "label", "scheduler")},
        "resources": cluster["resources"],
        "code": code_version(),
        "inmap": {
            "settings": inmap_settings.get("name"),
            **{key: inmap_settings.get(key) for key in PINNED_INSTALLATION_FIELDS},
            "model_data_record": inmap_settings.get("model_data_record"),
        },
        "emissions": {
            "bundle_manifest_sha256": file_checksum(bundle_dir / "manifest.json"),
            "producer": bundle.get("producer"),
        },
        "solver_mode": "automatic_convergence" if num_iterations == 0 else "fixed_iterations",
        "num_iterations": num_iterations,
        "jobs": entries,
    }
    (folder / SCRIPT_NAME).write_text(
        sbatch_script(run_id, len(entries), cluster), encoding="utf-8"
    )
    (folder / README_NAME).write_text(_readme(folder, manifest, cluster), encoding="utf-8")
    manifest["files"] = _file_hashes(folder)
    (folder / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return folder


def read_folder_manifest(folder: Path) -> dict[str, Any]:
    path = folder / MANIFEST_NAME
    if not path.is_file():
        raise ClusterError(f"{folder} is not a cluster folder: it has no {MANIFEST_NAME}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("format") != FOLDER_FORMAT:
        raise ClusterError(f"{path} is format {manifest.get('format')!r}, not {FOLDER_FORMAT}")
    return manifest


# --------------------------------------------------------------------------- on the cluster


def fill_config(text: str, folder: Path, installation: dict[str, Any]) -> str:
    """The config with the folder's path and the cluster's InMAP files in place."""
    filled = text.replace(FOLDER_TOKEN, _posix(folder))
    for key, token in INSTALLATION_TOKENS.items():
        filled = filled.replace(token, _posix(Path(installation[key])))
    left = sorted(set(re.findall(r"@(?:APHIAM|INMAP)_[A-Z_]+@", filled)))
    if left:
        raise ClusterError(f"the config still has placeholders after filling: {left}")
    return filled


def _check_files(folder: Path, recorded: dict[str, str], names: list[str]) -> None:
    changed = [
        name
        for name in names
        if not (folder / name).is_file() or file_checksum(folder / name) != recorded.get(name)
    ]
    if changed:
        raise ClusterError(
            f"these files are missing or differ from {MANIFEST_NAME}: {changed}. "
            "Copy the folder again."
        )


# aphiam-R7 (cluster-task-checks)
def _check_installation(installation: dict[str, Any], pins: dict[str, Any]) -> None:
    differ = {
        key: (pins.get(key), installation.get(field))
        for key, field in PINNED_INSTALLATION_FIELDS.items()
        if pins.get(key) is not None and installation.get(field) != pins.get(key)
    }
    if differ:
        raise ClusterError(
            "the InMAP installed on this cluster is not the one the folder was written for "
            f"(pinned, installed): {differ}. Check out the same APHIAM release and run "
            "`aphiam inmap` there."
        )


def read_model_log(path: Path) -> dict[str, Any]:
    """How far InMAP got, from its log: the last iteration it logged, hours and convergence
    checks. For information only (see ITERATION_LINE): the return code says it finished."""
    if not path.is_file():
        return {"last_logged_iteration": None, "elapsed_hours": None, "convergence_checks": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    iterations = ITERATION_LINE.findall(text)
    elapsed = ELAPSED_LINE.findall(text)
    return {
        "last_logged_iteration": int(iterations[-1]) if iterations else None,
        "elapsed_hours": float(elapsed[-1]) if elapsed else None,
        "convergence_checks": text.count(CONVERGENCE_CHECK),
    }


def _output_files(output: Path) -> list[Path]:
    return sorted(path for path in output.parent.glob(f"{output.stem}.*") if path.suffix != ".log")


def _update_state(path: Path, **values: Any) -> dict[str, Any]:
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    state.update(values)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return state


def run_task(
    folder: Path,
    index: int,
    *,
    installation_path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run one array task: job ``index`` of the folder, with the cluster's InMAP."""
    environ = dict(os.environ if environ is None else environ)
    folder = folder.resolve()
    manifest = read_folder_manifest(folder)
    jobs = manifest["jobs"]
    if not 0 <= index < len(jobs):
        raise ClusterError(f"task {index} is not in the folder's {len(jobs)} jobs")
    job = jobs[index]
    _check_files(folder, manifest["files"], [job["config"], *job["input_files"]])
    installation = load_installation_manifest(
        (installation_path or DEFAULT_INSTALLATION_MANIFEST).resolve()
    )
    _check_installation(installation, manifest["inmap"])
    output = folder / job["output"]
    output.parent.mkdir(parents=True, exist_ok=True)
    config = output.parent / CONFIG_NAME
    config.write_text(
        fill_config((folder / job["config"]).read_text(encoding="utf-8"), folder, installation),
        encoding="utf-8",
    )
    cpus = environ.get("SLURM_CPUS_PER_TASK")
    threads = int(cpus) if cpus and cpus.isdigit() else None
    record = {
        "run_id": manifest["run_id"],
        "task": index,
        "host": socket.gethostname(),
        "slurm_job_id": environ.get("SLURM_JOB_ID"),
        "slurm_array_job_id": environ.get("SLURM_ARRAY_JOB_ID"),
        "slurm_array_task_id": environ.get("SLURM_ARRAY_TASK_ID"),
        "cpus_per_task": threads,
        "code": code_version(),
        "installation": {
            key: installation.get(key)
            for key in (
                "executable_asset",
                "executable_sha256",
                "requested_version",
                "source_commit",
                "model_data_version",
            )
        }
        | {"variable_grid_data": Path(installation["variable_grid_data"]).name},
        "started_utc": _now(),
    }
    state_path = output.parent / "run_state.json"
    task = {
        "scenario": job["scenario"],
        "year": job["year"],
        "config": config,
        "output": output,
        "shapefile": folder / job["emission_files"][0],
        "emission_files": [folder / path for path in job["emission_files"]],
        "num_iterations": job["num_iterations"],
    }
    # An array task always runs InMAP. What an earlier task left is removed first, so the
    # record and the output hashes describe this run only.
    for path in [*_output_files(output), output.with_suffix(".model.log"), state_path]:
        path.unlink(missing_ok=True)
    try:
        run_scenario(Path(installation["executable"]), task, force=True, max_threads=threads)
    except BaseException:
        _update_state(state_path, cluster=record | {"finished_utc": _now()})
        raise
    cells = len(read_output(output))
    record |= {
        "finished_utc": _now(),
        "output_sha256": {
            _relative(path, folder): file_checksum(path) for path in _output_files(output)
        },
        **read_model_log(output.with_suffix(".model.log")),
    }
    return _update_state(state_path, validated_output_cells=cells, cluster=record)


# --------------------------------------------------------------------------- back home


def _check_task(folder: Path, job: dict[str, Any]) -> dict[str, Any]:
    output = folder / job["output"]
    state_path = output.parent / "run_state.json"
    if not state_path.is_file():
        raise ClusterError("no run_state.json: not run yet, still running, or stopped early")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state.get("status") != "complete":
        raise ClusterError(
            f"InMAP {state.get('status', 'did not finish')} (return code "
            f"{state.get('returncode')}). See {_relative(output.parent, folder)}/stderr.log"
        )
    task = state.get("cluster") or {}
    recorded = task.get("output_sha256")
    if not recorded:
        raise ClusterError("the task stopped before it checked its output")
    changed = [
        name
        for name, digest in sorted(recorded.items())
        if not (folder / name).is_file() or file_checksum(folder / name) != digest
    ]
    if changed:
        raise ClusterError(f"output files missing or changed since the task wrote them: {changed}")
    try:
        cells = len(read_output(output))
    except Exception as error:  # noqa: BLE001 - any unreadable output is reported the same way
        raise ClusterError(f"the output does not read as InMAP output: {error}") from error
    logs = [output.parent / "stdout.log", output.parent / "stderr.log"]
    logs.append(output.with_suffix(".model.log"))
    missing = [_relative(path, folder) for path in logs if not path.is_file()]
    if missing:
        raise ClusterError(f"logs missing: {missing}")
    return state | {"validated_output_cells": cells}


def _bundle_digests(manifest: dict[str, Any]) -> dict[str, str]:
    """The SHA-256 of each emissions bundle file the folder was written from, by its path in
    the run folder."""
    digests = {"emissions/manifest.json": manifest["emissions"]["bundle_manifest_sha256"]}
    digests |= {job["emission_inputs"]: job["emission_inputs_sha256"] for job in manifest["jobs"]}
    return digests


def _changed_files(digests: dict[str, str], run_dir: Path) -> list[str]:
    return [
        name
        for name, digest in digests.items()
        if not (run_dir / name).is_file() or file_checksum(run_dir / name) != digest
    ]


def _check_bundle(manifest: dict[str, Any], run_dir: Path) -> None:
    """Refuse when the run's emissions bundle is not the one the folder was written from.

    The health step reads the bundle's emission_inputs files next to InMAP's outputs, so
    outputs of an earlier bundle would be read against the wrong emissions.
    """
    changed = _changed_files(_bundle_digests(manifest), run_dir)
    if changed:
        raise ClusterError(
            f"the emissions bundle in {run_dir} is not the one {manifest['run_id']} was written "
            f"from ({changed} changed, perhaps by `aphiam run emissions`). Its outputs belong "
            "to the old bundle, so nothing was placed. Write a new folder with `aphiam run "
            "inmap --cluster folder` and run that."
        )


def default_run_dir(folder: Path) -> Path:
    """The run folder a cluster folder was written in (``<run>/inmap/cluster/<run ID>``)."""
    if folder.parent.name == "cluster" and folder.parent.parent.name == "inmap":
        return folder.parents[2]
    raise ClusterError(
        f"{folder} is not in a run's inmap/cluster/ folder: name the run with --run-dir"
    )


# aphiam-R6 (cluster-runs-from-github-pins)
def collect(folder: Path, run_dir: Path | None = None) -> dict[str, Any]:
    """Check every task's output, then place them in the run folder as a local run would.

    Nothing is placed unless every task checks out. The message names the tasks to run again.
    """
    folder = folder.resolve()
    manifest = read_folder_manifest(folder)
    run_dir = (run_dir or default_run_dir(folder)).resolve()
    if not run_dir.is_dir():
        raise ClusterError(f"{run_dir} is not a run folder, so nothing was placed")
    with run_folder_lock(run_dir):
        return _collect(folder, manifest, run_dir)


def _collect(folder: Path, manifest: dict[str, Any], run_dir: Path) -> dict[str, Any]:
    _check_bundle(manifest, run_dir)
    states, problems = [], []
    for job in manifest["jobs"]:
        try:
            states.append(_check_task(folder, job))
        except ClusterError as error:
            problems.append((job, str(error)))
    if problems:
        lines = [f"  task {job['index']} ({job['label']}): {why}" for job, why in problems]
        tasks = ",".join(str(job["index"]) for job, _ in problems)
        raise ClusterError(
            f"{len(problems)} of {len(manifest['jobs'])} tasks of {manifest['run_id']} cannot "
            "be collected, so nothing was placed:\n"
            + "\n".join(lines)
            + f"\nRun them again with `make della FOLDER={folder} TASKS={tasks}` (or "
            f"`sbatch --array={tasks} {SCRIPT_NAME}` on the cluster), then fetch and collect "
            "again."
        )
    inmap_dir = run_dir / "inmap"
    placed, replaced = [], []
    for job, state in zip(manifest["jobs"], states):
        source = folder / job["output"]
        target_dir = inmap_dir / "outputs" / job["scenario"] / str(job["year"])
        if (target_dir / "run_state.json").is_file():
            replaced.append(job["label"])
        target_dir.mkdir(parents=True, exist_ok=True)
        names = [path.name for path in _output_files(source)]
        names += [source.with_suffix(".model.log").name, "stdout.log", "stderr.log", CONFIG_NAME]
        for name in names:
            shutil.copy2(source.parent / name, target_dir / name)
        output = target_dir / OUTPUT_NAME
        state = state | {
            "output": str(output),
            "config": str(target_dir / CONFIG_NAME),
            "stdout_log": str(target_dir / "stdout.log"),
            "stderr_log": str(target_dir / "stderr.log"),
            "emission_files": [str(folder / path) for path in job["emission_files"]],
            "collected_from": _relative(folder, run_dir),
            "collected_utc": _now(),
        }
        (target_dir / "run_state.json").write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        placed.append(state)
    jobs_path = inmap_dir / "run_jobs.json"
    jobs = [
        {
            "scenario": job["scenario"],
            "year": job["year"],
            "label": job["label"],
            "config": _relative(Path(state["config"]), inmap_dir),
            "output": _relative(Path(state["output"]), inmap_dir),
            "shapefile": _relative(folder / job["emission_files"][0], inmap_dir),
            "emission_files": [
                _relative(folder / path, inmap_dir) for path in job["emission_files"]
            ],
            "emission_inputs": _relative(run_dir / job["emission_inputs"], inmap_dir),
            "num_iterations": job["num_iterations"],
        }
        for job, state in zip(manifest["jobs"], placed)
    ]
    common = {
        "executed_on": "cluster",
        "cluster_run_id": manifest["run_id"],
        "cluster_folder": _relative(folder, inmap_dir),
        "solver_mode": manifest["solver_mode"],
        "num_iterations": manifest["num_iterations"],
    }
    jobs_path.write_text(
        json.dumps(
            {
                "created_utc": _now(),
                **common,
                "bundle_manifest": _relative(run_dir / "emissions" / "manifest.json", inmap_dir),
                # Kept here so a later InMAP step can check the bundle without the folder.
                "bundle_sha256": _bundle_digests(manifest),
                "selected_scenarios": sorted({job["scenario"] for job in jobs}),
                "selected_years": sorted({int(job["year"]) for job in jobs}),
                "job_count": len(jobs),
                "path_resolution": "relative_to_this_manifest",
                "jobs": jobs,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    tasks = [state["cluster"] for state in placed]
    summary = {
        "updated_utc": _now(),
        **common,
        "threads_per_job": manifest["resources"]["cpus_per_task"],
        "job_count": len(placed),
        "completed_jobs": len(placed),
        "all_complete": True,
        "runs": placed,
    }
    (inmap_dir / "run_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    warnings = _warnings(manifest, tasks)
    record = {
        "run_id": manifest["run_id"],
        "cluster": manifest["cluster"],
        "folder": _relative(folder, run_dir),
        "resources": manifest["resources"],
        "code_written_by": manifest["code"],
        "code_on_cluster": _unique([task.get("code") for task in tasks]),
        "inmap_on_cluster": _unique([task.get("installation") for task in tasks]),
        "hosts": sorted({str(task.get("host")) for task in tasks}),
        "slurm_array_job_ids": sorted({str(task.get("slurm_array_job_id")) for task in tasks}),
        "tasks": [
            {
                key: task.get(key)
                for key in (
                    "task",
                    "host",
                    "slurm_job_id",
                    "slurm_array_job_id",
                    "slurm_array_task_id",
                    "last_logged_iteration",
                    "elapsed_hours",
                    "started_utc",
                    "finished_utc",
                )
            }
            | {"scenario": state["scenario"], "year": state["year"]}
            for task, state in zip(tasks, placed)
        ],
        "warnings": warnings,
        "collected_utc": _now(),
    }
    record_path = run_dir / RECORD_FILENAME
    existing = json.loads(record_path.read_text(encoding="utf-8")) if record_path.is_file() else {}
    # The run folder holds the latest collected run. Earlier ones stay in their cluster
    # folders, and their records stay here.
    earlier = existing.get("inmap_cluster")
    if earlier and earlier.get("run_id") != manifest["run_id"]:
        existing.setdefault("inmap_cluster_earlier", []).append(earlier)
    existing["inmap_cluster"] = record
    record_path.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {
        "run_id": manifest["run_id"],
        "region": manifest["region"],
        "run_dir": str(run_dir),
        "jobs": len(placed),
        "replaced": replaced,
        "warnings": warnings,
        "run_jobs": str(jobs_path),
    }


def collected_run(run_dir: Path, num_iterations: int) -> tuple[str | None, str | None]:
    """The cluster run whose outputs a local InMAP step finds in the run folder, and why it
    cannot reuse them.

    Returns (run ID, None) when it can: every task complete with its output in place, the same
    number of iterations, and the emissions bundle still the one the cluster folder was
    written from. Returns (run ID, reason) when it cannot, and (None, None) when the outputs
    in the run folder did not come from a cluster. The cluster folder itself is not read, so
    it may be deleted once collected.
    """
    inmap_dir = run_dir / "inmap"
    jobs_path = inmap_dir / "run_jobs.json"
    if not jobs_path.is_file():
        return None, None
    jobs = json.loads(jobs_path.read_text(encoding="utf-8"))
    if jobs.get("executed_on") != "cluster" or not jobs.get("jobs"):
        return None, None
    run_id = str(jobs.get("cluster_run_id"))
    ran = int(jobs.get("num_iterations") or 0)
    if ran != num_iterations:
        return run_id, (
            f"it ran with --iterations {ran} and this step asks for {num_iterations} "
            "(0 runs to convergence)"
        )
    for job in jobs["jobs"]:
        output = inmap_dir / job["output"]
        state_path = output.parent / "run_state.json"
        if not output.is_file() or not state_path.is_file():
            return run_id, f"the output of {job['label']} is missing"
        if json.loads(state_path.read_text(encoding="utf-8")).get("status") != "complete":
            return run_id, f"{job['label']} is not complete"
    if "bundle_sha256" not in jobs:
        return run_id, "run_jobs.json does not record its emissions bundle (collect it again)"
    changed = _changed_files(jobs["bundle_sha256"], run_dir)
    if changed:
        return run_id, f"the emissions bundle changed since the folder was written ({changed})"
    return run_id, None


def retire_record(run_dir: Path) -> None:
    """Move the cluster run out of ``inmap_cluster`` in the run record, as a local InMAP step
    is about to replace its outputs. The record then never credits the cluster for them. A
    folder written but never collected is kept in the record too."""
    record_path = run_dir / RECORD_FILENAME
    if not record_path.is_file():
        return
    existing = json.loads(record_path.read_text(encoding="utf-8"))
    current = existing.pop("inmap_cluster", None)
    written = existing.get("options", {}).pop("inmap_cluster_folder", None)
    retired = [current] if current is not None else []
    if written is not None and (current is None or Path(written) != Path(current["folder"])):
        retired.append({"folder": written, "collected_utc": None})
    if not retired:
        return
    now = _now()
    existing.setdefault("inmap_cluster_earlier", []).extend(
        entry | {"replaced_by_local_inmap_utc": now} for entry in retired
    )
    record_path.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _unique(values: list[Any]) -> list[Any]:
    found: list[Any] = []
    for value in values:
        if value not in found:
            found.append(value)
    return found


# aphiam-R7 (cluster-task-checks)
def _warnings(manifest: dict[str, Any], tasks: list[dict[str, Any]]) -> list[str]:
    """What a reader of the run record should know: code that differs between the laptop
    and the cluster, or InMAP binaries that differ between tasks."""
    warnings = []
    written = manifest["code"].get("commit")
    ran = {task.get("code", {}).get("commit") for task in tasks}
    if written and ran != {written}:
        warnings.append(
            f"the folder was written by APHIAM commit {written}, but the tasks ran with "
            f"{sorted(str(commit) for commit in ran)}"
        )
    if manifest["code"].get("uncommitted_changes"):
        warnings.append("the folder was written by a checkout with uncommitted changes")
    if any(task.get("code", {}).get("uncommitted_changes") for task in tasks):
        warnings.append("some tasks ran with uncommitted changes in the cluster's checkout")
    untagged = sorted(
        {
            str(task["code"]["commit"])
            for task in tasks
            if task.get("code", {}).get("commit") and not task["code"].get("tag")
        }
    )
    if untagged:
        warnings.append(f"the tasks ran APHIAM commits with no tag: {untagged}")
    binaries = {task.get("installation", {}).get("executable_sha256") for task in tasks}
    if len(binaries) > 1:
        warnings.append(f"the tasks ran {len(binaries)} different InMAP executables")
    return warnings
