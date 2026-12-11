"""Find the GCAM scenarios dropped into scenarios/ and write one activity table for each.

Put one entry per scenario in the scenarios/ folder:

- a GCAM XML output file: `<label>.xml`, or `<label>.zip` / `<label>.xml.zip` holding one XML
  file. It is streamed in Python, so no BaseX is needed.
- a GCAM BaseX database folder (the folder holding `inf.basex`, such as `database_basexdb`),
  or a folder containing such databases (such as GCAM's `output/`). It is read with BaseX.
  aphiam.gcam.basex says how to point at the BaseX that ships with GCAM.

A symlink works as well as a copy. The label names the scenario in every output, so rename
the file or folder to change it. A database holding a single scenario takes the name of the
folder you dropped. A database holding several gives one label per scenario, named after the
scenario, and a scenario saved more than once is read from its latest run.

`build_activity` writes `<label>.csv` per scenario and a `manifest.json` with schema
``aphiam/gcam-activity/1`` (docs/regions.md): the region, the years, APHIAM's commit, and per
scenario its source, the SHA-256 of every source file, and its population. With
``emissions=True`` it also writes GCAM's own non-CO2 emissions per technology,
`<label>.emissions.csv`, for a run that takes its emission masses from GCAM. That folder is
what a region's emissions package reads. Each extraction is cached and redone only when its
source changes.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable, Sequence

import pandas as pd

from aphiam.config.paths import GCAM_ACTIVITY_CACHE_DIR, PROJECT_ROOT, SCENARIOS_DIR
from aphiam.gcam.activity import (
    EMISSIONS_COLUMNS,
    list_basex_scenarios,
    query_activity_basex,
    query_emissions_basex,
    read_activity_table,
    read_activity_xml,
    read_emissions_table,
    read_emissions_xml,
)

ACTIVITY_SCHEMA = "aphiam/gcam-activity/1"
XML_SUFFIXES = (".xml.zip", ".zip", ".xml")
NOT_A_LABEL = re.compile(r"[^A-Za-z0-9._-]+")
# Bump when the extracted table changes, so cached extractions are redone.
EXTRACTOR_VERSION = 2
EMISSIONS_EXTRACTOR_VERSION = 1


class ScenarioError(ValueError):
    """Raised when the scenarios folder holds something that cannot be read."""


@dataclass(frozen=True)
class ScenarioSource:
    label: str
    kind: str  # "xml" or "basex"
    path: Path
    scenario_name: str = ""
    scenario_date: str = ""
    note: str = ""


def _label(text: str) -> str:
    label = NOT_A_LABEL.sub("_", text).strip("._-")
    if not label:
        raise ScenarioError(f"{text!r} does not give a usable scenario label; rename it")
    return label


def _is_database(path: Path) -> bool:
    return (path / "inf.basex").is_file()


def _database_sources(
    db_dir: Path,
    folder_label: str,
    list_scenarios: Callable[[Path], list[tuple[str, str]]],
) -> list[ScenarioSource]:
    runs = list_scenarios(db_dir)
    if not runs:
        # Not stored under <scenario> roots: query the whole database as one scenario.
        return [ScenarioSource(_label(folder_label), "basex", db_dir)]
    dates: dict[str, list[str]] = {}
    for name, date in runs:
        dates.setdefault(name, []).append(date)
    sources = []
    for name, saved in sorted(dates.items()):
        note = ""
        if len(saved) > 1:
            note = f"{name!r} is saved {len(saved)} times in {db_dir.name}; using {max(saved)}"
        label = folder_label if len(dates) == 1 else name
        sources.append(ScenarioSource(_label(label), "basex", db_dir, name, max(saved), note))
    return sources


def discover(
    scenarios_dir: Path = SCENARIOS_DIR,
    *,
    list_scenarios: Callable[[Path], list[tuple[str, str]]] = list_basex_scenarios,
) -> list[ScenarioSource]:
    """List every scenario dropped into the folder, with the label it will carry."""
    if not scenarios_dir.is_dir():
        raise ScenarioError(
            f"{scenarios_dir} does not exist. Create it and drop GCAM scenarios into it."
        )
    sources: list[ScenarioSource] = []
    for entry in sorted(scenarios_dir.iterdir()):
        if _ignored(entry):
            continue
        if entry.is_file():
            suffix = next((s for s in XML_SUFFIXES if entry.name.lower().endswith(s)), None)
            if suffix is None:
                raise ScenarioError(
                    f"scenarios/{entry.name} is not a scenario: drop a GCAM .xml or .zip file, "
                    "or a BaseX database folder"
                )
            sources.append(ScenarioSource(_label(entry.name[: -len(suffix)]), "xml", entry))
        elif entry.is_dir():
            if _is_database(entry):
                databases = [entry]
            else:
                databases = sorted(d for d in entry.iterdir() if d.is_dir() and _is_database(d))
            if not databases:
                raise ScenarioError(
                    f"scenarios/{entry.name}/ holds no BaseX database (a folder with inf.basex)"
                )
            for db_dir in databases:
                folder = entry.name if db_dir == entry or len(databases) == 1 else db_dir.name
                sources += _database_sources(db_dir, folder, list_scenarios)
    if not sources:
        raise ScenarioError(
            f"{scenarios_dir} holds no scenarios. Drop GCAM .xml/.zip files or BaseX database "
            "folders into it; see scenarios/README.md."
        )
    clashes = [label for label, n in Counter(s.label for s in sources).items() if n > 1]
    if clashes:
        raise ScenarioError(
            f"more than one scenario is labeled {', '.join(sorted(clashes))}; rename one"
        )
    return sources


def _ignored(entry: Path) -> bool:
    return entry.name.startswith(".") or entry.suffix.lower() in {".md", ".txt"}


def _kind(path: Path) -> str | None:
    """``xml`` for a GCAM XML file, ``basex`` for a folder holding a BaseX database."""
    if path.is_file():
        return "xml" if any(path.name.lower().endswith(s) for s in XML_SUFFIXES) else None
    if path.is_dir():
        if _is_database(path) or any(d.is_dir() and _is_database(d) for d in path.iterdir()):
            return "basex"
    return None


def entries(scenarios_dir: Path = SCENARIOS_DIR) -> list[dict[str, object]]:
    """What sits in the scenarios folder, readable or not: each entry's name, whether it is a
    link to files elsewhere (removing it leaves them untouched) or a copy, and any problem."""
    if not scenarios_dir.is_dir():
        return []
    found = []
    for entry in sorted(scenarios_dir.iterdir()):
        if _ignored(entry):
            continue
        link = entry.is_symlink()
        kind = _kind(entry)
        problem = None
        if link and not entry.exists():
            problem = f"links to {entry.readlink()}, which no longer exists"
        elif kind is None:
            problem = "not a GCAM .xml or .zip file, nor a folder holding a BaseX database"
        found.append(
            {
                "name": entry.name,
                "link": link,
                "target": str(entry.readlink()) if link else None,
                "kind": kind,
                "problem": problem,
            }
        )
    return found


def add(
    path: Path,
    scenarios_dir: Path = SCENARIOS_DIR,
    *,
    label: str | None = None,
    how: str = "copy",
) -> Path:
    """Put a GCAM scenario into the scenarios folder: APHIAM's own copy of it (``copy``, the
    default, and clearing it later leaves the original alone), a link to it (``link``, which saves
    the space), or the file itself (``move``)."""
    path = path.expanduser().resolve()
    kind = _kind(path) if path.exists() else None
    if not path.exists():
        raise ScenarioError(f"{path} does not exist")
    if kind is None:
        raise ScenarioError(
            f"{path} is not a GCAM scenario: choose a GCAM .xml or .zip file, or a folder "
            "holding a BaseX database"
        )
    suffix = next((s for s in XML_SUFFIXES if path.name.lower().endswith(s)), "")
    name = _label(label) + suffix if label else path.name
    target = scenarios_dir / name
    if target.exists() or target.is_symlink():
        raise ScenarioError(
            f"{scenarios_dir.name}/{name} already exists: remove it or choose another label"
        )
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    if how == "link":
        target.symlink_to(path, target_is_directory=path.is_dir())
    elif how == "copy":
        shutil.copytree(path, target) if path.is_dir() else shutil.copy2(path, target)
    elif how == "move":
        shutil.move(str(path), target)
    else:
        raise ValueError(f"how must be link, copy or move, not {how!r}")
    return target


def remove(
    names: Sequence[str],
    scenarios_dir: Path = SCENARIOS_DIR,
    *,
    everything: bool = False,
    yes: bool = False,
) -> list[str]:
    """Take entries out of the scenarios folder, by name (``ref`` or ``ref.xml``). A link only
    points at your files, so removing it leaves them alone. A copy in the folder is deleted,
    so that needs ``yes``. Returns what was done, a line per entry."""
    present = {e["name"]: e for e in entries(scenarios_dir)}
    if everything:
        chosen = list(present)
    else:
        chosen = []
        for name in names:
            match = (
                name
                if name in present
                else next((n for n in present if any(n == name + s for s in XML_SUFFIXES)), None)
            )
            if match is None:
                raise ScenarioError(f"nothing called {name!r} in {scenarios_dir}")
            chosen.append(match)
    copies = [name for name in chosen if not present[name]["link"]]
    if copies and not yes:
        raise ScenarioError(
            f"{', '.join(copies)} {'is a copy' if len(copies) == 1 else 'are copies'} in "
            f"{scenarios_dir}, not a link: removing deletes {'it' if len(copies) == 1 else 'them'}. "
            "Add --yes to delete."
        )
    done = []
    for name in chosen:
        target = scenarios_dir / name
        if present[name]["link"]:
            target.unlink()
            done.append(
                f"removed the link {name} (your files at {present[name]['target']} are untouched)"
            )
        else:
            shutil.rmtree(target) if target.is_dir() else target.unlink()
            done.append(f"deleted the copy {name}")
    return done


def _source_files(source: ScenarioSource) -> list[Path]:
    if source.kind == "xml":
        return [source.path]
    return sorted(f for f in source.path.iterdir() if f.is_file())


def _stamp(source: ScenarioSource, region: str, years: Sequence[int]) -> dict[str, object]:
    stamp = {
        "extractor_version": EXTRACTOR_VERSION,
        "kind": source.kind,
        "path": str(source.path.resolve()),
        "scenario_name": source.scenario_name,
        "scenario_date": source.scenario_date,
        "region": region,
        "years": sorted(years),
        "files": [[f.name, f.stat().st_size, f.stat().st_mtime_ns] for f in _source_files(source)],
    }
    return json.loads(json.dumps(stamp))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _portable(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return path.name


def extract(
    source: ScenarioSource,
    *,
    region: str,
    years: Sequence[int],
    cache_dir: Path = GCAM_ACTIVITY_CACHE_DIR,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Extract one scenario's activity, reusing the cached copy if its source is unchanged."""
    stamp = _stamp(source, region, years)
    key = hashlib.sha256(str(source.path.resolve()).encode()).hexdigest()[:12]
    table_path = cache_dir / f"{source.label}-{key}.csv"
    meta_path = cache_dir / f"{source.label}-{key}.json"
    if table_path.exists() and meta_path.exists():
        cached = json.loads(meta_path.read_text(encoding="utf-8"))
        if cached.get("stamp") == stamp:
            return read_activity_table(table_path), {**cached, "cached": True}
    if source.kind == "xml":
        activity, info = read_activity_xml(
            source.path, label=source.label, region=region, years=years
        )
    else:
        activity = query_activity_basex(
            source.path,
            label=source.label,
            scenario_name=source.scenario_name,
            scenario_date=source.scenario_date,
            region=region,
            years=years,
        )
        info = {"scenario_name": source.scenario_name, "scenario_date": source.scenario_date}
    # aphiam-R5 (korea-years-2021-on-five-year-steps): a model year is one GCAM solved, with
    # technology activity. GCAM writes its population to the end of its time horizon even when
    # the scenario stopped sooner, so a year with only the population row is dropped.
    solved = activity.loc[activity["sector_type"] != "demographics", "year"].unique()
    activity = activity.loc[activity["year"].isin(solved)].reset_index(drop=True)
    found = sorted(int(year) for year in solved)
    metadata = {
        "label": source.label,
        "kind": source.kind,
        "source": _portable(source.path),
        **info,
        "source_sha256": {f.name: _sha256(f) for f in _source_files(source)},
        "rows": int(len(activity)),
        "years_found": found,
        "years_missing": sorted(set(years) - set(found)),
        "note": source.note,
        "stamp": stamp,
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    activity.to_csv(table_path, index=False)
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return activity, {**metadata, "cached": False}


def extract_emissions(
    source: ScenarioSource,
    *,
    region: str,
    years: Sequence[int],
    cache_dir: Path = GCAM_ACTIVITY_CACHE_DIR,
) -> tuple[pd.DataFrame, bool]:
    """Extract one scenario's own non-CO2 emissions, reusing the cached copy if unchanged.

    Cached apart from the activity, so a run that starts taking GCAM's masses does not
    re-read the activity. Returns the table and whether it came from the cache.
    """
    stamp = {
        **_stamp(source, region, years),
        "table": "emissions",
        "emissions_extractor_version": EMISSIONS_EXTRACTOR_VERSION,
    }
    key = hashlib.sha256(str(source.path.resolve()).encode()).hexdigest()[:12]
    table_path = cache_dir / f"{source.label}-{key}.emissions.csv"
    meta_path = cache_dir / f"{source.label}-{key}.emissions.json"
    if table_path.exists() and meta_path.exists():
        if json.loads(meta_path.read_text(encoding="utf-8")).get("stamp") == stamp:
            return read_emissions_table(table_path), True
    if source.kind == "xml":
        emissions = read_emissions_xml(source.path, label=source.label, region=region, years=years)
    else:
        emissions = query_emissions_basex(
            source.path,
            label=source.label,
            scenario_name=source.scenario_name,
            scenario_date=source.scenario_date,
            region=region,
            years=years,
        )
    cache_dir.mkdir(parents=True, exist_ok=True)
    emissions.to_csv(table_path, index=False)
    meta_path.write_text(json.dumps({"stamp": stamp}, indent=2) + "\n", encoding="utf-8")
    return emissions, False


def population(activity: pd.DataFrame) -> dict[str, float]:
    """The region's population by year, in thousands, from the demographics pseudo-row."""
    rows = activity.loc[(activity["sector"] == "population") & (activity["flow"] == "output")]
    return {str(int(year)): float(value) for year, value in zip(rows["year"], rows["value"])}


def producer() -> dict[str, object]:
    """The APHIAM that wrote the manifest: this checkout's commit, or the installed release's.

    Another package that calls the reader has APHIAM installed, not checked out. Asking git
    there would report whichever repository happens to contain its environment.
    """
    if not (PROJECT_ROOT / "pyproject.toml").is_file():
        from aphiam.run.providers import installed_producer

        return {
            "package": "aphiam",
            "commit": installed_producer("aphiam")["commit"],
            "uncommitted_changes": None,
        }

    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", "-C", str(PROJECT_ROOT), *args], capture_output=True, text=True, check=True
            )
        except (OSError, subprocess.CalledProcessError):
            return None
        return out.stdout.strip()

    status = git("status", "--porcelain", "--untracked-files=no")
    return {
        "package": "aphiam",
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_changes": None if status is None else bool(status),
    }


