# Glossary

First drafted 2026-11-16. Its terms and the renames that follow from them were adopted on 2026-12-02. APHIAM, nzk-emissions, nzk-airquality, nzk-health and the project's paper share it.

## Purpose and rules

This glossary fixes one name and one meaning for each concept in the chain from GCAM scenarios to emissions, PM2.5 concentrations and health impacts. Each name is borrowed from the literature that defines the concept, and each entry cites that source, so that our documents speak the language of the field.

**The rule.** Use these terms in documents, code comments, docstrings, user-interface text and the paper. When you introduce a term in a document, cite the source given here at first use. Where an entry says "Instead of", stop using the old words in new text. Identifiers, column names and file names follow the glossary when they are next changed. Published names (schema columns, manifest keys, paper-facing file names) change only with a new schema or release version.

**Entry format.** **term** (abbreviation): definition in the field's wording. *Source:* short citation with link, full reference at the end. *Instead of:* our old words. *Note:* competing usages. Each entry starts with an anchor named after its first headword, lowercase and hyphenated, so it can be linked as `glossary.md#emission-factor`. A source marked UNVERIFIED has not been opened or checked, so do not cite it until someone has. The References say how much of each source was read. Rest a claim only on what was read.

**Proposing a term.** Open a pull request to this file in APHIAM. Give the term, a definition, at least one source you have checked yourself (a DOI that resolves on Crossref, or an official page you opened, with a locator and a short quote), the old words it replaces, and any clash with an existing entry. A term that only names our own construct is allowed when no field term fits. Label it "house term" and say why. Add the reference to the shared BibTeX file in the same pull request. Add an adopted term in the same pull request that first uses it. When that pull request is in another repository, open this file's pull request alongside it rather than waiting for one to merge first.

## Core terms at a glance

The terms that matter most for the paper and for day-to-day writing. Each links to its full entry, which gives the quote, the locator and the competing usages.

