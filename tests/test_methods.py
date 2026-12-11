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
