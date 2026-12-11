(:
  Extract GCAM's own non-CO2 emissions for every technology in one GCAM region, summed
  over vintages, at the technology/species/model-year grain.

  It follows activity_by_technology.xq rule by rule, so the two tables share their
  technology keys: the same sector elements, the same technology elements anywhere inside
  them, and the technology's parent as its subsector. An emission is a `Non-CO2` element
  that is a direct child of a technology (its name is the species: NOx, SO2_2, BC, NH3_AGR,
  ...) and its `emissions` children whose year (or, in older files, vintage) is one of the
  requested years. CO2 is not read.

  The pipeline runs it through aphiam.gcam.scenarios when a run takes its emission masses
  from GCAM (`aphiam run --emissions-mass gcam`). By hand, with the database registered in
  BaseX's DBPATH:
    basex -b scenario-label=ref -b region-name=USA -b years=2015,2020,2025 \
      emissions_by_technology.xq > ref_emissions.csv

  Bindings: as activity_by_technology.xq.

  aphiam.gcam.activity.read_emissions_xml reads a scenario XML file into the same table
  without BaseX. tests/test_gcam_scenarios.py checks the two agree.

  Output columns:
    scenario, sector_type, sector, subsector, technology, species, unit, year, value

  Values are in GCAM's native unit (Tg for most species, Gg for F-gases, MTC for CO2_FUG),
  summed over every vintage operating in the model year. Commas inside names are replaced
  with semicolons.
:)
declare variable $scenario-label external;
declare variable $db-name external := $scenario-label;
declare variable $scenario-name external := '';
declare variable $scenario-date external := '';
declare variable $region-name external;
declare variable $years external;

let $yrs := tokenize($years, ',')
let $db := collection($db-name)
let $scenario :=
  if ($scenario-name = '') then $db
  else $db/scenario[@name = $scenario-name][$scenario-date = '' or @date = $scenario-date]
let $r := ($scenario//region[@name = $region-name])[1]
let $sector-tags := ('supplysector', 'AgSupplySector', 'pass-through-sector', 'resource',
                     'renewresource', 'unlimited-resource')
let $tech-tags := ('technology', 'AgProductionTechnology', 'UnmanagedLandTechnology',
                   'tranTechnology', 'pass-through-technology', 'intermittent-technology',
                   'resource-reserve-technology', 'food-storage-technology')
let $header := 'scenario,sector_type,sector,subsector,technology,species,unit,year,value'
let $rows :=
  for $s in $r/*[local-name() = $sector-tags]
  for $t in $s//*[local-name() = $tech-tags]
  for $g in $t/Non-CO2
  for $e in $g/emissions
  let $y := string(($e/@year, $e/@vintage)[1])
  where $y = $yrs
  group by $st := local-name($s), $sn := string($s/@name), $ssn := string($t/parent::*/@name),
           $tn := string($t/@name), $sp := string($g/@name), $yr := $y
  order by $sn, $ssn, $tn, $sp, $yr
  return string-join(($scenario-label, $st, $sn, $ssn, $tn, $sp,
                      string(($e/@unit)[1]), $yr, string(sum($e ! xs:double(.))))
                     ! replace(string(.), ',', ';'), ',')
return string-join(($header, $rows), '&#10;')
