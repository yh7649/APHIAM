# `aphiam/health-baseline/1`

A region's **health** package writes this, and APHIAM's health step reads it. It holds the
region's admin units, how its population splits across them and across age bands, and
baseline mortality rates. [`src/aphiam/health/README.md`](../../src/aphiam/health/README.md)
explains how APHIAM uses it.

```text
<output_dir>/
  manifest.json
  admin_units.geojson     (any format geopandas reads: GeoJSON, GeoPackage, shapefile)
  population.csv
  mortality.csv
  crfs.csv                (optional)
```

## `manifest.json`

| Key | Required | Meaning |
|---|---|---|
| `schema` | yes | `aphiam/health-baseline/1` |
| `producer` | yes | `package`, `version`, `commit` of the package that wrote it |
| `region` | yes | the region's name, used for the whole-region rows of the results |
| `admin_level` | yes | the level of the units (`district`, `county`, `municipality`, `province`, `state`, ...). Results are reported at this level |
| `parent_levels` | no | coarser levels every unit belongs to, finest first, e.g. `["province"]`. Results are also reported at each |
| `files` | yes | `admin_units`, `population`, `mortality` and optionally `crfs`, each `{"path": ..., "sha256": ...}`, with paths relative to the manifest |
| `admin_level_local`, `notes`, `sources` | no | the local name of the level, caveats, and where the data came from, shown to users |

## `admin_units`

One feature per unit, polygons with a coordinate reference system.

| Column | Required | Meaning |
|---|---|---|
| `admin_id` | yes | stable, unique ID. Prefix it with the country's ISO code to keep it unique if regions are ever combined, e.g. `KOR-11010` |
| `admin_name` | yes | the name to show, in any language |
| `<level>_id` | for each parent level | the unit it belongs to at that level, e.g. `province_id` |
| `<level>_name` | no | that unit's name, e.g. `province_name` |
| anything else | no | carried along, e.g. the source's own code (`admin_code`) or an English name |

## `population.csv`

| Column | Required | Meaning |
|---|---|---|
| `admin_id` | yes | a unit of `admin_units` |
| `year` | yes | calendar year |
| `age_band` | yes | `<low>-<high>` or `<low>+`, e.g. `30-34`, `80+`, with the same bands in every year, covering every age from 0 |
| `population` | yes | persons |
| `source` | no | e.g. `registered` (registered population), `projected`, or how a gap was filled. APHIAM never reads it, so a package may rename its values in a release of its own, without a new schema version |

Every year must cover every unit and every age, even ages no CRF uses, because APHIAM
matches the bands' total to GCAM's population of the whole country. APHIAM uses the shares,
multiplied by GCAM's national population, unless the user chooses the baseline's own counts.
For a model year the baseline lacks, APHIAM uses the latest year before it. Past the last
year, each unit and age band starts from its value and its growth a year over the step from
the year before, and moves to GCAM's growth (`src/aphiam/health/README.md`). So projections
should reach as far as possible, and their last two years are best consecutive.

## `mortality.csv`

| Column | Required | Meaning |
|---|---|---|
| `admin_id`, `year`, `age_band` | yes | as in `population.csv` |
| `endpoint` | yes | the cause the rate covers, such as `all_cause` (needed by the primary CRF), `non_accidental`, `ncd_lri`, ... |
| `rate_per_person` | yes | deaths per person per year, between 0 and 1. Divide a rate per 100,000 by 100,000 |
| `deaths` | no | the registered deaths (vital statistics) behind the rate |

APHIAM uses the year itself, or else the latest year before it. A CRF whose endpoint has no
rates is reported as blocked.

## `crfs.csv` (optional)

The region's own concentration-response functions (sensitivity CRFs), such as cohort studies
of its own population, in the columns of APHIAM's
[`crf_parameters.csv`](../../src/aphiam/health/reference/crf_parameters.csv). The table needs
at least `crf_id`, `label`, `model_type` (`log_linear`), `endpoint`, `beta_per_ugm3`,
`beta_ci_low_per_ugm3`, `beta_ci_high_per_ugm3`, `valid_age_min`, `counterfactual_ugm3` and
`lowest_measured_ugm3`. Each `crf_id` must differ from APHIAM's.

`hazard_ratio` (with `hr_ci_low`, `hr_ci_high`) is the hazard ratio or relative risk per
`increment_ugm3` as the source reports it. `lowest_measured_ugm3` is the lowest
concentration measured in the source cohort (optional, and blank means unknown).
`exposure_metric` is the averaging window the CRF was estimated on. `specification_role` is
`primary` or `sensitivity` and nothing else, with any sub-role (a lower bound, an age group,
a policy benchmark) in `notes`. `check-package` warns on another value.

## Optional columns for later

Columns such as `sex`, income group or occupation are allowed and carried along, but APHIAM
does not split results by them yet. Splitting deaths by such a group needs both the
population and the baseline mortality rates by that group.
