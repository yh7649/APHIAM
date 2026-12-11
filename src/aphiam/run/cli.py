"""``aphiam``: the command line, and the engine any app front end calls.

    aphiam install                  install the region's pinned data packages
    aphiam check                    compare installed data packages with their pins
    aphiam keys                     which credentials the packages need, and which are set
    aphiam keys set KOSIS_API_KEY   store a credential in .env (value from stdin, never shown)
    aphiam inmap                    install InMAP and its data (says the size first)
    aphiam inmap --check-newer      ask GitHub whether a newer Global InMAP exists
    aphiam scenarios                list the scenarios dropped into scenarios/
    aphiam scenarios add <path>     copy a GCAM file or BaseX folder in (--link to link)
    aphiam scenarios remove <name>  clear one (--all for every one, --yes to delete copies)
    aphiam run all                  activity → emissions → InMAP → health → compare → report
    aphiam run health               one step (see ``aphiam run --help`` for options)
    aphiam methods                  the methods paragraph and bibliography of a finished run
    aphiam analysis sensitivity     analyses on a finished run (in development)
    aphiam check-package DIR        check a data package's output against its schema
    aphiam history                  every command run, with its outcome and log
    aphiam demo                     write the synthetic example region and run
    aphiam app                      the local web app (a preview, not ready in v1)

Every command is recorded in ``.cache/history/`` with its output (``aphiam history``).
Credentials the data packages need (``KOSIS_API_KEY`` for Korea's health data, say) go in
``.env`` at the project root, or the environment. APHIAM passes them to the package that
asked and nowhere else.
"""

from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
import signal
import sys

from dotenv import load_dotenv

from aphiam.analysis import ANALYSES
from aphiam.config.paths import SCENARIO_RUNS_DIR, SCENARIOS_DIR
from aphiam.health.population import SOURCES as POPULATION_SOURCES
from aphiam.run import credentials, history, providers
from aphiam.run.development import InDevelopment
from aphiam.run.steps import CLUSTER_MODES, INTERMEDIATE, STEPS, RunOptions, parse_keep, run_steps


def _region_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--region", default="korea", help="configs/regions/<region>.yaml, or a path to one"
    )


