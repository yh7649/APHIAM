"""The APHIAM app: a local web front end to the ``aphiam`` command (``aphiam app``).

It is only a front end. Every action is an ``aphiam`` command run as a subprocess
(``commands.py``) and written to the command log with its output, as Stata does. A user who
learns the app has learned the CLI. What the screens show comes from the engine's own
functions (``state.py``): the region configs, ``aphiam check``'s status, the scenarios found,
a run folder's outputs, the command history and the in-development list.

The server (``server.py``, Starlette) binds to 127.0.0.1 only and refuses requests without
the random token it printed at start, because it runs commands. It sends nothing off the
machine. The page (``templates/index.html``, ``static/``) is one single-page interface with no
build step and no CDN, so a desktop window can host it later.

The app needs ``.venv/bin/pip install -e ".[app]"`` (Starlette, uvicorn, Jinja2). It is a
preview, not ready in v1, which ships the command line only (``docs/app.md``). ``serve`` says
so at start.
"""

from __future__ import annotations

import os
from pathlib import Path
import secrets
import shutil
import signal
import threading
import webbrowser

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"
PREVIEW_NOTICE = (
    "The app is a preview, not ready in v1. Run APHIAM with the `aphiam` commands "
    "(`aphiam --help`)."
)
INSTALL_HINT = (
    'The app needs its optional dependencies: run `.venv/bin/pip install -e ".[app]"` '
    "in the APHIAM folder and start it again."
)


def require_dependencies() -> None:
    """Say how to install the app's dependencies instead of failing with an ImportError."""
    missing = []
    for module in ("starlette", "uvicorn", "jinja2"):
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if missing:
        raise RuntimeError(f"{INSTALL_HINT} Missing: {', '.join(missing)}.")


def serve(
    *,
    port: int = 8765,
    host: str = "127.0.0.1",
    open_browser: bool = True,
    region: str | None = None,
    demo: bool = False,
    token: str | None = None,
) -> None:
    """Start the server on the user's own machine and open the app in the browser."""
    require_dependencies()
    import uvicorn

    from aphiam.app import state
    from aphiam.app.server import create_app

    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("the app binds to 127.0.0.1 only; it is local and private")
    token = token or secrets.token_urlsafe(24)
    # Remove uploads that a closed tab left staged. No page of an earlier app can use them.
    shutil.rmtree(state.UPLOADS_DIR, ignore_errors=True)
    app = create_app(token=token, region=region, demo=demo)
    url = f"http://{host}:{port}/?token={token}"
    print(PREVIEW_NOTICE)
    print(f"APHIAM app: {url}")
    # Flushed, so the link shows at once when the output goes to a file or a pipe.
    print(
        "Only this machine can reach it, and only with this URL. Press Ctrl-C to stop.",
        flush=True,
    )
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    if hasattr(signal, "SIGHUP"):
        # Closing the terminal then stops the app as Ctrl-C does, which cancels its commands.
        signal.signal(signal.SIGHUP, lambda *_: os.kill(os.getpid(), signal.SIGINT))
    # A few seconds for open command streams to end, so one Ctrl-C is enough.
    uvicorn.run(app, host=host, port=port, log_level="warning", timeout_graceful_shutdown=3)
