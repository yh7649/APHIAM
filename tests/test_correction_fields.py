from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from scipy.io import netcdf_file
from shapely.geometry import box

from aphiam.correction.fields import (
    cell_means_on_lattice,
    domain_cells,
    grid_fingerprint,
    match_by_bounds,
    raster_cell_means,
    regrid_area_weighted,
    regridded_table,
    require_rectangles,
    same_grid,
)
from aphiam.correction.settings import CorrectionError


def _sin(lat: float) -> float:
    return float(np.sin(np.radians(lat)))


def write_netcdf(path: Path, values: np.ndarray, lon0: float, lat0: float, step: float) -> Path:
    """A satellite-like NetCDF file: PM25[lat, lon] on pixel centers, latitudes rising."""
    rows, columns = values.shape
    with netcdf_file(path, "w") as handle:
        handle.createDimension("lat", rows)
        handle.createDimension("lon", columns)
        lat = handle.createVariable("lat", "f8", ("lat",))
        lat[:] = lat0 + step * (np.arange(rows) + 0.5)
        lat.units = "degrees_north"
        lon = handle.createVariable("lon", "f8", ("lon",))
        lon[:] = lon0 + step * (np.arange(columns) + 0.5)
        lon.units = "degrees_east"
        pm = handle.createVariable("PM25", "f4", ("lat", "lon"))
        pm[:] = values.astype("f4")
    return path


def test_pixels_are_weighted_by_their_area_inside_the_cell() -> None:
    lon_edges = np.array([0.0, 1.0, 2.0])
    lat_edges = np.array([0.0, 1.0, 2.0])
    values = np.array([[10.0, 20.0], [30.0, 40.0]])  # [lat row, lon column]
    cells = np.array(
        [
            [0.0, 0.0, 2.0, 2.0],  # all four pixels
            [0.5, 0.0, 1.5, 1.0],  # half of each bottom pixel
            [0.0, 0.0, 1.0, 1.0],  # exactly one pixel
        ]
    )
    means, shares = cell_means_on_lattice(cells, values, lon_edges, lat_edges)
    low, high = _sin(1) - _sin(0), _sin(2) - _sin(1)  # a row's area per degree of longitude
    assert means[0] == pytest.approx(
        (10 * low + 20 * low + 30 * high + 40 * high) / (2 * (low + high))
    )
    assert means[1] == pytest.approx(15.0)
    assert means[2] == pytest.approx(10.0)
    assert shares == pytest.approx([1.0, 1.0, 1.0])


def test_invalid_pixels_are_skipped_and_lower_the_valid_share() -> None:
    lon_edges = np.array([0.0, 1.0, 2.0])
    lat_edges = np.array([0.0, 1.0])
    values = np.array([[np.nan, 8.0]])
    cells = np.array([[0.0, 0.0, 2.0, 1.0], [0.0, 0.0, 1.0, 1.0], [1.5, 0.0, 3.0, 1.0]])
    means, shares = cell_means_on_lattice(cells, values, lon_edges, lat_edges)
    assert means[0] == pytest.approx(8.0) and shares[0] == pytest.approx(0.5)
    assert np.isnan(means[1]) and shares[1] == 0.0
    # Half a valid pixel inside a cell that hangs off the raster: a third of the cell.
    assert means[2] == pytest.approx(8.0) and shares[2] == pytest.approx(1 / 3)


