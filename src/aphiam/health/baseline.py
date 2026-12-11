"""Read and check a region's health baseline (``aphiam/health-baseline/1``).

A health data package hands APHIAM admin units with boundaries, population and baseline
mortality by unit, age band and year, already in its own region's clean IDs.
``docs/schemas/health-baseline.md`` gives the layout. APHIAM reads nothing else about the
region's health data, so every check here is about the shape, never about where the numbers
came from.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

import geopandas as gpd
import pandas as pd

SCHEMA = "aphiam/health-baseline/1"
REQUIRED_FILES = ("admin_units", "population", "mortality")
UNIT_COLUMNS = ("admin_id", "admin_name")
POPULATION_COLUMNS = ("admin_id", "year", "age_band", "population")
MORTALITY_COLUMNS = ("admin_id", "year", "age_band", "endpoint", "rate_per_person")
AGE_BAND = re.compile(r"^\d+(-\d+|\+)$")


class BaselineError(ValueError):
    """The health baseline does not follow ``aphiam/health-baseline/1``."""


@dataclass(frozen=True)
class HealthBaseline:
    directory: Path
    manifest: dict[str, Any]
    units: gpd.GeoDataFrame
    population: pd.DataFrame
    mortality: pd.DataFrame
    crfs_path: Path | None

    @property
    def admin_level(self) -> str:
        return str(self.manifest["admin_level"])

    @property
    def parent_levels(self) -> tuple[str, ...]:
        return tuple(self.manifest.get("parent_levels") or ())

    @property
    def endpoints(self) -> set[str]:
        return set(self.mortality["endpoint"].unique())


# aphiam-H6 (mortality-held-at-latest-year)
def pick_year(available: list[int] | set[int], year: int) -> int:
    """The year itself, else the latest before it, else the earliest after it."""
    years = sorted(int(value) for value in available)
    if not years:
        raise BaselineError("no years to choose from")
    if year in years:
        return year
    earlier = [value for value in years if value < year]
    return earlier[-1] if earlier else years[0]


def _require(frame: pd.DataFrame, columns: tuple[str, ...], what: str) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise BaselineError(f"{what} lacks required columns {missing}")


def _check_rows(frame: pd.DataFrame, ids: set[str], what: str, keys: list[str]) -> None:
    unknown = sorted(set(frame["admin_id"]) - ids)
    if unknown:
        raise BaselineError(f"{what} names admin units not in admin_units: {unknown[:5]}")
    bad_bands = sorted(set(band for band in frame["age_band"] if not AGE_BAND.match(band)))
    if bad_bands:
        raise BaselineError(f"{what} has age bands not like '30-34' or '80+': {bad_bands[:5]}")
    if frame.duplicated(keys).any():
        raise BaselineError(f"{what} repeats {keys}")


def load_baseline(directory: Path) -> HealthBaseline:
    """Load the health baseline in ``directory`` and refuse anything off-schema."""
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise BaselineError(f"no health baseline manifest in {directory}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA:
        raise BaselineError(f"{manifest_path} has schema {manifest.get('schema')!r}, not {SCHEMA}")
    if not manifest.get("admin_level"):
        raise BaselineError(f"{manifest_path} does not say its admin_level")
    files = manifest.get("files") or {}
    missing = [name for name in REQUIRED_FILES if name not in files]
    if missing:
        raise BaselineError(f"{manifest_path} names no {missing} file")
    paths = {name: directory / entry["path"] for name, entry in files.items()}

    units = gpd.read_file(paths["admin_units"])
    _require(units, UNIT_COLUMNS, "admin_units")
    if units.crs is None:
        raise BaselineError("admin_units has no coordinate reference system")
    units["admin_id"] = units["admin_id"].astype(str)
    if units["admin_id"].duplicated().any():
        raise BaselineError("admin_units repeats an admin_id")
    for level in manifest.get("parent_levels") or ():
        if f"{level}_id" not in units.columns:
            raise BaselineError(f"parent level {level!r} needs a {level}_id column in admin_units")
    units["geometry"] = units.geometry.make_valid()
    ids = set(units["admin_id"])

    population = pd.read_csv(paths["population"], dtype={"admin_id": str, "age_band": str})
    _require(population, POPULATION_COLUMNS, "population")
    _check_rows(population, ids, "population", ["admin_id", "year", "age_band"])
    if (population["population"] < 0).any():
        raise BaselineError("population has negative counts")
    for year, rows in population.groupby("year"):
        absent = ids - set(rows["admin_id"])
        if absent:
            raise BaselineError(f"population {year} lacks {len(absent)} admin units")

    mortality = pd.read_csv(paths["mortality"], dtype={"admin_id": str, "age_band": str})
    _require(mortality, MORTALITY_COLUMNS, "mortality")
    _check_rows(mortality, ids, "mortality", ["admin_id", "year", "age_band", "endpoint"])
    rates = mortality["rate_per_person"]
    if rates.isna().any() or (rates < 0).any() or (rates > 1).any():
        raise BaselineError(
            "mortality rate_per_person must be deaths per person per year, between 0 and 1 "
            "(a rate per 100,000 must be divided by 100,000)"
        )

    crfs = paths.get("crfs")
    return HealthBaseline(
        directory=directory,
        manifest=manifest,
        units=units,
        population=population,
        mortality=mortality,
        crfs_path=crfs if crfs is not None and crfs.is_file() else None,
    )
