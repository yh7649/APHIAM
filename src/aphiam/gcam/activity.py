"""Extract every technology's input and output flows from a GCAM scenario.

Emissions data packages need two things from GCAM that its non-CO2 output cannot give:
the base-year activity of every emission group (fuel burned, tonnes made, nitrogen
applied) and the full list of technologies, including the ones the base year never runs.
The region's population comes with them, as one pseudo-technology. When a run takes its
emission masses from GCAM itself, GCAM's own non-CO2 emissions per technology are read too
(queries/emissions_by_technology.xq and ``read_emissions_xml``), on the same keys. A scenario
arrives either as a GCAM XML file (`.xml`, or a `.zip` holding one) or as a BaseX database
folder. Both readers produce the same tidy long table: queries/activity_by_technology.xq
for databases, and `read_activity_xml`, a streaming reader that follows that query rule by
rule, for XML files. aphiam.gcam.scenarios finds the dropped scenarios and calls
these.
"""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Sequence
import xml.sax
from xml.sax.handler import feature_external_ges

import pandas as pd

from aphiam.gcam.basex import run_query
from aphiam.gcam.xml_files import GcamXmlError, open_gcam_xml

QUERY_PATH = Path(__file__).resolve().parent / "queries" / "activity_by_technology.xq"
EMISSIONS_QUERY_PATH = Path(__file__).resolve().parent / "queries" / "emissions_by_technology.xq"
LIST_QUERY_PATH = Path(__file__).resolve().parent / "queries" / "list_scenarios.xq"
ACTIVITY_COLUMNS = [
    "scenario",
    "sector_type",
    "sector",
    "subsector",
    "technology",
    "flow",
    "flow_name",
    "unit",
    "year",
    "value",
]
# The element names queries/activity_by_technology.xq selects on.
SECTOR_TAGS = {
    "supplysector",
    "AgSupplySector",
    "pass-through-sector",
    "resource",
    "renewresource",
    "unlimited-resource",
}
TECHNOLOGY_TAGS = {
    "technology",
    "AgProductionTechnology",
    "UnmanagedLandTechnology",
    "tranTechnology",
    "pass-through-technology",
    "intermittent-technology",
    "resource-reserve-technology",
    "food-storage-technology",
}
VALUE_TAGS = {"demand-physical", "physical-output"}
# GCAM's own non-CO2 emissions per technology (queries/emissions_by_technology.xq).
EMISSIONS_COLUMNS = [
    "scenario",
    "sector_type",
    "sector",
    "subsector",
    "technology",
    "species",
    "unit",
    "year",
    "value",
]


class _Done(Exception):
    """Stops the parse once the target region has been read."""


