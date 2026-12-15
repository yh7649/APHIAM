# Regions and their data packages

APHIAM works for any GCAM region that someone has built data for. Everything specific to a
region comes from its **region config** (`configs/regions/<region>.yaml`) and the **data
packages** that config pins. These are separately versioned packages that supply the
region's emissions, health baseline and, optionally, monitor data. The methods are APHIAM's
and the same everywhere. They are InMAP and the health impact assessment (the health impact
function and its concentration-response functions).

```text
                    GCAM scenarios (scenarios/)
                              │
region config ──────────▶  APHIAM  ◀────── InMAP (configs/inmap/)
                              │
          ┌───────────────────┼────────────────────┐
          ▼                   ▼                    ▼
  emissions package     health package      air quality package
  (required)            (required)          (optional: comparison)
```

South Korea (`korea`) uses nzk-emissions, nzk-health and nzk-airquality.

## Running a region

```bash
make install            # .venv with APHIAM and the region's pinned data packages
make inmap-install      # InMAP and its data, about 7.4 GB (says so before downloading)
# drop GCAM scenarios into scenarios/ (see scenarios/README.md)
aphiam run all          # or: make run
```

| Step | `aphiam run …` | What it does | Writes in `results/runs/aphiam/<region>/` |
|---|---|---|---|
| 1 | `activity` | Reads every scenario's activity for the region's GCAM region | `activity/` ([schema](schemas/gcam-activity.md)) |
| 2 | `emissions` | The emissions package turns activity into InMAP-ready emissions | `emissions/` ([schema](schemas/emissions-bundle.md)) |
| 3 | `inmap` | One InMAP simulation per scenario-year | `inmap/` |
| 4 | `correct` | Bias-correction terms per InMAP cell from a base run and a target (satellite PM2.5, a regridded table or monitors), evaluated against monitors ([method](../src/aphiam/correction/README.md), skipped without a `correction:` block) | `correction/` |
| 5 | `health` | The health package's baseline, then exposure, population and deaths against the reference scenario, on bias-corrected PM2.5 when the config has a `correction:` block (raw InMAP, with a warning, when it has none) | `health_baseline/` ([schema](schemas/health-baseline.md)), `health/` |
| 6 | `compare` | The reference scenario's InMAP simulation for the evaluation year compared with the region's monitoring stations, counting every monitor left out and stopping when too many cannot be placed ([selection](schemas/airquality-obs.md#how-the-comparison-step-selects-monitors), skipped without an air quality package) | `observations/` ([schema](schemas/airquality-obs.md)), `compare/` |
| 7 | `report` | Tables and figures | `tables/`, `figures/` |

`run_record.json` in the run folder records the region config and its SHA-256, the
activity's source-file hashes and the options used. For each data package it records the
release, whether it matched the pin, whether it was built with uncommitted changes
(`uncommitted_changes`, when the package says), the command APHIAM ran and each plug-in's
pin with the commit installed. A package built with uncommitted changes still runs, with a
warning. The health baseline and the monitor observations do not change with the
scenarios, so a later run reuses them while the pinned release is unchanged.
`--rebuild-data` builds them again.

The options (`aphiam run --help`) are `--region`, `--scenarios-dir`, `--run-dir`,
`--reference`, `--iterations` (0, the default, runs InMAP to convergence), `--workers`,
`--population` (`gcam` or `baseline`), `--power-sector` (`macro` is in development),
`--emissions-mass` (`package`, or `gcam`, which takes GCAM's own non-CO2 emissions, spatially
allocated by the region's package, and needs `gcam_mass_args` below. Without the option, the
region config's `emissions.mass` decides, and `package` when it sets none),
`--emissions-workspace`, `--rebuild-data`, `--allow-unpinned` (a development run with a
package not at its pinned commit, which the run record notes), `--keep` (below),
`--cluster` and `--cluster-config` (below).

**Which outputs stay.** The results (`correction/`, `health/`, `compare/`, `tables/`, `figures/`,
`methods.md`) always stay. The intermediate outputs (`activity/`, `emissions/`, `inmap/`)
all stay by default. Naming fewer in `--keep` (`none`, or a comma-separated list) removes
the others once every step of the invocation that reads them has finished.

A kept output is reused when nothing that fed it changed. For InMAP simulations that means
the checksums of their inputs. For the emissions bundle it means the activity's source
hashes, the package's pin, its command (with any `gcam_mass_args`) and each plug-in's pin
and installed commit. The health baseline and monitor data are reused while the pinned
release is unchanged. The log says `reusing` or `Reused` when that happens.

**Time.** Before the InMAP step runs, APHIAM estimates its time (scenario-years × about 5
hours, divided by `--workers`) and suggests a cluster for more than one scenario-year.
`--cluster folder` writes the InMAP jobs as a folder for a Slurm cluster
(`configs/clusters/<name>.yaml`, named by `--cluster-config`, default `della`), and the run
stops there. `aphiam cluster run` copies it to the cluster and submits it, and `aphiam
cluster fetch` copies the outputs back and runs `aphiam cluster collect`, after which the
later steps continue. [`how-to/run_on_a_cluster.md`](how-to/run_on_a_cluster.md) gives the
commands.
`--cluster submit` is in development.

**Command history.** Every `aphiam` command, typed or run from the app, is appended to
`.cache/history/commands.jsonl` with when it ran, its arguments, its outcome and the path of
its log (`.cache/history/logs/<id>.log`, which holds everything it and its subprocesses
printed). `aphiam history` lists them. Credentials never reach the file. Arguments that look
like secrets are redacted, and so is everything after `aphiam keys set NAME`. The values of
variables whose names end in `KEY`, `TOKEN`, `SECRET`, `PASSWORD` or `PASS` are replaced by
`[redacted]` in the logs and in the app, as typed and URL-encoded.

**Methods paragraph.** The report step (and `aphiam methods`) writes `methods.md` in the run
folder. It holds a paragraph naming every input's version and the functions that ran, and a
bibliography assembled from APHIAM's own references and the `citations` each data package
declares in its manifest ([`schemas/README.md`](schemas/README.md)).

## The region config

```yaml
region: korea
name: South Korea
gcam:
  region: South Korea          # the region's name inside GCAM output
  years: [2021, 2025, 2030, ..., 2100]   # each scenario runs from 2021 to its own last one
activity:
  power_sector: gcam           # macro: in development
emissions:
  mass: gcam                   # GCAM's own masses, placed by the package (needs gcam_mass_args).
                               # package: the package's own masses. Korea's main runs use gcam.
inmap: global_inmap            # configs/inmap/global_inmap.yaml
providers:
  emissions:
    package: nzk-emissions
    source: git+https://github.com/<owner>/nzk-emissions.git@<commit>
    commit: <commit>           # full 40-character SHA; source must end with it
    command: [nzk-emissions, build, --activity, "{activity_dir}", --output-dir, "{output_dir}"]
    home_env: NZK_EMISSIONS_HOME
    schema: aphiam/emissions-bundle/2
    plugins:                   # optional: installed beside the package when this account can
      - package: <plug-in>     # read them, skipped (with a message) otherwise
        source: git+https://github.com/<owner>/<plug-in>.git@<commit>
        commit: <commit>
    credentials:               # optional: keys the package reads from .env
      - env: SOME_API_KEY
        description: what it is for
        url: https://where.to/get/one
    citations: [...]           # optional: references, if the manifest does not declare them
    gcam_mass_args: [--mass-source, gcam]   # optional: how the package takes GCAM's own masses
  health: {...}                # same keys; schema aphiam/health-baseline/1
  air_quality: {...}           # optional; schema aphiam/airquality-obs/2
health:
  population: gcam             # or baseline
compare:
  year: 2021
  max_unlocated_share: 0.05    # stop when more ready monitors than this lack a place
  exclude_station_types: [traffic, industrial]   # used when the table has station_type; a missing type is unknown
  observed_column: annual_mean
run:
  reference_scenario: ref
correction:                    # optional: bias correction before the health step
  status: provisional          # or decided
  form: additive               # or ratio
  base: {kind: run, scenario: ref, year: 2021}   # or kind: shapefile with path_setting
  target:
    kind: satellite            # or regridded_csv, monitors
    files_setting: APHIAM_SATELLITE_PM25_DIR     # a folder set in .env, never a path here
    file_pattern: "<name with {year}>.nc"
    variable: PM25
    years: [2019, 2020, 2021, 2022, 2023]
    min_valid_share: 0.0
  missing: none                # or nearest
  domain_margin_degrees: 1.0   # degrees past the health baseline's bounding box
  grid_mismatch: refuse        # or area_weighted (the only key with a default, refuse)
  evaluation: {metrics: [n, mean_bias, nmb, nme, rmse, r], held_out: external_target}
```

[`src/aphiam/correction/README.md`](../src/aphiam/correction/README.md) explains each key of
`correction:`. Files the correction reads are named by a setting in `.env` (or the
environment), so the region config holds no machine paths.

## What a data package must do

1. **Be a pip-installable package**, pinned in the region config to a commit. `aphiam install`
   installs `<package>[extras] @ <source>`, and `--source ROLE=<local checkout>` installs a
   local copy in editable mode instead. Optional plug-ins under `plugins:` are installed
   after it at their pins. When one cannot be installed (a private repository the user cannot
   read), it is skipped with a message. The package must run without its plug-ins and say in
   its manifest whether it used one. A commit of forty zeros marks a pin not filled in yet (a
   release still to be tagged). `aphiam install` stops at such a package and skips such a
   plug-in.
2. **Expose a command** that takes `{output_dir}` (and, per role, inputs such as
   `{activity_dir}` or `{evaluation_year}`). The emissions command builds every year of each
   scenario's activity. APHIAM runs it with `home_env` set to the
   package's own workspace, `.cache/providers/<region>/<role>/`, where it keeps its
   downloads. Credentials it needs are read from APHIAM's `.env` and passed through. List
   them under `credentials:` (the variable's name, what it is for, where to get one) so
   `aphiam check` and `aphiam keys` can say which are missing. A name must end in `KEY`,
   `TOKEN`, `SECRET`, `PASSWORD` or `PASS`, so the logs hide its value, and must not be one
   that changes how commands run, such as `PATH` or `PYTHONPATH` (aphiam-R10). APHIAM asks
   for a missing one the moment the package needs it. `aphiam keys set NAME` stores one of
   the declared names, reading the value from stdin and never showing, logging or recording
   it.
3. **Write `manifest.json` in the output folder** with `schema` (checked) and `producer`
   (`{package, version, commit, …}`). APHIAM refuses a producer whose commit is not the
   pinned one unless `--allow-unpinned`.

[`schemas/`](schemas/README.md) gives the layout each role must write. Before handing a
package over, run `aphiam check-package <output folder>`. It reads the manifest's schema and
runs the same checks APHIAM's steps run, listing every problem (the app's "Build a region"
screen does the same). It reads no region config, so for monitor data it holds every year
in the table to 5% of analysis-ready monitors without coordinates. The comparison step
checks only `compare.year`, against `compare.max_unlocated_share`
([`schemas/airquality-obs.md`](schemas/airquality-obs.md)).

## The app (a preview, not in v1)

The app is not ready in v1, so run APHIAM with the `aphiam` commands above. The code stays
in `src/aphiam/app/` as a preview, and [`app.md`](app.md) says what it is meant to become.

`aphiam app` starts a local web app (`.venv/bin/pip install -e ".[app]"`) on 127.0.0.1
with a token in its URL, like Jupyter, and opens it in the browser. It is a front end to the
command line and nothing more. Every button runs an `aphiam` command and writes it to a
command log with its output, and the command box takes typed `aphiam` commands.

The screens follow the steps above. They are Setup (`aphiam check`, installs, keys),
Scenarios, Run (every option of `aphiam run`, one button per step, the time estimate),
Results, Analysis (in development), History, Settings, and Build a region for data
builders. `aphiam app --demo` opens a synthetic example region and run (`aphiam demo`
writes it under `.cache/synthetic/` and `results/runs/aphiam/synthetic/`). It is labeled
synthetic everywhere, and its numbers mean nothing.

## GCAM reading

`aphiam.gcam` reads GCAM XML output (plain or zipped) in Python and BaseX database folders
with BaseX. BaseX is only needed for database folders. Set `APHIAM_BASEX` to use the jar
that ships with GCAM. Each scenario is cached in `.cache/gcam_activity/` until its source changes.
