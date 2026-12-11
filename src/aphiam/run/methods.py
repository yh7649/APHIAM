"""The methods paragraph and bibliography of a finished run, from ``run_record.json``.

Every input of a run is recorded: the region config, the data packages' releases (and the
``citations`` their manifests declare, ``docs/schemas/README.md``), the InMAP release, the
health step's options and the concentration-response functions that ran, and the comparison
step's count of the monitors it compared InMAP with. ``write_methods`` turns that into a
paragraph a paper can start from and a bibliography, written to ``methods.md`` in the run
folder, with the same references in BibTeX in ``references.bib``. ``aphiam methods`` runs it,
and the report step also writes them. Citations are structured (``aphiam.run.citations``).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from aphiam import __version__
from aphiam.config.paths import HEALTH_REFERENCE_DIR, INMAP_CONFIG_DIR
from aphiam.run import citations as cite
from aphiam.run.citations import Citation
from aphiam.run.providers import Region

APHIAM_CITATION: Citation = {
    "type": "software",
    "authors": ["Hong, Y."],
    "title": (
        "APHIAM: air pollution and health impacts of GCAM scenarios, at high resolution "
        "with region-specific data"
    ),
    "url": "https://github.com/yh7649/APHIAM",
}
METHOD_CITATIONS: dict[str, Citation] = {
    "inmap": {
        "type": "article",
        "authors": ["Tessum, C. W.", "Hill, J. D.", "Marshall, J. D."],
        "year": 2017,
        "title": "InMAP: A model for air pollution interventions",
        "source": "PLoS ONE 12(4): e0176131",
        "doi": "10.1371/journal.pone.0176131",
    },
    "global_inmap": {
        "type": "article",
        "authors": ["Thakrar, S. K.", "et al."],
        "year": 2022,
        "title": "Global, high-resolution, reduced-complexity air quality modeling for PM2.5 "
        "using InMAP",
        "source": "PLoS ONE 17(5): e0268714",
        "doi": "10.1371/journal.pone.0268714",
    },
    "huang_peng": {
        "type": "article",
        "authors": [
            "Huang, X.",
            "Peng, W.",
            "Zhao, A.",
            "Ou, Y.",
            "Kennedy, S.",
            "Iyer, G.",
            "McJeon, H.",
            "Cui, R.",
            "Hultman, N.",
        ],
        "year": 2025,
        "title": "Substantial air quality and health co-benefits from combined federal and "
        "subnational climate actions in the United States",
        "source": "One Earth",
        "doi": "10.1016/j.oneear.2025.101232",
    },
    "benmap": {
        "type": "report",
        "authors": ["US EPA"],
        "year": 2025,
        "title": "Environmental Benefits Mapping and Analysis Program - Community Edition "
        "(BenMAP-CE) User's Manual, August 2025 (BenMAP-CE 1.5.8)",
        "url": "https://www.epa.gov/system/files/documents/2025-08/"
        "benmap_usermanual_2025_08_11_1.pdf",
    },
    "gcam": {
        "type": "article",
        "authors": ["Calvin, K.", "et al."],
        "year": 2019,
        "title": "GCAM v5.1: representing the linkages between energy, water, land, climate, "
        "and economic systems",
        "source": "Geoscientific Model Development 12, 677–698",
        "doi": "10.5194/gmd-12-677-2019",
    },
}
CRF_CITATIONS: dict[str, Citation] = {
    "peng_krewski_2009_all_cause": {
        "type": "report",
        "authors": ["Krewski, D.", "et al."],
        "year": 2009,
        "title": "Extended follow-up and spatial analysis of the American Cancer Society study "
        "linking particulate air pollution and mortality",
        "source": "Health Effects Institute Research Report 140",
    },
    "gemm_2018_ncd_lri_with_china": {
        "type": "article",
        "authors": ["Burnett, R.", "et al."],
        "year": 2018,
        "title": "Global estimates of mortality associated with long-term exposure to outdoor "
        "fine particulate matter",
        "source": "PNAS 115(38), 9592–9597",
        "doi": "10.1073/pnas.1803222115",
    },
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _crf_rows(health_dir: Path) -> list[dict[str, Any]]:
    status = health_dir / "crf_status.csv"
    if not status.is_file():
        return []
    rows = pd.read_csv(status).to_dict("records")
    labels = {}
    for path in (HEALTH_REFERENCE_DIR / "crf_parameters.csv",):
        if path.is_file():
            table = pd.read_csv(path)
            labels.update(dict(zip(table["crf_id"], table["label"])))
    for row in rows:
        row["label"] = labels.get(row["crf_id"], row["crf_id"])
    return rows


def _package_sentence(role: str, entry: dict[str, Any]) -> str:
    producer = entry.get("producer") or {}
    version = producer.get("version") or "unversioned"
    commit = str(producer.get("commit") or entry.get("commit") or "")[:12]
    what = {
        "emissions": "emissions",
        "health": "population, admin boundaries and baseline mortality",
        "air_quality": "monitor observations",
    }.get(role, role)
    pin = "" if entry.get("matches_pin", True) else " (not at the pinned release)"
    if entry.get("uncommitted_changes"):
        pin += " (built with uncommitted changes)"
    return f"{what} from {entry.get('package')} {version} ({commit}){pin}"


# aphiam-R1 (record-package-command-and-plugin-pins)
def _factor_options(entry: dict[str, Any]) -> str:
    """What the run record shows about the emissions package's factors: its command, and
    the plug-ins installed beside it. APHIAM does not know a package's options, so it quotes
    the command rather than naming the factors."""
    command = [str(part) for part in entry.get("command") or []]
    installed = [
        f"{p['package']} ({str(p['installed_commit'])[:12]})"
        for p in entry.get("plugins") or []
        if p.get("installed_commit")
    ]
    text = ""
    if command:
        text += f" The package ran as `{' '.join(command)}`."
    if installed:
        text += " The plug-in " + ", ".join(installed) + " was installed beside it."
    return text


def _comparison_sentence(comparison: dict[str, Any]) -> str:
    """How many monitors the comparison step compared InMAP with, and why the others were not.

    The reasons follow the selection's order, so the counts add up to the analysis-ready
    monitors that were not compared.
    """
    pollutant = str(comparison.get("pollutant") or "PM25")
    name = "PM2.5" if pollutant == "PM25" else pollutant
    year = comparison.get("year")
    when = f" for {year}" if year else ""
    selection = comparison.get("selection") or {}
    if not selection:
        count = (comparison.get("diagnostics") or {}).get("monitor_count")
        return f"InMAP {name}{when} was compared with {count} ground monitors." if count else ""
    ready = int(selection.get("analysis_ready") or 0)
    with_value = int(selection.get("with_annual_mean") or 0)
    column = selection.get("observed_column") or "annual_mean"
    # A sensitivity annual mean (e.g. annual_mean_excl_dust) changes what was compared: say so.
    observed = "" if column == "annual_mean" else f"the {column} of "
    left_out = []
    if ready - with_value:
        value = "an annual mean" if column == "annual_mean" else f"a value in {column}"
        left_out.append(f"{ready - with_value} without {value}")
    unlocated = with_value - int(selection.get("with_coordinates") or 0)
    if unlocated:
        left_out.append(f"{unlocated} without coordinates")
    excluded = int(selection.get("station_type_excluded") or 0)
    if excluded:
        types = " or ".join(selection.get("exclude_station_types") or []) or "excluded-type"
        left_out.append(f"{excluded} {types} monitor{'' if excluded == 1 else 's'} excluded")
    outside = int(selection.get("outside_grid") or 0)
    if outside:
        left_out.append(f"{outside} outside the InMAP grid")
    return (
        f"InMAP {name}{when} was compared with {observed}{selection.get('used')} of {ready} "
        "analysis-ready monitors" + (f" ({'; '.join(left_out)})" if left_out else "") + "."
    )


# aphiam-M4 (health-uses-bias-corrected-pm25)
def _correction_sentence(correction: dict[str, Any] | None) -> str:
    """Which bias correction the health step used, or that it used raw InMAP PM2.5."""
    if not correction:
        return (
            "The health step used raw InMAP PM2.5, without bias correction. Concentrations are "
            "in-region PM2.5, not total ambient PM2.5. For log-linear CRFs the attributable "
            "deaths do not depend on the rest of the PM2.5."
        )
    target = correction.get("target") or {}
    base = correction.get("base") or {}
    counts = correction.get("counts") or {}
    years = [int(year) for year in target.get("years") or []]
    span = f"{years[0]}-{years[-1]} mean " if len(years) > 1 else (f"{years[0]} " if years else "")
    what = target.get("product") or f"{target.get('kind', 'target')} PM2.5"
    if base.get("kind") == "run":
        against = f"this run's InMAP simulation of {base.get('scenario')} {base.get('year')}"
    else:
        against = "an external InMAP simulation"
    if correction.get("form") == "ratio":
        how = f"multiplied by a per-cell ratio, the {span}{what} over {against}"
    else:
        how = f"given a per-cell offset, the {span}{what} minus {against}"
    clamped = sum((correction.get("cells_set_to_zero") or {}).values())
    parts = [f"{counts.get('corrected', 0)} cells were corrected"]
    if counts.get("nearest"):
        parts.append(f"{counts['nearest']} of them with the nearest corrected cell's term")
    for key, why in (
        ("no_target", "for want of a target value"),
        ("no_base", "for want of a base value"),
        ("base_not_positive", "because their base PM2.5 was not above zero"),
    ):
        if counts.get(key) or key == "no_target":
            parts.append(f"{counts.get(key, 0)} kept their raw value {why}")
    parts.append(f"{clamped} cell values below zero were set to zero")
    listed = ", ".join(parts[:-1]) + f", and {parts[-1]}"
    sentence = f"Before the health step, every scenario's InMAP PM2.5 was {how}. {listed}."
    if correction.get("status") != "decided":
        sentence += " These correction settings are provisional."
    return sentence


# aphiam-R5 (korea-years-2021-on-five-year-steps)
def _years_phrase(activity: dict[str, Any]) -> str:
    """The model years, from each scenario's own list when the run record has one.

    Scenarios can end at different periods, so gcam.years (the periods read) is only the
    fallback for records written before each scenario's years were kept.
    """
    entries = activity.get("scenarios") or {}
    listed = [int(year) for year in activity.get("years") or []]
    own = {
        label: [int(year) for year in (entry or {}).get("years") or listed]
        for label, entry in entries.items()
    }
    if not own:
        return f" in {', '.join(str(y) for y in listed)}" if listed else ""
    every = sorted({year for years in own.values() for year in years})
    if not every:
        return ""
    phrase = f" in {', '.join(str(y) for y in every)}"
    if len({tuple(years) for years in own.values()}) > 1:
        ends = ", ".join(
            f"{label} to {years[-1]}" for label, years in sorted(own.items()) if years
        )
        phrase += f" (each scenario to its own last period: {ends})"
    return phrase


# aphiam-H6 (mortality-held-at-latest-year)
def _mortality_sentence(years_used: dict[str, Any]) -> str:
    """Say which baseline mortality year each model year used, when any is not its own."""
    if not years_used:
        return ""
    later, earlier = False, False
    for key, used in years_used.items():
        year = int(str(key).rsplit(" ", 1)[-1])
        mortality_year = (used or {}).get("mortality_year")
        if mortality_year is None:
            continue
        later = later or int(mortality_year) < year
        earlier = earlier or int(mortality_year) > year
    if not later and not earlier:
        return "Each model year used the health baseline's mortality rates for that year."
    parts = []
    if later:
        parts.append(
            "Baseline mortality rates for a model year the health baseline lacks are those of "
            "the latest year before it that the baseline has."
        )
    if earlier:
        parts.append(
            "A model year before the health baseline's first year uses its first year's "
            "mortality rates."
        )
    return " ".join(parts)


def _unmatched_sentence(unmatched: dict[str, Any], reference: str) -> str:
    """Name the scenario-years with deaths but no avoided deaths, for want of the reference."""
    parts = [
        f"{label} in {', '.join(str(y) for y in years)}"
        for label, years in sorted(unmatched.items())
        if years
    ]
    if not parts:
        return ""
    return (
        f" {reference!r} has no simulation for some years other scenarios run to, so there are "
        f"deaths but no avoided deaths for {' and '.join(parts)}."
    )


def build_methods(run_dir: Path, region: Region | None = None) -> dict[str, Any]:
    """The paragraph, the bibliography and what they were built from."""
    record = _read_json(run_dir / "run_record.json")
    health = _read_json(run_dir / "health" / "manifest.json")
    activity = record.get("activity") or {}
    options = record.get("options") or {}
    providers = record.get("providers") or {}
    region_name = region.label if region is not None else str(record.get("region") or "the region")
    gcam_region = activity.get("gcam_region") or region_name
    scenarios = sorted((activity.get("scenarios") or {}).keys())
    reference = options.get("reference_scenario") or health.get("reference_scenario") or "ref"
    population = options.get("population") or health.get("population_source") or "gcam"
    inmap_name = str(options.get("inmap") or "global_inmap")
    inmap_settings = _read_json_yaml(INMAP_CONFIG_DIR / f"{inmap_name}.yaml")
    crfs = _crf_rows(run_dir / "health")
    complete = [row for row in crfs if str(row.get("status", "")) == "complete"]
    primary = health.get("primary_crf_id")
    levels = health.get("levels") or []
    baseline = health.get("health_baseline") or {}

    sentences = []
    sentences.append(
        f"We estimated the air quality and health impacts of {len(scenarios) or 'the'} GCAM "
        f"scenarios ({', '.join(scenarios)}) for {gcam_region}"
        + _years_phrase(activity)
        + f" with APHIAM {__version__} [1], comparing every scenario with {reference!r}."
    )
    order = {"emissions": 0, "health": 1, "air_quality": 2}
    package_parts = [
        _package_sentence(role, entry)
        for role, entry in sorted(providers.items(), key=lambda kv: (order.get(kv[0], 9), kv[0]))
    ]
    if package_parts:
        if options.get("emissions_mass") == "gcam" or activity.get("gcam_emissions"):
            sentences.append(
                "Each scenario's own non-CO2 emissions per technology were read from the GCAM "
                "output and spatially allocated by its emissions package, which supplied "
                "any pollutant GCAM does not report: " + "; ".join(package_parts) + "."
            )
        else:
            sentences.append(
                "Each scenario's technology activity was read from the GCAM output and turned "
                "into air pollutant emissions with region-specific emission factors: "
                + "; ".join(package_parts)
                + "."
                + _factor_options(providers.get("emissions") or {})
            )
    if inmap_settings:
        sentences.append(
            "Annual-average in-region PM2.5 (primary and secondary PM2.5 from the emissions "
            "the region's package supplies) was simulated with "
            f"{inmap_settings.get('label', inmap_name)} {inmap_settings.get('version', '')} "
            f"(model data {inmap_settings.get('model_data_version', '')}) [2, 3]"
            + (
                ", run to convergence."
                if health.get("inmap_converged", True)
                else f"; {health.get('inmap_note', '')}"
            )
        )
    comparison = _read_json(run_dir / "compare" / "manifest.json")
    compared = _comparison_sentence(comparison) if comparison else ""
    if compared:
        sentences.append(compared)
    if health:
        sentences.append(_correction_sentence(health.get("correction")))
    if baseline:
        sentences.append(
            f"Concentrations were averaged over the people in each of the "
            f"{baseline.get('admin_units', '')} {baseline.get('admin_level', 'admin')} units, "
            "and deaths attributable to that PM2.5 were calculated with health impact functions "
            "of the BenMAP-CE form [4, 5] by unit and age band from baseline mortality rates, "
            "with the "
            + (
                "scenario's own GCAM population split across units and ages by the health baseline"
                if population == "gcam"
                else "health baseline's own population"
            )
            + "."
        )
        joined = health.get("population_joined_to_gcam")
        if joined:
            sentences.append(
                f"After {joined['after_year']}, the health baseline's last population year, "
                "each unit and age band started from its own value and growth and moved to "
                f"GCAM's population growth with a time constant of {joined['tau_years']:g} "
                "years, "
                + (
                    "and its share of the population was multiplied by GCAM's national total."
                    if population == "gcam"
                    else "scaled to a national total that converges to GCAM's."
                )
            )
        mortality = _mortality_sentence(health.get("years_used") or {})
        if mortality:
            sentences.append(mortality)
    if complete:
        names = [
            f"{row['label']}" + (" (primary)" if row["crf_id"] == primary else "")
            for row in complete
        ]
        sentences.append(
            "Concentration-response functions: "
            + "; ".join(names)
            + "."
            + " Avoided deaths are the reference scenario's attributable deaths minus the "
            "scenario's, in the same year and area, with the range given by the 95% confidence "
            "interval of the CRF coefficient (CRF uncertainty only)."
            + _unmatched_sentence(health.get("years_without_reference") or {}, reference)
        )
    if levels:
        sentences.append(f"Results are reported by {', '.join(levels)}.")
    paragraph = " ".join(sentences)

    bibliography = [
        APHIAM_CITATION,
        METHOD_CITATIONS["inmap"],
        METHOD_CITATIONS["global_inmap"],
        METHOD_CITATIONS["huang_peng"],
        METHOD_CITATIONS["benmap"],
        METHOD_CITATIONS["gcam"],
    ]

    def add(citation: Citation) -> None:
        if not any(cite.same(citation, known) for known in bibliography):
            bibliography.append(citation)

    for row in complete:
        citation = CRF_CITATIONS.get(str(row["crf_id"]))
        if citation:
            add(citation)
    missing_citations = []
    for role, entry in sorted(providers.items()):
        declared = entry.get("citations") or []
        if not declared:
            missing_citations.append(str(entry.get("package") or role))
        for citation in declared:
            try:
                add(cite.check(citation))
            except cite.CitationError:
                add(str(citation))
    numbered = [f"[{i}] {cite.text(c)}" for i, c in enumerate(bibliography, start=1)]
    markdown = (
        "## Methods\n\n"
        + paragraph
        + "\n\n## References\n\n"
        + "\n\n".join(numbered)
        + "\n\nThe same references in BibTeX: `references.bib`."
    )
    if missing_citations:
        markdown += (
            "\n\nNote: "
            + ", ".join(missing_citations)
            + " declare no citations in their manifests; add a `citations` list "
            "(docs/schemas/README.md) so their sources appear here."
        )
    if not record:
        markdown = (
            "No run_record.json in this folder: run the model first (`aphiam run all`).\n\n"
            + markdown
        )
    return {
        "paragraph": paragraph,
        "bibliography": [cite.text(c) for c in bibliography],
        "bibtex": cite.bibtex(bibliography),
        "packages_without_citations": missing_citations,
        "markdown": markdown + "\n",
        "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_dir": str(run_dir),
    }


def _read_json_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def write_methods(run_dir: Path, region: Region | None = None) -> dict[str, Any]:
    """Write ``methods.md`` in the run folder and return what it holds."""
    result = build_methods(run_dir, region)
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "methods.md"
    path.write_text(result["markdown"], encoding="utf-8")
    bib = run_dir / "references.bib"
    bib.write_text(result["bibtex"], encoding="utf-8")
    result["path"] = str(path)
    result["bibtex_path"] = str(bib)
    return result
