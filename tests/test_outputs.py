from __future__ import annotations

from pathlib import Path

import pytest

from aphiam.app import demo
from aphiam.gcam.scenarios import build_activity
from aphiam.run import outputs


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    """A small run folder with activity, emissions and InMAP outputs in the schemas' layouts."""
    run = tmp_path / "run"
    scenarios = demo.write_scenarios(tmp_path / "scenarios")
    build_activity(
        run / "activity",
        scenarios_dir=scenarios,
        region=demo.GCAM_REGION,
        years=demo.YEARS,
        cache_dir=tmp_path / "cache",
    )
    demo.write_emissions(run / "emissions", activity_dir=run / "activity")
    installation = demo.write_installation_manifest(
        tmp_path / "inmap" / "installation_manifest.json"
    )
    demo.write_inmap_runs(run, installation, run / "emissions")
    return run


def test_activity_lists_scenarios_and_sums_by_sector(run_dir: Path) -> None:
    summary = outputs.activity_summary(run_dir)
    assert summary["exists"] and {s["label"] for s in summary["scenarios"]} == {"ref", "nz"}
    assert all(s["model_years"] == summary["years"] for s in summary["scenarios"])
    table = outputs.activity_table(run_dir, "ref")
    assert table["years"] == demo.YEARS and table["rows"]
    assert {"sector_type", "sector", "flow", "unit", "2050"} <= set(table["rows"][0])
    only = table["sector_types"][0]
    narrowed = outputs.activity_table(run_dir, "ref", only)
    assert {row["sector_type"] for row in narrowed["rows"]} == {only}
    with pytest.raises(ValueError, match="no activity table"):
        outputs.activity_table(run_dir, "atlantis")


def test_emissions_totals_add_stacks_and_ground_and_are_kept(run_dir: Path) -> None:
    summary = outputs.emissions_summary(run_dir)
    assert summary["exists"] and summary["scenarios"] == ["nz", "ref"]
    rows = summary["rows"]
    assert len(rows) == 2 * len(demo.YEARS) * len(outputs.POLLUTANTS)
    for row in rows:
        assert row["total_kt"] == pytest.approx(row["stacks_kt"] + row["ground_kt"])
    assert any(row["total_kt"] > 0 for row in rows)
    kept = run_dir / "summaries" / "emissions.json"
    assert kept.is_file()
    assert outputs.emissions_summary(run_dir)["signature"] == summary["signature"]


def test_inmap_reports_each_run_with_its_pm25(run_dir: Path) -> None:
    summary = outputs.inmap_summary(run_dir)
    assert summary["exists"] and summary["all_complete"]
    assert len(summary["rows"]) == summary["job_count"]
    row = summary["rows"][0]
    assert row["status"] == "complete" and row["pop_weighted_pm25"] > 0
    assert row["max_pm25"] >= row["pop_weighted_pm25"]


def test_missing_steps_say_so(tmp_path: Path) -> None:
    for summary in (outputs.activity_summary, outputs.emissions_summary, outputs.inmap_summary):
        assert summary(tmp_path) == {"exists": False}
