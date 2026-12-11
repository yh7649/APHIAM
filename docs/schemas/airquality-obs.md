# `aphiam/airquality-obs/2`

A region's **air quality** package (optional) writes this, and APHIAM's comparison step
(`compare`) reads it. That step samples the reference scenario's InMAP simulation at every
selected monitor for the evaluation year (`compare.year` in the region config).

```text
<output_dir>/
  manifest.json
  <table>.parquet       (or .csv)
```

## `manifest.json`

| Key | Required | Meaning |
|---|---|---|
| `schema` | yes | `aphiam/airquality-obs/2` |
| `producer` | yes | `package`, `version`, `commit` of the package that wrote it |
| `table` | yes | `{"path": ..., "format": ..., "rows": ..., "sha256": ...}`, with the path relative to the manifest. APHIAM refuses a table whose row count or SHA-256 differs from `rows` or `sha256` |
| `required_columns` | yes | the eight columns below, in order |
| `region`, `dataset`, `years`, `pollutant_units`, `source`, `rows_*` | no | shown to users and recorded with the run |
| `sources`, `citations`, `notes` | no | as for every manifest ([`README.md`](README.md)) |
| `requested_years` | no | the years the package was asked for. The table holds only these |
| `coverage` | no | counts per year and pollutant (below), which `check-package` compares with the table |
| `completeness_rule` | no | the rule behind `analysis_ready`, e.g. `{daily_min_fraction, quarterly_min_fraction, required_valid_quarters}` |
| `qc` | no | how the hourly data were checked (config hash, rules, stage versions, what was masked, flag counts). Copied into the comparison step's manifest |
| `inputs` | no | the source files the table was built from, with checksums and download dates. Copied into the comparison step's manifest |
| `partition_producers` | no | the producer commits of intermediate outputs the table was assembled from |

`table.rows` and `table.sha256` are part of `table` and should always be written. Without
them APHIAM cannot tell that the table it reads is the one the manifest describes, and
`check-package` warns.

### `coverage`

A list with one entry per year and pollutant in the table. In this made-up example, 96 of
the 104 rows that are not analysis-ready have coordinates, so `located` is 494 + 96:

```json
{"year": 2021, "pollutant": "PM25", "rows": 615, "analysis_ready": 511, "located": 590,
 "usable": 494, "ready_unlocated": 17, "ready_unlocated_share": 0.0333,
 "by_admin_region": {"KR-11": {"ready": 40, "located": 40}},
 "by_station_type": {"background": {"ready": 452, "located": 435}}}
```

| Key | Meaning |
|---|---|
| `rows` | rows of that year and pollutant |
| `analysis_ready` | rows with `analysis_ready` true |
| `located` | rows with both coordinates, ready or not |
| `usable` | analysis-ready rows with both coordinates |
| `ready_unlocated` | analysis-ready rows without coordinates |
| `ready_unlocated_share` | `ready_unlocated / analysis_ready` (null, or 0, when nothing is ready), at full precision or rounded to 3 or more decimal places. `check-package` accepts a difference of up to 0.0005 |
| `by_admin_region` | optional, with an `admin_region` column. Per province, `ready` (analysis-ready rows) and `located` (those of them with coordinates, so it sums to `usable`). Analysis-ready rows without an `admin_region` are counted under `unknown`, so the `ready` values sum to `analysis_ready` |
| `by_station_type` | optional, with a `station_type` column. The same counts per station type, in lower case. Analysis-ready rows without a station type are counted under `unknown` |

Every key is optional, and only the keys present are checked. `check-package` reports a
problem when one disagrees with the table, when a breakdown leaves out a province or
station type that has analysis-ready rows, or when a year and pollutant in the table has no
entry. APHIAM's own counts use the same definitions
(`aphiam.compare.monitors.coverage_counts`).

## The table

The table has one row per monitor, year and pollutant, and `(station_id, year, pollutant)`
is unique. `check-package` reports a repeat, and the comparison step refuses a table that
repeats a monitor in the evaluation year.

| Column | Type | Meaning |
|---|---|---|
| `station_id` | string | the monitoring station's identifier (for AirKorea, the station code). With `pollutant` it identifies that station's measurement series for one pollutant |
| `year` | int | calendar year |
| `pollutant` | string | `PM25` is the one APHIAM checks. Others may be present |
| `unit` | string | `ug/m3` |
| `annual_mean` | float | annual mean, missing unless `analysis_ready` |
| `analysis_ready` | bool | a valid annual mean, one that meets the package's data completeness criteria and any data-status requirement it declares (for AirKorea, final confirmed data, not provisional). True or false (1 or 0). A missing value counts as false, and other values, such as `yes`, are refused |
| `latitude`, `longitude` | float | WGS84 degrees, missing when the location is unknown |

Keep every monitor in the table, located or not. The rows without coordinates are what lets
APHIAM count what the comparison loses.

### Optional columns

Any other column is provenance. The columns below have an agreed meaning in every region, so
APHIAM and other users can rely on them. A package that cannot fill one leaves it out or
writes `unknown`.

