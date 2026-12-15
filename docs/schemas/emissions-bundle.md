# `aphiam/emissions-bundle/2`

A region's **emissions** package writes this from the activity tables
([`aphiam/gcam-activity/1`](gcam-activity.md)), and APHIAM's InMAP step reads it.

```text
<run>/emissions/
  manifest.json
  <scenario>/<year>/emission_inputs.json
  <scenario>/<year>/...                    the files it names
```

## `manifest.json`

| Key | Required | Meaning |
|---|---|---|
| `schema` | yes | `aphiam/emissions-bundle/2` |
| `producer` | yes | `package`, `version`, `commit` of the package that wrote it |
| `jobs` | yes | one per scenario-year, with `scenario`, `year`, and `emission_inputs` (the path of the job's emission inputs file, `emission_inputs.json`) |
| `mass_source` | no | `package` (the package computed the masses, the default when absent) or `gcam` (it mapped GCAM's own masses to its source groups and allocated them spatially) |

Cover the base year as well as the future model years, in the same format, so InMAP can be
compared with monitor observations in that year.

## `emission_inputs.json`

`inputs` lists exactly two files, one for each `allocation_geometry`, with paths relative
to this file.

| `allocation_geometry` | `format` | Contents | `units` |
|---|---|---|---|
| `point` | `shapefile` | elevated point sources (stacks), with fields `height` (m), `diam` (m), `temp` (K), `velocity` (m/s), and the pollutants `VOC`, `NOx`, `NH3`, `SOx`, `PM2_5` | `kg/year` |
| `grid` | `coards` | ground-level sources on a regular lon/lat grid, NetCDF-3 (COARDS), one variable per pollutant | `kg`, with `coards_year` |

Both files hold annual totals. There is no temporal allocation, because InMAP is an
annual-average model.

Each input also has an `id` and a `sector`, InMAP's emissions-sector label for the file.
`sector` names a group of sources, usually the same on both files (nzk-emissions writes
`gcam_kaist`). It does not name a release height, which `allocation_geometry` gives. APHIAM
writes the grid's `sector` as its key under InMAP's `COARDSFiles`, and InMAP uses it as the
SCC of the grid's records. Coordinates are WGS84.

Stacks must not be turned into grid cells. Their height and plume rise decide how far their
emissions travel before reaching people.

## On GCAM's own masses

A region config may give its emissions package `gcam_mass_args` ([`regions.md`](../regions.md)).
These are the extra command arguments that make the package take emission masses from GCAM instead
of computing them. With `aphiam run --emissions-mass gcam`, or without that option on a region
config whose `emissions.mass` is `gcam` (Korea's), APHIAM writes the activity folder's emissions
tables ([`gcam-activity.md`](gcam-activity.md), "Optional: GCAM's own emissions"), runs the
package's command with those arguments added, and requires the manifest's `mass_source` to be
`gcam`.

The package then only allocates the masses spatially. It writes the same emissions bundle
with the same spatial method, plus its own record of what GCAM left out (a species or
technology its mapping expects but GCAM has no technology for). A package without
`gcam_mass_args` cannot be run this way. The run stops and says so.

## What APHIAM reads, and what it ignores

APHIAM runs the package's command with `{activity_dir}` and `{output_dir}` (and the package's
workspace in its `home_env` variable). Then it reads only these:

- in `manifest.json`, `schema`, `producer` (its `commit` must be the pinned one), `jobs[]`
  (`scenario`, `year`, `emission_inputs`), and `mass_source` when present
- in each `emission_inputs.json`, the `point` input (`format`, `path`, `units`) and the
  `grid` input (`format`, `id`, `sector`, `path`, `units`, `coards_year`), chosen by
  `allocation_geometry`
- the two files those name, which it checks as above and passes to InMAP

APHIAM ignores everything else a package writes. That covers other manifest keys, extra keys
on jobs, diagnostics, emissions summaries, factor tables (until the planned one below), and
the package's own workspace and research. A package can carry as much research and
provenance as it likes without changing what APHIAM depends on.

## Planned: the regional emission factors

Packages will also write the emission factors they used, by GCAM sector, subsector,
technology, pollutant and year, so APHIAM can compare GCAM's own non-CO2 emissions with the
regional ones and give GCAM developers a table of region-specific emission factors per GCAM
technology (an emission factor table). nzk-emissions already writes one per scenario,
`factors/<scenario>.csv`, with one row per GCAM technology, pollutant and year. Its columns
fall into three groups.

- What the factor is for: `sector`, `subsector`, `technology`, `fuel`, `process`, `group_id`,
  `pollutant`, `year`.
- The factor itself: `factor`, `unit`, `driver` (the activity it multiplies).
- Where it comes from: `factor_method`, the method that gives the factor (for Korea
  `capss_2021_calibrated`, `kepco_annual_ef`, `kepco_tsp_capss_size`, `kepco_pm25_capss_bc`,
  `proxy_group` or `gcam_gap_fill`), and `group_status`, which also says why a factor is
  blank (such as `not_estimated_by_gcam`).

That layout is the starting point for the schema, but it is not part of version 2 yet.

## Changes from version 1

Version 2 renames what version 1 named after the files' height instead of their sources.

| Version 1 | Version 2 |
|---|---|
| `jobs[].manifest` | `jobs[].emission_inputs` |
| `sector` `elevated` (point file) and `ground` (grid file) | `sector` names the source group on both files, and `allocation_geometry` is `point` or `grid` |

APHIAM reads version 2 only. A package that writes version 1 must move to version 2 before
a region config can pin it.
