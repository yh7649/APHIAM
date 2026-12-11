from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from aphiam.run import cli, history


def test_every_command_is_recorded_with_its_output_and_outcome(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no region config"):
        cli.main(["check", "--region", "atlantis"])
    entries = history.read()
    assert len(entries) == 1
    entry = entries[0]
    assert entry.argv == ["check", "--region", "atlantis"]
    assert entry.command == "aphiam check --region atlantis"
    assert entry.outcome == "failed" and "no region config" in entry.message
    assert entry.origin == "terminal" and entry.seconds is not None
    assert "no region config" in entry.log_path.read_text()

    cli.main(["history", "--limit", "5"])
    assert history.read()[0].outcome == "ok"
    assert history.read()[0].command == "aphiam history --limit 5"


def test_the_app_itself_is_not_recorded() -> None:
    with pytest.raises(SystemExit):
        cli.main(["app", "--help"])
    assert history.read() == []


def test_in_development_is_its_own_outcome(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["analysis", "sensitivity", "--run-dir", str(tmp_path)])
    assert history.read()[0].outcome == "in_development"


def test_subprocess_output_reaches_the_log_and_secrets_do_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "hunter2secret")
    monkeypatch.setenv("APHIAM_COMMAND_ID", "fixed-id")
    monkeypatch.setenv("APHIAM_COMMAND_ORIGIN", "app")
    with history.recording(["demo", "--token=abc", "x"], origin=None) as entry:
        print("from python")
        subprocess.run([sys.executable, "-c", "print('from a child, key hunter2secret')"])
    text = entry.log_path.read_text()
    assert "from python" in text and "from a child" in text
    assert "hunter2secret" not in text and "[redacted]" in text
    recorded = history.find("fixed-id")
    assert recorded is not None and recorded.origin == "app"
    assert recorded.argv == ["demo", "--token=[redacted]", "x"]
    lines = [json.loads(line) for line in history.history_file().read_text().splitlines()]
    assert [line["event"] for line in lines] == ["start", "finish"]
    assert os.environ.get("FAKE_API_KEY") == "hunter2secret"  # only the log is scrubbed


def test_a_command_whose_process_is_gone_reads_as_cancelled() -> None:
    history._append(
        {
            "id": "lost",
            "event": "start",
            "time": "2026-01-01T00:00:00+00:00",
            "argv": ["run", "all"],
            "origin": "app",
            "log": "logs/lost.log",
            "pid": 2**22 - 1,
        }
    )
    entry = history.read()[0]
    assert entry.outcome == "cancelled" and entry.message
