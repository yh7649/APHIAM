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


def test_a_value_typed_after_keys_set_is_hidden_from_history_and_log() -> None:
    assert history.redact_argv(
        ["keys", "--region", "r.yaml", "set", "A_API_KEY", "TESTKEY-123"]
    ) == [
        "keys",
        "--region",
        "r.yaml",
        "set",
        "A_API_KEY",
        "[redacted]",
    ]
    # Misspelled in a terminal, the command is recorded before argparse refuses it.
    assert history.redact_argv(["keys", "SET", "A_API_KEY", "TESTKEY-123"]) == [
        "keys",
        "SET",
        "A_API_KEY",
        "[redacted]",
    ]
    with pytest.raises(SystemExit):
        cli.main(["keys", "--json", "set", "FOO_API_KEY", "TESTKEY-123"])
    entry = history.read()[0]
    assert entry.argv == ["keys", "--json", "set", "FOO_API_KEY", "[redacted]"]
    assert "TESTKEY-123" not in history.history_file().read_text()
    log = entry.log_path.read_text()
    assert "unrecognized arguments" in log and "TESTKEY-123" not in log


def test_a_pasted_name_and_value_after_keys_set_is_hidden() -> None:
    with pytest.raises(SystemExit):
        with history.recording(["keys", "set", "KOSIS_ID=TESTKEY-abc123"]) as entry:
            print("got TESTKEY-abc123")
            raise SystemExit("error: KOSIS_ID=TESTKEY-abc123 is not a key")
    assert history.read()[0].argv == ["keys", "set", "KOSIS_ID=[redacted]"]
    assert "TESTKEY" not in history.history_file().read_text()
    assert "TESTKEY" not in entry.log_path.read_text()


def test_keys_are_scrubbed_when_url_encoded_or_named_like_servicekey(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_GO_KR_API_KEY", "TESTKEY+123/datago==")
    monkeypatch.setenv("AIRKOREA_SERVICEKEY", "TESTKEY-servicekey-777")
    monkeypatch.setenv("CLUSTER_LOGIN", "someone@cluster.example")
    assert "someone@cluster.example" not in history.secret_values()
    # Each way a URL may carry the key: quote(safe=""), quote() which keeps "/", lower case.
    text = "a=TESTKEY%2B123%2Fdatago%3D%3D b=TESTKEY%2B123/datago%3D%3D c=TESTKEY%2b123%2fdatago%3d%3d"
    assert "TESTKEY" not in history.scrub(text, history.secret_values())
    with pytest.raises(SystemExit):
        with history.recording(["check"]) as entry:
            print("url ?serviceKey=TESTKEY%2B123%2Fdatago%3D%3D")
            print("plus TESTKEY%2B123%2Fdatago%3D%3D and raw TESTKEY-servicekey-777")
            print("slash TESTKEY%2B123/datago%3D%3D lower TESTKEY%2b123%2fdatago%3d%3d")
            raise SystemExit("error: GET https://x/?k=TESTKEY%2B123%2Fdatago%3D%3D failed")
    assert "TESTKEY" not in entry.log_path.read_text()
    assert "TESTKEY" not in history.history_file().read_text()


def test_a_cancelled_command_is_recorded_as_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(args) -> None:  # noqa: ARG001
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_dispatch", interrupted)
    with pytest.raises(SystemExit, match="cancelled"):
        cli.main(["history"])
    assert history.read()[0].outcome == "cancelled"
