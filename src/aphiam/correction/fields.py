"""PM2.5 fields on InMAP grids: which grid a field is on, and moving fields onto the run grid.

- ``grid_fingerprint`` identifies a grid by its cell count, CRS and cell bounds, so two
  outputs on the same InMAP grid match and any other grid is caught.
- ``domain_cells`` picks the cells that touch the region's bounding box plus a margin. Only
  they get correction terms, which keeps a global grid and a 0.01 degree global satellite
  file tractable.
- ``raster_cell_means`` averages a latitude-longitude raster (a satellite NetCDF file) over
  each cell, weighting every pixel by its area inside the cell and skipping invalid pixels.
  It also returns the share of each cell's area those valid pixels cover.
- ``regridded_table`` reads a target already averaged onto InMAP cells, from CSV tables
  with one row per cell and year (``REGRIDDED_COLUMNS``).
- ``regrid_area_weighted`` moves a field from one grid's cells to another's by exact
  polygon overlap.

Global InMAP cells are rectangles in longitude and latitude (``GridProj`` in
``inmap/run_config.py``). On a sphere such a rectangle's area is proportional to
``Δlongitude × (sin(north) − sin(south))``, which is how pixel parts are weighted.
"""

from __future__ import annotations

from collections.abc import Iterable
import hashlib
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from aphiam.correction.settings import CorrectionError

LONLAT = "EPSG:4326"
EQUAL_AREA = "EPSG:6933"
# Cell bounds are compared to this many decimal places of a degree (about 0.1 m).
BOUND_DECIMALS = 6
# Regridded satellite tables (target kind regridded_csv): one row per InMAP cell and year.
REGRIDDED_COLUMNS = (
    "grid_id",
    "year",
    "valid_satellite_cells",
    "longitude",
    "latitude",
    "xmin",
    "xmax",
    "ymin",
    "ymax",
    "grid_width",
    "grid_height",
    "PM25",
)


def lonlat_bounds(cells: gpd.GeoDataFrame) -> np.ndarray:
    """Each cell's (west, south, east, north) in degrees."""
    if cells.crs is None:
        raise CorrectionError("an InMAP grid has no CRS")
    geometry = cells.geometry if cells.crs.equals(LONLAT) else cells.to_crs(LONLAT).geometry
    return shapely.bounds(geometry.to_numpy())


def grid_fingerprint(cells: gpd.GeoDataFrame) -> dict[str, Any]:
    """Cell count and a checksum of every cell's bounds in degrees, in grid order."""
    bounds = np.round(lonlat_bounds(cells), BOUND_DECIMALS) + 0.0  # no negative zeros
    return {
        "cells": int(len(cells)),
        "bounds_sha256": hashlib.sha256(np.ascontiguousarray(bounds).tobytes()).hexdigest(),
    }


def same_grid(first: dict[str, Any], second: dict[str, Any]) -> bool:
    return first["cells"] == second["cells"] and first["bounds_sha256"] == second["bounds_sha256"]


def require_rectangles(cells: gpd.GeoDataFrame, what: str) -> np.ndarray:
    """Bounds of cells that are longitude-latitude rectangles. Anything else is refused."""
    bounds = lonlat_bounds(cells)
    geometry = cells.geometry if cells.crs.equals(LONLAT) else cells.to_crs(LONLAT).geometry
    area = shapely.area(geometry.to_numpy())
    box_area = (bounds[:, 2] - bounds[:, 0]) * (bounds[:, 3] - bounds[:, 1])
    if not np.allclose(area, box_area, rtol=1e-6, atol=1e-12):
        raise CorrectionError(
            f"{what} has cells that are not longitude-latitude rectangles. The satellite "
            "average assumes Global InMAP's rectangular cells"
        )
    return bounds


# aphiam-M6 (correction-cell-rules)
def domain_cells(
    cells: gpd.GeoDataFrame, bounds: Iterable[float], margin_degrees: float
) -> np.ndarray:
    """Positions of the cells that touch ``bounds`` (west, south, east, north) plus a margin."""
    west, south, east, north = (float(value) for value in bounds)
    cell = lonlat_bounds(cells)
    inside = (
        (cell[:, 2] >= west - margin_degrees)
        & (cell[:, 0] <= east + margin_degrees)
        & (cell[:, 3] >= south - margin_degrees)
        & (cell[:, 1] <= north + margin_degrees)
    )
    return np.flatnonzero(inside)


def _overlaps(low: float, high: float, edges: np.ndarray) -> tuple[int, int]:
    """First and one-past-last index of the intervals [edges[i], edges[i+1]] that overlap."""
    first = int(np.searchsorted(edges, low, side="right")) - 1
    last = int(np.searchsorted(edges, high, side="left"))
    return max(first, 0), min(last, len(edges) - 1)


