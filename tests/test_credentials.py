from __future__ import annotations

import io
from pathlib import Path

import pytest
import yaml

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
    assert env_file.read_text() == "# keys\nFAKE_API_KEY=s3cret-value\nOTHER=1\n"
    assert credentials.Credential("FAKE_API_KEY").is_set()

    monkeypatch.setenv("APHIAM_ENV_FILE", str(env_file))
    monkeypatch.setattr("sys.stdin", io.StringIO("another-value\n"))
    cli.main(["keys", "set", "FAKE_API_KEY"])
    out = capsys.readouterr().out
    assert "saved" in out and "another-value" not in out
    assert "FAKE_API_KEY=another-value" in env_file.read_text()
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
    assert "FAKE_API_KEY=typed-value" in (tmp_path / ".env").read_text()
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
