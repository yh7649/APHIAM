(:
  Extract every input and output flow of every technology in one GCAM region,
  summed over vintages, at the technology/flow/model-year grain.

  Every technology is listed, including the ones the base year never runs (BEV,
  FCEV, hydrogen, CCS), so an emissions package can check that its factors cover
  them all and read base-year denominators off directly.

  The pipeline runs it through aphiam.gcam.scenarios, once per scenario
  dropped into scenarios/. By hand, with the database registered in BaseX's DBPATH:
    basex -b scenario-label=ref -b region-name=USA -b years=2015,2020,2025 \
      activity_by_technology.xq > ref_activity.csv

  Bindings (APHIAM always passes region-name and years, from the region config):
    region-name    the GCAM region
    years          comma-separated model years
    db-name        database to open, default the scenario label
    scenario-name  one scenario inside a database that holds several, default all
    scenario-date  with scenario-name, one run of a scenario saved more than once

  aphiam.gcam.activity.read_activity_xml reads a scenario XML file
  into the same table without BaseX. tests/test_gcam_scenarios.py checks the two agree.

  Output columns:
    scenario, sector_type, sector, subsector, technology, flow, flow_name, unit,
    year, value

  `flow` is `input` or `output`. Values are physical quantities in the native unit
  (EJ, Mt, billion pass-km, km^3, ...) summed over every vintage operating in the
  model year. Commas inside names are replaced with semicolons.

  Regional population is appended as one pseudo-technology
  (sector_type=demographics, sector=population). Some emission sources (human NH3,
  structure fires) have no physical GCAM activity and scale with population, and the
  health step takes the region's population from it.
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
let $header := 'scenario,sector_type,sector,subsector,technology,flow,flow_name,unit,year,value'
let $rows :=
  for $s in $r/*[local-name() = $sector-tags]
  for $t in $s//*[local-name() = $tech-tags]
  for $f in $t/*[starts-with(local-name(), 'input') or starts-with(local-name(), 'output')]
  for $v in $f/(demand-physical | physical-output)[@vintage = $yrs]
  group by $st := local-name($s), $sn := string($s/@name), $ssn := string($t/parent::*/@name),
           $tn := string($t/@name),
           $k := if (starts-with(local-name($f), 'input')) then 'input' else 'output',
           $fn := string($f/@name), $y := string($v/@vintage)
  order by $sn, $ssn, $tn, $k, $fn, $y
  return string-join(($scenario-label, $st, $sn, $ssn, $tn, $k, $fn,
                      string(($v/@unit)[1]), $y, string(sum($v ! xs:double(.))))
                     ! replace(string(.), ',', ';'), ',')
let $population :=
  for $p in $r/demographics/populationMiniCAM[@year = $yrs]
  let $total := ($p/total-population)[1]
  return string-join(($scenario-label, 'demographics', 'population', 'population', 'population',
                      'output', 'population', string($total/@unit), string($p/@year),
                      string(xs:double($total))), ',')
return string-join(($header, $rows, $population), '&#10;')
