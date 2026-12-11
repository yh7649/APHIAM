(:
  List the scenarios stored in one GCAM output database, one per line as name|date.
  GCAM writes each run as a document whose root is <scenario name=... date=...>. A run
  saved twice under the same name appears twice with different dates.

  Run: basex -b db-name=database_basexdb list_scenarios.xq
:)
declare variable $db-name external;

string-join(
  for $s in collection($db-name)/scenario
  return string-join((string($s/@name), string($s/@date)), '|'),
  '&#10;'
)
