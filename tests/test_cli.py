from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest

from aphiam.analysis import ANALYSES
from aphiam.run import cli
from aphiam.run.development import FEATURES, InDevelopment


@pytest.mark.parametrize("name", ANALYSES)
def test_every_analysis_has_a_command_that_says_it_is_in_development(
    name: str, tmp_path: Path
) -> None:
    assert name in FEATURES
    with pytest.raises(InDevelopment):
        import_module(f"aphiam.analysis.{name}").run(tmp_path)
    with pytest.raises(SystemExit, match="in development"):
        cli.main(["analysis", name, "--run-dir", str(tmp_path)])


def test_macro_power_sector_is_offered_but_in_development(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="in development: MACRO"):
        cli.main(["run", "activity", "--power-sector", "macro", "--run-dir", str(tmp_path)])


def test_population_option_offers_gcam_and_baseline() -> None:
    run = cli.build_parser().parse_args(["run", "health", "--population", "baseline"])
    assert run.population == "baseline"
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["run", "health", "--population", "census"])


def test_unknown_region_is_an_error_not_a_traceback() -> None:
    with pytest.raises(SystemExit, match="no region config"):
        cli.main(["check", "--region", "atlantis"])
