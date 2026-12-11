"""Compare InMAP with monitor observations, and map what it leaves out.

The region's air quality package writes annual monitor means
(``aphiam/airquality-obs/2``, ``docs/schemas/airquality-obs.md``). For the evaluation year
APHIAM samples the reference scenario's InMAP simulation at every selected monitor, reports
the observed-minus-modeled residuals, and interpolates them onto the InMAP grid (inverse
distance weighting, with leave-one-out cross-validation) to give the fused surface.

``select_monitors`` decides which monitors are used. It keeps analysis-ready rows with a
value and coordinates and drops the station types the region config excludes (traffic and
industrial by default, when the table has a ``station_type`` column). Every monitor left out
is counted and listed with its reason, and the run stops when too many analysis-ready
monitors cannot be placed (no coordinates, or outside the InMAP grid). A comparison that
silently loses whole areas measures something else.

InMAP is run on the region's own emissions only, so the residual also holds everything
else monitors see: foreign and natural sources, and secondary PM2.5 from them. A large
positive residual is expected and is not by itself an InMAP error.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from aphiam.run.check_package import OBSERVATION_VOCABULARIES

SCHEMA = "aphiam/airquality-obs/2"
# Version 1 is still read, for one release, so a package pinned before version 2 keeps
# working: its names are renamed to version 2's on reading, and site_type_native (a copy of
# a provenance column) is dropped.
# aphiam-S1 (airquality-obs-2-station-names), aphiam-S5 (airquality-obs-1-read-for-one-release)
SCHEMA_V1 = "aphiam/airquality-obs/1"
V1_NAMES = {
    "monitor_id": "station_id",
    "site_type": "station_type",
    "site_area": "station_area",
    "site_type_source": "station_type_source",
}
# The largest share of analysis-ready monitors the comparison may lose for want of a place
# (no coordinates, or outside the InMAP grid). Region configs set compare.max_unlocated_share.
# aphiam-M2 (max-unlocated-share-5-percent)
DEFAULT_MAX_UNLOCATED_SHARE = 0.05
# Monitors beside a road or in a port or industrial area see local sources that a grid
# cell cannot resolve, so they are left out of the main comparison by default. Point
# measurements and grid-cell averages are incommensurable (Dennis et al. 2010).
# aphiam-M1 (exclude-traffic-and-industrial-stations)
DEFAULT_EXCLUDED_STATION_TYPES = ("traffic", "industrial")
STATION_TYPES = OBSERVATION_VOCABULARIES["station_type"]
# What compare_inmap writes in its output folder. manifest.json is what marks a comparison
# done for the methods paragraph, the report and the app.
OUTPUT_FILES = {
    "manifest": "manifest.json",
    "comparison": "monitor_model_comparison.csv",
    "fused_grid": "inmap_pm25_fused.gpkg",
    "excluded": "monitors_excluded.csv",
    "cells": "cell_residuals.csv",
}
# Why a monitor of the evaluation year and pollutant was left out, in the order tested.
EXCLUSION_REASONS = (
    "not_analysis_ready",
    "no_annual_mean",
    "no_coordinates",
    "station_type_excluded",
    "outside_grid",
)


# aphiam-M3 (idw-residual-interpolation)
@dataclass(frozen=True)
class GridConfig:
    interpolation: str = "idw_monitor_residual"
    neighbor_count: int = 8
    power: float = 2.0
    max_distance_km: float = 250.0


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    partial.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    partial.replace(path)


def _atomic_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    frame.to_csv(partial, index=False, encoding="utf-8-sig")
    partial.replace(path)


def _atomic_gpkg(frame: gpd.GeoDataFrame, path: Path, layer: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.stem}.part.gpkg")
    partial.unlink(missing_ok=True)
    frame.to_file(partial, layer=layer, driver="GPKG")
    partial.replace(path)


def _ensure_total_pm25(grid: gpd.GeoDataFrame, model_column: str) -> gpd.GeoDataFrame:
    data = grid.copy()
    if model_column in data:
        data[model_column] = pd.to_numeric(data[model_column], errors="coerce")
        return data
    if model_column != "TotalPM25":
        raise ValueError(f"InMAP grid is missing model concentration column {model_column!r}")
    aliases = {
        "PrimaryPM25": ("PrimaryPM25", "PrimPM25", "PrimaryPM2"),
        "pSO4": ("pSO4",),
        "pNO3": ("pNO3",),
        "pNH4": ("pNH4",),
        "SOA": ("SOA",),
    }
    selected: list[str] = []
    for canonical, candidates in aliases.items():
        source = next((name for name in candidates if name in data), None)
        if source is None:
            raise ValueError(f"InMAP grid lacks {model_column} and component {canonical}")
        selected.append(source)
    data[model_column] = data[selected].apply(pd.to_numeric, errors="coerce").sum(axis=1)
    return data


def as_bool(values: pd.Series, name: str = "analysis_ready") -> pd.Series:
    """True only where the value is true. A missing value counts as false.

    Booleans, 0 and 1 are read. Anything else (``"yes"``, ``"Y"``, 0.5) raises
    ``ValueError`` naming the values, rather than being guessed at.
    """
    try:
        return values.astype("boolean").fillna(False).astype(bool)
    except (TypeError, ValueError) as error:
        odd = sorted(
            {
                str(value)
                for value in values.dropna().unique()
                if not isinstance(value, (bool, np.bool_)) and value not in (0, 1)
            }
        )
        raise ValueError(f"{name} must be true or false, but holds {odd[:5]}") from error


def _located(rows: pd.DataFrame) -> pd.Series:
    """Rows with both coordinates."""
    return (
        pd.to_numeric(rows["latitude"], errors="coerce").notna()
        & pd.to_numeric(rows["longitude"], errors="coerce").notna()
    )


def station_type_labels(values: pd.Series) -> pd.Series:
    """Station types in lower case. A missing or blank one is ``unknown``, as the schema says."""
    labels = values.astype("string").str.strip().str.lower()
    return labels.mask(labels.eq("")).fillna("unknown")


def _rows_of(annual: pd.DataFrame, year: int, pollutant: str) -> pd.DataFrame:
    return annual[annual["year"].eq(year) & annual["pollutant"].eq(pollutant)].reset_index(
        drop=True
    )


def select_monitors(
    annual: pd.DataFrame,
    *,
    year: int,
    pollutant: str = "PM25",
    observed_column: str = "annual_mean",
    exclude_station_types: Iterable[str] = DEFAULT_EXCLUDED_STATION_TYPES,
) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    """The monitors a comparison for ``year`` uses, a count of each step, and those left out.

    A row of the year and pollutant is used when it is analysis-ready, has a value in
    ``observed_column``, has both coordinates, and (only when the table has a ``station_type``
    column) its station type is not in ``exclude_station_types``. A missing station type is
    ``unknown``: kept and counted, unless ``exclude_station_types`` names ``unknown``. Each row
    left out gets the first reason that applies, in the order of ``EXCLUSION_REASONS``.

    ``ready_unlocated`` counts analysis-ready rows without coordinates (with or without a
    value), and ``ready_unlocated_share`` divides it by the analysis-ready rows (None when
    there are none). Returns the selected rows with their values unchanged, the summary,
    and the rows left out (``station_id``, ``reason``, and ``station_type`` as the table holds
    it, when it has one).
    """
    if observed_column not in annual:
        raise ValueError(f"the monitor table has no {observed_column!r} column")
    excluded_types = tuple(str(value).strip().lower() for value in exclude_station_types)
    rows = _rows_of(annual, year, pollutant)
    ready = as_bool(rows["analysis_ready"])
    observed = pd.to_numeric(rows[observed_column], errors="coerce").notna()
    located = _located(rows)
    has_station_type = "station_type" in rows
    if has_station_type:
        station_type = station_type_labels(rows["station_type"])
        type_excluded = station_type.isin(excluded_types).astype(bool)
        type_unknown = station_type.eq("unknown").astype(bool)
    else:
        type_excluded = pd.Series(False, index=rows.index)
        type_unknown = pd.Series(False, index=rows.index)
    reason = pd.Series(
        np.select(
            [~ready, ~observed, ~located, type_excluded],
            list(EXCLUSION_REASONS[:4]),
            default="",
        ),
        index=rows.index,
    )
    keep = reason.eq("")
    with_value = ready & observed
    with_coordinates = with_value & located
    ready_count = int(ready.sum())
    ready_unlocated = int((ready & ~located).sum())
    summary: dict[str, Any] = {
        "year": int(year),
        "pollutant": pollutant,
        "observed_column": observed_column,
        "rows": len(rows),
        "analysis_ready": ready_count,
        "with_annual_mean": int(with_value.sum()),
        "with_coordinates": int(with_coordinates.sum()),
        "station_type_excluded": int((with_coordinates & type_excluded).sum()),
        "selected": int(keep.sum()),
        "ready_unlocated": ready_unlocated,
        "ready_unlocated_share": ready_unlocated / ready_count if ready_count else None,
        "station_type_column": has_station_type,
        # Selected rows whose station type is missing or "unknown". None without the column.
        "station_type_unknown": int((keep & type_unknown).sum()) if has_station_type else None,
        "exclude_station_types": list(excluded_types),
    }
    columns = ["station_id", "reason"] + (["station_type"] if has_station_type else [])
    excluded = rows.loc[~keep].assign(reason=reason[~keep])[columns].reset_index(drop=True)
    return rows.loc[keep].reset_index(drop=True), summary, excluded


def _ready_by(labels: pd.Series, located: pd.Series) -> dict[str, dict[str, int]]:
    """Per label of the analysis-ready rows: how many (``ready``) and with coordinates."""
    return {
        str(label): {"ready": int(len(members)), "located": int(located[members.index].sum())}
        for label, members in labels.groupby(labels, sort=True)
    }


def coverage_counts(annual: pd.DataFrame) -> list[dict[str, Any]]:
    """The manifest ``coverage`` entries the table implies, one per year and pollutant.

    ``located`` counts rows with both coordinates, and ``usable`` the analysis-ready ones
    among them. ``ready_unlocated`` counts the analysis-ready rows without coordinates, and
    ``ready_unlocated_share`` is its share of the analysis-ready rows (None when there are
    none). With an ``admin_region`` column, ``by_admin_region`` holds each region's
    analysis-ready rows (``ready``) and how many of those have coordinates (``located``).
    With a ``station_type`` column, ``by_station_type`` does the same per station type, in
    lower case. Analysis-ready rows without a region or a station type are counted under
    ``unknown``, so each breakdown adds up to ``analysis_ready`` and ``usable``.
    """
    entries = []
    for (year, pollutant), rows in annual.groupby(["year", "pollutant"], sort=True):
        ready = as_bool(rows["analysis_ready"])
        located = _located(rows)
        ready_count = int(ready.sum())
        unlocated = int((ready & ~located).sum())
        entry: dict[str, Any] = {
            "year": int(year),
            "pollutant": str(pollutant),
            "rows": len(rows),
            "analysis_ready": ready_count,
            "located": int(located.sum()),
            "usable": int((ready & located).sum()),
            "ready_unlocated": unlocated,
            "ready_unlocated_share": unlocated / ready_count if ready_count else None,
        }
        if "admin_region" in rows:
            labels = rows.loc[ready, "admin_region"].astype("string").str.strip()
            regions = labels.mask(labels.eq("")).fillna("unknown")
            entry["by_admin_region"] = _ready_by(regions, located[ready])
        if "station_type" in rows:
            entry["by_station_type"] = _ready_by(
                station_type_labels(rows.loc[ready, "station_type"]), located[ready]
            )
        entries.append(entry)
    return entries


def monitor_grid_comparison(
    annual: pd.DataFrame,
    grid: gpd.GeoDataFrame,
    *,
    year: int,
    pollutant: str = "PM25",
    observed_column: str = "annual_mean",
    model_column: str = "TotalPM25",
) -> tuple[pd.DataFrame, gpd.GeoDataFrame]:
    """Sample the model at monitors and return observed-minus-modeled residuals.

    Analysis-ready rows of ``year`` and ``pollutant`` with a value and coordinates are
    compared. A monitor outside every grid cell, or in a cell without a model value, is
    dropped. ``compare_inmap`` passes the rows ``select_monitors`` chose and counts the
    dropped ones as ``outside_grid``.
    """
    if grid.crs is None:
        raise ValueError("InMAP grid has no CRS metadata")
    grid = _ensure_total_pm25(grid, model_column).reset_index(names="grid_source_index")
    grid["grid_cell_id"] = grid["grid_source_index"].astype("string")
    selected = annual[
        annual["year"].eq(year)
        & annual["pollutant"].eq(pollutant)
        & as_bool(annual["analysis_ready"])
    ].copy()
    selected[observed_column] = pd.to_numeric(selected[observed_column], errors="coerce")
    selected["latitude"] = pd.to_numeric(selected["latitude"], errors="coerce")
    selected["longitude"] = pd.to_numeric(selected["longitude"], errors="coerce")
    selected = selected.dropna(subset=[observed_column, "latitude", "longitude"]).reset_index(
        drop=True
    )
    if selected.empty:
        raise ValueError(
            f"No analysis-ready {pollutant} monitor observations with coordinates for {year}"
        )
    selected["monitor_record_id"] = selected.index.astype("Int64")
    points = gpd.GeoDataFrame(
        selected,
        geometry=gpd.points_from_xy(selected["longitude"], selected["latitude"]),
        crs="EPSG:4326",
    ).to_crs(grid.crs)
    joined = gpd.sjoin(
        points,
        grid[["grid_cell_id", model_column, "geometry"]],
        how="left",
        predicate="intersects",
    )
    joined = (
        joined.sort_values(["monitor_record_id", "grid_cell_id"], kind="stable")
        .drop_duplicates("monitor_record_id")
        .drop(columns=["index_right"], errors="ignore")
    )
    joined = joined.dropna(subset=[model_column]).copy()
    if joined.empty:
        raise ValueError("No monitor falls within a usable InMAP grid cell")
    joined["observed_pm25_ugm3"] = joined[observed_column]
    joined["modeled_pm25_ugm3"] = joined[model_column]
    joined["residual_ugm3"] = joined["observed_pm25_ugm3"] - joined["modeled_pm25_ugm3"]
    comparison = pd.DataFrame(joined.drop(columns="geometry"))
    return comparison, grid


def idw_values(
    source_xy: np.ndarray,
    source_values: np.ndarray,
    target_xy: np.ndarray,
    config: GridConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    tree = cKDTree(source_xy)
    neighbor_count = min(config.neighbor_count, len(source_xy))
    distances, indices = tree.query(target_xy, k=neighbor_count)
    if neighbor_count == 1:
        distances = distances[:, None]
        indices = indices[:, None]
    allowed = distances <= config.max_distance_km * 1000
    estimates = np.full(len(target_xy), np.nan)
    spread = np.full(len(target_xy), np.nan)
    nearest_km = np.full(len(target_xy), np.nan)
    counts = allowed.sum(axis=1).astype(int)
    for row in range(len(target_xy)):
        mask = allowed[row]
        if not mask.any():
            continue
        local_distances = distances[row, mask]
        local_values = source_values[indices[row, mask]]
        nearest_km[row] = float(local_distances.min() / 1000)
        zero = local_distances == 0
        if zero.any():
            values = local_values[zero]
            estimates[row] = float(values.mean())
            spread[row] = float(values.std(ddof=0))
            continue
        weights = 1 / np.power(local_distances, config.power)
        estimate = float(np.average(local_values, weights=weights))
        estimates[row] = estimate
        spread[row] = float(
            np.sqrt(np.average(np.square(local_values - estimate), weights=weights))
        )
    return estimates, spread, nearest_km, counts


# aphiam-M3 (idw-residual-interpolation)
def interpolate_residuals(
    comparison: pd.DataFrame,
    grid: gpd.GeoDataFrame,
    config: GridConfig,
    *,
    model_column: str = "TotalPM25",
) -> gpd.GeoDataFrame:
    """Interpolate monitor residuals to grid centroids with IDW in the monitors' UTM zone."""
    monitor_points = gpd.GeoDataFrame(
        comparison.copy(),
        geometry=gpd.points_from_xy(
            comparison["longitude"],
            comparison["latitude"],
        ),
        crs="EPSG:4326",
    )
    local = monitor_points.estimate_utm_crs()
    monitor_points = monitor_points.to_crs(local)
    projected_grid = grid.to_crs(local)
    centroids = projected_grid.geometry.centroid
    source_xy = np.column_stack(
        [monitor_points.geometry.x.to_numpy(), monitor_points.geometry.y.to_numpy()]
    )
    target_xy = np.column_stack([centroids.x.to_numpy(), centroids.y.to_numpy()])
    estimates, spread, nearest_km, counts = idw_values(
        source_xy,
        comparison["residual_ugm3"].to_numpy(dtype=float),
        target_xy,
        config,
    )
    result = grid.copy()
    result["residual_surface_ugm3"] = estimates
    result["residual_spread_ugm3"] = spread
    result["nearest_monitor_km"] = nearest_km
    result["interpolation_monitor_count"] = counts
    result["fused_pm25_unbounded_ugm3"] = result[model_column] + result["residual_surface_ugm3"]
    result["fused_floor_applied"] = result["fused_pm25_unbounded_ugm3"].lt(0)
    result["fused_pm25_ugm3"] = result["fused_pm25_unbounded_ugm3"].clip(lower=0)
    result["residual_interpolation_method"] = config.interpolation
    return result


