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
    aphiam run all                  activity → emissions → InMAP → correct → health → compare
                                    → report
    aphiam run health               one step (see ``aphiam run --help`` for options)
    aphiam run inmap --cluster folder   write InMAP's jobs as a folder for a Slurm cluster
    aphiam cluster collect <folder>  check a cluster folder's outputs and bring them into the run
    aphiam cluster setup            check the cluster (CLUSTER_LOGIN, CLUSTER_ROOT in .env)
    aphiam cluster run [<folder>]   copy the newest (or named) cluster folder over and submit it
    aphiam cluster status           how each task stands (also send, submit, fetch)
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
import os
from pathlib import Path
import signal
import sys

from aphiam.analysis import ANALYSES
from aphiam.config.paths import SCENARIO_RUNS_DIR, SCENARIOS_DIR
from aphiam.health.population import SOURCES as POPULATION_SOURCES
from aphiam.run import credentials, history, providers
from aphiam.run.development import InDevelopment
from aphiam.run.steps import (
    AFTER_INMAP,
    CLUSTER_MODES,
    INTERMEDIATE,
    MAX_ITERATIONS,
    STEPS,
    RunOptions,
    parse_keep,
    run_folder_lock,
    run_steps,
)


def _region_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--region", default="korea", help="configs/regions/<region>.yaml, or a path to one"
    )


def _json_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="print the result as JSON")


def _whole_number(minimum: int, maximum: int | None = None):
    """An argparse type for a count of ``minimum`` or more, and ``maximum`` or less."""

    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be {minimum} or more, not {value}")
        if maximum is not None and value > maximum:
            raise argparse.ArgumentTypeError(f"must be {maximum} or less")
        return value

    return parse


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
    run.add_argument(
        "--iterations",
        type=_whole_number(0, MAX_ITERATIONS),
        default=0,
        help="0 runs InMAP to convergence",
    )
    run.add_argument(
        "--workers", type=_whole_number(1), default=1, help="InMAP simulations in parallel"
    )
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
        help="where emission masses come from: the region's emissions package, or GCAM's own "
        "non-CO2 output, spatially allocated by the package (needs gcam_mass_args). Default: "
        "the region config's emissions.mass, else package",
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
        "--cluster",
        choices=CLUSTER_MODES,
        help="folder: write InMAP's jobs as a folder to submit on a Slurm cluster "
        "(docs/how-to/run_on_a_cluster.md); submit is in development",
    )
    run.add_argument(
        "--cluster-config",
        default="della",
        help="configs/clusters/<name>.yaml: the cluster and the resources per job",
    )

    cluster = commands.add_parser(
        "cluster", help="the InMAP jobs of a cluster folder (--cluster folder)"
    )
    cluster_actions = cluster.add_subparsers(dest="cluster_action", required=True)
    collect = cluster_actions.add_parser(
        "collect", help="check every task's output and log, then place them in the run"
    )
    collect.add_argument("folder", type=Path, help="the cluster folder, copied back")
    collect.add_argument("--run-dir", type=Path, help="default: the run the folder was written in")
    setup = cluster_actions.add_parser(
        "setup",
        help="check the login and, on the cluster, Python, APHIAM and InMAP, and print the fixes",
    )
    setup.add_argument("--cluster-config", default="della", help="configs/clusters/<name>.yaml")
    setup.add_argument("--dry-run", action="store_true", help="print the commands, run none")
    remote_help = {
        "send": "copy a cluster folder to the cluster (rsync)",
        "submit": "submit a cluster folder's job array there (sbatch) and record the job ID",
        "run": "send, then submit: the usual way to start a cluster run",
        "status": "how each task of a submitted folder stands (squeue, sacct)",
        "fetch": "copy a cluster folder's outputs back (rsync), then collect them",
    }
    for name, text in remote_help.items():
        action = cluster_actions.add_parser(name, help=text)
        action.add_argument(
            "folder",
            type=Path,
            nargs="?",
            help="the cluster folder (default: the newest in the run's inmap/cluster/)",
        )
        _region_argument(action)
        action.add_argument("--run-dir", type=Path, help="default results/runs/aphiam/<region>")
        action.add_argument("--dry-run", action="store_true", help="print the commands, run none")
        if name in {"submit", "run"}:
            action.add_argument(
                "--tasks", help="only these array tasks, such as 3,7 (to run failed ones again)"
            )
    task = cluster_actions.add_parser(
        "task", help="run one task of a cluster folder (the job array's script calls this)"
    )
    task.add_argument("folder", type=Path)
    task.add_argument("index", type=int, help="the array task ID")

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
        declared = sorted(
            {item.env for provider in region.providers.values() for item in provider.credentials}
        )
        if args.name not in declared:
            raise credentials.CredentialError(
                f"{args.name} is not a key {region.label} uses. "
                f"It uses {', '.join(declared) or 'none'}"
            )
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
        cluster_config=args.cluster_config,
    )
    steps = STEPS if args.step == "all" else (args.step,)
    run_steps(region, steps, options)


