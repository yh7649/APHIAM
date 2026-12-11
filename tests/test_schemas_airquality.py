"""``aphiam check-package`` on ``aphiam/airquality-obs/2`` outputs (and version 1's)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from aphiam.compare.monitors import V1_NAMES, coverage_counts, read_observations
from aphiam.run.check_package import check_package

REQUIRED = [
    "station_id",
    "year",
    "pollutant",
    "unit",
    "annual_mean",
    "analysis_ready",
    "latitude",
    "longitude",
]


def _table(ready: int = 40, unlocated: int = 0, *, station_type: bool = True) -> pd.DataFrame:
    """``ready`` analysis-ready PM25 monitors of 2021 (the first ``unlocated`` without
    coordinates), one more that is not ready, and a PM10 row."""
    rows = []
    for index in range(ready + 1):
        located = index >= unlocated
        rows.append(
            {
                "station_id": f"M{index:03d}",
                "year": 2021,
                "pollutant": "PM25",
                "unit": "ug/m3",
                "annual_mean": 18.0 if index < ready else np.nan,
                "analysis_ready": index < ready,
                "latitude": 36.0 + index * 0.01 if located else np.nan,
                "longitude": 127.0 if located else np.nan,
                "admin_region": "KR-11" if index % 2 else "KR-26",
            }
        )
    rows.append(rows[-1] | {"pollutant": "PM10", "annual_mean": 30.0, "analysis_ready": True})
    table = pd.DataFrame(rows)
    if station_type:
        table["station_type"] = "background"
    return table


def _package(directory: Path, table: pd.DataFrame, **manifest_keys: object) -> Path:
    directory.mkdir()
    path = directory / "annual.parquet"
    table.to_parquet(path)
    manifest = {
        "schema": "aphiam/airquality-obs/2",
        "producer": {"package": "fake-airquality", "version": "1", "commit": "a" * 40},
        "table": {
            "path": path.name,
            "rows": len(table),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
        "required_columns": REQUIRED,
        "sources": ["made up for a test"],
        "citations": ["Made-up monitors (test)"],
    } | manifest_keys
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return directory


def test_a_version_1_output_is_read_under_version_2_names(tmp_path: Path) -> None:
    # A package pinned before version 2 writes monitor_id, site_type and by_site_type.
    table = _table()
    coverage = coverage_counts(table)
    coverage[0]["by_site_type"] = coverage[0].pop("by_station_type")
    old_names = {new: old for old, new in V1_NAMES.items()}
    old = table.rename(columns=old_names).assign(site_type_native="도시대기")
    directory = _package(
        tmp_path / "v1",
        old,
        schema="aphiam/airquality-obs/1",
        required_columns=[old_names.get(column, column) for column in REQUIRED],
        coverage=coverage,
    )
    report = check_package(directory)
    assert report["ok"], report["problems"]
    assert report["schema_doc"] == "docs/schemas/airquality-obs.md"
    annual, manifest = read_observations(directory)
    assert {"station_id", "station_type"} <= set(annual.columns)
    assert not {"monitor_id", "site_type", "site_type_native"} & set(annual.columns)
    assert "by_station_type" in manifest["coverage"][0]


def test_a_complete_output_is_ok(tmp_path: Path) -> None:
    table = _table()
    report = check_package(_package(tmp_path / "obs", table, coverage=coverage_counts(table)))
    assert report["ok"], report["problems"]
    assert report["warnings"] == []
    assert "2021: 40 of 40 analysis-ready PM25 monitors located" in report["notes"]


def test_check_package_problem_on_unlocated_share_and_warning_without_site_type(
    tmp_path: Path,
) -> None:
    # 2 of 40 unlocated (5%) is at the limit: a warning, not a problem.
    report = check_package(_package(tmp_path / "at", _table(40, 2)))
    assert report["ok"], report["problems"]
    assert any(
        "2 of 40 analysis-ready PM25 monitors have no coordinates" in w for w in report["warnings"]
    )
    # 13 of 40 (32.5%) is a problem, as 163 of 511 was in the 2021 Korea output.
    report = check_package(_package(tmp_path / "above", _table(40, 13, station_type=False)))
    assert not report["ok"]
    # The problem names check-package's own rule, and says what the comparison step checks.
    (problem,) = [p for p in report["problems"] if "13 of 40" in p]
    assert "(32.5%), above check-package's fixed limit of 5% for every year" in problem
    assert "comparison step checks only the region's compare.year" in problem
    assert "2021: 27 of 40 analysis-ready PM25 monitors located" in report["notes"]
    assert any(w.startswith("no station_type column") for w in report["warnings"])


def test_check_package_problem_on_sha256_or_row_mismatch(tmp_path: Path) -> None:
    directory = _package(tmp_path / "obs", _table())
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["table"]["rows"] = 1
    manifest["table"]["sha256"] = "f" * 64
    (directory / "manifest.json").write_text(json.dumps(manifest))
    problems = check_package(directory)["problems"]
    assert any("has sha256" in p and "manifest.json says ffff" in p for p in problems)
    assert any("has 42 rows, but manifest.json says 1" in p for p in problems)
    # The other checks still run.
    assert any(
        "analysis-ready PM25 monitors located" in n for n in check_package(directory)["notes"]
    )


def test_check_package_warns_when_the_table_cannot_be_verified(tmp_path: Path) -> None:
    directory = _package(tmp_path / "obs", _table())
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["table"] = {"path": "annual.parquet"}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    report = check_package(directory)
    assert report["ok"]
    assert any(w.startswith("table names no sha256 or rows") for w in report["warnings"])


def test_check_package_problem_when_manifest_coverage_disagrees(tmp_path: Path) -> None:
    table = _table(40, 1)
    coverage = coverage_counts(table)
    pm25 = next(entry for entry in coverage if entry["pollutant"] == "PM25")
    assert pm25["ready_unlocated_share"] == 1 / 40 and pm25["by_admin_region"]["KR-26"] == {
        "ready": 20,
        "located": 19,
    }
    # A rounded share still agrees.
    pm25["ready_unlocated_share"] = 0.025
    assert check_package(_package(tmp_path / "same", table, coverage=coverage))["ok"]

    pm25["usable"] = 40
    pm25["by_admin_region"]["KR-26"]["located"] = 20
    report = check_package(_package(tmp_path / "wrong", table, coverage=coverage))
    assert not report["ok"]
    (problem,) = [p for p in report["problems"] if p.startswith("coverage for 2021 PM25")]
    assert "usable 40 (table: 39)" in problem and "KR-26 located 20 (table: 19)" in problem

    # A year and pollutant the table holds must have an entry, and nothing else may.
    missing = [entry for entry in coverage_counts(table) if entry["pollutant"] == "PM25"]
    missing.append({"year": 2005, "pollutant": "PM10", "rows": 3})
    problems = check_package(_package(tmp_path / "missing", table, coverage=missing))["problems"]
    assert "coverage has no entry for 2021 PM10" in problems
    assert "coverage lists 2005 PM10, which the table does not hold" in problems

    # Year -> pollutant -> counts is read too. A form that is neither is a problem.
    nested = {"2021": {e["pollutant"]: e for e in coverage_counts(table)}}
    assert check_package(_package(tmp_path / "nested", table, coverage=nested))["ok"]
    report = check_package(_package(tmp_path / "odd", table, coverage="all good"))
    assert any(p.startswith("coverage is not a list") for p in report["problems"])


def test_check_package_warns_on_values_outside_the_vocabularies(tmp_path: Path) -> None:
    table = _table()
    table.loc[0, "station_type"] = "roadside"
    table["coordinate_match_confidence"] = "high"
    table.loc[1, "coordinate_match_confidence"] = "low"
    report = check_package(_package(tmp_path / "obs", table))
    assert report["ok"]
    assert any(
        w.startswith("station_type has values outside") and "roadside" in w
        for w in report["warnings"]
    )
    assert any(
        w.startswith("coordinate_match_confidence") and "low" in w for w in report["warnings"]
    )


def test_check_package_reports_unreadable_analysis_ready_or_year_without_crashing(
    tmp_path: Path,
) -> None:
    table = _table()
    table["analysis_ready"] = np.where(table["analysis_ready"], "yes", "no")
    table.loc[0, "station_type"] = "roadside"
    report = check_package(_package(tmp_path / "yes", table, coverage=[]))
    assert not report["ok"]
    assert "analysis_ready must be true or false, but holds ['no', 'yes']" in report["problems"]
    # The checks that do not need it still run.
    assert any(w.startswith("station_type has values outside") for w in report["warnings"])

    table = _table()
    table["year"] = pd.array([pd.NA] + [2021] * (len(table) - 1), dtype="Int64")
    report = check_package(_package(tmp_path / "year", table))
    assert "year is missing or not a whole number on 1 rows" in report["problems"]

    # True and false read from a CSV, with a blank read as false, are fine.
    table = _table()
    table["analysis_ready"] = table["analysis_ready"].astype(object)
    table.loc[0, "analysis_ready"] = None
    directory = tmp_path / "csv"
    directory.mkdir()
    table.to_csv(directory / "annual.csv", index=False)
    manifest = {
        "schema": "aphiam/airquality-obs/2",
        "producer": {"package": "fake-airquality", "version": "1", "commit": "a" * 40},
        "table": {"path": "annual.csv", "rows": len(table)},
        "required_columns": REQUIRED,
        "sources": ["made up for a test"],
        "citations": ["Made-up monitors (test)"],
    }
    (directory / "manifest.json").write_text(json.dumps(manifest))
    report = check_package(directory)
    assert report["ok"], report["problems"]
    assert "2021: 39 of 39 analysis-ready PM25 monitors located" in report["notes"]


def test_coverage_share_may_be_rounded_to_three_decimals(tmp_path: Path) -> None:
    table = _table(30, 1)  # 1 of 30 unlocated: 0.0333...
    for decimals, ok in ((4, True), (3, True), (2, False)):
        coverage = coverage_counts(table)
        (pm25,) = [entry for entry in coverage if entry["pollutant"] == "PM25"]
        pm25["ready_unlocated_share"] = round(1 / 30, decimals)
        report = check_package(_package(tmp_path / f"d{decimals}", table, coverage=coverage))
        assert report["ok"] is ok, (decimals, report["problems"])


def test_coverage_counts_ready_rows_without_admin_region_as_unknown(tmp_path: Path) -> None:
    table = _table(40, 0)
    table.loc[0, "admin_region"] = None
    (pm25,) = [entry for entry in coverage_counts(table) if entry["pollutant"] == "PM25"]
    regions = pm25["by_admin_region"]
    assert regions["unknown"] == {"ready": 1, "located": 1}
    assert sum(region["ready"] for region in regions.values()) == pm25["analysis_ready"]
    assert sum(region["located"] for region in regions.values()) == pm25["usable"]
    report = check_package(_package(tmp_path / "obs", table, coverage=coverage_counts(table)))
    assert report["ok"], report["problems"]


def test_coverage_null_is_not_checked(tmp_path: Path) -> None:
    report = check_package(_package(tmp_path / "obs", _table(), coverage=None))
    assert report["ok"], report["problems"]


def test_coverage_by_site_type_is_counted_and_checked(tmp_path: Path) -> None:
    table = _table(40, 2)
    table.loc[0, "station_type"] = "traffic"  # also unlocated
    table.loc[5, "station_type"] = "Industrial"
    table.loc[6, "station_type"] = None
    (pm25,) = [entry for entry in coverage_counts(table) if entry["pollutant"] == "PM25"]
    assert pm25["by_station_type"] == {
        "background": {"ready": 37, "located": 36},
        "industrial": {"ready": 1, "located": 1},
        "traffic": {"ready": 1, "located": 0},
        "unknown": {"ready": 1, "located": 1},
    }
    assert sum(group["ready"] for group in pm25["by_station_type"].values()) == 40
    assert sum(group["located"] for group in pm25["by_station_type"].values()) == pm25["usable"]
    assert check_package(_package(tmp_path / "same", table, coverage=coverage_counts(table)))["ok"]

    # A wrong count, or a station type of the table the manifest leaves out, is a problem.
    coverage = coverage_counts(table)
    pm25 = next(entry for entry in coverage if entry["pollutant"] == "PM25")
    pm25["by_station_type"]["background"]["ready"] += 100
    del pm25["by_station_type"]["traffic"]
    report = check_package(_package(tmp_path / "wrong", table, coverage=coverage))
    (problem,) = [p for p in report["problems"] if p.startswith("coverage for 2021 PM25")]
    assert "by_station_type background ready 137 (table: 37)" in problem
    assert "by_station_type lacks traffic (table: 1 ready)" in problem

    # by_station_type with no station_type column in the table is a problem too.
    report = check_package(
        _package(tmp_path / "no_column", table.drop(columns="station_type"), coverage=coverage)
    )
    assert any(
        "by_station_type, but the table has no station_type column" in p
        for p in report["problems"]
    )
