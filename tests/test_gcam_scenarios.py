from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pandas as pd
import pytest

from aphiam.gcam.activity import (
    ACTIVITY_COLUMNS,
    EMISSIONS_COLUMNS,
    list_basex_scenarios,
    query_activity_basex,
    query_emissions_basex,
    read_activity_xml,
    read_emissions_xml,
)
from aphiam.gcam.basex import BASEX_ENV, basex_command, run_query
from aphiam.gcam.scenarios import (
    ACTIVITY_SCHEMA,
    ScenarioError,
    build_activity,
    discover,
    extract,
)
from aphiam.gcam.xml_files import GcamXmlError

YEARS = (2015, 2021, 2025)
REGION = "South Korea"
GCAM_XML = """\
<scenario name="KAIST_9_REF" date="2026-08-07T10:00:00">
  <model-version>ver_9.1_rgcam-v9.1</model-version>
  <world>
    <region name="Other">
      <supplysector name="electricity"><subsector name="coal">
        <technology name="coal (conv pul)" year="2021">
          <input-energy name="elec_coal (conv pul)">
            <demand-physical unit="EJ" vintage="2021">9</demand-physical>
          </input-energy>
          <Non-CO2 name="NOx"><emissions unit="Tg" year="2021">9</emissions></Non-CO2>
        </technology>
      </subsector></supplysector>
    </region>
    <region name="South Korea">
      <demographics>
        <populationMiniCAM year="2010"><total-population unit="thous">49000</total-population></populationMiniCAM>
        <populationMiniCAM year="2021"><total-population unit="thous">51830</total-population></populationMiniCAM>
        <populationMiniCAM year="2025"><total-population unit="thous">51700</total-population></populationMiniCAM>
      </demographics>
      <supplysector name="electricity">
        <subsector name="coal">
          <technology name="coal (conv pul)" year="2015">
            <input-energy name="elec_coal (conv pul)">
              <demand-physical unit="EJ" vintage="2015">1.5</demand-physical>
              <demand-physical unit="EJ" vintage="2021">1.0</demand-physical>
            </input-energy>
            <output-primary name="electricity">
              <physical-output unit="EJ" vintage="2021">0.38</physical-output>
            </output-primary>
            <Non-CO2 name="NOx"><emissions unit="Tg" vintage="2021">0.03</emissions></Non-CO2>
          </technology>
          <technology name="coal (conv pul)" year="2021">
            <input-energy name="elec_coal (conv pul)">
              <demand-physical unit="EJ" vintage="2021">0.77</demand-physical>
            </input-energy>
            <output-primary name="electricity">
              <physical-output unit="EJ" vintage="2021">0.3</physical-output>
              <Non-CO2 name="DECOY"><emissions unit="Tg" year="2021">9</emissions></Non-CO2>
            </output-primary>
            <Non-CO2 name="NOx">
              <emissions unit="Tg" year="2021">0.02</emissions>
              <emissions unit="Tg" year="2050">0.5</emissions>
            </Non-CO2>
          </technology>
        </subsector>
      </supplysector>
      <energy-final-demand name="building">
        <technology name="not a sector the query reads">
          <input-energy name="x"><demand-physical unit="EJ" vintage="2021">5</demand-physical></input-energy>
        </technology>
      </energy-final-demand>
      <AgSupplySector name="Beef">
        <AgSupplySubsector name="Beef_Mixed">
          <AgProductionTechnology name="Beef_Mixed, intensive" year="2021">
            <output-primary name="Beef">
              <physical-output unit="Mt" vintage="2021">0.35</physical-output>
            </output-primary>
            <Non-CO2 name="NH3_AGR"><emissions unit="Tg" year="2021">0.004</emissions></Non-CO2>
          </AgProductionTechnology>
        </AgSupplySubsector>
      </AgSupplySector>
      <resource name="coal">
        <subresource name="coal">
          <technology name="coal" year="2021">
            <output name="coal"><physical-output unit="EJ" vintage="2021">0.01</physical-output></output>
            <input-capital name="capital">
              <cost><demand-physical unit="EJ" vintage="2021">99</demand-physical></cost>
            </input-capital>
          </technology>
        </subresource>
      </resource>
    </region>
    <region name="South Korea">
      <supplysector name="second copy"><subsector name="s"><technology name="t">
        <output-primary name="o"><physical-output unit="EJ" vintage="2021">7</physical-output></output-primary>
        <Non-CO2 name="NOx"><emissions unit="Tg" year="2021">7</emissions></Non-CO2>
      </technology></subsector></supplysector>
    </region>
  </world>
</scenario>
"""
EXPECTED = [
    ("AgSupplySector", "Beef", "Beef_Mixed", "Beef_Mixed; intensive", "output", "Beef", "Mt", 2021, 0.35),
    ("demographics", "population", "population", "population", "output", "population", "thous", 2021, 51830.0),
    ("demographics", "population", "population", "population", "output", "population", "thous", 2025, 51700.0),
    ("resource", "coal", "coal", "coal", "output", "coal", "EJ", 2021, 0.01),
    ("supplysector", "electricity", "coal", "coal (conv pul)", "input", "elec_coal (conv pul)", "EJ", 2015, 1.5),
    ("supplysector", "electricity", "coal", "coal (conv pul)", "input", "elec_coal (conv pul)", "EJ", 2021, 1.77),
    ("supplysector", "electricity", "coal", "coal (conv pul)", "output", "electricity", "EJ", 2021, 0.68),
]  # fmt: skip


