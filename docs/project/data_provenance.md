# Data use, provenance and privacy

## What the license covers

The MIT license in `LICENSE` applies to APHIAM's own code and documentation. It does not
cover the quotations in `docs/glossary.md`, which stay under their sources' copyright, and it
grants no rights to third-party data. The README's Licenses section lists the third-party
material APHIAM uses and its terms.

## Data APHIAM downloads itself

| Data | Source | Terms |
|---|---|---|
| Global InMAP executable | [spatialmodel/inmap releases](https://github.com/spatialmodel/inmap/releases) | GPL-3.0. APHIAM downloads it from upstream and runs it as a separate program. It never redistributes InMAP or links to its code. |
| Global InMAP model data v1.1.0 | [Zenodo 10.5281/zenodo.6189451](https://doi.org/10.5281/zenodo.6189451) | CC BY 4.0. Cite Thakrar et al. (2022), https://doi.org/10.5281/zenodo.6189451. |

Both are pinned in `configs/inmap/global_inmap.yaml` (release, commit, MD5) and recorded in
`.cache/inmap/installation_manifest.json`.

## Data the user supplies: satellite PM2.5 for the bias correction

The correct step reads satellite PM2.5 files the user supplies. APHIAM never downloads them,
never tracks them in Git, and records only their paths and SHA-256 (in
`correction/manifest.json` and `run_record.json`). The region config names the setting that
points to their folder (`APHIAM_SATELLITE_PM25_DIR` in `.env` for South Korea).

| Data | Source | Terms |
|---|---|---|
| WashU ACAG SatPM V6.GL.02.04, annual CNN PM2.5, 0.01 degree NetCDF, 1998-2023. The downloaded files are named `V6GL02.04.CNNPM25.GL.<year>01-<year>12.nc` | [satpm.org/v6-gl-02-04](https://www.satpm.org/v6-gl-02-04). Cite the method paper the page gives (for V6.GL.01, whose method V6.GL.02.04 follows): Shen, S., Li, C., van Donkelaar, A., Jacobs, N., Wang, C., and Martin, R. V. (2024), Enhancing global estimation of fine particulate matter concentrations by including geophysical a priori information in deep learning, *ACS ES&T Air*, https://doi.org/10.1021/acsestair.3c00054 | The product page said CC BY 4.0 when checked on 2026-12-11, and that the estimates "are primarily intended to aid in large-scale studies". Check the licence again before publishing corrected fields or anything derived from them. The page marks this version retired and lists V6.GL.03 first under Data Access. |

## Data the region's packages download

Each data package downloads its region's data into its own workspace
(`.cache/providers/<region>/<role>/`) and documents its sources and terms in its own
repository. South Korea's packages are nzk-emissions (CAPSS and spatial inputs), its
optional plug-in nzk-emissions-kepco (KEPCO's plant data, used only when the config asks
for it), nzk-health (KOSIS population and mortality, 행정동 boundaries) and nzk-airquality
(AirKorea monitors).
Every output manifest names the package release that wrote it, and `run_record.json` keeps
it with the run.

**Users must not redistribute these data or the datasets derived from them**, including the
health baseline and monitor tables in a run folder, beyond what each source's terms allow.

## GCAM scenarios

The GCAM output a user drops into `scenarios/` stays theirs. It is never tracked by Git, and
`run_record.json` keeps only its file names and SHA-256 hashes.

## Privacy

APHIAM collects nothing about its users and has no telemetry. It connects only to the
sources a user's own run needs (InMAP's release and data, and each data package's sources).
Credentials in `.env` stay on the user's machine. APHIAM passes each one only to the data
package that needs it and never writes it into a manifest, log, or run record.
