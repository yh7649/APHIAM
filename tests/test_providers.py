from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest
import yaml

from aphiam.inmap import jobs
from aphiam.run import providers
from aphiam.run.providers import Provider, ProviderError, load_region
from aphiam.run.steps import require_reference

PIN = "a" * 40


def _config(tmp_path: Path, **emissions: object) -> Path:
    entry = {
        "package": "fake-emissions",
        "source": f"git+https://example.org/fake.git@{PIN}",
        "commit": PIN,
        "command": ["fake", "build", "--output-dir", "{output_dir}"],
        "home_env": "FAKE_HOME",
        "schema": "aphiam/emissions-bundle/2",
    } | emissions
    path = tmp_path / "fake.yaml"
    path.write_text(yaml.safe_dump({"region": "fake", "providers": {"emissions": entry}}))
    return path


def test_packaged_korea_config_pins_all_three_data_packages() -> None:
    region = load_region("korea")
    schemas = {role: provider.schema for role, provider in region.providers.items()}
    assert schemas == {
        "emissions": jobs.EMISSIONS_BUNDLE_SCHEMA,
        "health": "aphiam/health-baseline/1",
        "air_quality": "aphiam/airquality-obs/2",
    }
    for provider in region.providers.values():
        assert provider.commit != providers.PLACEHOLDER_COMMIT
        assert provider.source.endswith(provider.commit)
    assert "{activity_dir}" in region.provider("emissions").command
    # The KEPCO plug-in is listed, and capss_only keeps it from changing any factor (aphiam-R3).
    plugins = region.provider("emissions").plugins
    assert [p.package for p in plugins] == ["nzk-emissions-kepco"]
    assert plugins[0].source.endswith(plugins[0].commit)
    command = region.provider("emissions").command
    assert command[command.index("--power-factors") + 1] == "capss_only"
    # aphiam-R5: the package builds each scenario's own years, so the command names none.
    assert "--years" not in command
    assert region.settings["gcam"]["region"] == "South Korea"
    # aphiam-R5 (korea-years-2021-on-five-year-steps): 2015 is left out, and 2100 is the
    # latest a scenario can run to.
    assert region.settings["gcam"]["years"] == [2021, *range(2025, 2101, 5)]
    assert region.settings["run"]["reference_scenario"] == "ref"
    assert region.settings["health"]["population"] == "gcam"
    assert region.settings["inmap"] == "global_inmap"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"commit": "abc123"}, "40-character"),
        ({"source": "git+https://example.org/fake.git@main"}, "end with @<commit>"),
        ({"command": ["fake", "build"]}, "output_dir"),
        ({"schema": ""}, "missing"),
    ],
)
def test_region_config_rejects_unpinned_or_incomplete_providers(
    tmp_path: Path, change: dict[str, object], message: str
) -> None:
    with pytest.raises(ProviderError, match=message):
        load_region(_config(tmp_path, **change))


def test_requirement_installs_the_pin_or_a_local_checkout(tmp_path: Path) -> None:
    provider = load_region(_config(tmp_path, extras=["spatial"])).provider("emissions")
    assert provider.requirement() == [f"fake-emissions[spatial] @ {provider.source}"]
    assert provider.requirement(str(tmp_path)) == ["-e", f"{tmp_path.resolve()}[spatial]"]


def _provider_writing(tmp_path: Path, manifest: dict[str, object]) -> Provider:
    script = tmp_path / "fake_provider.py"
    script.write_text(
        "import json, os, sys\n"
        "out = sys.argv[sys.argv.index('--output-dir') + 1]\n"
        f"body = {manifest!r}\n"
        "body['home'] = os.environ['FAKE_HOME']\n"
        "body['env'] = {k: os.environ.get(k) for k in ('OTHER_KEY', 'SOME_SETTING')}\n"
        "open(os.path.join(out, 'manifest.json'), 'w').write(json.dumps(body))\n"
    )
    command = [sys.executable, str(script), "--output-dir", "{output_dir}"]
    return load_region(_config(tmp_path, command=command)).provider("emissions")


