"""Check a data package's output folder against the schema it claims (``aphiam check-package``).

Data builders run this on a package's output before its commit is pinned in a region config.
It reads ``manifest.json``, finds the schema, and runs the same checks APHIAM's steps run when
they read the folder (``docs/schemas/``), reporting every problem it finds rather than
stopping at the first. The report also warns about optional parts worth adding
(``producer``, ``citations``, ``sources``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from aphiam.config.paths import PROJECT_ROOT

SCHEMAS = {
    "aphiam/gcam-activity/1": "gcam-activity.md",
    "aphiam/emissions-bundle/2": "emissions-bundle.md",
    "aphiam/health-baseline/1": "health-baseline.md",
    "aphiam/airquality-obs/2": "airquality-obs.md",
}
# Read for one more release, under the current version's names (docs/schemas/airquality-obs.md).
# aphiam-S5 (airquality-obs-1-read-for-one-release)
OLDER_SCHEMAS = {"aphiam/airquality-obs/1": "airquality-obs.md"}
SCHEMA_DOCS_DIR = PROJECT_ROOT / "docs" / "schemas"
PRODUCER_KEYS = ("package", "version", "commit")
OBSERVATION_COLUMNS = (
    "station_id",
    "year",
    "pollutant",
    "unit",
    "annual_mean",
    "analysis_ready",
    "latitude",
    "longitude",
)
# The values a CRF's specification_role may take (docs/schemas/health-baseline.md).
# aphiam-H1 (crf-roles-primary-or-sensitivity)
CRF_ROLES = ("primary", "sensitivity")
# The documented values of optional observation columns (docs/schemas/airquality-obs.md).
OBSERVATION_VOCABULARIES = {
    "station_type": ("background", "traffic", "industrial", "unknown"),
    "station_area": ("urban", "suburban", "rural", "unknown"),
    "coordinate_match_confidence": ("authoritative", "high", "medium", "unresolved"),
}
# The per-label breakdowns of a coverage entry, with the column each one counts.
COVERAGE_BREAKDOWNS = {"by_admin_region": "admin_region", "by_station_type": "station_type"}
# The counts of a manifest coverage entry that must match the table.
COVERAGE_COUNTS = (
    "rows",
    "analysis_ready",
    "located",
    "usable",
    "ready_unlocated",
    "ready_unlocated_share",
)
# A share in coverage may be rounded to 3 or more decimal places, which moves it by at most
# half of 0.001. Counts must match exactly (they differ by at least 1).
COVERAGE_SHARE_TOLERANCE = 5e-4
# Room for floating-point error, so a share rounded by exactly half of 0.001 still agrees.
_FLOAT_ALLOWANCE = 1e-9


class Report:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.problems: list[str] = []
        self.warnings: list[str] = []
        self.notes: list[str] = []

    def problem(self, text: str) -> None:
        self.problems.append(text)

    def warn(self, text: str) -> None:
        self.warnings.append(text)

    def note(self, text: str) -> None:
        self.notes.append(text)


def _producer(manifest: dict[str, Any], report: Report) -> None:
    producer = manifest.get("producer")
    if not isinstance(producer, dict):
        report.problem("manifest.json has no producer {package, version, commit}")
        return
    for key in PRODUCER_KEYS:
        if not producer.get(key):
            report.problem(f"producer lacks {key}")
    commit = str(producer.get("commit") or "")
    if commit and len(commit) != 40:
        report.warn("producer.commit is not a full 40-character SHA; the region config pins one")


# aphiam-R4 (citations-stay-optional)
def _common(manifest: dict[str, Any], report: Report) -> None:
    if not manifest.get("citations"):
        report.warn(
            "no citations: add a list of the data sources to cite, so the methods "
            "paragraph of every run can name them (docs/schemas/README.md)"
        )
    if not manifest.get("sources"):
        report.note("no sources key: a short list of where the data came from helps users")


def _health_baseline(directory: Path, manifest: dict[str, Any], report: Report) -> None:
    from aphiam.health.baseline import BaselineError, load_baseline

    try:
        baseline = load_baseline(directory)
    except BaselineError as error:
        report.problem(str(error))
        return
    except Exception as error:  # noqa: BLE001 - any read failure is a problem to report
        report.problem(f"could not read the baseline: {error}")
        return
    report.note(
        f"{len(baseline.units)} {baseline.admin_level} units"
        + (f", parent levels {list(baseline.parent_levels)}" if baseline.parent_levels else "")
    )
    report.note(f"population years {sorted(set(baseline.population['year']))}")
    report.note(f"mortality years {sorted(set(baseline.mortality['year']))}")
    report.note(f"endpoints {sorted(baseline.endpoints)}")
    if "all_cause" not in baseline.endpoints:
        report.warn("no all_cause mortality: the primary CRF (Krewski) will be blocked")
    if not manifest.get("region"):
        report.problem("manifest.json has no region name")
    bands = sorted(set(baseline.population["age_band"]))
    if not any(band.startswith(("30", "35", "40")) for band in bands):
        report.warn(f"age bands {bands[:6]}... hold no 30+ bands the primary CRF needs")
    for year, rows in baseline.mortality.groupby("year"):
        absent = set(baseline.units["admin_id"]) - set(rows["admin_id"])
        if absent:
            report.warn(f"mortality {year} lacks {len(absent)} admin units")
    if baseline.crfs_path is not None:
        _crf_roles(baseline.crfs_path, report)


# aphiam-H1 (crf-roles-primary-or-sensitivity)
def _crf_roles(path: Path, report: Report) -> None:
    """Warn on a specification_role other than primary or sensitivity (sub-roles go in notes)."""
    import pandas as pd

    crfs = pd.read_csv(path)
    if "specification_role" not in crfs.columns:
        return
    other = sorted(set(crfs["specification_role"].dropna().astype(str)) - set(CRF_ROLES))
    if other:
        report.warn(
            f"crfs.csv specification_role holds {other[:5]}: use {' or '.join(CRF_ROLES)}, "
            "and put a sub-role (lower bound, elderly, policy benchmark) in notes"
        )


def _coverage_entries(coverage: Any) -> list[tuple[int, str, dict[str, Any]]] | None:
    """``coverage`` as (year, pollutant, counts), or None when it is in neither documented form.

    The documented form is a list of ``{year, pollutant, ...}`` entries. A mapping of year to
    pollutant to counts is read too.
    """
    entries = []
    try:
        if isinstance(coverage, list):
            for item in coverage:
                if not isinstance(item, dict):
                    return None
                entries.append((int(item["year"]), str(item["pollutant"]), item))
        elif isinstance(coverage, dict):
            for year, by_pollutant in coverage.items():
                if not isinstance(by_pollutant, dict):
                    return None
                for pollutant, item in by_pollutant.items():
                    if not isinstance(item, dict):
                        return None
                    entries.append((int(year), str(pollutant), item))
        else:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return entries


def _differs(declared: Any, actual: Any) -> bool:
    if actual is None:  # a share with no analysis-ready rows: null, or written as 0
        return declared not in (None, 0)
    if declared is None:
        return True
    try:
        return abs(float(declared) - float(actual)) > COVERAGE_SHARE_TOLERANCE + _FLOAT_ALLOWANCE
    except (TypeError, ValueError):
        return True


def _breakdown_differences(
    key: str, column: str, declared: Any, counts: dict[str, Any]
) -> list[str]:
    """Where a declared breakdown (``by_admin_region``, ``by_station_type``) differs from the
    table: a label's ``ready`` or ``located`` count, or a label of the table it leaves out."""
    if declared is None:
        return []
    if not isinstance(declared, dict):
        return [f"{key} is not a mapping of labels to {{ready, located}}"]
    if key not in counts:
        return [f"{key}, but the table has no {column} column"]
    held_by_label = counts[key]
    wrong = []
    for label, values in declared.items():
        held = held_by_label.get(str(label), {"ready": 0, "located": 0})
        for name in ("ready", "located"):
            if isinstance(values, dict) and name in values and _differs(values[name], held[name]):
                wrong.append(f"{key} {label} {name} {values[name]} (table: {held[name]})")
    for label in sorted(set(held_by_label) - {str(label) for label in declared}):
        wrong.append(f"{key} lacks {label} (table: {held_by_label[label]['ready']} ready)")
    return wrong