def test_a_netcdf_file_is_read_in_a_window_with_its_fill_value_masked(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    values = np.arange(1.0, 13.0).reshape(3, 4)  # latitudes 30-33, longitudes 120-124
    values[0, 0] = np.nan
    path = write_netcdf(tmp_path / "sat.nc", values, 120.0, 30.0, 1.0)
    cells = np.array(
        [[120.0, 30.0, 122.0, 31.0], [121.5, 31.0, 122.5, 32.0], [119.0, 32.0, 121.0, 33.0]]
    )
    means, shares = raster_cell_means(cells, path, "PM25")
    assert means[0] == pytest.approx(2.0) and shares[0] == pytest.approx(0.5)
    assert means[1] == pytest.approx((6.0 + 7.0) / 2)
    assert means[2] == pytest.approx(9.0) and shares[2] == pytest.approx(0.5)
    # GDAL writes the same lattice as NetCDF-4 (HDF5), the WashU files' format.
    import rasterio.shutil

    rasterio.shutil.copy(
        f"netcdf:{path}:PM25", tmp_path / "sat4.nc", driver="netCDF", FORMAT="NC4"
    )
    again, _ = raster_cell_means(cells, tmp_path / "sat4.nc", "PM25")
    assert again == pytest.approx(means, nan_ok=True)


def _grid(cells: list, values: list | None = None, crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    frame = gpd.GeoDataFrame(geometry=[box(*cell) for cell in cells], crs=crs)
    if values is not None:
        frame["TotalPM25"] = values
    return frame


def test_regridding_by_area_keeps_the_area_weighted_total() -> None:
    source = _grid(
        [(0, 0, 1, 1), (1, 0, 2, 1), (0, 1, 1, 2), (1, 1, 2, 2)], [4.0, 8.0, 12.0, np.nan]
    )
    source.loc[3, "TotalPM25"] = 16.0
    target = _grid([(0, 0, 0.5, 2), (0.5, 0, 2, 1), (0.5, 1, 2, 2), (0, 0, 1, 1)])
    moved = regrid_area_weighted(source, target, ["TotalPM25"])
    equal_area = "EPSG:6933"
    source_area = source.to_crs(equal_area).area.to_numpy()
    covering = target.iloc[:3].to_crs(equal_area).area.to_numpy()  # the first three tile it
    assert (moved["TotalPM25"][:3] * covering).sum() == pytest.approx(
        (source["TotalPM25"] * source_area).sum(), rel=1e-9
    )
    assert moved.loc[3, "TotalPM25"] == pytest.approx(4.0)  # the same cell
    assert moved["TotalPM25_coverage"].to_numpy() == pytest.approx([1.0] * 4)


def test_regridding_skips_source_cells_without_a_value() -> None:
    source = _grid([(0, 0, 1, 1), (1, 0, 2, 1)], [5.0, np.nan])
    moved = regrid_area_weighted(source, _grid([(0, 0, 2, 1), (3, 0, 4, 1)]), ["TotalPM25"])
    assert moved.loc[0, "TotalPM25"] == pytest.approx(5.0)
    assert moved.loc[0, "TotalPM25_coverage"] == pytest.approx(0.5, rel=1e-3)
    assert np.isnan(moved.loc[1, "TotalPM25"]) and moved.loc[1, "TotalPM25_coverage"] == 0


def test_grids_are_told_apart_by_their_cells() -> None:
    first = _grid([(0, 0, 1, 1), (1, 0, 2, 1)])
    assert same_grid(grid_fingerprint(first), grid_fingerprint(first.copy()))
    assert not same_grid(grid_fingerprint(first), grid_fingerprint(_grid([(0, 0, 1, 1)])))
    moved = _grid([(0, 0, 1, 1), (1, 0, 2.001, 1)])
    assert not same_grid(grid_fingerprint(first), grid_fingerprint(moved))
    assert list(domain_cells(first, (1.5, 0.2, 1.8, 0.8), 0.0)) == [1]
    assert list(domain_cells(first, (1.5, 0.2, 1.8, 0.8), 0.6)) == [0, 1]
    projected = first.to_crs("EPSG:3857")
    assert same_grid(grid_fingerprint(first), grid_fingerprint(projected))


def test_cells_that_are_not_rectangles_are_refused() -> None:
    from shapely.geometry import Polygon

    frame = gpd.GeoDataFrame(geometry=[Polygon([(0, 0), (1, 0), (0, 1)])], crs="EPSG:4326")
    with pytest.raises(CorrectionError, match="rectangles"):
        require_rectangles(frame, "the run grid")


def regridded_rows(cells: list, years: dict[int, list[float]]) -> pd.DataFrame:
    """Rows of a regridded satellite table (``REGRIDDED_COLUMNS``), on made-up cells."""
    rows = []
    for year, values in years.items():
        for index, ((west, south, east, north), value) in enumerate(zip(cells, values)):
            rows.append(
                {
                    "grid_id": index,
                    "year": year,
                    "valid_satellite_cells": 4,
                    "longitude": (west + east) / 2,
                    "latitude": (south + north) / 2,
                    "xmin": west,
                    "xmax": east,
                    "ymin": south,
                    "ymax": north,
                    "grid_width": east - west,
                    "grid_height": north - south,
                    "PM25": value,
                }
            )
    return pd.DataFrame(rows)


def test_a_regridded_table_is_averaged_over_years_and_matched_to_cells(tmp_path: Path) -> None:
    cells = [(0, 0, 1, 1), (1, 0, 2, 1)]
    regridded_rows(cells, {2019: [10.0, np.nan], 2020: [20.0, 30.0], 2021: [99.0, 99.0]}).to_csv(
        tmp_path / "sat.csv", index=False
    )
    table = regridded_table([tmp_path / "sat.csv"], [2019, 2020])
    assert table["target_pm25"].tolist() == pytest.approx([15.0, 30.0])
    assert table["years_with_value"].tolist() == [2, 1]
    grid = _grid([(1, 0, 2, 1), (0, 0, 1, 1), (5, 5, 6, 6)])
    assert match_by_bounds(grid, table).tolist() == [1, 0, -1]
    other = _grid([(0, 0, 2, 1)])
    assert match_by_bounds(other, table) is None
    with pytest.raises(CorrectionError, match="no rows"):
        regridded_table([tmp_path / "sat.csv"], [2018])


def test_a_table_on_the_same_nested_grid_matches_its_domain_cells(tmp_path: Path) -> None:
    # A coarse cell and a fine-cell corner of one nested grid. The domain is the coarse cell
    # A and the coarse cell D at its south-west corner. Their bounding box holds fine cells
    # E, F and G, which only touch A and D at their edges and are not in the domain.
    grid = {
        "A": (0, 0, 10, 10),
        "D": (-4, -4, 0, 0),
        "E": (-4, 0, -2, 2),
        "F": (-2, 0, 0, 2),
        "G": (-4, 2, 0, 10),
        "H": (0, -4, 10, 0),
    }
    regridded_rows(list(grid.values()), {2021: [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]}).to_csv(
        tmp_path / "sat.csv", index=False
    )
    table = regridded_table([tmp_path / "sat.csv"], [2021])
    domain = _grid([grid["A"], grid["D"]])
    assert match_by_bounds(domain, table).tolist() == [0, 1]
    # A table on a finer grid, with rows inside a domain cell, is another grid.
    finer = regridded_rows([(0, 0, 5, 10), (5, 0, 10, 10)], {2021: [1.0, 2.0]})
    finer.to_csv(tmp_path / "finer.csv", index=False)
    assert match_by_bounds(domain, regridded_table([tmp_path / "finer.csv"], [2021])) is None
