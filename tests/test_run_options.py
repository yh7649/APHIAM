from __future__ import annotations

import json
from pathlib import Path

import pytest

from aphiam.inmap import installation
from aphiam.run import cli
from aphiam.run import steps as run


def test_keep_takes_steps_all_or_none() -> None:
    assert run.parse_keep(None) == ("activity", "emissions", "inmap")  # nothing deleted
    assert run.parse_keep(["none"]) == ()
    assert run.parse_keep(["all"]) == ("activity", "emissions", "inmap")
    assert run.parse_keep(["emissions,activity"]) == ("activity", "emissions")
    assert run.parse_keep(["health"]) == ()  # results always stay
    with pytest.raises(ValueError, match="--keep takes"):
        run.parse_keep(["figures"])
    args = cli.build_parser().parse_args(["run", "all", "--keep", "all", "--cluster", "folder"])
    assert run.parse_keep(args.keep) == ("activity", "emissions", "inmap")
    assert args.cluster == "folder"


def test_unkept_intermediates_go_once_a_later_step_read_them(tmp_path: Path) -> None:
    for step in ("activity", "emissions", "inmap", "health"):
        (tmp_path / step).mkdir()
    removed = run.discard_unkept(
        tmp_path, ("activity", "emissions", "inmap", "health"), ("inmap",)
    )
    assert removed == ["activity", "emissions"]
    assert (tmp_path / "inmap").is_dir() and (tmp_path / "health").is_dir()
    # A step run on its own is the result the user wanted, so it stays.
    (tmp_path / "activity").mkdir()
    assert run.discard_unkept(tmp_path, ("activity",), ()) == []
    assert (tmp_path / "activity").is_dir()


def test_estimate_scales_with_scenario_years_and_suggests_a_cluster() -> None:
    short = run.estimate(1, workers=4)
    assert short["minutes"] == 75 and not short["suggest_cluster"]
    assert short["text"] == "about 1.2 hours"
    assert not run.estimate(1)["suggest_cluster"]
    two = run.estimate(2)
    assert two["minutes"] == 600 and two["suggest_cluster"]
    assert run.estimate(2, workers=8)["suggest_cluster"]
    assert two["text"] == "about 10.0 hours"
    long = run.estimate(16, workers=1)
    assert long["minutes"] == 4800 and "3.3 days" in long["text"]
    assert run.estimate(16, workers=4)["minutes"] == 1200


def test_cluster_submit_mode_is_offered_but_in_development(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="in development: Cluster submit mode"):
        cli.main(["run", "inmap", "--cluster", "submit", "--run-dir", str(tmp_path)])


def test_newer_inmap_check_works_offline(tmp_path: Path) -> None:
    settings = installation.load_settings("global_inmap")
    online = installation.check_newer(
        settings, cache_path=tmp_path, fetch=lambda: {"tag": "v1.99.0", "url": "u"}
    )
    assert online["newer"] and online["online"] and "v1.99.0" in online["text"]
    assert (tmp_path / installation.LATEST_RELEASE_FILENAME).is_file()

    def offline():
        raise OSError("no network")

    later = installation.check_newer(settings, cache_path=tmp_path, fetch=offline)
    assert later["newer"] and not later["online"] and "offline" in later["text"]
    nothing = installation.check_newer(settings, cache_path=tmp_path / "empty", fetch=offline)
    assert not nothing["newer"] and "Could not reach" in nothing["text"]
    same = installation.check_newer(
        settings, cache_path=tmp_path / "same", fetch=lambda: {"tag": settings["version"]}
    )
    assert not same["newer"] and "latest" in same["text"]


def test_report_record_round_trip_of_keep(tmp_path: Path) -> None:
    run._record_options(tmp_path, keep=["inmap"], inmap="global_inmap")
    record = json.loads((tmp_path / "run_record.json").read_text())
    assert record["options"] == {"keep": ["inmap"], "inmap": "global_inmap"}


def test_a_fixed_iteration_run_gets_no_convergence_estimate() -> None:
    guess = run.estimate(4, iterations=2)
    assert guess["minutes"] is None and not guess["suggest_cluster"]
    assert "not converged" in guess["note"] and "2 iterations" in guess["note"]


def test_the_report_asks_for_the_health_step_when_it_has_not_run(tmp_path: Path) -> None:
    from aphiam.run.providers import ProviderError, load_region

    with pytest.raises(ProviderError, match="run the health step first"):
        run.report(load_region("korea"), run.RunOptions(run_dir=tmp_path))


def test_the_health_step_warns_when_inmap_did_not_converge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from aphiam.health import assess, baseline
    from aphiam.run.providers import load_region

    note = "InMAP stopped after 2 iterations: a diagnostic, not a result."

    def written(*args, converged: bool, **kwargs) -> Path:
        path = tmp_path / "health" / "manifest.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"inmap_converged": converged, "inmap_note": note}))
        return path

    monkeypatch.setattr(run, "require_reference", lambda *args: None)
    monkeypatch.setattr(run, "correction_terms", lambda *args: None)
    monkeypatch.setattr(run, "fixed_data", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(baseline, "load_baseline", lambda *args: None)
    for converged in (False, True):
        monkeypatch.setattr(
            assess, "run_health", lambda *a, c=converged, **k: written(converged=c)
        )
        run.health(load_region("korea"), run.RunOptions(run_dir=tmp_path))
        assert (note in capsys.readouterr().out) is not converged
