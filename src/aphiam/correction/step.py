"""The correct step: correction terms per InMAP cell, their evaluation and their manifest.

``build_correction`` takes a base field (one of the run's own InMAP simulations, or an
external InMAP output), puts a target field on the run grid (satellite files, a regridded
table, or monitor residuals interpolated as in aphiam-M3 (idw-residual-interpolation)),
computes the terms (``terms.py``), evaluates the raw and corrected base-year field against
monitors (``evaluation.py``), and writes, in ``correction/`` of the run folder:

- ``terms.gpkg``: one row per cell of the domain with its polygon, run grid position
  (``cell``), ``base_pm25``, ``target_pm25``, ``target_valid_share``, ``term`` and
  ``term_status``
- ``evaluation.csv``: the configured metrics of each field, for all monitors and by station
  type
- ``evaluation_monitors.csv``: each evaluated monitor's observed, raw and corrected values
- ``manifest.json``: every setting, every input file's SHA-256, the base run's record, the
  grids and the counts

``check_current`` is what the health step calls to make sure the terms it reads were made
with the current config, base run and target files, and are not the monitor residual
surface, which aphiam-M3 (idw-residual-interpolation) keeps out of the health step.
aphiam-M4 (health-uses-bias-corrected-pm25), aphiam-M5 (where-the-correction-runs).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd

from aphiam.compare.monitors import (
    GridConfig,
    file_sha256,
    interpolate_residuals,
    monitor_grid_comparison,
    select_monitors,
)
from aphiam.correction import evaluation as ev
from aphiam.correction.fields import (
    domain_cells,
    grid_fingerprint,
    match_by_bounds,
    raster_cell_means,
    regrid_area_weighted,
    regridded_table,
    require_rectangles,
    same_grid,
)
from aphiam.correction.settings import CorrectionError, CorrectionSettings
from aphiam.correction.terms import (
    MANIFEST_FILE,
    TERMS_FILE,
    CorrectionTerms,
    apply_terms,
    compute_terms,
    counts,
    fill_nearest,
    write_terms,
)

OUTPUT_FILES = {
    "manifest": MANIFEST_FILE,
    "terms": TERMS_FILE,
    "evaluation": "evaluation.csv",
    "monitors": "evaluation_monitors.csv",
}
SHAPEFILE_PARTS = (".shp", ".shx", ".dbf", ".prj", ".cpg")
# A base regridded from another grid gives a cell a value only when its cells with a value
# cover this share of the cell, so a cell on the base grid's edge is not given the mean of a
# sliver. aphiam-M6 (correction-cell-rules).
BASE_MIN_COVERAGE = 0.999
DECISIONS = ["aphiam-M4", "aphiam-M5", "aphiam-M6", "aphiam-M7"]


def shapefile_sha256(path: Path) -> dict[str, str]:
    """SHA-256 of a shapefile's parts. The values are in ``.dbf``, the cells in ``.shp``."""
    return {
        part.name: file_sha256(part)
        for suffix in SHAPEFILE_PARTS
        if (part := path.with_suffix(suffix)).is_file()
    }


def read_base(path: Path, column: str) -> gpd.GeoDataFrame:
    """An external InMAP output: its cells and ``column`` (TotalPM25)."""
    frame = gpd.read_file(path)
    if column not in frame:
        raise CorrectionError(f"{path} has no {column} column (it has {list(frame.columns)})")
    if frame.crs is None:
        raise CorrectionError(f"{path} has no CRS")
    frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def _json_safe(value: Any) -> Any:
    """``value`` with NaN and infinite floats as None, so the manifest is strict JSON."""
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _label(years: tuple[int, ...]) -> str:
    return (
        "-".join(str(year) for year in (years[0], years[-1])) if len(years) > 1 else str(years[0])
    )