def _check_coverage(coverage: Any, annual: Any, report: Report) -> None:
    """Report a problem wherever the manifest's ``coverage`` disagrees with the table."""
    from aphiam.compare.monitors import coverage_counts

    entries = _coverage_entries(coverage)
    if entries is None:
        report.problem(
            "coverage is not a list of {year, pollutant, rows, ...} entries "
            "(docs/schemas/airquality-obs.md)"
        )
        return
    actual = {(entry["year"], entry["pollutant"]): entry for entry in coverage_counts(annual)}
    listed = set()
    for year, pollutant, declared in entries:
        listed.add((year, pollutant))
        counts = actual.get((year, pollutant))
        if counts is None:
            report.problem(f"coverage lists {year} {pollutant}, which the table does not hold")
            continue
        wrong = [
            f"{name} {declared[name]} (table: {counts[name]})"
            for name in COVERAGE_COUNTS
            if name in declared and _differs(declared[name], counts[name])
        ]
        for key, column in COVERAGE_BREAKDOWNS.items():
            wrong.extend(_breakdown_differences(key, column, declared.get(key), counts))
        if wrong:
            report.problem(
                f"coverage for {year} {pollutant} disagrees with the table: " + ", ".join(wrong)
            )
    unlisted = sorted(set(actual) - listed)
    if unlisted:
        report.problem(
            "coverage has no entry for "
            + ", ".join(f"{year} {pollutant}" for year, pollutant in unlisted)
        )


