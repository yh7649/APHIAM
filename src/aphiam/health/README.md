# How APHIAM calculates health impacts

The health step turns each scenario's InMAP PM2.5 into deaths attributable to it, by admin
unit, and compares every scenario with the reference. It follows Huang et al. (2025),
which uses BenMAP-CE's log-linear method (see [References](#references)). The code is in this
folder: `exposure.py`, `population.py`, `crf.py`, `impact.py`, and `assess.py`, which runs
them.

## Inputs

| Input | From | What APHIAM uses |
|---|---|---|
| PM2.5 per InMAP grid cell, and the people InMAP places in each cell (`TotalPop`) | the InMAP step | modeled PM2.5 (InMAP's TotalPM25: primary PM2.5 plus particulate sulfate, nitrate, ammonium and secondary organic aerosol) and its five components |
| Admin units with boundaries, population by unit × age band × year, baseline mortality rates by unit × age band × year | the region's health data package (`aphiam/health-baseline/1`) | which units, their boundaries, the population split, the baseline mortality rates |
| National population by year | the GCAM scenario | the population total |
| Concentration-response functions | `reference/crf_parameters.csv`, plus the region's own in its `crfs.csv` | the coefficient, its range, its age range (start and end age) |

The concentration is in-region PM2.5 in each scenario (from the region's own emissions), not
total ambient PM2.5. The deaths are those attributable to in-region PM2.5.

## 1. Population-weighted exposure: from grid cells to admin units

InMAP reports one concentration per grid cell. Global InMAP cells vary in size, from a few
kilometers in cities to hundreds of kilometers over the ocean, so an admin unit can hold many
cells, and a cell can cross several admin units. Each admin unit's concentration is the
average over the people living in it:

```text
intersection          = cell ∩ admin unit
people(intersection)  = TotalPop(cell) × area(intersection) / area(cell)
C(admin unit)         = Σ people(intersection) × C(cell) / Σ people(intersection),
                        summed over the intersections in the admin unit
```

- **Many cells in one admin unit**: the admin unit gets their average, each weighted by the
  people in its part of the admin unit. A dense city cell counts more than an empty mountain
  cell.
- **A cell crossing a boundary**: its people are split between the admin units by area,
  which assumes they are spread evenly inside the cell.
- **A cell larger than an admin unit**: the admin unit gets that cell's value.
- **An admin unit with no people in any of its intersections** (an uninhabited island): the
  area-weighted average instead. `weighting` in the output says which was used.

Areas are measured in an equal-area projection (EPSG:6933). The cell populations are used
only as weights here. The population counts below come from the health baseline and GCAM.
The grid itself is kept for maps (`inmap/outputs/`). It is not used for health, because
population and baseline mortality rates exist only by admin unit.

## 2. Population: GCAM's total, split by the health baseline

The national population of each model year comes from the GCAM scenario, so population
moves with the activity that produced the emissions. The health baseline only says how that
total splits across units and age bands:

```text
Pop(unit, age, year) = GCAM total(year) × baseline(unit, age, y*) / Σ baseline(·, ·, y*)
```

`y*` is the model year if the baseline has it, else the latest year before it (projections
that end in 2042 hold their 2042 split for 2045 and 2050), else the earliest year after it.

The option `--population baseline` uses the baseline's own counts instead. APHIAM warns when
it is chosen, because population then no longer matches the GCAM run's.

## 3. Baseline mortality

The baseline mortality rate of each admin unit and age band (deaths per person per year, for
the endpoint a CRF needs) comes from the health baseline. It is the rate of the model year
or, by the same rule as `y*`, of the nearest year before it. Most baselines hold the last
observed year's rates constant into the future.

## 4. Concentration-response functions and the health impact function

For each unit `c`, age band `a`, scenario `s` and year `t`:

```text
PAF(c, s, t)       = 1 − exp(−β × max(0, C(c, s, t) − C₀))        population attributable fraction
Deaths(c, a, s, t) = PAF(c, s, t) × y₀(c, a, t) × Pop(c, a, t)
```

`β` is the concentration-response coefficient (per µg/m³) and `C₀` its counterfactual
concentration (0 for Krewski, following Huang et al. 2025). Only age bands the CRF covers are
counted (30 and over for Krewski). The lower and upper estimates replace `β` with the ends of
its 95% interval. They show the CRF's uncertainty only, not that of the concentrations,
population or rates.

| CRF | Endpoint | Ages | Role |
|---|---|---|---|
| Krewski et al. 2009 (ACS), as in Huang et al. 2025 | all-cause | 30+ | primary, used in the report |
| Burnett et al. 2018 GEMM, NCD+LRI | NCD + lower respiratory infection | 25+ | sensitivity |
| The region's own (`crfs.csv`) | as listed | as listed | sensitivity CRFs |

A CRF whose endpoint the baseline has no rates for is reported as blocked in
`crf_status.csv`, never run on a different endpoint.

## 5. Comparing scenarios

A scenario's avoided deaths are the reference's attributable deaths minus the scenario's,
for the same year and area:

```text
Avoided(s, t) = Σ Deaths(c, a, ref, t) − Σ Deaths(c, a, s, t)
```

Positive means fewer deaths than the reference. When the scenario is a mitigation scenario,
a positive value is a health co-benefit and a negative value a co-harm (IPCC: adverse
side-effect). Because `PAF` is not linear in `C`, this is the difference of two totals, not
the CRF applied to the difference in concentration. The range is the same difference taken
at the lower and the upper `β`. In `avoided_deaths.csv`, `_ci_low` and `_ci_high` mean "at
the low β" and "at the high β", so where avoided deaths are negative (a co-harm) `_ci_low` is
above the central value. They are not ordered bounds.

## 6. Levels

Everything is reported at the baseline's own admin level (`district` for Korea), at each
parent level the baseline declares (`province`), and for the whole region. Deaths are summed.
Concentrations are averaged over the population of the model year.

## Outputs (`health/` in the run folder)

| File | Rows |
|---|---|
| `exposure.csv` | level, area, scenario, year: population-weighted PM2.5 and components, population |
| `deaths.csv` | level, area, CRF, scenario, year: attributable deaths, lower, upper |
| `avoided_deaths.csv` | level, area, CRF, year, reference, scenario: avoided deaths, lower, upper |
| `crf_status.csv` | each CRF: complete, or blocked and why |
| `manifest.json` | the options, the baseline and GCAM years used for every scenario-year, whether InMAP converged |

## Not yet included

Sensitivity analysis, Monte Carlo uncertainty, scenario comparison beyond the reference, and
the decomposition of changes into population growth, aging, baseline mortality and
exposure (`analysis/decomposition.py` holds that method) are in development.

## References

- Huang, X., Peng, W., Zhao, A., Ou, Y., Kennedy, S., Iyer, G., McJeon, H., Cui, R., and
  Hultman, N. (2025). Substantial air quality and health co-benefits from combined federal
  and subnational climate actions in the United States. *One Earth*.
  https://doi.org/10.1016/j.oneear.2025.101232
- Krewski et al. (2009). *Extended follow-up and spatial analysis of the American Cancer
  Society study linking particulate air pollution and mortality*. Health Effects Institute
  Research Report 140.
- Burnett et al. (2018). Global estimates of mortality associated with long-term exposure to
  outdoor fine particulate matter. *PNAS*. https://doi.org/10.1073/pnas.1803222115
- US EPA (2025). BenMAP-CE User's Manual, August 2025 (BenMAP-CE 1.5.8).
  https://www.epa.gov/system/files/documents/2025-08/benmap_usermanual_2025_08_11_1.pdf;
  Sacks et al. (2018), https://doi.org/10.1016/j.envsoft.2018.02.009
- Global InMAP model data v1.1.0. https://doi.org/10.5281/zenodo.6189451

The evidence behind every CRF parameter, with sources, is in `reference/crf_evidence.csv`.