def _leave_one_out_diagnostics(
    comparison: pd.DataFrame,
    config: GridConfig,
) -> dict[str, float | int | None]:
    residuals = comparison["residual_ugm3"].to_numpy(dtype=float)
    diagnostics: dict[str, float | int | None] = {
        "monitor_count": len(comparison),
        "mean_residual_ugm3": float(residuals.mean()),
        "rmse_ugm3": float(np.sqrt(np.mean(np.square(residuals)))),
        "loo_fused_rmse_ugm3": None,
    }
    if len(comparison) < 2:
        return diagnostics
    points = gpd.GeoSeries(
        gpd.points_from_xy(comparison["longitude"], comparison["latitude"]),
        crs="EPSG:4326",
    )
    points = points.to_crs(points.estimate_utm_crs())
    xy = np.column_stack([points.x.to_numpy(), points.y.to_numpy()])
    predicted = np.full(len(comparison), np.nan)
    for index in range(len(comparison)):
        mask = np.arange(len(comparison)) != index
        estimate, _, _, _ = idw_values(
            xy[mask],
            residuals[mask],
            xy[index : index + 1],
            config,
        )
        predicted[index] = estimate[0]
    valid = np.isfinite(predicted)
    if valid.any():
        residual = residuals[valid] - predicted[valid]
        diagnostics["loo_fused_rmse_ugm3"] = float(np.sqrt(np.mean(np.square(residual))))
    return diagnostics


