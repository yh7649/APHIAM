# APHIAM Agent Instructions

Follow these conventions before considering any task complete:

- Always run `make check` (format, lint, test) before finishing.
- Keep the core region-neutral. Nothing in `src/aphiam/` may know about a particular
  region. A region's data reaches APHIAM only through data packages and the schemas in
  `docs/schemas/`. APHIAM never translates a region's names or codes. The data package
  writes clean IDs and declares its admin levels.
- A change to a schema's required part is a breaking change. Adding optional columns,
  files or manifest keys keeps the version. Renaming or removing a required column, or
  changing its type, unit or meaning, needs a new version, an update to `docs/schemas/`,
  and an update to the data packages that write it.
- Data packages are pinned to full commits in `configs/regions/<region>.yaml`. When a
  package changes, push it first, then update both `source` and `commit`.
- The CLI (`aphiam`, `src/aphiam/run/cli.py`) is the engine. Any front end calls it or the
  functions in `run/steps.py`. Never duplicate model logic in a front end.
- Features that are shown but not built go in `aphiam/run/development.py` and stop with
  `InDevelopment`. Keep their command and option so the app can list them.
- Do not hardcode absolute or machine-specific paths. Use `aphiam.config.paths`.
- Nothing generated is tracked: `.cache/`, `results/`, and everything in `scenarios/`
  except its README. Check `git status` after running anything.
- Credentials live in `.env` (never committed) and go only to the data package that asks.
  Never print, log, or record them.
- Delete superseded code and outputs rather than leaving them in place (Git keeps the
  history), and say so in the summary.
- Keep the docs in step with each change. That means the README layout, `docs/regions.md`,
  `docs/schemas/`, and `src/aphiam/health/README.md` for anything about the health method.
- Check the `docs/roadmap.md` item you are working on. Update the roadmap when work is
  finished (delete the item) or a new task is agreed. Work on the app follows
  `docs/app.md`. Follow `docs/how-to/releasing.md` for every release, including its check
  of upstream sources (Global InMAP, population projections, data packages).
- **Decisions.** Every modeling or interface choice is a row of `docs/decisions.csv`, with
  the same columns as nzk-emissions' and IDs `aphiam-<topic letter><n>`: S schemas, H
  health, M comparison with monitors, R runs and their records, L repository layout. A rule
  the code applies that the project owner has not confirmed is `open`. Code cites a decision
  as `aphiam-ID (short-name)`.
- **Terminology.** Use the terms in `docs/glossary.md`, and cite the source it gives at
  first use. Its BibTeX is in `docs/glossary.bib`. Add a new term, or a change to one, by
  pull request, with the term, its definition, a source you checked with a locator and
  quote, and the old words it replaces. Use the same pull request that first uses the term.
  When that pull request is in another repository, open one here alongside it.
- Work on a branch in its own git worktree, never in the main checkout, which another
  session may be using. Worktrees go outside the repository, in the NZK folder's
  `.worktrees/APHIAM-<branch>`, and are removed once their branch is merged.
