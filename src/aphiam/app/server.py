"""The app's server: one page, a JSON API for its screens, and the command routes.

Routes, all under the token (``GET /?token=...`` sets the cookie the page then uses):

- ``/``: the single page (``templates/index.html``).
- ``/api/state``, ``/api/region``, ``/api/notice``: the app's own state.
- ``/api/setup``, ``/api/scenarios``, ``/api/run``, ``/api/results``..., ``/api/analysis``,
  ``/api/history``, ``/api/settings``, ``/api/build``: what each screen shows.
- ``/api/commands``: start an ``aphiam`` command, list them, follow one (server-sent
  events), cancel one. ``/api/run/command`` and ``/api/keys`` build the arguments for the
  Run screen's buttons and the Settings screen's key fields, then start them the same way.

The server binds to 127.0.0.1 only, and every request needs the token. The Host check, an
Origin check that accepts only the app's own scheme, host and port, and the SameSite cookie
refuse cross-site requests. No other page may show the app in a frame.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
import json
import mimetypes
import os
from pathlib import Path
import secrets
import shutil
from typing import Any

from aphiam import __version__
from aphiam.app import STATIC_DIR, TEMPLATES_DIR, state
from aphiam.app.commands import CommandError, Runner, parse_typed
from aphiam.app.state import load_settings, save_settings
from aphiam.config.paths import APP_CACHE_DIR, PROJECT_ROOT, SCENARIO_RUNS_DIR
from aphiam.run import credentials, development, history, outputs, providers

COOKIE = "aphiam_token"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
FRAME_HEADERS = [
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"frame-ancestors 'none'"),
]
MAX_ARGUMENTS = 1000
MAX_COMMAND_CHARACTERS = 100_000


def cookie_name(port: int | str) -> str:
    """The cookie for the app on this port. Cookies ignore the port, so two apps, or any
    other local server, would otherwise overwrite each other's."""
    return f"{COOKIE}_{port}"


def sets_a_key(argv: list[str]) -> bool:
    """Whether a command could carry a key's value. From the command box, `keys` only shows
    which keys are set: it takes its options and nothing else. The CLI records a command
    before it parses it, so `keys set`, or a misspelling of it, would put a typed value in
    the history."""
    if not argv or argv[0].lower() != "keys":
        return False
    rest = iter(argv[1:])
    for part in rest:
        if not part.startswith("-"):
            return True
        if "=" not in part and len(part) > 2 and "--region".startswith(part):
            next(rest, None)  # the region's name
    return False


def _local_host(value: str) -> bool:
    host = value.strip().lower()
    if host.startswith("["):
        host = host.split("]")[0] + "]"
    else:
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return host in LOCAL_HOSTS


