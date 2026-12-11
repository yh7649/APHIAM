"""The region config's ``correction:`` block, read and checked before anything runs.

Which base run, which target, which form and which satellite years the correction uses are
modeling choices (aphiam-M5 (where-the-correction-runs) is open), and so are the cell rules
``missing`` and ``domain_margin_degrees`` (aphiam-M6 (correction-cell-rules) is open). So the
block must name each of them, and nothing here picks one for the user. The one default is
``grid_mismatch: refuse``, which only stops a run.

Files the correction reads (satellite files, an external InMAP output, a regridded table)
are never written into a tracked config as machine paths. The block names a setting
(``files_setting`` or ``path_setting``) whose value, in ``.env`` or the environment, is the
folder or file on this machine. ``path`` and ``files_dir`` give one directly, for a user's
own config. ``README.md`` in this folder shows the block.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import glob
import hashlib
import json
from pathlib import Path
import re
from typing import Any

FORMS = ("additive", "ratio")
STATUSES = ("provisional", "decided")
BASE_KINDS = ("run", "shapefile")
TARGET_KINDS = ("satellite", "regridded_csv", "monitors")
MISSING = ("none", "nearest")
GRID_MISMATCH = ("refuse", "area_weighted")
METRICS = ("n", "mean_bias", "nmb", "nme", "rmse", "r")
# external_target: APHIAM does not build the target from these monitors. That is not an
#   out-of-sample test, because the target product may have been fit to them (WashU's satellite
#   PM2.5 is calibrated to ground monitors, aphiam-M7 (satellite-pixel-area-average)).
# leave_one_out: the target is built from monitors, so each is predicted from the others.
HELD_OUT = ("external_target", "leave_one_out")
SETTING_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


class CorrectionError(RuntimeError):
    """The correction block, its files or its base run cannot support the correction."""


@dataclass(frozen=True)
class Base:
    kind: str
    scenario: str | None = None
    year: int | None = None
    path: str | None = None
    path_setting: str | None = None
    column: str = "TotalPM25"


@dataclass(frozen=True)
class Target:
    kind: str
    years: tuple[int, ...] = ()
    variable: str | None = None
    files_setting: str | None = None
    files_dir: str | None = None
    file_pattern: str | None = None
    min_valid_share: float | None = None
    column: str = "PM25"
    product: str | None = None


@dataclass(frozen=True)
class Evaluation:
    metrics: tuple[str, ...]
    held_out: str
    scenario: str | None = None
    year: int | None = None
    alternative_years: tuple[tuple[int, ...], ...] = ()


@dataclass(frozen=True)
class CorrectionSettings:
    status: str
    form: str
    base: Base
    target: Target
    evaluation: Evaluation
    missing: str
    domain_margin_degrees: float
    grid_mismatch: str = "refuse"
    block: dict[str, Any] = field(default_factory=dict)

    @property
    def sha256(self) -> str:
        """The block's checksum, so the health step can tell its terms are current."""
        return config_sha256(self.block)

    def evaluation_run(self) -> tuple[str, int]:
        """The scenario-year evaluated raw and corrected: the base run unless named."""
        scenario = self.evaluation.scenario or self.base.scenario
        year = self.evaluation.year or self.base.year
        if scenario is None or year is None:
            raise CorrectionError(
                "correction.evaluation needs scenario and year when the base is not one of "
                "the run's own scenario-years"
            )
        return scenario, int(year)


def config_sha256(block: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(block, sort_keys=True, default=str).encode()).hexdigest()


def _choice(block: dict[str, Any], key: str, choices: tuple[str, ...], where: str) -> str:
    value = block.get(key)
    if value is None:
        raise CorrectionError(f"{where} needs {key}: one of {', '.join(choices)}")
    if value not in choices:
        raise CorrectionError(f"{where}.{key} is one of {', '.join(choices)}, not {value!r}")
    return str(value)


def _setting(block: dict[str, Any], key: str, where: str) -> str | None:
    value = block.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not SETTING_NAME.match(value):
        raise CorrectionError(
            f"{where}.{key} names a setting such as APHIAM_SATELLITE_PM25_DIR, not {value!r}"
        )
    return value