class _ActivityHandler(xml.sax.ContentHandler):
    """Sum a region's input and output flows the way activity_by_technology.xq does.

    Sectors are the region's direct children with a sector tag. Technologies are any
    technology-tagged element inside a sector, and their subsector is the parent's name.
    Flows are a technology's direct children whose name starts with `input` or `output`.
    Values are a flow's direct `demand-physical` or `physical-output` children whose
    vintage is one of the requested years. Values are summed over every technology element
    sharing the same names, which adds up the vintages operating in a model year.
    """

    def __init__(self, *, region: str, years: Sequence[int]) -> None:
        super().__init__()
        self.region = region
        self.years = {str(year) for year in years}
        self.stack: list[str] = []
        self.names: list[str] = []
        self.scenario_name = ""
        self.scenario_date = ""
        self.model_version = ""
        self.regions: list[str] = []
        self.region_depth: int | None = None
        self.found = False
        self.sector: tuple[int, str, str] | None = None
        self.technologies: list[tuple[int, str, str]] = []
        self.flow: tuple[int, str, str] | None = None
        self.demographics_depth: int | None = None
        self.population: tuple[int, str, bool] | None = None
        self.capture: tuple[int, tuple[str, ...], str] | None = None
        self.text: list[str] = []
        self.totals: dict[tuple[str, ...], list] = {}
        self.population_rows: list[tuple[str, str, float]] = []

    def startElement(self, name: str, attrs: xml.sax.xmlreader.AttributesImpl) -> None:
        depth = len(self.stack)
        parent_name = self.names[-1] if self.names else ""
        self.stack.append(name)
        self.names.append(attrs.get("name", ""))
        if name == "scenario" and not self.scenario_name:
            self.scenario_name = attrs.get("name", "")
            self.scenario_date = attrs.get("date", "")
        elif name == "model-version" and not self.model_version:
            self.capture = (depth, ("model-version",), "")
            self.text = []
        if name == "region":
            region = attrs.get("name", "")
            self.regions.append(region)
            if region == self.region and not self.found:
                self.region_depth = depth
        if self.region_depth is None:
            return
        if depth == self.region_depth + 1:
            if name in SECTOR_TAGS:
                self.sector = (depth, name, attrs.get("name", ""))
            elif name == "demographics":
                self.demographics_depth = depth
        if self.sector is not None and name in TECHNOLOGY_TAGS:
            self.technologies.append((depth, attrs.get("name", ""), parent_name))
        elif (
            self.technologies
            and depth == self.technologies[-1][0] + 1
            and (name.startswith("input") or name.startswith("output"))
        ):
            kind = "input" if name.startswith("input") else "output"
            self.flow = (depth, kind, attrs.get("name", ""))
        elif (
            self.flow is not None
            and depth == self.flow[0] + 1
            and name in VALUE_TAGS
            and attrs.get("vintage") in self.years
        ):
            _, sector_type, sector = self.sector
            _, technology, subsector = self.technologies[-1]
            _, kind, flow_name = self.flow
            key = (sector_type, sector, subsector, technology, kind, flow_name)
            self.capture = (depth, (*key, attrs.get("vintage")), attrs.get("unit", ""))
            self.text = []
        elif (
            self.demographics_depth is not None
            and depth == self.demographics_depth + 1
            and name == "populationMiniCAM"
            and attrs.get("year") in self.years
        ):
            self.population = (depth, attrs.get("year"), False)
        elif (
            self.population is not None
            and depth == self.population[0] + 1
            and name == "total-population"
            and not self.population[2]
        ):
            self.population = (self.population[0], self.population[1], True)
            self.capture = (depth, ("population", self.population[1]), attrs.get("unit", ""))
            self.text = []

    def characters(self, content: str) -> None:
        if self.capture is not None:
            self.text.append(content)

    def endElement(self, name: str) -> None:
        depth = len(self.stack) - 1
        if self.capture is not None and self.capture[0] == depth:
            _, key, unit = self.capture
            text = "".join(self.text).strip()
            self.capture = None
            if key == ("model-version",):
                self.model_version = text
            elif key[0] == "population" and len(key) == 2:
                self.population_rows.append((key[1], unit, _number(text, name)))
            else:
                total = self.totals.setdefault(key, [0.0, unit])
                total[0] += _number(text, name)
                total[1] = total[1] or unit  # the query keeps the first unit present
        if self.population is not None and depth == self.population[0]:
            self.population = None
        if self.demographics_depth == depth:
            self.demographics_depth = None
        if self.flow is not None and depth == self.flow[0]:
            self.flow = None
        if self.technologies and depth == self.technologies[-1][0]:
            self.technologies.pop()
        if self.sector is not None and depth == self.sector[0]:
            self.sector = None
        self.stack.pop()
        self.names.pop()
        if self.region_depth == depth:
            self.region_depth = None
            self.found = True
            raise _Done


