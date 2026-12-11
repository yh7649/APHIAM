from __future__ import annotations

import os
from pathlib import Path
import signal
import sys
import time

import pytest

from aphiam.app import commands


def _runner(tmp_path: Path, body: str, **options) -> commands.Runner:
    """A runner whose "python" is a shell script, so no real command runs."""
    script = tmp_path / "fake-python"
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(0o755)
    return commands.Runner(python=str(script), **options)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_command_output_is_scrubbed_of_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_GO_KR_API_KEY", "TESTKEY+123/datago==")
    monkeypatch.setenv("AIRKOREA_SERVICEKEY", "TESTKEY-servicekey-777")
    (tmp_path / ".env").write_text("KOSIS_API_KEY=TESTKEY-123-kosis\n")
    runner = _runner(
        tmp_path,
        'echo "raw $DATA_GO_KR_API_KEY $AIRKOREA_SERVICEKEY $KOSIS_API_KEY"\n'
        'echo "url ?serviceKey=TESTKEY%2B123%2Fdatago%3D%3D"\n'
        'echo "slash TESTKEY%2B123/datago%3D%3D lower TESTKEY%2b123%2fdatago%3d%3d"\n'
        "exit 1\n",
    )
    job = runner.wait(runner.start(["check"]).id, timeout=20)
    assert job.lines[0].startswith("raw ") and len(job.lines) == 3
    assert "TESTKEY" not in str(job.to_dict(lines=True))


def test_scenarios_remove_waits_for_a_run(tmp_path: Path) -> None:
    runner = _runner(tmp_path, f"exec {sys.executable} -c 'import time; time.sleep(60)'\n")
    try:
        runner.start(["run", "all"])
        for argv in (
            ["scenarios", "remove", "--all", "--yes"],
            ["scenarios", "--scenarios-dir", "x", "remove", "a"],
        ):
            with pytest.raises(commands.CommandError, match="still running"):
                runner.start(argv)
        assert runner.start(["scenarios"]).kind == "scenarios"
    finally:
        runner.shutdown(grace=0.5)


def test_repeated_cancels_signal_the_command_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A command slow to stop, as the CLI is while it writes its history.
    runner = _runner(
        tmp_path,
        f"trap '' TERM\nexec {sys.executable} -c 'import time; time.sleep(10)'\n",
        grace=0.5,
    )
    job = runner.start(["run", "all"])
    sent = []
    real_killpg = os.killpg

    def killpg(group: int, number: int) -> None:
        if number == signal.SIGTERM:
            sent.append(group)
        real_killpg(group, number)

    monkeypatch.setattr(os, "killpg", killpg)
    time.sleep(0.2)
    for _ in range(3):
        runner.cancel(job.id)
    runner.wait(job.id, timeout=20)
    assert len(sent) == 1 and job.outcome == "cancelled"


SILENT_GRANDCHILD = (
    "/bin/sh -c \"trap '' TERM; exec {python} -c 'import time; time.sleep(30)'\""
    " >/dev/null 2>&1 &\n"
    "echo $! > {pidfile}\n"
    "wait\n"
)


@pytest.mark.parametrize("how", ["cancel", "shutdown"])
def test_cancel_kills_a_grandchild_that_ignores_sigterm(tmp_path: Path, how: str) -> None:
    pidfile = tmp_path / "grandchild.pid"
    body = SILENT_GRANDCHILD.format(python=sys.executable, pidfile=pidfile)
    runner = _runner(tmp_path, body, grace=0.5)
    job = runner.start(["run", "all"])
    deadline = time.monotonic() + 5
    while not (pidfile.exists() and pidfile.read_text().strip()):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    grandchild = int(pidfile.read_text())
    try:
        if how == "cancel":
            runner.cancel(job.id)
        else:
            runner.shutdown(grace=0.5)
        deadline = time.monotonic() + 3
        while _alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _alive(grandchild)
    finally:
        if _alive(grandchild):
            os.kill(grandchild, signal.SIGKILL)
