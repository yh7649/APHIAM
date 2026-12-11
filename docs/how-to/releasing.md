# Updating and releasing APHIAM

This is the checklist for every APHIAM release, for the maintainers and their agents. Work
through it in order. Each step says what to check and where the answer goes. The open work
is in [`roadmap.md`](../roadmap.md).

## 1. Check what APHIAM pins upstream

APHIAM pins everything it downloads, so a release is when those pins move. For each source,
find its newest version and decide whether to adopt it. If you adopt it, update the file
named and say so in the release notes.

| Source | Where to look | What to update |
|---|---|---|
| Global InMAP executable | https://github.com/spatialmodel/inmap/releases (`gh release list -R spatialmodel/inmap`) | `configs/inmap/global_inmap.yaml`: `version`, `release_url`, `source_commit`, `expected_executable_version_output` |
| Global InMAP model data | the Zenodo record in that file (`model_data_record`). Look for a newer version of the record | `model_data_*` keys and `disk_gb`, measured after a fresh `aphiam inmap --force` |
| Built-in national population and mortality (once it exists, see the roadmap) | the source's latest revision (e.g. UN World Population Prospects, Wittgenstein Centre) | the packaged tables and their version in the release notes |
| CRF evidence | new or corrected parameters in the studies behind `src/aphiam/health/reference/crf_parameters.csv` | the table and `crf_evidence.csv`, with sources |
| Korea's data packages | each repository's default branch: nzk-emissions, nzk-health, nzk-airquality, and nzk-emissions-kepco when the config lists it as a plug-in | `configs/regions/korea.yaml`: both `source` and `commit` for each (a plug-in's under `emissions.plugins`), then `aphiam install` and `aphiam check` |
| Korea's hand-sourced data, kept in nzk-emissions and nzk-emissions-kepco | every row of nzk-emissions' `src/nzk_emissions/reference/gcam_kaist_input_files.csv`, by its `source_url` and `note`. Mainly: CAPSS on air.go.kr (a new inventory year, or revisions to 2021), the OpenStreetMap extract on Geofabrik, and one-off files such as the CREA report. KEPCO's raw files are listed in nzk-emissions-kepco's `src/nzk_emissions_kepco/reference/kepco_raw_files.csv`, and its scrapers (the KEPCO companies, KHNP, EPSIS) are rerun there to see what is new | in the package that holds the file, put new or revised files in a new release (`inputs-v2`, never over `inputs-v1`, so older versions stay reproducible) with their checksums, rebuild, and tag. Then re-pin it here like any package change |
| GCAM | a new GCAM release's output format | read one of its scenarios (`aphiam scenarios`, `aphiam run activity`) before claiming support |
| Python dependencies | security fixes for the pins in `pyproject.toml` | the pins, then a full test run |

Adopting a new InMAP or new InMAP data changes every result. Rerun the Korea example and
note the change in the release notes.

The same goes for CAPSS. Korea's factors are calibrated on CAPSS 2021, GCAM-KAIST's own
calibration year.

- **A revision to the 2021 numbers** changes the factors.
- **A newer CAPSS year** doesn't replace 2021 by itself. Adopting it is a methods decision
  for the project owner and the PIs (the roadmap, section 2).

Either way, rerun the Korea example and say what changed in the release notes.

## 2. Check the release itself

1. The working tree is clean and on `main`, with every feature branch merged.
2. `make check` passes.
3. A Korea run completes end to end (`aphiam run all`), or, while full runs take too long,
   `correct`, `health`, `compare` and `report` on saved InMAP outputs.
4. Schemas: if a schema changed, its version and `docs/schemas/` say so, and the region
   packages write the new version.
5. In-development features (`src/aphiam/run/development.py`) still say so, and anything built
   since has left that list.

## 3. Update the metadata

1. The version in `pyproject.toml`, `CITATION.cff` and `src/aphiam/__init__.py` (`__version__`,
   which the methods paragraph and the cluster folders print).
2. `README.md`, `docs/regions.md`, `docs/project/authors.md`,
   `docs/project/data_provenance.md` where contributors, sources, methods or terms changed.
3. `docs/roadmap.md`. Delete finished items (Git keeps them) and add what the release revealed.

## 4. Tag and publish

```bash
git tag -a vX.Y.Z -m "APHIAM X.Y.Z"
git push origin vX.Y.Z
```

Create a GitHub release from the tag. Its notes say what changed for users, every upstream
pin that moved (from step 1), what results it changes, and its known limitations.

## Archive releases with Zenodo

Zenodo archives each GitHub release and gives it a DOI. The repository owner sets this up
once.

1. Signs in to Zenodo and opens the GitHub integration page.
2. Synchronizes repositories and enables `yh7649/APHIAM` (Zenodo needs the repository to be
   public, or a plan that covers private ones).
3. Creates a tagged GitHub release. Zenodo archives it and issues a version DOI.
4. Adds the DOI to `CITATION.cff` and the README. Cite the concept DOI for the project in
   general and the version DOI where exact reproducibility matters.

The root `CITATION.cff` gives GitHub its **Cite this repository** link and Zenodo its metadata.
Add an ORCID to the author entry once one is available, and never a placeholder.