def _airquality(directory: Path, manifest: dict[str, Any], report: Report) -> None:
    import pandas as pd

    from aphiam.compare.monitors import (
        DEFAULT_MAX_UNLOCATED_SHARE,
        as_bool,
        read_observations,
        select_monitors,
        table_problems,
    )

    try:
        annual, manifest = read_observations(directory, verify=False)
    except (ValueError, OSError, KeyError, TypeError) as error:
        report.problem(f"could not read the table: {error}")
        return
    for text in table_problems(directory, manifest, annual):
        report.problem(text)
    table = manifest.get("table") or {}
    unchecked = [key for key in ("sha256", "rows") if table.get(key) in (None, "")]
    if unchecked:
        report.warn(
            f"table names no {' or '.join(unchecked)}: APHIAM cannot check that the table it "
            "reads is the one the manifest describes"
        )
    missing = [column for column in OBSERVATION_COLUMNS if column not in annual.columns]
    if missing:
        report.problem(f"table lacks columns {missing}")
        return
    if list(manifest.get("required_columns") or []) != list(OBSERVATION_COLUMNS):
        report.problem(f"required_columns must be {list(OBSERVATION_COLUMNS)}, in order")
    keys = ["station_id", "year", "pollutant"]
    if annual.duplicated(keys).any():
        report.problem(f"the table repeats {keys}")
    if not annual["unit"].eq("ug/m3").all():
        report.warn("unit should be ug/m3 on every row")
    _station_type_checks(annual, report)

    # The counts below need a boolean analysis_ready and a whole-number year on every row.
    readable = True
    try:
        as_bool(annual["analysis_ready"])
    except ValueError as error:
        report.problem(str(error))
        readable = False
    year_values = pd.to_numeric(annual["year"], errors="coerce")
    bad_years = year_values.isna() | year_values.mod(1).ne(0)
    if bad_years.any():
        report.problem(f"year is missing or not a whole number on {int(bad_years.sum())} rows")
        readable = False
    if not readable:
        return

    # What the comparison step will be able to use, year by year (with every station type).
    # check-package has no region config, so it holds every year to the default share. The
    # comparison step checks one year, against the share its region config sets.
    limit = DEFAULT_MAX_UNLOCATED_SHARE
    usable = 0
    years = sorted({int(year) for year in annual.loc[annual["pollutant"].eq("PM25"), "year"]})
    for year in years:
        _, summary, _ = select_monitors(annual, year=year, exclude_station_types=())
        usable += summary["selected"]
        ready, unlocated = summary["analysis_ready"], summary["ready_unlocated"]
        share = summary["ready_unlocated_share"]
        report.note(f"{year}: {ready - unlocated} of {ready} analysis-ready PM25 monitors located")
        if share is not None and share > limit:
            report.problem(
                f"{year}: {unlocated} of {ready} analysis-ready PM25 monitors have no "
                f"coordinates ({share:.1%}), above check-package's fixed limit of "
                f"{limit:.0%} for every year. The comparison step checks only the region's "
                "compare.year, against its compare.max_unlocated_share (default "
                f"{limit:.0%}), and stops above it"
            )
        elif share:
            report.warn(
                f"{year}: {unlocated} of {ready} analysis-ready PM25 monitors have no "
                f"coordinates ({share:.1%}); the comparison step leaves them out and counts them"
            )
        if summary["with_annual_mean"] < ready:
            report.warn(
                f"{year}: {ready - summary['with_annual_mean']} analysis-ready PM25 rows have "
                "no annual_mean"
            )
    if not usable:
        report.problem("no analysis-ready PM25 rows with coordinates")
    # A manifest that writes coverage: null has none to check, as if it left the key out.
    if manifest.get("coverage") is not None:
        _check_coverage(manifest["coverage"], annual, report)


