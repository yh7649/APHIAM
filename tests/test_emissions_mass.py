"""Where a run's emission masses come from: the region's package, or GCAM itself."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aphiam.run import cli
from aphiam.run import steps as run
from aphiam.run.providers import Provider, ProviderError, Region, load_region

COMMIT = "a" * 40


def _region(tmp_path: Path, *, gcam_mass_args: tuple[str, ...] = (), mass: str | None = None):
    provider = Provider(
        role="emissions",
        package="pkg",
        source=f"git+https://example.org/pkg.git@{COMMIT}",
        commit=COMMIT,
        command=("pkg", "build", "--activity", "{activity_dir}", "--output-dir", "{output_dir}"),
        home_env="PKG_HOME",
        schema="aphiam/emissions-bundle/2",
        gcam_mass_args=gcam_mass_args,
    )
    settings = {"emissions": {"mass": mass}} if mass else {}
    return Region("r", "Region", tmp_path / "r.yaml", {"emissions": provider}, settings)


def _activity(
    run_dir: Path, *, with_emissions: bool, rows: int = 5, years_missing: tuple[int, ...] = ()
) -> None:
    """One scenario, ref, that runs to 2050 of the listed 2021, 2050 and 2100."""
    folder = run_dir / "activity"
    folder.mkdir(parents=True)
    scenario = {"label": "ref", "table": "ref.csv", "years_missing": [2100]}
    if with_emissions:
        scenario["emissions_table"] = "ref.emissions.csv"
        scenario["emissions_rows"] = rows
        scenario["emissions_years_missing"] = [*years_missing, 2100]
    manifest = {"years": [2021, 2050, 2100], "scenarios": [scenario]}
    (folder / "manifest.json").write_text(json.dumps(manifest), "utf-8")


def test_the_package_supplies_the_masses_unless_asked_otherwise(tmp_path: Path) -> None:
    options = run.RunOptions(run_dir=tmp_path)
    assert run.emissions_mass(_region(tmp_path), options) == "package"
    assert run.emissions_mass(_region(tmp_path, mass="gcam"), options) == "gcam"
    chosen = run.RunOptions(run_dir=tmp_path, emissions_mass="gcam")
    assert run.emissions_mass(_region(tmp_path), chosen) == "gcam"
    with pytest.raises(ProviderError, match="package or gcam"):
        run.emissions_mass(_region(tmp_path, mass="other"), options)


def test_gcam_masses_need_a_package_that_takes_them_and_the_emission_tables(
    tmp_path: Path,
) -> None:
    options = run.RunOptions(run_dir=tmp_path, emissions_mass="gcam")
    _activity(tmp_path, with_emissions=False)
    with pytest.raises(ProviderError, match="gcam_mass_args"):
        run._gcam_mass_args(_region(tmp_path), options)
    region = _region(tmp_path, gcam_mass_args=("--mass-source", "gcam"))
    with pytest.raises(ProviderError, match="no GCAM emissions"):
        run._gcam_mass_args(region, options)
    other = tmp_path / "other"
    _activity(other, with_emissions=True)
    ready = run.RunOptions(run_dir=other, emissions_mass="gcam")
    assert run._gcam_mass_args(region, ready) == ("--mass-source", "gcam")
    # A package run asks nothing extra of the package.
    assert run._gcam_mass_args(region, run.RunOptions(run_dir=other)) == ()
    # A year past the scenario's last period needs no emissions (aphiam-R5). Empty tables,
    # or model years GCAM reports nothing for, would place nothing: refused.
    for name, kwargs in (("empty", {"rows": 0}), ("gappy", {"years_missing": (2050,)})):
        folder = tmp_path / name
        _activity(folder, with_emissions=True, **kwargs)
        with pytest.raises(ProviderError, match="no non-CO2 emissions"):
            run._gcam_mass_args(region, run.RunOptions(run_dir=folder, emissions_mass="gcam"))


def test_the_methods_paragraph_says_where_the_masses_came_from(tmp_path: Path) -> None:
    from aphiam.run.methods import build_methods

    record = {
        "region": "r",
        "activity": {"gcam_region": "R", "years": [2021], "scenarios": {"ref": {}}},
        "options": {"emissions_mass": "gcam"},
        "providers": {"emissions": {"package": "pkg", "producer": {"version": "1"}}},
    }
    (tmp_path / "run_record.json").write_text(json.dumps(record), "utf-8")
    text = json.dumps(build_methods(tmp_path))
    assert "own non-CO2 emissions" in text and "region-specific emission factors" not in text
    record["options"]["emissions_mass"] = "package"
    (tmp_path / "run_record.json").write_text(json.dumps(record), "utf-8")
    text = build_methods(tmp_path)["markdown"]
    assert "region-specific emission factors" in text
    # It claims nothing about the factors beyond what the record shows.
    assert "calibrated" not in text and "facility-reported" not in text
    record["providers"]["emissions"] |= {
        "command": ["pkg", "build", "--output-dir", "{output_dir}", "--power-factors", "kepco"],
        "plugins": [{"package": "plug", "pinned_commit": "b" * 40, "installed_commit": "b" * 40}],
        "uncommitted_changes": True,
    }
    (tmp_path / "run_record.json").write_text(json.dumps(record), "utf-8")
    text = build_methods(tmp_path)["markdown"]
    assert "`pkg build --output-dir {output_dir} --power-factors kepco`" in text
    assert "The plug-in plug (bbbbbbbbbbbb) was installed beside it." in text
    assert "(built with uncommitted changes)" in text


def test_the_bundles_must_say_where_their_masses_came_from() -> None:
    run._check_mass_source({}, "package")
    run._check_mass_source({"mass_source": "package"}, "package")
    run._check_mass_source({"mass_source": "gcam"}, "gcam")
    with pytest.raises(ProviderError, match="did not record mass_source"):
        run._check_mass_source({}, "gcam")
    with pytest.raises(ProviderError, match="emissions bundle says 'package'"):
        run._check_mass_source({"mass_source": "package"}, "gcam")


def test_region_configs_declare_gcam_mass_args_as_a_list(tmp_path: Path) -> None:
    def config(args: object) -> Path:
        path = tmp_path / "x.yaml"
        entry = {
            "package": "pkg",
            "source": f"git+https://example.org/pkg.git@{COMMIT}",
            "commit": COMMIT,
            "command": ["pkg", "--output-dir", "{output_dir}"],
            "home_env": "PKG_HOME",
            "schema": "aphiam/emissions-bundle/2",
        }
        if args is not None:
            entry["gcam_mass_args"] = args
        path.write_text(json.dumps({"region": "x", "providers": {"emissions": entry}}), "utf-8")
        return path

    assert load_region(config(None)).provider("emissions").gcam_mass_args == ()
    region = load_region(config(["--mass-source", "gcam"]))
    assert region.provider("emissions").gcam_mass_args == ("--mass-source", "gcam")
    with pytest.raises(ProviderError, match="gcam_mass_args must be a list"):
        load_region(config("--mass-source gcam"))


def test_the_command_line_and_the_app_pass_the_choice_on() -> None:
    args = cli.build_parser().parse_args(["run", "all", "--emissions-mass", "gcam"])
    assert args.emissions_mass == "gcam"
    assert cli.build_parser().parse_args(["run", "all"]).emissions_mass is None
    from aphiam.app import state

    info = next(r for r in state.list_regions() if r.name == "korea")
    common = dict(
        run_dir=None,
        scenarios_dir=None,
        reference=None,
        population=None,
        power_sector=None,
        keep=None,
        iterations=None,
        workers=None,
        rebuild_data=False,
        allow_unpinned=False,
        cluster=None,
    )
    assert "--emissions-mass" not in state.run_command(info, "all", **common)
    argv = state.run_command(info, "all", emissions_mass="gcam", **common)
    assert argv[argv.index("--emissions-mass") + 1] == "gcam"
    # A chosen "package" is sent too, so a region whose default is gcam cannot override it.
    argv = state.run_command(info, "all", emissions_mass="package", **common)
    assert argv[argv.index("--emissions-mass") + 1] == "package"


def test_korea_takes_gcam_masses_by_default() -> None:
    # nzk-emissions v0.3.0 and later have `build --mass-source gcam`. Korea's main runs take
    # GCAM-KAIST's own masses (nzk-emissions' S5, 2026-12-15), and package is the check.
    korea = load_region("korea")
    assert korea.provider("emissions").gcam_mass_args == ("--mass-source", "gcam")
    assert korea.settings["emissions"]["mass"] == "gcam"


def test_kept_emissions_are_rebuilt_when_the_command_or_a_plugin_pin_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    from aphiam.run.providers import Plugin

    built = []

    def fake_run(provider: Provider, *, output_dir: Path, **_: object) -> dict:
        built.append(provider.command)
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest = {"schema": provider.schema, "jobs": [], "producer": {"commit": COMMIT}}
        (output_dir / "manifest.json").write_text(json.dumps(manifest), "utf-8")
        return manifest

    def fake_read(provider: Provider, output_dir: Path, **_: object) -> dict:
        return json.loads((output_dir / "manifest.json").read_text("utf-8"))

    monkeypatch.setattr(run, "run", fake_run)
    monkeypatch.setattr(run, "read_manifest", fake_read)
    monkeypatch.setattr(run, "default_workspace", lambda region, provider: tmp_path / "ws")
    region = _region(tmp_path)
    region.path.write_text("region: r\n", "utf-8")
    options = run.RunOptions(run_dir=tmp_path / "run")
    _activity(options.run_dir, with_emissions=False)
    run.emissions(region, options)
    run.emissions(region, options)
    assert len(built) == 1  # nothing changed: reused

    provider = region.provider("emissions")
    other_factors = replace(provider, command=(*provider.command, "--power-factors", "kepco"))
    region = replace(region, providers={"emissions": other_factors})
    run.emissions(region, options)
    assert len(built) == 2
    record = json.loads((options.run_dir / "run_record.json").read_text("utf-8"))
    assert record["providers"]["emissions"]["command"][-2:] == ["--power-factors", "kepco"]

    plugin = Plugin("plug", f"git+https://example.org/plug.git@{'b' * 40}", "b" * 40)
    region = replace(region, providers={"emissions": replace(other_factors, plugins=(plugin,))})
    run.emissions(region, options)
    assert len(built) == 3
    record = json.loads((options.run_dir / "run_record.json").read_text("utf-8"))
    assert record["providers"]["emissions"]["plugins"] == [
        {"package": "plug", "pinned_commit": "b" * 40, "installed_commit": None}
    ]


def test_each_scenario_runs_to_its_own_last_period(tmp_path: Path, monkeypatch) -> None:
    """aphiam-R5: the emissions package builds each scenario's own years, so no --years."""
    from dataclasses import replace

    from aphiam.run.providers import resolve_command

    folder = tmp_path / "activity"
    folder.mkdir()
    scenarios = [
        {"label": "ref", "years_missing": []},
        {"label": "nz", "years_missing": [2075, 2100]},
    ]
    manifest = {"years": [2021, 2050, 2075, 2100], "scenarios": scenarios}
    (folder / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    assert run.scenario_years(manifest) == {"ref": [2021, 2050, 2075, 2100], "nz": [2021, 2050]}
    seen = {}

    def stop(provider, **kwargs):
        seen.update(kwargs["values"])
        raise RuntimeError("stop before running the package")

    monkeypatch.setattr(run, "run", stop)
    region = _region(tmp_path)
    with pytest.raises(RuntimeError, match="stop before"):
        run.emissions(region, run.RunOptions(run_dir=tmp_path))
    command = resolve_command(region.provider("emissions"), {**seen, "output_dir": "out"})
    assert "--years" not in command
    assert command[command.index("--activity") + 1] == str(folder)
    # A placeholder APHIAM does not fill stops the command from being built.
    provider = replace(region.provider("emissions"), command=("pkg", "{years}"))
    with pytest.raises(KeyError):
        resolve_command(provider, {**seen, "output_dir": "out"})


@pytest.mark.parametrize(
    ("missing", "named"),
    [
        ([2050], r"nz lacks \[2050\] \(its last period is 2100\)"),
        ([2021], r"nz lacks \[2021\] \(its last period is 2100\)"),
        ([2021, 2050, 2100], "nz has none of the listed years"),
    ],
)
def test_a_gap_in_a_scenarios_years_stops_before_the_emissions(
    tmp_path: Path, monkeypatch, missing: list[int], named: str
) -> None:
    """aphiam-R5: a scenario lacking 2021, or a period before its last one, stops the run."""
    folder = tmp_path / "activity"
    folder.mkdir()
    scenarios = [
        {"label": "ref", "years_missing": []},
        {"label": "nz", "years_missing": missing},
    ]
    manifest = {"years": [2021, 2050, 2100], "scenarios": scenarios}
    (folder / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    monkeypatch.setattr(run, "run", lambda *args, **kwargs: pytest.fail("the package ran"))
    with pytest.raises(ProviderError, match=named):
        run.emissions(_region(tmp_path), run.RunOptions(run_dir=tmp_path))
