# Roadmap

This is everything still to do to make APHIAM the app we planned, most important and
earliest first, for the maintainers and their agents. Delete an item when it is done (Git
keeps it), and add new ones where they belong. [`how-to/releasing.md`](how-to/releasing.md)
explains how to update and release APHIAM. The modeling choices are in
[`decisions.csv`](decisions.csv). The rules behind these items are in
[`regions.md`](regions.md), [`schemas/`](schemas/README.md) and the health method,
[`src/aphiam/health/README.md`](../src/aphiam/health/README.md).

## 1. Now: finish the restructure

1. **First converged Korea run.** Run InMAP to convergence for `ref` and `nz`, every year,
   on a Slurm cluster with `--cluster folder`
   ([`how-to/run_on_a_cluster.md`](how-to/run_on_a_cluster.md)), then `correct`, `health`,
   `compare`, `report`. The old proof-of-concept numbers are retired, and these will be the
   first real ones.
   - Rebuild `observations/` on this Mac and on the cluster with `aphiam install` at the current
     nzk-airquality pin before the first `compare`. An output written by 0.1.0 fails the new
     checks (163 of 511 ready 2021 PM2.5 monitors unlocated, 31.9%).
   - From the monitor-check review (2026-11-12), the IDW reach (250 km) and per-monitor
     residual surface stay for the single-year evaluation (aphiam-M3). Per-cell and
     station-type diagnostics come first. Revisit them for the multi-year data fusion and
     evaluation design. The app's comparison card still shows only the monitor count, not
     the selection. Years 2015-2020 exceed the 5% unlocated limit (5.3-10.8%). How a
     multi-year data fusion and evaluation would treat them follows nzk-airquality's decision
     aq-L4 (its `docs/decisions.csv`). That design would be a calibration only if it fits
     model parameters, and would then name the held-out years.
   - The correct step exists (`aphiam run correct`, `src/aphiam/correction/README.md`). It
     waits on two things: the converged `ref` 2021 base run, and the WashU V6.GL.02.04
     satellite files in a folder named by `APHIAM_SATELLITE_PM25_DIR` in `.env`. Then
     `aphiam run correct`, `health` and `report` give corrected results with no further code.
     Korea's `correction:` block holds the project owner's leaning and is marked provisional
     until aphiam-M5 is decided (its base run, satellite years and grid), as are the step's
     own rules (aphiam-M6, aphiam-M7). Its evaluation sets 2021 alone against the 2019-2023
     mean. WashU's product is calibrated to ground monitors, so check whether those include
     AirKorea's before reading that evaluation as out of sample. An optional test compares the
     step with an offset made outside APHIAM once its files are on this machine
     (`APHIAM_EXTERNAL_CORRECTION_FILES`, `tests/test_correction_step.py`).
2. **Choose the InMAP grid.** APHIAM pins the official InMAP v1.9.6 and
   `InMAPData_v1.0.0.ncf`. Its data record (Zenodo v1.1.0) holds the variable grid
   `global_inmap_004x003_v1.1.0.gob` (273,739 cells), and the v1.0.0 grid,
   `global_inmap_004x003_v1.0.0.gob`, has 172,789 cells. A per-cell offset computed on one
   grid does not line up with the other's cells. Which grid this study uses goes with the
   baseline question in aphiam-M5. If it is the v1.0.0 grid, pin it in `configs/inmap/`.
3. **nzk-emissions' inputs without a login.** Korea pins the public nzk-emissions, which
   downloads CAPSS from its publishers and an OpenStreetMap extract (about 600 MB) from its
   public `inputs-v1` release. Check on this Mac and on a cluster that a clean install fetches
   the inputs. `NZK_EMISSIONS_INPUTS_URL` in `.env` stays, for a local copy.
4. **Show which emissions choices are still open in a run.** nzk-emissions keeps its modeling
   choices in a decision log (`docs/decisions.csv`), each decided or open. Once Korea pins
   that version, decide whether the run record and report should list the open ones.

