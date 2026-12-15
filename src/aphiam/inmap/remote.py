"""Drive a cluster folder from the laptop: check the cluster, send, submit, watch, fetch.

Each command is a thin wrapper around ``ssh`` and ``rsync``, run with argument lists and
never through a local shell. ``dry_run`` prints the commands and runs none of them.

- ``setup`` logs in once and checks that the cluster has a Python 3.11 or later, an APHIAM
  checkout with its ``.venv``, an InMAP install and a folder for runs. It prints the one
  command that fixes each missing piece, and the ``~/.ssh/config`` block that keeps one
  login open (so Duo asks once a day). It never edits ``~/.ssh/config``.
- ``send`` copies a cluster folder to the cluster with ``rsync``.
- ``submit`` runs ``sbatch`` on the folder's job array there and records the job ID in
  ``cluster_jobs.json`` next to the folder's manifest.
- ``status`` asks Slurm (``squeue`` and ``sacct``) how each task stands.
- ``fetch`` copies the outputs back with ``rsync``. The caller then runs ``collect``.

Settings come from the environment or ``.env``: ``CLUSTER_LOGIN`` (``netid@host``, the
form that also names the user on the download node), ``CLUSTER_ROOT`` (the work folder on the
cluster, an absolute path) and optionally ``CLUSTER_PYTHON`` (the full path of the cluster's
Python 3.11 or later that makes the checkout's ``.venv``, default ``python3``). Run folders
go to ``<CLUSTER_ROOT>/<run_root>`` and the checkout the jobs run is
``<CLUSTER_ROOT>/<aphiam_home>``, both named in ``configs/clusters/<name>.yaml``.
docs/how-to/run_on_a_cluster.md gives the steps.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any

from aphiam.config.paths import PROJECT_ROOT
from aphiam.inmap.cluster import (
    MANIFEST_NAME,
    SCRIPT_NAME,
    ClusterError,
    _git,
    code_version,
    load_cluster_settings,
    read_folder_manifest,
)
from aphiam.inmap.jobs import DEFAULT_INSTALLATION_MANIFEST

JOBS_NAME = "cluster_jobs.json"
REPOSITORY = "https://github.com/yh7649/APHIAM.git"
# Only plain path characters, so a value can go into a remote command without quoting.
# The login needs its user, since the download node is reached as that user too.
LOGIN_PATTERN = re.compile(r"^\w[\w.-]*@\w[\w.-]*$")
ROOT_PATTERN = re.compile(r"^/[\w./+-]*$")
# python3, or a full path: make install finds Python as python3 in that path's folder.
PYTHON_PATTERN = re.compile(r"^(python3|(~/|/)[\w./+-]+)$")
RELATIVE_PATTERN = re.compile(r"^[\w.-]+(/[\w.-]+)*$")
# ssh exits with 255 when it cannot log in, and with the remote command's code otherwise.
SSH_FAILED = 255
# Slurm's job states (sacct and squeue), as the status table groups them.
STATE_GROUPS = {
    "COMPLETED": "done",
    "RUNNING": "running",
    "COMPLETING": "running",
    "PENDING": "waiting",
    "CONFIGURING": "waiting",
    "REQUEUED": "waiting",
    "RESIZING": "waiting",
    "SUSPENDED": "waiting",
    "REQUEUE_HOLD": "waiting",
    "REQUEUE_FED": "waiting",
    "RESV_DEL_HOLD": "waiting",
    "STOPPED": "waiting",
    "SIGNALING": "running",
    "STAGE_OUT": "running",
}
SSH_CONFIG = """Host {hosts}
  ControlMaster auto
  ControlPath ~/.ssh/cm-%r@%h:%p
  ControlPersist 8h"""


@dataclass(frozen=True)
class Settings:
    login: str
    root: str
    python: str

    @property
    def user(self) -> str:
        return self.login.split("@", 1)[0]

    @property
    def host(self) -> str:
        return self.login.rsplit("@", 1)[-1]


# aphiam-R8 (cluster-settings-and-job-record)
def read_settings(environ: dict[str, str] | None = None) -> Settings:
    """CLUSTER_LOGIN, CLUSTER_ROOT and CLUSTER_PYTHON from the environment (or .env)."""
    environ = os.environ if environ is None else environ
    login = environ.get("CLUSTER_LOGIN", "").strip()
    root = environ.get("CLUSTER_ROOT", "").strip().rstrip("/")
    python = environ.get("CLUSTER_PYTHON", "").strip() or "python3"
    missing = [
        name for name, value in (("CLUSTER_LOGIN", login), ("CLUSTER_ROOT", root)) if not value
    ]
    if missing:
        raise ClusterError(
            f"set {' and '.join(missing)} in .env (see .env.example), for example "
            "CLUSTER_LOGIN=<netid>@della.princeton.edu and "
            "CLUSTER_ROOT=/scratch/gpfs/<group>/<your folder>"
        )
    if not LOGIN_PATTERN.match(login):
        raise ClusterError(f"CLUSTER_LOGIN must look like netid@host, not {login!r}")
    if not ROOT_PATTERN.match(root):
        raise ClusterError(
            f"CLUSTER_ROOT must be an absolute path on the cluster with no spaces, not {root!r}"
        )
    if not PYTHON_PATTERN.match(python):
        raise ClusterError(
            "CLUSTER_PYTHON must be a full path (starting with / or ~/) with no spaces, such "
            f"as ~/envs/aphiam/bin/python, not {python!r}"
        )
    return Settings(login=login, root=root, python=python)


def _layout(cluster: dict[str, Any]) -> tuple[str, str]:
    """The folders under CLUSTER_ROOT for runs and for the APHIAM checkout."""
    names = (str(cluster.get("run_root", "")), str(cluster.get("aphiam_home", "")))
    for name in names:
        if not RELATIVE_PATTERN.match(name):
            raise ClusterError(
                f"configs/clusters/{cluster['name']}.yaml: run_root and aphiam_home must be "
                f"folder names under CLUSTER_ROOT, not {name!r}"
            )
    return names


@dataclass(frozen=True)
class Target:
    """Where a cluster folder goes on the cluster, and the checkout that runs it."""

    settings: Settings
    folder: Path
    manifest: dict[str, Any]
    remote: str
    home: str


def target(folder: Path, settings: Settings) -> Target:
    folder = folder.resolve()
    manifest = read_folder_manifest(folder)
    cluster = load_cluster_settings(str(manifest["cluster"]["name"]))
    runs, home = _layout(cluster)
    return Target(
        settings=settings,
        folder=folder,
        manifest=manifest,
        remote=f"{settings.root}/{runs}/{manifest['run_id']}",
        home=f"{settings.root}/{home}",
    )


def _show(command: list[str], script: str | None = None) -> str:
    text = shlex.join(command)
    return f"{text} <<'EOF'\n{script.rstrip()}\nEOF" if script is not None else text


def _call(
    command: list[str],
    *,
    dry_run: bool,
    script: str | None = None,
    capture: bool = False,
    what: str = "",
) -> subprocess.CompletedProcess[str] | None:
    """Run one ssh or rsync command, or print it on a dry run.

    Standard error is never captured, so ssh's prompts (Duo) reach the terminal."""
    if dry_run:
        print(_show(command, script))
        return None
    result = subprocess.run(
        command,
        input=script,
        stdout=subprocess.PIPE if capture else None,
        text=True,
        check=False,
    )
    if result.returncode == SSH_FAILED and command[0] == "ssh":
        raise ClusterError(
            f"could not log in to {command[1]}. Try `ssh {command[1]}` by itself first "
            "(from off campus, connect to the VPN)"
        )
    if result.returncode != 0:
        raise ClusterError(f"{what or command[0]} failed with exit code {result.returncode}")
    return result


