from __future__ import annotations

import io
import os
from pathlib import Path
import stat

from dotenv import dotenv_values
import pytest
import yaml

from aphiam.app import state
from aphiam.run import cli, credentials
from aphiam.run.providers import ProviderError, load_region

PIN = "a" * 40


def _region(tmp_path: Path, **entry: object) -> Path:
    health = {
        "package": "fake-health",
        "source": f"git+https://example.org/fake.git@{PIN}",
        "commit": PIN,
        "command": ["fake", "build", "--output-dir", "{output_dir}"],
        "home_env": "FAKE_HOME",
        "schema": "aphiam/health-baseline/1",
        "credentials": [
            {"env": "FAKE_API_KEY", "description": "a fake key", "url": "https://x.example"}
        ],
    } | entry
    path = tmp_path / "fake.yaml"
    path.write_text(yaml.safe_dump({"region": "fake", "providers": {"health": health}}))
    return path


def test_region_config_lists_credentials_and_check_reports_missing_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.delenv("FAKE_API_KEY", raising=False)
    region = load_region(_region(tmp_path))
    provider = region.provider("health")
    assert [c.env for c in provider.credentials] == ["FAKE_API_KEY"]
    assert credentials.status(region)[0] == {
        "env": "FAKE_API_KEY",
        "description": "a fake key",
        "url": "https://x.example",
        "role": "health",
        "package": "fake-health",
        "set": False,
    }
    cli.main(["check", "--region", str(region.path)])
    assert "missing FAKE_API_KEY" in capsys.readouterr().out
    cli.main(["keys", "--region", str(region.path)])
    assert "MISSING" in capsys.readouterr().out


def test_bad_credential_names_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="KOSIS_API_KEY"):
        load_region(_region(tmp_path, credentials=["lower case"]))


def test_store_writes_env_and_never_prints_the_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("# keys\nFAKE_API_KEY=\nOTHER=1\n")
    monkeypatch.delenv("FAKE_API_KEY", raising=False)
    credentials.store("FAKE_API_KEY", "s3cret-value", env_file)
    assert env_file.read_text() == "# keys\nFAKE_API_KEY='s3cret-value'\nOTHER=1\n"
    assert credentials.Credential("FAKE_API_KEY").is_set()

    monkeypatch.setenv("APHIAM_ENV_FILE", str(env_file))
    monkeypatch.setattr("sys.stdin", io.StringIO("another-value\n"))
    cli.main(["keys", "--region", str(_region(tmp_path)), "set", "FAKE_API_KEY"])
    out = capsys.readouterr().out
    assert "saved" in out and "another-value" not in out
    assert "FAKE_API_KEY='another-value'" in env_file.read_text()
    with pytest.raises(credentials.CredentialError):
        credentials.store("bad name", "x", env_file)


def test_require_asks_in_a_terminal_and_explains_otherwise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("FAKE_API_KEY", raising=False)
    provider = load_region(_region(tmp_path)).provider("health")
    with pytest.raises(credentials.CredentialError, match="aphiam keys set FAKE_API_KEY"):
        credentials.require(provider, env_file=tmp_path / ".env", stream=io.StringIO(""))

    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr(credentials.getpass, "getpass", lambda prompt: "typed-value")
    credentials.require(provider, env_file=tmp_path / ".env", stream=Terminal())
    assert "FAKE_API_KEY='typed-value'" in (tmp_path / ".env").read_text()
    assert not credentials.missing(provider)


def test_a_key_saved_by_another_command_counts_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The app's server loaded .env when it started, but a key saved later must still count.
    monkeypatch.delenv("FAKE_LATE_KEY", raising=False)
    key = credentials.Credential("FAKE_LATE_KEY")
    assert not key.is_set()
    (tmp_path / ".env").write_text("FAKE_LATE_KEY=abc123\n", encoding="utf-8")
    assert key.is_set()
    assert credentials.file_values() == {"FAKE_LATE_KEY": "abc123"}


def test_a_stored_key_reads_back_exactly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "")  # restored after the test, as store sets it
    env_file = tmp_path / ".env"
    for value in ("TESTKEY-ab #cd", '"TESTKEY-quoted', "TEST'KEY-123", "TESTKEY+123/datago=="):
        credentials.store("FAKE_API_KEY", value, env_file)
        assert dotenv_values(env_file)["FAKE_API_KEY"] == value
        assert credentials.file_values()["FAKE_API_KEY"] == value
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


@pytest.mark.parametrize("value", ["TESTKEY-${HOME}-x", "TESTKEY\\123", "TESTKEY-1\x00x"])
def test_a_key_dotenv_would_read_back_wrong_is_refused(value: str, tmp_path: Path) -> None:
    with pytest.raises(credentials.CredentialError, match="cannot be stored"):
        credentials.store("FAKE_API_KEY", value, tmp_path / ".env")
    assert not (tmp_path / ".env").exists()


def test_only_the_keys_the_region_uses_can_be_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = str(_region(tmp_path))
    for name in ("PYTHONPATH", "APHIAM_ENV_FILE", "OTHER_API_KEY"):
        monkeypatch.setattr("sys.stdin", io.StringIO("TESTKEY-123\n"))
        with pytest.raises(SystemExit, match="not a key"):
            cli.main(["keys", "--region", config, "set", name])
    assert not (tmp_path / ".env").exists()


def test_env_never_passes_on_names_that_steer_later_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "FAKE_API_KEY"}}
    monkeypatch.setattr(os, "environ", environment)
    steering = (
        "PYTHONPATH PYTHONSTARTUP PATH HOME LD_PRELOAD DYLD_INSERT_LIBRARIES APHIAM_ENV_FILE "
        "APHIAM_HISTORY_DIR JAVA_TOOL_OPTIONS PIP_INDEX_URL GIT_CONFIG_COUNT RSYNC_RSH BASH_ENV"
    ).split()
    (tmp_path / ".env").write_text(
        "".join(f"{name}=/x\n" for name in steering)
        + "FAKE_NUL_KEY='a\x00b'\nFAKE_API_KEY=TESTKEY-123\n",
        encoding="utf-8",
    )
    assert credentials.file_values() == {"FAKE_API_KEY": "TESTKEY-123"}
    cli.main(["history", "--limit", "1"])
    assert "PYTHONPATH" not in environment and environment["FAKE_API_KEY"] == "TESTKEY-123"
    with pytest.raises(credentials.CredentialError, match="change how commands run"):
        credentials.store("PYTHONPATH", "/x", tmp_path / ".env")


def test_a_name_that_steers_commands_cannot_be_a_credential(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="PYTHONANYWHERE_TOKEN would change how commands"):
        load_region(_region(tmp_path, credentials=["PYTHONANYWHERE_TOKEN"]))


def test_a_credential_needs_a_name_whose_value_the_logs_hide(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="name KOSIS_ID so it ends in KEY"):
        load_region(_region(tmp_path, credentials=["KOSIS_ID"]))


def test_the_results_file_route_never_serves_a_hidden_file(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("FAKE_API_KEY=TESTKEY-123\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("x", encoding="utf-8")
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "deaths.csv").write_text("x", encoding="utf-8")
    (tmp_path / "tables" / "leak.csv").symlink_to(tmp_path / ".env")
    assert state.safe_file(tmp_path, "tables/deaths.csv").name == "deaths.csv"
    hidden = (".env", "./.env", "tables/../.env", ".git/config", str(tmp_path / ".env"))
    for path in (*hidden, "tables/leak.csv"):
        with pytest.raises(FileNotFoundError):
            state.safe_file(tmp_path, path)
