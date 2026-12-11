"""The TOML file that tells Global InMAP what to run for one scenario-year."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
import json
from pathlib import Path
import re
from typing import Any


def _safe_label(value: object) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value)).strip("_")


def _toml_string(value: object) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def write_config(*, config_path: Path, output_path: Path, **settings: Any) -> Path:
    """Write a Global InMAP v1.9.6 config for mixed point and grid emissions."""
    content = config_text(output_path=output_path, **settings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(content, encoding="utf-8")
    return config_path


def config_text(
    *,
    scenario: str,
    year: int,
    inventory_path: Path,
    inmap_data: Path,
    variable_grid_data: Path,
    population_file: Path,
    mortality_rate_file: Path,
    output_path: Path,
    num_iterations: int = 0,
    supplemental_inputs: Sequence[Mapping[str, Any]] = (),
    emission_units: str = "kg/year",
) -> str:
    """The config's text. Paths are written as given, so a cluster folder can write
    placeholders the job fills in on the cluster (inmap/cluster.py)."""
    if num_iterations < 0:
        raise ValueError("InMAP num_iterations must be zero or positive.")
    shapefiles = [Path(inventory_path)]
    coards = []
    for item in supplemental_inputs:
        if item["format"] == "shapefile":
            if item["units"] != emission_units:
                raise ValueError("All InMAP shapefiles in one run must use the same units.")
            shapefiles.append(Path(item["path"]))
        elif item["format"] == "coards":
            coards.append(item)
        else:
            raise ValueError(f"Unsupported supplemental InMAP format: {item['format']}")

    shapefile_values = ",\n  ".join(_toml_string(path) for path in shapefiles)
    coards_content = ""
    if coards:
        coards_units = {str(item["units"]) for item in coards}
        coards_years = {int(item["coards_year"]) for item in coards}
        if len(coards_units) != 1 or len(coards_years) != 1:
            raise ValueError("COARDS inputs in one InMAP simulation must share units and year.")
        by_sector: defaultdict[str, list[Path]] = defaultdict(list)
        for item in coards:
            by_sector[str(item["sector"])].append(Path(item["path"]))
        sector_lines = []
        for sector, paths in sorted(by_sector.items()):
            values = ", ".join(_toml_string(path) for path in sorted(paths))
            sector_lines.append(f"{_toml_string(sector)} = [{values}]")
        coards_content = f"""
[aep]
SrgSpecSMOKE = ""
GridRef = []

[aep.InventoryConfig]
InputUnits = {_toml_string(next(iter(coards_units)))}
COARDSYear = {next(iter(coards_years))}

[aep.InventoryConfig.COARDSFiles]
{chr(10).join(sector_lines)}

[aep.SpatialConfig]
InputSR = "+proj=longlat"
"""

    return f"""# Generated for {_safe_label(scenario)} {year}; Global InMAP only.
static = true
NumIterations = {num_iterations}
InMAPData = {_toml_string(inmap_data)}
VariableGridData = {_toml_string(variable_grid_data)}
EmissionsShapefiles = [
  {shapefile_values}
]
EmissionUnits = {_toml_string(emission_units)}
OutputFile = {_toml_string(output_path)}
LogFile = {_toml_string(output_path.with_suffix(".model.log"))}
{coards_content}

[OutputVariables]
PrimPM25 = "PrimaryPM25"
pSO4 = "pSO4"
pNO3 = "pNO3"
pNH4 = "pNH4"
SOA = "SOA"
TotalPM25 = "PrimaryPM25 + pSO4 + pNO3 + pNH4 + SOA"
TotalPop = "TotalPop"

[VarGrid]
# These domain parameters are pinned to the official Global InMAP v1.1.0
# sampleConfig.toml. They are required even when loading the prebuilt .gob grid.
VariableGridXo = -180.0
VariableGridYo = -90.0
VariableGridDx = 2.5
VariableGridDy = 2.0
Xnests = [140, 2, 2, 2, 2, 2, 2, 2]
Ynests = [84, 2, 2, 2, 2, 2, 2, 2]
HiResLayers = 8
GridProj = "+proj=longlat +units=degrees"
PopDensityThreshold = 55000000.0
PopThreshold = 100000.0
PopConcThreshold = 0.000000001
CensusFile = {_toml_string(population_file)}
CensusPopColumns = ["TotalPop"]
PopGridColumn = "TotalPop"
MortalityRateFile = {_toml_string(mortality_rate_file)}

# Deliberately empty: mortality is not a requested InMAP output. The official
# Global InMAP v1.1.0 evaluation archive does not distribute mortality data;
# APHIAM calculates health impacts from the region's health baseline.
[VarGrid.MortalityRateColumns]
"""