def test_run_checks_schema_and_pin_and_records_the_producer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    producer = {"package": "fake-emissions", "version": "1", "commit": PIN}
    provider = _provider_writing(
        tmp_path, {"schema": "aphiam/emissions-bundle/2", "producer": producer, "jobs": []}
    )
    manifest = providers.run(provider, output_dir=tmp_path / "out", workspace=tmp_path / "ws")
    assert manifest["home"] == str(tmp_path / "ws")

    region = load_region(_config(tmp_path))
    record = json.loads(providers.record(tmp_path / "run", region, provider, manifest).read_text())
    entry = record["providers"]["emissions"]
    assert entry["producer"] == producer and entry["matches_pin"]
    assert record["region_config_sha256"] == providers.config_digest(region.path)


def test_each_key_reaches_only_the_package_that_declares_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    monkeypatch.setenv("OTHER_KEY", "secret")
    monkeypatch.setenv("SOME_SETTING", "/inputs")
    producer = {"package": "fake-emissions", "version": "1", "commit": PIN}
    provider = _provider_writing(
        tmp_path, {"schema": "aphiam/emissions-bundle/2", "producer": producer, "jobs": []}
    )
    manifest = providers.run(
        provider, output_dir=tmp_path / "out", workspace=tmp_path / "ws", withhold={"OTHER_KEY"}
    )
    assert manifest["env"] == {"OTHER_KEY": None, "SOME_SETTING": "/inputs"}

    health = {
        "package": "fake-health",
        "source": f"git+https://example.org/health.git@{PIN}",
        "commit": PIN,
        "command": ["fake-health", "build", "--output-dir", "{output_dir}"],
        "home_env": "HEALTH_HOME",
        "schema": "aphiam/health-baseline/1",
        "credentials": [{"env": "OTHER_KEY", "description": "the health package's key"}],
    }
    config = yaml.safe_load(_config(tmp_path).read_text())
    config["providers"]["health"] = health
    path = tmp_path / "two.yaml"
    path.write_text(yaml.safe_dump(config))
    region = load_region(path)
    assert providers.withheld_credentials(region, region.provider("emissions")) == {"OTHER_KEY"}
    assert providers.withheld_credentials(region, region.provider("health")) == set()


def test_a_failing_package_reports_plainly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    command = [sys.executable, "-c", "import sys; sys.exit(3)", "{output_dir}"]
    provider = load_region(_config(tmp_path, command=command)).provider("emissions")
    with pytest.raises(ProviderError, match=r"fake-emissions stopped \(exit code 3\)"):
        providers.run(provider, output_dir=tmp_path / "out", workspace=tmp_path / "ws")


def test_run_refuses_a_wrong_schema_or_an_unpinned_producer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    wrong_schema = _provider_writing(tmp_path, {"schema": "other/1", "producer": {"commit": PIN}})
    with pytest.raises(ProviderError, match="schema"):
        providers.run(wrong_schema, output_dir=tmp_path / "a", workspace=tmp_path / "ws")
    other_commit = {"schema": "aphiam/emissions-bundle/2", "producer": {"commit": "b" * 40}}
    unpinned = _provider_writing(tmp_path, other_commit)
    with pytest.raises(ProviderError, match="pins"):
        providers.run(unpinned, output_dir=tmp_path / "b", workspace=tmp_path / "ws")
    providers.run(
        unpinned, output_dir=tmp_path / "c", workspace=tmp_path / "ws", allow_unpinned=True
    )


