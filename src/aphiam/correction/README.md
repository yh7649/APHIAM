# How APHIAM bias-corrects InMAP PM2.5

The correct step (`aphiam run correct`) computes one correction term per InMAP grid cell. The
health step then applies those terms to every scenario's PM2.5 before it averages PM2.5 over
admin units. The health step uses bias-corrected PM2.5, not raw InMAP output (decision
aphiam-M4). Where the correction runs, its base run, its satellite years and its grid are
still open (aphiam-M5), and so are the cell rules below (aphiam-M6). So every one of those
choices is a key of the region config, and the step picks none of them itself.

The step runs after `inmap` and before `health`, and only when the region config has a
`correction:` block. Without one it is skipped, and the health step runs on raw InMAP PM2.5
and warns that its results are uncorrected.

The code is in this folder: `settings.py` reads the block, `fields.py` puts fields on the
run's grid, `terms.py` computes and applies the terms, `evaluation.py` compares raw and
corrected PM2.5 with monitors, and `step.py` runs them and writes the outputs.

## The method

For each cell, with B the base run's PM2.5 and T the target (satellite PM2.5, say):

```text
additive:  term = T - B         corrected = max(raw + term, 0)
ratio:     term = T / B         corrected = max(raw × term, 0)
```

The additive form is the [bias correction](../../../docs/glossary.md#bias-correction) of
Polonik et al. (2023). The paper took the 2015-2019 mean of WashU's surface PM2.5 minus an
InMAP baseline, on census tracts. aphiam-M4 uses the 2019-2023 mean minus a 2021 InMAP
baseline, per InMAP cell. Either way the term is added to every scenario. The ratio form is
there so the two can be compared. A ratio needs B above 0.

- **A cell without a target value** (`no_target`) or a base value (`no_base`) keeps its raw
  value and is flagged (`missing: none`), or takes the term of the nearest cell that has one
  (`missing: nearest`, by cell centroid, flagged `nearest`). A base cell has no value when
  the base run holds a null there, or when a base regridded from another grid covers less
  than 99.9% of the cell.
- **Values below zero** after the correction are set to zero and counted, in the step's
  manifest for the base run and in the health manifest for every scenario-year.
- **Only the domain is corrected**: the cells that touch the bounding box of the health
  baseline's admin units, plus `domain_margin_degrees`. A global grid and a 0.01 degree global
  satellite file stay tractable this way. Cells outside it keep their raw values, and the
  health step never reads them.
- **Only TotalPM25 is corrected.** The health step keeps InMAP's own value beside it as
  `TotalPM25_raw`. The components (primary PM2.5, sulfate, nitrate, ammonium, SOA) stay raw.
- **The same term in every year.** A cell's term is added unchanged to every scenario-year,
  out to the last one. That assumes transboundary and natural PM2.5 stay at the level of the
  satellite years. Differences between scenarios barely depend on it, while total deaths do
  (aphiam-M8 (correction-term-constant-to-2100), open). So the health step also gives the
  deaths from raw InMAP, and the report shows them beside the corrected ones.

These rules are open (aphiam-M6 (correction-cell-rules)), and so is the satellite average
below (aphiam-M7 (satellite-pixel-area-average)).

## The `correction:` block

```yaml
correction:
  status: provisional        # or decided. Recorded in every output and the methods text
  form: additive             # additive or ratio
  base:                      # what B is
    kind: run                # one of this run's InMAP simulations...
    scenario: ref
    year: 2021
    # kind: shapefile        # ...or an external InMAP output with TotalPM25
    # path_setting: APHIAM_CORRECTION_BASE   # its path, set in .env (or path:)
  target:                    # what T is
    kind: satellite          # satellite, regridded_csv or monitors
    product: WashU ACAG SatPM V6.GL.02.04 CNN PM2.5
    files_setting: APHIAM_SATELLITE_PM25_DIR   # the folder, set in .env (or files_dir:)
    file_pattern: "V6GL02.04.CNNPM25.GL.{year}01-{year}12.nc"
    variable: PM25           # the NetCDF variable
    years: [2019, 2020, 2021, 2022, 2023]      # averaged
    min_valid_share: 0.0     # share of a cell valid pixels must cover for it to get a value
  missing: none              # none or nearest
  domain_margin_degrees: 1.0 # degrees past the health baseline's bounding box
  grid_mismatch: refuse      # refuse (default) or area_weighted
  evaluation:
    metrics: [n, mean_bias, nmb, nme, rmse, r]
    held_out: external_target   # leave_one_out when the target is monitors
    alternative_years: [[2021]]   # other target years, evaluated but not applied
    # scenario: ref          # the simulation evaluated, needed when the base is external
    # year: 2021
```

`status`, `form`, `base`, `target` (with `years`, and `min_valid_share` for files),
`missing`, `domain_margin_degrees` and `evaluation` (with `metrics` and `held_out`) have no
defaults. A block that leaves one out stops the run and names the key. Only `grid_mismatch`
has a default, `refuse`, which can only stop a run.

The health step refuses terms that are not current. That means terms made with a different
block, or from a base run or target files whose SHA-256 has changed since. It finds those
files again through the block's settings, so pointing a `.env` setting at another folder, or
replacing a file under the same name, is caught. A base run of this run is recorded by its
path inside the run folder, so a run folder copied from the cluster still checks.

## Inputs

**The base run.** With `kind: run`, the step reads the run's own InMAP output
(`inmap/outputs/<scenario>/<year>/concentrations.shp`), which must be complete. The manifest
records its run state, its iteration count and the SHA-256 of each shapefile part. A base
run that did not converge is flagged, and the step warns that its terms are a diagnostic.
With `kind: shapefile`, it reads any InMAP output shapefile with a `TotalPM25` column (or
`column:`) and a CRS.

**Satellite files** (`kind: satellite`). One raster a year on a regular longitude-latitude
lattice, such as WashU's annual NetCDF files at 0.01 degrees. The step reads them with GDAL
through rasterio (`pip install "aphiam[correction]"`, which `make install` includes), and
only the window the domain covers. Fill values, NaN and infinite values are invalid pixels.
Each cell gets the mean of its valid pixels, each weighted by its area inside the cell
(on a sphere a longitude-latitude rectangle's area is proportional to
Δlongitude × (sin(north) − sin(south))). `target_valid_share` is the share of the cell's area
those valid pixels cover. A year in which that share is below `min_valid_share` gives the cell
no value. T is the mean over the years that give one. APHIAM never downloads the files and
never commits them. The user points `files_setting` at their folder in `.env`
([`docs/project/data_provenance.md`](../../../docs/project/data_provenance.md)).

**A regridded table** (`kind: regridded_csv`). Satellite PM2.5 already averaged onto InMAP
cells, in this CSV layout, one row per cell and year:

| Column | Meaning |
|---|---|
| `grid_id` | the cell's number in the table's own grid (not used to match cells) |
| `year` | the satellite year |
| `valid_satellite_cells` | how many valid pixels the cell held |
| `longitude`, `latitude` | the cell center |
| `xmin`, `xmax`, `ymin`, `ymax` | the cell bounds in degrees (used to match cells) |
| `grid_width`, `grid_height` | the cell size in degrees |
| `PM25` | mean satellite PM2.5 in the cell (µg/m³), or `column:` |

Cells are matched to the run grid by their bounds. A table with a row that overlaps a domain
cell without matching it is on another grid, and the step refuses it unless
`grid_mismatch: area_weighted`. A table on the run grid has no valid share per cell, so its
values are used as they are, and the step refuses a `min_valid_share` above 0 for it. The
manifest says whether `min_valid_share` applied.

**Monitors** (`kind: monitors`, one year in `years`). T is B plus the monitors' residuals
interpolated onto the cells as in the comparison step (aphiam-M3, inverse-distance weighting
of the 8 nearest stations within 250 km). The monitors are the air quality package's,
selected with the comparison's rules and exclusions (the region config's `compare:` keys).
Cells out of every monitor's reach get no value. The corrected base run is then the
comparison step's fused surface, which never feeds the health step (aphiam-M3). So the
correct step makes these terms and their leave-one-out evaluation as a diagnostic, and the
health step refuses them.