def cell_residuals(comparison: pd.DataFrame) -> pd.DataFrame:
    """One row per InMAP grid cell holding a compared monitor: its monitors' mean residual.

    Monitors in one cell all meet the same modeled value, so per-monitor statistics weight
    a cell by how many monitors it holds, but the per-cell statistics weight every cell once.
    """
    return (
        comparison.groupby("grid_cell_id", sort=True)
        .agg(
            monitor_count=("residual_ugm3", "size"),
            observed_pm25_ugm3=("observed_pm25_ugm3", "mean"),
            modeled_pm25_ugm3=("modeled_pm25_ugm3", "mean"),
            residual_ugm3=("residual_ugm3", "mean"),
        )
        .reset_index()
    )


def _cell_diagnostics(cells: pd.DataFrame) -> dict[str, Any]:
    bias = cells["residual_ugm3"].to_numpy(dtype=float)
    shared = cells["monitor_count"].gt(1)
    return {
        "per_cell": {
            "cell_count": len(cells),
            "mean_residual_ugm3": float(bias.mean()),
            "rmse_ugm3": float(np.sqrt(np.mean(np.square(bias)))),
        },
        "cells_with_multiple_monitors": int(shared.sum()),
        "monitors_in_shared_cells": int(cells.loc[shared, "monitor_count"].sum()),
    }