def _ssh(settings: Settings, command: str) -> list[str]:
    return ["ssh", settings.login, command]


# --------------------------------------------------------------------------- setup


def _remote_path(path: str) -> str:
    """A path for a remote shell: ``~/`` becomes ``$HOME/`` so it expands in a script."""
    return "$HOME/" + path[2:] if path.startswith("~/") else path


def _make_install(settings: Settings) -> str:
    """``make install`` makes the .venv with ``python3``, so CLUSTER_PYTHON's folder goes first."""
    if settings.python == "python3":
        return "make install"
    folder = _remote_path(settings.python).rsplit("/", 1)[0]
    return f'PATH="{folder}:$PATH" make install'


def setup_script(settings: Settings, runs: str, home: str) -> str:
    """The checks run on the cluster: one line per check, ``ok <name>`` or ``missing <name>``,
    then the checkout's commit."""
    python = _remote_path(settings.python)
    manifest = f"{home}/{DEFAULT_INSTALLATION_MANIFEST.relative_to(PROJECT_ROOT).as_posix()}"
    inmap = (
        "import json, os, sys; m = json.load(open(sys.argv[1])); "
        "files = [m[k] for k in ('executable', 'inmap_data', 'variable_grid_data', "
        "'population_file')]; "
        "sys.exit(not (all(map(os.path.isfile, files)) and os.access(files[0], os.X_OK)))"
    )
    return "\n".join(
        [
            'check() { name=$1; shift; if "$@" >/dev/null 2>&1; then echo "ok $name"; '
            'else echo "missing $name"; fi; }',
            f"check python {python} -c 'import sys; sys.exit(sys.version_info < (3, 11))'",
            f"check runs test -d {runs} -a -w {runs}",
            "check umask grep -qs '^umask 027' \"$HOME/.bashrc\"",
            f"check aphiam test -x {home}/.venv/bin/aphiam",
            f'check inmap {home}/.venv/bin/python -c "{inmap}" {manifest}',
            f'echo "commit $(git -C {home} rev-parse HEAD 2>/dev/null)"',
        ]
    )


