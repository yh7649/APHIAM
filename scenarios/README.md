# Scenarios

Drop the GCAM scenarios to run here, one entry per scenario. Everything in this folder except
this README is ignored by Git.

| What you drop | Example | Needs |
|---|---|---|
| A GCAM XML output file, plain or zipped | `ref.xml`, `policy.xml.zip` | nothing extra |
| A GCAM BaseX database folder (holds `inf.basex`) | `nz/`, `database_basexdb/` | BaseX |
| A folder of databases, such as GCAM's `output/` | `output/` | BaseX |

**Adding and clearing them.** From the command line:

```bash
aphiam scenarios add ~/GCAM/output/database_basexdb          # APHIAM's own copy
aphiam scenarios add ~/GCAM/output/database_basexdb --link   # read in place, nothing copied
aphiam scenarios remove database_basexdb --yes               # clear it (--all for every one)
```

Removing a link leaves your files alone. Clearing a copy deletes only APHIAM's copy, and needs
`--yes`. (The preview app's Scenarios screen does the same, but the app is not ready in v1.)
**The file or folder name is the scenario's label** in every output, so rename it to change
the label. A database holding several scenarios gives one label
per scenario, named after the scenario. A scenario saved more than once is read from its latest
run.

**The reference scenario.** The health step compares every scenario with the one labeled by
`run.reference_scenario` in the region config (`ref` for Korea). Name that scenario's file
`ref.xml` (or `.zip`, or a folder called `ref`), or pass `--reference <label>` to `aphiam run`
(`REFERENCE=<label>` with make).

**Which region.** `aphiam run all --region korea` reads the GCAM region named in
`configs/regions/korea.yaml` (`gcam.region: South Korea`) from every scenario. A region
config names exactly one GCAM region, and the others in your output are ignored.

**BaseX.** Database folders are read with the `basex` command. If it isn't on your PATH, point at
the BaseX jar that ships with GCAM:

```bash
export APHIAM_BASEX="java -cp /path/to/gcam/libs/jars/BaseX.jar org.basex.BaseX"
```

**Speed.** A multi-gigabyte XML file takes several minutes to read. Each scenario is read once
and cached in `.cache/gcam_activity/`. It is read again only when the file changes.