def _by_station_type(comparison: pd.DataFrame) -> dict[str, dict[str, float | int]] | None:
    """Residual statistics per station type. A missing station type is reported as unknown."""
    if "station_type" not in comparison:
        return None
    labels = station_type_labels(comparison["station_type"]).fillna("unknown")
    result = {}
    for label, bias in comparison["residual_ugm3"].astype(float).groupby(labels):
        result[str(label)] = {
            "monitor_count": len(bias),
            "mean_residual_ugm3": float(bias.mean()),
            "rmse_ugm3": float(np.sqrt(np.mean(np.square(bias)))),
        }
    return result


def _residual_diagnostics(comparison: pd.DataFrame, config: GridConfig) -> dict[str, Any]:
    diagnostics: dict[str, Any] = dict(_leave_one_out_diagnostics(comparison, config))
    diagnostics.update(_cell_diagnostics(cell_residuals(comparison)))
    diagnostics["by_station_type"] = _by_station_type(comparison)
    return diagnostics


def observation_table(directory: Path, manifest: dict[str, Any]) -> Path:
    """The table file an output manifest names, relative to the manifest."""
    return Path(directory) / manifest["table"]["path"]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def table_problems(directory: Path, manifest: dict[str, Any], annual: pd.DataFrame) -> list[str]:
    """Where the table disagrees with the ``table.sha256`` and ``table.rows`` of its manifest.

    A manifest that leaves either out is not checked on it (``check-package`` warns).
    """
    entry = manifest.get("table") or {}
    table = observation_table(directory, manifest)
    problems = []
    expected = entry.get("sha256")
    if expected:
        actual = file_sha256(table)
        if actual != str(expected).strip().lower():
            problems.append(
                f"{table.name} has sha256 {actual}, but manifest.json says {expected}: "
                "the table changed after the manifest was written"
            )
    rows = entry.get("rows")
    if rows is not None:
        try:
            matches = int(rows) == len(annual)
        except (TypeError, ValueError):
            matches = False
        if not matches:
            problems.append(f"{table.name} has {len(annual)} rows, but manifest.json says {rows}")
    return problems