5. **Ship APHIAM with Korea ready for collaborators.** v1 ships the driver (the `aphiam`
   command and its run steps). The app is a preview and not part of v1 (item 8 of
   section 3). A collaborator gets APHIAM, drops their GCAM runs into `scenarios/`, and
   gets nzk-emissions' outputs as intended. Most of it works already. `make install` pulls
   the pinned data packages, and a run writes nzk-emissions' emission factor table and
   emissions bundle into the run folder. Still to do:
   - **Access.** APHIAM and all three data packages are public: nzk-emissions,
     nzk-airquality (v0.3.1) and nzk-health (v0.3.0), and so is the KEPCO plug-in
     (nzk-emissions-kepco, v1.0.1).
   - **Inputs.** The one-time download of nzk-emissions' inputs (item 3) becomes a "set up
     this region" step in `aphiam install` and the app's Setup screen. Each data package
     declares what it downloads (and how big) and which keys it needs. APHIAM then asks
     "download now (recommended)?" and asks for missing keys. If the user skips the
     download, it happens on the first run.
   - **Outputs.** Show the emission factor table and the emissions maps in the report (and,
     after v1, the app), not only as files in the run folder.
   - **Docs.** A short guide for collaborators.
   - **Pins.** `configs/regions/korea.yaml` pins the public nzk-emissions at v1.2.0 (2026-12-11),
     the public nzk-airquality at v0.3.1 (2026-12-11) and the public nzk-health at v0.3.0
     (2026-12-11). In package mode every user gets power calibrated to CAPSS 2021, because the
     config passes `--power-factors capss_only`. With `mass: gcam`, power's mass of a pollutant
     GCAM-KAIST reports follows the non-CO2 input files GCAM-KAIST loaded, and is CEDS-based
     without them. The KEPCO plug-in is listed under `plugins:` at v1.0.1 and changes no factor
     unless the command says `--power-factors kepco` (aphiam-R3). The run record keeps the command
     and the plug-in pins.

   nzk-emissions also runs on its own (`build --scenarios`), through APHIAM's GCAM reader at
   a pinned version, so both ways in give the same results.

## 2. Methods: decisions for the project owner and the PIs

1. **Analysis math**, to drop into the shells already in `src/aphiam/analysis/`:
   - sensitivity analysis
   - Monte Carlo uncertainty
   - scenario comparison beyond each scenario against the reference
   - decomposition (population growth, aging, baseline mortality, exposure). The method
     exists, but which years and which reference are open.
2. **Korea health baseline gaps** (nzk-health, `docs/health_baseline.md`, "Known gaps"):
   - KOSIS has no district projection for 전라남도 or 세종. Since v0.2.0 their units keep
     their 2024 share of the province in each age band, times KOSIS's province projection,
     so a county ageing faster than its province is not seen
   - projections end in 2042, and after that each district and age band follows GCAM's
     population (aphiam-H7), so a district's own trend fades over about 10 years
   - single-year district baseline mortality rates are noisy in small districts (pool years?).
     After 2024 every district keeps its 2024 rate times Korea's WPP 2024 change for its age
     band (nzk-health v0.3.0, its health-M3), so districts do not converge or diverge
   - there are no non-accidental or NCD+LRI rates, so Byun 2024 and GEMM are blocked
3. **Non-CO2 outputs for GCAM modelers**:
   - a comparison of GCAM's own non-CO2 emissions with the regional ones, by sector,
     pollutant and year
   - the emission factor table GCAM developers can feed back (for example into
     GCAM-KAIST v9). This needs a factor table in the emissions schema. nzk-emissions
     already writes a per-technology emission factor table with each factor's source
     (`docs/schemas/emissions-bundle.md`, "Planned"), so the schema can start from it.
     For Korea the feed-back exists in another form. nzk-emissions now writes GCAM-KAIST's
     Korean non-CO2 emissions calibrated to CAPSS 2005-2021, as GCAM add-on input files
     (CAPSS-based non-CO2 input files, first released in v0.3.0 on 2026-11-11, described in
     its `docs/gcam_nonco2.md`).
   - **Runs on GCAM's own masses** (`--emissions-mass gcam`, 2026-11-11). APHIAM reads
     GCAM's non-CO2 emissions per technology, and the data package only allocates them
     spatially. Korea declares nzk-emissions' `gcam_mass_args`, and the pinned v1.2.0
     accepts them, so a Korea run can use it. Since 2026-12-15 the Korea config says
     `mass: gcam`, the project owner's decision for the main runs (nzk-emissions' S5), with
     `package` as the check. Once GCAM-KAIST reads the CAPSS-based non-CO2 input files, both
     ways should agree in 2021 wherever CAPSS has an estimate.
4. **Mortality at a coarser level than population** (province rates for every district),
   if small-district rates are too noisy.
5. Parked: health effects of other pollutants (ozone, NO2), and of emission changes
   directly, without InMAP.

## 3. Product: the engine the app will use

1. **Clusters.** `--cluster folder` is built, with `make della-setup`, `della`,
   `della-status` and `della-fetch` to drive it from the laptop
   ([`how-to/run_on_a_cluster.md`](how-to/run_on_a_cluster.md)). Still to do:
   - Run `make della-setup` against Della once and fix what it finds.
   - The first real run with it on Della, then set `configs/clusters/della.yaml`'s
     resources from `jobstats`, and confirm the Della facts the guide marks "to confirm".
   - The project owner's call on its conventions (aphiam-R6, aphiam-R7, aphiam-R8, open).
   - Submit mode: APHIAM installed on the cluster submits the jobs itself (`--cluster
     submit`, in `run/development.py`).