def _json_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="print the result as JSON")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aphiam", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    install = commands.add_parser("install", help="install the region's pinned data packages")
    _region_argument(install)
    install.add_argument("--role", action="append", help="only these roles")
    install.add_argument(
        "--source",
        action="append",
        default=[],
        help="ROLE=PATH_OR_URL to install a local checkout or another ref instead",
    )
    check = commands.add_parser("check", help="compare installed data packages with the pins")
    _region_argument(check)
    _json_argument(check)

    keys = commands.add_parser("keys", help="the credentials the region's packages need")
    _region_argument(keys)
    _json_argument(keys)
    keys_commands = keys.add_subparsers(dest="keys_command")
    keys_set = keys_commands.add_parser(
        "set", help="store a credential in .env; the value is read from stdin, never shown"
    )
    keys_set.add_argument("name", help="e.g. KOSIS_API_KEY")

    inmap = commands.add_parser("inmap", help="install InMAP and its model data")
    _region_argument(inmap)
    inmap.add_argument("--yes", action="store_true", help="do not ask before downloading")
    inmap.add_argument("--force", action="store_true", help="download and unpack again")
    inmap.add_argument(
        "--check-newer",
        action="store_true",
        help="ask GitHub whether a newer Global InMAP exists than the pinned one (no install)",
    )
    _json_argument(inmap)

    scenarios = commands.add_parser(
        "scenarios", help="list, add or remove the GCAM scenarios in scenarios/"
    )
    scenarios.add_argument("--scenarios-dir", type=Path, default=SCENARIOS_DIR)
    actions = scenarios.add_subparsers(dest="scenarios_action", metavar="{add,remove}")
    add = actions.add_parser(
        "add", help="copy a GCAM .xml/.zip file or BaseX database folder into the folder"
    )
    add.add_argument("paths", type=Path, nargs="+", metavar="PATH")
    add.add_argument(
        "--label",
        help="the scenario's label, for a single PATH (default: its file or folder name)",
    )
    how = add.add_mutually_exclusive_group()
    how.add_argument("--link", action="store_true", help="link to it instead of copying it")
    how.add_argument("--move", action="store_true", help="move it in instead of copying it")
    remove = actions.add_parser(
        "remove", help="clear scenarios from the folder (deleting a copy needs --yes)"
    )
    remove.add_argument("names", nargs="*", metavar="NAME")
    remove.add_argument("--all", action="store_true", help="every scenario in the folder")
    remove.add_argument("--yes", action="store_true", help="also delete copies in the folder")
    for action in (add, remove):
        # Accepted after the action too, and argparse.SUPPRESS keeps the one given before it.
        action.add_argument("--scenarios-dir", type=Path, default=argparse.SUPPRESS)

    run = commands.add_parser("run", help="run steps of the model")
    run.add_argument("step", choices=(*STEPS, "all"))
    _region_argument(run)
    run.add_argument("--scenarios-dir", type=Path, default=SCENARIOS_DIR)
    run.add_argument("--run-dir", type=Path, help="default results/runs/aphiam/<region>")
    run.add_argument("--reference", help="the scenario every other one is compared with")
    run.add_argument("--iterations", type=int, default=0, help="0 runs InMAP to convergence")
    run.add_argument("--workers", type=int, default=1, help="InMAP simulations in parallel")
    run.add_argument(
        "--population",
        choices=POPULATION_SOURCES,
        help="gcam (recommended): GCAM's totals split by the health baseline; "
        "baseline: the baseline's own counts",
    )
    run.add_argument("--power-sector", choices=("gcam", "macro"), help="macro is in development")
    run.add_argument(
        "--emissions-mass",
        choices=("package", "gcam"),
        help="where emission masses come from: the region's emissions package (default), or "
        "GCAM's own non-CO2 output, spatially allocated by the package (needs gcam_mass_args)",
    )
    run.add_argument("--emissions-workspace", type=Path, help="reuse an emissions workspace")
    run.add_argument("--rebuild-data", action="store_true", help="rebuild fixed datasets")
    run.add_argument("--allow-unpinned", action="store_true")
    run.add_argument(
        "--keep",
        action="append",
        metavar="STEP",
        help=f"intermediate outputs to keep: {', '.join(INTERMEDIATE)}, all or none "
        "(default: all; name fewer to delete the rest); the results always stay",
    )
    run.add_argument(
        "--cluster", choices=CLUSTER_MODES, help="run InMAP on a cluster (in development)"
    )

    methods = commands.add_parser(
        "methods", help="the methods paragraph and bibliography of a finished run"
    )
    _region_argument(methods)
    methods.add_argument("--run-dir", type=Path)
    _json_argument(methods)

    analysis = commands.add_parser("analysis", help="analyses of a finished run")
    analysis.add_argument("name", choices=ANALYSES)
    _region_argument(analysis)
    analysis.add_argument("--run-dir", type=Path)

    package = commands.add_parser(
        "check-package", help="check a data package's output folder against its schema"
    )
    package.add_argument("directory", type=Path, help="the folder holding manifest.json")
    package.add_argument("--schema", help="expected schema, e.g. aphiam/health-baseline/1")
    _json_argument(package)

    log = commands.add_parser("history", help="every command run, newest last")
    log.add_argument("--limit", type=int, default=50)
    _json_argument(log)

    demo = commands.add_parser("demo", help="write the synthetic example region and run")
    demo.add_argument("--force", action="store_true", help="write it again")

    app = commands.add_parser("app", help="start the local web app (a preview, not ready in v1)")
    app.add_argument("--port", type=int, default=8765)
    app.add_argument("--no-browser", action="store_true", help="only print the URL")
    app.add_argument("--region", help="the region to open with")
    app.add_argument("--demo", action="store_true", help="open with the synthetic example")
    app.add_argument("--host", default="127.0.0.1", help=argparse.SUPPRESS)
    return parser


def _install_inmap(region: providers.Region, *, yes: bool, force: bool) -> None:
    from aphiam.inmap.installation import install_global_inmap, install_notice, load_settings

    settings = load_settings(str(region.settings.get("inmap", "global_inmap")))
    print(install_notice(settings))
    if not yes and sys.stdin.isatty():
        if input("Continue? [y/N] ").strip().lower() not in {"y", "yes"}:
            raise SystemExit("InMAP not installed.")
    manifest = install_global_inmap(settings, force=force)
    print(f"InMAP ready: {manifest['executable']}")


def _check_newer_inmap(region: providers.Region, *, as_json: bool) -> None:
    from aphiam.inmap.installation import check_newer, load_settings

    settings = load_settings(str(region.settings.get("inmap", "global_inmap")))
    result = check_newer(settings)
    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print(result["text"])


def _keys(args: argparse.Namespace, region: providers.Region) -> None:
    if args.keys_command == "set":
        value = credentials.read_value(args.name)
        path = credentials.store(args.name, value)
        print(f"{args.name} saved to {path.name}")
        return
    rows = credentials.status(region)
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print(f"{region.label}: its packages name no credentials")
    for row in rows:
        state = "set" if row["set"] else "MISSING"
        print(f"{row['env']:24} {row['package']:16} {state}  {row['description']}")