def _years(value: Any, where: str) -> tuple[int, ...]:
    if not isinstance(value, list) or not value:
        raise CorrectionError(f"{where} needs a list of years, not {value!r}")
    try:
        return tuple(sorted({int(year) for year in value}))
    except (TypeError, ValueError) as error:
        raise CorrectionError(f"{where} needs a list of years, not {value!r}") from error


def _base(block: Any, where: str) -> Base:
    if not isinstance(block, dict):
        raise CorrectionError(f"{where} needs base: with kind run or shapefile")
    kind = _choice(block, "kind", BASE_KINDS, f"{where}.base")
    if kind == "run":
        if not block.get("scenario") or not block.get("year"):
            raise CorrectionError(f"{where}.base of kind run needs scenario and year")
        return Base(kind, scenario=str(block["scenario"]), year=int(block["year"]))
    path = block.get("path")
    setting = _setting(block, "path_setting", f"{where}.base")
    if not path and not setting:
        raise CorrectionError(f"{where}.base of kind shapefile needs path or path_setting")
    return Base(
        kind,
        path=str(path) if path else None,
        path_setting=setting,
        column=str(block.get("column", "TotalPM25")),
    )


def _target(block: Any, where: str) -> Target:
    if not isinstance(block, dict):
        raise CorrectionError(f"{where} needs target: with kind {', '.join(TARGET_KINDS)}")
    here = f"{where}.target"
    kind = _choice(block, "kind", TARGET_KINDS, here)
    years = _years(block.get("years"), f"{here}.years")
    if kind == "monitors":
        if len(years) != 1:
            raise CorrectionError(f"{here} of kind monitors takes one year, not {list(years)}")
        return Target(kind, years=years)
    setting = _setting(block, "files_setting", here)
    folder = block.get("files_dir")
    if not setting and not folder:
        raise CorrectionError(f"{here} needs files_setting (a .env setting) or files_dir")
    pattern = block.get("file_pattern")
    if not isinstance(pattern, str) or not pattern:
        raise CorrectionError(f"{here} needs file_pattern, e.g. a name with {{year}} in it")
    share = block.get("min_valid_share")
    if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 <= share <= 1:
        raise CorrectionError(
            f"{here} needs min_valid_share, a number from 0 to 1: the share of a cell that "
            f"must hold valid target values for the cell to get one, not {share!r}"
        )
    variable = block.get("variable")
    if kind == "satellite" and not variable:
        raise CorrectionError(f"{here} of kind satellite needs variable (e.g. PM25)")
    return Target(
        kind,
        years=years,
        variable=str(variable) if variable else None,
        files_setting=setting,
        files_dir=str(folder) if folder else None,
        file_pattern=pattern,
        min_valid_share=float(share),
        column=str(block.get("column", "PM25")),
        product=str(block["product"]) if block.get("product") else None,
    )


def _evaluation(block: Any, where: str, target: Target) -> Evaluation:
    here = f"{where}.evaluation"
    if not isinstance(block, dict):
        raise CorrectionError(f"{where} needs evaluation: with metrics and held_out")
    metrics = block.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise CorrectionError(f"{here} needs metrics, a list from {', '.join(METRICS)}")
    unknown = [name for name in metrics if name not in METRICS]
    if unknown:
        raise CorrectionError(f"{here}.metrics names {unknown}. Choose from {', '.join(METRICS)}")
    held_out = _choice(block, "held_out", HELD_OUT, here)
    if target.kind == "monitors" and held_out != "leave_one_out":
        raise CorrectionError(
            f"{here}.held_out must be leave_one_out when the target is monitors: the same "
            "monitors cannot evaluate a field built from them"
        )
    if target.kind != "monitors" and held_out != "external_target":
        raise CorrectionError(
            f"{here}.held_out must be external_target when the target is not monitors"
        )
    alternatives = block.get("alternative_years") or []
    if alternatives and target.kind == "monitors":
        raise CorrectionError(f"{here}.alternative_years needs a satellite or table target")
    if not isinstance(alternatives, list):
        raise CorrectionError(f"{here}.alternative_years is a list of year lists")
    return Evaluation(
        metrics=tuple(metrics),
        held_out=held_out,
        scenario=str(block["scenario"]) if block.get("scenario") else None,
        year=int(block["year"]) if block.get("year") else None,
        alternative_years=tuple(
            _years(years, f"{here}.alternative_years") for years in alternatives
        ),
    )