def _on_github(commit: str) -> bool:
    """Whether a branch of REPOSITORY, as this checkout last fetched it, holds the commit."""
    public = REPOSITORY.removesuffix(".git")
    names = [
        name
        for name in _git("remote", check=False).stdout.split()
        if _git("remote", "get-url", name, check=False).stdout.strip().removesuffix(".git")
        == public
    ]
    if not names:
        return False
    found = _git(
        "branch",
        "-r",
        "--contains",
        commit,
        "--list",
        *[f"{name}/*" for name in names],
        check=False,
    )
    return found.returncode == 0 and bool(found.stdout.strip())


# aphiam-R6 (cluster-runs-from-github-pins): the cluster's checkout is a clone of a GitHub tag
# or commit, so setup offers that and nothing else.
def setup(settings: Settings, cluster_name: str = "della", *, dry_run: bool = False) -> bool:
    """Check the cluster and print what is missing with the command that fixes it.

    Returns True when nothing is missing."""
    cluster = load_cluster_settings(cluster_name)
    run_folder, home_folder = _layout(cluster)
    runs, home = f"{settings.root}/{run_folder}", f"{settings.root}/{home_folder}"
    downloads = str(cluster.get("downloads_host") or settings.host)
    download_login = f"{settings.user}@{downloads}"
    hosts = " ".join(dict.fromkeys([settings.host, downloads]))
    print(
        "Add this block to ~/.ssh/config on this laptop (APHIAM never edits it). It keeps one "
        "login open for 8 hours, so Duo asks once a day:\n"
    )
    print(SSH_CONFIG.format(hosts=hosts) + "\n")
    script = setup_script(settings, runs, home)
    result = _call(
        ["ssh", settings.login, "bash -s"],
        dry_run=dry_run,
        script=script,
        capture=True,
        what="the checks on the cluster",
    )
    if result is None:
        return True
    lines = result.stdout.splitlines()
    status = dict(
        line.split(" ", 1)[::-1] for line in lines if line.startswith(("ok ", "missing "))
    )
    commit = next((line[7:].strip() for line in lines if line.startswith("commit ")), "")
    local = code_version()
    ref = local.get("tag") or local.get("commit") or "main"
    # Della can check out only what GitHub has: a commit on no pushed branch stops the clone.
    unpushed = (
        f"This laptop's commit {local['commit'][:12]} is on no branch of {REPOSITORY} (as last "
        "fetched), so the cluster cannot check it out. Push it, or check out main or a tag "
        "that is on GitHub, then run `make della-setup` again"
        if local.get("commit") and not _on_github(local["commit"])
        else ""
    )
    install = (
        f"`ssh {download_login} '(test -d {home}/.git || git clone {REPOSITORY} {home}) && "
        f"cd {home} && git fetch --tags && git checkout {ref} && {_make_install(settings)}'`"
    )
    fixes = {
        "python": (
            f"no Python 3.11 or later at CLUSTER_PYTHON ({settings.python}). Make one, for "
            f"example `ssh {settings.login} 'module load anaconda3/2025.6 && conda create -y "
            "--prefix ~/envs/aphiam python=3.11'`, then set "
            "CLUSTER_PYTHON=~/envs/aphiam/bin/python in .env"
        ),
        "runs": f"no folder for runs: `ssh {settings.login} 'mkdir -p {runs}'`",
        "umask": (
            f"~/.bashrc does not set umask 027: `ssh {settings.login} "
            "\"echo 'umask 027' >> ~/.bashrc\"`"
        ),
        "aphiam": f"no APHIAM checkout with its .venv at {home}. "
        + (unpushed or f"Make it (this also mends a half-finished one): {install}"),
        "inmap": (
            f"no InMAP install in {home}/.cache/inmap: `ssh {download_login} "
            f"'cd {home} && .venv/bin/aphiam inmap --yes'` (about 1.3 GB to download)"
        ),
    }
    print(f"Checked {settings.login}:")
    missing = []
    for name, fix in fixes.items():
        state = status.get(name, "missing")
        if state == "ok":
            print(f"  ok       {name}")
        else:
            missing.append(name)
            print(f"  MISSING  {name}: {fix}")
    if commit and local.get("commit") and commit != local["commit"]:
        print(
            f"  note     the cluster's APHIAM is at {commit[:12]} and this laptop's at "
            f"{local['commit'][:12]}. " + (unpushed or f"To match them: {install}")
        )
    if local.get("uncommitted_changes"):
        print(
            "  note     this laptop has uncommitted changes in src, configs or pyproject.toml. "
            "The cluster runs only what is committed and on GitHub."
        )
    if missing:
        print("Run the commands above in order, then `make della-setup` again.")
    else:
        print(
            "Ready. Next: `make run CLUSTER=folder` writes the InMAP jobs as a folder (or "
            "`make inmap CLUSTER=folder` once activity and emissions are done), then "
            "`make della` copies it to the cluster and submits it."
        )
    return not missing


