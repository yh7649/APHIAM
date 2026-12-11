"""Correction terms per InMAP cell: computed from a base run and a target, and applied.

For each cell of the domain, with B the base run's PM2.5 and T the target (satellite PM2.5,
say)::

    additive:  term = T - B         corrected = max(raw + term, 0)
    ratio:     term = T / B         corrected = max(raw × term, 0)

A cell without a base value (``no_base``: a null in the base run, or a regridded base that
does not cover the cell) or a target value (``no_target``) gets no term (``missing: none``,
the cell keeps its raw value and is flagged) or the term of the nearest cell that has one
(``missing: nearest``). A ratio needs B > 0, so a cell where B is 0 or less gets no term
either. Cells outside the domain get no term and keep their raw values. ``term_status`` says which applies to each cell, and
every count is reported.

The terms are kept with their cells' polygons and the run grid's fingerprint
(``fields.grid_fingerprint``), and applying them to an output on any other grid is refused.
aphiam-M4 (health-uses-bias-corrected-pm25), aphiam-M5 (where-the-correction-runs).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from aphiam.correction.fields import EQUAL_AREA, grid_fingerprint, same_grid
from aphiam.correction.settings import CorrectionError

TERMS_FILE = "terms.gpkg"
TERMS_LAYER = "correction_terms"
MANIFEST_FILE = "manifest.json"
# What each cell's term is, in the order counts are reported.
STATUSES = ("target", "nearest", "no_base", "no_target", "base_not_positive", "outside_domain")
# The statuses ``missing: nearest`` fills from the nearest cell with a term.
FILLED = ("no_base", "no_target")


def compute_terms(
    base: np.ndarray, target: np.ndarray, form: str
) -> tuple[np.ndarray, np.ndarray]:
    """Each cell's term and status (``target``, ``no_base``, ``no_target`` or
    ``base_not_positive``)."""
    base = np.asarray(base, dtype=float)
    target = np.asarray(target, dtype=float)
    status = np.where(np.isfinite(target), "target", "no_target").astype(object)
    status[~np.isfinite(base)] = "no_base"
    if form == "additive":
        term = target - base
    elif form == "ratio":
        positive = np.isfinite(base) & (base > 0)
        status[(status == "target") & ~positive] = "base_not_positive"
        with np.errstate(divide="ignore", invalid="ignore"):
            term = np.where(positive, target / np.where(positive, base, 1.0), np.nan)
    else:
        raise CorrectionError(f"unknown correction form {form!r}")
    term = np.where(status == "target", term, np.nan)
    return term, status


# aphiam-M6 (correction-cell-rules)
def fill_nearest(
    term: np.ndarray, status: np.ndarray, cells: gpd.GeoDataFrame
) -> tuple[np.ndarray, np.ndarray]:
    """Give each cell without a base or target value the nearest cell's term (by centroid).

    A ratio cell whose base is not positive keeps no term.
    """
    term, status = term.copy(), status.copy()
    has = np.isfinite(term)
    lacks = ~has & np.isin(status.astype(str), FILLED)
    if not has.any() or not lacks.any():
        return term, status
    centroids = cells.geometry.to_crs(EQUAL_AREA).centroid
    xy = np.column_stack([centroids.x.to_numpy(), centroids.y.to_numpy()])
    _, nearest = cKDTree(xy[has]).query(xy[lacks], k=1)
    term[lacks] = term[has][nearest]
    status[lacks] = "nearest"
    return term, status


# aphiam-M6 (correction-cell-rules)
def apply_terms(raw: np.ndarray, term: np.ndarray, form: str) -> tuple[np.ndarray, np.ndarray]:
    """Corrected values and which cells were set to zero. A cell without a term stays raw."""
    raw = np.asarray(raw, dtype=float)
    term = np.asarray(term, dtype=float)
    has = np.isfinite(term)
    corrected = raw.copy()
    if form == "additive":
        corrected[has] = raw[has] + term[has]
    elif form == "ratio":
        corrected[has] = raw[has] * term[has]
    else:
        raise CorrectionError(f"unknown correction form {form!r}")
    clamped = corrected < 0
    corrected[clamped] = 0.0
    return corrected, clamped


def counts(status: np.ndarray, total_cells: int) -> dict[str, int]:
    """Cells by term status, with the cells outside the domain."""
    values, number = np.unique(np.asarray(status, dtype=str), return_counts=True)
    found = dict(zip(values.tolist(), number.tolist()))
    result = {name: int(found.get(name, 0)) for name in STATUSES if name != "outside_domain"}
    result["outside_domain"] = int(total_cells - len(status))
    result["corrected"] = result["target"] + result["nearest"]
    return result


@dataclass(frozen=True)
class CorrectionTerms:
    """The terms the correct step wrote, as the health step reads them."""

    form: str
    cells: np.ndarray  # positions in the run grid
    term: np.ndarray
    grid: dict[str, Any]
    manifest: dict[str, Any]

    def apply(self, output: gpd.GeoDataFrame, column: str = "TotalPM25") -> tuple[Any, int]:
        """``output`` with ``column`` corrected and the raw value in ``<column>_raw``.

        Returns the corrected frame and the number of cells set to zero. Refuses an output
        that is not on the grid the terms were made for.
        """
        found = grid_fingerprint(output)
        if not same_grid(found, self.grid):
            raise CorrectionError(
                f"the correction terms were made for a grid of {self.grid['cells']} cells, "
                f"but this InMAP output has {found['cells']} cells or other cell bounds. "
                "Run the correct step again for this grid."
            )
        raw = output[column].to_numpy(dtype=float)
        term = np.full(len(raw), np.nan)
        term[self.cells] = self.term
        corrected, clamped = apply_terms(raw, term, self.form)
        result = output.copy()
        result[f"{column}_raw"] = raw
        result[column] = corrected
        return result, int(clamped.sum())


def write_terms(path: Path, frame: gpd.GeoDataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.stem}.part.gpkg")
    partial.unlink(missing_ok=True)
    frame.to_file(partial, layer=TERMS_LAYER, driver="GPKG")
    partial.replace(path)


def read_terms(folder: Path) -> CorrectionTerms:
    """The terms and manifest in a correct step's output folder."""
    manifest_path = folder / MANIFEST_FILE
    if not manifest_path.is_file():
        raise CorrectionError(
            f"no correction terms in {folder}: run the correct step first (aphiam run correct)"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frame = gpd.read_file(folder / manifest["outputs"]["terms"], layer=TERMS_LAYER)
    frame = pd.DataFrame(frame.drop(columns="geometry"))
    return CorrectionTerms(
        form=str(manifest["form"]),
        cells=frame["cell"].to_numpy(dtype=int),
        term=frame["term"].to_numpy(dtype=float),
        grid=manifest["grid"]["run"],
        manifest=manifest,
    )