def parse(block: Any, *, where: str = "correction") -> CorrectionSettings:
    """The checked settings of a ``correction:`` block. Raises ``CorrectionError``."""
    if not isinstance(block, dict):
        raise CorrectionError(f"{where} must be a mapping")
    status = _choice(block, "status", STATUSES, where)
    form = _choice(block, "form", FORMS, where)
    target = _target(block.get("target"), where)
    missing = _choice(block, "missing", MISSING, where)
    mismatch = block.get("grid_mismatch", "refuse")
    if mismatch not in GRID_MISMATCH:
        raise CorrectionError(
            f"{where}.grid_mismatch is one of {', '.join(GRID_MISMATCH)}, not {mismatch!r}"
        )
    margin = block.get("domain_margin_degrees")
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or margin < 0:
        raise CorrectionError(
            f"{where} needs domain_margin_degrees, a number of 0 or more: how far past the "
            f"health baseline's bounding box cells are corrected, not {margin!r}"
        )
    return CorrectionSettings(
        status=status,
        form=form,
        base=_base(block.get("base"), where),
        target=target,
        evaluation=_evaluation(block.get("evaluation"), where, target),
        missing=missing,
        domain_margin_degrees=float(margin),
        grid_mismatch=str(mismatch),
        block=dict(block),
    )


def _setting_value(name: str) -> str:
    from aphiam.run.credentials import current

    return current(name).strip()


def _where_set(name: str) -> str:
    return f"{name} (in .env, or the environment)"


def base_path(base: Base) -> Path:
    """The external InMAP output a shapefile base names. Raises when it is not there."""
    if base.path:
        path = Path(base.path).expanduser()
    else:
        value = _setting_value(str(base.path_setting))
        if not value:
            raise CorrectionError(
                f"the correction's base InMAP output is not set: put its path in "
                f"{_where_set(str(base.path_setting))}"
            )
        path = Path(value).expanduser()
    if not path.is_file():
        raise CorrectionError(f"the correction's base InMAP output is missing: {path}")
    return path


def target_folder(target: Target) -> Path:
    if target.files_dir:
        folder = Path(target.files_dir).expanduser()
    else:
        value = _setting_value(str(target.files_setting))
        if not value:
            what = "satellite PM2.5 files" if target.kind == "satellite" else "target tables"
            raise CorrectionError(
                f"the correction's {what} are not set: put the folder that holds them in "
                f"{_where_set(str(target.files_setting))}. APHIAM never downloads them "
                "(docs/project/data_provenance.md)."
            )
        folder = Path(value).expanduser()
    if not folder.is_dir():
        raise CorrectionError(f"the correction's target folder is missing: {folder}")
    return folder


def target_files(target: Target, years: tuple[int, ...] | None = None) -> dict[int, list[Path]]:
    """The files of each target year, from ``file_pattern`` (``{year}`` and globs allowed).

    A satellite target needs exactly one file a year. A table target may keep every year in
    one file, so its files are read and filtered by their ``year`` column.
    """
    folder = target_folder(target)
    years = years or target.years
    found: dict[int, list[Path]] = {}
    missing = []
    for year in years:
        pattern = str(target.file_pattern).replace("{year}", str(year))
        paths = sorted(Path(p) for p in glob.glob(str(folder / pattern)))
        if not paths:
            missing.append(f"{year}: {folder / pattern}")
        elif target.kind == "satellite" and len(paths) > 1:
            raise CorrectionError(f"more than one satellite file for {year}: {paths}")
        found[year] = paths
    if missing:
        raise CorrectionError(
            "the correction's target files are missing for " + "; ".join(missing)
        )
    return found