def build_activity(
    output_dir: Path,
    *,
    scenarios_dir: Path = SCENARIOS_DIR,
    region: str,
    years: Sequence[int],
    cache_dir: Path = GCAM_ACTIVITY_CACHE_DIR,
    emissions: bool = False,
) -> dict[str, object]:
    """Write one activity table per dropped scenario and the folder's manifest.

    With ``emissions``, also each scenario's own non-CO2 emissions per technology
    (`<label>.emissions.csv`, listed as ``emissions_table``), an optional part of the schema.
    """
    sources = discover(scenarios_dir)
    if emissions:
        labels = {source.label for source in sources}
        clash = sorted(label for label in labels if label.endswith(".emissions"))
        if clash:
            raise ScenarioError(
                f"scenario labels {clash} would collide with the emissions tables "
                "(<label>.emissions.csv); rename them"
            )
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    scenarios = []
    for source in sources:
        print(f"{source.label}: reading {source.kind} {_portable(source.path)}", flush=True)
        activity, metadata = extract(source, region=region, years=years, cache_dir=cache_dir)
        table = f"{source.label}.csv"
        activity.to_csv(output_dir / table, index=False)
        entry = {
            **{k: v for k, v in metadata.items() if k not in {"stamp", "cached"}},
            "table": table,
            "population_thousands": population(activity),
            "cached": metadata["cached"],
        }
        if emissions:
            table_emissions, _ = extract_emissions(
                source, region=region, years=years, cache_dir=cache_dir
            )
            entry["emissions_table"] = f"{source.label}.emissions.csv"
            entry["emissions_rows"] = int(len(table_emissions))
            found = {int(year) for year in table_emissions["year"].unique()}
            entry["emissions_years_missing"] = sorted(set(years) - found)
            table_emissions.to_csv(output_dir / entry["emissions_table"], index=False)
        scenarios.append(entry)
    manifest: dict[str, object] = {
        "schema": ACTIVITY_SCHEMA,
        "producer": producer(),
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gcam_region": region,
        "years": sorted(years),
        "columns": list(pd.read_csv(output_dir / scenarios[0]["table"], nrows=0).columns),
        "scenarios": scenarios,
    }
    if emissions:
        manifest["emissions_columns"] = list(EMISSIONS_COLUMNS)
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scenarios-dir", type=Path, default=SCENARIOS_DIR)
    parser.add_argument("--output-dir", type=Path, help="where to write the activity folder")
    parser.add_argument("--region", help="the region's name in GCAM output")
    parser.add_argument("--years", nargs="+", type=int)
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=GCAM_ACTIVITY_CACHE_DIR,
        help="where to cache extractions",
    )
    parser.add_argument("--list", action="store_true", help="only list the scenarios found")
    parser.add_argument(
        "--emissions",
        action="store_true",
        help="also write each scenario's own non-CO2 emissions per technology",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        if args.list or args.output_dir is None or not args.region or not args.years:
            for source in discover(args.scenarios_dir):
                where = f" ({source.scenario_name})" if source.scenario_name else ""
                print(f"{source.label}\t{source.kind}\t{_portable(source.path)}{where}")
            return
        manifest = build_activity(
            args.output_dir,
            scenarios_dir=args.scenarios_dir,
            region=args.region,
            years=args.years,
            cache_dir=args.cache_dir,
            emissions=args.emissions,
        )
    except ScenarioError as error:
        raise SystemExit(f"error: {error}") from error
    for scenario in manifest["scenarios"]:
        status = "cached" if scenario["cached"] else "extracted"
        print(f"{scenario['label']}: {scenario['rows']} rows ({status})")
        if scenario["note"]:
            print(f"  note: {scenario['note']}")
        if scenario["years_missing"]:
            print(f"  warning: no activity for years {scenario['years_missing']}")
    print(f"wrote {args.output_dir / 'manifest.json'}")


if __name__ == "__main__":
    main()