| Use | Instead of | Source |
|---|---|---|
| [reference scenario](#reference-scenario) | baseline scenario, BAU, base scenario | IPCC 2022a |
| [mitigation scenario (APHIAM role: policy scenario)](#mitigation-scenario) | comparison scenario, counterfactual | IPCC 2022a |
| [net-zero scenario](#net-zero-scenario) | NZ scenario, carbon-neutral scenario | IPCC 2022a |
| [mitigation pathway](#mitigation-pathway) | pathway curves | IPCC 2022a |
| [emission trajectory](#emission-trajectory) | pathway curve, curve | IPCC 2022a |
| [timing of emission reductions](#timing-of-emission-reductions) | curvature, path-dependent | Riahi et al. 2015; IPCC 2022b |
| [accelerated-reduction pathway](#accelerated-reduction-pathway) | early-reduction pathway, front-loaded | Shindell et al. 2018 |
| [linear-reduction pathway](#linear-reduction-pathway) | linear pathway | house term |
| [co-benefits](#co-benefits) | side benefits | IPCC 2022a |
| [co-harms](#co-harms) | negative co-benefits, disbenefits | IPCC 2022a; Huang et al. 2023 |
| [sensitivity analysis, sensitivity case](#sensitivity-analysis) | sensitivity bundle, variant | Wilson et al. 2021 |
| [emission factor sensitivity](#emission-factor-sensitivity-of-the-2050-net-zero-comparison) | policy experiment | Vandyck et al. 2018 |
| [emission inventory](#emission-inventory) | factor inventory, EF inventory (for factors) | IPCC 2006 |
| [activity data](#activity-data) | physical denominator, energy structure | IPCC 2006 |
| [emission factor](#emission-factor) | coefficient, intensity, emission rate | IPCC 2006 |
| [implied emission factor](#implied-emission-factor) | calibrated factor, group factor, bottom-up factor | IPCC 2006; McDuffie et al. 2020 |
| [emission factor table](#emission-factor-table) | emission-factor inventory | IPCC EFDB |
| [emission factor group](#emission-factor-group) | area, family | McDuffie et al. 2020 |
| [calibration (to an inventory)](#calibration-to-an-inventory) | regionally calibrated, harmonized, scaled to the inventory | GCAM v9.1 docs; Gidden et al. 2018 |
| [base year, calibration years](#base-year) | reference year | UNC-IE 2026; GCAM v9.1 docs |
| [calibration-year emissions (`input-emissions`)](#non-co2-emission-object) | base-year emissions (for every calibration year), tag | GCAM v9.1 docs |
| [out-of-sample evaluation, in-sample](#out-of-sample-evaluation) | back-test, backcast, validation | Wilson et al. 2021 |
| [constant (base-year) emission factors](#constant-base-year-emission-factors) | frozen, held | EEA 2023 |
| [emission factor trajectory](#emission-factor-trajectory) | cleanup scenario, lever preset | GCAM v9.1 docs; Rao et al. 2017 |
| [emission factor multiplier](#emission-factor-multiplier) | lever, EF multiplier path | house term; UNC-IE 2026 |
| [air pollution control scenario](#air-pollution-control-scenario) | BAU pollution control, zero control | Vandyck et al. 2018; Rao et al. 2017 |
| [KEPCO emission factors](#kepco-emission-factors) | KEPCO plant factors, pure factors | IPCC 2019 |
| [uncalibrated emission factor](#uncalibrated-emission-factor) | pure factor | house term |
| [continuous emissions monitoring system (CEMS)](#continuous-emissions-monitoring-system) | stack monitoring, raw mass emissions | IPCC 2006; US EPA 2022 |
| [emissions processing](#emissions-processing) | none | UNC-IE 2026 |
| [spatial allocation](#spatial-allocation) | downscaling, placement, spatial leg | UNC-IE 2026; US EPA 2025a |
| [spatial surrogate](#spatial-surrogate) | proxy (for a spatial dataset) | UNC-IE 2026 |
| [InMAP-ready emissions](#inmap-ready-emissions) | model-ready, InMAP inputs | UNC-IE 2026; InMAP v1.9.6 |
| [reduced-complexity air quality model (RCM)](#reduced-complexity-air-quality-model) | reduced-form model | Gilmore et al. 2019; Thakrar et al. 2022 |
| [primary and secondary PM2.5](#primary-and-secondary-pm2-5) | total PM2.5 (for part of the emissions) | Tessum et al. 2017 |
| [in-region PM2.5](#in-region-pm2-5) | in-region contribution, the region's own PM2.5 | Clappier et al. 2017; Tessum et al. 2017 |
| [model evaluation](#model-evaluation) | validation, validated model | Dennis et al. 2010; US EPA 2009 |
| [model-measurement comparison](#model-measurement-comparison) | validation against monitors, evaluation (in-region-only run) | Thakrar et al. 2022 |
| [residual (O - M), mean bias (M - O)](#residual) | monitor bias | Tessum et al. 2017; Huang et al. 2021 |
| [observation-model data fusion](#observation-model-data-fusion) | bias correction, corrected PM2.5 (for the monitor residual surface) | Friberg et al. 2016 |
| [bias correction, bias-corrected PM2.5](#bias-correction) | satellite offset, corrected PM2.5 (unqualified) | Polonik et al. 2023 |
| [monitoring station, monitor](#monitoring-station) | site, monitor-year | 40 CFR 58.1 |
| [health impact assessment (HIA)](#health-impact-assessment) | health step (in prose about the method) | Sacks et al. 2018 |
| [concentration-response function (CRF)](#concentration-response-function) | dose-response function, C-R function | US EPA 2025b |
| [primary CRF, sensitivity CRF](#primary-crf) | main CRF, optional extras | Zhao et al. 2025 |
| [counterfactual concentration (C0)](#counterfactual-concentration) | threshold, TMREL | Burnett et al. 2014, 2018 |
| [population-weighted mean concentration](#exposure) | gridded exposure | US EPA 2025b |
| [baseline mortality rate (y0)](#baseline-mortality-rate) | death rate, mortality (bare) | Shindell et al. 2018; US EPA 2025b |
| [health baseline](#health-baseline) | baseline (bare), bundle | US EPA 2025b |
| [PM2.5-attributable deaths](#pm2-5-attributable-deaths) | PM2.5-related deaths, excess deaths | Murray et al. 2020 |
| [avoided deaths](#avoided-deaths) | lives saved, deaths avoided, marginal attributable deaths | West et al. 2013 |

## Writing conventions

**Spelling.** US English: modeling, modeled, labeled, gray, aging, neighbor, behavior, color, center, meter, kilometer, license, catalog, summarize, analyze, harmonize. Keep other spellings only in quotations, titles, proper names (Wittgenstein Centre) and stored values a parser reads, until that table's schema is versioned. *Source:* [Thakrar et al. 2022][Thakrar2022Global] (title: "modeling"); [Huang et al. 2025][Huang2025Substantial] (abstract: "modeling framework").

**Open compounds and hyphens.** The field writes established compounds open, even before a noun: air quality model, air quality and health co-benefits, air pollutant emissions, emission factor, emissions processing, energy system model, health impact assessment. Other compound modifiers take a hyphen before a noun and none after it: reduced-complexity model, population-weighted mean, PM2.5-attributable deaths, base-year activity, net-zero target (but "reach net zero"). *Source:* [Gilmore et al. 2019][Gilmore2019Intercomparison]; [Thakrar et al. 2022][Thakrar2022Global]; [Pfenninger et al. 2014][Pfenninger2014Energy] (all titles); [UNC-IE 2026][UNCIE2026SMOKE] §1.1. *Instead of:* air-quality model, emission-factor table, health-impact assessment, energy-system model.

**Paired terms.** Concentration-response, exposure-response and source-receptor take an en dash in typeset text (`--` in LaTeX) and an ASCII hyphen in Markdown, code, CSV and UI text. Abbreviate the function as CRF, not C-R. *Source:* [West et al. 2013][West2013CoBenefits]; [US EPA 2025b][USEPA2025BenMAP].

**Emission or emissions.** Use "emission" before a countable noun (emission factor, emission inventory, emission source, emission scenario, emission trajectory, emission reduction) and "emissions" as a head noun (air pollutant emissions) and in the fixed phrases emissions processing and emissions modeling. Proper names keep their form (CEDS, NEI, the emissions bundle, the emissions step). *Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.5; [UNC-IE 2026][UNCIE2026SMOKE], Glossary. *Instead of:* emissions factor, emissions inventory, emission bundle.

**PM2.5 and units.** Write "fine particulate matter (PM2.5)" at first use, then PM2.5 in Markdown and UI, `\PM` in LaTeX, `pm25` in snake_case identifiers. Use `PM25` and `PM2_5` only where a format we do not own requires them (InMAP fields and outputs, AirKorea codes, the observation schema). Concentrations: µg/m³ in prose and UI, `ug/m3` only as a stored value, the suffix `_ugm3` in identifiers. Masses: kg, t (tonne), kt, Mt, and never "tons". Every quantity column names its unit as a suffix (`_kg`, `_kt`, `_pct`, `_kg_per_mwh`). *Instead of:* PM 2.5, PM-2.5, "PM" for PM10 and PM2.5 together, ug/m3 in running text, tonnes in column names.

**Signs of differences.** Differences between scenarios are reference minus scenario, so a positive value is a benefit, and the name carries the sign. "Avoided" (deaths), "reduction" and "cut" (emissions) are reference minus scenario. A "change relative to the reference" is scenario minus reference and must be labeled as such. A residual is observed minus modeled (O - M), and a bias statistic is modeled minus observed (M - O). Every column documentation states its sign. *Source:* [US EPA 2025b][USEPA2025BenMAP], p. 5-2 (Delta "(Baseline minus Control)"); [Huang et al. 2021][Huang2021Recommendations], Table 1 (bias M - O). *Instead of:* "marginal" for a scenario difference, and a minus sign on a "cut".

**Words never used bare.** These words have more than one meaning across the field or our repositories. Always qualify them:

| Word | Write | Never alone for |
|---|---|---|
| allocation | spatial allocation, allocation as specified | assigning inventory rows to emission factor groups (say assignment) |
| baseline | health baseline, baseline mortality rate | a scenario (say reference scenario) |
| base year | target base year (2018), calibration years, factor base year (2021) | more than one of these in the same text, or GCAM `input-emissions` (say calibration-year emissions) |
| calibration | name the object and the target: "emission factors calibrated to CAPSS 2021" | comparison with monitors, data fusion |
| contribution | source contribution (from source apportionment) | PM2.5 from a run with only the region's emissions (say in-region PM2.5), or a sector's share of emissions (say share) |
| district | "250 si-gun-gu (CAPSS units)" or "229 districts (KOSIS units)" where counts or joins matter | either partition without saying which |
| dust | TSP (stack particulate), fugitive dust (CAPSS category), Asian dust (황사) | stack particulate |
| evaluation | model evaluation, or model performance evaluation (a run with every source, judged against benchmarks) | a run with only the region's emissions (say model-measurement comparison) |
| inventory | emission inventory (CAPSS, CEDS) | a factor table (say emission factor table), or an activity list (say non-power activity list) |
| layer | vertical model layer only | point/grid geometry (say allocation geometry), power/industry class |
| monitor | the instrument for one pollutant at a station, and that pollutant's series there (monitor annual mean) | a station, its code or its whole year of data (say station or station-year) |
| placeholder | nothing: name what it is | a driver (say nominal index driver), a gap-filling factor (say proxy emission factor), or a panel row before a unit's first activity (say pre-activity row) |
| primary | primary PM2.5, primary CRF, primary screening rule | any of the others |
| proxy | proxy activity indicator, proxy emission factor | a spatial dataset (say spatial surrogate), or a crosswalk match quality (say weighted or aggregate match) |
| reference | reference scenario, reference table | a packaged input table (say reference table), or a calibration year (say calibration year) |
| region | study region, GCAM region | a province |
| screen | screening rule (KEPCO) | a threshold (say level-share threshold), a comparison with published values (say plausibility check), or unreviewed output (say preliminary) |
| sensitivity | sensitivity CRF, emission factor sensitivity, historical-trend sensitivity run, sensitivity annual mean | an unnamed variation |
| tag | git tag, release tag, paper-figures tag, and GCAM-KAIST "tag" only in documents for GCAM developers | the other sense in the same paragraph |
| tier | IPCC or EEA methodological tier | a source ranking or a code grouping |
| unit | admin unit, generating unit, reporting unit | bare "unit" means a unit of measurement |

**Citing.** In Markdown cite as (Tessum et al. 2017): "et al." for three or more authors, "and" for two, with a locator (p., §, Table) when quoting. List each source once under References with a full https://doi.org/ link. A report without a DOI gets its official URL and an access date. Structured `doi` fields hold the bare DOI (10.xxxx/...). LaTeX cites by key from the shared BibTeX file kept beside this glossary, and the keys below are those keys. *Source:* [Crossref 2017][Crossref2017Display]. *Instead of:* doi:10.... in prose, and a two-author form for a paper with more authors ("Huang & Peng 2025" for Huang et al. 2025).

**Korean terms.** Give the English term first and the Hangul once in parentheses at first use: district (시군구), province (시도), monitoring station (측정소). Name our own concepts in English, in identifiers too. Use a romanized name only where an identifier mirrors a Korean source's field name, in Revised Romanization with Roman letters only. *Source:* [NIKL 2000][NIKL2000Romanization]. *Instead of:* Hangul alone in English prose, new romanized abbreviations (`sgg_code`), and `sido` and `sigungu` for our own columns (say `province` and `district`).

## 1. Scenarios and pathways

### Scenarios

<a id="scenario"></a>**scenario**: "A plausible description of how the future may develop based on a coherent and internally consistent set of assumptions about key driving forces ... Note that scenarios are neither predictions nor forecasts." In APHIAM one scenario is one GCAM scenario, named by its label (`ref`, `nz`). One GCAM database can hold several scenarios.\
*Source:* [IPCC 2022a][IPCC2022Glossary], pp. 1812-1813; [GCAM v9.1 docs: User Guide][GCAMv91UserGuide] §3.1.1.\
*Instead of:* case, run (for a scenario), forecast, prediction.

<a id="projection"></a>**projection**: "A potential future evolution of a quantity or set of quantities, often computed with the aid of a model. Unlike predictions, projections are conditional on assumptions concerning, for example, future socio-economic and technological developments that may or may not be realised."\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1811.\
*Instead of:* forecast, prediction.

<a id="reference-scenario"></a>**reference scenario**: "Scenario used as starting or reference point for a comparison between two or more scenarios." It may assume no climate policy or current policies, and may itself be a mitigation scenario when the question is, for example, the effect of delay (IPCC Notes 1-2). In APHIAM it is a role: the scenario every other scenario is compared with (`run.reference_scenario`).\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1813; [West et al. 2013][West2013CoBenefits]; [Vandyck et al. 2018][Vandyck2018Air]; [Peng and Ou 2022][Peng2022Integrating].\
*Instead of:* baseline scenario, baseline (for a scenario), business as usual (BAU), base scenario, counterfactual scenario, comparison scenario.\
*Note:* Huang et al. 2025 and BenMAP-CE say "baseline scenario" for the same role. Quote their term once where their method is followed, and keep "baseline" for health data here.

<a id="policy-content-of-the-reference-scenario"></a>**policy content of the reference scenario**: A reference scenario must say whether it continues climate policies already in place ("current policies", [Vandyck et al. 2018][Vandyck2018Air], or "a Reference case that assumes implementation of current policies", [Peng and Ou 2022][Peng2022Integrating]) or assumes no climate policy (IPCC Note 1, or "without climate actions", [Huang et al. 2025][Huang2025Substantial]). Until the content is documented, say only "the reference scenario".\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1813 Note 1; [IPCC 2022b][IPCC2022SPM], Fig. SPM.4.\
*Instead of:* no policy, no-policy scenario (unless documented).

<a id="mitigation-scenario"></a>**mitigation scenario** (APHIAM role name: policy scenario): "A plausible description of the future that describes how the (studied) system responds to the implementation of mitigation policies and measures." APHIAM calls any scenario compared with the reference a policy scenario (`policy_scenario`, "reference minus policy"), because it may compare scenarios that are not mitigation cases. In prose about climate cases, say mitigation scenario.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1813.\
*Instead of:* comparison scenario, control scenario (outside BenMAP-CE), counterfactual.

<a id="net-zero-scenario"></a>**net-zero scenario**: A mitigation scenario constrained to reach net-zero emissions by a target year. State the gases covered (CO2 or all GHGs), the regions constrained and the target year at first use, since GCAM lets a constraint cover "CO2 or GHG".\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1809; [IPCC 2022b][IPCC2022SPM] C.2; [GCAM v9.1 docs: Emissions][GCAMv91Emissions], Policy options.\
*Instead of:* NZ scenario, carbon-neutral scenario, `nz` outside code font.

<a id="net-zero-ghg-emissions"></a>**net-zero GHG emissions, GHG neutrality, carbon neutrality**: Net-zero GHG emissions: a "Condition in which metric-weighted anthropogenic greenhouse gas (GHG) emissions are balanced by metric-weighted anthropogenic GHG removals over a specified period". GHG neutrality is the same balance for a subject such as a country. In IPCC usage, carbon neutrality covers CO2 only. Korea's legal "carbon neutrality" covers all GHGs (see Korea-specific terms), so it corresponds to IPCC GHG neutrality.\
*Source:* [IPCC 2022a][IPCC2022Glossary], pp. 1797, 1804, 1809.\
*Instead of:* net zero (without CO2 or GHG at first use), and carbon neutrality in the IPCC CO2-only sense for Korea's target.

<a id="shared-socioeconomic-pathways"></a>**Shared Socioeconomic Pathways** (SSPs): Socio-economic scenario families SSP1-SSP5, developed "to complement the Representative Concentration Pathways". A label such as SSP1-1.9 denotes an emission scenario from an SSP implemented in an IAM. GCAM also uses "SSP" for its pollutant emission factor pathways. Say "SSP emission factor pathway" for those.\
*Source:* [IPCC 2022a][IPCC2022Glossary], pp. 1810-1811; [Riahi et al. 2017][Riahi2017Shared] (US spelling of the name); [GCAM v9.1 docs: Emissions][GCAMv91Emissions].\
*Instead of:* Shared Socio-economic Pathways (except quoting IPCC), and "SSP" alone for an emission factor file.

<a id="scenario-year"></a>**scenario-year, model year**: A scenario-year is one (scenario, model year) pair: the unit for which APHIAM runs one InMAP simulation and an emissions package writes one job ("scenario-year combination", [West et al. 2013][West2013CoBenefits]). A model year is a GCAM model period. After the calibration years GCAM runs in five-year time steps. Calibration years are the model years GCAM fits to history, and later model years are future model years.\
*Source:* [West et al. 2013][West2013CoBenefits], Methods; [GCAM v9.1 docs: Overview][GCAMv91Overview]; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [gcamdata constants][GCAMDataConstants].\
*Instead of:* scenario year (for the year alone), projection year(s) and future years. Also model year for a vehicle's build year (say vehicle model year).

### Pathways and timing

<a id="mitigation-pathway"></a>**mitigation pathway** (pathway): Pathways are "The temporal evolution of natural and/or human systems towards a future state", and a mitigation pathway is "A temporal evolution of a set of mitigation scenario features, such as greenhouse gas emissions and socio-economic development". Each of our pathways is one GCAM scenario. Reserve bare "pathway" for this sense.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1810; [Vandyck et al. 2018][Vandyck2018Air]; [Markandya et al. 2018][Markandya2018Health].\
*Instead of:* pathway curves and decarbonization pathway (for the reference). Also "pathway" for emission factors (say emission factor trajectory) or for retirements (say retirement order).\
*Note:* decarbonization is narrower (CO2 from energy, IPCC p. 1799).

<a id="emission-trajectory"></a>**emission trajectory**: "A projected development in time of the emission of a greenhouse gas (GHG) or group of GHGs, aerosols, and GHG precursors". We use it for the year-by-year emissions of any pollutant in a scenario. A time series of emission factors is an emission factor trajectory, not an emission trajectory.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1800; [Shindell et al. 2018][Shindell2018Quantified]; [Rao et al. 2017][Rao2017Future] §2.3.\
*Instead of:* pathway curve, curve (for a time series of emissions).

<a id="long-term-target"></a>**long-term target**: The level every pathway must reach by a target year (here net zero in 2050). Pathways that share it differ in the timing of their emission reductions, and so in cumulative emissions on the way.\
*Source:* [Riahi et al. 2015][Riahi2015Locked], Introduction.\
*Instead of:* endpoint(s), end state, end point.

<a id="timing-of-emission-reductions"></a>**timing of emission reductions** (timing of mitigation): How much of a pathway's emission reduction happens in the near term rather than later, for pathways that reach the same long-term target. Riahi et al. study "the implications of alternative near-term policies for the timing of mitigation and greenhouse gas emission pathways", and IPCC contrasts "Strengthened and coordinated near-term actions" with "relatively delayed or uncoordinated action". The speed is the rate of emission reduction (IPCC SPM B.6.3).\
*Source:* [Riahi et al. 2015][Riahi2015Locked] §1; [IPCC 2022b][IPCC2022SPM] E.1.3, B.6.3; [Shindell et al. 2018][Shindell2018Quantified].\
*Instead of:* curvature, nonlinear curvature, pathway curvature, path-dependent (IPCC's path dependence means lock-in), "mitigation is not always linear".

<a id="accelerated-reduction-pathway"></a>**accelerated-reduction pathway**: A mitigation pathway that makes more of its reductions in the near term than a linear-reduction pathway to the same target. The word follows Shindell et al.'s "accelerated carbon dioxide emissions reductions" and IPCC's "rapid acceleration of mitigation efforts". The comparison with a linear pathway is our design.\
*Source:* [Shindell et al. 2018][Shindell2018Quantified] (title); [IPCC 2022b][IPCC2022SPM] B.6.\
*Instead of:* early-reduction pathway, front-loaded, immediate action (an IPCC-defined global category).

<a id="linear-reduction-pathway"></a>**linear-reduction pathway**: A mitigation pathway whose constrained emissions fall in a straight line to net zero in 2050. State the constrained quantity (CO2 or net GHG) and the starting year.\
*Source:* house term. Korea's 2035 NDC reportedly frames its lower bound this way (UNVERIFIED).\
*Instead of:* linear pathway, linear (without quantity and start year).

<a id="delayed-action"></a>**delayed action** (delayed-reduction pathway): A pathway that postpones stringent mitigation, so more of the reduction comes late: "modelled pathways with relatively delayed or uncoordinated action", or "if the world delayed stringent policies up to 2030".\
*Source:* [IPCC 2022b][IPCC2022SPM] E.1.3; [Riahi et al. 2015][Riahi2015Locked]; [Luderer et al. 2013][Luderer2013Economic].\
*Instead of:* back-loaded.

<a id="coordinated-vs-one-country-mitigation"></a>**coordinated vs one-country mitigation, leakage**: Whether a scenario constrains only the study region's emissions or also other regions'. IPCC contrasts coordinated with "uncoordinated action", and Vandyck et al. note that "the transboundary effects of air pollution can be substantial". Leakage: "The effects of policies that result in a displacement of the environmental impact".\
*Source:* [IPCC 2022b][IPCC2022SPM] E.1.3; [IPCC 2022a][IPCC2022Glossary], p. 1807; [Vandyck et al. 2018][Vandyck2018Air].\
*Instead of:* mismatch (for a design), unilateral (no verified source yet).

<a id="overshoot"></a>**overshoot**: Only IPCC's sense: "Pathways that first exceed a specified concentration, forcing, or global warming level, and then return to or below that level again before the end of a specified period of time". Not for one emission pathway exceeding another.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1810; [GCAM v9.1 docs: Emissions][GCAMv91Emissions].

<a id="nationally-determined-contribution"></a>**nationally determined contribution** (NDC): A country's mitigation pledge under the Paris Agreement. Vandyck et al. model it as a scenario that "implements the GHG emission reductions and related policies in the Paris pledges". Cite the specific NDC document read, not "the law".\
*Source:* [Vandyck et al. 2018][Vandyck2018Air]; [IPCC 2022b][IPCC2022SPM] footnote 23.\
*Instead of:* policy framework (unnamed).

<a id="committed-emissions"></a>**committed emissions, lock-in, early retirement, retirement order**: Committed emissions are the future emissions of existing infrastructure "if operated as historically" over "assumed operating lifetimes". Avoiding them needs "premature infrastructure retirements" or an "operational lifetime limit". Lock-in: "A situation in which the future development of a system ... is determined or constrained ('locked in') by historic developments". A retirement order ranks facilities (for power, generating units) for early retirement, and retirements chosen by emission rate are "strategic retirements".\
*Source:* [Tong et al. 2019][Tong2019Committed]; [Cui et al. 2019][Cui2019Quantifying]; [Tong et al. 2021][Tong2021Health]; [IPCC 2022a][IPCC2022Glossary], p. 1807; [GCAM v9.1 docs: Energy Technologies][GCAMv91Technologies] (lifetime, exogenous shutdown decider).\
*Instead of:* facility retirement ordering, retirement pathway (Cui's phrase, quote only), stranded (unless the financial sense).

### Outcomes and comparisons

<a id="co-benefits"></a>**co-benefits**: "A positive effect that a policy or measure aimed at one objective has on another objective, thereby increasing the total benefit to society or the environment." Air quality and health co-benefits of a mitigation scenario are counted here as avoided PM2.5-attributable deaths.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1798; [West et al. 2013][West2013CoBenefits]; [Huang et al. 2025][Huang2025Substantial].\
*Instead of:* side benefits, ancillary benefits (IPCC's older synonym, mention once).

<a id="co-harms"></a>**co-harms** (IPCC: adverse side-effects): The negative counterpart: "A negative effect that a policy or measure aimed at one objective has on another objective". Here: negative avoided deaths, or higher emissions of a pollutant, under a mitigation scenario.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1794; [Huang et al. 2023][Huang2023Effects]; [Peng and Ou 2022][Peng2022Integrating].\
*Instead of:* negative co-benefits, disbenefits.

<a id="trade-off"></a>**trade-off**: "A competition between different objectives within a decision situation, where pursuing one objective will diminish achievement of other objective(s)", including near-term against long-term objectives. A difference in when or where benefits occur is their timing or distribution, unless some places or periods are made worse off.\
*Source:* [IPCC 2022a][IPCC2022Glossary], p. 1816; [Riahi et al. 2015][Riahi2015Locked].\
*Instead of:* temporal or regional trade-offs (for differences in timing or distribution alone).

<a id="avoided-reduction-change"></a>**avoided, reduction, change**: Signs as in "Signs of differences" above. A concentration difference `delta_*` is reference minus policy, the same order as BenMAP-CE's Delta. BenMAP-CE applies the CRF to the delta, while APHIAM differences two attributable-death totals.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 5-2; [West et al. 2013][West2013CoBenefits].\
*Instead of:* marginal (for a scenario difference), delta for anything else.

<a id="marginal"></a>**marginal**: Per unit emitted, for small perturbations: "marginal damages [i.e., economic damages t⁻¹ emitted]", and "marginal damage estimates, i.e. those that result from small perturbations of emissions". Never the whole difference between two scenarios.\
*Source:* [Goodkind et al. 2019][Goodkind2019Fine]; [Gilmore et al. 2019][Gilmore2019Intercomparison] §3.\
*Instead of:* marginal attributable deaths.

<a id="air-pollution-control-scenario"></a>**air pollution control scenario** (pollution control assumption): The scenario dimension that sets how air pollutant emission factors evolve independently of climate policy: Vandyck et al.'s "air pollution control scenario" (Fixed Legislation "considers no additional implementation of air pollution abatement technologies from 2010 onwards"), or Rao et al.'s strong, medium and weak pollution control storylines between current legislation (CLE) and maximum technically feasible reduction (MTFR). Core GCAM uses GDP-driven emission controls, and constant 2021 emission factors are closest to fixed legislation. "Air-pollution-control efforts are key determinants of the baseline pollution and health levels" (Huang et al. 2025).\
*Source:* [Vandyck et al. 2018][Vandyck2018Air]; [Rao et al. 2017][Rao2017Future] §2; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [Huang et al. 2025][Huang2025Substantial]; [Peng et al. 2021][Peng2021Incorporating].\
*Instead of:* BAU pollution control, CLE (for constant or GDP-driven factors), zero control (outside quotation).

<a id="sensitivity-analysis"></a>**sensitivity analysis, sensitivity case**: A sensitivity analysis varies one assumption to show how much a result depends on it. Each alternative result is a sensitivity case, named by what varies (sensitivity CRF, historical-trend sensitivity run, emission factor sensitivity, all-stations case, sensitivity annual mean). It is one of the evaluation methods Wilson et al. list for integrated assessment models.\
*Source:* [Wilson et al. 2021][Wilson2021Evaluating] §4.6.\
*Instead of:* sensitivity bundle, variant (for a scenario or case), "sensitivity" without saying what varies.

<a id="emission-factor-sensitivity-of-the-2050-net-zero-comparison"></a>**emission factor sensitivity (of the 2050 net-zero comparison)**: Each scenario keeps its own GCAM activity while alternative emission factors replace those of one sector at a time (power, steel or road transport), for NOx, SOx, VOCs and CO, to test how sensitive the 2050 reference-minus-net-zero emission reduction is to the factors. The closest verified analogue is Vandyck et al.'s "sensitivity of co-reductions with respect to the implemented air pollution control technologies". Each alternative is an emission factor set (house term, section 7).\
*Source:* [Vandyck et al. 2018][Vandyck2018Air], Results and Methods; [Wilson et al. 2021][Wilson2021Evaluating]; [Crippa et al. 2023][Crippa2023HTAP] §2 ("gap-filling").\
*Instead of:* policy experiment, policy-sensitivity experiment, policy answer, variant (for a factor set), leg (for a sector).

## 2. Emission inventories and emission factors

### Core quantities

<a id="emission-inventory"></a>**emission inventory**: A list of emissions by source, place and year compiled from activity data and emission factors or measurements (for Korea, CAPSS). A collection of emission factors is not an inventory. Call it an emission factor table (below).\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 1; [Lee et al. 2011][Lee2011Korean].\
*Instead of:* emission-factor inventory, factor inventory, EF inventory (for a factor table).

<a id="activity-data"></a>**activity data** (AD), **driver** (GCAM): "Data on the magnitude of a human activity resulting in emissions or removals taking place during a given period of time", so emissions = AD × EF. In GCAM the activity an emission is tied to is its driver: a named fuel input (input-driver) or the technology's output (output-driver). CEDS writes "the activity or driver".\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.2, Vol. 1 §1.2; [Hoesly et al. 2018][Hoesly2018Historical], Eq. 1; [GCAM v9.1 docs: Emissions][GCAMv91Emissions].\
*Instead of:* physical denominator, denominator flow, energy structure, energy metrics.\
*Note:* "driver" means only GCAM's emissions driver. Do not call APHIAM a driver.

<a id="emission-factor"></a>**emission factor** (EF), **emissions coefficient** (GCAM `emiss-coef`): "A coefficient that quantifies the emissions or removals of a gas per unit activity." GCAM stores a technology's factor as an emissions coefficient. For a technology given calibration-year emissions (`input-emissions`), the coefficient is those emissions divided by the driver.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.5; [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [Calvin et al. 2019][Calvin2019GCAM], p. 683.\
*Instead of:* coefficient (for our factors), implied coefficient, scaling coefficient, intensity, emission rate (except eGRID's output and input emission rates).

<a id="implied-emission-factor"></a>**implied emission factor** (IEF): Aggregate emissions divided by activity data. Two kinds appear here and are always qualified: GCAM-KAIST's implied emission factors (its own emissions over its driver), and implied emission factors calibrated to the national inventory (inventory emissions in the factor base year divided by the model's activity for the same group). The second kind reproduces the inventory by construction, and CEDS calls the same construction "implied emission factors".\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 6, p. 6.11; [McDuffie et al. 2020][McDuffie2020Global], p. 3417; [Hoesly et al. 2018][Hoesly2018Historical], p. 374.\
*Instead of:* calibrated factor, group factor, effective factor, physical factor, bottom-up factor.

<a id="technology-specific-vs-average-emission-factor"></a>**technology-specific vs average emission factor**: A technology-specific factor applies to one process and control configuration ("technology-specific emission factors and additional end-of-pipe abatement measures"). An average factor weights such factors by their shares, as EEA's national average factor or Rao et al.'s fleet average.\
*Source:* [Crippa et al. 2018][Crippa2018Gridded] §2.1; [EEA 2023][EEA2023Guidebook] A.8 §5.3-5.4; [Rao et al. 2017][Rao2017Future] §2.3.\
*Instead of:* raw factor, (annual) effective factor.

<a id="country-specific-vs-default-emission-factor"></a>**country-specific vs default emission factor**: Country-specific data are "based on research carried out on sites either in that country or otherwise representative of that country", and Tier 1 methods use default factors. Note that CEDS's "default emission factor" is its pre-scaling estimate, a different thing.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.4, Vol. 1 §1.2; [EEA 2023][EEA2023Guidebook] Ch. 1 §1.4.3; [Hoesly et al. 2018][Hoesly2018Historical], Eq. 2.\
*Instead of:* Korea-specific (use country-specific where the IPCC sense is meant).

<a id="uncontrolled-emission-factor"></a>**uncontrolled emission factor, control (removal) efficiency**: The factor before end-of-pipe control. Controlled factor = uncontrolled factor × (1 - control efficiency). CAPSS writes E = EF × Fuel × (1 - R), with R the removal efficiency.\
*Source:* [Lee et al. 2011][Lee2011Korean], Table 2; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5; [UNC-IE 2026][UNCIE2026SMOKE] §2.2.2.\
*Instead of:* controlled/uncontrolled for "GCAM's multiplier does or does not fall".

<a id="emission-factor-table"></a>**emission factor table**: A collection of emission factors per source group or technology, such as the IPCC Emission Factor Database, "a searchable database for users to obtain EFs for use in national inventories".\
*Source:* [IPCC EFDB][IPCCEFDB].\
*Instead of:* emission-factor inventory, factor inventory, EF inventory.

<a id="emission-projection"></a>**emission projection**: Projected emissions as activity growth times the future emission factor, En = (ADs × GFn) × EFn. SMOKE describes it as "Estimating past-year or future-year emissions from a base-year value".\
*Source:* [EEA 2023][EEA2023Guidebook] A.8 §5.3; [UNC-IE 2026][UNCIE2026SMOKE], Glossary.

### Methods and quality

<a id="tier"></a>**tier**: "A tier represents a level of methodological complexity ... Tier 1 is the basic method, Tier 2 intermediate and Tier 3 most demanding". EEA uses the same tiers for spatial disaggregation (Tier 1 uses loosely related proxy statistics such as population, Tier 2 proxy statistics that relate to the sector, and Tier 3 closely related spatial activity statistics). Our ranking of evidence sources is a source priority, not a tier.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 §1.2, p. 1.6; [Kuenen 2023][Kuenen2023Spatial] §3.3.2.\
*Instead of:* Tier 1/2/3 or evidence tier (for source priority), tier (for a coupling group or a rename category).

<a id="source-priority"></a>**source priority** (house term): The order in which we prefer evidence for a factor: 1 official Korean, 2 Korean measured literature, 3 international (default-type).\
*Instead of:* Tier 1/2/3, evidence tier.

<a id="key-category"></a>**key category**: A category "prioritised within the national inventory system because its estimate has a significant influence on ... the absolute level ... the trend ... or uncertainty". A fixed level threshold (our minor groups: under 0.5% of every pollutant in every year) is a level-share threshold, not a key category analysis.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.7, Vol. 1 §4.1.1; [EEA 2023][EEA2023Guidebook] A.8 §5.2.3.\
*Instead of:* materiality, non-key category (unless a key category analysis is run), insignificant, level-share screen.

<a id="stratification"></a>**stratification, aggregation error**: When data are not homogeneous "the inventory estimate should be stratified (subdivided) so that each stratum is homogeneous". Our stratification test estimates how much emissions would change if a group were split into its member technologies. That change is the aggregation error (house term).\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 2, p. 2.11; Ch. 5 §5.2.1.\
*Instead of:* merge test, merge check.

<a id="notation-keys"></a>**notation keys** (NE, NA, NO, IE, C): NE: "Emissions and/or removals occur but have not been estimated or reported". NA: the activity exists but emissions "are considered never to occur". NO: "An activity or process does not exist within a country". IE: "Included elsewhere". C: confidential. Our blank-factor statuses map onto them by the emissions they imply, with not estimated by the inventory as NE, not emitted as NA, and counted elsewhere as IE.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 8, Table 8.1.\
*Instead of:* "not emitted" as a synonym for NO.

<a id="bookkeeping-groups"></a>**bookkeeping groups** (house term): The three groups of model technologies that get no emission factor, each with the notation key it implies. `none_on_site` holds technologies with no direct emissions (electric, nuclear, hydro, wind, solar, fuel-cell, human-powered), NA. `market_transfer` holds markets, trade, delivery, resources, labor, capital and service aggregators, which are accounting nodes where no emission occurs, NA (the fuel's emissions are counted where it is burned or processed). `excluded_fgas` holds subsectors that carry only fluorinated gases and so emit no air pollutant, NA. A bookkeeping group is not a gap. A missing factor stays in the gap tables with its status.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 8, Table 8.1.

<a id="direct-on-site-emissions"></a>**direct (on-site) emissions, purchased electricity**: Emissions from purchased electricity "physically occur at the facility where electricity is generated" and are counted once, at the power plant. Technologies that only use electricity carry no direct emission factor.\
*Source:* [WRI and WBCSD 2004][WRI2004GHGProtocol], Ch. 4, p. 25.\
*Instead of:* upstream (for the generation emissions of purchased electricity).

<a id="quality-assurance-and-quality-control"></a>**quality assurance and quality control** (QA/QC): QC: "a system of routine technical activities, to measure and control the quality of the inventory". QA: "a planned system of review procedures conducted by personnel not directly involved in the inventory compilation". Automated checks and refusals are QC, and a review of the modeling choices recorded in a decision log is the nearest thing to QA. Inventories also "document and archive all information", and nzk-emissions' expected factor table (`gcam_kaist_ef_expected.csv`, the recorded factor per emission factor group and pollutant) is such an archived record.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.10, Vol. 1 Ch. 6 §6.11.1.\
*Instead of:* validated (for a row that only passed QC), approved (unqualified, for a tentative approval), screening (for unreviewed output: say preliminary).

<a id="expert-judgement"></a>**expert judgement**: "A carefully considered, well-documented qualitative or quantitative judgement made in the absence of unequivocal observational evidence by a person or persons who have a demonstrable expertise in the given field." The decisions on modeling choices recorded in a decision log are documented expert judgements.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.5, Vol. 1 §2.2.\
*Instead of:* modelling calls.\
*Note:* IPCC spells "judgement", so keep that spelling in this term.

<a id="completeness"></a>**completeness** (one of TACCC): Transparency, accuracy, completeness, comparability and consistency are IPCC's quality indicators. "Completeness: Estimates are reported for all relevant categories of sources and sinks, and gases ... Where elements are missing their absence should be clearly documented". Our coverage measures are completeness checks.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 §1.4, Glossary p. G.4.

<a id="uncertainty"></a>**uncertainty**: "Lack of knowledge of the true value of a variable". Uncertainty analysis "characterises the range and likelihood of possible values". Our factors carry no quantified uncertainty yet, and out-of-sample comparisons are indicators of accuracy only.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.12, Vol. 1 §1.4.\
*Instead of:* error (for a difference from the inventory: say difference).

<a id="time-series-consistency"></a>**time-series consistency, recalculation, splicing**: "Using different methods and data in a time series could introduce bias because the estimated emission trend will reflect not only real changes ... but also the pattern of methodological refinements." A recalculation re-estimates earlier years with the newer method. Splicing "refers to the combining or joining of more than one method to form a complete time series".\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 5 §5.1-5.3.\
*Instead of:* method break, re-estimated, edition merge (say splice).

<a id="bottom-up-vs-top-down"></a>**bottom-up vs top-down**: "Lower tier IPCC methods typically are based on 'top-down' approaches that rely on highly aggregated data at a summary category level", higher tiers on "detailed 'bottom-up' approaches that rely on highly disaggregated data". Factors built from facility data can be called bottom-up. Factors derived from national inventory totals divided by model activity are neither, so describe the arithmetic.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 6, pp. 6.19-6.20; [Lee et al. 2011][Lee2011Korean], p. 279.\
*Instead of:* bottom-up (for factors calibrated to inventory totals), top-down (for the same, since it also means inverse modeling), validated against the inventory (for an in-sample year).

### Calibration, projection and evaluation of factors

<a id="calibration-to-an-inventory"></a>**calibration (to an inventory)**: Fitting a model's parameters so that it reproduces observed or inventory data in its calibration years. GCAM calibrates each technology's emissions coefficient in each calibration year as that year's emissions (`input-emissions`) divided by the driver. GCAM-USA's "EFs or emissions are calibrated in all historical years to the US National Emissions Inventory (NEI)". Calibrating emission factors outside GCAM is the same arithmetic. Always name the object and the target.\
*Source:* [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [Calvin et al. 2019][Calvin2019GCAM], p. 681; [Gidden et al. 2018][Gidden2018Methodology].\
*Instead of:* regionally calibrated, harmonized (for factor calibration), scaled to the inventory (except CEDS), mosaic.\
*Note:* not the same as CEDS scaling, IAM harmonization, data fusion or model calibration of an air quality model (see those entries).

<a id="scaling-factor"></a>**scaling factor** (CEDS): "Scaling factors represent the ratio between CEDS default estimates and scaling inventory estimates by scaling sector". Outside the inventory years "remaining scaling factors are interpolated and extended".\
*Source:* [Hoesly et al. 2018][Hoesly2018Historical], Eq. 3; [McDuffie et al. 2020][McDuffie2020Global].\
*Instead of:* scaling (for our calibration).

<a id="base-year"></a>**base year, calibration years, inventory year**: The base year is the historical year whose inventory the factors reproduce and from which projections start ("The base year is most often a year for which an emission inventory is available", SMOKE). For nzk-emissions it is 2021. Calibration years are the model years GCAM fits to history (GCAM-USA's "model base years"), and the last is the final calibration year. An inventory year is the year an inventory edition reports. GCAM's documentation labels its factor "Emissions factor: base-year emissions per unit activity". Where `input-emissions` are set for every calibration year, as in GCAM-KAIST (2005-2021), call them calibration-year emissions.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.5.2; [Gidden et al. 2018][Gidden2018Methodology]; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [GCAM v9.1 docs: Emissions][GCAMv91Emissions].\
*Instead of:* reference year (for the calibration year), base year (unqualified, when a target base year is also in play), base-year emissions (for `input-emissions` in every calibration year).

<a id="consistency-with-the-base-year-inventory"></a>**consistency with the base-year inventory**: Projecting from the historical inventory "ensures that the emission projection is consistent with the historic emissions inventory". When factors are calibrated to the base-year inventory, base-year totals equal it by construction (an in-sample identity), except for rows with factors from other sources.\
*Source:* [EEA 2023][EEA2023Guidebook] A.8 §5.3.\
*Instead of:* closure, agreement (as evidence of accuracy).

<a id="out-of-sample-evaluation"></a>**out-of-sample evaluation, in-sample, hindcast**: Out-of-sample evaluation compares results with data not used in calibration, such as "near-term observations which can be compared against ex ante model projections". A year used for calibration is in-sample. A hindcast tests a model against past observed conditions (US EPA 2009). Snyder et al. hindcast GCAM itself. Applying base-year factors to a model's calibrated historical activity for an earlier year is an out-of-sample test of the factors, not a hindcast of the model.\
*Source:* [Wilson et al. 2021][Wilson2021Evaluating] §4.1-4.2; [Snyder et al. 2017][Snyder2017Evaluation]; [US EPA 2009][USEPA2009Guidance] §5.1.\
*Instead of:* back-test, backcast (a different method, [Robinson 1982][Robinson1982Energy]), forward check, identity check, validation (for these comparisons).

<a id="constant-base-year-emission-factors"></a>**constant (base-year) emission factors**: "When no changes are expected to the emission factor EFn or when the source is not a key category, EFn can be set to the latest historical emission factor." It is neither current legislation (CLE) nor a with-existing-measures projection.\
*Source:* [EEA 2023][EEA2023Guidebook] A.8 §5.3; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA].\
*Instead of:* frozen, held (alone), zero control (outside quotation).

<a id="emission-factor-trajectory"></a>**emission factor trajectory** (GCAM: emission factor pathways): Future emission factors set by assumption: GCAM's SSPs used "region-, sector-, and fuel-specific pollutant emission factor pathways". Rao et al. build "trajectories for emission factors" between CLE and MTFR. EEA projections are WOM ("formerly known as business as usual"), WEM and WAM. In nzk-emissions' own masses, emission factor multipliers on the base-year factors produce the trajectories. Korea's main runs take GCAM-KAIST's own emissions instead, where GCAM's GDP controls cut only the coefficients they are attached to and every other coefficient stays at its 2021 value (nzk-emissions `docs/decisions.csv`, decisions S5 and N21). Once GCAM-KAIST's pollution-control menu (its pull request #20) is merged and a run loads it, the control curve that run's configuration picks sets the trajectories.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [Rao et al. 2017][Rao2017Future] §2.3; [EEA 2023][EEA2023Guidebook] A.8 §2.\
*Instead of:* cleanup scenario, future cleanup, lever preset and pathway (alone, for factors). Also emission factor multipliers (for the trajectory itself).

<a id="gdp-control"></a>**GDP control, linear control** (GCAM): GCAM models air pollutants as E = A × EF(t0) × (1 - EmCtrl(pcGDP)): "EmCtrl is a function that represents decreasing emissions intensity as per-capita income increases", governed by a steepness and a maximum reduction. A "linear-control object ... allows a user to specify that an emission factor will linearly change over time", and NSPS and retrofit inputs replace "the current smooth GDP control".\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [Calvin et al. 2019][Calvin2019GCAM], p. 681; [Smith 2005][Smith2005Income] (not read, cited via Calvin et al. 2019, p. 681).\
*Instead of:* pre-set curve, GDP-based curve, control speed (without steepness and maximum reduction).

<a id="emission-factor-multiplier"></a>**emission factor multiplier** (house term): A multiplier on the base-year emission factor (2021 in nzk-emissions, `gcam_kaist_ef_multipliers.csv`, and `ef_multiplier` in identifiers) for a scenario, emission factor group, pollutant and year. Each is given as points in years after the base year, linear between them from 1.0 in the base year and flat after its last point. A selector may be a wildcard (`*`). Every multiplier whose selectors match a cell applies and they multiply, so a global and a group multiplier stack. Multipliers are finite, non-negative and may exceed 1. SMOKE's control factor is the analog for reductions: "The emissions control factors can be applied in addition to the emissions growth factors".\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.13.\
*Instead of:* lever, one big lever and EF multiplier path. Also emission factor trajectory (for the multipliers themselves) and control factor (for a multiplier that may exceed 1).

### Sources, groups and classifications

<a id="source-category"></a>**source category, sector**: A source category groups emitting activities in an inventory classification (IPCC, NFR or CAPSS levels). A sector is a group of related source categories. Qualify: inventory sector, GCAM sector (the model's own), emissions modeling sector (see section 3).\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 8, Table 8.2; [US EPA 2025a][USEPA2025Platform] §2.\
*Instead of:* area (for a sector family), sector (for release height or geometry).

<a id="emission-factor-group"></a>**emission factor group**: A set of model technologies and inventory category-by-fuel rows that share one factor per pollutant: the level at which the inventory is matched to model activity, as CEDS's aggregate scaling groups are "chosen to be broad in order to improve the overlap between CEDS emission estimates and those reported in other inventories". nzk-emissions lists its groups in `gcam_kaist_ef_groups.csv` and records each group's factors in the expected factor table (see quality assurance and quality control).\
*Source:* [McDuffie et al. 2020][McDuffie2020Global], p. 3417.\
*Instead of:* area and family (for its sector family), path (for a GCAM technology), and EF inventory, inventory or group snapshot (for the expected factor table).

<a id="direct-and-pro-rata-assignment"></a>**direct and pro-rata assignment** (house term): How inventory rows are assigned to emission factor groups (nzk-emissions' rules table, column `assignment`). A `direct` rule gives a category-by-fuel row to one group. A `prorata` rule splits a fuel-less direct-method row over its listed groups in proportion to the same pollutant's directly assigned mass in the same category (then level 2, then level 1), and reports any mass it cannot split. This is not spatial allocation, so say assignment.\
*Instead of:* allocation (for assigning inventory rows to groups).

<a id="non-power-activity-list"></a>**non-power activity list** (house term): nzk-emissions' list of non-power activities (`gcam_kaist_nonpower_activity_list.csv`), one row per activity boundary (`activity_id`), modeled in GCAM-KAIST or added for air quality: its GCAM sector, subsector and technology, activity variable and unit, direct-emissions scope, required pollutants and preferred factor basis. It holds no emissions, so it is not an inventory.\
*Instead of:* sector inventory, inventory (for this list).

<a id="mobile-and-stationary-subsectors"></a>**mobile and stationary subsectors** (GCAM): GCAM's agricultural, construction and mining energy use each split refined liquids between a `mobile` subsector (nonroad mobile machinery: the NEI's "nonroad mobile sources") and a `stationary` one, and the two carry the same mass in every calibration year (already so in core GCAM v9's inputs). Gloss both at first use and in captions: "nonroad mobile machinery (GCAM subsector `mobile`) and stationary combustion (`stationary`)".\
*Source:* [US EPA 2025a][USEPA2025Platform] §2.\
*Instead of:* mobile vs stationary (unglossed).

<a id="crosswalk"></a>**crosswalk, match quality**: A mapping of one classification onto another (GCAM technologies to inventory categories). Not SMOKE's cross-reference file, "A dataset used for matching sources in the emissions inventory with profile data". Each link records its match quality (`match_status`). The values are exact, weighted match (`weighted_match`, a translation that needs an explicit split or technology weights), aggregate match (`aggregate_match`, where an inventory category pools activities the model keeps apart, or the reverse), unresolved, excluded and not applicable. These values grade a match and are not proxies in the sense of the next entry.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 411.\
*Instead of:* proxy, `documented_proxy`, `aggregate_proxy` (for a match quality).

<a id="proxy"></a>**proxy, gap-filling**: A proxy "is an indicative measure that does not have a direct causal relationship with the parameter or variable under consideration but which nevertheless provides an indicative measure" (EEA). Two uses here: a proxy activity indicator (population, GDP or another related activity driving a projection), and a proxy emission factor (a factor copied from an analogous source group to fill a gap, `factor_method = proxy_group`). The crosswalk's match qualities are not proxies (see crosswalk). Gap-filling is HTAP's word for the operation. IPCC requires that surrogate data be "physically and statistically related to the emissions".\
*Source:* [EEA 2023][EEA2023Guidebook] A.8 §5.2.3; [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 2, p. 2.7; [Crippa et al. 2023][Crippa2023HTAP].\
*Instead of:* placeholder, borrow (for an emission factor) and inventory-scaled. Also surrogate (outside spatial allocation).

<a id="nominal-index-driver"></a>**nominal index driver** (house term): A GCAM driver that is a unitless index rather than an activity, such as the output of GCAM's "misc emissions sources". Projections driven by it follow the index, not a physical activity.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions], Energy System Drivers.\
*Instead of:* placeholder driver, fixed placeholder.

<a id="in-domain-emissions-of-international-transport"></a>**in-domain emissions of international transport**: In inventories, international navigation and aviation (bunkers) are "not included in the national total" and are reported separately. An inventory that keeps the part emitted inside its domain reports in-domain emissions, not bunkers.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 2 Ch. 3 §3.5-3.6.\
*Instead of:* bunker (for in-domain emissions).

<a id="fugitive-emissions-vs-fugitive-dust"></a>**fugitive emissions vs fugitive dust**: Fugitive emissions are "emissions that are not emitted through an intentional release through stack or vent", such as leaks (IPCC energy category 1B). Fugitive dust is particulate matter from roads, construction and other open sources (a CAPSS level-1 category).\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.6.\
*Instead of:* fugitive (unqualified when both senses are in play).

### Pollutants

<a id="sox"></a>**SOx, SO2, GCAM SO2 meta-regions**: Inventories and InMAP use SOx. GCAM models SO2 "differentiated by four metaregions (SO2_1, SO2_2, SO2_3, SO2_4)", which "should be added" for totals.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions], Naming Conventions.\
*Instead of:* SO2_2 as a synonym for SO2.

<a id="mass-reporting-basis"></a>**mass reporting basis**: "NOx includes NO and NO2 reported in NO2 mass equivalents. SO2 includes all sulphur compounds expressed in SO2 mass equivalents." State the basis of every NOx and SOx mass.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 8, Box 8.1; [40 CFR 51.50][CFR40Sec5150].

<a id="nmvoc"></a>**NMVOC, VOC**: NMVOC: "any non-methane organic compound having at 293.15 K a vapour pressure of 0.01 kP[a] or more". CEDS and GCAM report NMVOC, and InMAP's input field is named VOC. Say NMVOC for an inventory's VOC once it is confirmed to exclude methane. Until then say VOCs and note it.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 8, Box 8.1; [Hoesly et al. 2018][Hoesly2018Historical], Table 3.\
*Instead of:* VOCs and NMVOC interchangeably without saying they are the same.

<a id="total-suspended-particulate"></a>**total suspended particulate** (TSP), **filterable vs condensable PM**: TSP is all suspended particulate matter (EEA: "total suspended particles"), and PM10 and PM2.5 are fractions of it. Filterable PM is "directly emitted by a source as a solid or liquid at stack or release conditions and captured on the filter of a stack test train". Condensable PM is "vapor phase at stack conditions" and condenses after discharge. Primary PM2.5 is "the sum of filterable PM2.5 and condensable PM", so a filterable-only PM2.5 must be called that.\
*Source:* [EEA 2023][EEA2023Guidebook] A.8, p. 87; [40 CFR 51.50][CFR40Sec5150]; [US EPA 1998][USEPA1998AP42] §1.1.\
*Instead of:* dust, total dust (for stack PM).

<a id="pm-size-ratios"></a>**PM size ratios, size-specific emission factors**: The mass share of particulate at or below 10 or 2.5 µm, read from a "cumulative particle size distribution". A TSP factor times this ratio is AP-42's "particulate size-specific emission factor". Name the ratio by numerator and denominator (PM2.5/TSP).\
*Source:* [US EPA 1998][USEPA1998AP42] §1.1.5, Table 1.1-6; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5.\
*Instead of:* size split, size share, fine fraction.

<a id="speciation-fraction"></a>**speciation fraction**: Chemical speciation translates inventory pollutants "into the chemical mechanism-specific 'model species'". A black carbon (BC) fraction of PM2.5 is one element of a PM speciation profile.\
*Source:* [US EPA 2025a][USEPA2025Platform] §3.2; [Crippa et al. 2018][Crippa2018Gridded].\
*Instead of:* BC share, speciated (for an output that is not).

<a id="ammonia-slip"></a>**ammonia slip**: "Ammonia slip refers to the excess reagent passing through the reactor" of SCR or SNCR NOx control.\
*Source:* [Sorrels et al. 2019][Sorrels2019Selective] §2.2.2.

<a id="air-pollution-control-devices"></a>**air pollution control devices**: Electrostatic precipitator (ESP), fabric filter (baghouse), wet scrubber, flue gas desulfurization (FGD) and, for NOx, selective noncatalytic and catalytic reduction (SNCR, SCR). Expand each at first use.\
*Source:* [US EPA 1998][USEPA1998AP42] §1.1.4; [Liu et al. 2015][Liu2015High].

### GCAM emissions representation

<a id="non-co2-emission-object"></a>**non-CO2 emission object, calibration-year emissions** (`input-emissions`): GCAM attaches a <Non-CO2> object to a technology for each species, carrying calibration-year emissions (`input-emissions`) or an emissions coefficient (`emiss-coef`), its driver and any control objects: "Emission objects can be added/changed via user input in any time period. New parameters (such as emission factors) overwrite any previous values." GCAM-KAIST developers call the calibration-year emissions set on such an object a "tag". Outside documents written for GCAM developers, say calibration-year emissions of a non-CO2 emission object, or name the input files.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [GCAM source code][GCAMCoreSource] (nonco2_emissions.cpp).\
*Instead of:* tag, tagged and untagged (for readers outside the GCAM team). Also air pollution cluster, and base-year emissions (for `input-emissions` in every calibration year).

<a id="read-in-emissions-coefficient"></a>**read-in emissions coefficient**: A coefficient written directly in the input for some periods instead of calibrated from calibration-year emissions. User-supplied parameters "overwrite any previous values", and "Old vintages will retain the previously read-in emission characteristics". nzk-emissions' read-in overrides (`gcam_kaist_nonco2_read_in_overrides.csv`) are the technologies on which its CAPSS-based non-CO2 input files write the 2021 coefficient as a read-in coefficient where GCAM would read in its own (for example, GCAM's IMO 2020 sulfur coefficients for international shipping).\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions].\
*Instead of:* hold, future hold (as a noun for a GCAM input), held coefficients (say read-in overrides).

<a id="copied-forward"></a>**copied forward**: A value continues unchanged from the last period that has one. GCAM documents that "emission control objects will be copied forward", and a calibration year without its own `input-emissions` takes the previous coefficient. CEDS treats its scaling factors the same way: "remaining scaling factors are interpolated and extended to provide a continuous trend". Quote that wording when describing CEDS.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [Hoesly et al. 2018][Hoesly2018Historical], p. 376; [CEDS code][CEDSCodeScaling].\
*Instead of:* carry-over, carried forward, carry-forward, constant extension (of scaling factors).

<a id="vintage"></a>**vintage, New Source Performance Standard (NSPS), retrofit**: A vintage is the year capital was built. GCAM applies a new emission object "to new vintages", and an NSPS is "the emission factor that newly built technologies should have". Retrofits change existing vintages. A vehicle model year is the road-transport analog.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions].\
*Instead of:* cohort (for a vintage group).

<a id="gcam-kaist-s-own-emissions"></a>**GCAM-KAIST's own emissions** (model-reported): The non-CO2 emissions a GCAM version reports, "initialized from the CEDS inventory (Hoesly et al 2018)", calibrated as calibration-year emissions over driver, then projected with GCAM's coefficients and controls. A GCAM-KAIST that loads nzk-emissions' CAPSS-based non-CO2 input files takes CAPSS's emissions as its calibration-year emissions instead, where CAPSS covers the source (nzk-emissions `docs/gcam_nonco2.md`). Korea's main runs take GCAM-KAIST's own emissions, and nzk-emissions only allocates them spatially (nzk-emissions `docs/decisions.csv`, decision S5). In identifiers, `gcam_emissions`. For a group with no CAPSS category, nzk-emissions may fill the gap with GCAM-KAIST's own 2021 emissions over its 2021 activity (`factor_method = gcam_gap_fill`).\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions], Initialization; [Gidden et al. 2019][Gidden2019Global], p. 1444; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA].\
*Instead of:* native, GCAM-native and native emissions ("native" is reserved for "native units"). Also `gcam_native_proxy` (for the gap-filling factor).

<a id="core-gcam"></a>**core GCAM**: JGCRI's public GCAM release ("core GCAM" in GCAM's own documentation, e.g. "a different paradigm than in core GCAM"). Name the version (v9.1). GCAM-KAIST is KAIST's Korea-focused version built on it.\
*Source:* [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [GCAM source code][GCAMCoreSource].\
*Instead of:* stock GCAM, standard GCAM, comparison baseline.

### Power plants

<a id="power-plant"></a>**power plant, generating unit, combined-cycle unit**: A plant is "a generating facility" holding one or more generating units. Generating unit: "Any combination of physically connected generators, reactors, boilers, combustion turbines, and other prime movers operated together to produce electric power". A combined-cycle unit "consists of one or more combustion turbines and one or more boilers" fed by the turbines' exhaust. We call it a combined-cycle block where it must be kept apart from a single turbine.\
*Source:* [US EIA Glossary][EIAGlossary]; [US EPA 2024][USEPA2024eGRID]; [Tong et al. 2021][Tong2021Health].\
*Instead of:* plant (for a unit), plant number (for a unit number), power plant units, EGU (outside US quotations).

<a id="reporting-unit"></a>**reporting unit** (house term): The boundary at which a company reports one row: a generating unit, a combined-cycle block or a whole plant. CAMD's data are similarly "reported at the monitoring location, which is not always at the unit level".\
*Source:* [US EPA 2022][USEPA2022CAMD].\
*Instead of:* unit (for a row that is a block or plant).

<a id="prime-mover"></a>**prime mover, combined heat and power** (CHP): Prime mover: "The engine, turbine, water wheel, or similar machine that drives an electric generator". Cogeneration (CHP) is "The production of electrical energy and another form of useful energy (such as heat or steam) through the sequential use of energy", recorded separately from the prime mover.\
*Source:* [US EIA Glossary][EIAGlossary]; [US EPA 2024][USEPA2024eGRID] §2.4.\
*Instead of:* cogeneration as a technology alongside combined cycle.

<a id="natural-gas-combined-cycle"></a>**natural gas combined cycle** (NGCC), **steam turbine, simple-cycle combustion turbine**: Combined cycle: "electricity is produced from otherwise lost waste heat exiting from one or more gas (combustion) turbines". eGRID prime movers: ST steam turbine, GT combustion (gas) turbine, CT and CA the combustion and steam turbines of a combined cycle. GCAM's `gas (steam/CT)` pools steam-turbine and simple-cycle turbine plants (our reading of the name, since GCAM's documentation does not expand it).\
*Source:* [US EIA Glossary][EIAGlossary]; [US EPA 2024][USEPA2024eGRID], Unit file PRMVR; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA].\
*Instead of:* gas CC, CCGT and NGCC mixed, gas steam/turbine, steamCT (in prose).

<a id="pulverized-coal"></a>**pulverized coal, circulating fluidized bed** (CFB), **IGCC**: Boiler types are separate from prime movers: AP-42 distinguishes "pulverized coal-fired (PC-fired) boilers" from fluidized bed combustors, and GCAM's coal options include "pulverized coal, coal integrated gasification combined cycle (IGCC)".\
*Source:* [US EPA 1998][USEPA1998AP42] §1.1.2; [GCAM v9.1 docs: Supply of Energy][GCAMv91Supply]; [Liu et al. 2015][Liu2015High].\
*Instead of:* pulverized coal (for a class defined by prime mover only).

<a id="gross-and-net-generation"></a>**gross and net generation, station use, capacity factor**: Gross generation is "measured at the generating terminal". Net generation is "gross generation less the electrical energy consumed at the generating station(s) for station service or auxiliaries". Capacity factor: energy produced over what "could have been produced at continuous full power operation". US CEMS data report gross generation, while eGRID's output rates divide by net generation.\
*Source:* [US EIA Glossary][EIAGlossary]; [US EPA 2022][USEPA2022CAMD]; [US EPA 2024][USEPA2024eGRID] §3.1.3.1.\
*Instead of:* energy generated (unqualified), nameplate capacity (until the rating basis is known).

<a id="heat-input"></a>**heat input, heat rate**: Heat input is the fuel energy a unit burns. Heat rate is "A measure of generating station thermal efficiency", gross or net. A heat rate converts an input-based factor (kg/GJ) to an output-based one (kg/MWh).\
*Source:* [US EIA Glossary][EIAGlossary]; [US EPA 2022][USEPA2022CAMD].

<a id="output-based-vs-input-based-emission-factor"></a>**output-based vs input-based emission factor**: An emission factor per MWh generated is output-based, and one per GJ of fuel is input-based (our gloss of eGRID's "output emission rates ... calculated as total annual adjusted emissions divided by annual net generation" and "input emission rates").\
*Source:* [US EPA 2024][USEPA2024eGRID] §3.1.3.3; [IPCC 2006][IPCC2006Guidelines], Glossary p. G.5.\
*Instead of:* plant factor.

<a id="continuous-emissions-monitoring-system"></a>**continuous emissions monitoring system** (CEMS), **direct vs indirect method**: Stack instruments that measure concentration and flow continuously, so that emissions are "determined directly (i.e., using continuous emission monitoring systems)". Inventories use this direct method for large point sources and the indirect method for others (see CAPSS direct and indirect methods). CEMS-based mass emissions are "determined based on measured values for pollutant concentration and stack gas flow".\
*Source:* [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 2, p. 2.15; [Lee et al. 2011][Lee2011Korean], p. 279; [US EPA 2022][USEPA2022CAMD]; [Park et al. 2023][Park2023Evaluation].\
*Instead of:* stack monitoring (as the system's name), stack-monitored, raw mass emissions, stack-emission records.

<a id="facility-reported-data"></a>**facility reported data** (FRD), **facility-based emission factor**: IPCC 2019's term for data that facilities report, which an inventory may integrate directly or use to develop "facility/industry-based emission factors (EFs-FRD)" applied to national activity data: "national activity data can be combined with improved emission factors from the FRD" (Eq. 2.2).\
*Source:* [IPCC 2019][IPCC2019Refinement], Vol. 1 Ch. 2 §2.3, Eq. 2.2.\
*Instead of:* measured (for factors derived with ratios), as measured (as the only description), plant-level factors (for pooled values).

<a id="unit-level-data"></a>**unit-level data**: Activity, emissions and characteristics recorded for each generating unit: CPED's emissions are "estimated at unit level" from "a unit-based database".\
*Source:* [Liu et al. 2015][Liu2015High]; [Cui et al. 2019][Cui2019Quantifying]; [Tong et al. 2018][Tong2018Current].\
*Instead of:* plant-level factors (for pooled class averages).

<a id="operational-lifetime"></a>**operational lifetime**: GCAM's lifetime is "the maximum number of years that the technology is assumed to be operated", and Cui et al. report an "operational lifetime limit" using each unit's vintage year.\
*Source:* [GCAM v9.1 docs: Energy Technologies][GCAMv91Technologies]; [Cui et al. 2019][Cui2019Quantifying].

<a id="global-power-plant-database"></a>**Global Power Plant Database** (GPPD): "a comprehensive, open source database of power plants around the world".\
*Source:* [WRI GPPD][WRIGPPD].

## 3. Emissions processing

<a id="emissions-processing"></a>**emissions processing**: "Converting the resolution of emissions inventories (e.g. area, biogenic, mobile, and point sources) to the resolution needed by an air quality model (e.g., hourly, grid-cell, data of model species). It may also include growing data from one year to another year and applying emissions controls." It does not include estimating the inventory. Our emissions step first estimates national emissions (activity × emission factors) and then processes them.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 412; [US EPA 2025a][USEPA2025Platform] §3.

<a id="activity-data-emission-factors-and-spatial-allocation"></a>**activity data, emission factors and spatial allocation** (kept apart): The three inputs nzk-emissions keeps in separate tables, because they answer different questions: which activity data drive a GCAM technology's emissions (its driver), which emission factor applies (from an inventory or from facility data), and how its emissions are spatially allocated (a surrogate or listed facilities). Emissions are activity data times emission factor, and spatial allocation follows. Never collapse them into one column.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.2; [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 413.\
*Instead of:* legs, "activity, factor, and spatial legs", spatial leg, "a surrogate decides placement".

<a id="spatial-allocation"></a>**spatial allocation** (gridding): Converting emissions from the spatial extent of the inventory or projection to the grid cells and point locations the air quality model needs: "Convert the source spatial extent to the grid cell resolution needed by the air quality model". Area sources are allocated with spatial surrogates, and point sources are located. SMOKE uses gridding as a synonym ("Gridding - See Spatial allocation").\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary pp. 413, 416, §2.11; [US EPA 2025a][USEPA2025Platform] §3; [Kuenen 2023][Kuenen2023Spatial] (EEA "spatial mapping").\
*Instead of:* place, placed, placement, spatial leg, space and harmonized spatial allocation. Also downscaling (for this step, in our own voice).\
*Note:* [Zhao et al. (2025)][Zhao2025Rollbacks] write "we spatially downscale state-level emissions ... using proportional factors". Quote that wording when citing their method.

<a id="downscaling"></a>**downscaling** (IAM): "Downscaling, defined here as distributing aggregated regional values to individual countries ... as a prelude to mapping to a spatial grid". A step distinct from harmonization and from gridding.\
*Source:* [Gidden et al. 2019][Gidden2019Global] §2.4.\
*Instead of:* downscaling (for the national-to-district-to-grid allocation).

<a id="harmonization"></a>**harmonization** (IAM emissions): "Harmonization refers to the alignment of model results with a common historical dataset", applied to a model's emission trajectories after the run.\
*Source:* [Gidden et al. 2019][Gidden2019Global], p. 1444; [Gidden et al. 2018][Gidden2018Methodology].\
*Instead of:* harmonized (for calibrated factors or for unrelated datasets: say what was done).\
*Note:* boundary harmonization (mapping data reported under changing administrative boundaries onto one fixed set) is a different, always-qualified use. nzk-health's "harmonize" is this kind: write "boundary harmonization (onto the 2021 districts)". Its manifest key `harmonization` and `harmonize()` keep their names.

<a id="spatial-surrogate"></a>**spatial surrogate** (gridding surrogate): "A dataset developed from data at a finer resolution than the emissions, used to spatially allocate the emissions to the grid cells (e.g., population, housing, agricultural regions)". EEA and EDGAR call it a proxy spatial dataset, and we do not.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 413; [US EPA 2025a][USEPA2025Platform] §3.4.1; [Crippa et al. 2018][Crippa2018Gridded].\
*Instead of:* proxy (for a spatial dataset), spatial weights (alone), surrogate layer, area (for the uniform surrogate).

<a id="gridding-matrix"></a>**gridding matrix**: "A sparse matrix that describes in which grid cells the emissions for each source occur", holding "the source-to-cell factors". It "is applied to the inventory emissions to transform source-based inventory emissions to gridded emissions". Ours is one per surrogate, district × cell, rows normalized to one.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.11; [US EPA 2025a][USEPA2025Platform] §3.4.1.\
*Instead of:* kernel.

<a id="surrogate-gap-filling"></a>**surrogate gap-filling**: When a surrogate has no values in a district, "gapfilling is used to provide values for the spatial surrogate in those counties to ensure that no emissions are dropped", trying secondary, tertiary and further surrogates in turn (nzk-emissions: each surrogate's `gap_fill_surrogate_id`).\
*Source:* [US EPA 2025a][USEPA2025Platform] §3.4.1.\
*Instead of:* fallback chain.\
*Note:* not the same as a missing emission factor, which is never filled silently.

<a id="spatial-allocation-by-district-shares-and-surrogates"></a>**spatial allocation by district shares and surrogates**: Each source group's national emissions are first apportioned to sub-national inventory units in proportion to that group's base-year inventory emissions there. Each unit's total is then spread over its cells with a gridding surrogate, as SMOKE spreads "county-total emissions ... among the cells intersecting the county through the use of gridding surrogates". HTAP calls the resulting weights spatial allocation factors.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.11; [Crippa et al. 2023][Crippa2023HTAP] §2.3.2; [Zhao et al. 2025][Zhao2025Rollbacks] §6.\
*Instead of:* two-step allocation and two moves. Also proxy group (for a borrowed district pattern: say borrowed group).

<a id="constant-base-year-spatial-pattern"></a>**constant base-year spatial pattern**: The assumption that "the spatial pattern of emissions within a country does not change over time in the future scenarios", or "We assume that these spatial patterns remain constant".\
*Source:* [Gidden et al. 2019][Gidden2019Global], Appendix D; [Zhao et al. 2025][Zhao2025Rollbacks] §6.\
*Instead of:* held district shares, frozen.

<a id="point-area-line-and-diffuse-sources"></a>**point, area, line and diffuse sources**: "A point source is an emission source at a known location, represented by x and y coordinates". An area source "exhibits diffuse characteristics" and can be represented in a regular grid. A line source "exhibits a line type of geography, e.g. a road, railway, pipeline or shipping lane". "Diffuse sources of a sector are defined as the national total of a sector minus the reported point sources." In our rules the allocation geometry (column `allocation_geometry`) is point, grid or none.\
*Source:* [Kuenen 2023][Kuenen2023Spatial] §2.1-2.2; [UNC-IE 2026][UNCIE2026SMOKE], Glossary.\
*Instead of:* layer (for point/grid), point layer, grid layer, line source (for roads gridded with surrogates).

<a id="inventory-source-categories"></a>**inventory source categories** (point, nonpoint, onroad, nonroad): The NEI has "four main data categories: a) nonpoint sources (including fires); b) point sources; c) nonroad mobile sources; and d) onroad mobile sources". These are inventory categories, not allocation geometries.\
*Source:* [US EPA 2025a][USEPA2025Platform] §2; [UNC-IE 2026][UNCIE2026SMOKE] §2.2.2.\
*Instead of:* nonpoint (for gridded mass).

<a id="large-point-sources"></a>**large point sources** (LPS), **listed facility**: LPS are "facilities whose combined emissions ... exceed certain pollutant emission thresholds", and CAPSS estimates them directly from stack measurements. A list of facility locations and capacities without emissions is a facility list, not an LPS inventory.\
*Source:* [Kuenen 2023][Kuenen2023Spatial] §2.2; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5; [Park et al. 2023][Park2023Evaluation].\
*Instead of:* point-source inventory (for the facility list), plant-level emissions (for allocated masses).

<a id="facility-share"></a>**facility share, area-to-point allocation**: A district's point-group emissions split among its listed facilities in proportion to capacity (or equally): "Estimates of plant capacity can be used to disaggregate the national emission estimate". SMOKE's area-to-point allocation "splits the county-total emissions among the locations based on a factor", but keeps them as ground-level area sources without stack parameters.\
*Source:* [Kuenen 2023][Kuenen2023Spatial] §3.1; [UNC-IE 2026][UNCIE2026SMOKE] §2.8.8; [US EPA 2025a][USEPA2025Platform] §3.4.2.\
*Instead of:* capacity share (alone), area-to-point (for surrogate-located points).

<a id="surrogate-located-point-source"></a>**surrogate-located point source** (house term): A point source the build creates where a point group has inventory mass in a district with no listed facility: the mass is placed at the peak cell of the district's gridding-matrix row, with default stack parameters (rules value `surrogate_located`). EEA's default treatment of such unreported mass is an area source.\
*Source:* [Kuenen 2023][Kuenen2023Spatial] §2.2; [US EPA 2025a][USEPA2025Platform], p. 22 (default stack parameters).\
*Instead of:* stand-in stack, pseudo-point source, densest industrial cell.

<a id="allocation-as-specified"></a>**allocation as specified** (house term): The share of a group's base-year mass allocated the way its rule specifies (primary surrogate or own-type facility). The remainder is named by its cause (surrogate gap-filling, same-family facility, surrogate-located point source, or ground-level grid by rule).\
*Instead of:* placement quality, intended layer.

<a id="stack-parameters"></a>**stack parameters**: "Attributes of point sources including stack height, stack diameter at the top ..., exit gas temperature at the top, exit gas velocity at the top, and exit gas flow at the top". Where reported values are missing, default stack parameters are used.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 416; [US EPA 2025a][USEPA2025Platform], p. 22.\
*Instead of:* stack geometry, stack temperature, flue-gas velocity.

<a id="elevated-vs-ground-level-emissions"></a>**elevated vs ground-level emissions, plume rise, layer assignment**: InMAP takes emissions that are "either elevated or ground level". It computes plume rise for elevated sources from their stack parameters ("The rising of the exhaust from point sources due to the velocity and temperature of the exhaust gases") and assigns them to vertical layers. Ground-level emissions are released in the model's lowest layer. That is a modeling assignment and can include stack sources without stack data.\
*Source:* [InMAP v1.9.6][InMAPv196] README; [Tessum et al. 2017][Tessum2017InMAP], p. 9; [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 415.\
*Instead of:* stacks (as a category label), surface (for ground level), layer (for anything but a vertical model layer).

<a id="emissions-grid"></a>**emissions grid, working grid, model grid**: The emissions grid is the regular grid onto which gridded sources are allocated (0.01° here). The model grid is the grid the air quality model runs on: InMAP re-grids emission cells onto its variable-resolution grid by area weighting. A finer working grid may be used only to rasterize boundaries and surrogates.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 414; [Tessum et al. 2017][Tessum2017InMAP], p. 9.\
*Instead of:* output grid (without saying it is not InMAP's grid), InMAP grid (for the emissions grid).

<a id="inmap-ready-emissions"></a>**InMAP-ready emissions**: Emission input files in the format InMAP reads directly: per scenario-year, an elevated point shapefile with stack parameters and a ground-level COARDS grid of annual totals of five pollutants. They are not model-ready files in SMOKE's sense (already gridded on the model grid, speciated, temporalized and layered): InMAP still re-grids them and computes plume rise.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.4.3; [InMAP v1.9.6][InMAPv196] (aep COARDS reader).\
*Instead of:* model-ready (unqualified), InMAP inputs (alone, for emissions).

<a id="chemical-speciation"></a>**chemical speciation, inventory pollutants**: Chemical speciation is to "Convert the inventory pollutant data to the chemical species needed by the air quality model". InMAP takes inventory pollutants directly ("The acceptable pollutant names are VOC, NOx, NH3, SOx, and PM2_5"), so no speciation is done.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 411; [InMAP v1.9.6][InMAPv196] README.\
*Instead of:* speciated (for our output).

<a id="temporal-allocation"></a>**temporal allocation**: "The process of distributing aggregated emissions for a specific time period to a finer temporal resolution". Not applied: InMAP is a steady-state annual-average model and takes annual totals.\
*Source:* [US EPA 2025a][USEPA2025Platform] §3.3; [Tessum et al. 2017][Tessum2017InMAP].

<a id="emissions-modeling-sector"></a>**emissions modeling sector**: Platform sectors are "groups of related emissions source categories that were run through the appropriate SMOKE programs ... independently". InMAP's COARDS input is keyed by a sector name that "will also be used as the SCC code". A sector label names a group of sources, not a release height. From `aphiam/emissions-bundle/2` on, both of a package's InMAP-ready files carry one label naming its source group (for nzk-emissions, `gcam_kaist`), and each file's `allocation_geometry` (`point` or `grid`) says whether its emissions are elevated points or a ground-level grid.\
*Source:* [US EPA 2025a][USEPA2025Platform] §2; [InMAP v1.9.6][InMAPv196] (cmd.go).\
*Instead of:* sector = elevated / ground, and sector names that encode geometry (`gcam_kaist_points`, `gcam_kaist_grid`).

<a id="merging"></a>**merging**: "Combining all source categories together into a single model-ready file". Our grid file merges every source group, so it cannot separate them.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE], Glossary p. 414.

<a id="emissions-summary"></a>**emissions summary, mass conservation check**: An emissions summary is a table of each scenario-year's emissions by source group and pollutant before allocation (EPA: "Emission Summaries", SMOKE: reports). The mass conservation check confirms that gridded plus point emissions equal it, "to ensure that mass is not lost or gained during the emissions modeling process".\
*Source:* [US EPA 2025a][USEPA2025Platform] §3.1, §4; [UNC-IE 2026][UNCIE2026SMOKE] §2.19.\
*Instead of:* ledger (in prose, without the field term at first use). Also closure, reconciliation and "mass closes".

<a id="misplaced-share"></a>**misplaced share** (house term): For one group and pollutant, the share of later-year mass that lands in the wrong district when earlier-year district shares are applied: ½ Σ|s(earlier) - s(later)|. The same formula is the index of dissimilarity of segregation studies (Duncan and Duncan 1955, UNVERIFIED, since the paper was not read).\
*Instead of:* error (for a shift between real inventories). Also total variation distance and index of dissimilarity (in our own voice, until a source is read).

## 4. Air quality modeling and evaluation

### Models

<a id="chemical-transport-model"></a>**chemical transport model** (CTM): A model that simulates emissions, transport, chemistry and removal explicitly in time, driven by meteorology (WRF-Chem, GEOS-Chem, CMAQ). It is "considered state-of-the-science for air quality modeling", but costly to run.\
*Source:* [Thakrar et al. 2022][Thakrar2022Global]; [Tessum et al. 2017][Tessum2017InMAP].\
*Instead of:* atmospheric model (as a class name).

<a id="reduced-complexity-air-quality-model"></a>**reduced-complexity air quality model** (RCM): A model that estimates how emission changes alter ambient concentrations, at far lower cost than a CTM. The class includes gridded models such as InMAP and source-receptor models such as AP2, EASIUR, COBRA and ISRM ("other widely used reduced-complexity air quality models").\
*Source:* [Gilmore et al. 2019][Gilmore2019Intercomparison]; [Thakrar et al. 2022][Thakrar2022Global]; [Goodkind et al. 2019][Goodkind2019Fine].\
*Instead of:* reduced-form model (quote only when an author uses it), computationally inexpensive model, "replaces a CTM" (say "an alternative to").

<a id="inmap"></a>**InMAP, Global InMAP**: The Intervention Model for Air Pollution "estimates annual-average changes in primary and secondary fine particle (PM2.5) concentrations ... attributable to annual changes in precursor emissions", using "pre-processed physical and chemical information from the output of a state-of-the-science chemical transport model and a variable spatial resolution computational grid". Global InMAP is its global configuration, parameterized from GEOS-Chem, with ground-level cells from about 4 km in cities to 500 km in remote areas.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global].\
*Instead of:* calibrated InMAP (unless parameters were fitted).

<a id="source-receptor-matrix"></a>**source-receptor matrix**: Precomputed linear relationships between emissions at each source location (and release height) and concentrations or impacts at each receptor. ISRM is the InMAP Source-Receptor Matrix for the contiguous US, TM5-FASST a global source-receptor model.\
*Source:* [Goodkind et al. 2019][Goodkind2019Fine]; [Van Dingenen et al. 2018][VanDingenen2018TM5].\
*Instead of:* source-receptor tool (without naming the model), ISRM (for APHIAM's InMAP runs).

<a id="steady-state-solution"></a>**steady-state solution, convergence**: InMAP "iterates the model forward in time until the concentrations converge to a steady-state solution". A simulation is converged when that criterion is met.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP].\
*Instead of:* equilibrium.

<a id="grid-cell"></a>**grid cell, receptor**: InMAP's variable-resolution grid has its smallest ground-level cells where people live. A receptor is the location (in InMAP, a grid cell) where a concentration or impact is evaluated.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global].

### Concentrations and attribution

<a id="primary-and-secondary-pm2-5"></a>**primary and secondary PM2.5**: Primary PM2.5 is emitted directly. Secondary PM2.5 forms in the atmosphere as particulate sulfate (pSO4), nitrate (pNO3), ammonium (pNH4) and secondary organic aerosol (SOA). InMAP reports each component and their sum, TotalPM25. "Components" means these chemical components.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global]; [IPCC 2022a][IPCC2022Glossary] (primary and secondary pollutants).\
*Instead of:* total PM2.5 (unqualified) for TotalPM25 from part of the emissions.

<a id="pm2-5-precursors"></a>**PM2.5 precursors**: Gases "NH3, NOx, SO2, and VOCs—that react to form secondary PM2.5". With primary PM2.5 they are InMAP's five emitted species, but primary PM2.5 is not a precursor.\
*Source:* [Goodkind et al. 2019][Goodkind2019Fine]; [Tessum et al. 2017][Tessum2017InMAP].\
*Instead of:* precursor emissions (for a set including primary PM2.5): write "emissions of primary PM2.5 and its precursors".

<a id="marginal-damages"></a>**marginal damages, intake fraction**: Marginal damages are the health or monetized damage from one more tonne emitted at a location and release height. Intake fraction is "the fraction of emissions that are inhaled" (Goodkind et al., defining Bennett et al.'s term).\
*Source:* [Goodkind et al. 2019][Goodkind2019Fine]; [Gilmore et al. 2019][Gilmore2019Intercomparison]; [Bennett et al. 2002][Bennett2002Defining] (origin of the term, title only).

<a id="in-region-pm2-5"></a>**in-region PM2.5, total ambient PM2.5, transboundary PM2.5**: In-region PM2.5 is the PM2.5 that InMAP computes from the emissions the region's package supplies (for Korea, PM2.5 from domestic emissions). APHIAM's health step uses it as it is only when the region config has no bias correction (aphiam-M4). Total ambient PM2.5 also includes transboundary, natural and unmodeled PM2.5. Because InMAP's response is linearized around a chemical transport model simulation, a run with only the region's emissions approximates both the brute-force impact of those emissions and their contribution. Call the result in-region PM2.5, because "contribution" is kept for source apportionment.\
*Source:* [Clappier et al. 2017][Clappier2017Source]; [Thunis et al. 2019][Thunis2019Source]; [Tessum et al. 2017][Tessum2017InMAP]; [Bae et al. 2020][Bae2020Multiscale].\
*Instead of:* in-region contribution, "the region's own PM2.5", PM2.5 concentrations in Korea (for in-region PM2.5), total PM2.5 (unqualified), anthropogenic (in region-neutral text). Also contribution (for a sector's share of emissions: say share).

<a id="source-impact-vs-source-contribution"></a>**source impact vs source contribution, base case**: A source's impact is the concentration change from removing it, found by "performing and subtracting two simulations, one with and the second without a specific emission source". Its contribution is its share, found by source apportionment. "When the relationships between concentration and emissions are linear, impacts and contributions are equivalent concepts." The base case is the run with all emissions.\
*Source:* [Clappier et al. 2017][Clappier2017Source]; [Thunis et al. 2019][Thunis2019Source].\
*Instead of:* base case (for APHIAM's reference scenario).

<a id="background-concentration"></a>**background concentration**: "The concentration of a pollutant, generally in the absence of human sources" (BenMAP-CE). Transboundary anthropogenic PM2.5 is not background in this sense.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-3.\
*Instead of:* background (for transboundary PM2.5).

### Evaluation

<a id="model-evaluation"></a>**model evaluation, model performance evaluation** (MPE): Models "cannot be validated in the formal sense, but rather can be shown to have predictive and diagnostic value. The process whereby this value is demonstrated is called model evaluation." Operational evaluation "refers to generating statistics of the deviations between model estimates and observations, and comparing their magnitudes to some selected criteria". Dynamic evaluation tests the response to emission or meteorology changes, diagnostic evaluation tests processes, and probabilistic evaluation assesses confidence. For a model used to compare scenarios, dynamic evaluation is the one that bears on results.\
*Source:* [Dennis et al. 2010][Dennis2010Framework] §2; [US EPA 2009][USEPA2009Guidance], Box 5; [Simon et al. 2012][Simon2012Compilation]; [Oreskes et al. 1994][Oreskes1994Verification].\
*Instead of:* validation, validate and validated model (for comparing a model with observations). Also verification.

<a id="model-measurement-comparison"></a>**model-measurement comparison**: Comparing modeled concentrations with measurements at monitoring stations ("model-measurement comparisons were generated for Global InMAP and (separately) for the GEOS-Chem simulation"). It is what APHIAM's comparison step reports. While InMAP sees only the region's emissions, the comparison sets observed total PM2.5 against modeled in-region PM2.5. The residual then mixes model error with transboundary and natural PM2.5, so it shows the size of what InMAP leaves out, no benchmark applies, and it is not a model performance evaluation. For a run with every source the monitors see, the same statistics judged against benchmarks are an operational evaluation.\
*Source:* [Thakrar et al. 2022][Thakrar2022Global], Methods (evaluated with global emission inventories); [Tessum et al. 2017][Tessum2017InMAP]; [Dennis et al. 2010][Dennis2010Framework] §2.\
*Instead of:* comparison with monitor observations (as a name) and validation against monitors. Also evaluation and model performance evaluation (for a run with only the region's emissions).

<a id="model-to-model-comparison"></a>**model-to-model comparison**: Comparing an RCM with a CTM for the same emissions or emission changes, as opposed to comparing a model with measurements. InMAP's main evaluations are of this kind.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global].\
*Instead of:* validation against GEOS-Chem.

<a id="model-calibration"></a>**model calibration** (parameter estimation): "The process of adjusting model parameters within physically defensible ranges until the resulting predictions give the best possible fit to the observed data". A calibrated model must then be corroborated on data independent of the calibration data. Global InMAP run as released is not calibrated.\
*Source:* [US EPA 2009][USEPA2009Guidance] §3.4.2, §4.2.3.2.\
*Instead of:* calibrated InMAP (without a parameter fit), calibration (for comparing with monitors or for adding interpolated residuals).

<a id="evaluation-year"></a>**evaluation year, independent evaluation data**: The year whose observations a model run is compared with. Evidence of predictive skill needs data independent of anything fitted to them. A year in which emissions were calibrated to the inventory tests the model with inventory-level emissions, not the projected factors.\
*Source:* [US EPA 2009][USEPA2009Guidance] §5.1, §4.2.3.2.\
*Instead of:* validation year, base year (for the evaluation year).

<a id="observations"></a>**observations, measurement, observed annual mean**: Observations are measured ambient concentrations at monitoring stations ("measurements" in Thakrar et al.). Use "measurement" for one reported value, "observed annual mean" for the O of an evaluation. "Observed" is their adjective (observed vs modeled). Registered population, registered deaths and historical years are not observations.\
*Source:* [Thakrar et al. 2022][Thakrar2022Global]; [Dennis et al. 2010][Dennis2010Framework].\
*Instead of:* observation (for one hourly row), observed (for population or deaths), observed years (say historical years).\
*Note:* the health baseline's `population.csv` `source` values `observed` and `held_from_2024_observed` become `registered` and `held_from_2024_registered` in a release of nzk-health. APHIAM never reads the column, so `aphiam/health-baseline/1` keeps its version.

<a id="residual"></a>**residual**: Observed minus modeled (O - M) at the same place and time, the per-station quantity APHIAM interpolates. InMAP's papers map the opposite difference ("the difference between modeled and measured values"), so every residual column states its sign. "Residual = observed - predicted" as standard statistical usage is UNVERIFIED here.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global].\
*Instead of:* bias, monitor bias (for O - M).

<a id="evaluation-statistics"></a>**evaluation statistics**: With M modeled and O observed values over N pairs:

| Statistic | Definition | Sign and units |
|---|---|---|
| mean bias (MB) | (1/N) Σ (M - O) | positive = overprediction, in concentration units |
| normalized mean bias (NMB) | Σ(M - O) / Σ O × 100% | summed over all pairs |
| normalized mean error (NME) | Σ\|M - O\| / Σ O × 100% | no sign |
| mean fractional bias (MFB) | (2/N) Σ (M - O)/(M + O) | bounded ±200% |
| mean fractional error (MFE) | (2/N) Σ \|M - O\|/(M + O) | 0 to 200% |
| root-mean-square error (RMSE) | sqrt((1/N) Σ (M - O)²) | no sign |
| Pearson correlation (r) | linear association of M and O | say r or R², not "R" |

*Source:* [Huang et al. 2021][Huang2021Recommendations], Table 1; [Tessum et al. 2017][Tessum2017InMAP], Eqs. 21-25; [Simon et al. 2012][Simon2012Compilation].\
*Instead of:* mean bias (for mean O - M), percent bias (ambiguous), FB/FE (say the mean fractional forms).

<a id="performance-goals-and-criteria"></a>**performance goals and criteria** (benchmarks): Goals are "the level of accuracy that is considered to be close to the best a model can be expected to achieve", and criteria are "the level of accuracy that is considered to be acceptable". For PM2.5, Emery et al. set goals NMB < ±10%, NME < 35%, r > 0.70 and criteria NMB < ±30%, NME < 50%, r > 0.40 (as reported by Huang et al. 2021). Boylan and Russell's criteria are MFB ≤ ±60%, MFE ≤ 75% (as cited by Tessum et al. 2017). They apply only to a run with every source the monitors see.\
*Source:* [Emery et al. 2017][Emery2017Recommendations] (abstract only, values via Huang et al. 2021); [Huang et al. 2021][Huang2021Recommendations]; [Boylan and Russell 2006][Boylan2006PM] (via Tessum et al. 2017); [Kelly et al. 2019][Kelly2019Assessing]; [Thunis et al. 2012][Thunis2012Performance] (FAIRMODE, title only).\
*Instead of:* passes validation, acceptable (without naming the benchmark).

<a id="observation-model-data-fusion"></a>**observation-model data fusion**: Combining monitor observations with a model field to estimate a concentration surface. APHIAM interpolates residuals by inverse-distance weighting and adds them to the modeled field ("additive residual interpolation", our description). With a run that has only the region's emissions the result estimates total ambient PM2.5 near stations, not a corrected in-region PM2.5, and it never feeds the health step.\
*Source:* [Friberg et al. 2016][Friberg2016Method]; [Berrocal et al. 2010][Berrocal2010SpatioTemporal] (title only); [US EPA 2025b][USEPA2025BenMAP] §5.2.2.\
*Instead of:* bias correction, bias-corrected, corrected PM2.5 (for this surface, which is not the [bias correction](#bias-correction)).

<a id="bias-correction"></a>**bias correction, bias-corrected PM2.5**: A per-place term, taken from a base simulation and a best estimate of observed PM2.5, applied to every simulation so that differences between simulations stay the same. Polonik et al. "take the difference between the InMAP simulation that uses the unmodified inventory, and the WUSTL dataset, and use that difference as the correction for all InMAP output such that PM2.5 absolute differences between the simulations remain unchanged but baseline concentrations are better represented". APHIAM's correct step computes the term per InMAP cell, and its health step uses bias-corrected PM2.5 (aphiam-M4). The correction "incorporates missing nonanthropogenic emission sources as well as model biases", so with a run that has only the region's emissions, bias-corrected PM2.5 estimates total ambient PM2.5, not in-region PM2.5.\
*Source:* [Polonik et al. 2023][Polonik2023Air], Materials and Methods, "Bias Correction" (first quote), and Results (second quote).\
*Instead of:* satellite offset, corrected PM2.5 (unqualified). For the monitor residual surface, say observation-model data fusion.

<a id="inverse-distance-weighting"></a>**inverse-distance weighting** (IDW): Interpolation in which a value is a weighted average of nearby known values, with weights falling as an inverse power of distance (APHIAM: 8 nearest stations within 250 km, power 2).\
*Source:* [Shepard 1968][Shepard1968Interpolation] (the usual origin of IDW, title only and not checked in the text).\
*Instead of:* Voronoi neighbor averaging (a different BenMAP-CE method).

<a id="leave-one-out-cross-validation"></a>**leave-one-out cross-validation** (LOOCV): Each station is withheld in turn and predicted from the others. The RMSE of these held-out predictions measures the fused surface's out-of-sample error. ("Leave-one-out" as a standard term: UNVERIFIED in an air quality source.)\
*Source:* [Friberg et al. 2016][Friberg2016Method].\
*Instead of:* leave-one-out check, uncertainty (for the spread of neighboring residuals: say residual spread).

<a id="incommensurability"></a>**incommensurability, spatial representativeness**: Grid-cell output is a volume average while a monitor measures at a point, so the two are "in principle incommensurable". Stations dominated by a nearby source represent a smaller area than a cell. ("Spatial representativeness" as a monitoring term: UNVERIFIED.)\
*Source:* [Dennis et al. 2010][Dennis2010Framework].

<a id="population-weighted-evaluation-metrics"></a>**population-weighted evaluation metrics**: Evaluation statistics weighted by population so that errors where people live count more.\
*Source:* [Tessum et al. 2017][Tessum2017InMAP]; [Thakrar et al. 2022][Thakrar2022Global].

### Monitoring data

<a id="monitoring-station"></a>**monitoring station, monitor, site, monitoring network**: A station is "a single monitor, or a group of monitors, located at a particular site". A monitor is "an instrument, sampler, analyzer, or other device that measures ... atmospheric air pollutants". A site is "a geographic location". A network is "an organisational structure performing assessment of ambient air quality by measuring at one or more stations". Here a station is the place and its code, and a monitor is the instrument for one pollutant there, so one pollutant's hourly series and its annual mean at a station are a monitor series and a monitor annual mean (as in US EPA AQS, where a monitor is identified by site and parameter). Choosing which places to use is selecting stations, and a station's year of data is a station-year.\
*Source:* [40 CFR 58.1][CFR40Sec581]; [EU 2011][EU2011Decision850], Art. 2.\
*Instead of:* site (as a synonym for station) and monitor (for a station or its code). Also monitor-year, monitor-hour, monitor-month for a station's whole year, hour or month of data, which holds every pollutant measured there (say station-year, station-hour, station-month).\
*Note:* monitor-hour, monitor-day and monitor-month stay correct for one pollutant's hour, day or month at one station, which is a monitor's series (nzk-airquality's hourly rows).

<a id="station-type"></a>**station type, station area**: The EU classification: station type "in relation to predominant emission sources" (traffic, industrial, background) and area (urban, suburban, rural).\
*Source:* [Eionet: station classification][EionetStationClassification]; [Eionet: area classification][EionetAreaClassification]; [EU 2011][EU2011Decision850].\
*Instead of:* site type, site area (in new prose).\
*Note:* `aphiam/airquality-obs/2` renamed the published columns `monitor_id`, `site_type`, `site_area` and `site_type_source` and the manifest key `by_site_type` to `station_id`, `station_type`, `station_area`, `station_type_source` and `by_station_type`, and dropped `site_type_native`.

<a id="data-validation"></a>**data validation** (measurement QA): The monitoring organization's process "designed to ensure that reported values meet the quality goals of the environmental data operations". Values are invalidated only for cause. Software checks of a file against its schema are also called validation (input validation), but model-versus-observation comparison is not.\
*Source:* [US EPA 2017][USEPA2017QAHandbook] §17.3; [JSON Schema 2020-12][JSONSchema2020Validation].\
*Instead of:* validation (for model-observation comparison).

<a id="invalid-null-data"></a>**invalid (null) data, qualifier flag**: Invalid values are replaced with a null data code. A qualifier flag marks a value that "produced a numeric result but it is qualified in some respect", and the value is kept.\
*Source:* [US EPA 2017][USEPA2017QAHandbook] §17.3; [US EPA AQS qualifier codes][USEPAAQSQualifiers].\
*Instead of:* hard-invalid, soft-invalid.

<a id="quality-control-checks"></a>**quality-control checks** (measurements): Named by the QA Handbook's validation checks:

| Check | Meaning | Instead of |
|---|---|---|
| lack-of-change check | "data remaining the same for hours". Long runs suggest a stuck instrument. | flatline rule, reporting floor (say resolution floor) |
| rate-of-change check | "spikes in concentrations" and "a sudden drop in concentration", flagged but not masked | jump rule |
| range check | values outside plausible limits. A reading at the instrument's ceiling exceeds its upper measurement range (AQS EH). | extreme limits, impossible value |
| PM2.5-PM10 consistency check | the same station's PM10 and PM2.5 for the same hour, and PM2.5 > PM10 | co-located check ("collocated" means two instruments for the same parameter) |

*Source:* [US EPA 2017][USEPA2017QAHandbook] §17; [US EPA AQS qualifier codes][USEPAAQSQualifiers]; [40 CFR 50 App. N][CFR40Part50AppN] §1.0.

<a id="valid-annual-mean"></a>**valid annual mean, data completeness, data capture**: An annual mean reported only when completeness requirements are met. Under 40 CFR 50 Appendix N a year is complete when every quarter's data capture rate is at least 75%, and the annual mean is "a weighted arithmetic mean, based on quarterly means". Data capture is the share of scheduled samples that are valid.\
*Source:* [40 CFR 50 App. N][CFR40Part50AppN] §§1.0, 3.0, 4.1, 4.4.\
*Instead of:* EPA-style completeness, and "valid under Appendix N" (our rule follows its structure only).

<a id="sensitivity-annual-means"></a>**sensitivity annual means** (house term): Alternative annual means computed with a defined subset of data removed (dust days, unconfirmed spikes), reported beside the main annual mean, never replacing it.\
*Source:* [40 CFR 50 App. N][CFR40Part50AppN] §1.0(b) (exclusion of exceptional events, as an analogy).\
*Instead of:* companion means, variant.

<a id="exceptional-events"></a>**exceptional events**: Natural events whose effect on measurements may be flagged or excluded. US data carry informational or exclusion qualifiers for Asian dust (IB, RB).\
*Source:* [US EPA AQS qualifier codes][USEPAAQSQualifiers]; [40 CFR 50 App. N][CFR40Part50AppN].

## 5. Health impact assessment

<a id="health-impact-assessment"></a>**health impact assessment** (HIA): The step that turns a change in ambient air pollution into a change in health outcomes for an exposed population, using population data, baseline incidence rates and concentration-response functions. BenMAP-CE is software "that can be configured to conduct health impact assessments", and Peng's team calls it "a health impact assessment tool".\
*Source:* [Sacks et al. 2018][Sacks2018Environmental]; [Zhao et al. 2025][Zhao2025Rollbacks] §6; [Peng et al. 2020][Peng2020Critical].\
*Instead of:* health-impact assessment, health step (in prose about the method).

<a id="health-impact-function"></a>**health impact function** (HIF): The equation that "calculates the change in adverse health effects associated with a change in exposure to air pollution", built on a CRF, the population affected and the baseline incidence rate: dY = y0 × PAF × Pop, summed over admin units and age bands. APHIAM's HIFs have the BenMAP-CE form (for a log-linear CRF, see that entry). APHIAM reimplements them and does not run BenMAP-CE.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-6, Appendix C.4.\
*Instead of:* BenMAP-style, health impact function (for the whole HIA).

<a id="concentration-response-function"></a>**concentration-response function** (CRF): "A C-R function estimates the relationship between adverse health effects and ambient air pollution, and is used to derive health impact functions." In APHIAM a CRF is one parameter row (form, β or GEMM parameters, endpoint, ages, C0).\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-3, Appendix E; [West et al. 2013][West2013CoBenefits]; [Goodkind et al. 2019][Goodkind2019Fine].\
*Instead of:* dose-response function, risk function, C-R function.\
*Note:* GBD and the integrated exposure-response papers say exposure-response function (ERF) or relative risk function for GBD-type curves ([Burkart et al. 2022][Burkart2022Estimates], [Cohen et al. 2017][Cohen2017Estimates]). Use ERF only for those.

<a id="relative-risk"></a>**relative risk** (RR), **hazard ratio** (HR): RR: "the ratio of the risk of illness with a higher pollution level to the risk of illness with a lower pollution level". A cohort's HR, from a Cox proportional hazards model, is used as the RR per concentration increment.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-9, Appendix C.6; [Burnett et al. 2018][Burnett2018Global].\
*Instead of:* odds ratio.

<a id="concentration-response-coefficient"></a>**concentration-response coefficient** (β), **concentration increment**: β is the slope of a log-linear CRF per µg/m³, β = ln(HR)/increment: "The value of beta typically represents the percent change in a given adverse health impact per unit of pollution". The increment is the concentration change over which a study reports its HR (e.g. per 10 µg/m³).\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-3, Appendix E.\
*Instead of:* effect size (unqualified).

<a id="log-linear-crf"></a>**log-linear CRF**: Incidence rises exponentially with concentration, so dy = y0(1 - e^(-β·ΔPM)). A Cox model yields this form.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], Appendix C.4; [Burnett et al. 2018][Burnett2018Global].\
*Instead of:* linear CRF (unless linear in concentration).

<a id="global-exposure-mortality-model"></a>**Global Exposure Mortality Model** (GEMM): A "PM2.5-mortality hazard ratio function based only on cohort studies of outdoor air pollution": nonlinear and age-specific, evaluated at max(0, PM2.5 - 2.4 µg/m³), defined on total outdoor PM2.5. The NCD+LRI variant covers noncommunicable diseases plus lower respiratory infections.\
*Source:* [Burnett et al. 2018][Burnett2018Global].\
*Instead of:* IER (for GEMM).

<a id="integrated-exposure-response-function"></a>**integrated exposure-response function** (IER): GBD 2010-2015's function integrating risks from ambient air pollution, second-hand smoke, household fuel and smoking through equivalent PM2.5 doses. Listed so that IER and GEMM are not confused.\
*Source:* [Burnett et al. 2014][Burnett2014Integrated]; [Cohen et al. 2017][Cohen2017Estimates].

<a id="counterfactual-concentration"></a>**counterfactual concentration** (C0): The concentration below which a CRF assigns no excess risk, so the CRF is evaluated at max(0, C - C0): "cf representing the counterfactual PM2.5 concentration assuming no association below cf".\
*Source:* [Burnett et al. 2014][Burnett2014Integrated]; [Burnett et al. 2018][Burnett2018Global].\
*Instead of:* threshold, no-effect level, background concentration, TMREL.

<a id="theoretical-minimum-risk-exposure-level"></a>**theoretical minimum risk exposure level** (TMREL): GBD's "counterfactual level of exposure that would minimise health risk", for PM2.5 in GBD 2015 "a uniform distribution of 2.4-5.9 µg/m³". Not used by APHIAM.\
*Source:* [Brauer et al. 2024][Brauer2024Global]; [Murray et al. 2020][Murray2020Global]; [Cohen et al. 2017][Cohen2017Estimates].

<a id="lowest-measured-level"></a>**lowest measured level** (LML): The lowest PM2.5 concentration in the cohort behind a CRF. Below it the CRF is an extrapolation. BenMAP-CE writes "lowest measured level in epidemiological literature" and, for one study, "the lowest observed levels of PM2.5". Burnett et al. used as their counterfactual "the lowest observed concentration in any of the 41 cohorts". A blank value means unknown, never the counterfactual concentration.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 9-16 (footnote 33), p. E-4; [Burnett et al. 2018][Burnett2018Global], Results.\
*Instead of:* threshold, minimum observed (unqualified), lowest observed concentration (outside quotation).\
*Note:* the headword follows the column name `lowest_measured_ugm3`. BenMAP-CE's "lowest measured level" (footnote 33) describes the background concentration of a rollback tool, not a property of one CRF. That EPA defines the LML as a property of a CRF elsewhere is UNVERIFIED, and the LML is never a background or counterfactual concentration here.

<a id="population-attributable-fraction"></a>**population attributable fraction** (PAF): "The proportional change in health risk that would occur if exposure to a risk factor were reduced to the TMREL". For a CRF, PAF = 1 - 1/RR, which for the log-linear form is 1 - exp(-β·ΔC). Written open, as GBD 2019 and 2021 do.\
*Source:* [Brauer et al. 2024][Brauer2024Global]; [Burkart et al. 2022][Burkart2022Estimates]; [Burnett et al. 2018][Burnett2018Global].\
*Instead of:* attributable fraction, AF (bare).

<a id="exposure"></a>**exposure, population-weighted mean concentration**: The exposure input of the HIF: an area's mean concentration weighted by the people at each location ("Modeled or monitored ambient concentrations that have been weighted according to the number of people exposed"). APHIAM computes it per admin unit from InMAP cells. InMAP's whole-grid population-weighted PM2.5 is a different number and must be labeled so.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-9; [Cohen et al. 2017][Cohen2017Estimates]; [Zhao et al. 2025][Zhao2025Rollbacks] §6.\
*Instead of:* gridded exposure, exposure (for a grid-cell concentration), personal exposure.

<a id="exposure-metric"></a>**exposure metric**: The concentration statistic and averaging window over which a cohort assigned exposure (annual mean, 5-year or 36-month moving average), BenMAP-CE's "air quality metric". A CRF should be applied to concentrations averaged the same way, or the mismatch stated.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-2, p. 4-13.\
*Instead of:* exposure (for the averaging window).

<a id="long-term-exposure"></a>**long-term exposure**: Exposure averaged over a year or more, which cohort studies relate to mortality ("Mortality, Long Term, All Cause"). All our CRFs are long-term.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 2-4; [Burnett et al. 2018][Burnett2018Global].

<a id="health-endpoint"></a>**health endpoint**: The health outcome a CRF and a baseline rate refer to (all-cause, non-accidental, NCD+LRI mortality): "health effects (also known as health endpoints)". Reserved for this sense.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], pp. 1-2, 2-4.\
*Instead of:* endpoint (for a pathway's end state or an API address).

<a id="baseline-mortality-rate"></a>**baseline mortality rate** (y0): Deaths from the CRF's endpoint per person per year in an admin unit and age band, before any change in air quality ("Mb is the cause-specific baseline mortality rate"). It is observed mortality, so it includes deaths due to current pollution ("baseline incidence ... due to all causes including air pollution"), so it is not risk-deleted.\
*Source:* [Shindell et al. 2018][Shindell2018Quantified]; [US EPA 2025b][USEPA2025BenMAP], pp. 2-3, 2-6; [West et al. 2013][West2013CoBenefits].\
*Instead of:* death rate (except naming a statistics series), non-PM2.5 mortality rate, mortality (bare).

<a id="registered-deaths"></a>**registered deaths** (house term): Deaths from an endpoint registered by the statistics office for a unit, age band and year (vital statistics): the count behind the baseline mortality rate.\
*Source:* [Murray et al. 2020][Murray2020Global] ("the relevant outcome quantity").\
*Instead of:* observed deaths, recorded deaths, deaths (as the name of attributable deaths).

<a id="exposed-population"></a>**exposed population**: "The number of people affected by the air pollution reduction": the population of each admin unit within the CRF's age range. Name the source: the scenario's national population (from GCAM) split by the health baseline's shares, or the health baseline's own registered and projected counts.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 1-3, Table 4-9.\
*Instead of:* observed population (say registered population).

<a id="age-band"></a>**age band**: The age class in which population and baseline rates are given. BenMAP-CE gives each HIF a start and end age, GBD says age group.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], Table 4-9; [Murray et al. 2020][Murray2020Global].

<a id="health-baseline"></a>**health baseline**: The region's input dataset for the HIA: admin units, population by unit, age band and year, baseline mortality rates and, optionally, the region's CRFs (schema `aphiam/health-baseline/1`). The name echoes BenMAP-CE's "Health Baseline Incidence". Always "health baseline", never bare "baseline", which in IAM and BenMAP-CE usage means a scenario.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 1-3.\
*Instead of:* bundle, baseline bundle, baseline (bare).

<a id="pm2-5-attributable-deaths"></a>**PM2.5-attributable deaths**: Deaths from an endpoint attributed to PM2.5 above the counterfactual concentration: PAF × y0 × Pop, summed over admin units and age bands ("Attributable deaths ... were computed by multiplying population attributable fractions (PAFs) by the relevant outcome quantity"). In APHIAM they are attributable to in-region PM2.5, not to total PM2.5.\
*Source:* [Murray et al. 2020][Murray2020Global]; [Cohen et al. 2017][Cohen2017Estimates]; [Zhao et al. 2025][Zhao2025Rollbacks], Fig. 1.\
*Instead of:* PM2.5-related deaths, excess deaths, deaths (bare column name), mortality.

<a id="premature-deaths"></a>**premature deaths** (usage rule): The co-benefit literature's usual name: "premature deaths attributable to exposure to ambient particulate matter" ([Huang et al. 2025][Huang2025Substantial]), "avoided premature deaths" ([Vandyck et al. 2018][Vandyck2018Air]). Paper prose may use it when comparing with that literature. Tables, columns and figure labels say PM2.5-attributable deaths and avoided deaths, because no age or life-expectancy cut-off defines "premature" in our calculation.\
*Source:* [West et al. 2013][West2013CoBenefits]; [Shindell et al. 2018][Shindell2018Quantified].

<a id="avoided-deaths"></a>**avoided deaths**: The reduction in PM2.5-attributable deaths in a scenario relative to the reference scenario, same year and area: reference minus scenario, positive = fewer deaths ("global GHG mitigation avoids 0.5±0.2, 1.3±0.5, and 2.2±0.8 million premature deaths"). For a mitigation scenario these are its health co-benefits in deaths, and negative values are co-harms.\
*Source:* [West et al. 2013][West2013CoBenefits]; [Vandyck et al. 2018][Vandyck2018Air]; [US EPA 2025b][USEPA2025BenMAP], p. 1-4.\
*Instead of:* deaths avoided, lives saved, marginal attributable deaths.

<a id="attributable-burden-vs-health-benefits"></a>**attributable burden vs health benefits**: BenMAP-CE separates "What are the human health and economic benefits associated with a policy improving air quality?" from "What is the human health burden attributable to total air pollution levels?". Avoided deaths answer the first. Deaths attributable to in-region PM2.5 are not the region's PM2.5 burden.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 1-1; [Brauer et al. 2024][Brauer2024Global].\
*Instead of:* PM2.5 burden (for deaths from in-region PM2.5).

<a id="source-attribution-of-health-impacts"></a>**source attribution of health impacts**: Subtraction ("subtracting the estimated number of deaths with and without" a source) or proportional attribution (a share of total-PM2.5 deaths equal to the source's share of the concentration). With a nonlinear CRF they differ.\
*Source:* [Kodros et al. 2018][Kodros2018Quantifying].

<a id="air-quality-change"></a>**air quality change** (ΔPM): BenMAP-CE's HIF input: "the difference between the starting air pollution level (i.e., the baseline) and the air pollution level after some change ... (i.e., the control)". BenMAP-CE's baseline scenario is our reference scenario and its control scenario our policy scenario. In APHIAM the CRF is applied to each scenario's in-region PM2.5 above C0 (C - C0), not to the reference-minus-scenario change.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], pp. 1-3, 2-3, 2-4.\
*Instead of:* DeltaPM (for C - C0).

<a id="primary-crf"></a>**primary CRF, sensitivity CRF**: The primary CRF gives the central reported result. Sensitivity CRFs are alternative specifications, run to show how results depend on the function, as when Goodkind et al. "replace the base-case C-R" with another. The Peng team's own word for the central result is primary: "Our primary health outcome is premature mortality from long-term PM2.5 exposure, calculated using the log-linear exposure-response function from Krewski et al." APHIAM's primary CRF is that function. Krewski et al. 2009 has not been read, so cite it through Zhao et al. until it is. Who chose a CRF is provenance, not its role.\
*Source:* [Zhao et al. 2025][Zhao2025Rollbacks] §6; [Goodkind et al. 2019][Goodkind2019Fine]; [West et al. 2013][West2013CoBenefits].\
*Instead of:* primary (bare), main CRF, optional extras, peng_primary, primary sensitivity.\
*Note:* a CRF table's `specification_role` holds only `primary` or `sensitivity`. A sub-role (a lower bound, an age group, a policy benchmark) goes in `notes`.

<a id="95-confidence-interval-of-the-crf"></a>**95% confidence interval of the CRF**: Lower and upper estimates from the ends of the coefficient's 95% confidence interval (β ± 1.96σβ). They reflect CRF uncertainty only. For a difference between scenarios, the two ends are the difference evaluated at the low and high β, not lower and upper bounds, so label them by β.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], Appendix C.3.\
*Instead of:* uncertainty interval (for this range), confidence interval of deaths (without saying CRF only).

<a id="attributable-mortality-rate"></a>**attributable mortality rate, crude vs age-standardized**: Attributable (or avoided) deaths per 100,000 population. State the denominator. A crude rate divides by the actual population, and an age-standardized rate reweights to a standard population ("Age-standardised deaths per 100 000 people").\
*Source:* [Burnett et al. 2018][Burnett2018Global]; [Cohen et al. 2017][Cohen2017Estimates].\
*Instead of:* death rate (for the outcome), mortality rate (unqualified, for a crude attributable rate).

<a id="cumulative-attributable-or-avoided-deaths"></a>**cumulative attributable or avoided deaths**: Annual attributable (or avoided) deaths summed over every year of a stated period, as "Integrated over 2020 through 2100, the accelerated CO2 reduction scenarios would prevent 153±43 million premature deaths". This parallels IPCC's cumulative emissions, "The total amount of emissions released over a specified period". Results for model years in five-year time steps must be interpolated by a stated rule.\
*Source:* [Shindell et al. 2018][Shindell2018Quantified]; [IPCC 2022a][IPCC2022Glossary], p. 1799.\
*Instead of:* cumulative health impacts, cumulative outcomes (without quantity and period), total deaths.

<a id="constant-baseline-rates"></a>**constant baseline rates**: Future baseline mortality rates (and, beyond the official projection, population shares) held at their last available values: "These health assessments assume fixed population demographics and baseline mortality rates over time."\
*Source:* [Zhao et al. 2025][Zhao2025Rollbacks] §6; [Shindell et al. 2018][Shindell2018Quantified].

<a id="decomposition-analysis"></a>**decomposition analysis**: Attributing the change in attributable deaths between two years to population growth, population aging, baseline mortality rates and exposure, introduced one at a time: changes "due to changes in risk exposure, population growth, population age structure, and risk-deleted DALYs". Its effects are signed changes (later minus earlier, or scenario minus reference), the opposite sign of avoided deaths.\
*Source:* [Brauer et al. 2024][Brauer2024Global], Fig. 5; [Cohen et al. 2017][Cohen2017Estimates].\
*Instead of:* ageing, baseline (non-PM2.5) mortality rate.

<a id="effect-modification"></a>**effect modification**: Variation of the concentration-response relationship across groups or places, e.g. "effect modification by community deprivation, medical infrastructure, and greenness". One CRF applied to every unit models none.\
*Source:* [Byun et al. 2024][Byun2024LongTerm].

<a id="value-of-a-statistical-life"></a>**value of a statistical life** (VSL), **YLLs and DALYs**: VSL: "The monetary value that a group of people are willing to pay to slightly reduce the risk of premature death". Years of life lost (YLLs) and disability-adjusted life-years (DALYs) weight deaths by life expectancy lost. None is computed today.\
*Source:* [US EPA 2025b][USEPA2025BenMAP], p. 1-4; [Murray et al. 2020][Murray2020Global].\
*Instead of:* value of life, mortality cost (except quoting Peng and Ou), life-years saved.

## 6. Shared software vocabulary

These are house terms of the five repositories. Where a standard exists it is cited.

<a id="aphiam"></a>**APHIAM, modeling framework**: APHIAM is the region-neutral modeling framework that reads GCAM scenarios, runs the data packages a region config pins, Global InMAP and the HIA. The framework's four parts, named as the field names them, are energy system modeling, emissions processing, air quality modeling and health impact assessment.\
*Source:* [Huang et al. 2025][Huang2025Substantial]; [Peng et al. 2020][Peng2020Critical]; [Pfenninger et al. 2014][Pfenninger2014Energy].\
*Instead of:* driver (for APHIAM), modules (for the framework's parts), components (reserved for PM2.5 chemical components).

<a id="schema"></a>**schema**: An APHIAM schema is the agreed layout of the files one program writes and another reads (files, columns, names, units, meaning), identified as `aphiam/<name>/<N>`. Adding optional columns, files or manifest keys keeps N. Renaming or removing a required column, or changing its type, unit or meaning, makes a new version. A package's own table layout is qualified: canonical schema, reference-table schema.\
*Source:* house term; [JSON Schema 2020-12][JSONSchema2020Validation].\
*Instead of:* contract, handover contract, contract column (say required column), shape(s).

<a id="data-package"></a>**data package, provider, role**: A data package is a pip-installable package, pinned in a region config, that writes a region's data in a schema's layout for one role: emissions (`aphiam/emissions-bundle`), health (`aphiam/health-baseline`) or, optionally, air quality (`aphiam/airquality-obs`). In configuration the same thing is a provider (`providers:`). The air quality package is written open, like every "air quality" compound.\
*Source:* house term; [Data Package Standard v2][DataPackageStandardV2] (a "descriptor" describes a data package).\
*Instead of:* emissions module, health provider (in prose), region package and method package. Also validation (for the air quality role).

<a id="data-builder"></a>**data builder, user**: APHIAM's two audiences: users are GCAM modelers who run APHIAM on their scenarios, and data builders build a region's data packages and check them with `aphiam check-package`.\
*Instead of:* data provider (for a person).

<a id="region-config"></a>**region config, study region, GCAM region**: The region config is the YAML file that names a study region, the GCAM region and model years to read, the data package pinned for each role and the run's settings. Region, unqualified, is the study region, and the GCAM region is the model region whose output is read. A province is a first-level administrative division, not a region (the published names `admin_region` and `by_admin_region` keep "region" in that sense).\
*Source:* house term; [Gidden et al. 2019][Gidden2019Global] ("native model region").\
*Instead of:* region (for a province), regional (for provincial).

<a id="method"></a>**method**: A step's region-neutral implementation, APHIAM's own or pinned by it: reading GCAM output, Global InMAP, the HIF, the report. Contrast a data package, which is per region.\
*Instead of:* method package.

<a id="step"></a>**step, stage**: A step is one unit of processing run by its own command: APHIAM's six steps, named in code `activity`, `emissions`, `inmap`, `health`, `compare` (the comparison step) and `report`, or a package's processing steps. A stage is one of nzk-emissions' five research stages (audit, investigation, emission factors, spatial allocation, InMAP-ready emissions), each with one numbered document. It is a phase of the research, not a processing step. GCAM's five-year time steps are model periods, an unrelated sense.\
*Source:* [UNC-IE 2026][UNCIE2026SMOKE] §2.3 (processing steps).\
*Instead of:* piece, slot, chain of pieces and module. Also stage (for a processing step) and step (for one part of a calculation, as in "two-step allocation").

<a id="output"></a>**output, results, write and read**: An output is the folder a command writes: a `manifest.json` plus the files its schema names. A package writes its output and APHIAM reads it. In a run, intermediate outputs (activity, emissions, InMAP) may be removed, but results (health, model-measurement comparison, tables, figures, methods text) stay.\
*Instead of:* handover, hand over, handoff, deliverable, deliver ("delivered" is a GCAM goods name).

<a id="manifest"></a>**manifest, producer**: The JSON file at the top of every output that declares its schema and producer (the package, version and git commit that wrote it) and lists its files. APHIAM reads it first and refuses an output whose schema or commit does not match the pin. The Data Package Standard calls this a descriptor. A job's `emission_inputs.json` is its emission inputs file, not a manifest.\
*Source:* [Data Package Standard v2][DataPackageStandardV2].\
*Instead of:* manifest (for `emission_inputs.json`).

<a id="emissions-bundle"></a>**emissions bundle, job, emission inputs file**: The emissions bundle is the emissions package's whole output (`aphiam/emissions-bundle/2`): a manifest listing one job per scenario-year, each pointing at an emission inputs file that names two InMAP-ready emission files, plus other files APHIAM ignores. A job is the unit of work for one scenario-year: its manifest entry, the InMAP simulation APHIAM runs for it, and on a cluster one batch job.\
*Instead of:* bundle (for one scenario-year, for a sensitivity build or for the health baseline), bundles (for one output) and emission bundle. Also supplemental emissions (for the bundle's own ground-level grid file).

<a id="gcam-activity-tables"></a>**GCAM activity tables**: What APHIAM's activity step writes from the GCAM scenarios: one table per scenario of every technology's input and output flows by model year in GCAM's names and native units, plus population and, on request, GCAM's own non-CO2 emissions (`aphiam/gcam-activity/1`). "Activity" is the inventory sense (activity data).\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.2.\
*Instead of:* GCAM extract.

<a id="workspace"></a>**workspace**: The folder where a data package keeps its downloads and intermediate files, set by the environment variable the region config names.

<a id="reference-table"></a>**reference table** (house term): A tracked input table shipped in a package's `reference/` folder (nzk-emissions: `REFERENCE_DIR`), read and never written by its build. Always write "reference table", because bare "reference" means the reference scenario.\
*Instead of:* reference (alone, for these tables), reference year (say calibration year).

<a id="unit"></a>**unit, admin unit**: Bare "unit" is a unit of measurement (the `unit` column of every schema). An admin unit is the smallest area the health package reports (in Korea a district). Generating unit and reporting unit are power-plant terms (section 2).\
*Instead of:* unit (alone, for an admin unit), unit (for a dimension of a quantity), piece (for a cell-unit intersection: say intersection).

<a id="run"></a>**run, InMAP simulation, GCAM run**: An APHIAM run is one execution of a region's steps, written to a run folder and recorded in a run record. One InMAP job is an InMAP simulation. A GCAM run is one execution of GCAM, and what APHIAM reads from its output, per scenario, is a GCAM scenario.\
*Source:* [Thakrar et al. 2022][Thakrar2022Global] ("simulation").\
*Instead of:* InMAP run (noun, in prose), reference run (say the reference scenario's InMAP simulation), GCAM run (for a scenario's results).

<a id="comparison-step"></a>**comparison step, input validation**: APHIAM's comparison step makes the model-measurement comparison for one evaluation year and builds the fused surface (section 4). Its code name is `compare`, as are its output folder (`compare/`) and its configuration key (`compare:`). They were `validate`, `validation/` and `validation:` until 2026-12-10. It becomes an evaluation step only for a run with every source the monitors see. Validation, in the software sense, checks a file against its schema or rules (`check-package`, input checks).\
*Source:* [Thakrar et al. 2022][Thakrar2022Global]; [Dennis et al. 2010][Dennis2010Framework]; [JSON Schema 2020-12][JSONSchema2020Validation].\
*Instead of:* validation, validate and validation year (for the model comparison). Also evaluation step (for a run with only the region's emissions).

<a id="audit"></a>**audit, QC check, review**: The audit is nzk-emissions' stage 1, a diagnostic examination of how GCAM-KAIST stores and reports non-CO2 emissions. Routine checks of input data (duplicates, negatives, outliers) are QC checks, and so is a check of code and documents made by their own authors. Review is deciding a modeling choice once its options and tradeoffs are laid out, and a decision log records each choice as decided or open. Review is the project's nearest thing to QA.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.10.\
*Instead of:* audit (for QC checks or for review), review (for the authors' own check).

<a id="git-tag"></a>**git tag, release, pin**: A git tag names a commit: a release tag (vX.Y.Z) names a package release, and a paper-figures tag (paper-figures-YYYY-MM-DD) names the commit behind the paper's numbers. A region config pins each data package to a commit. The tag is a label, and the pin is the commit. A development run with `--allow-unpinned` says so in its run record.\
*Instead of:* tag (alone, for a git tag next to GCAM text), release tag (for a paper-figures tag), pinned tag, pinned version.

<a id="cluster"></a>**cluster**: Only a high-performance computing cluster on which InMAP simulations run as batch jobs.\
*Instead of:* cluster (for a model component or a sector grouping: say GCAM sector group).

<a id="optional-extra"></a>**optional extra, standalone build**: An optional extra is a named set of optional dependencies (`pkg[extra]`). Dependencies the build does not import go in extras so APHIAM's install stays light. The standalone build reads GCAM scenarios itself through APHIAM's reader, pinned in the `standalone` extra.\
*Source:* [PyPA][PyPAPyproject].\
*Instead of:* optional dependency group, standalone mode.

<a id="coupling-group"></a>**coupling group**: nzk-emissions' three groups of modules and scripts: 1 runs for APHIAM, 2 builds what APHIAM's run reads, 3 research only. Qualify at first use in any document that also discusses emission factor groups.\
*Instead of:* group (unqualified, beside emission factor groups), tier.

<a id="variant"></a>**variant**: An alternative version of a published set of GCAM input files kept beside the default (the `kepco` and `capss_only` variants of the CAPSS-based non-CO2 input files). Not a scenario, a factor set or a sensitivity case.\
*Instead of:* variant (for an emission factor set or a sensitivity annual mean).

<a id="diagnostics"></a>**diagnostics**: Files that check an output without being read by the next step (a bundle's diagnostics folder, or the diagnostics block of the comparison step's manifest).

<a id="partition"></a>**partition, inputs fingerprint, sidecar**: nzk-airquality rebuilds per partition (one year and pollutant), reused only when its step version and inputs fingerprint are unchanged. A sidecar is a small JSON file beside a table recording its producer, checksum and provenance.

<a id="synthetic-example"></a>**synthetic example, in development, command history**: The synthetic example is the made-up region APHIAM's app opens to show its screens, and its numbers mean nothing. A feature in development is shown grayed out and cannot run. The command history records every `aphiam` command with its outcome.\
*Instead of:* demo data (for the synthetic example), coming soon, run history (for the command history).

## 7. Korea-specific terms

Korea is APHIAM's working example. These terms name Korean institutions, data and the choices nzk-emissions, nzk-airquality and nzk-health make for Korea.

### Institutions and data sources

<a id="clean-air-policy-support-system"></a>**Clean Air Policy Support System** (CAPSS, 대기정책지원시스템): Korea's national air pollutant emission inventory system: "we developed a Korean Emissions Inventory System named the Clean Air Policy Support System (CAPSS). In CAPSS, emissions sources are classified into four levels" (Lee et al. 2011). NAIR "estimates annual emissions of the air pollutants CO, NOx, SOx, total suspended particulate (TSP), PM10, PM2.5, BC, VOCs, and NH3 via the Clean Air Policy Support System (CAPSS)" (Crippa et al. 2023, §2.3.5). Write "Korea's national air pollutant emission inventory (CAPSS)" until the official English title is checked (UNVERIFIED). Editions are named by inventory year (CAPSS 2021).\
*Source:* [Lee et al. 2011][Lee2011Korean]; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5; [NAIR][NAIRWebsite].\
*Instead of:* CAPSS-KU (HTAP's reanalyzed version, not ours).

<a id="capss-source-category-levels-1-4"></a>**CAPSS source category levels 1-4** (대/중/소/세분류): CAPSS classifies sources into four levels, and level 1 has 13 categories. Lee et al. call the scheme "Source Classification Category (SCC)", not EPA's Source Classification Code. CAPSS's sectors follow EMEP/CORINAIR.\
*Source:* [Lee et al. 2011][Lee2011Korean]; [UNC-IE 2026][UNCIE2026SMOKE], Glossary; [Crippa et al. 2023][Crippa2023HTAP].\
*Instead of:* SCC (for CAPSS), source class, first-level (say level-1).

<a id="capss-direct-and-indirect-methods"></a>**CAPSS direct and indirect methods**: "The direct method uses real-time air pollutant emissions released through stacks in industrial sites, whereas the indirect method (also called the emission factor method) utilizes emissions factors and activity data". Direct-method rows carry no fuel.\
*Source:* [Lee et al. 2011][Lee2011Korean] §2.2; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5.\
*Instead of:* stack-monitor rows, monitored stack rows, fuel-less rows (unqualified).

<a id="fugitive-dust"></a>**fugitive dust** (비산먼지): A CAPSS level-1 category of particulate matter from roads, construction and other open sources. It is not IPCC fugitive emissions.

<a id="nair"></a>**NAIR, NIER**: The National Air Emission Inventory and Research Center (NAIR, 국가미세먼지정보센터) compiles CAPSS and publishes its district files. The National Institute of Environmental Research (NIER) developed CAPSS and finalizes AirKorea's monitoring data.\
*Source:* [NAIR][NAIRWebsite]; [Lee et al. 2011][Lee2011Korean]; [Crippa et al. 2023][Crippa2023HTAP].\
*Instead of:* National Air Emission Information Center, NIER (as the publisher of current CAPSS editions).

<a id="cleansys"></a>**CleanSYS, TMS**: Korea's national CEMS network, run by the Korea Environment Corporation (K-eco): "a monitoring system that measures and manages the air pollutants emitted from stack in real time", also called the Stack Tele-Monitoring System (TMS). Name it once with all three names, then use CEMS for the measurement and CleanSYS for the published dataset.\
*Source:* [K-eco][KecoCleanSYS]; [CleanSYS portal][CleanSYSPortal]; [Park et al. 2023][Park2023Evaluation]; [Choi and Jo 2011][Choi2011Application] (title only).\
*Instead of:* TMS (unexpanded), stack-TMS, the continuous monitoring network.

<a id="kepco"></a>**KEPCO, generation subsidiaries, KHNP**: The Korea Electric Power Corporation group has "Subsidiary power generation companies (five thermal, one hydro & nuclear)": Korea East-West Power, Korea Western Power, Korea Southern Power, Korea South-East Power (KOEN) and Korea Midland Power (KOMIPO), plus Korea Hydro & Nuclear Power (KHNP). EIA's generic term is generation company. CEMS data are reported by the subsidiaries, not measured by KEPCO.\
*Source:* [KEPCO][KEPCOOverview]; [US EIA Glossary][EIAGlossary].\
*Instead of:* "KEPCO measures", GENCO (unverified).

<a id="independent-power-producers"></a>**independent power producers** (IPPs), **community energy systems**: "6 power generation companies, independent power producers, and community energy systems are producing electric power" (KEPCO). In CAPSS: private power plants (민간발전시설) and district heat (지역난방시설), beside public power plants (공공발전시설).\
*Source:* [KEPCO][KEPCOOverview]; [US EIA Glossary][EIAGlossary].\
*Instead of:* private generators.

<a id="kpx"></a>**KPX, EPSIS**: The Korea Power Exchange's Electric Power Statistics Information System (EPSIS, 전력통계정보시스템), the source of observed national generation by fuel.\
*Source:* [EPSIS][EPSISWebsite]; [KPX][KPXWebsite].

<a id="airkorea"></a>**AirKorea, final confirmed data** (최종확정자료): Korea's national air quality monitoring data service, operated by K-eco. NIER finalizes its hourly archive. Final confirmed data are distinct from provisional data (monthly-report statistics that may change during confirmation).\
*Source:* [AirKorea][AirKoreaWebsite]; [AirKorea final data][AirKoreaFinalData].\
*Instead of:* validated data (for NIER's finalization), finalized (without saying final confirmed).

<a id="airkorea-monitoring-station"></a>**AirKorea monitoring station** (측정소) **and network type** (망): An AirKorea station holds monitors for several pollutants. Its network label (urban, roadside, suburban, national background, port) maps onto station type and area.\
*Source:* [AirKorea stations][AirKoreaStations]; [EU 2011][EU2011Decision850].

<a id="asian-dust"></a>**Asian dust** (황사) **days**: Days on an official Asian dust list. Measurements on them can be excluded in a sensitivity annual mean, as exceptional events are elsewhere. The official list's publisher is UNVERIFIED here.\
*Source:* [US EPA AQS qualifier codes][USEPAAQSQualifiers] (IB/RB Asian Dust).\
*Instead of:* yellow dust, dust storm days (unless the list defines them so).

<a id="kosis"></a>**KOSIS, Statistics Korea** (KOSTAT): KOSIS is Korea's national statistics portal, the source of population and mortality. The data were published under Statistics Korea, and the portal now names the Ministry of Data and Statistics.\
*Source:* [KOSIS][KOSISWebsite].

<a id="basic-plan-for-long-term-electricity-supply-and-demand"></a>**Basic Plan for Long-Term Electricity Supply and Demand** (전력수급기본계획): The government's long-term electricity plan, source of planned coal-unit retirements. The revised 11th plan (2024-2038) was published as notice 2025-238. The English title is not from an official English page (UNVERIFIED).\
*Source:* [MOTIE 2025][MOTIE2025BasicPlan].\
*Instead of:* power plan (unqualified).

### Law and targets

<a id="framework-act-on-carbon-neutrality-and-green-growth-for-coping-with-climate-crisis"></a>**Framework Act on Carbon Neutrality and Green Growth for Coping with Climate Crisis, carbon neutrality**: Korea's climate law (Act No. 18469, as amended). It defines "carbon neutrality" as "a state where greenhouse gas emissions emitted, released, or leaked out into the atmosphere become net-zero as they are offset by greenhouse gas absorption elsewhere" (Art. 2), which covers all GHGs, and sets "carbon neutrality by 2050" (Art. 7). Use "carbon neutrality" only as the name of this target, glossed once as net-zero GHG emissions.\
*Source:* [Framework Act][KLRIFrameworkAct], Arts. 2, 7.\
*Instead of:* Carbon Neutral Green Growth Framework Act, and carbon neutrality as a synonym for IPCC CO2-only neutrality.

<a id="national-medium-and-long-term-greenhouse-gas-emission-reduction-target"></a>**national medium- and long-term greenhouse gas emission reduction target**: The Act's statutory interim target: "not less than 35 percent from the 2018 levels by 2030" (Art. 8(1)), and 2018 is its target base year. Distinct from the 2050 goal of Art. 7. Korea's 2030 and 2035 NDCs set further interim targets (40% by 2030, and 53-61% below 2018 net emissions by 2035. The NDC documents themselves are UNVERIFIED here.)\
*Source:* [Framework Act][KLRIFrameworkAct], Art. 8.\
*Instead of:* "written into Korean law" (name the instrument), long-term target (for the 2030 target).

### Administrative geography

<a id="province"></a>**province** (si-do, 시도): Korea's 17 first-level administrative divisions: the special city, metropolitan cities, the special self-governing city, provinces and special self-governing provinces ("City-province" level). "Province" covers the metropolitan cities and Sejong.\
*Source:* [Lee et al. 2011][Lee2011Korean] §2.1. ("si-do" as the official romanization: UNVERIFIED.)\
*Instead of:* region, regional.

<a id="district"></a>**district** (si-gun-gu, 시군구): Korea's municipal-level divisions: cities (si), counties (gun) and districts (gu). Two partitions are in use, so name the one meant: 250 si-gun-gu with non-autonomous gu separate (CAPSS units) and 229 districts with the 11 cities that have non-autonomous gu kept whole (KOSIS units). Joining them needs a crosswalk.\
*Source:* [Lee 2020][Lee2020Finding] (title: "Si-Gun-Gu Level"); [Lee et al. 2011][Lee2011Korean].\
*Instead of:* unit (for a district), district without its partition where joins happen.

<a id="administrative-division-codes"></a>**administrative division codes**: Three numbering systems name Korean provinces: ISO 3166-2:KR subdivision codes (KR-11 Seoul, KR-26 Busan), the Ministry of the Interior and Safety (MOIS) codes and Statistics Korea (KOSTAT) codes (Busan 21, Ulsan 26). State the system of every code. APHIAM's schemas prefix ids with the ISO 3166-1 alpha-3 country code (KOR-). The ISO code list itself is UNVERIFIED here.\
*Instead of:* a bare two-digit province code.

<a id="open-sea-unit"></a>**open-sea unit** (바다), **nearshore water**: CAPSS reports ship emissions beyond the districts under an open-sea unit, 바다. nzk-emissions gives water within 12 nautical miles of a district's land to that district and the rest of Korea's exclusive economic zone (EEZ) to 바다. UNCLOS measures the territorial sea "from baselines", not from land, so the nearshore zone approximates but is not the territorial sea.\
*Source:* [UNCLOS 1982][UNCLOS1982], Arts. 3, 55, 57.\
*Instead of:* territorial sea (for the land-measured 12 nmi zone).

### Scenarios and emission factors

<a id="gcam-kaist"></a>**GCAM-KAIST**: KAIST's Korea-focused version of GCAM, built on core GCAM. It is the source of scenario activity. Korea's main runs also take its own emissions, which nzk-emissions only allocates spatially, and nzk-emissions' factors applied to its activity are the check (nzk-emissions `docs/decisions.csv`, decision S5).

<a id="reference-scenario-ref-and-net-zero-scenario-nz-of-gcam-kaist"></a>**reference scenario (`ref`) and net-zero scenario (`nz`) of GCAM-KAIST**: The two GCAM-KAIST scenarios read today, labeled by their database names. Their policy content (what `ref` assumes, the gases, regions and target year of `nz`, and the socio-economic assumptions) is not yet documented. Until it is, call them the reference scenario and GCAM-KAIST's net-zero scenario, and write the labels in code font.\
*Instead of:* no policy, NZ scenario.

<a id="calibration-scenario"></a>**calibration scenario** (nzk-emissions): The scenario whose 2021 activity a factor table is calibrated on. In the build every scenario is calibrated on its own 2021 activity. The stage 3 diagnostics, the expected factor table and the historical-trend sensitivity run use one calibration scenario, `ref` by default. Independent of APHIAM's reference scenario.\
*Instead of:* base scenario, reference scenario (for this role).

<a id="implied-emission-factors-calibrated-to-capss-2021"></a>**implied emission factors calibrated to CAPSS 2021**: nzk-emissions' own emission factors: for each emission factor group, CAPSS 2021 emissions divided by the group's GCAM-KAIST 2021 activity, applied to every member technology's activity in every model year (`factor_method = capss_2021_calibrated`). They reproduce CAPSS 2021 by construction. The masses they give are the check beside Korea's main runs, which take GCAM-KAIST's own emissions, and they fill any pollutant GCAM-KAIST does not report (nzk-emissions `docs/decisions.csv`, decision S5).\
*Source:* [McDuffie et al. 2020][McDuffie2020Global]; [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 6.\
*Instead of:* CAPSS-calibrated group factor, calibrated factor and bottom-up factors. Also `calibrated` and `capss_calibrated` (as codes).

<a id="implied-emission-factors-calibrated-to-each-years-capss-edition"></a>**implied emission factors calibrated to each year's CAPSS edition** (house term): The factors behind nzk-emissions' non-CO2 input files for GCAM-KAIST. For each calibration year (2005, 2010, 2015, 2021) and emission factor group, the emissions in that year's own CAPSS edition are divided by the group's GCAM-KAIST activity in the same year, so each written year reproduces its edition by construction (row status `capss_edition_calibrated`). The arithmetic is GCAM's own: in each calibration year with input emissions, GCAM sets the coefficient to `mInputEmissions / emissDriver`, and GCAM-USA's factors "are calibrated in all historical years to the US National Emissions Inventory (NEI)". The alternative is the latest edition's recalculated time series, the one inventory guidance asks for: "Parties should apply any recalculations to every relevant year in the full time series". For CAPSS, "some inconsistencies exist in the time series because of the data and methodological changes over the period", so the change between two calibration years mixes real change with "the pattern of methodological refinements" (see [time-series consistency](#time-series-consistency)).\
*Source:* [GCAM core source][GCAMCoreSource], `nonco2_emissions.cpp`; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA]; [UNECE 2023][UNECE2023Reporting], Annex para. 33; [Crippa et al. 2023][Crippa2023HTAP] §2.3.5, pp. 2677-2678; [IPCC 2006][IPCC2006Guidelines], Vol. 1 Ch. 5 §5.1, p. 5.5.\
*Instead of:* `capss_calibrated` (as a code), and implied emission factors calibrated to CAPSS 2021 (for the 2005, 2010 and 2015 values).\
*Note:* A house term, because no source found names calibration to the same year's release as opposed to the latest release's time series. "Edition" is the field's word for one yearly publication of statistics that later publications revise: "the original edition of the national energy balance sheets" ([Hong et al. 2017][Hong2017Variations], p. 1229), "the edition (i.e. or year) in which the data point was published" ([Hoesly and Smith 2018][Hoesly2018Informing], p. 4). Emission inventories use other words for a release: "submission" in convention reporting ([UNECE 2023][UNECE2023Reporting]), "version" for CEDS and the US NEI. CAPSS-KU is "a historically reconstructed emissions inventory using the latest emission estimation method" ([Crippa et al. 2023][Crippa2023HTAP] §2.3.5), the kind of series the latest-edition alternative would use.

<a id="historical-trend-sensitivity-run"></a>**historical-trend sensitivity run** (house term): A sensitivity case whose emission factor multipliers continue the 2015-2021 decline of combustion and exhaust groups: each such group and pollutant whose factor fell by 5% or more gets that annual rate of decline in every scenario, with points at 2030, 2040 and 2050 and a floor of 0.25. Rises are not extrapolated, and every other group keeps its 2021 factor. The decline mixes real control progress with CAPSS's 2016 method revision, so nzk-emissions calls the suggested table "a starting point to edit, not a projection".\
*Instead of:* trend lever preset, sensitivity bundles.

<a id="kepco-emission-factors"></a>**KEPCO emission factors**: Output-based emission factors by fuel and technology from the generation subsidiaries' facility-reported CEMS data: for one fuel-technology class and year, the CEMS-based NOx, SOx and TSP mass of the reporting-unit months that pass the primary screening rule, divided by their generation (kg/MWh). The 2021 factors pool four subsidiaries, because Korea Midland Power publishes only its generation. Its stack emissions are public only as CleanSYS's annual total per site, which cannot pass the monthly primary screening rule and, at Boryeong and Jeju, cannot be split by fuel and technology (nzk-emissions-kepco `docs/factors.md`, decision kepco-K13). In IPCC terms the KEPCO factors are facility-based emission factors applied to national activity data (IPCC 2019 Eq. 2.2), here to GCAM-KAIST's technology output without CAPSS scaling. PM10 and PM2.5 are KEPCO's TSP times CAPSS's PM10/TSP and PM2.5/TSP ratios, and BC is that PM2.5 times CAPSS's BC fraction. Both are derived, not measured. Each method has one code (`factor_method`): `kepco_annual_ef` for NOx, SOx and TSP, `kepco_tsp_capss_size` for PM10 and PM2.5, `kepco_pm25_capss_bc` for BC. Today these are nzk-emissions' only uncalibrated emission factors (next entry).\
*Source:* [IPCC 2019][IPCC2019Refinement], Vol. 1 Ch. 2 Eq. 2.2; [US EPA 2024][USEPA2024eGRID] §3.1.3.3.\
*Instead of:* KEPCO plant factors, plant-level factors, measured plant factors, fleet factor, pure factors, "as measured" (for PM10, PM2.5 and BC). Also the five subsidiaries (for the 2021 factors), and `kepco_measured`, `kepco_size_split`, `kepco_bc_split` (as codes).

<a id="uncalibrated-emission-factor"></a>**uncalibrated emission factor** (house term): An emission factor that nzk-emissions applies to a technology's own activity as its named source gives it, with no calibration to CAPSS 2021: today the KEPCO emission factors for power (`gcam_kaist_ef_uncalibrated_factors.csv`, one row per `uncalibrated_id`). Each row names its source and basis. Their 2021 totals are compared with CAPSS as a check, never calibrated back to it. Technologies and pollutants without one keep the implied emission factor calibrated to CAPSS 2021. A house term, because no field term names this opposite of calibration to an inventory. "Uncalibrated" is not "uncontrolled" (see uncontrolled emission factor), and says nothing about control devices.\
*Instead of:* pure, pure factor (`pure_*` in identifiers).

<a id="fuel-technology-class"></a>**fuel-technology class** (house term): The set of KEPCO reporting units sharing a fuel and a generation technology (e.g. coal steam turbine, natural gas combined cycle), over which KEPCO emission factors are pooled. One year of it is a class-year. eGRID records the same attributes as primary fuel category and prime mover. Always written in full.\
*Source:* [US EPA 2024][USEPA2024eGRID].\
*Instead of:* cohort, cohort-year and KEPCO cohort (GCAM uses "cohort" for a vintage). Also query subset (for a filter in the query tool).

<a id="screening-rule"></a>**screening rule** (KEPCO): The documented rule deciding which reporting-unit months enter a KEPCO emission factor: the primary rule (`operational_primary`) and two sensitivity rules (`low_load_inclusive`, `conservative_quality`). Every rule drops pre-activity rows, duplicate months and months with missing, non-positive, negative or implausible values, high outlier factors or partial pollutant coverage. The primary rule also drops very-low-generation months (positive generation below a 1% capacity factor, or flagged `generation_very_low_nonzero`). The low-load-inclusive rule keeps them, and that is the only difference between the two. The conservative rule also drops months with generation far above nameplate, partial generation coverage, a generation mismatch between sources or a recent shift in pollutant level. IPCC 2019 asks that such methods be documented "along with FRD quality assessment results". The file and column word is "eligibility". This is the only "screen" in our documents.\
*Source:* [IPCC 2019][IPCC2019Refinement], Vol. 1 Ch. 2 §2.3.\
*Instead of:* specification, EF specification, data-quality rule (for the low-load cut).

<a id="kepco-monthly-generation-and-emissions-panel"></a>**KEPCO monthly generation and emissions panel**: One row per KEPCO reporting unit and month: generation as reported, installed capacity, CEMS-based NOx, SOx and TSP mass, plant location, plant opening date, unit retirement dates, fuel and technology. It is unit-based in CPED's sense, supplemented "with aggregated data where unit-based information is not available". Rows before a reporting unit's first reported activity are pre-activity rows (stored as `row_status = inactive_placeholder`, basis `before_first_reported_activity`), and every screening rule drops them.\
*Source:* [Liu et al. 2015][Liu2015High].\
*Instead of:* harmonized power plant dataset and plant panel. Also placeholder (for a pre-activity row).\
*Note:* the annual plant-level panel is a separate, older dataset that this panel replaces. Work on it is paused and its code is not public (nzk-emissions-kepco `docs/dataset.md`). Call it the annual plant-level panel.

<a id="kepco-annual-emission-factor-tables"></a>**KEPCO annual emission factor tables**: The annual tables of KEPCO emission factors by fuel, technology, year and screening rule (national and by province) that feed nzk-emissions' own factors and checks. The editable workbook adds sheets for MACRO, a power-sector model in development.\
*Instead of:* handoff, handoff tables, MACRO tables (for the general tables), soft-linked.

<a id="external-plausibility-check"></a>**external plausibility check** (KEPCO emission factors): Comparing KEPCO emission factors with published Korean and international values (nzk-emissions-kepco `docs/plausibility.md`, `make plausibility`). It is a QC check of the factors, not a validation and not a screen.\
*Source:* [IPCC 2006][IPCC2006Guidelines], Glossary p. G.10.\
*Instead of:* plausibility screen, external validation.

<a id="capss-based-non-co2-input-files"></a>**CAPSS-based non-CO2 input files** (GCAM-KAIST "tags"): GCAM add-on input files that set CAPSS-based calibration-year emissions (`input-emissions`) on Korea's host technologies in the calibration years 2005-2021, plus read-in coefficients for technologies with no calibration-year mass. They recalibrate GCAM-KAIST to CAPSS where CAPSS covers the source and keep GCAM's CEDS-based values elsewhere. Published in two variants (`kepco`, `capss_only`). In identifiers the stem is `nonco2` (`gcam_kaist_nonco2_*`). The same GCAM-KAIST run without the files is their check's comparison: say run without the files.\
*Source:* [GCAM v9.1 docs: Emissions][GCAMv91Emissions]; [GCAM v9.1 docs: GCAM-USA][GCAMv91USA].\
*Instead of:* CAPSS tags and air pollution cluster (for readers outside the GCAM team). Also `tag` in identifiers, and untagged run (say run without the files).

<a id="host-technology"></a>**host technology** (house term): In the CAPSS-based non-CO2 input files, the GCAM-KAIST technology whose emission object carries an emission factor group's calibration-year emissions. A technology is normally its own host. Power emissions are hosted on the `electricity` pass-through technologies, which take each `elec_*` technology's output. The population-scaled group is hosted on `urban processes / fire_exting` (`gcam_kaist_emission_objects.csv`). Booked technologies carry no mass of their own. Use the term only in documents about those files. Identifiers everywhere say emission object (`object_technology`, `emission_object`).\
*Instead of:* host (alone, outside those documents).

<a id="emission-factor-sets"></a>**emission factor sets** (2050 sensitivity): The alternative factors compared in the emission factor sensitivity of the 2050 net-zero comparison, one sector at a time and for NOx, SOx, VOCs and CO only. Each scenario keeps its own GCAM-KAIST activity. Power: GCAM-KAIST's own emissions, GCAM-KAIST's 2021 implied emission factor per MWh held constant, and KEPCO 2021 emission factors. Steel: GCAM-KAIST's own emissions, which are zero on hydrogen-based DRI and blast furnaces with CCS, and low and high gap-filled factors for those routes. Road transport: GCAM-KAIST's own emissions, zero on hybrid liquids vehicles, and a gap-filled factor (the same mode's liquids factor per unit of fuel).\
*Instead of:* variant, filled (alone), upper bound (for the high gap-filled set), complete factor assignment.

<a id="nzk-emissions-research-stages"></a>**nzk-emissions research stages**: 1 audit of GCAM-KAIST's non-CO2 emissions, 2 investigation (with a companion, the sector mapping check), 3 emission factors (with companions on the KEPCO factors and the CAPSS-based non-CO2 input files), 4 spatial allocation, and 5 InMAP-ready emissions.\
*Instead of:* emission-factor inventory (for stage 3).

<a id="sector-mapping-check"></a>**sector mapping check** (house term): nzk-emissions' stage 2 check of the two mappings upstream of GCAM-KAIST's non-CO2 emissions: how CEDS maps CAPSS onto its sectors and scales its Korean estimates to it, and how GCAM's data system maps CEDS sectors onto GCAM sectors and technologies. Its notes are not public. A QC check.\
*Source:* [Hoesly et al. 2018][Hoesly2018Historical], Eq. 3; [IPCC 2006][IPCC2006Guidelines], Glossary p. G.10.\
*Instead of:* mapping check (unqualified).

<a id="korean-crfs"></a>**Korean CRFs**: The region's own CRFs in nzk-health, all sensitivity CRFs. Three come from Korean cohort studies (Byun et al. 2024 for non-accidental mortality, ages 30+, 5-year moving average, Kim et al. 2020 for all-cause, adults, and Lim et al. 2020 for ages 65+, 36-month moving average). The fourth is not a Korean cohort estimate. It is the WHO HRAPIE / Hoek et al. 2013 all-cause coefficient (6.2% per 10 µg/m³), which Hoek et al. report for all-cause mortality: "The random effects summary estimate for the percent excess risk per 10 μg/m3 PM2.5 for all-cause mortality was 6.2%" (95% CI 4.1-8.4%). Kim et al. 2025 use it in Korean policy HIA, but not for all-cause deaths. Their Table 2 lists it as "Other", "Adult", 0.006015, from "WHO HRAPIE" and Hoek et al. 2013, beside a separate cardiovascular coefficient (0.01133, Pope et al. 2002), so there it covers adult deaths from causes other than cardiovascular disease. Its `crf_id`, `hoek_2013_hrapie_all_cause`, names the coefficient's origin and Hoek et al.'s endpoint. In Kim et al. 2025, GUIDE names the emissions model, not a CRF.\
*Source:* [Byun et al. 2024][Byun2024LongTerm]; [Kim et al. 2020][Kim2020LongTerm]; [Lim et al. 2020][Lim2020LongTerm]; [Hoek et al. 2013][Hoek2013LongTerm], section "PM2.5 and all-cause and cardiovascular mortality"; [Kim et al. 2025][Kim2025Analysis], Table 2.\
*Instead of:* Korean cohort CRFs (for all four), Korean GUIDE (as a CRF name), optional extras.

<a id="coal-ranks"></a>**coal ranks, B-C oil**: Bituminous (유연탄) and anthracite (무연탄) coal, as AP-42 and HTAP name them. B-C oil is Korea's heavy fuel oil (its equivalence to AP-42's residual oil is UNVERIFIED).\
*Source:* [US EPA 1998][USEPA1998AP42]; [Crippa et al. 2023][Crippa2023HTAP].

<a id="kepco-coal-class"></a>**KEPCO coal class**: KEPCO's conventional coal class is defined by its prime mover (steam turbine). Boiler type is not recorded and may include circulating fluidized bed units. It maps to GCAM's `coal (conv pul)`.\
*Instead of:* pulverized coal (for the class).

## References

Sources whose wording this glossary borrows. Every DOI was checked on Crossref on 2026-11-16 (the EEA DOI resolves through doi.org only). Each reference ends with what the review read: **full text** (the cited sections, entries or pages were opened), **abstract only**, **title only** (Crossref metadata or a page title), or **via citing source** (the wording comes from the source named). A title-only source supports the name it carries, not a method or a number. BibTeX keys (in brackets) match `glossary.bib`, which needs a style that prints `doi` and `url` (see its header).

- 40 CFR 51.50. Air Emissions Reporting Requirements: definitions (oxides of nitrogen; particulate matter). eCFR, version 2025-01-01. https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-51/subpart-A/section-51.50 Read: full text. `[CFR40Sec5150]`
- 40 CFR 58.1. Ambient Air Quality Surveillance: definitions. eCFR. https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-58/subpart-A/section-58.1 Read: full text. `[CFR40Sec581]`
- 40 CFR Part 50, Appendix N. Interpretation of the National Ambient Air Quality Standards for PM2.5. eCFR. https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-50/appendix-Appendix%20N%20to%20Part%2050 Read: full text. `[CFR40Part50AppN]`
- AirKorea (NIER). *최종확정 측정자료 조회* (final confirmed measurement data). Accessed 2026-11-15. https://www.airkorea.or.kr/web/last_amb_hour_data?pMENU_NO=123 Read: full text. `[AirKoreaFinalData]`
- AirKorea. *측정소 정보* (station information). Accessed 2026-11-15. https://www.airkorea.or.kr/web/stationInfo?pMENU_NO=93 Read: full text. `[AirKoreaStations]`
- AirKorea. English website (Korea Environment Corporation). Accessed 2026-11-15. https://www.airkorea.or.kr/eng Read: title only (page title and footer). `[AirKoreaWebsite]`
- Bae, M., Kim, B.-U., Kim, H. C., and Kim, S. (2020). A Multiscale Tiered Approach to Quantify Contributions: A Case Study of PM2.5 in South Korea During 2010–2017. *Atmosphere* 11(2): 141. https://doi.org/10.3390/atmos11020141 Read: abstract only. `[Bae2020Multiscale]`
- Bennett, D. H., McKone, T. E., Evans, J. S., Nazaroff, W. W., Margni, M. D., Jolliet, O., et al. (2002). Defining Intake Fraction. *Environmental Science & Technology* 36(9): 206A-211A. https://doi.org/10.1021/es0222770 Read: title only. `[Bennett2002Defining]`
- Berrocal, V. J., Gelfand, A. E., and Holland, D. M. (2010). A Spatio-Temporal Downscaler for Output From Numerical Models. *Journal of Agricultural, Biological, and Environmental Statistics* 15(2): 176-197. https://doi.org/10.1007/s13253-009-0004-z Read: title only. `[Berrocal2010SpatioTemporal]`
- Boylan, J. W., and Russell, A. G. (2006). PM and light extinction model performance metrics, goals, and criteria for three-dimensional air quality models. *Atmospheric Environment* 40(26): 4946-4959. https://doi.org/10.1016/j.atmosenv.2005.09.087 Read: via citing source (Tessum et al. 2017). `[Boylan2006PM]`
- Brauer, M., Roth, G. A., Aravkin, A. Y., Zheng, P., Abate, K. H., Abate, Y. H., et al. (2024). Global burden and strength of evidence for 88 risk factors in 204 countries and 811 subnational locations, 1990–2021: a systematic analysis for the Global Burden of Disease Study 2021. *The Lancet* 403(10440): 2162-2203. https://doi.org/10.1016/s0140-6736(24)00933-4 Read: full text. `[Brauer2024Global]`
- Burkart, K., Causey, K., Cohen, A. J., Wozniak, S. S., Salvi, D. D., Abbafati, C., et al. (2022). Estimates, trends, and drivers of the global burden of type 2 diabetes attributable to PM2·5 air pollution, 1990–2019: an analysis of data from the Global Burden of Disease Study 2019. *The Lancet Planetary Health* 6(7): e586-e600. https://doi.org/10.1016/s2542-5196(22)00122-x Read: full text. `[Burkart2022Estimates]`
- Burnett, R. T., Pope, C. A., Ezzati, M., Olives, C., Lim, S. S., Mehta, S., et al. (2014). An Integrated Risk Function for Estimating the Global Burden of Disease Attributable to Ambient Fine Particulate Matter Exposure. *Environmental Health Perspectives* 122(4): 397-403. https://doi.org/10.1289/ehp.1307049 Read: full text. `[Burnett2014Integrated]`
- Burnett, R., Chen, H., Szyszkowicz, M., Fann, N., Hubbell, B., Pope, C. A., et al. (2018). Global estimates of mortality associated with long-term exposure to outdoor fine particulate matter. *Proceedings of the National Academy of Sciences* 115(38): 9592-9597. https://doi.org/10.1073/pnas.1803222115 Read: full text. `[Burnett2018Global]`
- Byun, G., Kim, S., Choi, Y., Kim, A., AiMS-CREATE Team, Lee, J.-T., et al. (2024). Long-term exposure to PM2.5 and mortality in a national cohort in South Korea: effect modification by community deprivation, medical infrastructure, and greenness. *BMC Public Health* 24(1): 1266. https://doi.org/10.1186/s12889-024-18752-y Read: abstract only. `[Byun2024LongTerm]`
- Calvin, K., Patel, P., Clarke, L., Asrar, G., Bond-Lamberty, B., Cui, R. Y., et al. (2019). GCAM v5.1: representing the linkages between energy, water, land, climate, and economic systems. *Geoscientific Model Development* 12(2): 677-698. https://doi.org/10.5194/gmd-12-677-2019 Read: full text. `[Calvin2019GCAM]`
- Choi, I.-H., and Jo, W.-K. (2011). Application of Stack Emissions Data from Tele-Monitoring Systems for Characterization of Industrial Emissions of Air Pollutants. *Aerosol and Air Quality Research* 11(4): 412-418. https://doi.org/10.4209/aaqr.2011.03.0020 Read: title only. `[Choi2011Application]`
- Clappier, A., Belis, C. A., Pernigotti, D., and Thunis, P. (2017). Source apportionment and sensitivity analysis: two methodologies with two different purposes. *Geoscientific Model Development* 10(11): 4245-4256. https://doi.org/10.5194/gmd-10-4245-2017 Read: full text. `[Clappier2017Source]`
- Cohen, A. J., Brauer, M., Burnett, R., Anderson, H. R., Frostad, J., Estep, K., et al. (2017). Estimates and 25-year trends of the global burden of disease attributable to ambient air pollution: an analysis of data from the Global Burden of Diseases Study 2015. *The Lancet* 389(10082): 1907-1918. https://doi.org/10.1016/s0140-6736(17)30505-6 Read: full text. `[Cohen2017Estimates]`
- Crippa, M., Guizzardi, D., Butler, T., Keating, T., Wu, R., Kaminski, J., et al. (2023). The HTAP_v3 emission mosaic: merging regional and global monthly emissions (2000–2018) to support air quality modelling and policies. *Earth System Science Data* 15(6): 2667-2694. https://doi.org/10.5194/essd-15-2667-2023 Read: full text. `[Crippa2023HTAP]`
- Crippa, M., Guizzardi, D., Muntean, M., Schaaf, E., Dentener, F., van Aardenne, J. A., et al. (2018). Gridded emissions of air pollutants for the period 1970–2012 within EDGAR v4.3.2. *Earth System Science Data* 10(4): 1987-2013. https://doi.org/10.5194/essd-10-1987-2018 Read: full text. `[Crippa2018Gridded]`
- Crossref (2017). *Crossref Display Guidelines*. https://doi.org/10.13003/5jchdy Read: full text. `[Crossref2017Display]`
- Cui, R. Y., Hultman, N., Edwards, M. R., He, L., Sen, A., Surana, K., et al. (2019). Quantifying operational lifetimes for coal power plants under the Paris goals. *Nature Communications* 10(1): 4759. https://doi.org/10.1038/s41467-019-12618-3 Read: full text. `[Cui2019Quantifying]`
- Dennis, R., Fox, T., Fuentes, M., Gilliland, A., Hanna, S., Hogrefe, C., et al. (2010). A framework for evaluating regional-scale numerical photochemical modeling systems. *Environmental Fluid Mechanics* 10(4): 471-489. https://doi.org/10.1007/s10652-009-9163-2 Read: full text. `[Dennis2010Framework]`
- EEA (2023). *EMEP/EEA air pollutant emission inventory guidebook 2023*. EEA Report 06/2023. European Environment Agency, Copenhagen. Part A chapters 6, 7 and 8, and Chapter 1. https://doi.org/10.2800/795737 (the DOI is registered outside Crossref and resolves through doi.org). https://www.eea.europa.eu/en/analysis/publications/emep-eea-guidebook-2023 Read: full text. `[EEA2023Guidebook]`
- Eionet Data Dictionary. *Air Quality Directive vocabulary: Area Classification*. Accessed 2026-11-15. http://dd.eionet.europa.eu/vocabulary/aq/areaclassification/ Read: full text. `[EionetAreaClassification]`
- Eionet Data Dictionary. *Air Quality Directive vocabulary: Station Classification*. Accessed 2026-11-15. http://dd.eionet.europa.eu/vocabulary/aq/stationclassification/ Read: full text. `[EionetStationClassification]`
- Emery, C., Liu, Z., Russell, A. G., Odman, M. T., Yarwood, G., and Kumar, N. (2017). Recommendations on statistics and benchmarks to assess photochemical model performance. *Journal of the Air & Waste Management Association* 67(5): 582-598. https://doi.org/10.1080/10962247.2016.1265027 Read: abstract only (benchmark values via Huang et al. 2021). `[Emery2017Recommendations]`
- European Commission (2011). Commission Implementing Decision 2011/850/EU laying down rules for Directives 2004/107/EC and 2008/50/EC as regards the reciprocal exchange of information and reporting on ambient air quality. https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32011D0850 Read: full text. `[EU2011Decision850]`
- Friberg, M. D., Zhai, X., Holmes, H. A., Chang, H. H., Strickland, M. J., Sarnat, S. E., et al. (2016). Method for Fusing Observational Data and Chemical Transport Model Simulations To Estimate Spatiotemporally Resolved Ambient Air Pollution. *Environmental Science & Technology* 50(7): 3695-3705. https://doi.org/10.1021/acs.est.5b05134 Read: abstract only. `[Friberg2016Method]`
- Frictionless Data. *Data Package Standard v2: Data Package*. Accessed 2026-11. https://datapackage.org/standard/data-package/ Read: full text. `[DataPackageStandardV2]`
- Gidden, M. J., Fujimori, S., van den Berg, M., Klein, D., Smith, S. J., van Vuuren, D. P., et al. (2018). A methodology and implementation of automated emissions harmonization for use in Integrated Assessment Models. *Environmental Modelling & Software* 105: 187-200. https://doi.org/10.1016/j.envsoft.2018.04.002 Read: full text. `[Gidden2018Methodology]`
- Gidden, M. J., Riahi, K., Smith, S. J., Fujimori, S., Luderer, G., Kriegler, E., et al. (2019). Global emissions pathways under different socioeconomic scenarios for use in CMIP6: a dataset of harmonized emissions trajectories through the end of the century. *Geoscientific Model Development* 12(4): 1443-1475. https://doi.org/10.5194/gmd-12-1443-2019 Read: full text. `[Gidden2019Global]`
- Gilmore, E. A., Heo, J., Muller, N. Z., Tessum, C. W., Hill, J. D., Marshall, J. D., et al. (2019). An inter-comparison of the social costs of air quality from reduced-complexity models. *Environmental Research Letters* 14(7): 074016. https://doi.org/10.1088/1748-9326/ab1ab5 Read: full text. `[Gilmore2019Intercomparison]`
- Goodkind, A. L., Tessum, C. W., Coggins, J. S., Hill, J. D., and Marshall, J. D. (2019). Fine-scale damage estimates of particulate matter air pollution reveal opportunities for location-specific mitigation of emissions. *Proceedings of the National Academy of Sciences* 116(18): 8775-8780. https://doi.org/10.1073/pnas.1816102116 Read: full text. `[Goodkind2019Fine]`
- Hoek, G., Krishnan, R. M., Beelen, R., Peters, A., Ostro, B., Brunekreef, B., et al. (2013). Long-term air pollution exposure and cardio- respiratory mortality: a review. *Environmental Health* 12(1): 43. https://doi.org/10.1186/1476-069x-12-43 Read: full text. `[Hoek2013LongTerm]`
- Hoesly, R. M., Smith, S. J., Feng, L., Klimont, Z., Janssens-Maenhout, G., Pitkanen, T., et al. (2018). Historical (1750–2014) anthropogenic emissions of reactive gases and aerosols from the Community Emissions Data System (CEDS). *Geoscientific Model Development* 11(1): 369-408. https://doi.org/10.5194/gmd-11-369-2018 Read: full text. `[Hoesly2018Historical]`
- Hoesly, R. M., and Smith, S. J. (2018). Informing energy consumption uncertainty: an analysis of energy data revisions. *Environmental Research Letters* 13(12): 124023. https://doi.org/10.1088/1748-9326/aaebc3 Read: full text (abstract, §2). `[Hoesly2018Informing]`
- Hong, C., Zhang, Q., He, K., Guan, D., Li, M., Liu, F., and Zheng, B. (2017). Variations of China's emission estimates: response to uncertainties in energy statistics. *Atmospheric Chemistry and Physics* 17(2): 1227-1239. https://doi.org/10.5194/acp-17-1227-2017 Read: full text (§2.1). `[Hong2017Variations]`
- Huang, L., Zhu, Y., Zhai, H., Xue, S., Zhu, T., Shao, Y., et al. (2021). Recommendations on benchmarks for numerical air quality model applications in China – Part 1: PM 2.5 and chemical species. *Atmospheric Chemistry and Physics* 21(4): 2725-2743. https://doi.org/10.5194/acp-21-2725-2021 Read: full text. `[Huang2021Recommendations]`
- Huang, X., Peng, W., Zhao, A., Ou, Y., Kennedy, S., Iyer, G., et al. (2025). Substantial air quality and health co-benefits from combined federal and subnational climate actions in the United States. *One Earth* 8(3): 101232. https://doi.org/10.1016/j.oneear.2025.101232 Read: abstract only. `[Huang2025Substantial]`
- Huang, X., Srikrishnan, V., Lamontagne, J., Keller, K., and Peng, W. (2023). Effects of global climate mitigation on regional air quality and health. *Nature Sustainability* 6(9): 1054-1066. https://doi.org/10.1038/s41893-023-01133-5 Read: abstract only. `[Huang2023Effects]`
- IPCC (2006). *2006 IPCC Guidelines for National Greenhouse Gas Inventories*. Eggleston, H. S., Buendia, L., Miwa, K., Ngara, T., Tanabe, K. (eds). IGES, Japan. Volume 1 chapters 1, 2, 5, 6 and 8, Volume 2 chapters 1 and 3, and the Glossary. https://www.ipcc-nggip.iges.or.jp/public/2006gl/ Read: full text. `[IPCC2006Guidelines]`
- IPCC (2019). *2019 Refinement to the 2006 IPCC Guidelines for National Greenhouse Gas Inventories*. Calvo Buendia, E., Tanabe, K., Kranjc, A., et al. (eds). IPCC, Switzerland. Volume 1 chapters 1 and 2. https://www.ipcc-nggip.iges.or.jp/public/2019rf/ Read: full text. `[IPCC2019Refinement]`
- IPCC (2022a). Annex I: Glossary. In *Climate Change 2022: Mitigation of Climate Change. Contribution of Working Group III to the Sixth Assessment Report of the Intergovernmental Panel on Climate Change*, pp. 1793-1820. Cambridge University Press (published 2023). https://doi.org/10.1017/9781009157926.020 Read: full text. `[IPCC2022Glossary]`
- IPCC (2022b). Summary for Policymakers. In *Climate Change 2022: Mitigation of Climate Change. Contribution of Working Group III to the Sixth Assessment Report of the Intergovernmental Panel on Climate Change*, pp. 3-48. Cambridge University Press (published 2023). https://doi.org/10.1017/9781009157926.001 Read: full text. `[IPCC2022SPM]`
- IPCC Task Force on National Greenhouse Gas Inventories. *IPCC Emission Factor Database (EFDB)*. Accessed 2026-11-15. https://www.ipcc-nggip.iges.or.jp/EFDB/main.php Read: full text. `[IPCCEFDB]`
- JGCRI. *CEDS* code: emissions_scaling_functions.R, GitHub repository, master branch. Accessed 2026-11. https://github.com/JGCRI/CEDS/blob/master/code/parameters/emissions_scaling_functions.R Read: full text. `[CEDSCodeScaling]`
- JGCRI. *GCAM v9.1 Documentation: Emissions*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/emissions.html Read: full text. `[GCAMv91Emissions]`
- JGCRI. *GCAM v9.1 Documentation: Energy Technologies*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/en_technologies.html Read: full text. `[GCAMv91Technologies]`
- JGCRI. *GCAM v9.1 Documentation: GCAM-USA*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/gcam-usa.html Read: full text. `[GCAMv91USA]`
- JGCRI. *GCAM v9.1 Documentation: Model Overview*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/overview.html Read: full text. `[GCAMv91Overview]`
- JGCRI. *GCAM v9.1 Documentation: Supply of Energy*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/supply_energy.html Read: full text. `[GCAMv91Supply]`
- JGCRI. *GCAM v9.1 Documentation: User Guide*. Accessed 2026-11. https://jgcri.github.io/gcam-doc/user-guide.html Read: full text. `[GCAMv91UserGuide]`
- JGCRI. *gcam-core* source code (cvs/objects/emissions/source/nonco2_emissions.cpp), GitHub repository, master branch. Accessed 2026-11. https://github.com/JGCRI/gcam-core Read: full text. `[GCAMCoreSource]`
- JGCRI. *gcamdata* R/constants.R (model time periods), in gcam-core, master branch. Accessed 2026-11. https://raw.githubusercontent.com/JGCRI/gcam-core/master/input/gcamdata/R/constants.R Read: full text. `[GCAMDataConstants]`
- JSON Schema (2020). *JSON Schema Validation: A Vocabulary for Structural Validation of JSON*, draft 2020-12. https://json-schema.org/draft/2020-12/json-schema-validation Read: abstract only. `[JSONSchema2020Validation]`
- Kelly, J. T., Koplitz, S. N., Baker, K. R., Holder, A. L., Pye, H. O., Murphy, B. N., et al. (2019). Assessing PM2.5 model performance for the conterminous U.S. with comparison to model performance statistics from 2007-2015. *Atmospheric Environment* 214: 116872. https://doi.org/10.1016/j.atmosenv.2019.116872 Read: full text. `[Kelly2019Assessing]`
- Kim, I.-S., Yang, P.-S., Lee, J., Yu, H. T., Kim, T.-H., Uhm, J.-S., et al. (2020). Long-term fine particulate matter exposure and cardiovascular mortality in the general population: a nationwide cohort study. *Journal of Cardiology* 75(5): 549-558. https://doi.org/10.1016/j.jjcc.2019.11.004 Read: abstract only. `[Kim2020LongTerm]`
- Kim, J., Jang, Y., Hu, H., Kim, Y., Kim, B., Yoo, S. J., et al. (2025). Analysis of Health Impacts from Future Air Quality Changes Considering the Aging Population in Korea. *Atmosphere* 16(1): 41. https://doi.org/10.3390/atmos16010041 Read: abstract and Table 2. `[Kim2025Analysis]`
- Kodros, J. K., Carter, E., Brauer, M., Volckens, J., Bilsback, K. R., L'Orange, C., et al. (2018). Quantifying the Contribution to Uncertainty in Mortality Attributed to Household, Ambient, and Joint Exposure to PM2.5 From Residential Solid Fuel Use. *GeoHealth* 2(1): 25-39. https://doi.org/10.1002/2017gh000115 Read: full text. `[Kodros2018Quantifying]`
- Korea Electric Power Corporation (KEPCO). *Overview of Korea's Electric Power Industry*. Accessed 2026-11-15. https://home.kepco.co.kr/kepco/EN/B/htmlView/ENBAHP001.do?menuCd=EN020101 Read: full text. `[KEPCOOverview]`
- Korea Environment Corporation (K-eco). *CleanSYS, Stack Tele-Monitoring System* (English page). Accessed 2026-11-15. https://www.keco.or.kr/en/lay1/S295T324C345/contents.do Read: full text. `[KecoCleanSYS]`
- Korea Environment Corporation. *CleanSYS* public results portal. Accessed 2026-11-15. https://cleansys.or.kr/ Read: title only (page title). `[CleanSYSPortal]`
- Korea Power Exchange (KPX). English website. Accessed 2026-11-15. https://www.kpx.or.kr/eng/ Read: full text. `[KPXWebsite]`
- Korea Power Exchange. *Electric Power Statistics Information System (EPSIS)*. Accessed 2026-11-15. https://epsis.kpx.or.kr/epsisnew/ Read: title only (page title and footer). `[EPSISWebsite]`
- KOSIS (Korean Statistical Information Service). English website. Accessed 2026-11-15. https://kosis.kr/eng/ Read: title only (page title and footer). `[KOSISWebsite]`
- Kuenen, J. (lead author) (2023). Spatial mapping of emissions. In *EMEP/EEA air pollutant emission inventory guidebook 2023*, Part A, Chapter 7 (EEA Report 06/2023). https://www.eea.europa.eu/en/analysis/publications/emep-eea-guidebook-2023/part-a-general-guidance-chapters/a-7-spatial-mapping-of/@@download/file Read: full text. `[Kuenen2023Spatial]`
- Lee, D., Lee, Y.-M., Jang, K.-W., Yoo, C., Kang, K.-H., Lee, J.-H., et al. (2011). Korean National Emissions Inventory System and 2007 Air Pollutant Emissions. *Asian Journal of Atmospheric Environment* 5(4): 278-291. https://doi.org/10.5572/ajae.2011.5.4.278 Read: full text. `[Lee2011Korean]`
- Lee, J. (2020). Finding Rural Regions in Si-Gun-Gu Level Applying OECD Regional Typology. *Journal of Korea Planning Association* 55(4): 50-58. https://doi.org/10.17208/jkpa.2020.08.55.4.50 Read: title only. `[Lee2020Finding]`
- Lim, Y.-H., Oh, J., Han, C., Bae, H.-J., Kim, S., Jang, Y., et al. (2020). Long-term exposure to moderate fine particulate matter concentrations and cause-specific mortality in an ageing society. *International Journal of Epidemiology* 49(6): 1792-1801. https://doi.org/10.1093/ije/dyaa146 Read: abstract only. `[Lim2020LongTerm]`
- Liu, F., Zhang, Q., Tong, D., Zheng, B., Li, M., Huo, H., et al. (2015). High-resolution inventory of technologies, activities, and emissions of coal-fired power plants in China from 1990 to 2010. *Atmospheric Chemistry and Physics* 15(23): 13299-13317. https://doi.org/10.5194/acp-15-13299-2015 Read: full text. `[Liu2015High]`
- Luderer, G., Pietzcker, R. C., Bertram, C., Kriegler, E., Meinshausen, M., and Edenhofer, O. (2013). Economic mitigation challenges: how further delay closes the door for achieving climate targets. *Environmental Research Letters* 8(3): 034033. https://doi.org/10.1088/1748-9326/8/3/034033 Read: abstract only. `[Luderer2013Economic]`
- Markandya, A., Sampedro, J., Smith, S. J., Van Dingenen, R., Pizarro-Irizar, C., Arto, I., et al. (2018). Health co-benefits from air pollution and mitigation costs of the Paris Agreement: a modelling study. *The Lancet Planetary Health* 2(3): e126-e133. https://doi.org/10.1016/s2542-5196(18)30029-9 Read: abstract only. `[Markandya2018Health]`
- McDuffie, E. E., Smith, S. J., O'Rourke, P., Tibrewal, K., Venkataraman, C., Marais, E. A., et al. (2020). A global anthropogenic emission inventory of atmospheric pollutants from sector- and fuel-specific sources (1970–2017): an application of the Community Emissions Data System (CEDS). *Earth System Science Data* 12(4): 3413-3442. https://doi.org/10.5194/essd-12-3413-2020 Read: full text. `[McDuffie2020Global]`
- Ministry of Trade, Industry and Energy (2025). *제11차 전력수급기본계획(2024~2038) 수정 공고* (revised 11th Basic Plan for Long-Term Electricity Supply and Demand), notice 2025-238, 13 March 2025. https://www.motie.go.kr/kor/article/ATCLc01b2801b/70152/view Read: title only (page title and notice header). `[MOTIE2025BasicPlan]`
- Murray, C. J. L., Aravkin, A. Y., Zheng, P., Abbafati, C., Abbas, K. M., Abbasi-Kangevari, M., et al. (2020). Global burden of 87 risk factors in 204 countries and territories, 1990–2019: a systematic analysis for the Global Burden of Disease Study 2019. *The Lancet* 396(10258): 1223-1249. https://doi.org/10.1016/s0140-6736(20)30752-2 Read: full text. `[Murray2020Global]`
- National Air Emission Inventory and Research Center (NAIR, 국가미세먼지정보센터). Website. Accessed 2026-11-15. https://www.air.go.kr/ Read: title only (page title, footer and menu). `[NAIRWebsite]`
- National Institute of Korean Language. *Romanization of Korean* (Revised Romanization, 2000). https://www.korean.go.kr/front_eng/roman/roman_01.do Read: full text. `[NIKL2000Romanization]`
- Oreskes, N., Shrader-Frechette, K., and Belitz, K. (1994). Verification, Validation, and Confirmation of Numerical Models in the Earth Sciences. *Science* 263(5147): 641-646. https://doi.org/10.1126/science.263.5147.641 Read: abstract only. `[Oreskes1994Verification]`
- Park, M., Hu, H., Kim, Y., Fried, A., Simpson, I. J., Jin, H., et al. (2023). Evaluation of the emission inventory for large point emission sources in South Korea by applying measured data from the NASA/NIER KORUS-AQ aircraft field campaign. *Elem Sci Anth* 11(1): 00105. https://doi.org/10.1525/elementa.2022.00105 Read: full text. `[Park2023Evaluation]`
- Peng, W., and Ou, Y. (2022). Integrating air quality and health considerations into power sector decarbonization strategies. *Environmental Research Letters* 17(8): 081002. https://doi.org/10.1088/1748-9326/ac8361 Read: full text. `[Peng2022Integrating]`
- Peng, W., Dai, H., Guo, H., Purohit, P., Urpelainen, J., Wagner, F., et al. (2020). The Critical Role of Policy Enforcement in Achieving Health, Air Quality, and Climate Benefits from India’s Clean Electricity Transition. *Environmental Science & Technology* 54(19): 11720-11731. https://doi.org/10.1021/acs.est.0c01622 Read: abstract only. `[Peng2020Critical]`
- Peng, W., Kim, S. E., Purohit, P., Urpelainen, J., and Wagner, F. (2021). Incorporating political-feasibility concerns into the assessment of India's clean-air policies. *One Earth* 4(8): 1163-1174. https://doi.org/10.1016/j.oneear.2021.07.004 Read: full text. `[Peng2021Incorporating]`
- Pfenninger, S., Hawkes, A., and Keirstead, J. (2014). Energy systems modeling for twenty-first century energy challenges. *Renewable and Sustainable Energy Reviews* 33: 74-86. https://doi.org/10.1016/j.rser.2014.02.003 Read: title only. `[Pfenninger2014Energy]`
- Polonik, P., Ricke, K., Reese, S., and Burney, J. (2023). Air quality equity in US climate policy. *Proceedings of the National Academy of Sciences* 120(26): e2217124120. https://doi.org/10.1073/pnas.2217124120 Read: Results and Materials and Methods (full text from PMC10293853). `[Polonik2023Air]`
- Python Packaging Authority. *Python Packaging User Guide: Writing your pyproject.toml*. Accessed 2026-11. https://packaging.python.org/en/latest/guides/writing-pyproject-toml/ Read: full text. `[PyPAPyproject]`
- Rao, S., Klimont, Z., Smith, S. J., Van Dingenen, R., Dentener, F., Bouwman, L., et al. (2017). Future air pollution in the Shared Socio-economic Pathways. *Global Environmental Change* 42: 346-358. https://doi.org/10.1016/j.gloenvcha.2016.05.012 Read: full text. `[Rao2017Future]`
- Republic of Korea. *Framework Act on Carbon Neutrality and Green Growth for Coping with Climate Crisis*, Act No. 18469 (24 Sep. 2021), amended by Act No. 20514 (22 Oct. 2024). English translation, Korea Legislation Research Institute. Accessed 2026-11-15. https://elaw.klri.re.kr/eng_service/lawViewContent.do?hseq=68875 Read: full text. `[KLRIFrameworkAct]`
- Riahi, K., Kriegler, E., Johnson, N., Bertram, C., den Elzen, M., Eom, J., et al. (2015). Locked into Copenhagen pledges — Implications of short-term emission targets for the cost and feasibility of long-term climate goals. *Technological Forecasting and Social Change* 90: 8-23. https://doi.org/10.1016/j.techfore.2013.09.016 Read: full text. `[Riahi2015Locked]`
- Riahi, K., van Vuuren, D. P., Kriegler, E., Edmonds, J., O’Neill, B. C., Fujimori, S., et al. (2017). The Shared Socioeconomic Pathways and their energy, land use, and greenhouse gas emissions implications: An overview. *Global Environmental Change* 42: 153-168. https://doi.org/10.1016/j.gloenvcha.2016.05.009 Read: title only. `[Riahi2017Shared]`
- Robinson, J. B. (1982). Energy backcasting: A proposed method of policy analysis. *Energy Policy* 10(4): 337-344. https://doi.org/10.1016/0301-4215(82)90048-9 Read: title only. `[Robinson1982Energy]`
- Sacks, J. D., Lloyd, J. M., Zhu, Y., Anderton, J., Jang, C. J., Hubbell, B., et al. (2018). The Environmental Benefits Mapping and Analysis Program – Community Edition (BenMAP–CE): A tool to estimate the health and economic benefits of reducing air pollution. *Environmental Modelling & Software* 104: 118-129. https://doi.org/10.1016/j.envsoft.2018.02.009 Read: abstract only. `[Sacks2018Environmental]`
- Shepard, D. (1968). A two-dimensional interpolation function for irregularly-spaced data. *Proceedings of the 1968 23rd ACM National Conference*: 517-524. https://doi.org/10.1145/800186.810616 Read: title only. `[Shepard1968Interpolation]`
- Shindell, D., Faluvegi, G., Seltzer, K., and Shindell, C. (2018). Quantified, localized health benefits of accelerated carbon dioxide emissions reductions. *Nature Climate Change* 8(4): 291-295. https://doi.org/10.1038/s41558-018-0108-y Read: full text. `[Shindell2018Quantified]`
- Simon, H., Baker, K. R., and Phillips, S. (2012). Compilation and interpretation of photochemical model performance statistics published between 2006 and 2012. *Atmospheric Environment* 61: 124-139. https://doi.org/10.1016/j.atmosenv.2012.07.012 Read: full text. `[Simon2012Compilation]`
- Smith, S. J. (2005). Income and Pollutant Emissions in the ObjECTS MiniCAM Model. *The Journal of Environment & Development* 14(1): 175-196. https://doi.org/10.1177/1070496504274027 Read: via citing source (Calvin et al. 2019, p. 681). `[Smith2005Income]`
- Snyder, A. C., Link, R. P., and Calvin, K. V. (2017). Evaluation of integrated assessment model hindcast experiments: a case study of the GCAM 3.0 land use module. *Geoscientific Model Development* 10(12): 4307-4319. https://doi.org/10.5194/gmd-10-4307-2017 Read: abstract only. `[Snyder2017Evaluation]`
- Sorrels, J. L., Randall, D. D., Schaffner, K. S., and Fry, C. R. (2019). Selective Catalytic Reduction. Chapter 2 in *US EPA Air Pollution Control Cost Manual*. https://www.epa.gov/sites/default/files/2017-12/documents/scrcostmanualchapter7thedition_2016revisions2017.pdf Read: full text. `[Sorrels2019Selective]`
- Tessum, C. W., et al. *InMAP* v1.9.6 (README; inmaputil/cmd.go; io.go; emissions/aep/coards_record.go). GitHub repository, tag v1.9.6. https://github.com/spatialmodel/inmap/tree/v1.9.6 Read: full text. `[InMAPv196]`
- Tessum, C. W., Hill, J. D., and Marshall, J. D. (2017). InMAP: A model for air pollution interventions. *PLOS ONE* 12(4): e0176131. https://doi.org/10.1371/journal.pone.0176131 Read: full text. `[Tessum2017InMAP]`
- Thakrar, S. K., Tessum, C. W., Apte, J. S., Balasubramanian, S., Millet, D. B., Pandis, S. N., et al. (2022). Global, high-resolution, reduced-complexity air quality modeling for PM2.5 using InMAP (Intervention Model for Air Pollution). *PLOS ONE* 17(5): e0268714. https://doi.org/10.1371/journal.pone.0268714 Read: full text. `[Thakrar2022Global]`
- Thunis, P., Clappier, A., Tarrason, L., Cuvelier, C., Monteiro, A., Pisoni, E., et al. (2019). Source apportionment to support air quality planning: Strengths and weaknesses of existing approaches. *Environment International* 130: 104825. https://doi.org/10.1016/j.envint.2019.05.019 Read: abstract only. `[Thunis2019Source]`
- Thunis, P., Pederzoli, A., and Pernigotti, D. (2012). Performance criteria to evaluate air quality modeling applications. *Atmospheric Environment* 59: 476-482. https://doi.org/10.1016/j.atmosenv.2012.05.043 Read: title only. `[Thunis2012Performance]`
- Tong, D., Geng, G., Zhang, Q., Cheng, J., Qin, X., Hong, C., et al. (2021). Health co-benefits of climate change mitigation depend on strategic power plant retirements and pollution controls. *Nature Climate Change* 11(12): 1077-1083. https://doi.org/10.1038/s41558-021-01216-1 Read: abstract only. `[Tong2021Health]`
- Tong, D., Zhang, Q., Liu, F., Geng, G., Zheng, Y., Xue, T., et al. (2018). Current Emissions and Future Mitigation Pathways of Coal-Fired Power Plants in China from 2010 to 2030. *Environmental Science & Technology* 52(21): 12905-12914. https://doi.org/10.1021/acs.est.8b02919 Read: abstract only. `[Tong2018Current]`
- Tong, D., Zhang, Q., Zheng, Y., Caldeira, K., Shearer, C., Hong, C., et al. (2019). Committed emissions from existing energy infrastructure jeopardize 1.5 °C climate target. *Nature* 572(7769): 373-377. https://doi.org/10.1038/s41586-019-1364-3 Read: full text. `[Tong2019Committed]`
- UNC Institute for the Environment (2026). *SMOKE v5.3 User's Manual*. CMAS Center, 26 June 2026. https://cmascenter.org/smoke/documentation/5.3/USER_MANUAL.pdf Read: full text. `[UNCIE2026SMOKE]`
- UNECE (2023). *Guidelines for Reporting Emissions and Projections Data under the Convention on Long-range Transboundary Air Pollution* (2023 update). ECE/EB.AIR/150/Add.1, Decision 2022/1, 27 March 2023. https://ceip.at/fileadmin/inhalte/ceip/1_reporting_guidelines2014/ece_eb.air_150_add.1_2305250e__1_.pdf Read: full text (Annex §D). `[UNECE2023Reporting]`
- United Nations (1982). *United Nations Convention on the Law of the Sea*, Part II (Art. 3) and Part V (Arts. 55, 57). https://www.un.org/depts/los/convention_agreements/texts/unclos/part2.htm Read: full text. `[UNCLOS1982]`
- US Energy Information Administration. *Glossary*. Entries: plant, generating unit, combined cycle, combined cycle unit, prime mover, cogeneration, gross and net generation, station use, capacity factor, heat rate, generation company, independent power producer. Accessed 2026-11-15. https://www.eia.gov/tools/glossary/ Read: full text. `[EIAGlossary]`
- US EPA (1998). AP-42, *Compilation of Air Pollutant Emission Factors*, Section 1.1: Bituminous and Subbituminous Coal Combustion (9/98). https://www.epa.gov/sites/default/files/2020-09/documents/1.1_bituminous_and_subbituminous_coal_combustion.pdf Read: full text. `[USEPA1998AP42]`
- US EPA (2009). *Guidance on the Development, Evaluation, and Application of Environmental Models*. EPA/100/K-09/003. Office of the Science Advisor. https://www.epa.gov/sites/default/files/2015-04/documents/cred_guidance_0309.pdf Read: full text. `[USEPA2009Guidance]`
- US EPA (2017). *Quality Assurance Handbook for Air Pollution Measurement Systems, Volume II: Ambient Air Quality Monitoring Program*. EPA-454/B-17-001. https://www.epa.gov/sites/default/files/2020-10/documents/final_handbook_document_1_17.pdf Read: full text. `[USEPA2017QAHandbook]`
- US EPA (2024). *Emissions & Generation Resource Integrated Database (eGRID) Technical Guide for eGRID2022*. https://www.epa.gov/system/files/documents/2024-01/egrid2022_technical_guide.pdf Read: full text. `[USEPA2024eGRID]`
- US EPA (2025a). *Technical Support Document: Preparation of Emissions Inventories for the 2022v2 North American Emissions Modeling Platform*. EPA-454/B-25-002, December 2025. https://www.epa.gov/system/files/documents/2025-12/2022v2_emismod_tsd_base_december2025.pdf Read: full text. `[USEPA2025Platform]`
- US EPA (2025b). *Environmental Benefits Mapping and Analysis Program - Community Edition (BenMAP-CE) User's Manual*. August 2025, updated for BenMAP-CE version 1.5.8. https://www.epa.gov/system/files/documents/2025-08/benmap_usermanual_2025_08_11_1.pdf Read: full text. `[USEPA2025BenMAP]`
- US EPA Air Quality System. *Qualifier code table*. Accessed 2026-11-15. https://aqs.epa.gov/aqsweb/documents/codetables/qualifiers.html Read: full text. `[USEPAAQSQualifiers]`
- US EPA Clean Air Markets Division (2022). *CAMD's Power Sector Emissions Data Guide*. July 2022. https://www.epa.gov/system/files/documents/2022-07/CAMD's%20Power%20Sector%20Emissions%20Data%20Guide%20-%2007182022.pdf Read: full text. `[USEPA2022CAMD]`
- Van Dingenen, R., Dentener, F., Crippa, M., Leitao, J., Marmer, E., Rao, S., et al. (2018). TM5-FASST: a global atmospheric source–receptor model for rapid impact analysis of emission changes on air quality and short-lived climate pollutants. *Atmospheric Chemistry and Physics* 18(21): 16173-16211. https://doi.org/10.5194/acp-18-16173-2018 Read: title only. `[VanDingenen2018TM5]`
- Vandyck, T., Keramidas, K., Kitous, A., Spadaro, J. V., Van Dingenen, R., Holland, M., et al. (2018). Air quality co-benefits for human health and agriculture counterbalance costs to meet Paris Agreement pledges. *Nature Communications* 9(1): 4939. https://doi.org/10.1038/s41467-018-06885-9 Read: full text. `[Vandyck2018Air]`
- West, J. J., Smith, S. J., Silva, R. A., Naik, V., Zhang, Y., Adelman, Z., et al. (2013). Co-benefits of mitigating global greenhouse gas emissions for future air quality and human health. *Nature Climate Change* 3(10): 885-889. https://doi.org/10.1038/nclimate2009 Read: full text. `[West2013CoBenefits]`
- Wilson, C., Guivarch, C., Kriegler, E., van Ruijven, B., van Vuuren, D. P., Krey, V., et al. (2021). Evaluating process-based integrated assessment models of climate change mitigation. *Climatic Change* 166(1-2): 3. https://doi.org/10.1007/s10584-021-03099-9 Read: full text. `[Wilson2021Evaluating]`
- World Resources Institute. *A Global Database of Power Plants* (Global Power Plant Database v1.3). Accessed 2026-11-16. https://www.wri.org/research/global-database-power-plants Read: abstract only (synopsis page). `[WRIGPPD]`
- WRI and WBCSD (2004). *The Greenhouse Gas Protocol: A Corporate Accounting and Reporting Standard*, revised edition. World Resources Institute and World Business Council for Sustainable Development. https://ghgprotocol.org/sites/default/files/standards/ghg-protocol-revised.pdf Read: full text. `[WRI2004GHGProtocol]`
- Zhao, A., Cui, R., Campos Morales, C., Sun, J., Peng, W., Squire, C., Ordonez Olazabal, K., Chen, X., Huang, X., Feng, K., Bryant, A., Hinkle, L., Vo, S., Faggert, M., Dahl, C., and Hultman, N. (2025). *U.S. Clean Energy Policy Rollbacks: The Economic and Public Health Impacts Across States. Technical Appendix*. Center for Global Sustainability, University of Maryland, June 2025. https://cgs.umd.edu/sites/default/files/2025-06/file_CGS_US%20Clean%20Energy%20Policy%20Rollbacks_Technical%20Appendix.pdf Read: full text. `[Zhao2025Rollbacks]`

### Not yet verified

Do not cite these, or the parts named, until someone has opened them:

- Krewski, D., et al. (2009). Extended Follow-Up and Spatial Analysis of the American Cancer Society Study Linking Particulate Air Pollution and Mortality. Health Effects Institute Research Report 140. Not opened, but APHIAM's primary CRF cites it. Zhao et al. (2025, §6) name "the log-linear exposure-response function from Krewski et al." as their primary function, so cite Krewski through Zhao et al. until it is read.
- Huang et al. (2025), full text. Only the abstract was read, though the paper is open access (CC BY 4.0): its CRFs, its decomposition and the "Table 3" that APHIAM's `crf_evidence.csv` describes are unverified.
- Kim et al. (2025), Table 2. Only the abstract was read: the coefficient and endpoint nzk-health attributes to it are unverified.
- Constitutional Court of Korea (2024), decision on Art. 8(1) of the Framework Act. Seen only in a search snippet, not opened.
- CREA (2021), the report whose coal stack tables nzk-emissions reads (nzk-emissions-kepco `src/nzk_emissions_kepco/scrape/stack_properties.py`). Not opened in this review. Take its title, authors and URL from the report before citing.
- Republic of Korea (2025). The Republic of Korea's 2035 NDC. UNFCCC, https://unfccc.int/sites/default/files/2025-12/The%20Republic%20of%20Koreas%202035%20NDC.pdf. Not opened (automated fetch blocked). Its targets are known only from press and Climate Action Tracker.
- ISO 3166-2:KR subdivision codes, https://www.iso.org/obp/ui/#iso:code:3166:KR. Not opened. The code range was taken from nzk-airquality.
- Duncan, O. D., and Duncan, B. (1955). A Methodological Analysis of Segregation Indexes. American Sociological Review 20(2): 210. https://doi.org/10.2307/2088328. Title Crossref-verified 2026-11-16, but the text was not read, so its use for the index of dissimilarity is unverified.
- Republic of Korea. Territorial Sea and Contiguous Zone Act. Not located or opened.
- NIER/NAIR. CAPSS emission estimation handbook (Handbook VII): definitions of TSP, filterable PM and VOC. Not opened.

[CFR40Sec5150]: https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-51/subpart-A/section-51.50
[CFR40Sec581]: https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-58/subpart-A/section-58.1
[CFR40Part50AppN]: https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-50/appendix-Appendix%20N%20to%20Part%2050
[AirKoreaFinalData]: https://www.airkorea.or.kr/web/last_amb_hour_data?pMENU_NO=123
[AirKoreaStations]: https://www.airkorea.or.kr/web/stationInfo?pMENU_NO=93
[AirKoreaWebsite]: https://www.airkorea.or.kr/eng
[Bae2020Multiscale]: https://doi.org/10.3390/atmos11020141
[Bennett2002Defining]: https://doi.org/10.1021/es0222770
[Berrocal2010SpatioTemporal]: https://doi.org/10.1007/s13253-009-0004-z
[Boylan2006PM]: https://doi.org/10.1016/j.atmosenv.2005.09.087
[Brauer2024Global]: https://doi.org/10.1016/s0140-6736(24)00933-4
[Burkart2022Estimates]: https://doi.org/10.1016/s2542-5196(22)00122-x
[Burnett2014Integrated]: https://doi.org/10.1289/ehp.1307049
[Burnett2018Global]: https://doi.org/10.1073/pnas.1803222115
[Byun2024LongTerm]: https://doi.org/10.1186/s12889-024-18752-y
[Calvin2019GCAM]: https://doi.org/10.5194/gmd-12-677-2019
[Choi2011Application]: https://doi.org/10.4209/aaqr.2011.03.0020
[Clappier2017Source]: https://doi.org/10.5194/gmd-10-4245-2017
[Cohen2017Estimates]: https://doi.org/10.1016/s0140-6736(17)30505-6
[Crippa2023HTAP]: https://doi.org/10.5194/essd-15-2667-2023
[Crippa2018Gridded]: https://doi.org/10.5194/essd-10-1987-2018
[Crossref2017Display]: https://doi.org/10.13003/5jchdy
[Cui2019Quantifying]: https://doi.org/10.1038/s41467-019-12618-3
[Dennis2010Framework]: https://doi.org/10.1007/s10652-009-9163-2
[EEA2023Guidebook]: https://www.eea.europa.eu/en/analysis/publications/emep-eea-guidebook-2023
[EionetAreaClassification]: http://dd.eionet.europa.eu/vocabulary/aq/areaclassification/
[EionetStationClassification]: http://dd.eionet.europa.eu/vocabulary/aq/stationclassification/
[Emery2017Recommendations]: https://doi.org/10.1080/10962247.2016.1265027
[EU2011Decision850]: https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32011D0850
[Friberg2016Method]: https://doi.org/10.1021/acs.est.5b05134
[DataPackageStandardV2]: https://datapackage.org/standard/data-package/
[Gidden2018Methodology]: https://doi.org/10.1016/j.envsoft.2018.04.002
[Gidden2019Global]: https://doi.org/10.5194/gmd-12-1443-2019
[Gilmore2019Intercomparison]: https://doi.org/10.1088/1748-9326/ab1ab5
[Goodkind2019Fine]: https://doi.org/10.1073/pnas.1816102116
[Hoek2013LongTerm]: https://doi.org/10.1186/1476-069x-12-43
[Hoesly2018Historical]: https://doi.org/10.5194/gmd-11-369-2018
[Hoesly2018Informing]: https://doi.org/10.1088/1748-9326/aaebc3
[Hong2017Variations]: https://doi.org/10.5194/acp-17-1227-2017
[Huang2021Recommendations]: https://doi.org/10.5194/acp-21-2725-2021
[Huang2025Substantial]: https://doi.org/10.1016/j.oneear.2025.101232
[Huang2023Effects]: https://doi.org/10.1038/s41893-023-01133-5
[IPCC2006Guidelines]: https://www.ipcc-nggip.iges.or.jp/public/2006gl/
[IPCC2019Refinement]: https://www.ipcc-nggip.iges.or.jp/public/2019rf/
[IPCC2022Glossary]: https://doi.org/10.1017/9781009157926.020
[IPCC2022SPM]: https://doi.org/10.1017/9781009157926.001
[IPCCEFDB]: https://www.ipcc-nggip.iges.or.jp/EFDB/main.php
[CEDSCodeScaling]: https://github.com/JGCRI/CEDS/blob/master/code/parameters/emissions_scaling_functions.R
[GCAMv91Emissions]: https://jgcri.github.io/gcam-doc/emissions.html
[GCAMv91Technologies]: https://jgcri.github.io/gcam-doc/en_technologies.html
[GCAMv91USA]: https://jgcri.github.io/gcam-doc/gcam-usa.html
[GCAMv91Overview]: https://jgcri.github.io/gcam-doc/overview.html
[GCAMv91Supply]: https://jgcri.github.io/gcam-doc/supply_energy.html
[GCAMv91UserGuide]: https://jgcri.github.io/gcam-doc/user-guide.html
[GCAMCoreSource]: https://github.com/JGCRI/gcam-core
[GCAMDataConstants]: https://raw.githubusercontent.com/JGCRI/gcam-core/master/input/gcamdata/R/constants.R
[JSONSchema2020Validation]: https://json-schema.org/draft/2020-12/json-schema-validation
[Kelly2019Assessing]: https://doi.org/10.1016/j.atmosenv.2019.116872
[Kim2020LongTerm]: https://doi.org/10.1016/j.jjcc.2019.11.004
[Kim2025Analysis]: https://doi.org/10.3390/atmos16010041
[Kodros2018Quantifying]: https://doi.org/10.1002/2017gh000115
[KEPCOOverview]: https://home.kepco.co.kr/kepco/EN/B/htmlView/ENBAHP001.do?menuCd=EN020101
[KecoCleanSYS]: https://www.keco.or.kr/en/lay1/S295T324C345/contents.do
[CleanSYSPortal]: https://cleansys.or.kr/
[KPXWebsite]: https://www.kpx.or.kr/eng/
[EPSISWebsite]: https://epsis.kpx.or.kr/epsisnew/
[KOSISWebsite]: https://kosis.kr/eng/
[Kuenen2023Spatial]: https://www.eea.europa.eu/en/analysis/publications/emep-eea-guidebook-2023/part-a-general-guidance-chapters/a-7-spatial-mapping-of/@@download/file
[Lee2011Korean]: https://doi.org/10.5572/ajae.2011.5.4.278
[Lee2020Finding]: https://doi.org/10.17208/jkpa.2020.08.55.4.50
[Lim2020LongTerm]: https://doi.org/10.1093/ije/dyaa146
[Liu2015High]: https://doi.org/10.5194/acp-15-13299-2015
[Luderer2013Economic]: https://doi.org/10.1088/1748-9326/8/3/034033
[Markandya2018Health]: https://doi.org/10.1016/s2542-5196(18)30029-9
[McDuffie2020Global]: https://doi.org/10.5194/essd-12-3413-2020
[MOTIE2025BasicPlan]: https://www.motie.go.kr/kor/article/ATCLc01b2801b/70152/view
[Murray2020Global]: https://doi.org/10.1016/s0140-6736(20)30752-2
[NAIRWebsite]: https://www.air.go.kr/
[NIKL2000Romanization]: https://www.korean.go.kr/front_eng/roman/roman_01.do
[Oreskes1994Verification]: https://doi.org/10.1126/science.263.5147.641
[Park2023Evaluation]: https://doi.org/10.1525/elementa.2022.00105
[Peng2022Integrating]: https://doi.org/10.1088/1748-9326/ac8361
[Peng2020Critical]: https://doi.org/10.1021/acs.est.0c01622
[Peng2021Incorporating]: https://doi.org/10.1016/j.oneear.2021.07.004
[Pfenninger2014Energy]: https://doi.org/10.1016/j.rser.2014.02.003
[Polonik2023Air]: https://doi.org/10.1073/pnas.2217124120
[PyPAPyproject]: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[Rao2017Future]: https://doi.org/10.1016/j.gloenvcha.2016.05.012
[KLRIFrameworkAct]: https://elaw.klri.re.kr/eng_service/lawViewContent.do?hseq=68875
[Riahi2015Locked]: https://doi.org/10.1016/j.techfore.2013.09.016
[Riahi2017Shared]: https://doi.org/10.1016/j.gloenvcha.2016.05.009
[Robinson1982Energy]: https://doi.org/10.1016/0301-4215(82)90048-9
[Sacks2018Environmental]: https://doi.org/10.1016/j.envsoft.2018.02.009
[Shepard1968Interpolation]: https://doi.org/10.1145/800186.810616
[Shindell2018Quantified]: https://doi.org/10.1038/s41558-018-0108-y
[Simon2012Compilation]: https://doi.org/10.1016/j.atmosenv.2012.07.012
[Smith2005Income]: https://doi.org/10.1177/1070496504274027
[Snyder2017Evaluation]: https://doi.org/10.5194/gmd-10-4307-2017
[Sorrels2019Selective]: https://www.epa.gov/sites/default/files/2017-12/documents/scrcostmanualchapter7thedition_2016revisions2017.pdf
[InMAPv196]: https://github.com/spatialmodel/inmap/tree/v1.9.6
[Tessum2017InMAP]: https://doi.org/10.1371/journal.pone.0176131
[Thakrar2022Global]: https://doi.org/10.1371/journal.pone.0268714
[Thunis2019Source]: https://doi.org/10.1016/j.envint.2019.05.019
[Thunis2012Performance]: https://doi.org/10.1016/j.atmosenv.2012.05.043
[Tong2021Health]: https://doi.org/10.1038/s41558-021-01216-1
[Tong2018Current]: https://doi.org/10.1021/acs.est.8b02919
[Tong2019Committed]: https://doi.org/10.1038/s41586-019-1364-3
[UNCIE2026SMOKE]: https://cmascenter.org/smoke/documentation/5.3/USER_MANUAL.pdf
[UNECE2023Reporting]: https://ceip.at/fileadmin/inhalte/ceip/1_reporting_guidelines2014/ece_eb.air_150_add.1_2305250e__1_.pdf
[UNCLOS1982]: https://www.un.org/depts/los/convention_agreements/texts/unclos/part2.htm
[EIAGlossary]: https://www.eia.gov/tools/glossary/
[USEPA1998AP42]: https://www.epa.gov/sites/default/files/2020-09/documents/1.1_bituminous_and_subbituminous_coal_combustion.pdf
[USEPA2009Guidance]: https://www.epa.gov/sites/default/files/2015-04/documents/cred_guidance_0309.pdf
[USEPA2017QAHandbook]: https://www.epa.gov/sites/default/files/2020-10/documents/final_handbook_document_1_17.pdf
[USEPA2024eGRID]: https://www.epa.gov/system/files/documents/2024-01/egrid2022_technical_guide.pdf
[USEPA2025Platform]: https://www.epa.gov/system/files/documents/2025-12/2022v2_emismod_tsd_base_december2025.pdf
[USEPA2025BenMAP]: https://www.epa.gov/system/files/documents/2025-08/benmap_usermanual_2025_08_11_1.pdf
[USEPAAQSQualifiers]: https://aqs.epa.gov/aqsweb/documents/codetables/qualifiers.html
[USEPA2022CAMD]: https://www.epa.gov/system/files/documents/2022-07/CAMD's%20Power%20Sector%20Emissions%20Data%20Guide%20-%2007182022.pdf
[VanDingenen2018TM5]: https://doi.org/10.5194/acp-18-16173-2018
[Vandyck2018Air]: https://doi.org/10.1038/s41467-018-06885-9
[West2013CoBenefits]: https://doi.org/10.1038/nclimate2009
[Wilson2021Evaluating]: https://doi.org/10.1007/s10584-021-03099-9
[WRIGPPD]: https://www.wri.org/research/global-database-power-plants
[WRI2004GHGProtocol]: https://ghgprotocol.org/sites/default/files/standards/ghg-protocol-revised.pdf
[Zhao2025Rollbacks]: https://cgs.umd.edu/sites/default/files/2025-06/file_CGS_US%20Clean%20Energy%20Policy%20Rollbacks_Technical%20Appendix.pdf
