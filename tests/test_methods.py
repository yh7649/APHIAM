from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from aphiam.run import citations
from aphiam.run.methods import CRF_CITATIONS, METHOD_CITATIONS, write_methods
from aphiam.run.providers import ProviderError, load_region

PIN = "a" * 40


def test_structured_citations_print_as_the_written_references() -> None:
    assert citations.text(METHOD_CITATIONS["inmap"]) == (
        "Tessum, C. W., Hill, J. D. & Marshall, J. D. (2017). InMAP: A model for air pollution "
        "interventions. PLoS ONE 12(4): e0176131. https://doi.org/10.1371/journal.pone.0176131"
    )
    assert citations.text(CRF_CITATIONS["peng_krewski_2009_all_cause"]) == (
        "Krewski, D. et al. (2009). Extended follow-up and spatial analysis of the American "
        "Cancer Society study linking particulate air pollution and mortality. Health Effects "
        "Institute Research Report 140."
    )
    assert citations.text("One complete reference.") == "One complete reference."


def test_bibtex_has_one_entry_per_citation_with_unique_keys() -> None:
    gcam = METHOD_CITATIONS["gcam"]
    bib = citations.bibtex([METHOD_CITATIONS["inmap"], gcam, gcam, "A & B report"])
    assert "@article{tessum2017inmap," in bib
    assert "author = {Tessum, C. W. and Hill, J. D. and Marshall, J. D.}" in bib
    assert "author = {Calvin, K. and others}" in bib
    assert "@article{calvin2019gcam," in bib and "@article{calvin2019gcam2," in bib
    assert "doi = {10.5194/gmd-12-677-2019}" in bib
    assert "@misc{ref,\n  note = {A \\& B report}\n}" in bib


def test_citation_check_says_what_is_missing() -> None:
    assert citations.check({"title": "T", "year": 2020}) == {"title": "T", "year": 2020}
    with pytest.raises(citations.CitationError, match="needs a title"):
        citations.check({"year": 2020})
    with pytest.raises(citations.CitationError, match="unknown citation fields"):
        citations.check({"title": "T", "journal": "J"})
    with pytest.raises(citations.CitationError, match="authors must be a list"):
        citations.check({"title": "T", "authors": "Hong, Y."})


def test_region_config_refuses_a_citation_without_a_title(tmp_path: Path) -> None:
    entry = {
        "package": "fake-emissions",
        "source": f"git+https://example.org/fake.git@{PIN}",
        "commit": PIN,
        "command": ["fake", "build", "--output-dir", "{output_dir}"],
        "home_env": "FAKE_HOME",
        "schema": "aphiam/emissions-bundle/2",
        "citations": [{"year": 2021}],
    }
    path = tmp_path / "fake.yaml"
    path.write_text(yaml.safe_dump({"region": "fake", "providers": {"emissions": entry}}))
    with pytest.raises(ProviderError, match="needs a title"):
        load_region(path)


def test_methods_write_a_bibtex_file_beside_methods_md(tmp_path: Path) -> None:
    result = write_methods(tmp_path / "run")
    assert (tmp_path / "run" / "methods.md").read_text().count("references.bib") == 1
    bib = (tmp_path / "run" / "references.bib").read_text()
    assert "@misc{hong" in bib and "@article{tessum2017inmap," in bib
    assert result["bibliography"][0].startswith("Hong, Y. APHIAM")


def test_methods_say_which_correction_the_health_step_used(tmp_path: Path) -> None:
    import json

    from aphiam.run.methods import build_methods

    health = tmp_path / "health"
    health.mkdir()
    correction = {
        "status": "provisional",
        "form": "additive",
        "target": {"kind": "satellite", "product": "WashU V6.GL.02.04", "years": [2019, 2023]},
        "base": {"kind": "run", "scenario": "ref", "year": 2021},
        "counts": {"corrected": 120, "no_target": 3},
        "cells_set_to_zero": {"ref 2021": 0, "nz 2050": 2},
    }
    (health / "manifest.json").write_text(json.dumps({"correction": correction}))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert (
        "a per-cell offset, the 2019-2023 mean WashU V6.GL.02.04 minus this run's InMAP "
        "simulation of ref 2021" in paragraph
    )
    assert "120 cells were corrected, 3 kept their raw value" in paragraph
    assert "2 cell values below zero were set to zero" in paragraph
    assert "provisional" in paragraph
    correction["counts"] |= {"nearest": 5, "no_base": 1, "base_not_positive": 2}
    (health / "manifest.json").write_text(json.dumps({"correction": correction}))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert (
        "120 cells were corrected, 5 of them with the nearest corrected cell's term" in paragraph
    )
    assert "1 kept their raw value for want of a base value" in paragraph
    assert "2 kept their raw value because their base PM2.5 was not above zero" in paragraph
    (health / "manifest.json").write_text(json.dumps({"correction": None}))
    assert "raw InMAP PM2.5, without bias correction" in build_methods(tmp_path)["paragraph"]