# --------------------------------------------------------------------------- one run


# aphiam-R6 (cluster-runs-from-github-pins)
def send(spot: Target, *, dry_run: bool = False) -> None:
    """Copy the folder to the cluster. Outputs, logs and the job record stay behind, so a
    second send never overwrites what the cluster wrote."""
    command = ["rsync", "-a", "--chmod=o-rwx"]
    command += ["--exclude", "/outputs/", "--exclude", "/logs/*", "--exclude", f"/{JOBS_NAME}"]
    command += [f"{spot.folder}/", f"{spot.settings.login}:{spot.remote}/"]
    _call(command, dry_run=dry_run, what="rsync to the cluster")


def read_jobs(folder: Path) -> list[dict[str, Any]]:
    path = folder / JOBS_NAME
    return json.loads(path.read_text(encoding="utf-8"))["jobs"] if path.is_file() else []


def _task_list(tasks: list[int] | None, count: int) -> list[int]:
    if tasks is None:
        return list(range(count))
    wrong = sorted(set(tasks) - set(range(count)))
    if wrong:
        raise ClusterError(
            f"tasks {wrong} are not in the folder's {count} tasks (0 to {count - 1})"
        )
    return sorted(set(tasks))


def check_new_submission(spot: Target, tasks: list[int] | None) -> None:
    """Refuse a second submission of the whole folder. Two arrays in one folder would run each
    task twice, and each task removes what the other wrote before it runs."""
    jobs = read_jobs(spot.folder)
    if tasks is None and jobs:
        ids = ", ".join(dict.fromkeys(str(job["job_id"]) for job in jobs))
        raise ClusterError(
            f"{spot.folder.name} was already submitted (job {ids}), so it is not submitted "
            "again. `make della-status` shows how it stands, `make della TASKS=3,7` runs chosen "
            "tasks again in the same folder, and a new folder (`make inmap CLUSTER=folder`) "
            "starts over"
        )


