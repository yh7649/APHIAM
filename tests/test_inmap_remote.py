"""The ssh and rsync wrappers, with a fake subprocess.run: no test reaches a network."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_inmap_cluster import CODE, _folder, _run_tasks

from aphiam.inmap import cluster, remote
from aphiam.inmap.cluster import ClusterError
from aphiam.run import cli

ENV = {"CLUSTER_LOGIN": "user@della.example.edu", "CLUSTER_ROOT": "/scratch/gpfs/group/user"}
REMOTE = "/scratch/gpfs/group/user/aphiam_runs/korea_test"


@pytest.fixture(autouse=True)
def _settings(monkeypatch, tmp_path: Path) -> None:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CLUSTER_PYTHON", raising=False)
    # Where ~/.ssh/config would be: setup must never write it.
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(remote, "code_version", lambda: dict(CODE))
    monkeypatch.setattr(cluster, "code_version", lambda: dict(CODE))
    monkeypatch.setattr(remote, "_on_github", lambda commit: True)


def _fake(monkeypatch, replies: dict[str, tuple[int, str]] | None = None) -> list[dict]:
    """Stand in for ssh and rsync: record each call, answer by the first word that matches."""
    calls: list[dict] = []

    def run(command, **kwargs):
        assert isinstance(command, list) and not kwargs.get("shell")
        calls.append({"command": command, **kwargs})
        text = " ".join(command)
        for key, (code, out) in (replies or {}).items():
            if key in text:
                return SimpleNamespace(returncode=code, stdout=out)
        return SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(remote.subprocess, "run", run)
    return calls


def test_settings_are_required_and_checked(monkeypatch) -> None:
    monkeypatch.delenv("CLUSTER_LOGIN")
    monkeypatch.delenv("CLUSTER_ROOT")
    with pytest.raises(ClusterError, match="set CLUSTER_LOGIN and CLUSTER_ROOT in .env"):
        remote.read_settings()
    with pytest.raises(ClusterError, match="absolute path"):
        remote.read_settings(ENV | {"CLUSTER_ROOT": "scratch/x"})
    # An ssh alias has no user for the download node, and a leading dash would be an option.
    for login in ("-oProxyCommand=x", "della", "-x@della.example.edu"):
        with pytest.raises(ClusterError, match="netid@host"):
            remote.read_settings(ENV | {"CLUSTER_LOGIN": login})
    # make install finds Python as python3 in CLUSTER_PYTHON's folder, so it must be a path.
    for python in ("python3.11", "envs/aphiam/bin/python"):
        with pytest.raises(ClusterError, match="full path"):
            remote.read_settings(ENV | {"CLUSTER_PYTHON": python})
    settings = remote.read_settings(ENV | {"CLUSTER_ROOT": "/scratch/gpfs/group/user/"})
    assert settings.root == "/scratch/gpfs/group/user" and settings.python == "python3"
    assert settings.user == "user" and settings.host == "della.example.edu"


def test_setup_dry_run_prints_the_ssh_block_and_the_checks(monkeypatch, capsys) -> None:
    calls = _fake(monkeypatch)
    cli.main(["cluster", "setup", "--dry-run"])
    out = capsys.readouterr().out
    assert calls == []
    assert "Host della.example.edu della-vis1.princeton.edu" in out
    for line in ("ControlMaster auto", "ControlPath ~/.ssh/cm-%r@%h:%p", "ControlPersist 8h"):
        assert line in out
    assert "ssh user@della.example.edu 'bash -s' <<'EOF'" in out
    assert "check aphiam test -x /scratch/gpfs/group/user/APHIAM/.venv/bin/aphiam" in out
    assert "/scratch/gpfs/group/user/APHIAM/.cache/inmap/installation_manifest.json" in out


def test_setup_names_what_is_missing_and_the_command_that_fixes_it(
    monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLUSTER_PYTHON", "~/envs/nzk/bin/python")
    answer = "ok python\nok runs\nok umask\nmissing aphiam\nmissing inmap\ncommit \n"
    calls = _fake(monkeypatch, {"bash -s": (0, answer)})
    with pytest.raises(SystemExit):
        cli.main(["cluster", "setup"])
    out = capsys.readouterr().out
    # One login runs every check, with the script on standard input.
    assert len(calls) == 1 and calls[0]["command"] == ["ssh", "user@della.example.edu", "bash -s"]
    assert "check python $HOME/envs/nzk/bin/python -c" in calls[0]["input"]
    assert "  ok       python" in out and "  MISSING  aphiam" in out
    # The fixes run on the download node, at the laptop's tag, with CLUSTER_PYTHON's venv.
    # The clone is skipped when a checkout is there, so the command can run again.
    assert (
        "ssh user@della-vis1.princeton.edu '(test -d /scratch/gpfs/group/user/APHIAM/.git || "
        "git clone https://github.com/yh7649/APHIAM.git /scratch/gpfs/group/user/APHIAM) && "
        "cd /scratch/gpfs/group/user/APHIAM && git fetch --tags && git checkout v1.0.0 && "
        'PATH="$HOME/envs/nzk/bin:$PATH" make install' in out
    )
    assert "'cd /scratch/gpfs/group/user/APHIAM && .venv/bin/aphiam inmap --yes'" in out
    assert not (tmp_path / "home" / ".ssh").exists()


def test_setup_passes_and_notes_another_commit(monkeypatch, capsys) -> None:
    answer = "ok python\nok runs\nok umask\nok aphiam\nok inmap\ncommit def456\n"
    _fake(monkeypatch, {"bash -s": (0, answer)})
    assert remote.setup(remote.read_settings())
    out = capsys.readouterr().out
    assert "MISSING" not in out and "Ready." in out
    assert "the cluster's APHIAM is at def456 and this laptop's at abc123" in out


def test_setup_asks_for_a_commit_on_github(monkeypatch, capsys) -> None:
    monkeypatch.setattr(remote, "_on_github", lambda commit: False)
    monkeypatch.setattr(remote, "code_version", lambda: CODE | {"uncommitted_changes": True})
    answer = "ok python\nok runs\nok umask\nmissing aphiam\nok inmap\ncommit \n"
    _fake(monkeypatch, {"bash -s": (0, answer)})
    assert not remote.setup(remote.read_settings())
    out = capsys.readouterr().out
    assert "commit abc123 is on no branch of https://github.com/yh7649/APHIAM.git" in out
    assert "git clone" not in out
    assert "this laptop has uncommitted changes" in out


def test_a_failed_login_says_so(monkeypatch) -> None:
    _fake(monkeypatch, {"bash -s": (255, "")})
    with pytest.raises(ClusterError, match="could not log in to user@della.example.edu"):
        remote.setup(remote.read_settings())


def test_run_sends_submits_and_records_the_job(tmp_path: Path, monkeypatch, capsys) -> None:
    folder = _folder(tmp_path)
    calls = _fake(monkeypatch, {"sbatch": (0, "7001;della\n")})
    cli.main(["cluster", "run", str(folder)])
    rsync, ssh = (call["command"] for call in calls)
    assert rsync[:3] == ["rsync", "-a", "--chmod=o-rwx"]
    assert {"/outputs/", "/logs/*", "/cluster_jobs.json"} <= set(rsync)
    assert rsync[-2:] == [f"{folder}/", f"user@della.example.edu:{REMOTE}/"]
    assert ssh[:2] == ["ssh", "user@della.example.edu"]
    assert ssh[2] == (
        f"umask 027 && chmod -R o-rwx {REMOTE} && cd {REMOTE} && "
        "APHIAM_HOME=/scratch/gpfs/group/user/APHIAM sbatch --parsable inmap_array.sbatch"
    )
    jobs = json.loads((folder / "cluster_jobs.json").read_text())
    assert jobs["run_id"] == "korea_test"
    assert [(job["job_id"], job["tasks"]) for job in jobs["jobs"]] == [("7001", [0, 1])]
    out = capsys.readouterr().out
    assert "submitted job 7001" in out and "make della-status FOLDER=" in out
    # Failed tasks go again by number, and the record keeps both submissions.
    _fake(monkeypatch, {"sbatch": (0, "7002\n")})
    cli.main(["cluster", "submit", str(folder), "--tasks", "1"])
    jobs = json.loads((folder / "cluster_jobs.json").read_text())["jobs"]
    assert [(job["job_id"], job["tasks"]) for job in jobs] == [("7001", [0, 1]), ("7002", [1])]
    with pytest.raises(SystemExit, match=r"tasks \[5\] are not in the folder's 2 tasks"):
        cli.main(["cluster", "submit", str(folder), "--tasks", "5"])
    # A second whole submission would run every task twice in one folder, so it is refused
    # before anything is sent.
    calls = _fake(monkeypatch, {"sbatch": (0, "7003\n")})
    with pytest.raises(SystemExit, match=r"already submitted \(job 7001, 7002\)"):
        cli.main(["cluster", "run", str(folder)])
    assert calls == []


def test_dry_run_prints_and_runs_nothing(tmp_path: Path, monkeypatch, capsys) -> None:
    folder = _folder(tmp_path)
    calls = _fake(monkeypatch)
    # With no folder named, the newest in the run's inmap/cluster/ is used.
    cli.main(["cluster", "run", "--run-dir", str(tmp_path / "run"), "--dry-run"])
    cli.main(["cluster", "fetch", str(folder), "--dry-run"])
    out = capsys.readouterr().out
    assert calls == [] and not (folder / "cluster_jobs.json").exists()
    assert "the newest cluster folder:" in out
    assert "rsync -a --chmod=o-rwx --exclude /outputs/" in out
    assert "sbatch --parsable inmap_array.sbatch" in out
    assert "rsync -a --exclude /inputs/ --exclude /cluster_jobs.json user@della" in out
    assert "then: aphiam cluster collect" in out


def test_slurm_states_from_squeue_and_sacct() -> None:
    states = remote.parse_states("7001_0|COMPLETED\n7001_[2-4%2]|PENDING\n7001_5|CANCELLED by 9\n")
    assert states == {
        ("7001", 0): "COMPLETED",
        ("7001", 2): "PENDING",
        ("7001", 3): "PENDING",
        ("7001", 4): "PENDING",
        ("7001", 5): "CANCELLED",
    }
    jobs = [{"job_id": "7001", "tasks": [0, 1, 2]}, {"job_id": "7002", "tasks": [2]}]
    rows = remote.task_states(
        jobs,
        4,
        live="7001_1|RUNNING\n",
        finished="7001_0|COMPLETED\n7001_1|PENDING\n7001_2|TIMEOUT\n",
    )
    assert [row["group"] for row in rows] == ["done", "running", "unknown", "not submitted"]
    assert rows[2]["job_id"] == "7002"
    # A held task is still in the queue, so it is waiting, not failed.
    held = remote.task_states(jobs[:1], 3, live="7001_[0-2]|REQUEUE_HOLD\n", finished="")
    assert {row["group"] for row in held} == {"waiting"}


def test_status_shows_a_table_and_the_next_step(tmp_path: Path, monkeypatch, capsys) -> None:
    folder = _folder(tmp_path)
    with pytest.raises(SystemExit, match="submit it first"):
        cli.main(["cluster", "status", str(folder)])
    _fake(monkeypatch, {"sbatch": (0, "7001\n")})
    cli.main(["cluster", "submit", str(folder)])
    calls = _fake(monkeypatch, {"squeue": (0, "@@\n7001_0|COMPLETED\n7001_1|OUT_OF_MEMORY\n")})
    cli.main(["cluster", "status", str(folder)])
    assert "sacct -X -n -P -o JobID,State -j 7001" in calls[0]["command"][2]
    out = capsys.readouterr().out
    assert "   0  nz               2021  7001       done" in out
    assert "   1  ref              2021  7001       failed (OUT_OF_MEMORY)" in out
    assert "1 done, 1 failed" in out and f"`make della FOLDER={folder} TASKS=1`" in out


def test_fetch_copies_back_then_collects(tmp_path: Path, monkeypatch, capsys) -> None:
    folder = _folder(tmp_path)
    # The tasks ran "on the cluster" in this same folder, so the fake rsync has nothing to do.
    _run_tasks(tmp_path, monkeypatch, folder)
    calls = _fake(monkeypatch)
    cli.main(["cluster", "fetch", str(folder)])
    assert calls[0]["command"][:6] == [
        "rsync",
        "-a",
        "--exclude",
        "/inputs/",
        "--exclude",
        "/cluster_jobs.json",
    ]
    assert calls[0]["command"][-2:] == [f"user@della.example.edu:{REMOTE}/", f"{folder}/"]
    assert "collected 2 InMAP simulations of korea_test" in capsys.readouterr().out
    assert (tmp_path / "run" / "inmap" / "run_jobs.json").is_file()


def test_no_cluster_folder_says_how_to_write_one(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="make inmap CLUSTER=folder"):
        cli.main(["cluster", "status", "--run-dir", str(tmp_path / "run")])
