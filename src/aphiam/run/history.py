"""Every ``aphiam`` command, typed or run from the app, kept Stata-style in one history file.

``recording`` wraps a command. It appends a *start* line to ``.cache/history/commands.jsonl``
(when, the arguments, where it was run from, its log file), copies everything the command and
its subprocesses print into ``.cache/history/logs/<id>.log`` while still printing it, and
appends a *finish* line with the outcome (``ok``, ``failed``, ``cancelled``,
``in_development``) and how long it took. :func:`read` merges the two lines per command,
newest first. The app's History screen and ``aphiam history`` read it.

Credentials never reach the file. Arguments are redacted when they look like a secret, and so
is everything after ``keys ... set NAME``. The value of every environment variable whose name
ends in ``KEY``, ``TOKEN``, ``SECRET``, ``PASSWORD`` or ``PASS``, and each redacted argument, is
replaced by ``[redacted]`` in the log and the finish line, as typed and URL-encoded.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from typing import Any
from urllib.parse import quote, quote_plus

from aphiam.config.paths import HISTORY_DIR, PROJECT_ROOT

HISTORY_FILENAME = "commands.jsonl"
LOGS_DIRNAME = "logs"
OUTCOMES = ("running", "ok", "failed", "cancelled", "in_development")
# The app sets these so its commands carry its id and say where they came from.
COMMAND_ID_ENV = "APHIAM_COMMAND_ID"
ORIGIN_ENV = "APHIAM_COMMAND_ORIGIN"
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASS)$", re.IGNORECASE)
SECRET_ARGUMENT = re.compile(r"(?i)((?:key|token|secret|password|pass)\s*=\s*)\S+")
URL_CREDENTIAL = re.compile(r"://[^/\s:@]+:[^/\s@]+@")
REDACTED = "[redacted]"


@dataclass
class Entry:
    """One command in the history, as the app and ``aphiam history`` show it."""

    id: str
    started: str
    argv: list[str]
    origin: str
    log: str
    outcome: str = "running"
    message: str = ""
    finished: str | None = None
    seconds: float | None = None
    pid: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def command(self) -> str:
        return "aphiam " + " ".join(_quote(part) for part in self.argv)

    @property
    def log_path(self) -> Path:
        return Path(self.log) if Path(self.log).is_absolute() else history_dir() / self.log

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "started": self.started,
            "argv": list(self.argv),
            "command": self.command,
            "origin": self.origin,
            "outcome": self.outcome,
            "message": self.message,
            "finished": self.finished,
            "seconds": self.seconds,
            "log": str(self.log_path),
            **self.extra,
        }


def history_dir() -> Path:
    return Path(os.environ.get("APHIAM_HISTORY_DIR") or HISTORY_DIR)


def history_file() -> Path:
    return history_dir() / HISTORY_FILENAME


def new_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _quote(part: str) -> str:
    return part if re.fullmatch(r"[\w./:=@,+-]+", part) else json.dumps(part)


def redact_argv(argv: list[str]) -> list[str]:
    lowered = [part.lower() for part in argv]
    if lowered[:1] == ["keys"] and "set" in lowered:
        # A value typed after the key's name, by mistake, is hidden too, as is one after a
        # misspelled SET, which the record keeps before the command line is checked.
        cut = lowered.index("set") + 2
        argv = argv[:cut] + [REDACTED] * len(argv[cut:])
        # So is the value of a pasted NAME=VALUE line.
        if len(argv) >= cut and "=" in argv[cut - 1]:
            argv[cut - 1] = argv[cut - 1].partition("=")[0] + "=" + REDACTED
    out = []
    for part in argv:
        part = SECRET_ARGUMENT.sub(lambda m: m.group(1) + REDACTED, part)
        out.append(URL_CREDENTIAL.sub(f"://{REDACTED}@", part))
    return out


def secret_values(environment: dict[str, str] | None = None) -> list[str]:
    """The values of the credentials in the environment, to scrub from a log."""
    environment = os.environ if environment is None else environment
    return [
        value
        for name, value in environment.items()
        if SECRET_NAME.search(name) and len(value.strip()) >= 6
    ]


def _pattern(values: tuple[str, ...]) -> str:
    """A regex for each value as typed and URL-encoded, longest first.

    Values shorter than six characters are left alone.
    """
    forms = {
        form
        for value in values
        if len(value.strip()) >= 6
        for form in (value, quote(value), quote(value, safe=""), quote_plus(value))
    }
    return "|".join(_escape(form) for form in sorted(forms, key=len, reverse=True))


def _escape(form: str) -> str:
    """``form`` as a regex whose percent escapes match in upper or lower case."""
    parts = re.split(r"(%[0-9A-F]{2})", form)
    return "".join(
        "%(?i:" + part[1:] + ")" if index % 2 else re.escape(part)
        for index, part in enumerate(parts)
    )


@lru_cache(maxsize=16)
def _compiled(values: tuple[str, ...]) -> re.Pattern[str] | None:
    source = _pattern(values)
    return re.compile(source) if source else None


def scrub(text: str, values: list[str]) -> str:
    """``text`` with each of ``values`` replaced by ``[redacted]``."""
    pattern = _compiled(tuple(values))
    return pattern.sub(REDACTED, text) if pattern else text


def _backed_by(stream, descriptor: int) -> bool:
    try:
        return stream.fileno() == descriptor
    except (AttributeError, OSError, ValueError):
        return False


def _append(record: dict[str, Any]) -> None:
    path = history_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


class _StreamTee:
    """A ``sys.stdout`` that is not backed by file descriptor 1 (a test harness, say)."""

    def __init__(self, stream, tee: _Tee) -> None:
        self.stream = stream
        self.tee = tee

    def write(self, text: str) -> int:
        self.tee.log_text(text)
        return self.stream.write(text)

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


class _Tee:
    """Copy file descriptors 1 and 2 into a log while they still reach the terminal."""

    def __init__(self, log_path: Path, secrets_to_scrub: list[str]) -> None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = log_path
        self.log = log_path.open("ab")
        source = _pattern(tuple(secrets_to_scrub))
        self.secrets = re.compile(source.encode()) if source else None
        self.lock = threading.Lock()
        sys.stdout.flush()
        sys.stderr.flush()
        self.saved_stdout = os.dup(1)
        self.saved_stderr = os.dup(2)
        read_end, write_end = os.pipe()
        self.read_end = read_end
        os.dup2(write_end, 1)
        os.dup2(write_end, 2)
        os.close(write_end)
        self.pending = b""
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()
        # Streams that do not reach the descriptors (replaced by a harness) are wrapped.
        self.replaced: list[tuple[str, object]] = []
        for name, descriptor in (("stdout", 1), ("stderr", 2)):
            stream = getattr(sys, name)
            if not _backed_by(stream, descriptor):
                self.replaced.append((name, stream))
                setattr(sys, name, _StreamTee(stream, self))

    def log_text(self, text: str) -> None:
        with self.lock:
            self._write(text.encode("utf-8", errors="replace"))

    def _scrub(self, chunk: bytes) -> bytes:
        return self.secrets.sub(REDACTED.encode(), chunk) if self.secrets else chunk

    def _write(self, chunk: bytes, *, final: bool = False) -> None:
        """Scrub whole lines, so a key split across two reads is still caught."""
        data = self.pending + chunk
        if final:
            text, self.pending = data, b""
        else:
            cut = max(data.rfind(b"\n"), data.rfind(b"\r"))
            if cut < 0 and len(data) < 65536:
                self.pending = data
                return
            text, self.pending = (data[: cut + 1], data[cut + 1 :]) if cut >= 0 else (data, b"")
        if text:
            self.log.write(self._scrub(text))
            self.log.flush()

    def _pump(self) -> None:
        while True:
            try:
                chunk = os.read(self.read_end, 65536)
            except OSError:
                break
            if not chunk:
                break
            try:
                os.write(self.saved_stdout, chunk)
            except OSError:
                pass
            with self.lock:
                self._write(chunk)
        with self.lock:
            self._write(b"", final=True)

    def close(self) -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        for name, stream in self.replaced:
            setattr(sys, name, stream)
        os.dup2(self.saved_stdout, 1)
        os.dup2(self.saved_stderr, 2)
        self.thread.join(timeout=5)
        for descriptor in (self.read_end, self.saved_stdout, self.saved_stderr):
            try:
                os.close(descriptor)
            except OSError:
                pass
        self.log.close()

    def note(self, text: str) -> None:
        """Write a line to the log only, after the descriptors are restored."""
        with self.path.open("ab") as handle:
            handle.write(self._scrub(text.encode()) + b"\n")


@contextmanager
def recording(argv: list[str], *, origin: str | None = None) -> Iterator[Entry]:
    """Record one command: its start line, its output, and its outcome."""
    command_id = os.environ.get(COMMAND_ID_ENV) or new_id()
    origin = origin or os.environ.get(ORIGIN_ENV) or "terminal"
    log_name = f"{LOGS_DIRNAME}/{command_id}.log"
    entry = Entry(
        id=command_id,
        started=_now(),
        argv=redact_argv(list(argv)),
        origin=origin,
        log=log_name,
        pid=os.getpid(),
    )
    _append(
        {
            "id": entry.id,
            "event": "start",
            "time": entry.started,
            "argv": entry.argv,
            "origin": origin,
            "cwd": os.getcwd(),
            "project": str(PROJECT_ROOT),
            "log": log_name,
            "pid": entry.pid,
        }
    )
    # What redaction hid is scrubbed too, as argparse may print it back.
    hidden = [
        form
        for part, shown in zip(argv, entry.argv)
        if part != shown
        for form in (part, part.partition("=")[2])
    ]
    to_scrub = secret_values() + hidden
    tee = _Tee(entry.log_path, to_scrub)
    started = time.monotonic()
    outcome, message = "ok", ""
    try:
        yield entry
    except SystemExit as error:
        code = error.code
        if code not in (None, 0):
            message = str(code) if not isinstance(code, int) else f"exit status {code}"
            if message == "cancelled":
                outcome = "cancelled"
            elif message.startswith("in development"):
                outcome = "in_development"
            else:
                outcome = "failed"
        raise
    except KeyboardInterrupt:
        outcome, message = "cancelled", "interrupted"
        raise
    except BaseException as error:  # noqa: BLE001 - recorded, then re-raised
        outcome, message = "failed", f"{type(error).__name__}: {error}"
        raise
    finally:
        message = scrub(message, to_scrub)
        seconds = round(time.monotonic() - started, 3)
        tee.close()
        if message:
            tee.note(message)
        entry.outcome, entry.message, entry.seconds, entry.finished = (
            outcome,
            message,
            seconds,
            _now(),
        )
        _append(
            {
                "id": entry.id,
                "event": "finish",
                "time": entry.finished,
                "outcome": outcome,
                "message": message,
                "seconds": seconds,
            }
        )


def read(limit: int | None = None) -> list[Entry]:
    """Every recorded command, newest first. A command without a finish line is running."""
    path = history_file()
    if not path.is_file():
        return []
    entries: dict[str, Entry] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        command_id = str(record.get("id", ""))
        if record.get("event") == "start":
            entries[command_id] = Entry(
                id=command_id,
                started=str(record.get("time", "")),
                argv=[str(part) for part in record.get("argv", [])],
                origin=str(record.get("origin", "terminal")),
                log=str(record.get("log", f"{LOGS_DIRNAME}/{command_id}.log")),
                pid=record.get("pid"),
            )
        elif record.get("event") == "finish" and command_id in entries:
            entry = entries[command_id]
            entry.outcome = str(record.get("outcome", "ok"))
            entry.message = str(record.get("message", ""))
            entry.finished = record.get("time")
            entry.seconds = record.get("seconds")
    ordered = list(reversed(entries.values()))  # start order, newest first
    for entry in ordered:
        if entry.outcome == "running" and not _alive(entry.pid):
            entry.outcome, entry.message = "cancelled", "the process is gone"
    return ordered[:limit] if limit else ordered


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True
    return True


def find(command_id: str) -> Entry | None:
    return next((entry for entry in read() if entry.id == command_id), None)


def print_history(limit: int | None = None) -> None:
    for entry in reversed(read(limit)):
        when = entry.started.replace("T", " ").replace("+00:00", "Z")
        took = f" ({entry.seconds:.0f}s)" if entry.seconds is not None else ""
        print(f"{when}  {entry.outcome:<14} {entry.command}{took}")
