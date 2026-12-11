# The APHIAM app

`aphiam app` (`src/aphiam/app/`) is a local web app in the way Jupyter is. A small server
runs on the user's own machine and opens in their browser. Later a desktop window (for
example pywebview) may wrap the same single page. The app is a front end to the `aphiam`
command and nothing else. This page covers what the app is, how it is built, its screens and
the decisions behind its first version (2026-10-27). When one of them changes, change it
here.

**Status: a preview, not ready in v1.** v1 ships the driver, the `aphiam` command and its run
steps. The app runs (`aphiam app`, `aphiam app --demo`), but it is not finished, so the
README, `regions.md` and the user guide send users to the command line. The code stays here
for the release after v1.

## Who it is for, and what it is

- **Users are GCAM modelers**, not air quality or health specialists. They drop GCAM output
  in, pick their region, and get emissions, PM2.5 and health impacts against a reference
  scenario. The second group is data builders, who prepare a region's data packages.
- **Look.** A Swiss engineering report, the direction the project owner chose on
  2026-12-11, with a sidebar of sections and a main panel as in GCAM's ModelInterface. Black
  on white, grey (#6B6B6B) for muted text, and one red (#C8102E) only for what needs the
  user: a decision, an error, the cluster suggestion. IBM Plex Sans for text and Plex Mono
  for numbers, paths, commands and IDs, bundled in `static/fonts/` under the SIL Open Font
  License so the app works offline. Panels are ruled off with 1px black lines and have
  square corners. A black fill marks the current section and the main action, and numbers
  sit in tables. There is no dark theme, because the palette is fixed.
- **The app is only a front end.** The CLI (`src/aphiam/run/cli.py`, `run/steps.py`) is the engine.
  Every action the app takes is an `aphiam` command, run as one, and shown to the user. Never
  put model logic in the app (`AGENTS.md`).
- **Stata-like.** As in Stata, clicking a button writes the exact command into a command log,
  with its output, and the user can also type `aphiam` commands into a command box. A user
  who learns the app has learned the CLI.
- **Region-neutral**, like the rest of `src/aphiam/`. Regions, admin levels and names come
  from the region config and the data packages, never from the app.
- **One region per run.** A run covers only the user's own GCAM region, at the resolution of
  its data packages. There is no global filler data.
- **A run is a sequence of steps.** GCAM output → emissions → InMAP → correction →
  health → comparison with monitors → report. A data package (per region) fills each step,
  or a method (any region), or both. Show the steps, and in each step the package or method
  in use, its version, and its alternatives (grayed out where in development). Today the
  alternatives are:
  - InMAP: Global InMAP, or a fork from a link
  - power sector: GCAM, or MACRO
  - emission masses: the data package's, or GCAM's own, spatially allocated by the package
  - health: other methods later, run on the same PM2.5 change

  A user should see at a glance what their run is built from.

## How it is built

- Put the code in `src/aphiam/app/`, started by `aphiam app` (options: `--port`,
  `--no-browser`, `--region`).
- **Python backend, no JavaScript build step.** Researchers install with pip, and the app
  must work offline and on clusters. The suggested stack is FastAPI or Starlette with Jinja2
  templates, plus htmx or a little plain JavaScript. Vendor any front-end library into
  `static/` and never load one from a CDN. Put app-only dependencies in an optional extra
  (`aphiam[app]`, also in `dev`). `aphiam app` without them says how to install them.
- **Run commands as subprocesses** (`aphiam run ...`) and stream their output to the page. A
  run must survive a page reload, and the user can cancel it. A cancel ends the command's
  whole process group. One command at a time writes a run folder (aphiam-R9), from the app
  or a terminal. Closing the terminal that runs the app stops it like Ctrl-C, which cancels
  its commands.
- **Local and private.** Bind to `127.0.0.1` only. The server runs commands, so, like
  Jupyter, it opens the browser with a random token in the URL and refuses requests without
  it. The link sets a cookie named for the app's port (`aphiam_token_<port>`). After that the
  token counts only in that cookie or an `Authorization: Bearer` header. The server refuses a
  request whose Origin is not the app's own scheme, host and port, so a page on another port
  of `127.0.0.1` cannot start commands, and no other page may show the app in a frame. Never
  send anything off the machine, except the downloads a user's own run asks for.
- **What the token does not cover** (aphiam-R12). A browser sends a cookie to every port of
  a host, so the cookie also reaches any other server on `127.0.0.1` the browser visits, and
  that server could read the token. The app accepts this, because a hostile server already
  running on the machine is beyond what the app can defend against, and doing without the
  cookie would take a lot of new code. The token is also not one-time. It works until the
  app stops, so the link opens in a second browser too. The project owner delegated these
  two software design calls to the agents on 2026-12-11.
- **Folders the app refuses** (aphiam-R11). The app shows the files in the run and scenarios
  folders the user chooses. So it refuses a file system's root, the home folder, and the
  project folder or any folder that holds it, and a saved folder it refuses gives way to the
  default. Any other folder is allowed, and the command line takes any folder. The project
  owner delegated this software design call to the agents on 2026-12-11.
- **Credentials** live in `.env`. The app may write a key the user enters there, but only
  under a name the region declares (aphiam-R10). It never shows a stored key back, logs it,
  or records it, and it hides every key's value in a command's output.
- **Data use and privacy notice** on first launch, taken from the README's "Data use and
  privacy":
  - don't redistribute the data the region's packages download
  - APHIAM collects nothing and sends nothing anywhere
  - keys stay on the machine

  The formal user agreement comes later ([roadmap](roadmap.md), section 4).

## Screens

1. **Setup.** Choose a region from `configs/regions/`. Show the data packages and keys,
   as `aphiam check` reports them, and InMAP:
   - whether the data packages are installed at their pins
   - whether InMAP is installed
   - which keys are missing

   Each has an install button. Before InMAP installs, state its size and time
   (`disk_gb` and `download_minutes` in `configs/inmap/*.yaml`, and `inmap/installation.py:
   install_notice`), as the CLI does.

   Show the steps for this region, as above. For InMAP:
   - the default is the latest public Global InMAP
   - "use a fork (link)" is shown grayed out (`inmap_fork` in `run/development.py`)
   - choosing other InMAP data files is shown for later
2. **Scenarios.** The GCAM scenarios found in `scenarios/` (`aphiam scenarios`). Choose which
   to run and which is the reference (the region config's `run.reference_scenario` by
   default).
3. **Run.**
   - **Options.** Every option the CLI's `run` has (read `run/cli.py`, for example
     `--rebuild-data`), including:
     - population: "GCAM (recommended)" or the health baseline's own, which shows
       `BASELINE_WARNING` from `health/population.py`
     - power sector: GCAM, with MACRO grayed out
     - emission masses: the data package's, or GCAM's own (grayed out until the region's
       package declares `gcam_mass_args`)
     - which steps' outputs to keep, with InMAP's kept by default. When a saved output is
       reused because nothing that fed it changed, the log says so.
   - **Steps.** Each step is a button (activity, emissions, inmap, correct, health, compare,
     report, and all) showing its exact command, with a live log and a cancel.
   - **Time.** Before a long run, estimate it (scenario-years × about 5 hours per InMAP
     run) and suggest a cluster when it covers more than one scenario-year. The app never
     drives a cluster over SSH. The command line does (`aphiam cluster setup`, `run`, `status`,
     `fetch`). Two cluster modes:
     - APHIAM writes a ready-to-submit folder (`--cluster folder`, built, see
       [`how-to/run_on_a_cluster.md`](how-to/run_on_a_cluster.md))
     - APHIAM installed on the cluster submits the jobs (in development)