def test_methods_say_when_population_was_joined_to_gcam(tmp_path: Path) -> None:
    import json

    from aphiam.run.methods import build_methods

    health = tmp_path / "health"
    health.mkdir()
    manifest = {"health_baseline": {"admin_units": 2, "admin_level": "district"}}
    (health / "manifest.json").write_text(json.dumps(manifest))
    assert "time constant" not in build_methods(tmp_path)["paragraph"]
    joined = {"after_year": 2042, "tau_years": 10.0}
    (health / "manifest.json").write_text(
        json.dumps(manifest | {"population_joined_to_gcam": joined})
    )
    assert (
        "After 2042, the health baseline's last population year, each unit and age band "
        "started from its own value and growth and moved to GCAM's population growth with a "
        "time constant of 10 years" in build_methods(tmp_path)["paragraph"]
    )
    # With the gcam source (the default) the total is GCAM's exactly.
    paragraph = build_methods(tmp_path)["paragraph"]
    assert "its share of the population was multiplied by GCAM's national total" in paragraph
    assert "converges to GCAM's" not in paragraph
    (health / "manifest.json").write_text(
        json.dumps(
            manifest | {"population_joined_to_gcam": joined, "population_source": "baseline"}
        )
    )
    paragraph = build_methods(tmp_path)["paragraph"]
    assert "scaled to a national total that converges to GCAM's" in paragraph
    assert "multiplied by GCAM's national total" not in paragraph


def test_methods_give_each_scenario_its_own_last_year(tmp_path: Path) -> None:
    """aphiam-R5: a scenario that ends before the last listed period is not said to run to it."""
    import json

    from aphiam.run.methods import build_methods

    listed = [2021, 2050, 2075, 2100]
    record = {
        "activity": {
            "gcam_region": "South Korea",
            "years": listed,
            "scenarios": {"ref": {"years": [2021, 2050]}, "nz": {"years": [2021, 2050]}},
        }
    }
    (tmp_path / "run_record.json").write_text(json.dumps(record))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert "for South Korea in 2021, 2050 with APHIAM" in paragraph
    assert "2100" not in paragraph
    record["activity"]["scenarios"]["ref"]["years"] = listed
    (tmp_path / "run_record.json").write_text(json.dumps(record))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert (
        "in 2021, 2050, 2075, 2100 (each scenario to its own last period: nz to 2050, "
        "ref to 2100)" in paragraph
    )
    # A record from before each scenario's years were kept falls back to gcam.years.
    record["activity"]["scenarios"] = {"ref": {}, "nz": {}}
    (tmp_path / "run_record.json").write_text(json.dumps(record))
    assert "in 2021, 2050, 2075, 2100 with APHIAM" in build_methods(tmp_path)["paragraph"]


def test_methods_say_mortality_is_held_only_when_it_was(tmp_path: Path) -> None:
    import json

    from aphiam.run.methods import build_methods

    health = tmp_path / "health"
    health.mkdir()
    manifest = {"health_baseline": {"admin_units": 2, "admin_level": "district"}}
    own = {"ref 2021": {"mortality_year": 2021}, "ref 2100": {"mortality_year": 2100}}
    (health / "manifest.json").write_text(json.dumps(manifest | {"years_used": own}))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert "Each model year used the health baseline's mortality rates for that year" in paragraph
    assert "latest year before it" not in paragraph
    held = own | {"ref 2100": {"mortality_year": 2050}}
    (health / "manifest.json").write_text(json.dumps(manifest | {"years_used": held}))
    paragraph = build_methods(tmp_path)["paragraph"]
    assert "those of the latest year before it that the baseline has" in paragraph
    assert "for that year" not in paragraph


def test_methods_name_years_with_no_reference_to_compare_with(tmp_path: Path) -> None:
    import json

    from aphiam.run.methods import build_methods

    health = tmp_path / "health"
    health.mkdir()
    crfs = "crf_id,label,status\nkrewski,Krewski,complete\n"
    (health / "crf_status.csv").write_text(crfs)
    manifest = {"reference_scenario": "ref", "years_without_reference": {}}
    (health / "manifest.json").write_text(json.dumps(manifest))
    assert "no avoided deaths" not in build_methods(tmp_path)["paragraph"]
    manifest["years_without_reference"] = {"nz": [2075, 2100]}
    (health / "manifest.json").write_text(json.dumps(manifest))
    assert (
        "'ref' has no simulation for some years other scenarios run to, so there are deaths "
        "but no avoided deaths for nz in 2075, 2100." in build_methods(tmp_path)["paragraph"]
    )