# The older vintage's emission (vintage attribute) and the newer one's (year attribute) add
# up. A Non-CO2 inside a flow, other regions and other years are not read.
EXPECTED_EMISSIONS = [
    ("AgSupplySector", "Beef", "Beef_Mixed", "Beef_Mixed; intensive", "NH3_AGR", "Tg", 2021, 0.004),
    ("supplysector", "electricity", "coal", "coal (conv pul)", "NOx", "Tg", 2021, 0.05),
]  # fmt: skip


def _emission_rows(emissions: pd.DataFrame) -> list[tuple]:
    frame = emissions.drop(columns="scenario").sort_values(EMISSIONS_COLUMNS[1:-1])
    return [
        (*row[:-1], round(float(row[-1]), 9)) for row in frame.itertuples(index=False, name=None)
    ]


def _rows(activity: pd.DataFrame) -> list[tuple]:
    frame = activity.drop(columns="scenario").sort_values(ACTIVITY_COLUMNS[1:-1])
    return [
        (*row[:-1], round(float(row[-1]), 9)) for row in frame.itertuples(index=False, name=None)
    ]


def _write_zip(path: Path, text: str = GCAM_XML, members: int = 1) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for n in range(members):
            archive.writestr(f"scenario{n}.xml", text)
    return path


def test_xml_reader_follows_the_query_rules(tmp_path: Path) -> None:
    source = _write_zip(tmp_path / "ref.xml.zip")
    activity, metadata = read_activity_xml(source, label="ref", region=REGION, years=YEARS)
    assert list(activity.columns) == ACTIVITY_COLUMNS
    assert set(activity["scenario"]) == {"ref"}
    # Vintages are summed, other regions and non-sector elements are skipped, values that
    # are not a flow's direct child are ignored, commas become semicolons, and only the
    # first region of that name is read.
    assert _rows(activity) == [(*row[:-1], round(row[-1], 9)) for row in sorted(EXPECTED)]
    assert metadata["scenario_name"] == "KAIST_9_REF"
    assert metadata["model_version"] == "ver_9.1_rgcam-v9.1"


def test_emissions_reader_follows_the_query_rules(tmp_path: Path) -> None:
    source = _write_zip(tmp_path / "ref.xml.zip")
    emissions = read_emissions_xml(source, label="ref", region=REGION, years=YEARS)
    assert list(emissions.columns) == EMISSIONS_COLUMNS
    assert set(emissions["scenario"]) == {"ref"}
    assert _emission_rows(emissions) == EXPECTED_EMISSIONS