def _print_collected(result: dict) -> None:
    print(
        f"collected {result['jobs']} InMAP simulations of {result['run_id']} into "
        f"{result['run_dir']}"
    )
    if result["replaced"]:
        print(f"replaced the earlier InMAP outputs of {', '.join(result['replaced'])}")
    for warning in result["warnings"]:
        print(f"warning: {warning}")
    options = f"--region {result['region']} --run-dir {result['run_dir']}"
    later = ", then ".join(f"`aphiam run {step} {options}`" for step in AFTER_INMAP)
    print(
        f"next: {later}. The correct step needs the files its region's correction block "
        "names, and is skipped for a region without one."
    )


def _shown(path: Path) -> str:
    """A path as the user typed it from the checkout: relative when it can be."""
    with contextlib.suppress(ValueError):
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    return str(path)


def _parse_tasks(text: str | None) -> list[int] | None:
    if text is None:
        return None
    try:
        return [int(part) for part in text.split(",") if part.strip()]
    except ValueError:
        raise ValueError(
            f"--tasks takes task numbers separated by commas, such as 3,7, not {text!r}"
        )


def _print_status(rows: list[dict], folder: str) -> None:
    print(f"{'task':>4}  {'scenario':<16} {'year':<5} {'job':<10} state")
    for row in rows:
        state = (
            row["group"]
            if row["group"] == row["state"].lower()
            else (f"{row['group']} ({row['state']})")
        )
        print(
            f"{row['task']:>4}  {row['scenario']:<16} {row['year']:<5} "
            f"{row['job_id'] or '-':<10} {state}"
        )
    counts: dict[str, list[int]] = {}
    for row in rows:
        counts.setdefault(row["group"], []).append(row["task"])
    print(", ".join(f"{len(tasks)} {group}" for group, tasks in counts.items()))
    failed = counts.get("failed", []) + counts.get("not submitted", [])
    if failed:
        tasks = ",".join(map(str, sorted(failed)))
        print(
            f"next: see {folder}/logs/ once fetched, then run them again with "
            f"`make della FOLDER={folder} TASKS={tasks}`"
        )
    elif set(counts) == {"done"}:
        print(
            f"next: `make della-fetch FOLDER={folder}` copies the outputs back and collects them"
        )
    else:
        print("next: check again later. Each task takes hours.")


def _remote(args: argparse.Namespace) -> None:
    from aphiam.inmap import cluster, remote

    settings = remote.read_settings()
    if args.cluster_action == "setup":
        if not remote.setup(settings, args.cluster_config, dry_run=args.dry_run):
            raise SystemExit(1)
        return
    folder = args.folder
    if folder is None:
        run_dir = args.run_dir or SCENARIO_RUNS_DIR / providers.load_region(args.region).name
        folder = remote.latest_folder(run_dir)
        print(f"the newest cluster folder: {_shown(folder)}")
    spot = remote.target(folder, settings)
    shown = _shown(spot.folder)
    action, dry = args.cluster_action, args.dry_run
    tasks = _parse_tasks(args.tasks) if action in {"submit", "run"} else None
    if action in {"submit", "run"}:
        remote.check_new_submission(spot, tasks)
    if action in {"send", "run"}:
        remote.send(spot, dry_run=dry)
        if not dry:
            print(f"sent {shown} to {settings.login}:{spot.remote}")
    if action in {"submit", "run"}:
        job = remote.submit(spot, tasks, dry_run=dry)
        if job:
            print(f"submitted job {job} ({len(spot.manifest['jobs'])} tasks in the folder)")
            print(
                f"next: `make della-status FOLDER={shown}` (or `aphiam cluster status {shown}`) "
                f"to watch it, then `make della-fetch FOLDER={shown}` once every task is done"
            )
    if action == "status":
        rows = remote.status(spot, dry_run=dry)
        if rows is not None:
            _print_status(rows, shown)
    if action == "fetch":
        remote.fetch(spot, dry_run=dry)
        if dry:
            print(f"then: aphiam cluster collect {shown}")
            return
        _print_collected(cluster.collect(spot.folder, args.run_dir))


def _cluster(args: argparse.Namespace) -> None:
    from aphiam.inmap import cluster

    if args.cluster_action == "task":
        state = cluster.run_task(args.folder, args.index)
        print(
            f"{state['scenario']} {state['year']}: {state['status']}, "
            f"{state['validated_output_cells']} cells, last logged iteration "
            f"{state['cluster'].get('last_logged_iteration')}"
        )
    elif args.cluster_action == "collect":
        _print_collected(cluster.collect(args.folder, args.run_dir))
    else:
        _remote(args)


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
    elif args.command == "cluster":
        _cluster(args)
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
            with run_folder_lock(run_dir):
                result = write_methods(run_dir, region)
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                print(result["markdown"])
        elif args.command == "analysis":
            from importlib import import_module

            run_dir = (args.run_dir or SCENARIO_RUNS_DIR / region.name).resolve()
            with run_folder_lock(run_dir):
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
    # As load_dotenv would, but without the names that would steer every later command.
    for name, value in credentials.file_values().items():
        os.environ.setdefault(name, value)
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