class _EmissionsHandler(_ActivityHandler):
    """Sum a region's non-CO2 emissions the way emissions_by_technology.xq does.

    Sectors and technologies follow the activity rules. An emission is a ``Non-CO2``
    element that is a direct child of a technology, and its ``emissions`` children whose
    year (or vintage) is one of the requested years. Flows and population are not read.
    """

    def __init__(self, *, region: str, years: Sequence[int]) -> None:
        super().__init__(region=region, years=years)
        self.gas: tuple[int, str] | None = None

    def startElement(self, name: str, attrs: xml.sax.xmlreader.AttributesImpl) -> None:
        depth = len(self.stack)
        parent_name = self.names[-1] if self.names else ""
        self.stack.append(name)
        self.names.append(attrs.get("name", ""))
        if name == "scenario" and not self.scenario_name:
            self.scenario_name = attrs.get("name", "")
            self.scenario_date = attrs.get("date", "")
        if name == "region":
            region = attrs.get("name", "")
            self.regions.append(region)
            if region == self.region and not self.found:
                self.region_depth = depth
        if self.region_depth is None:
            return
        if depth == self.region_depth + 1 and name in SECTOR_TAGS:
            self.sector = (depth, name, attrs.get("name", ""))
        if self.sector is not None and name in TECHNOLOGY_TAGS:
            self.technologies.append((depth, attrs.get("name", ""), parent_name))
        elif self.technologies and depth == self.technologies[-1][0] + 1 and name == "Non-CO2":
            self.gas = (depth, attrs.get("name", ""))
        elif self.gas is not None and depth == self.gas[0] + 1 and name == "emissions":
            year = attrs.get("year") or attrs.get("vintage")
            if year in self.years:
                _, sector_type, sector = self.sector
                _, technology, subsector = self.technologies[-1]
                key = (sector_type, sector, subsector, technology, self.gas[1], year)
                self.capture = (depth, key, attrs.get("unit", ""))
                self.text = []

    def endElement(self, name: str) -> None:
        depth = len(self.stack) - 1
        if self.gas is not None and depth == self.gas[0]:
            self.gas = None
        super().endElement(name)


def _number(text: str, element: str) -> float:
    try:
        return float(text)
    except ValueError as error:
        raise GcamXmlError(f"non-numeric {element} value {text!r}") from error


def _clean(value: str) -> str:
    return value.replace(",", ";")