4. **Results.** For a finished run in `results/runs/aphiam/<region>/`:
   - deaths and avoided deaths (reference minus scenario) by every admin level the package
     declares, and for the region
   - by concentration-response function, with Krewski first as the primary and then the
     others available (GEMM, the region's own from `crfs.csv`). `crf_status.csv` says which
     ran.
   - the report's figures and maps. Health is computed by admin unit, and the InMAP grid is
     only for maps.
   - comparison with monitors
   - `run_record.json`, shown as which version of every input was used
   - the methods paragraph and bibliography for the run
   - for GCAM modelers, two planned outputs, shown grayed out until the emissions schema has
     the factor table (`docs/schemas/emissions-bundle.md`, "Planned"). Both are listed in
     `run/development.py`.
     - GCAM's own non-CO2 emissions compared with the regional ones
     - the emission factor table GCAM developers can feed back
5. **Analysis.** Sensitivity, uncertainty, comparison and decomposition are shown, grayed out
   and marked "in development" (`src/aphiam/run/development.py`). Read that list rather than
   hardcoding it, so a feature lights up when it is built.
6. **History.** Every command run, from the app or the terminal, with when it ran, the
   outcome and a link to its log. The user can copy or rerun one.
7. **Settings.** API keys (write only), the InMAP version in use, and where outputs go.

## Decisions on the first version (2026-10-27)

The project owner chose these answers to the first version's open questions.

1. **Nothing is deleted by default.** `--keep` defaults to every intermediate output
   (`run.DEFAULT_KEEP`). A user saves space by naming fewer. Done.
2. **Checking for a newer InMAP stays a button** (and `aphiam inmap --check-newer`), never
   automatic, so the app sends nothing unless asked. Releases check it anyway
   ([`how-to/releasing.md`](how-to/releasing.md)).
3. **The cluster suggestion shows for any run of more than one scenario-year.** Changed
   on 2026-12-11 from two hours of estimated InMAP time, once a converged run measured
   about five hours.
4. **The synthetic example stays `aphiam app --demo`**, for trying the app, tests and
   screenshots. It is not a region in `configs/regions/`.
5. **The command box runs only `aphiam` commands and refuses `keys set`**, so keys never
   reach the history. It refuses any `keys` command that could carry a value, so `keys set`
   with options before it too. Settings has the write-only fields.
6. **Packages will declare their own credentials** later, together with the "set up this
   region" step ([roadmap](roadmap.md), section 1, item 5). Until then the region config lists them.
7. **Citations are structured** (`aphiam/run/citations.py`, `docs/schemas/README.md`), as
   `title`, `authors`, `year`, `source`, `doi`, `url`, `type`, or one complete string. Every
   run writes `references.bib` beside `methods.md`. Done.
8. **The app is left out of the command history.** The commands run from it are recorded.
   Done.
9. **The token is new on every start**, as with Jupyter by default.
10. **The desktop window comes after v1.**