def test_a_build_with_uncommitted_changes_is_accepted_with_a_warning_and_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    producer = {"commit": PIN, "uncommitted_changes": True}
    dirty = _provider_writing(
        tmp_path, {"schema": "aphiam/emissions-bundle/2", "producer": producer, "jobs": []}
    )
    manifest = providers.run(dirty, output_dir=tmp_path / "d", workspace=tmp_path / "ws")
    assert "with uncommitted changes" in capsys.readouterr().out
    region = load_region(_config(tmp_path))
    record = json.loads(providers.record(tmp_path / "run", region, dirty, manifest).read_text())
    entry = record["providers"]["emissions"]
    assert entry["matches_pin"] and entry["uncommitted_changes"] is True
    assert entry["command"] == list(dirty.command) and entry["plugins"] == []


def test_installed_copy_must_match_the_pin_before_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": "b" * 40})
    provider = _provider_writing(tmp_path, {"schema": "aphiam/emissions-bundle/2"})
    with pytest.raises(ProviderError, match="aphiam install"):
        providers.run(provider, output_dir=tmp_path / "out", workspace=tmp_path / "ws")


def _bundle(tmp_path: Path, schema: str) -> Path:
    bundle = tmp_path / "emissions"
    bundle.mkdir(parents=True)
    jobs = [{"scenario": "ref", "year": 2021, "emission_inputs": "ref/2021/emission_inputs.json"}]
    (bundle / "manifest.json").write_text(json.dumps({"schema": schema, "jobs": jobs}))
    return bundle


def test_inmap_runner_reads_provider_bundles(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, jobs.EMISSIONS_BUNDLE_SCHEMA)
    manifest = jobs._load_bundle_manifest(bundle)
    assert manifest["jobs"][0]["scenario"] == "ref"
    with pytest.raises(ValueError, match="schema"):
        jobs._load_bundle_manifest(_bundle(tmp_path / "x", "other/1"))


def test_missing_reference_scenario_stops_before_inmap(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _bundle(run_dir, jobs.EMISSIONS_BUNDLE_SCHEMA)
    require_reference(run_dir, "ref")
    with pytest.raises(ProviderError, match="choose another reference"):
        require_reference(run_dir, "baseline")


def test_install_reinstalls_a_copy_left_at_an_old_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = load_region(_config(tmp_path)).provider("emissions")
    commands: list[list[str]] = []
    monkeypatch.setattr(
        providers.subprocess, "run", lambda command, check, env=None: commands.append(command)
    )
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": "b" * 40})
    providers.install(provider)
    assert "--force-reinstall" in commands[0] and "--no-deps" in commands[0]
    assert "--force-reinstall" not in commands[1]

    commands.clear()
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": PIN})
    providers.install(provider)
    assert len(commands) == 1


def test_plugins_install_after_the_package_and_are_skipped_when_they_cannot_be(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = {"package": "fake-plugin", "source": f"git+https://example.org/p.git@{PIN}"}
    provider = load_region(_config(tmp_path, plugins=[plugin | {"commit": PIN}])).provider(
        "emissions"
    )
    assert provider.plugins == (providers.Plugin("fake-plugin", plugin["source"], PIN),)
    monkeypatch.setattr(providers, "installed_producer", lambda package: {"commit": None})

    def no_access(command, check, env=None):
        if "fake-plugin" in command[-1]:
            assert env["GIT_TERMINAL_PROMPT"] == "0"
            raise providers.subprocess.CalledProcessError(128, command)

    monkeypatch.setattr(providers.subprocess, "run", no_access)
    providers.install(provider)  # the package installs, but the plug-in is skipped

    with pytest.raises(ProviderError, match="end with @<commit>"):
        load_region(_config(tmp_path, plugins=[plugin | {"commit": "b" * 40}]))


def test_a_placeholder_pin_stops_the_install(tmp_path: Path) -> None:
    zeros = providers.PLACEHOLDER_COMMIT
    config = _config(tmp_path, source=f"git+https://example.org/fake.git@{zeros}", commit=zeros)
    with pytest.raises(ProviderError, match="placeholder"):
        providers.install(load_region(config).provider("emissions"))
