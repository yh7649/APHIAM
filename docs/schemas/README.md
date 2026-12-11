# Schemas: the layouts APHIAM's inputs must have

A schema is the agreed layout of the files one program writes and another reads. It fixes
which files there are, which columns they hold, and the columns' names, units and meaning.
APHIAM never knows where a region's data came from. It reads files in these layouts, so
anyone who builds a region's data in these layouts can run APHIAM for that region.

| Schema | Who writes it | What it holds |
|---|---|---|
| [`aphiam/gcam-activity/1`](gcam-activity.md) | APHIAM, from the GCAM scenarios | every technology's activity by year, and population |
| [`aphiam/emissions-bundle/2`](emissions-bundle.md) | the region's **emissions** package | InMAP-ready emissions for every scenario-year |
| [`aphiam/health-baseline/1`](health-baseline.md) | the region's **health** package | admin units, population and baseline mortality rates |
| [`aphiam/airquality-obs/2`](airquality-obs.md) | the region's **air quality** package (optional) | annual means at monitoring stations, to compare InMAP with |

The correct step's inputs are not written by a data package. The user supplies satellite
files, or a table already averaged onto InMAP cells, and
[`src/aphiam/correction/README.md`](../../src/aphiam/correction/README.md) gives their layouts
and the step's outputs.

## Building a region

1. Write one package per role (emissions, health, and optionally air quality), each a pip-
   installable Python package with a command that takes `--output-dir` and writes a
   `manifest.json` plus the files its schema names. A package keeps its own downloads in a
   workspace folder whose path APHIAM passes in an environment variable.
2. Put the region's identifiers in the data. APHIAM does not translate names or codes. Every
   admin unit gets a stable `admin_id`, and the health package declares which level its
   units are (`district`, `province`, ...) and which coarser levels they belong to.
3. Stamp every manifest with `producer`, the package, version and git commit that wrote it.
   APHIAM refuses an output whose commit is not the one the region config pins.
4. Add `configs/regions/<region>.yaml` naming the GCAM region and pinning each package
   ([`docs/regions.md`](../regions.md)).

Korea's three packages (nzk-emissions, nzk-health, nzk-airquality) are working examples.

## Keys every manifest may carry

Besides `schema` and `producer`, any manifest may declare these keys. They are for users
and for the methods paragraph APHIAM writes for every run.

| Key | Meaning |
|---|---|
| `citations` | a list of references for the data. Each is a mapping with `title` (required), `authors` (a list of names as they should print, ending with `"et al."` to shorten), `year`, `source` (journal with volume and pages, report series or publisher), `doi`, `url`, and `type` (`article`, `report`, `software`, `dataset` or `misc`). A reference that can't be split up may be one complete string. APHIAM copies them into `run_record.json`, the run's bibliography (`methods.md`) and its BibTeX file (`references.bib`) |
| `sources` | a short list of where the data came from, shown to users |
| `notes` | caveats users should know |

`aphiam check-package <folder>` checks a package's output against its schema and warns
when these are missing.

## Versions

The number after the slash is the schema's version. Adding optional columns, files or
manifest keys keeps it. Renaming or removing a required column, or changing its type, unit
or meaning, makes a new version. APHIAM says which versions it reads.
