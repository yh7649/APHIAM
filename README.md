# APHIAM

**Air pollution and health impacts of GCAM scenarios, at high resolution and with
region-specific data.**

APHIAM is for GCAM modelers. You drop in the output of your GCAM runs and pick your region.
APHIAM takes each scenario's air pollutant emissions, either GCAM's own or the region's
emission factors applied to its activity, and places them on the map with the region's data
package. South Korea's main runs take GCAM-KAIST's own emissions (nzk-emissions' S5), which are
calibrated to Korea's national emission inventory (CAPSS), where it covers the source, when
GCAM-KAIST loads nzk-emissions' CAPSS-based non-CO2 input files. It runs those emissions
through InMAP (Intervention Model for Air Pollution, Tessum et al. 2017) for PM2.5, in InMAP's
global configuration, Global InMAP (Thakrar et al. 2022). Then it estimates the deaths
attributable to them by district, province and nationally, against a reference scenario. Unlike
global source-receptor models such as TM5-FASST (Van Dingenen et al. 2018), APHIAM takes its
emissions, population and mortality from data built for the region, at the resolution of the
region's own districts.

APHIAM is not a tool for air quality or health specialists. InMAP is a reduced-complexity
air quality model, or RCM (Tessum et al. 2017, Thakrar et al. 2022), and the health impact
assessment applies health impact functions of the BenMAP-CE form to in-region PM2.5. That is
what makes APHIAM fast enough to run across a set of GCAM scenarios.

## Quick start

```bash
make install            # Python 3.11+, makes .venv with APHIAM and the region's pinned data packages
make inmap-install      # InMAP and its data: about 1.3 GB to download, 7.4 GB on disk
cp .env.example .env    # add the credentials the region's data packages need, and the
                        # folder of satellite PM2.5 files the bias correction reads
# drop GCAM scenarios into scenarios/: XML output files or BaseX database folders
.venv/bin/aphiam run all --region korea
```

Outputs land in `results/runs/aphiam/<region>/`. You get emissions, InMAP concentrations,
their bias correction, health tables at every level, a comparison with monitor observations,
figures, and a methods paragraph with its bibliography. `run_record.json` records every
input's version.
`aphiam --help` lists the commands, and `make help` lists the same commands as make targets.
APHIAM keeps every command in a history with its output (`aphiam history`).

**The app is a preview, not ready in v1.** v1 ships the command line above. `aphiam app`
(with `.venv/bin/pip install -e ".[app]"`) opens a local web app over the same commands. It
is not finished, so run APHIAM with `aphiam` from the terminal. `aphiam app --demo` opens a
synthetic example if you want to look at it. [`docs/app.md`](docs/app.md) describes what the
app is meant to become.

## How a run works

| Step | What happens | Who supplies it |
|---|---|---|
| activity | read each scenario's technology activity and population for the region | GCAM output, read by APHIAM |
| emissions | turn activity into InMAP-ready emissions (stacks and a ground-level grid) | the region's emissions package |
| inmap | one InMAP simulation per scenario-year | APHIAM, with a pinned InMAP (`configs/inmap/`) |
| correct | bias-correction terms per InMAP cell, from a base run and a target such as satellite PM2.5, evaluated against monitors | APHIAM's method, the region config's `correction:` block, files the user supplies |
| health | bias-corrected PM2.5 by admin unit, GCAM's population split by the region's data, baseline mortality rates, concentration-response functions | APHIAM's method, the region's health package |
| compare | the reference scenario's InMAP simulation compared with the region's monitoring stations (the comparison step) | APHIAM's method, the region's air quality package |
| report | tables and figures | APHIAM |

[`src/aphiam/health/README.md`](src/aphiam/health/README.md) explains the health method, and
[`src/aphiam/correction/README.md`](src/aphiam/correction/README.md) the bias correction. A
region config without a `correction:` block skips the correct step, and the health step then
runs on raw InMAP PM2.5 and warns.
[`docs/regions.md`](docs/regions.md) explains how regions and their data packages fit
together, and [`docs/schemas/`](docs/schemas/README.md) gives the file layout every data
package must write.

## Regions

| Region | Emissions | Health baseline | Monitors |
|---|---|---|---|
| South Korea (`korea`) | nzk-emissions | nzk-health (229 districts: si-gun-gu, KOSIS units) | nzk-airquality (AirKorea) |

Any other GCAM region can run once someone builds its three data packages in the layouts of
[`docs/schemas/`](docs/schemas/README.md).

### Reproducing the Korea results

APHIAM was built for Net Zero Korea (NZK), a Princeton University and KAIST collaboration that
supports Korea's national decarbonization. Its first use is estimating the air pollution and
health impacts of the collaboration's GCAM-KAIST scenarios for Korea, so Korea is its first
region. APHIAM itself holds no Korean data. To reproduce the Korea results you also need:

- **The Korea data packages** (`nzk-` stands for Net Zero Korea). `make install` installs
  [nzk-emissions](https://github.com/yh7649/nzk-emissions),
  [nzk-health](https://github.com/yh7649/nzk-health) and
  [nzk-airquality](https://github.com/yh7649/nzk-airquality) at the commits
  `configs/regions/korea.yaml` pins. Each repository documents its own methods, decisions
  and data sources. KEPCO's power plant factors are an optional plug-in,
  [nzk-emissions-kepco](https://github.com/yh7649/nzk-emissions-kepco).
- **Your own API keys.** Both are free, and every user registers for their own.
  nzk-health needs `KOSIS_API_KEY` ([KOSIS Open API](https://kosis.kr/openapi/)), and
  nzk-airquality needs `DATA_GO_KR_API_KEY` ([data.go.kr](https://www.data.go.kr)). Put them
  in `.env` (from `.env.example`) or set them with `aphiam keys set NAME`, which takes the
  names the region declares. `aphiam keys` lists the ones still missing.
- **The GCAM-KAIST scenarios.** None of these repositories includes them.

Another country's packages work the same way once they write the layouts in
[`docs/schemas/`](docs/schemas/README.md). The Korea packages are the working example.

## Project layout

```text
configs/
  regions/          one config per region: GCAM region, years, pinned data packages, options
  inmap/            pinned InMAP releases (Global InMAP by default)
  clusters/         Slurm clusters InMAP's jobs can run on, with the resources per job
docs/
  regions.md        regions, data packages, the run steps and their options, the preview app
  glossary.md       shared terms and their sources (BibTeX in glossary.bib)
  schemas/          the layout of every input APHIAM reads
  guide/            the user guide (draft), with the preview app's screens
  project/          authorship, data use
  how-to/           task guides: releasing.md (how to update and release APHIAM) and
                    run_on_a_cluster.md (InMAP on Della: set up once, then make della)
  roadmap.md        the open work, in order
  decisions.csv     APHIAM's modeling and interface choices, decided or open
  app.md            the app (a preview, not in v1): what it is, how it is built, its screens
scenarios/          drop GCAM scenarios here (ignored by Git except its README)
src/aphiam/
  run/              the `aphiam` command (cli.py, the engine an app front end calls), the
                    steps of a run (steps.py), data packages (providers.py), their keys
                    (credentials.py), every command's record (history.py), the run's
                    outputs (outputs.py), the methods paragraph and bibliography (methods.py,
                    citations.py), `aphiam check-package` (check_package.py) and features
                    shown but not available yet (development.py)
  app/              the local web app (`aphiam app`, a preview, not in v1), a front end
                    to the CLI. demo.py writes the synthetic example
  gcam/             reading GCAM XML and BaseX output
  inmap/            installing and running InMAP, here or on a cluster (cluster.py writes
                    and collects the cluster folder, remote.py sends, submits and fetches it)
  correction/       bias-correction terms per InMAP cell and their evaluation (README.md:
                    the method)
  health/           exposure, population, CRFs, deaths, report (README.md: the method)
  compare/          InMAP compared with monitor observations
  analysis/         sensitivity, uncertainty, comparison, decomposition (in development)
tests/              make test
```

Downloads and caches go in `.cache/` and run outputs in `results/`. Git tracks neither.

## Status

APHIAM 1.1 reads `aphiam/emissions-bundle/2`. `configs/regions/korea.yaml` pins nzk-emissions
v1.2.0, nzk-airquality v0.3.1 and nzk-health v0.3.0. v1 is the command line (`aphiam`
and its run steps). The app is a preview and not part of v1.

The correct step bias-corrects InMAP's PM2.5 before the health step reads it (aphiam-M4).
Korea's correction block is provisional until aphiam-M5, M6 and M7 are decided.

InMAP's jobs can run on a Slurm cluster. `make run CLUSTER=folder` writes them as a folder,
`make della` copies it to Della and submits it, `make della-status` shows how the tasks
stand, and `make della-fetch` brings the outputs back and collects them
([`docs/how-to/run_on_a_cluster.md`](docs/how-to/run_on_a_cluster.md)). This is built, and
two of its rules are still open (aphiam-R6, aphiam-R7).

Several features are listed but still in development. They are MACRO for the power sector,
building InMAP forks from source, other InMAP data files, the cluster submit mode, the
analyses, and the two non-CO2 outputs for GCAM modelers. Running one says so.
[`docs/roadmap.md`](docs/roadmap.md) lists what comes next, in order.

## Data use and privacy

The MIT license in `LICENSE` covers APHIAM's own code and documentation. It does not cover
the third-party material listed under Licenses or the data the region's packages download.
Users must not redistribute those data. Each package documents its sources and terms.
APHIAM collects nothing about its users and sends nothing anywhere except the downloads a
user's own run asks for. Credentials in `.env` stay on the user's machine and go only to the
data package that needs them. See
[`docs/project/data_provenance.md`](docs/project/data_provenance.md).

## Licenses

APHIAM's own code and documentation are under the MIT license in [`LICENSE`](LICENSE). The
third-party material it uses keeps its own terms.

- **InMAP** ([spatialmodel/inmap](https://github.com/spatialmodel/inmap)) is GPL-3.0.
  `aphiam inmap` downloads it from upstream, and APHIAM runs it as a separate program. APHIAM
  never redistributes InMAP or links to its code.
- **The Global InMAP model data** v1.1.0 are CC BY 4.0
  ([Thakrar et al. 2022](https://doi.org/10.5281/zenodo.6189451)). `aphiam inmap` downloads
  them from Zenodo.
- **The concentration-response function (CRF) values** in `src/aphiam/health/reference/`
  come from two sources. Krewski et al. (2009), HEI Research Report 140, is copyright the
  Health Effects Institute, all rights reserved. APHIAM uses only its factual values, one
  quoted sentence and two table titles, each cited by page. Burnett et al. (2018), *PNAS* SI
  Appendix Table S2, is CC BY-NC-ND 4.0. APHIAM transcribes only its factual parameters.
  Decision aphiam-H3 takes how the primary CRF is specified from
  [Huang et al. (2025)](https://doi.org/10.1016/j.oneear.2025.101232), *One Earth*, CC BY
  4.0, which supplies no values.
- **Quotations in [`docs/glossary.md`](docs/glossary.md)** stay under their sources'
  copyright. Each is used with attribution and cited with a locator.

## Authorship and citation

Yehyun Hong is the creator, primary author, and maintainer.
[`docs/project/authors.md`](docs/project/authors.md) lists contributions and AI assistance. If
you use APHIAM, cite it with [`CITATION.cff`](CITATION.cff).
[`docs/how-to/releasing.md`](docs/how-to/releasing.md) explains how releases are made.

## Development

`make check` formats, lints and runs the tests. [`AGENTS.md`](AGENTS.md) holds the
conventions.
APHIAM was separated from a research repository, which keeps the Korea-specific research
history privately.