2. **Keys.** The Korea packages' own READMEs should say the keys are listed in the region
   config.
3. **InMAP versions.**
   - `aphiam inmap --check-newer` tells users when a newer Global InMAP exists. Still to do:
     let them choose it (recorded in the run).
   - Build a fork from source (`build_from:`, in development).
   - Let users choose other InMAP data files (`inmap_data` in `run/development.py`).
4. **Citations from the packages.** `citations` stays an optional manifest key (decision
   aphiam-R4). nzk-health and nzk-airquality write theirs. nzk-emissions writes none yet, so
   the methods paragraph cannot cite its sources. Add them in its next release.
5. **Example data.** A small ready-made Korea example, with saved InMAP outputs, so new
   users and app development can try APHIAM without 7.4 GB of downloads, API keys and hours
   of runs.
6. **MACRO for the power sector** (`--power-sector macro`, in development).
7. **Built-in national population and mortality (later).** This is for users without
   regional health data, or who choose not to use their GCAM population. Ship national
   population by age and sex to 2100 for every GCAM region, with matching baseline
   mortality rates, from a reputable source. Candidates are UN World Population Prospects
   (every country, by age and sex, to 2100) and the Wittgenstein Centre's SSP projections
   (the same SSPs as GCAM, so they agree with its populations). APHIAM would then run
   nationally with no health package, making packages like nzk-health optional. Each
   release then checks the source for a new revision
   ([`how-to/releasing.md`](how-to/releasing.md)).
8. **The app**, a preview, not ready in v1. The first version is built, and
   [`app.md`](app.md) describes what it is and its screens. Next:
   - a desktop window (pywebview) hosting the same page, after v1
   - the Korea example with saved InMAP outputs (item 5) in place of the synthetic one
   - a user guide beyond the draft in `docs/guide/`, once the screens settle

## 4. Documentation and release

1. **User guide.** A first draft with the app's screens is in `docs/guide/README.md`
   (2026-10-27). It needs the Korea walk-through once a real run exists. Outline:
   1. What APHIAM is for (GCAM modelers) and what it is not
   2. Install and setup: InMAP size and time, API keys
   3. A first run with Korea
   4. Running your own scenarios: region, reference scenario, population option, InMAP
      version, saving outputs
   5. Running on a cluster
   6. Reading the outputs: maps, health, non-CO2 comparison, emission factor table, run
      record, methods paragraph
   7. Building a region (data builders): schemas, region IDs and levels, region config,
      checks
   8. Methods: the defaults, using an InMAP fork, adding a health package
   9. Glossary: schema, data package, step, admin unit, ...
   10. Data use, privacy, and citing APHIAM
2. **Technical documentation**, from the module docs and `src/aphiam/health/README.md`.
3. **Legal.** A user agreement (do not redistribute data) and a privacy statement (APHIAM
   never shares user data). Their wording is in the README's "Data use and privacy" and in
   [`project/data_provenance.md`](project/data_provenance.md). It has not yet been reviewed
   with Princeton, and that review is still to do.
4. **Check the Korea packages' outputs.** Run `aphiam check-package` on the three Korea
   packages' outputs and fix what it finds (it warns when a manifest declares no
   `citations`).
5. **Going public.** A docs site, a Zenodo DOI per release, and a model description paper
   (for example in Geoscientific Model Development).
6. Later: a second region, when someone builds its data packages.
7. **Later: machine-readable schema files.** Turn each page in `docs/schemas/` into a
   versioned schema file in an existing standard (Frictionless Data's Table Schema for the
   tables, JSON Schema for the manifests), so one definition drives all of these:
   - `aphiam check-package` and the app's "Build a region" screen
   - the check APHIAM makes when it reads a package's output in a run
   - data builders' own tests, which can load the same files
   - the schema pages themselves, generated from them

   A wrong column, type or unit is then caught with one clear message wherever it appears.
8. **The rest of the NZK repositories' conventions** (agreed 2026-12-03). Two were done on
   2026-12-10: no loose modules (they are in `src/aphiam/run/`), and a decision log. Still
   to do:
   - one folder per step, each with a `README.md`, and a short header on each script (what it
     does, then Reads, Writes and Decisions)
   - tests named `test_<step>_<module>.py`
   - the repository folder looks like a fresh clone. Untracked, it holds only `.venv/`,
     `.env` and what a run downloads or writes (`.cache/`, `results/`, `scenarios/`).
