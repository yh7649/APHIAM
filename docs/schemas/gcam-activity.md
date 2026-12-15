# `aphiam/gcam-activity/1`

APHIAM's activity step writes this from the GCAM scenarios in `scenarios/`, and the
region's **emissions** package reads it. An emissions package never parses GCAM output
itself, so it works with any GCAM version that writes the standard output.

```text
<run>/activity/
  manifest.json
  <label>.csv           one per scenario
```

## `manifest.json`

The manifest holds `schema`, `producer` (APHIAM's commit), `gcam_region`, `years` and
`columns`. Per scenario it holds `label`, `kind` (`xml` or `basex`), `source`,
`source_sha256` (every source file), `rows`, `years_found`, `years_missing`,
`population_thousands` by year, and `table`.

`years` are the periods the activity step read (`gcam.years` in the region config). A
scenario's model years are its `years_found`: the first of `years`, then every listed period
up to the scenario's own last one, so scenarios may end in different years. A model year is
one GCAM solved, with technology activity. GCAM writes its population to 2100 even for a
scenario that stops at 2050, so a year with only the population row is not one, and the table
leaves it out. A scenario with
a gap (the first year missing, or a listed period before its last one) stops the run before
the emissions step (aphiam-R5). An emissions package should build each scenario's own years.

## `<label>.csv`

The table has one row per technology flow and year.

| Column | Meaning |
|---|---|
| `scenario` | the scenario's label (its file or folder name in `scenarios/`) |
| `sector_type`, `sector`, `subsector`, `technology` | GCAM's names |
| `flow` | `input` or `output` |
| `flow_name` | the input or output good (e.g. `refined liquids industrial`) |
| `unit` | GCAM's native unit (EJ, Mt, billion pass-km, ...) |
| `year` | model year |
| `value` | physical quantity, summed over every vintage operating that year |

The region's population is the pseudo-technology `sector_type=demographics,
sector=population` (unit thousands), from GCAM's `populationMiniCAM/total-population`. The
health step uses it as the national population.

## Optional: GCAM's own emissions

A run that takes its emission masses from GCAM (`aphiam run --emissions-mass gcam`, or a
region config whose `emissions.mass` is `gcam`) also writes each scenario's own non-CO2
emissions per technology, from the same scenario file
(`queries/emissions_by_technology.xq`, or the streaming XML reader):

```text
<run>/activity/
  <label>.emissions.csv     one per scenario, only when asked for
```

The manifest then has `emissions_columns`, and each scenario `emissions_table` (the file
name), `emissions_rows` and `emissions_years_missing`. A package must not expect them
otherwise. A scenario with no non-CO2 emissions at all is an error. A run on GCAM's masses
stops if any year is missing, since the package would have nothing to place there. The table
has one row per technology, species and year.

| Column | Meaning |
|---|---|
| `scenario`, `sector_type`, `sector`, `subsector`, `technology` | as in `<label>.csv`, so the two tables join |
| `species` | GCAM's name for it (`NOx`, `SO2_2`, `NMVOC`, `BC`, `NH3_AGR`, `CO_AWB`, ...) |
| `unit` | GCAM's native unit (Tg for most species, Gg for F-gases, MTC for `CO2_FUG`) |
| `year` | model year |
| `value` | emissions, summed over every vintage operating that year |

Only `Non-CO2` emissions are read, meaning a `Non-CO2` element directly under a technology
and its `emissions` for the year. CO2 is not read. Adding these files kept the schema at
version 1.

## Reading GCAM from another package

An emissions package can also run on its own, from GCAM scenarios dropped into its own
folder. It should call APHIAM's reader rather than parse GCAM itself, so a scenario gives
the same activity whether it comes through APHIAM or not.

```python
from aphiam.gcam.scenarios import build_activity

manifest = build_activity(
    output_dir,                    # the activity folder to write
    scenarios_dir=scenarios_dir,   # GCAM XML files or BaseX database folders, as in scenarios/
    region="South Korea",          # the region's name in GCAM output
    years=[2021, *range(2025, 2101, 5)],   # 2021, then every five years to 2100
    cache_dir=cache_dir,           # where to cache extractions: the package's own workspace
    emissions=False,               # True also writes <label>.emissions.csv (above)
)
```

The command-line version is `python -m aphiam.gcam.scenarios --scenarios-dir <folder>
--output-dir <folder> --region "South Korea" --years 2021 2025 ... --cache-dir <folder>`.

- **Install APHIAM at a pinned commit**, for example as an optional extra of the package. The
  manifest's `producer.commit` then records that commit.
- **BaseX database folders need GCAM's BaseX** (`APHIAM_BASEX`, see `.env.example`). XML files
  don't.