def read_activity_xml(
    path: Path,
    *,
    label: str,
    region: str,
    years: Sequence[int],
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Stream a GCAM scenario XML file into the activity table, without BaseX."""
    handler = _ActivityHandler(region=region, years=years)
    parser = xml.sax.make_parser()
    try:
        parser.setFeature(feature_external_ges, False)
    except (xml.sax.SAXNotRecognizedException, xml.sax.SAXNotSupportedException):
        pass
    parser.setContentHandler(handler)
    try:
        with open_gcam_xml(path) as (stream, member_name, _):
            parser.parse(stream)
    except _Done:
        pass
    except xml.sax.SAXParseException as error:
        raise GcamXmlError(
            f"{path} contains incomplete or invalid XML at line {error.getLineNumber()}, "
            f"column {error.getColumnNumber()}: {error.getMessage()}"
        ) from error
    if not handler.found:
        raise GcamXmlError(
            f"{path} has no region {region!r}; regions found: {', '.join(handler.regions)}"
        )
    rows = [
        (label, *(_clean(part) for part in key[:-1]), _clean(unit), int(key[-1]), value)
        for key, (value, unit) in handler.totals.items()
    ]
    rows += [
        (label, "demographics", "population", "population", "population", "output")
        + ("population", _clean(unit), int(year), value)
        for year, unit, value in handler.population_rows
    ]
    activity = pd.DataFrame(rows, columns=ACTIVITY_COLUMNS)
    if activity.empty:
        raise GcamXmlError(f"{path} has region {region!r} but no flows for years {list(years)}")
    metadata = {
        "scenario_name": handler.scenario_name,
        "scenario_date": handler.scenario_date,
        "model_version": handler.model_version,
        "xml_member": member_name,
    }
    return _tidy(activity), metadata


def read_emissions_xml(
    path: Path,
    *,
    label: str,
    region: str,
    years: Sequence[int],
) -> pd.DataFrame:
    """Stream a GCAM scenario XML file into the emissions table, without BaseX."""
    handler = _EmissionsHandler(region=region, years=years)
    parser = xml.sax.make_parser()
    try:
        parser.setFeature(feature_external_ges, False)
    except (xml.sax.SAXNotRecognizedException, xml.sax.SAXNotSupportedException):
        pass
    parser.setContentHandler(handler)
    try:
        with open_gcam_xml(path) as (stream, _, _size):
            parser.parse(stream)
    except _Done:
        pass
    except xml.sax.SAXParseException as error:
        raise GcamXmlError(
            f"{path} contains incomplete or invalid XML at line {error.getLineNumber()}, "
            f"column {error.getColumnNumber()}: {error.getMessage()}"
        ) from error
    if not handler.found:
        raise GcamXmlError(
            f"{path} has no region {region!r}; regions found: {', '.join(handler.regions)}"
        )
    rows = [
        (label, *(_clean(part) for part in key[:-1]), _clean(unit), int(key[-1]), value)
        for key, (value, unit) in handler.totals.items()
    ]
    emissions = pd.DataFrame(rows, columns=EMISSIONS_COLUMNS)
    if emissions.empty:
        raise GcamXmlError(
            f"{path} has region {region!r} but no Non-CO2 emissions for years {list(years)}"
        )
    return _tidy_emissions(emissions)


def query_emissions_basex(
    db_dir: Path,
    *,
    label: str,
    scenario_name: str = "",
    scenario_date: str = "",
    region: str,
    years: Sequence[int],
) -> pd.DataFrame:
    """Run queries/emissions_by_technology.xq against one database folder."""
    output = run_query(
        EMISSIONS_QUERY_PATH,
        bindings={
            "scenario-label": label,
            "db-name": db_dir.name,
            "scenario-name": scenario_name,
            "scenario-date": scenario_date,
            "region-name": region,
            "years": ",".join(str(year) for year in years),
        },
        db_path=db_dir.parent,
    )
    emissions = pd.read_csv(StringIO(output), keep_default_na=False, na_values=[""])
    if emissions.empty:
        raise GcamXmlError(f"{db_dir} returned no Non-CO2 emissions for region {region!r}")
    return _tidy_emissions(emissions)


def _tidy_emissions(emissions: pd.DataFrame) -> pd.DataFrame:
    emissions = emissions[EMISSIONS_COLUMNS].copy()
    for column in EMISSIONS_COLUMNS[:-2]:
        emissions[column] = emissions[column].fillna("").astype(str)
    emissions["year"] = emissions["year"].astype(int)
    emissions["value"] = emissions["value"].astype(float)
    return emissions.sort_values(EMISSIONS_COLUMNS[:-1], kind="stable").reset_index(drop=True)


def read_emissions_table(path: Path) -> pd.DataFrame:
    """Read an emissions table written by this module."""
    emissions = pd.read_csv(path, keep_default_na=False, na_values=[""])
    missing = [column for column in EMISSIONS_COLUMNS if column not in emissions.columns]
    if missing:
        raise ValueError(f"{path} lacks columns: {', '.join(missing)}")
    return _tidy_emissions(emissions)


def list_basex_scenarios(db_dir: Path) -> list[tuple[str, str]]:
    """Return (name, date) for every scenario run stored in a GCAM output database."""
    output = run_query(LIST_QUERY_PATH, bindings={"db-name": db_dir.name}, db_path=db_dir.parent)
    return [tuple(line.split("|", 1)) for line in output.splitlines() if line.strip()]


def query_activity_basex(
    db_dir: Path,
    *,
    label: str,
    scenario_name: str = "",
    scenario_date: str = "",
    region: str,
    years: Sequence[int],
) -> pd.DataFrame:
    """Run queries/activity_by_technology.xq against one database folder."""
    output = run_query(
        QUERY_PATH,
        bindings={
            "scenario-label": label,
            "db-name": db_dir.name,
            "scenario-name": scenario_name,
            "scenario-date": scenario_date,
            "region-name": region,
            "years": ",".join(str(year) for year in years),
        },
        db_path=db_dir.parent,
    )
    activity = pd.read_csv(StringIO(output), keep_default_na=False, na_values=[""])
    if activity.empty:
        raise GcamXmlError(f"{db_dir} returned no activity for region {region!r}")
    return _tidy(activity)


def _tidy(activity: pd.DataFrame) -> pd.DataFrame:
    activity = activity[ACTIVITY_COLUMNS].copy()
    for column in ACTIVITY_COLUMNS[:-2]:
        activity[column] = activity[column].fillna("").astype(str)
    activity["year"] = activity["year"].astype(int)
    activity["value"] = activity["value"].astype(float)
    return activity.sort_values(ACTIVITY_COLUMNS[:-1], kind="stable").reset_index(drop=True)


def read_activity_table(path: Path) -> pd.DataFrame:
    """Read an activity table written by this module."""
    activity = pd.read_csv(path, keep_default_na=False, na_values=[""])
    missing = [column for column in ACTIVITY_COLUMNS if column not in activity.columns]
    if missing:
        raise ValueError(f"{path} lacks columns: {', '.join(missing)}")
    return _tidy(activity)