class _Target:
    """The target field on the domain cells, one year set at a time, reading each year once."""

    def __init__(
        self,
        settings: CorrectionSettings,
        cells: gpd.GeoDataFrame,
        files: dict[int, list[Path]],
    ) -> None:
        self.settings = settings
        self.target = settings.target
        self.cells = cells
        self.files = files
        self.by_year: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self.regridded = False
        # False only for a table already on the run grid, which has no valid shares.
        self.min_valid_share_applied = True
        self._bounds: np.ndarray | None = None

    def _satellite_year(self, year: int) -> tuple[np.ndarray, np.ndarray]:
        if self._bounds is None:
            self._bounds = require_rectangles(self.cells, "the run grid")
        if year not in self.by_year:
            (path,) = self.files[year]
            means, shares = raster_cell_means(self._bounds, path, self.target.variable)
            means = np.where(shares >= float(self.target.min_valid_share or 0), means, np.nan)
            means = np.where(shares > 0, means, np.nan)
            self.by_year[year] = (means, shares)
        return self.by_year[year]

    def field(self, years: tuple[int, ...]) -> pd.DataFrame:
        """``target_pm25``, ``target_valid_share`` and ``target_years_with_value`` per cell."""
        if self.target.kind == "satellite":
            stacked = [self._satellite_year(year) for year in years]
            means = np.vstack([m for m, _ in stacked])
            shares = np.vstack([s for _, s in stacked])
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # a cell with no valid year
                target = np.nanmean(means, axis=0)
            return pd.DataFrame(
                {
                    "target_pm25": target,
                    "target_valid_share": shares.mean(axis=0),
                    "target_years_with_value": np.isfinite(means).sum(axis=0),
                }
            )
        paths = sorted({path for year in years for path in self.files[year]})
        table = regridded_table(paths, years, self.target.column)
        matched = match_by_bounds(self.cells, table)
        if matched is not None:
            if float(self.target.min_valid_share or 0) > 0:
                raise CorrectionError(
                    "the regridded target table is on this run's grid, so it has no valid "
                    "share per cell and min_valid_share cannot be applied. Set "
                    "correction.target.min_valid_share: 0 to use its values as they are."
                )
            self.min_valid_share_applied = False
            value = np.where(
                matched >= 0, table["target_pm25"].to_numpy()[np.clip(matched, 0, None)], np.nan
            )
            count = np.where(
                matched >= 0, table["years_with_value"].to_numpy()[np.clip(matched, 0, None)], 0
            )
            return pd.DataFrame(
                {
                    "target_pm25": value,
                    "target_valid_share": np.where(np.isfinite(value), 1.0, 0.0),
                    "target_years_with_value": count,
                }
            )
        if self.settings.grid_mismatch != "area_weighted":
            raise CorrectionError(
                "the regridded target table is on another grid than this run's InMAP grid. "
                "Set correction.grid_mismatch: area_weighted to regrid it by area, or use a "
                "table on this grid."
            )
        self.regridded = True
        moved = regrid_area_weighted(table, self.cells, ["target_pm25", "years_with_value"])
        share = moved["target_pm25_coverage"].to_numpy()
        value = np.where(
            share >= float(self.target.min_valid_share or 0), moved["target_pm25"], np.nan
        )
        return pd.DataFrame(
            {
                "target_pm25": np.where(share > 0, value, np.nan),
                "target_valid_share": share,
                "target_years_with_value": moved["years_with_value"].round().fillna(0).to_numpy(),
            }
        )


def _monitor_target(
    cells: gpd.GeoDataFrame,
    base: np.ndarray,
    annual: pd.DataFrame,
    *,
    year: int,
    compare: dict[str, Any],
) -> pd.DataFrame:
    """Base plus the monitors' interpolated residuals (aphiam-M3), on the domain cells."""
    selected, _, _ = select_monitors(
        annual,
        year=year,
        observed_column=compare["observed_column"],
        exclude_station_types=compare["exclude_station_types"],
    )
    grid = cells[["geometry"]].reset_index(drop=True).copy()
    grid["TotalPM25"] = base
    comparison, prepared = monitor_grid_comparison(
        selected, grid, year=year, observed_column=compare["observed_column"]
    )
    surface = interpolate_residuals(comparison, prepared, GridConfig())
    residual = surface["residual_surface_ugm3"].to_numpy(dtype=float)
    return pd.DataFrame(
        {
            "target_pm25": base + residual,
            "target_valid_share": np.where(np.isfinite(residual), 1.0, 0.0),
            "target_years_with_value": np.where(np.isfinite(residual), 1, 0),
        }
    )