# aphiam-R6 (cluster-runs-from-github-pins): failed tasks go again in the same folder.
# aphiam-R8 (cluster-settings-and-job-record): the job IDs live in the laptop's
# cluster_jobs.json.
def submit(spot: Target, tasks: list[int] | None = None, *, dry_run: bool = False) -> str | None:
    """sbatch the folder's job array on the cluster (only ``tasks`` when given), and record
    the job ID in the folder's cluster_jobs.json. Returns the job ID."""
    check_new_submission(spot, tasks)
    count = len(spot.manifest["jobs"])
    chosen = _task_list(tasks, count)
    array = [f"--array={','.join(map(str, chosen))}"] if tasks is not None else []
    # rsync may not apply --chmod (macOS's openrsync), so the folder's permissions are set here.
    remote = " && ".join(
        [
            "umask 027",
            f"chmod -R o-rwx {spot.remote}",
            f"cd {spot.remote}",
            f"APHIAM_HOME={spot.home} sbatch --parsable {shlex.join([*array, SCRIPT_NAME])}",
        ]
    )
    result = _call(
        _ssh(spot.settings, remote), dry_run=dry_run, capture=True, what="sbatch on the cluster"
    )
    if result is None:
        return None
    found = re.search(r"^(\d+)", result.stdout.strip().splitlines()[-1] if result.stdout else "")
    if not found:
        raise ClusterError(f"sbatch did not print a job ID: {result.stdout.strip()!r}")
    job_id = found.group(1)
    jobs = read_jobs(spot.folder) + [
        {
            "job_id": job_id,
            "tasks": chosen,
            "submitted_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    ]
    (spot.folder / JOBS_NAME).write_text(
        json.dumps({"run_id": spot.manifest["run_id"], "jobs": jobs}, indent=2) + "\n",
        encoding="utf-8",
    )
    return job_id


def _array_tasks(text: str) -> list[int]:
    """The task IDs in Slurm's array notation: ``5``, ``[0-13]``, ``[3,7]``, ``[2-9%4]``."""
    text = text.strip("[]").split("%", 1)[0]
    found: list[int] = []
    for part in filter(None, text.split(",")):
        first, _, last = part.partition("-")
        if first.isdigit() and (not last or last.isdigit()):
            found += range(int(first), int(last or first) + 1)
    return found


def parse_states(text: str) -> dict[tuple[str, int], str]:
    """``JobID|State`` lines from squeue or sacct, as (array job ID, task) -> state."""
    states: dict[tuple[str, int], str] = {}
    for line in text.splitlines():
        job, _, state = line.strip().partition("|")
        array_id, _, task = job.partition("_")
        if not task or not state:
            continue
        for index in _array_tasks(task):
            # "CANCELLED by 123" is CANCELLED.
            states[(array_id, index)] = state.split()[0]
    return states


def task_states(
    jobs: list[dict[str, Any]], count: int, live: str, finished: str
) -> list[dict[str, Any]]:
    """Each task's Slurm state, from the latest submission that ran it. squeue (live) wins
    over sacct (finished), which can lag for a running task."""
    states = parse_states(finished) | parse_states(live)
    rows = [{"task": index, "job_id": None, "state": "not submitted"} for index in range(count)]
    for job in jobs:
        for index in job["tasks"]:
            state = states.get((str(job["job_id"]), index), "UNKNOWN")
            rows[index] = {"task": index, "job_id": str(job["job_id"]), "state": state}
    for row in rows:
        row["group"] = (
            "not submitted"
            if row["job_id"] is None
            else "unknown"
            if row["state"] == "UNKNOWN"
            else STATE_GROUPS.get(row["state"], "failed")
        )
    return rows


def status(spot: Target, *, dry_run: bool = False) -> list[dict[str, Any]] | None:
    """Ask Slurm how each task of the folder stands. Returns one row per task."""
    jobs = read_jobs(spot.folder)
    if not jobs:
        raise ClusterError(f"{spot.folder} has no {JOBS_NAME}: submit it first")
    ids = ",".join(dict.fromkeys(str(job["job_id"]) for job in jobs))
    remote = (
        f"squeue -h -r -o '%i|%T' -j {ids} 2>/dev/null; echo @@; "
        f"sacct -X -n -P -o JobID,State -j {ids}"
    )
    result = _call(
        _ssh(spot.settings, remote), dry_run=dry_run, capture=True, what="squeue and sacct"
    )
    if result is None:
        return None
    live, _, finished = result.stdout.partition("@@")
    rows = task_states(jobs, len(spot.manifest["jobs"]), live, finished)
    for row, job in zip(rows, spot.manifest["jobs"]):
        row |= {"scenario": job["scenario"], "year": job["year"]}
    return rows


def fetch(spot: Target, *, dry_run: bool = False) -> None:
    """Copy the folder back from the cluster: outputs and logs, not the inputs this laptop
    already has, and not the job record this laptop keeps."""
    command = ["rsync", "-a", "--exclude", "/inputs/", "--exclude", f"/{JOBS_NAME}"]
    command += [f"{spot.settings.login}:{spot.remote}/", f"{spot.folder}/"]
    _call(command, dry_run=dry_run, what="rsync from the cluster")


def latest_folder(run_dir: Path) -> Path:
    """The newest cluster folder of a run, by the time its manifest records."""
    folders = [path.parent for path in (run_dir / "inmap" / "cluster").glob(f"*/{MANIFEST_NAME}")]
    if not folders:
        raise ClusterError(
            f"no cluster folder in {run_dir}/inmap/cluster. Write one with "
            "`make inmap CLUSTER=folder`, or name it with FOLDER=<folder>"
        )
    return max(folders, key=lambda path: (read_folder_manifest(path)["created_utc"], path.name))