class TokenMiddleware:
    """Refuse every request that does not carry the token, and anything cross-site. The
    token lives in a cookie and works until the app stops, aphiam-R12
    (app-token-in-a-cookie-until-the-app-stops)."""

    def __init__(self, app, token: str) -> None:
        self.app = app
        self.token = token

    def matches(self, presented: str) -> bool:
        # Bytes, because compare_digest refuses a str with non-ASCII characters.
        return secrets.compare_digest(presented.encode(), self.token.encode())

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_frame_headers(message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + FRAME_HEADERS
            await send(message)

        await self.checked(scope, receive, send_with_frame_headers)

    async def checked(self, scope, receive, send) -> None:
        from starlette.requests import Request
        from starlette.responses import JSONResponse, RedirectResponse

        request = Request(scope, receive)
        host = request.headers.get("host", "")
        if host and not _local_host(host):
            await JSONResponse({"error": "the app answers only on this machine"}, 403)(
                scope, receive, send
            )
            return
        # A page on another port of 127.0.0.1 is the same site but not the same origin, so
        # the port counts too.
        origin = request.headers.get("origin")
        if origin is not None and origin.lower() != f"http://{host.lower()}":
            await JSONResponse({"error": "cross-site request refused"}, 403)(scope, receive, send)
            return
        cookie = cookie_name((scope.get("server") or ("", ""))[1])
        query_token = request.query_params.get("token")
        if request.url.path == "/" and query_token:
            if self.matches(query_token):
                response = RedirectResponse("/", status_code=303)
                response.set_cookie(cookie, self.token, httponly=True, samesite="strict", path="/")
            else:
                response = JSONResponse({"error": "wrong token"}, 403)
            await response(scope, receive, send)
            return
        presented = (
            request.cookies.get(cookie)
            or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        )
        if not self.matches(presented):
            if request.url.path == "/":
                from starlette.responses import HTMLResponse

                page = (
                    "<!doctype html><meta charset='utf-8'><title>APHIAM</title>"
                    '<body style=\'font:16px/1.5 "IBM Plex Sans",Arial,sans-serif;'
                    "color:#000;background:#fff;margin:48px;max-width:40rem'>"
                    "<h1 style='font-size:28px;margin:0 0 16px;padding-bottom:10px;"
                    "border-bottom:4px solid #000'>APHIAM app</h1><p>This page needs the link that "
                    "<code>aphiam app</code> printed in the terminal, which carries the "
                    "token. Open that link.</p></body>"
                )
                await HTMLResponse(page, 403)(scope, receive, send)
            else:
                await JSONResponse({"error": "missing or wrong token"}, 403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def too_wide(folder: Path) -> bool:
    """Whether the app refuses this folder as a run or scenarios folder: a file system's
    root, the home folder, or the project folder or one that holds it. The app shows the
    files in these folders, so one of these would show files far beyond a run's, such as
    the project's code or the user's documents. The command line still takes any folder.
    aphiam-R11 (app-refuses-wide-folders)."""
    project = PROJECT_ROOT.resolve()
    return folder in {Path(folder.anchor), Path.home().resolve(), project, *project.parents}


def create_app(
    *,
    token: str,
    region: str | None = None,
    demo: bool = False,
    runner: Runner | None = None,
    settings_dir: Path = APP_CACHE_DIR,
):
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import (
        FileResponse,
        HTMLResponse,
        JSONResponse,
        PlainTextResponse,
        StreamingResponse,
    )
    from starlette.routing import Mount, Route
    from starlette.staticfiles import StaticFiles

    if demo:
        from aphiam.app.demo import REGION as DEMO_REGION
        from aphiam.app.demo import write_example

        write_example()
        region = region or DEMO_REGION

    templates = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=select_autoescape(["html"])
    )
    runner = runner or Runner()
    settings = load_settings(settings_dir)
    if region:
        settings.region = region

    # ------------------------------------------------------------------ helpers

    def save() -> None:
        save_settings(settings, settings_dir)

    def current_region() -> state.RegionInfo:
        regions = state.list_regions()
        info = state.find_region(settings.region, regions)
        if info is None:
            raise providers.ProviderError("no region configs in configs/regions/")
        if settings.region != info.name:
            settings.region = info.name
        return info

    def load(info: state.RegionInfo) -> providers.Region:
        return providers.load_region(info.path)

    def folder_path(value: str) -> Path:
        """The folder a setting names, or a ValueError if APHIAM could not read it or the
        app refuses it (too_wide)."""
        try:
            target = (PROJECT_ROOT / value).resolve()
        except (ValueError, OSError) as problem:
            raise ValueError(f"{value[:80]!r} is not a usable folder") from problem
        if too_wide(target):
            raise ValueError(
                f"the app does not use {value[:80]!r}, because it is or holds the project "
                "or your home folder. Choose a folder below it."
            )
        try:
            target.stat()
        except FileNotFoundError:
            return target  # made when a command first writes to it
        except (ValueError, OSError) as problem:
            raise ValueError(f"{value[:80]!r} is not a usable folder") from problem
        if not target.is_dir() or not os.access(target, os.R_OK | os.X_OK):
            raise ValueError(f"APHIAM cannot read the folder {value[:80]!r}")
        return target

    def chosen_folder(folders: dict[str, str] | None, info: state.RegionInfo, default: Path):
        chosen = (folders or {}).get(info.name)
        if chosen:
            try:
                return folder_path(str(chosen))
            except ValueError:
                pass  # a saved folder that no longer works gives way to the default
        return default

    def run_dir(info: state.RegionInfo) -> Path:
        return chosen_folder(settings.run_dirs, info, SCENARIO_RUNS_DIR / info.name)

    def scenarios_dir(info: state.RegionInfo) -> Path:
        return chosen_folder(settings.scenarios_dirs, info, info.default_scenarios_dir)

    def selection(info: state.RegionInfo) -> dict[str, Any]:
        return dict((settings.selections or {}).get(info.name) or {})

    def unreadable(problem: OSError) -> str:
        return (
            f"APHIAM cannot read {problem.filename or 'the folder'}: {problem.strerror or problem}"
        )

    def scenario_screen(info: state.RegionInfo) -> dict[str, Any]:
        """The Scenarios screen. If a file in the folder cannot be read, the screen still
        shows the folder field, so the user can choose another folder."""
        folder = scenarios_dir(info)
        try:
            return state.scenarios(load(info), folder, selection(info))
        except OSError as problem:
            return {
                "scenarios_dir": state._portable(folder),
                "entries": [],
                "scenarios": [],
                "error": unreadable(problem),
            }

    def error(message: str, status: int = 400) -> JSONResponse:
        return JSONResponse({"error": message}, status)

    def wrap(handler):
        async def inner(request: Request):
            try:
                return await handler(request)
            except providers.ProviderError as problem:
                return error(str(problem))
            except CommandError as problem:
                return error(str(problem), 409)
            except (ValueError, FileNotFoundError) as problem:
                return error(str(problem), 400 if isinstance(problem, ValueError) else 404)
            except Exception as problem:  # the page shows the reason, not a bare 500
                return error(f"{type(problem).__name__}: {problem}", 500)

        return inner

    async def body(request: Request) -> dict[str, Any]:
        raw = await request.body()
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw)
        except ValueError as problem:
            raise ValueError("the request body is not valid JSON") from problem
        if not isinstance(data, dict):
            raise ValueError("the request body must be a JSON object")
        return data

    def job_json(job, **extra) -> JSONResponse:
        return JSONResponse({"job": job.to_dict(), **extra})

    # ------------------------------------------------------------------ page and state

    async def index(request: Request):
        info = None
        try:
            info = current_region()
        except providers.ProviderError:
            pass
        page = templates.get_template("index.html").render(
            version=__version__,
            region=info.to_dict() if info else None,
            notice_accepted=bool(settings.notice_accepted_at),
            notice=state.NOTICE,
            synthetic_banner=state.SYNTHETIC_BANNER,
        )
        return HTMLResponse(page)

    async def get_state(request: Request):
        regions = state.list_regions()
        info = state.find_region(settings.region, regions)
        return JSONResponse(
            {
                "version": __version__,
                "regions": [r.to_dict() for r in regions],
                "region": info.to_dict() if info else None,
                "notice_accepted": bool(settings.notice_accepted_at),
                "notice": state.NOTICE,
                "synthetic_banner": state.SYNTHETIC_BANNER,
                "running": [job.to_dict() for job in runner.running()],
                "demo_available": any(r.synthetic for r in regions),
                "project_root": str(PROJECT_ROOT),
            }
        )

    async def set_region(request: Request):
        name = (await body(request)).get("region")
        if not isinstance(name, str) or not name:
            return error("choose a region")
        info = state.find_region(name, state.list_regions())
        if info is None or info.name != name:
            return error(f"no region {name!r}", 404)
        settings.region = info.name
        save()
        return JSONResponse({"region": info.to_dict()})

    async def accept_notice(request: Request):
        settings.notice_accepted_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save()
        return JSONResponse({"notice_accepted": True})

    # ------------------------------------------------------------------ screens

    async def get_setup(request: Request):
        info = current_region()
        return JSONResponse(state.setup(load(info), info))

    async def get_scenarios(request: Request):
        return JSONResponse(scenario_screen(current_region()))

    async def choose_scenario_path(request: Request):
        from starlette.concurrency import run_in_threadpool

        data = await body(request)
        kind = "folder" if data.get("kind") == "folder" else "file"
        prompt = str(data.get("prompt") or "Choose a GCAM scenario")[:200]
        return JSONResponse(await run_in_threadpool(state.choose_path, kind, prompt))

    async def upload_scenario_file(request: Request):
        batch = request.query_params.get("batch", "")
        if request.method == "DELETE":
            folder = state.upload_target(batch, "x").parent
            shutil.rmtree(folder, ignore_errors=True)
            return JSONResponse({"removed": True})
        target = state.upload_target(batch, request.query_params.get("path", ""))
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        try:
            with target.open("wb") as handle:
                async for chunk in request.stream():
                    handle.write(chunk)
                    size += len(chunk)
        except BaseException:
            with suppress(OSError):  # a half-written file is not a scenario
                target.unlink()
            raise
        return JSONResponse({"bytes": size, "folder": str(state.UPLOADS_DIR / batch)})

    async def set_scenarios(request: Request):
        info = current_region()
        data = await body(request)
        chosen = selection(info)
        if "selected" in data:
            if not isinstance(data["selected"] or [], list):
                return error("selected must be a list")
            chosen["selected"] = [str(s) for s in data["selected"] or []]
        if "reference" in data:
            chosen["reference"] = str(data.get("reference") or "")
        if "scenarios_dir" in data:
            folder = str(data.get("scenarios_dir") or "").strip()
            dirs = dict(settings.scenarios_dirs or {})
            if folder:
                try:  # each file the screens read, not only the folder
                    state.scenarios(load(info), folder_path(folder), chosen)
                except OSError as problem:
                    raise ValueError(unreadable(problem)) from problem
                dirs[info.name] = folder
            else:
                dirs.pop(info.name, None)
            settings.scenarios_dirs = dirs
        settings.selections = {**(settings.selections or {}), info.name: chosen}
        save()
        return JSONResponse(scenario_screen(info))

    async def get_run(request: Request):
        info = current_region()
        try:
            workers = int(float(request.query_params.get("workers") or 1))
        except (ValueError, OverflowError):
            workers = 1
        return JSONResponse(
            state.run_screen(
                load(info),
                info,
                run_dir=run_dir(info),
                scenarios_dir=scenarios_dir(info),
                selection=selection(info),
                workers=min(max(1, workers), 256),
            )
        )

    async def start_run(request: Request):
        info = current_region()
        data = await body(request)
        step = data.get("step")
        if not isinstance(step, str):
            return error("choose a step")
        chosen = selection(info)
        argv = state.run_command(
            info,
            step,
            run_dir=run_dir(info),
            scenarios_dir=scenarios_dir(info),
            reference=data.get("reference") or chosen.get("reference"),
            population=data.get("population") or None,
            power_sector=data.get("power_sector") or None,
            emissions_mass=data.get("emissions_mass") or None,
            keep=data.get("keep"),
            iterations=data.get("iterations"),
            workers=data.get("workers"),
            rebuild_data=bool(data.get("rebuild_data")),
            allow_unpinned=bool(data.get("allow_unpinned")),
            cluster=data.get("cluster") or None,
        )
        if data.get("dry_run"):
            return JSONResponse({"argv": argv, "command": "aphiam " + " ".join(argv)})
        return job_json(runner.start(argv, note=str(data.get("note") or "")))

    async def get_results(request: Request):
        info = current_region()
        return JSONResponse(state.results(load(info), info, run_dir(info)))

    async def get_results_table(request: Request):
        info = current_region()
        params = dict(request.query_params)
        name = params.pop("name", "deaths")
        filters = {k: v for k, v in params.items() if k in {"level", "crf_id", "year", "scenario"}}
        rows = state.results_table(run_dir(info), name, **filters)
        return JSONResponse({"name": name, "rows": rows[:5000], "total": len(rows)})

    async def get_results_activity(request: Request):
        directory = run_dir(current_region())
        body = outputs.activity_summary(directory)
        scenario = request.query_params.get("scenario")
        if scenario and body.get("exists"):
            sector_type = request.query_params.get("sector_type") or None
            body["table"] = outputs.activity_table(directory, scenario, sector_type)
        return JSONResponse(body)

    async def get_results_emissions(request: Request):
        return JSONResponse(outputs.emissions_summary(run_dir(current_region())))

    async def get_results_inmap(request: Request):
        return JSONResponse(outputs.inmap_summary(run_dir(current_region())))

    async def get_results_file(request: Request):
        info = current_region()
        relative = request.query_params.get("path", "")
        target = state.safe_file(run_dir(info), relative)
        media = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return FileResponse(str(target), media_type=media)

    async def get_analysis(request: Request):
        info = current_region()
        outputs = state.run_outputs(run_dir(info))
        return JSONResponse(
            {
                "region": info.to_dict(),
                "region_argument": state.region_argument(info),
                "features": development.listed("analysis"),
                "run_exists": outputs["steps"]["health"],
                "synthetic": outputs["synthetic"] or info.synthetic,
            }
        )

    async def get_history(request: Request):
        limit = int(request.query_params.get("limit") or 200)
        return JSONResponse(
            {
                "entries": state.history_rows(limit),
                "file": state._portable(history.history_file()),
            }
        )

    async def get_history_log(request: Request):
        entry = history.find(request.path_params["id"])
        if entry is None:
            return error("no such command", 404)
        if not entry.log_path.is_file():
            return PlainTextResponse("(no log was written)")
        return PlainTextResponse(entry.log_path.read_text(encoding="utf-8", errors="replace"))

    async def get_settings(request: Request):
        info = current_region()
        return JSONResponse(state.settings_screen(load(info), info, run_dir(info)))

    async def set_settings(request: Request):
        info = current_region()
        data = await body(request)
        if "run_dir" in data:
            folder = str(data.get("run_dir") or "").strip()
            dirs = dict(settings.run_dirs or {})
            if folder:
                try:  # each file the screens read, not only the folder
                    state.run_outputs(folder_path(folder))
                except OSError as problem:
                    raise ValueError(unreadable(problem)) from problem
                dirs[info.name] = folder
            else:
                dirs.pop(info.name, None)
            settings.run_dirs = dirs
        save()
        return JSONResponse(state.settings_screen(load(info), info, run_dir(info)))

    async def set_key(request: Request):
        """Store a credential: the value goes to `aphiam keys set NAME` on stdin only."""
        info = current_region()
        data = await body(request)
        name = str(data.get("name") or "").strip()
        value = str(data.get("value") or "")
        if not name or not value.strip():
            return error("a key name and a value are needed")
        if name not in {row["env"] for row in credentials.status(load(info))}:
            return error(f"{name} is not a key this region uses")
        if any(c in value for c in "\r\n"):
            return error("a key is one line")
        argv = ["keys", "--region", state.region_argument(info), "set", name]
        return job_json(runner.start(argv, stdin_text=value, note="value sent on stdin"))

    async def get_build(request: Request):
        from aphiam.run.check_package import schema_documents

        regions_doc = PROJECT_ROOT / "docs" / "regions.md"
        return JSONResponse(
            {
                "schemas": schema_documents(),
                "regions_doc": regions_doc.read_text(encoding="utf-8")
                if regions_doc.is_file()
                else "",
                "example_config": (PROJECT_ROOT / "configs" / "regions" / "korea.yaml").read_text(
                    encoding="utf-8"
                )
                if (PROJECT_ROOT / "configs" / "regions" / "korea.yaml").is_file()
                else "",
            }
        )

    async def get_guide(request: Request):
        name = request.path_params["name"]
        if not name.replace("-", "").replace("_", "").isalnum():
            return error("no such page", 404)
        path = PROJECT_ROOT / "docs" / "guide" / f"{name}.md"
        if not path.is_file():
            return error("no such page", 404)
        return PlainTextResponse(path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ commands

    async def list_commands(request: Request):
        return JSONResponse({"jobs": [job.to_dict() for job in runner.list()]})

    async def start_command(request: Request):
        data = await body(request)
        if "argv" in data and not isinstance(data["argv"], list):
            return error("argv must be a list")
        if data.get("argv"):
            argv = [str(part) for part in data["argv"]]
        else:
            argv = parse_typed(str(data.get("command") or ""))
        if len(argv) > MAX_ARGUMENTS or sum(map(len, argv)) > MAX_COMMAND_CHARACTERS:
            return error("the command is too long")
        if argv and argv[0] == "app":
            return error("the app is already running", 409)
        if sets_a_key(argv):
            return error("use the Settings screen to enter a key. It is never typed in the log")
        return job_json(runner.start(argv, note=str(data.get("note") or "")))

    async def get_command(request: Request):
        job = runner.get(request.path_params["id"])
        if job is None:
            return error("no such command", 404)
        since = max(0, int(request.query_params.get("from") or 0))
        return JSONResponse({"job": job.to_dict(lines=True, since=since)})

    async def cancel_command(request: Request):
        return job_json(runner.cancel(request.path_params["id"]))

    async def stream_command(request: Request):
        job = runner.get(request.path_params["id"])
        if job is None:
            return error("no such command", 404)
        start = max(0, int(request.query_params.get("from") or 0))

        async def events():
            sent = start
            yield f"event: status\ndata: {json.dumps(job.to_dict())}\n\n"
            while True:
                lines = job.lines[sent:]
                if lines:
                    for line in lines:
                        yield f"data: {json.dumps(line)}\n\n"
                    sent += len(lines)
                if not job.running and sent >= len(job.lines):
                    yield f"event: done\ndata: {json.dumps(job.to_dict())}\n\n"
                    return
                if await request.is_disconnected():
                    return
                await asyncio.sleep(0.15)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    async def get_development(request: Request):
        return JSONResponse({"features": development.listed()})

    routes = [
        Route("/", index),
        Route("/api/state", wrap(get_state)),
        Route("/api/region", wrap(set_region), methods=["POST"]),
        Route("/api/notice", wrap(accept_notice), methods=["POST"]),
        Route("/api/setup", wrap(get_setup)),
        Route("/api/scenarios", wrap(get_scenarios)),
        Route("/api/scenarios", wrap(set_scenarios), methods=["POST"]),
        Route("/api/scenarios/choose", wrap(choose_scenario_path), methods=["POST"]),
        Route("/api/scenarios/upload", wrap(upload_scenario_file), methods=["POST", "DELETE"]),
        Route("/api/run", wrap(get_run)),
        Route("/api/run/command", wrap(start_run), methods=["POST"]),
        Route("/api/results", wrap(get_results)),
        Route("/api/results/table", wrap(get_results_table)),
        Route("/api/results/activity", wrap(get_results_activity)),
        Route("/api/results/emissions", wrap(get_results_emissions)),
        Route("/api/results/inmap", wrap(get_results_inmap)),
        Route("/api/results/file", wrap(get_results_file)),
        Route("/api/analysis", wrap(get_analysis)),
        Route("/api/history", wrap(get_history)),
        Route("/api/history/{id}/log", wrap(get_history_log)),
        Route("/api/settings", wrap(get_settings)),
        Route("/api/settings", wrap(set_settings), methods=["POST"]),
        Route("/api/keys", wrap(set_key), methods=["POST"]),
        Route("/api/build", wrap(get_build)),
        Route("/api/guide/{name}", wrap(get_guide)),
        Route("/api/development", wrap(get_development)),
        Route("/api/commands", wrap(list_commands)),
        Route("/api/commands", wrap(start_command), methods=["POST"]),
        Route("/api/commands/{id}", wrap(get_command)),
        Route("/api/commands/{id}/cancel", wrap(cancel_command), methods=["POST"]),
        Route("/api/commands/{id}/stream", wrap(stream_command)),
        Mount("/static", app=StaticFiles(directory=str(STATIC_DIR)), name="static"),
    ]

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            runner.shutdown()

    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.token = token
    app.state.runner = runner
    app.state.settings = settings
    wrapped = TokenMiddleware(app, token)
    wrapped.state = app.state  # type: ignore[attr-defined]
    return wrapped