def _terms(
    settings: CorrectionSettings, cells: gpd.GeoDataFrame, base: np.ndarray, target: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    term, status = compute_terms(base, target, settings.form)
    if settings.missing == "nearest":
        term, status = fill_nearest(term, status, cells)
    return term, status


def build_correction(
    settings: CorrectionSettings,
    *,
    run_grid: gpd.GeoDataFrame,
    base: gpd.GeoDataFrame,
    base_record: dict[str, Any],
    domain_bounds: tuple[float, float, float, float],
    output_dir: Path,
    target_files: dict[int, list[Path]] | None = None,
    annual: pd.DataFrame | None = None,
    observations: dict[str, Any] | None = None,
    compare: dict[str, Any] | None = None,
    evaluated: gpd.GeoDataFrame | None = None,
    evaluated_record: dict[str, Any] | None = None,
) -> Path:
    """Write the correction terms, their evaluation and manifest. Return the manifest path.

    ``run_grid`` is an InMAP output of this run (the grid the terms are applied on).
    ``base`` holds ``settings.base.column``. ``annual`` is the air quality package's monitor
    table (None skips the evaluation, unless the target is monitors, which needs it).
    ``evaluated`` is the run's own output evaluated raw and corrected (default: ``base``,
    which must then be on the run grid). ``compare`` holds the region's ``compare`` options.
    """
    for name in OUTPUT_FILES.values():
        (output_dir / name).unlink(missing_ok=True)
    compare = compare or {
        "observed_column": "annual_mean",
        "exclude_station_types": ("traffic", "industrial"),
    }
    column = settings.base.column
    run_fp, base_fp = grid_fingerprint(run_grid), grid_fingerprint(base)
    domain = domain_cells(run_grid, domain_bounds, settings.domain_margin_degrees)
    if not len(domain):
        raise CorrectionError(f"no cell of the run grid touches the domain {domain_bounds}")
    cells = run_grid.iloc[domain][["geometry"]].reset_index(drop=True)

    base_regridded = not same_grid(base_fp, run_fp)
    if base_regridded:
        if settings.grid_mismatch != "area_weighted":
            raise CorrectionError(
                f"the base run is on another grid ({base_fp['cells']} cells) than this run's "
                f"InMAP output ({run_fp['cells']} cells). Set correction.grid_mismatch: "
                "area_weighted to regrid it by area, or use a base run on this grid."
            )
        moved = regrid_area_weighted(base, cells, [column])
        base_coverage = moved[f"{column}_coverage"].to_numpy(dtype=float)
        base_values = np.where(
            base_coverage >= BASE_MIN_COVERAGE, moved[column].to_numpy(dtype=float), np.nan
        )
    else:
        base_values = base[column].to_numpy(dtype=float)[domain]
        base_coverage = np.where(np.isfinite(base_values), 1.0, 0.0)

    target_kind = settings.target.kind
    reader = None
    if target_kind == "monitors":
        if annual is None:
            raise CorrectionError("a monitor target needs the air quality package's monitors")
        target = _monitor_target(
            cells, base_values, annual, year=settings.target.years[0], compare=compare
        )
    else:
        reader = _Target(settings, cells, target_files or {})
        target = reader.field(settings.target.years)
    term, status = _terms(settings, cells, base_values, target["target_pm25"].to_numpy())
    base_corrected, base_clamped = apply_terms(base_values, term, settings.form)

    frame = gpd.GeoDataFrame(
        {
            "cell": domain,
            "base_pm25": base_values,
            "base_coverage": base_coverage,
            **{name: target[name].to_numpy() for name in target.columns},
            "term": term,
            "term_status": status.astype(str),
        },
        geometry=cells.geometry.to_numpy(),
        crs=run_grid.crs,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    write_terms(output_dir / OUTPUT_FILES["terms"], frame)

    evaluation: dict[str, Any] = {"metrics": list(settings.evaluation.metrics)}
    evaluation["held_out"] = settings.evaluation.held_out
    scenario_year = None
    if evaluated is None and not base_regridded:
        evaluated, evaluated_record = base, base_record
    evaluated_column = column if evaluated is base else "TotalPM25"
    if evaluated is not None:
        scenario_year = {k: (evaluated_record or {}).get(k) for k in ("scenario", "year", "path")}
    if annual is None:
        evaluation["skipped"] = "no air quality package, so nothing to evaluate against"
    elif evaluated is None:
        evaluation["skipped"] = "no InMAP output of this run on the run grid to evaluate"
    else:
        if not same_grid(grid_fingerprint(evaluated), run_fp):
            raise CorrectionError("the evaluated InMAP output is not on the run grid")
        raw = evaluated[evaluated_column].to_numpy(dtype=float)[domain]
        fields = {"raw": raw, "corrected": apply_terms(raw, term, settings.form)[0]}
        # alternative_years needs a file target (settings.py), so reader is set.
        for years in settings.evaluation.alternative_years if reader is not None else ():
            alt_term, _ = _terms(settings, cells, base_values, reader.field(years)["target_pm25"])
            fields[f"corrected_years_{_label(years)}"] = apply_terms(raw, alt_term, settings.form)[
                0
            ]
        year = int((evaluated_record or {}).get("year") or settings.evaluation_run()[1])
        if year not in set(pd.to_numeric(annual["year"], errors="coerce")):
            raise CorrectionError(f"the monitor table has no {year} to evaluate against")
        rows, selection = ev.sample_at_monitors(
            annual,
            cells,
            fields,
            year=year,
            observed_column=compare["observed_column"],
            exclude_station_types=compare["exclude_station_types"],
        )
        names = list(fields)
        if settings.evaluation.held_out == "leave_one_out":
            rows["corrected_loo"] = ev.leave_one_out(rows)
            names.append("corrected_loo")
        table = ev.metric_table(rows, names, settings.evaluation.metrics)
        table.to_csv(output_dir / OUTPUT_FILES["evaluation"], index=False)
        rows.to_csv(output_dir / OUTPUT_FILES["monitors"], index=False)
        overall = table.loc[table["monitors"].eq("all")].set_index("field")
        evaluation |= {
            "year": year,
            "selection": selection,
            "overall": json.loads(overall.drop(columns="monitors").to_json(orient="index")),
            "units": {name: ev.UNITS[name] for name in settings.evaluation.metrics},
            "observations": observations,
        }

    files = []
    for year, paths in sorted((target_files or {}).items()):
        files += [{"year": year, "path": str(path), "sha256": file_sha256(path)} for path in paths]
    tally = counts(status, len(run_grid))
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "decisions": DECISIONS,
        "status": settings.status,
        "form": settings.form,
        "missing": settings.missing,
        "grid_mismatch": settings.grid_mismatch,
        "config": settings.block,
        "config_sha256": settings.sha256,
        "base": base_record | {"column": column},
        "target": {
            "kind": target_kind,
            "product": settings.target.product,
            "years": list(settings.target.years),
            "variable": settings.target.variable,
            "min_valid_share": settings.target.min_valid_share,
            "min_valid_share_applied": bool(reader is None or reader.min_valid_share_applied),
            "files": files,
            "regridded": bool(reader is not None and reader.regridded),
        },
        "grid": {
            "run": run_fp,
            "base": base_fp,
            "base_regridded": base_regridded,
            "method": "area_weighted_exact_overlap" if base_regridded else None,
            "base_min_coverage": BASE_MIN_COVERAGE if base_regridded else None,
            "crs": str(run_grid.crs),
        },
        "domain": {
            "bounds": [float(value) for value in domain_bounds],
            "margin_degrees": settings.domain_margin_degrees,
            "cells": int(len(domain)),
        },
        "counts": tally | {"base_clamped_to_zero": int(base_clamped.sum())},
        "base_corrected_mean_pm25": (
            float(np.nanmean(base_corrected)) if np.isfinite(base_corrected).any() else None
        ),
        "evaluated_run": scenario_year,
        "evaluation": evaluation,
        "outputs": {
            name: path for name, path in OUTPUT_FILES.items() if (output_dir / path).is_file()
        }
        | {"manifest": MANIFEST_FILE},
    }
    path = output_dir / MANIFEST_FILE
    partial = path.with_suffix(".json.part")
    text = json.dumps(_json_safe(manifest), indent=2, ensure_ascii=False, allow_nan=False)
    partial.write_text(text + "\n", "utf-8")
    partial.replace(path)
    return path


def _file_checksums(files: list[dict[str, Any]], years: tuple[int, ...]) -> dict[int, list[str]]:
    found: dict[int, list[str]] = {}
    for item in files:
        if int(item["year"]) in years:
            found.setdefault(int(item["year"]), []).append(str(item["sha256"]))
    return {year: sorted(values) for year, values in found.items()}


def check_current(terms: CorrectionTerms, settings: CorrectionSettings, run_dir: Path) -> None:
    """Refuse terms the health step must not apply.

    That is terms made with another ``correction:`` block, from a base run or target files
    that have changed since (found again through the block's settings, so a changed ``.env``
    value is caught), or from a monitor target, whose residual surface aphiam-M3
    (idw-residual-interpolation) keeps out of the health step. A base run of this run is
    found under ``run_dir``, so a run folder copied to another machine still checks.
    """
    from aphiam.correction import settings as correction

    rerun = "Run the correct step again (aphiam run correct)."
    manifest = terms.manifest
    if manifest.get("config_sha256") != settings.sha256:
        raise CorrectionError(
            "the correction terms were made with another correction: block than the region "
            f"config's now. {rerun}"
        )
    target = manifest.get("target") or {}
    if target.get("kind") == "monitors":
        raise CorrectionError(
            "the correction's target is the monitors, so its corrected field is the monitor "
            "residual surface, which never feeds the health step (aphiam-M3 "
            "(idw-residual-interpolation)). Keep it as a diagnostic, or use a satellite or "
            "table target."
        )
    base = manifest.get("base") or {}
    recorded = base.get("sha256") or {}
    if base.get("kind") == "run" and base.get("path"):
        path = Path(run_dir) / str(base["path"])
    elif base.get("kind") == "shapefile":
        path = correction.base_path(settings.base)
    else:
        path = None
    if path is not None and recorded and shapefile_sha256(path) != recorded:
        raise CorrectionError(
            f"the correction's base run {path} is not the one its terms were made from. {rerun}"
        )
    if settings.target.kind != "monitors":
        years = settings.target.years
        now = correction.target_files(settings.target, years)
        found = {year: sorted(file_sha256(p) for p in paths) for year, paths in now.items()}
        if found != _file_checksums(target.get("files") or [], years):
            raise CorrectionError(
                "the correction's target files are not the ones its terms were made from "
                f"(another folder, or a file replaced). {rerun}"
            )
