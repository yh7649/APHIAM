"""Raw and corrected PM2.5 against monitors, with metrics fixed in the config beforehand.

The monitors are the comparison step's: the air quality package's annual means, selected
with the same rules and exclusions (``compare.monitors.select_monitors``, the region
config's ``compare:`` options). Each field is sampled in the cell holding each monitor.

With M modeled and O observed over N monitors (the glossary's evaluation statistics)::

    n          N
    mean_bias  (1/N) Σ (M - O)                 µg/m³, positive = overprediction
    nmb        Σ (M - O) / Σ O × 100           %
    nme        Σ |M - O| / Σ O × 100           %
    rmse       sqrt((1/N) Σ (M - O)²)          µg/m³
    r          Pearson correlation of M and O

Metrics are given for all monitors and by station type. When the target is built from the
same monitors, the corrected field is also evaluated leave-one-out: each monitor's
corrected value comes from a residual surface built without it (``corrected_loo``).
"""

from __future__ import annotations

from typing import Any, Iterable

import geopandas as gpd
import numpy as np
import pandas as pd

from aphiam.compare.monitors import (
    GridConfig,
    idw_values,
    monitor_grid_comparison,
    select_monitors,
    station_type_labels,
)

UNITS = {
    "n": "monitors",
    "mean_bias": "ug/m3",
    "nmb": "percent",
    "nme": "percent",
    "rmse": "ug/m3",
    "r": "1",
}


def metrics(
    modeled: Iterable[float], observed: Iterable[float], names: Iterable[str]
) -> dict[str, float | int | None]:
    """The named statistics of ``modeled`` against ``observed`` (pairs with both values)."""
    m = np.asarray(list(modeled), dtype=float)
    o = np.asarray(list(observed), dtype=float)
    keep = np.isfinite(m) & np.isfinite(o)
    m, o = m[keep], o[keep]
    difference = m - o
    total = o.sum()
    values: dict[str, float | int | None] = {
        "n": int(len(m)),
        "mean_bias": float(difference.mean()) if len(m) else None,
        "nmb": float(difference.sum() / total * 100) if len(m) and total else None,
        "nme": float(np.abs(difference).sum() / total * 100) if len(m) and total else None,
        "rmse": float(np.sqrt(np.mean(np.square(difference)))) if len(m) else None,
        "r": (
            float(np.corrcoef(m, o)[0, 1])
            if len(m) > 1 and np.std(m) > 0 and np.std(o) > 0
            else None
        ),
    }
    return {name: values[name] for name in names}


def sample_at_monitors(
    annual: pd.DataFrame,
    grid: gpd.GeoDataFrame,
    fields: dict[str, np.ndarray],
    *,
    year: int,
    observed_column: str,
    exclude_station_types: Iterable[str],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """One row per selected monitor inside the grid, with each field's value in its cell."""
    selected, summary, _ = select_monitors(
        annual,
        year=year,
        observed_column=observed_column,
        exclude_station_types=exclude_station_types,
    )
    if selected.empty:
        raise ValueError(f"no monitor of {year} is left to evaluate the correction with")
    sampling = grid[["geometry"]].copy()
    sampling["TotalPM25"] = 0.0
    comparison, _ = monitor_grid_comparison(
        selected, sampling, year=year, observed_column=observed_column
    )
    position = comparison["grid_cell_id"].astype(int).to_numpy()
    rows = pd.DataFrame(
        {
            "station_id": comparison["station_id"].to_numpy(),
            "station_type": (
                station_type_labels(comparison["station_type"]).to_numpy()
                if "station_type" in comparison
                else "unknown"
            ),
            "latitude": comparison["latitude"].to_numpy(dtype=float),
            "longitude": comparison["longitude"].to_numpy(dtype=float),
            "observed": comparison[observed_column].to_numpy(dtype=float),
            "cell": position,
        }
    )
    for name, values in fields.items():
        rows[name] = np.asarray(values, dtype=float)[position]
    summary = summary | {"evaluated": len(rows), "outside_grid": len(selected) - len(rows)}
    return rows, summary


def leave_one_out(rows: pd.DataFrame, raw: str = "raw", config: GridConfig | None = None):
    """Each monitor's corrected value from the residuals of the other monitors (aphiam-M3).

    The value is raw plus the inverse-distance-weighted residual of the others, floored at
    zero. A ratio term made from the same surface gives the same value in the base run.
    """
    config = config or GridConfig()
    residual = (rows["observed"] - rows[raw]).to_numpy(dtype=float)
    points = gpd.GeoSeries(
        gpd.points_from_xy(rows["longitude"], rows["latitude"]), crs="EPSG:4326"
    )
    points = points.to_crs(points.estimate_utm_crs())
    xy = np.column_stack([points.x.to_numpy(), points.y.to_numpy()])
    predicted = np.full(len(rows), np.nan)
    for index in range(len(rows)):
        others = np.arange(len(rows)) != index
        if not others.any():
            continue
        estimate, _, _, _ = idw_values(xy[others], residual[others], xy[index : index + 1], config)
        predicted[index] = estimate[0]
    corrected = rows[raw].to_numpy(dtype=float) + predicted
    return np.clip(corrected, 0, None)


def metric_table(rows: pd.DataFrame, fields: Iterable[str], names: Iterable[str]) -> pd.DataFrame:
    """One row per field and monitor group (all, then each station type)."""
    names = list(names)
    out = []
    groups = [("all", rows)] + [
        (f"station_type:{label}", group) for label, group in rows.groupby("station_type")
    ]
    for field in fields:
        for group, members in groups:
            out.append(
                {"field": field, "monitors": group}
                | metrics(members[field], members["observed"], names)
            )
    return pd.DataFrame(out)