| Column | Type | Meaning |
|---|---|---|
| `station_type` | string | `background`, `traffic` (beside a road), `industrial` (in an industrial area or port) or `unknown`. The comparison step leaves out `compare.exclude_station_types` |
| `station_area` | string | `urban`, `suburban`, `rural` or `unknown` |
| `station_type_source` | string | where the type came from, in the package's words |
| `admin_region` | string | the first-level administrative division (province) the station was in that year, as an ISO 3166-2 code (e.g. `KR-11`) |
| `coordinate_match_confidence` | string | `authoritative` (coordinates published for that monitor and year), `high` (matched by a full, building-level address), `medium` (matched by a village- or road-level address, so the monitor is known but its siting less precisely) or `unresolved` (no coordinates) |
| `coordinate_source`, `coordinate_vintage` | string | where the coordinates came from (e.g. a station registry, an annual report) and its date or year |
| `hours_observed` | int | hours with a value in the source data |
| `hours_valid` | int | hours whose value counts toward `annual_mean` |
| `hours_invalid_nonmissing` | int | hours with a value set invalid (negative, a conflicting duplicate, no monitor ID) |
| `hours_masked_stuck` | int | hours removed because the instrument was stuck on one value (the package's rule) |
| `hours_review`, `hours_spike`, `hours_spike_unconfirmed`, `hours_range_limit`, `hours_extreme`, `hours_flatline` | int | hours that carry a qualifier flag from the package's QC ([qualifier flag](../glossary.md#invalid-null-data)). A qualifier flag never removes an hour by itself, but an hour that is also in a stuck run under the package's rule (for example a flatline held long enough) is counted in `hours_masked_stuck` and is not in `annual_mean` |
| `annual_mean_excl_unconfirmed_spikes` | float | `annual_mean` without the spikes the station's other PM size fraction (PM10 or PM2.5, same hour) did not show, as a sensitivity case |
| `dust_days` | int | days of the year on an official list of Asian dust (황사) events, missing when no list was supplied |
| `annual_mean_excl_dust` | float | the same annual mean without those days, with completeness judged on the other days. Missing without a list |

`compare.observed_column` can point the comparison step at a sensitivity annual mean
such as `annual_mean_excl_dust` instead of `annual_mean`. The methods paragraph then names
the column.

## How the comparison step selects monitors

For the evaluation year and `PM25`, a row is compared with InMAP when it passes these
checks, in this order. The first code in parentheses is the reason recorded for a row that
fails the check.

1. `analysis_ready` is true (`not_analysis_ready` otherwise).
2. It has a value in `compare.observed_column`, `annual_mean` by default (`no_annual_mean`).
3. Both coordinates are present (`no_coordinates`).
4. Its `station_type` is not in `compare.exclude_station_types`, `[traffic, industrial]` by
   default (`station_type_excluded`). This applies only when the table has a `station_type`
   column. A missing type counts as `unknown`, which is kept and counted (`station_type_unknown`)
   unless `exclude_station_types` names `unknown`.
5. It falls in an InMAP grid cell with a model value (`outside_grid`).

Every row left out is listed with its reason in `compare/monitors_excluded.csv`, and the
`selection` in the comparison step's manifest counts each step (`rows`, `analysis_ready`,
`with_annual_mean`, `with_coordinates`, `station_type_excluded`, `selected`, `outside_grid`,
`used`, `ready_unlocated`, `ready_unlocated_share`, `threshold`).

**The run stops** when more than `compare.max_unlocated_share` (default 0.05) of the
analysis-ready monitors have no coordinates, or more than that share of the selected
monitors fall outside the grid. Losing whole areas changes what the comparison measures, so
the loss has to be fixed in the package, or accepted by raising the share in the region
config.

`aphiam check-package` has no region config, so it applies its own fixed rule. It reports a
problem for every PM25 year in the table above 5% without coordinates, and a warning for any
loss at all. The comparison step checks only `compare.year`, against the region's
`compare.max_unlocated_share`. A multi-year output can therefore fail `check-package` for
a year the region never compares with InMAP. Raising the share in the region config does not
change `check-package`.

## Reading the result

InMAP runs on the region's own emissions only. Monitors also see foreign and natural sources
and the secondary PM2.5 they form, so a large positive residual (observed minus modeled) is
expected. The comparison step first removes the files an earlier run wrote, so a run that
stops leaves no result behind for the methods paragraph, the report or the app. It writes
these files in `compare/`:

- `monitor_model_comparison.csv`: each monitor's observed and modeled value and residual
- `cell_residuals.csv`: one row per grid cell holding monitors, with their mean residual
- `monitors_excluded.csv`: the monitors left out and why
- `inmap_pm25_fused.gpkg`: the residuals interpolated onto the grid, and the fused surface (modeled plus interpolated residual)
- `manifest.json`: the `selection`, the observation manifest's `producer`, `qc`,
  `coverage`, `inputs` and table checksum, the `diagnostics`, and `inmap_converged` (false,
  with an `inmap_note`, when InMAP stopped after a fixed number of iterations, which makes
  the comparison a diagnostic, not a result)

The diagnostics start with the residuals' mean and RMSE and the leave-one-out
cross-validated RMSE of the interpolated surface at the stations. Then come the same mean
and RMSE over grid cells (`per_cell`, where each cell counts once however many monitors it
holds, and `cells_with_multiple_monitors`) and the residual by station type
(`by_station_type`). Last is `all_stations`, the same statistics with the excluded station
types put back, as a sensitivity case.

## Versions

Everything above beyond the eight required columns and four required keys is optional. A
table without the optional parts still conforms, and the comparison step compares every
analysis-ready, located monitor when there is no `station_type` column.

**Version 2 (2026-12-10)** renamed five names to the glossary's terms
([monitoring station](../glossary.md#monitoring-station),
[station type](../glossary.md#station-type)) and dropped one. No meaning changed:

| Version 1 | Version 2 |
|---|---|
| `monitor_id` (required) | `station_id` |
| `site_type` | `station_type` |
| `site_area` | `station_area` |
| `site_type_source` | `station_type_source` |
| `site_type_native` | dropped, since it copied the package's own provenance column |
| `coverage[].by_site_type` | `coverage[].by_station_type` |

APHIAM still reads version 1 for one release. It renames those names to version 2's as it
reads them and drops `site_type_native`, so a package pinned before version 2 keeps
working. A package moves to version 2 by renaming its columns and its `schema`, and the
region config moves its `schema` and pin together.