def _station_type_checks(annual: Any, report: Report) -> None:
    """Warn without station_type, and on values outside the documented vocabularies."""
    if "station_type" not in annual.columns:
        report.warn(
            "no station_type column: the comparison step cannot leave out traffic or industrial "
            "monitors, and compares InMAP with every analysis-ready monitor"
        )
    for column, allowed in OBSERVATION_VOCABULARIES.items():
        if column in annual.columns:
            other = sorted(set(annual[column].dropna().astype(str)) - set(allowed))
            if other:
                report.warn(f"{column} has values outside {list(allowed)}: {other[:5]}")


def _emissions_bundle(directory: Path, manifest: dict[str, Any], report: Report) -> None:
    from aphiam.inmap import jobs
    from aphiam.inmap.emission_inputs import validate_coards_netcdf, validate_emissions_shapefile

    try:
        bundle = jobs._load_bundle_manifest(directory)
    except (ValueError, FileNotFoundError) as error:
        report.problem(str(error))
        return
    seen = set()
    for job in bundle["jobs"]:
        key = (str(job.get("scenario")), int(job.get("year", 0)))
        if key in seen:
            report.problem(f"job {key} appears twice")
        seen.add(key)
        if not job.get("emission_inputs"):
            report.problem(f"job {key} names no emission_inputs.json")
            continue
        try:
            inputs, _ = jobs._job_inputs(directory, job)
        except (ValueError, FileNotFoundError, KeyError, json.JSONDecodeError) as error:
            report.problem(f"job {key}: {error}")
            continue
        for kind, check in (
            ("point", validate_emissions_shapefile),
            ("grid", validate_coards_netcdf),
        ):
            path = Path(inputs[kind]["path"])
            if not path.is_file():
                report.problem(f"job {key}: missing {kind} file {path}")
                continue
            try:
                check(path)
            except Exception as error:  # noqa: BLE001
                report.problem(f"job {key} {kind} ({path.name}): {error}")
        if str(inputs["point"].get("units", "")) != "kg/year":
            report.warn(
                f"job {key}: point units are {inputs['point'].get('units')!r}, not kg/year"
            )
        if "coards_year" not in inputs["grid"]:
            report.problem(f"job {key}: the grid input has no coards_year")
    scenarios = sorted({s for s, _ in seen})
    years = sorted({y for _, y in seen})
    report.note(f"{len(seen)} jobs: scenarios {scenarios}, years {years}")


