# APHIAM user guide (draft)

This is a first draft, written with the app's first version (October 2026) from the
outline in the roadmap (`docs/roadmap.md`). The screenshots show the **synthetic example**
(`aphiam app --demo`), a made-up region and run, labeled so on every screen. Nothing in them
is a result.

**The app is a preview, not ready in v1.** v1 ships the command line, `aphiam` and its run
steps. Wherever this guide shows an app screen, the command it names (`aphiam check`,
`aphiam scenarios`, `aphiam run <step>`, `aphiam history`, `aphiam keys set NAME`) does the
same from the terminal, and that is how to run APHIAM in v1. The screens show what the app
is meant to become.

1. [What APHIAM is for, and what it is not](#1-what-aphiam-is-for-and-what-it-is-not)
2. [Install and setup](#2-install-and-setup)
3. [A first run with Korea](#3-a-first-run-with-korea)
4. [Running your own scenarios](#4-running-your-own-scenarios)
5. [Running on a cluster](#5-running-on-a-cluster)
6. [Reading the outputs](#6-reading-the-outputs)
7. [Building a region](#7-building-a-region)
8. [Methods](#8-methods)
9. [Glossary](#9-glossary)
10. [Data use, privacy, and citing APHIAM](#10-data-use-privacy-and-citing-aphiam)

## 1. What APHIAM is for, and what it is not

APHIAM is for GCAM modelers. You drop the output of your GCAM runs in and pick your region. For
every scenario against a reference scenario, you get air pollutant emissions placed on the map
with the region's data package, PM2.5 from InMAP, and the deaths attributable to that PM2.5 by
district, province and region. The emissions are GCAM's own, or the region's emission factors
applied to GCAM's activity. South Korea's main runs take GCAM-KAIST's own, which are calibrated
to Korea's national emission inventory (CAPSS), where it covers the source, when GCAM-KAIST
loads nzk-emissions' CAPSS-based non-CO2 input files.

It is not a tool for air quality or health specialists. InMAP is a reduced-complexity air
quality model, or RCM (Tessum et al. 2017, Thakrar et al. 2022), and the health impact
assessment applies health impact functions of the BenMAP-CE form to in-region PM2.5. Both
are fast enough to run across a set of GCAM scenarios. The PM2.5 APHIAM reports is the part
that comes from the region's own emissions in each scenario, not total ambient PM2.5.

You use APHIAM from the terminal (`aphiam ...`). The app (`aphiam app`) is a preview, not
ready in v1. It is a front end to the same commands, where every button writes the exact
`aphiam` command it runs into a command log, with its output.

![The Setup screen](screenshots/setup.png)

## 2. Install and setup

```bash
make install            # Python 3.11+, makes .venv with APHIAM and the region's pinned data packages
make inmap-install      # InMAP and its data, about 7.4 GB, and says so before downloading
cp .env.example .env    # or: .venv/bin/aphiam keys set NAME
.venv/bin/aphiam check  # the data packages against their pins, and missing keys
```

The rest of this section describes the preview app (`.venv/bin/aphiam app`, which opens
http://127.0.0.1:8765/?token=... in your browser). The app binds to your own machine only
and needs the token in the URL it printed, like Jupyter, because it runs commands. On first
launch it shows the data-use and privacy notice.

![The notice on first launch](screenshots/notice.png)

**Setup** shows the chosen region's data packages and keys, as `aphiam check` reports them,
and whether InMAP is installed:

- whether each data package is installed at the commit the region config pins
  (`Install` runs `aphiam install --role <role>`)
- whether InMAP is installed. Installing it downloads about 1.3 GB once and takes about
  7.4 GB of disk. The app states this before anything is downloaded, as the CLI does
  (`aphiam inmap`).
- which API keys the packages need and which are missing. Keys go in `.env`. The Settings
  screen writes them there (`aphiam keys set NAME`) and never shows them back. If a package
  needs a key you have not set, `aphiam run` asks for it in the terminal, or stops and says
  how to add it.

Below that are the **steps** of the run (GCAM output → emissions → InMAP → correction →
health → comparison with monitors → report). Each shows the data package, method, or both
that fill it, its version, and the alternatives (grayed out where in development).

## 3. A first run with Korea

With the Korea packages installed and InMAP in place, drop GCAM scenarios into `scenarios/`
as XML files, plain or zipped, or BaseX database folders. The file name is the scenario's
label. Name the reference scenario `ref.xml`, or name another with `--reference`.

![The Scenarios screen](screenshots/scenarios.png)

Then run every step with `.venv/bin/aphiam run all --region korea`, or the steps one by one
with `aphiam run <step>` (`activity`, `emissions`, `inmap`, `correct`, `health`, `compare`,
`report`).
`aphiam scenarios` lists the scenarios and the label each will carry. In the preview app the
Run screen has one button per step, each showing the exact command it will run.

![The Run screen](screenshots/run.png)

A Korea run of two scenarios and eight years is sixteen InMAP simulations, each about 5
hours to convergence on a 14-core laptop. `aphiam run inmap` prints its estimate of the time
before it starts and suggests a cluster for more than one scenario-year.

## 4. Running your own scenarios

Each choice is an option of `aphiam run` (`aphiam run --help`). The preview app shows the
same choices on its screens.

- **Region.** `--region` names a file in `configs/regions/`. A run covers only that GCAM
  region, at the resolution of its data packages.
- **Reference scenario.** The region config's `run.reference_scenario` by default (`ref` for
  Korea). Name another with `--reference`.
- **Population.** `--population gcam` (recommended) splits the scenario's own GCAM population
  across units and age bands by the health baseline, so population moves with the activity
  behind the emissions. `--population baseline` uses the baseline's counts instead, and
  APHIAM warns that population then no longer matches the GCAM run's.
- **Power sector.** GCAM's own (`--power-sector gcam`). MACRO is in development.
- **Emission masses.** Either the region's emissions package applies its own factors to
  GCAM's activity, or GCAM's own non-CO2 emissions are used, which the package maps to its
  source groups and allocates spatially (`--emissions-mass package` or `gcam`). The second
  needs a region package that can take GCAM's masses (`gcam_mass_args` in the region
  config). The region config's `emissions.mass` sets the default, and `package` when it sets
  none. Korea's is `gcam`, so its main runs take GCAM-KAIST's own emissions, and the
  package's own masses are the check (nzk-emissions' S5).
- **InMAP version.** The pinned Global InMAP in `configs/inmap/`. Adopting a newer release
  changes every result, so it is a maintainer decision.
- **Saving outputs.** Everything stays by default. To save space, name the intermediate
  outputs to keep (`--keep`) and the others are removed. The results always stay. A kept
  output is reused when nothing that fed it changed, and the log says so.

![After running steps: the command log](screenshots/run_health_done.png)

## 5. Running on a cluster

`aphiam run inmap --cluster folder` writes the InMAP jobs as a folder: their inputs,
configs and a Slurm job array. `make della` copies it to the cluster and submits it,
`make della-status` shows how the tasks stand, and `make della-fetch` copies the outputs back
and runs `aphiam cluster collect` on them. The run then continues with the steps after InMAP
(correct, health, compare, report). The app does none of this over SSH.
[`../how-to/run_on_a_cluster.md`](../how-to/run_on_a_cluster.md)
gives every command for Princeton's Della. A second mode, where APHIAM on the cluster
submits the jobs itself, is in development.

## 6. Reading the outputs

Everything lands in `results/runs/aphiam/<region>/`, and the preview app's Results screen
shows the same files.

- The concentration-response functions, Krewski first as the primary, then the others
  (GEMM, the region's own from `crfs.csv`). `crf_status.csv` says which ran and which were
  blocked for lack of an endpoint's baseline mortality rates.
- Deaths and avoided deaths (reference minus scenario) for the whole region and by every
  admin level the health package declares. Health is computed by admin unit, and the InMAP
  grid is only for maps.
- The report's figures and maps.
- Comparison with monitors, meaning the mean residual (observed minus modeled) and RMSE of
  InMAP at the monitoring stations for the evaluation year. A large positive mean residual
  is expected, because monitors also see foreign and natural sources.
- `run_record.json`, as which version of every input was used.
- The methods paragraph and bibliography of the run (`methods.md`, `aphiam methods`).
- The two outputs planned for GCAM modelers (the non-CO2 comparison and the emission factor
  table), grayed out until the emissions schema carries the factor table.

![The Results screen](screenshots/results.png)
![Figures and maps](screenshots/results_figures.png)

## 7. Building a region

Data builders prepare three packages per region (emissions, health, and optionally air
quality) in the layouts of `docs/schemas/`, and a region config pinning them. Run
`aphiam check-package <folder>` on a package's output before its commit is pinned in a region
config. `aphiam history` keeps every command. The preview app's **Build a region** screen
does the same.

![Build a region](screenshots/build.png)

## 8. Methods

By default APHIAM uses Global InMAP (the latest public release pinned in
`configs/inmap/`) and its own health impact functions of the BenMAP-CE form, with Krewski
2009 as the primary CRF and GEMM 2018 as a sensitivity. It adds the region's own functions
when the region's health package supplies them. Using an InMAP fork from a link, other
InMAP data files, and other health methods on the same PM2.5 change are in development.

## 9. Glossary

The shared glossary, [`docs/glossary.md`](../glossary.md), holds the terms with their
sources, for example [schema](../glossary.md#schema),
[data package](../glossary.md#data-package), [method](../glossary.md#method),
[step](../glossary.md#step) and [reference scenario](../glossary.md#reference-scenario).
Three names belong to APHIAM itself.

- **Admin unit**: the smallest area the health package reports (in Korea a district,
  si-gun-gu, of which there are 229 KOSIS units). Parent levels (province) and the whole
  region are summed from it.
- **Run folder**: `results/runs/aphiam/<region>/`, with `run_record.json`.
- **Command history**: every `aphiam` command with its outcome and log, in
  `.cache/history/` (`aphiam history`, the History screen).

![The History screen](screenshots/history.png)

## 10. Data use, privacy, and citing APHIAM

The data the region's packages download are not APHIAM's to give away. Do not
redistribute them, or datasets derived from them, beyond what each source's terms allow.
APHIAM collects nothing about you and sends nothing anywhere except the downloads your own
run asks for. Credentials in `.env` stay on your machine. Cite APHIAM with the root
`CITATION.cff`. The methods paragraph of every run names what else to cite.

![Settings: keys, InMAP version, where outputs go](screenshots/settings.png)