# aphiam-M7 (satellite-pixel-area-average)
def cell_means_on_lattice(
    cell_bounds: np.ndarray,
    values: np.ndarray,
    lon_edges: np.ndarray,
    lat_edges: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Area-weighted means of valid pixels over each cell, and the valid share of each cell.

    ``values[row, column]`` spans longitudes ``lon_edges[column]`` to ``lon_edges[column+1]``
    and latitudes ``lat_edges[row]`` to ``lat_edges[row+1]``. Both edge arrays rise. A pixel
    that is NaN is invalid. A cell's valid share is the area of its valid pixel parts over
    its whole area, so a cell partly off the raster or over missing pixels has a share
    below 1. A cell with no valid pixel gets NaN and a share of 0.
    """
    sin_edges = np.sin(np.radians(lat_edges))
    means = np.full(len(cell_bounds), np.nan)
    shares = np.zeros(len(cell_bounds))
    for index, (west, south, east, north) in enumerate(cell_bounds):
        c0, c1 = _overlaps(west, east, lon_edges)
        r0, r1 = _overlaps(south, north, lat_edges)
        cell_area = (east - west) * (np.sin(np.radians(north)) - np.sin(np.radians(south)))
        if c1 <= c0 or r1 <= r0 or cell_area <= 0:
            continue
        widths = np.clip(
            np.minimum(east, lon_edges[c0 + 1 : c1 + 1]) - np.maximum(west, lon_edges[c0:c1]),
            0,
            None,
        )
        heights = np.clip(
            np.minimum(np.sin(np.radians(north)), sin_edges[r0 + 1 : r1 + 1])
            - np.maximum(np.sin(np.radians(south)), sin_edges[r0:r1]),
            0,
            None,
        )
        weights = np.outer(heights, widths)
        block = values[r0:r1, c0:c1]
        valid = np.isfinite(block) & (weights > 0)
        weight = weights[valid].sum()
        if weight <= 0:
            continue
        means[index] = float((block[valid] * weights[valid]).sum() / weight)
        shares[index] = float(weight / cell_area)
    return means, np.clip(shares, 0, 1)


def _raster_source(path: Path, variable: str | None) -> str:
    if variable and path.suffix.lower() in {".nc", ".nc4", ".netcdf"}:
        return f"netcdf:{path}:{variable}"
    return str(path)


def raster_cell_means(
    cell_bounds: np.ndarray, path: Path, variable: str | None
) -> tuple[np.ndarray, np.ndarray]:
    """``cell_means_on_lattice`` for a raster file, reading only the window the cells cover.

    The raster must be on a regular longitude-latitude lattice (a satellite NetCDF file such
    as WashU's V6.GL.02.04 CNN PM2.5, read with GDAL through rasterio). Its fill value, NaN
    and infinite values are invalid pixels, and its scale and offset are applied.
    """
    try:
        import rasterio
        from rasterio.windows import Window, from_bounds
    except ImportError as error:
        raise CorrectionError(
            'reading satellite files needs rasterio: pip install "aphiam[correction]"'
        ) from error
    west, south = cell_bounds[:, 0].min(), cell_bounds[:, 1].min()
    east, north = cell_bounds[:, 2].max(), cell_bounds[:, 3].max()
    with rasterio.open(_raster_source(path, variable)) as source:
        if source.crs is not None and not source.crs.is_geographic:
            raise CorrectionError(f"{path} is not on a longitude-latitude lattice")
        transform = source.transform
        if transform.b != 0 or transform.d != 0:
            raise CorrectionError(f"{path} is rotated, and the satellite average needs a lattice")
        wanted = from_bounds(west, south, east, north, transform)
        col0 = max(int(np.floor(wanted.col_off)), 0)
        row0 = max(int(np.floor(wanted.row_off)), 0)
        col1 = min(int(np.ceil(wanted.col_off + wanted.width)), source.width)
        row1 = min(int(np.ceil(wanted.row_off + wanted.height)), source.height)
        if col1 <= col0 or row1 <= row0:  # the cells lie off the raster
            return np.full(len(cell_bounds), np.nan), np.zeros(len(cell_bounds))
        window = Window(col0, row0, col1 - col0, row1 - row0)
        data = source.read(1, window=window, masked=True).astype("float64")
        scale, offset = source.scales[0], source.offsets[0]
        values = data.filled(np.nan) * scale + offset
        values[~np.isfinite(values)] = np.nan
    rows, columns = values.shape
    lon_edges = transform.c + transform.a * (col0 + np.arange(columns + 1))
    lat_edges = transform.f + transform.e * (row0 + np.arange(rows + 1))
    if transform.e < 0:  # north-up: flip so latitudes rise
        lat_edges, values = lat_edges[::-1], values[::-1, :]
    if transform.a < 0:
        lon_edges, values = lon_edges[::-1], values[:, ::-1]
    return cell_means_on_lattice(cell_bounds, values, lon_edges, lat_edges)


def regridded_table(paths: Iterable[Path], years: Iterable[int], column: str = "PM25"):
    """A target already averaged onto InMAP cells, from tables laid out as ``REGRIDDED_COLUMNS``.

    Returns a GeoDataFrame of cell rectangles (from ``xmin``, ``xmax``, ``ymin``, ``ymax``)
    with ``target_pm25``, the mean of ``column`` over ``years`` where a year has a value,
    ``years_with_value`` and ``valid_satellite_cells`` summed over those years.
    """
    frames = [pd.read_csv(path) for path in paths]
    table = pd.concat(frames, ignore_index=True)
    needed = ["year", "xmin", "xmax", "ymin", "ymax", column]
    missing = [name for name in needed if name not in table.columns]
    if missing:
        raise CorrectionError(f"the regridded target table lacks columns {missing}")
    years = sorted({int(year) for year in years})
    table = table.loc[table["year"].astype(int).isin(years)].copy()
    absent = sorted(set(years) - set(table["year"].astype(int)))
    if absent:
        raise CorrectionError(f"the regridded target table has no rows for {absent}")
    for name in ("xmin", "xmax", "ymin", "ymax"):
        table[name] = pd.to_numeric(table[name], errors="coerce").round(BOUND_DECIMALS)
    table[column] = pd.to_numeric(table[column], errors="coerce")
    if "valid_satellite_cells" not in table:
        table["valid_satellite_cells"] = np.nan
    keys = ["xmin", "ymin", "xmax", "ymax"]
    grouped = table.groupby(keys, sort=False).agg(
        target_pm25=(column, "mean"),
        years_with_value=(column, "count"),
        valid_satellite_cells=("valid_satellite_cells", "sum"),
    )
    grouped = grouped.reset_index()
    geometry = shapely.box(grouped["xmin"], grouped["ymin"], grouped["xmax"], grouped["ymax"])
    return gpd.GeoDataFrame(grouped, geometry=geometry, crs=LONLAT)


def match_by_bounds(cells: gpd.GeoDataFrame, table: gpd.GeoDataFrame) -> np.ndarray | None:
    """For each cell, the table row with the same bounds (-1 for none).

    None when a table row that overlaps some cell's interior matches no cell, meaning the
    table is on another grid. Rows that only touch the cells' edges, or lie elsewhere in
    their bounding box (finer cells beside a coarse edge cell of a nested grid), are ignored.
    """
    cell = np.round(lonlat_bounds(cells), BOUND_DECIMALS)
    rows = np.round(table[["xmin", "ymin", "xmax", "ymax"]].to_numpy(dtype=float), BOUND_DECIMALS)
    lookup = {tuple(row): position for position, row in enumerate(rows)}
    matched = np.array([lookup.get(tuple(row), -1) for row in cell], dtype=int)
    used = np.zeros(len(rows), dtype=bool)
    used[matched[matched >= 0]] = True
    unused = np.flatnonzero(~used & np.isfinite(rows).all(axis=1))
    if not len(unused):
        return matched
    tree = shapely.STRtree(shapely.box(cell[:, 0], cell[:, 1], cell[:, 2], cell[:, 3]))
    row_index, cell_index = tree.query(shapely.box(*rows[unused].T), predicate="intersects")
    first, second = rows[unused][row_index], cell[cell_index]
    width = np.minimum(first[:, 2], second[:, 2]) - np.maximum(first[:, 0], second[:, 0])
    height = np.minimum(first[:, 3], second[:, 3]) - np.maximum(first[:, 1], second[:, 1])
    tolerance = 10.0**-BOUND_DECIMALS
    if ((width > tolerance) & (height > tolerance)).any():
        return None
    return matched


def regrid_area_weighted(
    source: gpd.GeoDataFrame, target: gpd.GeoDataFrame, columns: list[str]
) -> pd.DataFrame:
    """Each target cell's area-weighted mean of ``columns`` over the source cells it overlaps.

    Overlaps are exact polygon intersections in an equal-area projection (EPSG:6933). For
    each column a source cell without a value is skipped. ``<column>_coverage`` is the share
    of the target cell's area covered by source cells with a value, and the mean is NaN where
    it is 0. Where both grids cover the same area completely, the area-weighted total of a
    column is the same on both grids.
    """
    west, south, east, north = target.to_crs(source.crs).total_bounds
    near = source.cx[west:east, south:north]  # a global source needs only the cells nearby
    src = near[[*columns, "geometry"]].to_crs(EQUAL_AREA).reset_index(drop=True)
    dst = gpd.GeoDataFrame(geometry=target.geometry.to_crs(EQUAL_AREA).reset_index(drop=True))
    dst["target_area"] = dst.geometry.area
    pairs = gpd.sjoin(dst, src, predicate="intersects", how="inner")
    pieces = shapely.intersection(
        pairs.geometry.to_numpy(), src.geometry.to_numpy()[pairs["index_right"].to_numpy()]
    )
    pairs = pd.DataFrame(pairs.drop(columns="geometry"))
    pairs["piece"] = shapely.area(pieces)
    pairs = pairs.loc[pairs["piece"] > 0]
    out = pd.DataFrame(index=range(len(dst)))
    for column in columns:
        valid = pairs.loc[pairs[column].notna()]
        weighted = (valid[column] * valid["piece"]).groupby(valid.index).sum()
        area = valid["piece"].groupby(valid.index).sum()
        out[column] = (weighted / area).reindex(out.index)
        out[f"{column}_coverage"] = (
            (area / dst["target_area"].reindex(area.index)).reindex(out.index).fillna(0.0)
        ).clip(upper=1.0)
    return out