def _gcam_activity(directory: Path, manifest: dict[str, Any], report: Report) -> None:
    from aphiam.gcam.activity import read_activity_table

    for key in ("gcam_region", "years", "scenarios"):
        if key not in manifest:
            report.problem(f"manifest.json lacks {key}")
    for scenario in manifest.get("scenarios") or []:
        table = directory / str(scenario.get("table", ""))
        if not table.is_file():
            report.problem(f"scenario {scenario.get('label')}: missing table {table.name}")
            continue
        try:
            activity = read_activity_table(table)
        except ValueError as error:
            report.problem(f"{table.name}: {error}")
            continue
        if not (activity["sector"].eq("population") & activity["flow"].eq("output")).any():
            report.warn(f"{table.name}: no population row; the health step needs one")


CHECKS: dict[str, Callable[[Path, dict[str, Any], Report], None]] = {
    "aphiam/health-baseline/1": _health_baseline,
    "aphiam/airquality-obs/2": _airquality,
    "aphiam/airquality-obs/1": _airquality,
    "aphiam/emissions-bundle/2": _emissions_bundle,
    "aphiam/gcam-activity/1": _gcam_activity,
}


def check_package(directory: Path, *, expected_schema: str | None = None) -> dict[str, Any]:
    """Check ``directory`` against its manifest's schema and return the report as a dict."""
    directory = Path(directory)
    report = Report(directory)
    schema = None
    manifest: dict[str, Any] = {}
    manifest_path = directory / "manifest.json"
    if not directory.is_dir():
        report.problem(f"{directory} is not a folder")
    elif not manifest_path.is_file():
        report.problem(f"{directory} has no manifest.json")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            report.problem(f"manifest.json is not valid JSON: {error}")
        schema = manifest.get("schema") if isinstance(manifest, dict) else None
        if not schema:
            report.problem("manifest.json names no schema")
        elif expected_schema and schema != expected_schema:
            report.problem(f"schema is {schema!r}; expected {expected_schema!r}")
        elif schema not in CHECKS:
            report.problem(f"unknown schema {schema!r}; APHIAM reads {sorted(CHECKS)}")
        else:
            _producer(manifest, report)
            _common(manifest, report)
            CHECKS[schema](directory, manifest, report)
    doc = (SCHEMAS | OLDER_SCHEMAS).get(str(schema), "README.md")
    return {
        "directory": str(directory),
        "schema": schema,
        "schema_doc": f"docs/schemas/{doc}",
        "ok": not report.problems,
        "problems": report.problems,
        "warnings": report.warnings,
        "notes": report.notes,
    }


def print_report(report: dict[str, Any]) -> None:
    print(f"{report['directory']}: schema {report['schema'] or '(none)'} ({report['schema_doc']})")
    for text in report["notes"]:
        print(f"  {text}")
    for text in report["warnings"]:
        print(f"  warning: {text}")
    for text in report["problems"]:
        print(f"  PROBLEM: {text}")
    print("ok: the output matches its schema" if report["ok"] else "not ok")


def schema_documents() -> list[dict[str, str]]:
    """The schema documents, for the app's Build-a-region page."""
    out = []
    for schema, filename in SCHEMAS.items():
        path = SCHEMA_DOCS_DIR / filename
        out.append(
            {
                "schema": schema,
                "file": f"docs/schemas/{filename}",
                "text": path.read_text(encoding="utf-8") if path.is_file() else "",
            }
        )
    readme = SCHEMA_DOCS_DIR / "README.md"
    out.insert(
        0,
        {
            "schema": "README",
            "file": "docs/schemas/README.md",
            "text": readme.read_text(encoding="utf-8") if readme.is_file() else "",
        },
    )
    return out