## Grids

The terms are stored with their cells' polygons and the run grid's fingerprint (its cell
count and a checksum of every cell's bounds). The health step refuses to apply them to an
output on any other grid. APHIAM's pinned Global InMAP data give 273,739 cells (v1.1.0), and
the v1.0.0 grid has 172,789, so a base run or table made on the v1.0.0 grid is on another
grid.
The step then stops, unless `grid_mismatch: area_weighted` asks it to move that field onto the
run's cells by exact polygon overlap in an equal-area projection (EPSG:6933). The manifest
records that it did. Where both grids cover the same area, the area-weighted total is kept.
`base_coverage` in `terms.gpkg` is the share of each cell a regridded base covers.

## Evaluation

For the base year, the step samples the raw and corrected fields in the cells holding the
monitors (the comparison step's selection) and writes the configured metrics for all
monitors and by station type. With M modeled and O observed: `n`, `mean_bias` (mean M − O),
`nmb` (Σ(M − O) / ΣO × 100), `nme` (Σ|M − O| / ΣO × 100), `rmse` and `r` (Pearson), as in the
glossary's evaluation statistics. `alternative_years` adds a corrected field for each other set
of target years, so 2021 alone can be set against the 2019-2023 mean without changing what the
health step uses. When the target is the monitors themselves, `held_out: leave_one_out` adds
`corrected_loo`, each monitor predicted from the others. The metrics and the held-out rule are
in the config so they are fixed before results are seen.

With the additive or ratio form, the corrected base run equals the target wherever the target
has a value. So the corrected field's statistics for the base year measure the target against
the monitors. For a satellite target that is not an out-of-sample test. `held_out:
external_target` means only that APHIAM does not build the target from these monitors. WashU's
satellite PM2.5 is calibrated to ground monitors, and they may include this region's. Whether
they do is an open point under aphiam-M7.

## Outputs (`correction/` in the run folder)

| File | Holds |
|---|---|
| `terms.gpkg` | one row per domain cell: polygon, `cell` (its position in the run grid), `base_pm25`, `target_pm25`, `target_valid_share`, `target_years_with_value`, `base_coverage`, `term`, `term_status` (`target`, `nearest`, `no_base`, `no_target` or `base_not_positive`) |
| `evaluation.csv` | one row per field (`raw`, `corrected`, each alternative, `corrected_loo`) and monitor group (`all`, `station_type:<type>`) with the configured metrics |
| `evaluation_monitors.csv` | each evaluated monitor's station type, place, observed value and each field's value |
| `manifest.json` | the block and its SHA-256, the base run's record with its files' SHA-256, every target file's path and SHA-256, the grids, the domain, the counts (cells corrected, from the nearest cell, without a base value, without a target value, with a base not above zero, base cells set to zero, outside the domain), the decisions it applies and the evaluation summary |

`run_record.json` keeps the same settings, the counts and the manifest's SHA-256. The health
manifest, the exposure figure and `methods.md` say which correction was used, or none.

## Running it on the first base run

Once the converged `ref` 2021 simulation is in the run folder, and the satellite files are in
a folder named by `APHIAM_SATELLITE_PM25_DIR` in `.env`:

```bash
aphiam run correct --region korea --run-dir <run folder>
aphiam run health --region korea --run-dir <run folder>
aphiam run report --region korea --run-dir <run folder>
```

`aphiam run all` does the same in order. Every later run of the same folder reuses the base
run's simulation, so scenario runs need no further steps.

## References

- Polonik, P., Ricke, K., Reese, S., and Burney, J. (2023). Air quality equity in US climate
  policy. *PNAS* 120(26): e2217124120. https://doi.org/10.1073/pnas.2217124120 (Materials and
  Methods, "Bias Correction")
- Shen, S., Li, C., van Donkelaar, A., Jacobs, N., Wang, C., and Martin, R. V. (2024).
  Enhancing global estimation of fine particulate matter concentrations by including
  geophysical a priori information in deep learning. *ACS ES&T Air*.
  https://doi.org/10.1021/acsestair.3c00054 (WashU ACAG SatPM V6.GL.02.04)
