"""Run ``aphiam`` commands for the app, as subprocesses, and stream what they print.

Every action the app takes is an ``aphiam`` command. The page sends its arguments, and the
:class:`Runner` starts ``python -m aphiam.run.cli <arguments>`` in its own process group with
``APHIAM_COMMAND_ID`` set, so the engine's history records it as the app's. The Runner reads
the command's output line by line into memory. The page follows it over server-sent events,
can reload and pick it up where it is, and can cancel it, which ends the whole process group.
The value of a credential goes to the command on its standard input, never into memory or a
log, and the values of the credentials in its environment are scrubbed from what it prints.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import os
import secrets
import shlex
import signal
import subprocess
import sys
import threading
import time
from typing import Any

from aphiam.config.paths import PROJECT_ROOT
from aphiam.run import credentials, history

# Commands that write the same folders cannot overlap. The others may run alongside.
EXCLUSIVE = {"run", "install", "inmap", "demo", "analysis"}
MAX_LINES = 20_000


class CommandError(RuntimeError):
    """A command the app refuses to start."""


def known_commands() -> set[str]:
    """The subcommands ``aphiam`` has, from its own parser."""
    import argparse

    from aphiam.run.cli import build_parser

    parser = build_parser()
    names: set[str] = set()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            names.update(action.choices)
    return names


def parse_typed(text: str) -> list[str]:
    """``aphiam run all --region korea`` or ``run all``, typed in the command box."""
    try:
        parts = shlex.split(text.strip())
    except ValueError as error:
        raise CommandError(f"cannot read that command: {error}") from error
    if parts and parts[0] in {"aphiam", "aphiam.run.cli"}:
        parts = parts[1:]
    if not parts:
        raise CommandError("type an aphiam command, such as `aphiam check`")
    if parts[0] not in known_commands() and parts[0] not in {"-h", "--help"}:
        raise CommandError(
            f"the command box runs aphiam commands only; {parts[0]!r} is not one of "
            f"{', '.join(sorted(known_commands()))}"
        )
    return parts


def exclusive(argv: list[str]) -> bool:
    """Whether the command writes what a run reads, so cannot overlap one."""
    return argv[0] in EXCLUSIVE or (argv[0] == "scenarios" and "remove" in argv[1:])


def shell_text(argv: list[str]) -> str:
    return "aphiam " + " ".join(shlex.quote(part) for part in argv)


@dataclass
class Job:
    id: str
    argv: list[str]
    started: str
    lines: list[str] = field(default_factory=list)
    finished: str | None = None
    returncode: int | None = None
    outcome: str = "running"
    message: str = ""
    cancelled: bool = False
    process: subprocess.Popen | None = None
    kind: str = ""
    note: str = ""
    exclusive: bool = False
    secrets: list[str] = field(default_factory=list, repr=False)

    @property
    def command(self) -> str:
        return shell_text(self.argv)

    @property
    def running(self) -> bool:
        return self.finished is None

    def to_dict(self, *, lines: bool = False, since: int = 0) -> dict[str, Any]:
        body = {
            "id": self.id,
            "argv": list(self.argv),
            "command": self.command,
            "kind": self.kind,
            "started": self.started,
            "finished": self.finished,
            "returncode": self.returncode,
            "outcome": self.outcome,
            "message": self.message,
            "running": self.running,
            "line_count": len(self.lines),
            "note": self.note,
            "log": str(history.history_dir() / history.LOGS_DIRNAME / f"{self.id}.log"),
        }
        if lines:
            body["lines"] = self.lines[since:]
            body["from"] = since
        return body


class Runner:
    def __init__(
        self,
        *,
        python: str = sys.executable,
        cwd: os.PathLike | str = PROJECT_ROOT,
        grace: float = 10.0,
    ):
        self.python = python
        self.cwd = str(cwd)
        # Seconds a cancelled command has to stop before its process group is killed.
        self.grace = grace
        self.jobs: dict[str, Job] = {}
        self.order: list[str] = []
        self.lock = threading.Lock()
        # Cancelled commands whose process group may still be alive.
        self.stopping: set[str] = set()

    # ------------------------------------------------------------------ queries

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def list(self, limit: int = 50) -> list[Job]:
        return [self.jobs[i] for i in reversed(self.order[-limit:])]

    def running(self) -> list[Job]:
        return [job for job in self.jobs.values() if job.running]

    def busy_with(self, argv: list[str]) -> Job | None:
        if not exclusive(argv):
            return None
        return next((job for job in self.running() if job.exclusive), None)

    # ------------------------------------------------------------------ start, cancel

    def start(self, argv: list[str], *, stdin_text: str | None = None, note: str = "") -> Job:
        argv = [str(part) for part in argv]
        if not argv:
            raise CommandError("no command given")
        if (other := self.busy_with(argv)) is not None:
            raise CommandError(
                f"`{other.command}` is still running; wait for it or cancel it first"
            )
        job_id = history.new_id() + "-" + secrets.token_hex(2)
        job = Job(
            id=job_id,
            argv=argv,
            started=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            kind=argv[0],
            note=note,
            exclusive=exclusive(argv),
        )
        environment = {
            **os.environ,
            # .env as it is now: a key saved since the app started reaches the command.
            **credentials.file_values(),
            history.COMMAND_ID_ENV: job_id,
            history.ORIGIN_ENV: "app",
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        if "APHIAM_HISTORY_DIR" not in environment:
            environment["APHIAM_HISTORY_DIR"] = str(history.history_dir())
        job.secrets = history.secret_values(environment)
        creation: dict[str, Any] = {}
        if os.name == "nt":  # pragma: no cover - Windows process groups
            creation["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            creation["start_new_session"] = True
        job.process = subprocess.Popen(
            [self.python, "-m", "aphiam.run.cli", *argv],
            cwd=self.cwd,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            **creation,
        )
        with self.lock:
            self.jobs[job_id] = job
            self.order.append(job_id)
        threading.Thread(target=self._feed, args=(job, stdin_text), daemon=True).start()
        threading.Thread(target=self._pump, args=(job,), daemon=True).start()
        return job

    @staticmethod
    def _feed(job: Job, stdin_text: str | None) -> None:
        process = job.process
        if process is None or process.stdin is None:
            return
        try:
            if stdin_text is not None:
                process.stdin.write((stdin_text.rstrip("\n") + "\n").encode("utf-8"))
                process.stdin.flush()
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                process.stdin.close()
            except OSError:
                pass

    def _pump(self, job: Job) -> None:
        process = job.process
        assert process is not None and process.stdout is not None
        for raw in iter(process.stdout.readline, b""):
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            with self.lock:
                if len(job.lines) < MAX_LINES:
                    job.lines.append(history.scrub(text, job.secrets))
                elif len(job.lines) == MAX_LINES:
                    job.lines.append("... (output truncated in the app; the log has it all)")
        process.wait()
        job.returncode = process.returncode
        self._settle(job)
        job.finished = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _settle(self, job: Job) -> None:
        """The outcome, from the engine's history line when it wrote one."""
        entry = None
        for _ in range(10):
            entry = history.find(job.id)
            if entry is not None and entry.outcome != "running":
                break
            time.sleep(0.05)
        if entry is not None and entry.outcome != "running":
            job.outcome, job.message = entry.outcome, entry.message
        elif job.cancelled or (job.returncode or 0) < 0:
            job.outcome, job.message = "cancelled", "cancelled from the app"
        elif job.returncode == 0:
            job.outcome = "ok"
        else:
            job.outcome = "failed"
            job.message = next(
                (line for line in reversed(job.lines) if line.strip()), f"exit {job.returncode}"
            )
        if job.cancelled and job.outcome != "cancelled":
            job.outcome, job.message = "cancelled", job.message or "cancelled from the app"

    def cancel(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise CommandError(f"no command {job_id}")
        if self._terminate(job):
            threading.Thread(target=self._force, args=(job, self.grace), daemon=True).start()
        return job

    def _terminate(self, job: Job) -> bool:
        """Send the command's process group one SIGTERM. False if there is nothing to send."""
        process = job.process
        # A reaped leader means the command has ended and only its outcome is pending.
        if not job.running or process is None or process.returncode is not None or job.cancelled:
            return False
        job.cancelled = True
        self.stopping.add(job.id)
        try:
            if os.name == "nt":  # pragma: no cover
                process.send_signal(getattr(signal, "CTRL_BREAK_EVENT", signal.SIGTERM))
            else:
                # The command started a new session, so its group id is its pid.
                os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass
        return True

    def _force(self, job: Job, grace: float) -> None:
        """Kill the process group if any of it is alive after ``grace`` seconds."""
        process = job.process
        try:
            if process is None:
                return
            if os.name == "nt":  # pragma: no cover
                try:
                    process.wait(timeout=grace)
                except subprocess.TimeoutExpired:
                    try:
                        process.kill()
                    except OSError:
                        pass
                return
            # The group outlives its leader while a grandchild runs, so poll the group.
            deadline = time.monotonic() + grace
            while time.monotonic() < deadline:
                try:
                    os.killpg(process.pid, 0)
                except OSError:
                    return
                time.sleep(0.05)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
        finally:
            self.stopping.discard(job.id)

    def wait(self, job_id: str, timeout: float = 60.0) -> Job:
        """For tests and scripts: block until the command ends."""
        job = self.jobs[job_id]
        deadline = time.monotonic() + timeout
        while job.running and time.monotonic() < deadline:
            time.sleep(0.05)
        return job

    def shutdown(self, grace: float = 2.0) -> None:
        """Stop every command before the app exits, killing what is left after ``grace``."""
        for job in self.running():
            self._terminate(job)
        deadline = time.monotonic() + grace
        for job_id in list(self.stopping):
            self._force(self.jobs[job_id], max(0.0, deadline - time.monotonic()))