def _run(args: argparse.Namespace, region: providers.Region) -> None:
    options = RunOptions(
        run_dir=(args.run_dir or SCENARIO_RUNS_DIR / region.name).resolve(),
        scenarios_dir=args.scenarios_dir,
        reference=args.reference,
        iterations=args.iterations,
        workers=args.workers,
        population=args.population,
        power_sector=args.power_sector,
        emissions_mass=args.emissions_mass,
        emissions_workspace=args.emissions_workspace,
        allow_unpinned=args.allow_unpinned,
        rebuild_data=args.rebuild_data,
        keep=parse_keep(args.keep),
        cluster=args.cluster,
    )
    steps = STEPS if args.step == "all" else (args.step,)
    run_steps(region, steps, options)


def _dispatch(args: argparse.Namespace) -> None:
    if args.command == "scenarios":
        from aphiam.gcam import scenarios as gcam_scenarios

        action = getattr(args, "scenarios_action", None)
        if action == "add":
            how = "link" if args.link else "move" if args.move else "copy"
            if args.label and len(args.paths) > 1:
                raise ValueError("--label names one scenario; add the others separately")
            verb = {"link": "linked", "copy": "copied", "move": "moved in"}[how]
            for path in args.paths:
                target = gcam_scenarios.add(path, args.scenarios_dir, label=args.label, how=how)
                print(f"{verb} {path.name} as {args.scenarios_dir.name}/{target.name}")
        elif action == "remove":
            if not args.names and not args.all:
                raise ValueError("name the scenarios to remove, or use --all")
            for line in gcam_scenarios.remove(
                args.names, args.scenarios_dir, everything=args.all, yes=args.yes
            ):
                print(line)
        else:
            gcam_scenarios.main(["--scenarios-dir", str(args.scenarios_dir), "--list"])
    elif args.command == "history":
        if args.json:
            print(json.dumps([e.to_dict() for e in history.read(args.limit)], indent=2))
        else:
            history.print_history(args.limit)
    elif args.command == "check-package":
        from aphiam.run.check_package import check_package, print_report

        report = check_package(args.directory, expected_schema=args.schema)
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print_report(report)
        if not report["ok"]:
            raise SystemExit(1)
    elif args.command == "demo":
        from aphiam.app.demo import write_example

        example = write_example(force=args.force)
        print(f"synthetic example in {example.root}; run `aphiam app --demo` to open it")
    elif args.command == "app":
        from aphiam.app import serve

        serve(
            port=args.port,
            host=args.host,
            open_browser=not args.no_browser,
            region=args.region,
            demo=args.demo,
        )
    else:
        region = providers.load_region(args.region)
        if args.command in {"install", "check"}:
            roles = getattr(args, "role", None) or sorted(region.providers)
            if args.command == "install":
                sources = providers.parse_sources(args.source)
                for role in roles:
                    providers.install(region.provider(role), source=sources.get(role))
            if getattr(args, "json", False):
                print(json.dumps(providers.status(region, roles), indent=2))
            else:
                providers.print_status(region, roles)
        elif args.command == "keys":
            _keys(args, region)
        elif args.command == "inmap":
            if args.check_newer:
                _check_newer_inmap(region, as_json=args.json)
            else:
                _install_inmap(region, yes=args.yes, force=args.force)
        elif args.command == "methods":
            from aphiam.run.methods import write_methods

            run_dir = (args.run_dir or SCENARIO_RUNS_DIR / region.name).resolve()
            result = write_methods(run_dir, region)
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                print(result["markdown"])
        elif args.command == "analysis":
            from importlib import import_module

            run_dir = (args.run_dir or SCENARIO_RUNS_DIR / region.name).resolve()
            import_module(f"aphiam.analysis.{args.name}").run(run_dir)
        else:
            _run(args, region)


def _cancel_on_sigterm() -> None:
    """Let a cancel (SIGTERM, as the app sends) end the command like Ctrl-C does."""

    def handler(signum, frame):  # noqa: ARG001
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, handler)
    except (ValueError, OSError):
        pass  # not the main thread, or a platform without SIGTERM


def main(argv: list[str] | None = None) -> None:
    load_dotenv(credentials.env_file())
    argv = list(sys.argv[1:] if argv is None else argv)
    # The app is not a step of the work, so only the commands run from it are recorded.
    recording = history.recording(argv) if argv[:1] != ["app"] else contextlib.nullcontext()
    with recording:
        args = build_parser().parse_args(argv)
        if args.command != "app":
            _cancel_on_sigterm()
        try:
            _dispatch(args)
        except InDevelopment as error:
            raise SystemExit(f"in development: {error}") from error
        except KeyboardInterrupt:
            raise SystemExit("cancelled") from None
        except (
            providers.ProviderError,
            credentials.CredentialError,
            FileNotFoundError,
            ValueError,
            RuntimeError,
        ) as error:
            raise SystemExit(f"error: {error}") from error


if __name__ == "__main__":
    main()