# aphiam-S5 (airquality-obs-1-read-for-one-release)
def _as_v2(annual: pd.DataFrame, manifest: dict[str, Any]) -> tuple[pd.DataFrame, dict]:
    """A version 1 table and manifest under version 2's names (``V1_NAMES``)."""
    annual = annual.rename(columns=V1_NAMES).drop(columns="site_type_native", errors="ignore")
    manifest = dict(manifest)
    manifest["required_columns"] = [
        V1_NAMES.get(column, column) for column in manifest.get("required_columns") or []
    ]
    if isinstance(manifest.get("coverage"), list):
        manifest["coverage"] = [
            {
                ("by_station_type" if key == "by_site_type" else key): value
                for key, value in entry.items()
            }
            if isinstance(entry, dict)
            else entry
            for entry in manifest["coverage"]
        ]
    return annual, manifest


# aphiam-S1 (airquality-obs-2-station-names)
def read_observations(
    directory: Path, *, verify: bool = True
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The monitor table of an ``aphiam/airquality-obs/2`` output, and its manifest.

    A version 1 output is read too, under version 2's names (``V1_NAMES``). With ``verify``
    (the default) the table's sha256 and row count must match the manifest's
    ``table.sha256`` and ``table.rows``. A mismatch raises ``ValueError``.
    """
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") not in (SCHEMA, SCHEMA_V1):
        raise ValueError(
            f"{manifest_path} has schema {manifest.get('schema')!r}, not {SCHEMA} (or {SCHEMA_V1})"
        )
    table = observation_table(directory, manifest)
    annual = pd.read_parquet(table) if table.suffix == ".parquet" else pd.read_csv(table)
    required = manifest.get("required_columns") or []
    missing = [column for column in required if column not in annual.columns]
    if missing:
        raise ValueError(f"{table} lacks required columns {missing}")
    if verify:
        problems = table_problems(directory, manifest, annual)
        if problems:
            raise ValueError("; ".join(problems))
    if manifest.get("schema") == SCHEMA_V1:
        annual, manifest = _as_v2(annual, manifest)
    return annual, manifest


def _near_monitors(grid: gpd.GeoDataFrame, annual: pd.DataFrame, config: GridConfig):
    """Grid cells within reach of a monitor (a global grid is mostly far from any)."""
    margin = config.max_distance_km / 100  # degrees, generous at every latitude
    lon, lat = annual["longitude"].dropna(), annual["latitude"].dropna()
    west, east = lon.min() - margin * 2, lon.max() + margin * 2
    south, north = lat.min() - margin, lat.max() + margin
    return grid.to_crs("EPSG:4326").cx[west:east, south:north]


def _some(ids: Iterable[Any], limit: int = 10) -> str:
    ids = [str(value) for value in ids]
    shown = ", ".join(ids[:limit])
    return shown + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def compare_inmap(
    *,
    observations_dir: Path,
    inmap_output: Path,
    year: int,
    output_dir: Path,
    pollutant: str = "PM25",
    config: GridConfig | None = None,
    max_unlocated_share: float = DEFAULT_MAX_UNLOCATED_SHARE,
    exclude_station_types: Iterable[str] = DEFAULT_EXCLUDED_STATION_TYPES,
    observed_column: str = "annual_mean",
    inmap_iterations: int | None = None,
) -> Path:
    """Compare one InMAP simulation with the monitors of ``year`` and return the manifest path.

    ``inmap_iterations`` is the simulation's fixed iteration count (0 for a run to
    convergence). The manifest records whether InMAP converged, and None when it is not given.

    Raises ``ValueError`` when the table repeats a monitor for the year and pollutant, when
    the share of analysis-ready monitors without coordinates, or the share of selected
    monitors outside the InMAP grid, is above ``max_unlocated_share``. Writes the
    comparison, the residual grid, ``monitors_excluded.csv`` (every monitor of the year and
    pollutant left out, with its reason), ``cell_residuals.csv`` and ``manifest.json``,
    whose ``selection`` counts each step.

    The previous run's files (``OUTPUT_FILES``) are removed first, so a run that stops
    leaves no older result that the methods paragraph, the report or the app would take
    for one the current data and settings produced.
    """
    config = config or GridConfig()
    exclude_station_types = tuple(exclude_station_types)
    for name in OUTPUT_FILES.values():
        (output_dir / name).unlink(missing_ok=True)
    annual, source = read_observations(observations_dir)
    if year not in set(annual["year"]):
        raise ValueError(f"the monitor data has no {year}; it covers {sorted(set(annual.year))}")
    rows = _rows_of(annual, year, pollutant)
    # Monitors are matched to grid cells by ID below, so a repeated ID would be miscounted.
    repeated = rows.loc[rows["station_id"].duplicated(keep=False), "station_id"].unique()
    if len(repeated):
        raise ValueError(
            f"the monitor table repeats {len(repeated)} {pollutant} monitors in {year}: "
            f"{_some(repeated)}. (station_id, year, pollutant) must be unique "
            "(docs/schemas/airquality-obs.md)"
        )
    selected, summary, excluded = select_monitors(
        annual,
        year=year,
        pollutant=pollutant,
        observed_column=observed_column,
        exclude_station_types=exclude_station_types,
    )
    unlocated_share = summary["ready_unlocated_share"]
    if unlocated_share is not None and unlocated_share > max_unlocated_share:
        # The same rows as the count: ready and unlocated, whatever their first reason.
        unlocated = rows.loc[as_bool(rows["analysis_ready"]) & ~_located(rows), "station_id"]
        raise ValueError(
            f"{summary['ready_unlocated']} of {summary['analysis_ready']} analysis-ready "
            f"{pollutant} monitors in {year} have no coordinates ({unlocated_share:.1%}), "
            f"more than compare.max_unlocated_share ({max_unlocated_share:.1%}). Locate "
            "them in the air quality package, or raise compare.max_unlocated_share in the "
            f"region config to accept the loss. Without coordinates: {_some(unlocated)}"
        )
    if selected.empty:
        raise ValueError(
            f"No {pollutant} monitor of {year} is left to compare: {summary['analysis_ready']} "
            f"analysis-ready, {summary['with_coordinates']} with a value and coordinates, "
            f"{summary['station_type_excluded']} of excluded station types {list(exclude_station_types)}"
        )
    grid = _near_monitors(gpd.read_file(inmap_output), annual, config)
    comparison, prepared_grid = monitor_grid_comparison(
        selected, grid, year=year, pollutant=pollutant, observed_column=observed_column
    )
    used = set(comparison["station_id"])
    outside = [value for value in selected["station_id"] if value not in used]
    if len(comparison) + len(outside) != len(selected):
        raise ValueError(
            f"{len(selected)} monitors were selected, but {len(comparison)} were compared and "
            f"{len(outside)} counted outside the grid; the selection would not add up"
        )
    outside_share = len(outside) / len(selected)
    if outside_share > max_unlocated_share:
        raise ValueError(
            f"{len(outside)} of {len(selected)} selected {pollutant} monitors in {year} fall "
            f"outside the InMAP grid or in cells without a model value ({outside_share:.1%}), "
            f"more than compare.max_unlocated_share ({max_unlocated_share:.1%}): "
            f"{_some(outside)}"
        )
    outside_rows = selected.loc[
        selected["station_id"].isin(outside), excluded.columns.drop("reason")
    ]
    excluded = pd.concat(
        [excluded, outside_rows.assign(reason="outside_grid")[excluded.columns]],
        ignore_index=True,
    )
    fused = interpolate_residuals(comparison, prepared_grid, config)
    fused["evaluation_year"] = year
    fused["monitor_pollutant"] = pollutant

    diagnostics = _residual_diagnostics(comparison, config)
    diagnostics["all_stations"] = None
    if summary["station_type_excluded"]:
        # The same statistics with the excluded station types put back, as a sensitivity case.
        every_station, every_summary, _ = select_monitors(
            annual,
            year=year,
            pollutant=pollutant,
            observed_column=observed_column,
            exclude_station_types=(),
        )
        every_comparison, _ = monitor_grid_comparison(
            every_station, grid, year=year, pollutant=pollutant, observed_column=observed_column
        )
        diagnostics["all_stations"] = _residual_diagnostics(every_comparison, config) | {
            "selected": every_summary["selected"],
            "outside_grid": every_summary["selected"] - len(every_comparison),
        }

    output_dir.mkdir(parents=True, exist_ok=True)
    gpkg_path = output_dir / OUTPUT_FILES["fused_grid"]
    comparison_csv = output_dir / OUTPUT_FILES["comparison"]
    excluded_csv = output_dir / OUTPUT_FILES["excluded"]
    cells_csv = output_dir / OUTPUT_FILES["cells"]
    _atomic_gpkg(fused, gpkg_path, "pm25_fused")
    _atomic_csv(comparison, comparison_csv)
    _atomic_csv(excluded, excluded_csv)
    _atomic_csv(cell_residuals(comparison), cells_csv)
    table = source.get("table") or {}
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "year": year,
        "pollutant": pollutant,
        "inmap_output": str(inmap_output),
        "inmap_converged": None if inmap_iterations is None else inmap_iterations == 0,
        "inmap_note": (
            None
            if not inmap_iterations
            else f"InMAP stopped after {inmap_iterations} iterations: a diagnostic, not a result."
        ),
        "observations": {
            "producer": source.get("producer"),
            "dataset": source.get("dataset"),
            "table_sha256": file_sha256(observation_table(observations_dir, source)),
            "table_rows": len(annual),
            # False when the manifest gave no sha256 to check the table against.
            "table_sha256_checked": bool(table.get("sha256")),
            "qc": source.get("qc"),
            "coverage": source.get("coverage"),
            "inputs": source.get("inputs"),
        },
        "selection": summary
        | {
            "outside_grid": len(outside),
            "used": len(comparison),
            "threshold": max_unlocated_share,
        },
        "outputs": {
            "comparison": comparison_csv.name,
            "fused_grid": gpkg_path.name,
            "excluded": excluded_csv.name,
            "cells": cells_csv.name,
        },
        "interpolation": {
            "method": config.interpolation,
            "neighbor_count": config.neighbor_count,
            "power": config.power,
            "max_distance_km": config.max_distance_km,
            "interpolated_quantity": "observed_minus_modeled_monitor_residual",
        },
        "diagnostics": diagnostics,
        "note": (
            "InMAP holds only the region's own emissions; the residual also holds foreign "
            "and natural sources."
        ),
        "grid_cells": len(fused),
        "grid_cells_with_residual_surface": int(fused["residual_surface_ugm3"].notna().sum()),
    }
    path = output_dir / OUTPUT_FILES["manifest"]
    _atomic_json(path, payload)
    return path
