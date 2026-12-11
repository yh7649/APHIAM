"""PM2.5 for each admin unit: InMAP cells averaged over the people living in them.

InMAP reports one concentration per grid cell, and each Global InMAP cell carries its own
population (``TotalPop``). An admin unit's concentration is the population-weighted mean over
the intersections of cells with it::

    intersection          = cell ∩ admin unit
    people(intersection)  = TotalPop(cell) × area(intersection) / area(cell)
    C(admin unit)         = Σ people(intersection) × C(cell) / Σ people(intersection)

A cell crossing a boundary splits its people between the admin units by area, assuming they
are spread evenly inside the cell. A cell larger than an admin unit gives that admin unit its
own value. An admin unit whose intersections hold no people (an uninhabited island, say)
falls back to the area-weighted mean, and ``weighting`` says so. The cell populations only
weight the mean. The population counts of the health step come from the health baseline and
GCAM.

``health/README.md`` describes the method for model users.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from aphiam.inmap.outputs import COMPONENTS

CONCENTRATIONS = ("TotalPM25", *COMPONENTS)
# InMAP's own TotalPM25, kept beside the corrected one when the health step applies a
# correction (aphiam-M4). The components are never corrected.
RAW_TOTAL = "TotalPM25_raw"
EQUAL_AREA = "EPSG:6933"


def concentration_columns(cells: gpd.GeoDataFrame | pd.DataFrame) -> list[str]:
    """The concentrations to average: TotalPM25, its components, and the raw total if kept."""
    return [*CONCENTRATIONS, *([RAW_TOTAL] if RAW_TOTAL in cells else [])]


def unit_pieces(cells: gpd.GeoDataFrame, units: gpd.GeoDataFrame) -> pd.DataFrame:
    """Every non-empty cell ∩ admin unit intersection, with its share of the cell's people."""
    west, south, east, north = units.to_crs(cells.crs).total_bounds
    cells = cells.cx[west:east, south:north].to_crs(EQUAL_AREA)
    units = units[["admin_id", "geometry"]].to_crs(EQUAL_AREA)
    cells = cells.assign(cell=np.arange(len(cells)), cell_area=cells.geometry.area)
    pairs = gpd.sjoin(cells, units, predicate="intersects", how="inner")
    unit_geometry = units.geometry.to_numpy()[pairs["index_right"].to_numpy()]
    pieces = shapely.intersection(pairs.geometry.to_numpy(), unit_geometry)
    pairs = pd.DataFrame(pairs.drop(columns=["geometry", "index_right"]))
    pairs["piece_area"] = shapely.area(pieces)
    pairs = pairs.loc[pairs["piece_area"] > 0].copy()
    pairs["people"] = pairs["TotalPop"] * pairs["piece_area"] / pairs["cell_area"]
    return pairs


def admin_exposure(cells: gpd.GeoDataFrame, units: gpd.GeoDataFrame) -> pd.DataFrame:
    """One row per admin unit: population-weighted concentrations and how they were weighted."""
    pieces = unit_pieces(cells, units)
    missing = sorted(set(units["admin_id"]) - set(pieces["admin_id"]))
    if missing:
        raise ValueError(f"InMAP output does not cover admin units {missing[:5]}")
    rows = []
    for admin_id, group in pieces.groupby("admin_id", sort=True):
        people = group["people"].to_numpy()
        by_people = people.sum() > 0
        weights = people if by_people else group["piece_area"].to_numpy()
        row = {
            "admin_id": admin_id,
            "weighting": "population" if by_people else "area",
            "inmap_population": float(people.sum()),
            "cells": int(group["cell"].nunique()),
        }
        for column in concentration_columns(group):
            row[column] = float(np.average(group[column].to_numpy(), weights=weights))
        rows.append(row)
    return pd.DataFrame(rows)