def test_emission_tables_are_optional_in_the_activity_folder(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    (folder / "ref.xml").write_text(GCAM_XML, encoding="utf-8")
    output, cache = tmp_path / "activity", tmp_path / "cache"
    plain = build_activity(
        output, scenarios_dir=folder, region=REGION, years=YEARS, cache_dir=cache
    )
    assert "emissions_columns" not in plain
    assert "emissions_table" not in plain["scenarios"][0]
    manifest = build_activity(
        output, scenarios_dir=folder, region=REGION, years=YEARS, cache_dir=cache, emissions=True
    )
    (scenario,) = manifest["scenarios"]
    # The activity comes from its cache, and only the emissions are read anew.
    assert scenario["cached"]
    assert manifest["emissions_columns"] == EMISSIONS_COLUMNS
    assert scenario["emissions_table"] == "ref.emissions.csv"
    assert scenario["emissions_rows"] == len(EXPECTED_EMISSIONS)
    table = pd.read_csv(output / "ref.emissions.csv")
    assert _emission_rows(table) == EXPECTED_EMISSIONS
    assert sorted(p.name for p in output.iterdir()) == [
        "manifest.json",
        "ref.csv",
        "ref.emissions.csv",
    ]


def test_emission_tables_refuse_empty_sources_and_colliding_labels(tmp_path: Path) -> None:
    bare = GCAM_XML
    for marker in ("<Non-CO2", "</Non-CO2>"):
        assert marker in bare
    import re

    bare = re.sub(r"<Non-CO2.*?</Non-CO2>", "", GCAM_XML, flags=re.S)
    source = tmp_path / "bare.xml"
    source.write_text(bare, encoding="utf-8")
    with pytest.raises(GcamXmlError, match="no Non-CO2 emissions"):
        read_emissions_xml(source, label="bare", region=REGION, years=YEARS)
    folder = tmp_path / "scenarios"
    folder.mkdir()
    (folder / "ref.xml").write_text(GCAM_XML, encoding="utf-8")
    (folder / "ref.emissions.xml").write_text(GCAM_XML, encoding="utf-8")
    with pytest.raises(ScenarioError, match="collide"):
        build_activity(
            tmp_path / "activity",
            scenarios_dir=folder,
            region=REGION,
            years=YEARS,
            cache_dir=tmp_path / "cache",
            emissions=True,
        )


def test_xml_reader_rejects_broken_sources(tmp_path: Path) -> None:
    plain = tmp_path / "broken.xml"
    plain.write_text(GCAM_XML[: GCAM_XML.index("<region name")], encoding="utf-8")
    with pytest.raises(GcamXmlError, match="incomplete or invalid XML"):
        read_activity_xml(plain, label="broken", region=REGION, years=YEARS)
    with pytest.raises(GcamXmlError, match="exactly one XML"):
        read_activity_xml(
            _write_zip(tmp_path / "two.zip", members=2), label="two", region=REGION, years=YEARS
        )
    with pytest.raises(GcamXmlError, match="no region 'Japan'"):
        read_activity_xml(_write_zip(tmp_path / "ok.zip"), label="ok", region="Japan", years=YEARS)


def _fake_database(path: Path) -> Path:
    path.mkdir(parents=True)
    (path / "inf.basex").write_bytes(b"")
    return path


def test_discover_labels_files_and_databases(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    _write_zip(folder / "KAIST ref.xml.zip")
    (folder / "nz.xml").write_text(GCAM_XML, encoding="utf-8")
    (folder / "README.md").write_text("drop scenarios here", encoding="utf-8")
    _fake_database(folder / "one_run")
    _fake_database(folder / "output" / "database_basexdb")
    runs = {
        "one_run": [("Reference", "2026-01-01")],
        "database_basexdb": [("A", "2026-01-01"), ("B", "2026-01-01"), ("B", "2026-02-01")],
    }
    sources = discover(folder, list_scenarios=lambda db: runs[db.name])
    by_label = {s.label: s for s in sources}
    assert sorted(by_label) == ["A", "B", "KAIST_ref", "nz", "one_run"]
    assert by_label["KAIST_ref"].kind == "xml"
    assert by_label["one_run"].scenario_name == "Reference"
    assert by_label["B"].scenario_date == "2026-02-01"
    assert "saved 2 times" in by_label["B"].note


def test_discover_rejects_unreadable_entries(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    with pytest.raises(ScenarioError, match="holds no scenarios"):
        discover(folder)
    (folder / "notes.csv").write_text("x", encoding="utf-8")
    with pytest.raises(ScenarioError, match="is not a scenario"):
        discover(folder)
    (folder / "notes.csv").unlink()
    (folder / "ref.xml").write_text(GCAM_XML, encoding="utf-8")
    _write_zip(folder / "ref.zip")
    with pytest.raises(ScenarioError, match="more than one scenario is labeled ref"):
        discover(folder)


def test_extraction_is_cached_until_the_source_changes(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    source = folder / "ref.xml"
    source.write_text(GCAM_XML, encoding="utf-8")
    (scenario,) = discover(folder)
    cache = tmp_path / "cache"
    first, meta = extract(scenario, region=REGION, years=YEARS, cache_dir=cache)
    # aphiam-R5: 2025 has only GCAM's population, which runs past a scenario's last solved
    # period, so it is not a model year and its row is dropped.
    assert not meta["cached"] and meta["rows"] == len(EXPECTED) - 1
    assert meta["years_found"] == [2015, 2021] and meta["years_missing"] == [2025]
    assert 2025 not in set(first["year"])
    again, meta = extract(scenario, region=REGION, years=YEARS, cache_dir=cache)
    assert meta["cached"]
    pd.testing.assert_frame_equal(first, again)
    source.write_text(GCAM_XML.replace(">0.35<", ">0.5<"), encoding="utf-8")
    os.utime(source, ns=(1, 1))
    changed, meta = extract(scenario, region=REGION, years=YEARS, cache_dir=cache)
    assert not meta["cached"]
    assert changed.loc[changed["sector"] == "Beef", "value"].item() == 0.5


def test_activity_folder_holds_only_the_scenarios_present(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    (folder / "ref.xml").write_text(GCAM_XML, encoding="utf-8")
    (folder / "nz.xml").write_text(GCAM_XML, encoding="utf-8")
    output, cache = tmp_path / "activity", tmp_path / "cache"
    build_activity(output, scenarios_dir=folder, region=REGION, years=YEARS, cache_dir=cache)
    (folder / "nz.xml").unlink()
    manifest = build_activity(
        output, scenarios_dir=folder, region=REGION, years=YEARS, cache_dir=cache
    )
    assert sorted(p.name for p in output.iterdir()) == ["manifest.json", "ref.csv"]
    assert set(pd.read_csv(output / "ref.csv")["scenario"]) == {"ref"}
    (scenario,) = manifest["scenarios"]
    assert scenario["label"] == "ref" and scenario["cached"]


def test_manifest_records_sources_population_and_producer(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    source = folder / "ref.xml"
    source.write_text(GCAM_XML, encoding="utf-8")
    manifest = build_activity(
        tmp_path / "activity",
        scenarios_dir=folder,
        region=REGION,
        years=YEARS,
        cache_dir=tmp_path / "cache",
    )
    assert manifest["schema"] == ACTIVITY_SCHEMA
    assert manifest["gcam_region"] == "South Korea" and manifest["years"] == list(YEARS)
    assert manifest["columns"] == ACTIVITY_COLUMNS
    assert manifest["producer"]["package"] == "aphiam"
    (scenario,) = manifest["scenarios"]
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert scenario["source_sha256"] == {"ref.xml": digest}
    # 2025 has GCAM's population but no solved activity, so it is not a model year (aphiam-R5).
    assert scenario["population_thousands"] == {"2021": 51830.0}
    assert scenario["table"] == "ref.csv"


def test_producer_is_the_installed_release_outside_a_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import aphiam.gcam.scenarios as scenarios
    import aphiam.run.providers as providers

    monkeypatch.setattr(scenarios, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        providers, "installed_producer", lambda package: {"package": package, "commit": "abc123"}
    )
    assert scenarios.producer() == {
        "package": "aphiam",
        "commit": "abc123",
        "uncommitted_changes": None,
    }


def _basex_available() -> bool:
    return BASEX_ENV in os.environ or shutil.which("basex") is not None


@pytest.mark.skipif(not _basex_available(), reason="BaseX is not installed")
def test_basex_query_matches_the_xml_reader(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "ref.xml").write_text(GCAM_XML, encoding="utf-8")
    other = GCAM_XML.replace('name="KAIST_9_REF"', 'name="KAIST_9_NZ"').replace(">0.35<", ">0.2<")
    (documents / "nz.xml").write_text(other, encoding="utf-8")
    rerun = other.replace("2026-08-07T10:00:00", "2026-09-01T10:00:00").replace(">0.2<", ">0.1<")
    (documents / "nz_rerun.xml").write_text(rerun, encoding="utf-8")
    dbpath = tmp_path / "dbpath"
    env = dict(os.environ)
    env["JAVA_TOOL_OPTIONS"] = f"{env.get('JAVA_TOOL_OPTIONS', '')} -Dorg.basex.DBPATH={dbpath}"
    subprocess.run(
        [*basex_command(), "-c", f"CREATE DB database_basexdb {documents}"],
        check=True,
        env=env,
        capture_output=True,
    )
    db_dir = dbpath / "database_basexdb"
    assert sorted(list_basex_scenarios(db_dir)) == [
        ("KAIST_9_NZ", "2026-08-07T10:00:00"),
        ("KAIST_9_NZ", "2026-09-01T10:00:00"),
        ("KAIST_9_REF", "2026-08-07T10:00:00"),
    ]
    from_xml, _ = read_activity_xml(documents / "ref.xml", label="ref", region=REGION, years=YEARS)
    from_db = query_activity_basex(
        db_dir, label="ref", scenario_name="KAIST_9_REF", region=REGION, years=YEARS
    )
    assert _rows(from_db) == _rows(from_xml)
    emissions_xml = read_emissions_xml(
        documents / "ref.xml", label="ref", region=REGION, years=YEARS
    )
    emissions_db = query_emissions_basex(
        db_dir, label="ref", scenario_name="KAIST_9_REF", region=REGION, years=YEARS
    )
    assert _emission_rows(emissions_db) == _emission_rows(emissions_xml) == EXPECTED_EMISSIONS

    folder = tmp_path / "scenarios"
    folder.mkdir()
    (folder / "output").symlink_to(dbpath, target_is_directory=True)
    sources = {s.label: s for s in discover(folder)}
    assert sorted(sources) == ["KAIST_9_NZ", "KAIST_9_REF"]
    nz, _ = extract(
        sources["KAIST_9_NZ"], region=REGION, years=YEARS, cache_dir=tmp_path / "cache"
    )
    assert nz.loc[nz["sector"] == "Beef", "value"].item() == pytest.approx(0.1)


def test_add_copies_by_default_and_remove_clears_without_touching_originals(
    tmp_path: Path,
) -> None:
    from aphiam.gcam import scenarios as gcam_scenarios

    original = tmp_path / "elsewhere" / "policy.xml"
    original.parent.mkdir()
    original.write_text(GCAM_XML, encoding="utf-8")
    folder = tmp_path / "scenarios"

    copy = gcam_scenarios.add(original, folder)
    assert copy == folder / "policy.xml" and not copy.is_symlink()
    link = gcam_scenarios.add(original, folder, label="linked", how="link")
    assert link.is_symlink() and link.name == "linked.xml"
    assert {e["name"]: e["link"] for e in gcam_scenarios.entries(folder)} == {
        "linked.xml": True,
        "policy.xml": False,
    }
    with pytest.raises(ScenarioError, match="already exists"):
        gcam_scenarios.add(original, folder)
    with pytest.raises(ScenarioError, match="not a GCAM scenario"):
        gcam_scenarios.add(tmp_path / "elsewhere", folder)

    with pytest.raises(ScenarioError, match="is a copy"):
        gcam_scenarios.remove(["policy"], folder)
    done = gcam_scenarios.remove([], folder, everything=True, yes=True)
    assert len(done) == 2 and gcam_scenarios.entries(folder) == []
    assert original.is_file()  # the original is never touched


def test_entries_report_what_discovery_cannot_read(tmp_path: Path) -> None:
    from aphiam.gcam import scenarios as gcam_scenarios

    folder = tmp_path / "scenarios"
    folder.mkdir()
    (folder / "notes.csv").write_text("x\n", encoding="utf-8")
    (folder / "gone").symlink_to(tmp_path / "missing")
    problems = {e["name"]: e["problem"] for e in gcam_scenarios.entries(folder)}
    assert "not a GCAM" in problems["notes.csv"] and "no longer exists" in problems["gone"]
    gcam_scenarios.remove(["gone"], folder)  # a broken link can still be cleared
    assert [e["name"] for e in gcam_scenarios.entries(folder)] == ["notes.csv"]


def test_a_database_folder_with_a_space_reaches_basex_through_a_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # JAVA_TOOL_OPTIONS splits at whitespace. The stand-in BaseX lists the folder it was given.
    folder = tmp_path / "BaseX Databases"
    (folder / "ref").mkdir(parents=True)
    script = tmp_path / "fake_basex.py"
    script.write_text(
        "import os\n"
        "path = os.environ['JAVA_TOOL_OPTIONS'].split('-Dorg.basex.DBPATH=')[1]\n"
        "print(' ' not in path, sorted(os.listdir(path)))\n"
    )
    monkeypatch.setenv(BASEX_ENV, f"{sys.executable} {script}")
    monkeypatch.delenv("JAVA_TOOL_OPTIONS", raising=False)
    output = run_query(tmp_path / "query.xq", bindings={}, db_path=folder)
    assert output.strip() == "True ['ref']"
