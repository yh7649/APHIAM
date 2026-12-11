from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path
import signal
import sys
import time

from dotenv import dotenv_values
import pytest

pytest.importorskip("starlette")
pytest.importorskip("httpx")

from starlette.testclient import TestClient  # noqa: E402

from aphiam.app import commands  # noqa: E402
from aphiam.app.server import create_app  # noqa: E402
from aphiam.run import history  # noqa: E402

TOKEN = "test-token"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(token=TOKEN, settings_dir=tmp_path / "app")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set("aphiam_token_8765", TOKEN)
        yield client


@pytest.fixture
def slow_runner(tmp_path: Path) -> commands.Runner:
    """A runner whose "python" sleeps, for cancel and overlap tests without real work."""
    script = tmp_path / "slow-python"
    script.write_text(f"#!/bin/sh\nexec {sys.executable} -c 'import time; time.sleep(60)'\n")
    script.chmod(0o755)
    return commands.Runner(python=str(script))


def test_requests_need_the_token_and_the_local_host(tmp_path: Path) -> None:
    app = create_app(token=TOKEN, settings_dir=tmp_path / "app")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/state").status_code == 403
        assert client.get("/").status_code == 403
        assert client.get("/?token=wrong").status_code == 403
        page = client.get("/?token=" + TOKEN, follow_redirects=False)
        assert page.status_code == 303 and "aphiam_token_8765=" in page.headers["set-cookie"]
        assert client.get("/api/state").status_code == 200
        assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 403
        assert (
            client.post(
                "/api/notice", json={}, headers={"origin": "http://evil.example"}
            ).status_code
            == 403
        )
        bearer = TestClient(app, base_url="http://localhost:8765")
        assert (
            bearer.get("/api/state", headers={"Authorization": f"Bearer {TOKEN}"}).status_code
            == 200
        )


def test_page_and_state(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "Command log" in page.text and "Setup" in page.text
    data = client.get("/api/state").json()
    assert data["region"]["name"] == "korea" and not data["notice_accepted"]
    assert any(r["name"] == "korea" for r in data["regions"])
    assert client.post("/api/notice", json={}).json()["notice_accepted"]
    assert client.get("/api/state").json()["notice_accepted"]
    assert client.post("/api/region", json={"region": "atlantis"}).status_code == 404
    assert client.post("/api/region", json={"region": "korea"}).json()["region"]["name"] == "korea"


def test_page_loads_nothing_from_the_network(client: TestClient) -> None:
    """The app works offline: its fonts are bundled with their licence, and no file of the
    page names another host."""
    for name in ("IBMPlexSans-Regular", "IBMPlexSans-SemiBold", "IBMPlexSans-Bold"):
        assert client.get(f"/static/fonts/{name}.woff2").status_code == 200
    for name in ("IBMPlexMono-Regular", "IBMPlexMono-SemiBold"):
        assert client.get(f"/static/fonts/{name}.woff2").status_code == 200
    assert "SIL OPEN FONT LICENSE" in client.get("/static/fonts/OFL.txt").text.upper()
    for path in ("/", "/static/app.css", "/static/app.js"):
        text = client.get(path).text
        assert "googleapis" not in text and "@import" not in text
        assert not [url for url in text.split("url(")[1:] if url.lstrip("\"'").startswith("http")]


def test_setup_screen_reports_packages_inmap_keys_and_the_chain(client: TestClient) -> None:
    data = client.get("/api/setup").json()
    assert {p["role"] for p in data["packages"]} == {"emissions", "health", "air_quality"}
    assert data["inmap"]["version"] == "v1.9.6" and "7.4 GB" in data["inmap"]["notice"]
    assert {k["env"] for k in data["keys"]} == {"KOSIS_API_KEY", "DATA_GO_KR_API_KEY"}
    titles = [piece["title"] for piece in data["chain"]]
    assert titles == ["GCAM output", "Emissions", "InMAP", "Health", "Air quality", "Report"]
    inmap = data["chain"][2]
    assert [a["available"] for a in inmap["alternatives"]] == [True, False, False]
    assert {f["name"] for f in data["features"]} == {"inmap_fork", "inmap_data"}


def test_scenarios_screen_lists_the_folder_and_keeps_the_selection(
    client: TestClient, tmp_path: Path
) -> None:
    folder = tmp_path / "scen"
    folder.mkdir()
    (folder / "ref.xml").write_text("<scenario/>")
    (folder / "policy.xml").write_text("<scenario/>")
    data = client.post("/api/scenarios", json={"scenarios_dir": str(folder)}).json()
    assert [s["label"] for s in data["scenarios"]] == ["policy", "ref"]
    assert data["reference"] == "ref" and data["selected"] == ["policy", "ref"]
    data = client.post("/api/scenarios", json={"selected": ["policy"], "reference": "ref"}).json()
    assert data["selected"] == ["policy"]
    run = client.get("/api/run").json()
    assert run["scenario_count"] == 1 and run["year_count"] == 17
    assert run["estimate"]["suggest_cluster"] and "days" in run["estimate"]["text"]
    assert run["options"]["keep"]["default"] == ["activity", "emissions", "inmap"]
    assert run["options"]["population"]["baseline_warning"]


def test_run_screen_builds_exact_commands(client: TestClient) -> None:
    body = {"step": "health", "population": "baseline", "keep": [], "dry_run": True}
    data = client.post("/api/run/command", json=body).json()
    assert data["argv"] == [
        "run",
        "health",
        "--region",
        "korea",
        "--population",
        "baseline",
        "--keep",
        "none",
    ]
    body = {"step": "all", "keep": ["inmap", "emissions"], "workers": 4, "dry_run": True}
    assert client.post("/api/run/command", json=body).json()["command"] == (
        "aphiam run all --region korea --keep emissions,inmap --workers 4"
    )
    assert client.post("/api/run/command", json={"step": "fly"}).status_code == 400


def test_commands_run_stream_and_appear_in_history(client: TestClient) -> None:
    started = client.post("/api/commands", json={"command": "aphiam check --region atlantis"})
    assert started.status_code == 200
    job = started.json()["job"]
    assert job["command"] == "aphiam check --region atlantis" and job["running"]
    runner: commands.Runner = client.app.state.runner
    runner.wait(job["id"])
    done = client.get(f"/api/commands/{job['id']}").json()["job"]
    assert done["outcome"] == "failed" and "no region config" in done["message"]
    assert any("no region config" in line for line in done["lines"])

    with client.stream("GET", f"/api/commands/{job['id']}/stream") as stream:
        text = "".join(stream.iter_text())
    assert "event: done" in text and "no region config" in text

    entries = client.get("/api/history").json()["entries"]
    assert entries[0]["id"] == job["id"] and entries[0]["origin"] == "app"
    log = client.get(f"/api/history/{job['id']}/log").text
    assert "no region config" in log
    assert client.get("/api/commands").json()["jobs"][0]["id"] == job["id"]


def test_the_command_box_refuses_anything_but_aphiam(client: TestClient) -> None:
    assert client.post("/api/commands", json={"command": "rm -rf /"}).status_code == 409
    assert client.post("/api/commands", json={"command": "bash -c ls"}).status_code == 409
    assert client.post("/api/commands", json={"command": ""}).status_code == 409
    assert client.post("/api/commands", json={"command": "keys set X"}).status_code == 400
    assert client.post("/api/commands", json={"argv": ["app"]}).status_code == 409
    # A key typed after an option, as in `keys --json set NAME VALUE`, must not reach history.
    typed = "aphiam keys --json set FOO_API_KEY TESTKEY-123"
    assert client.post("/api/commands", json={"command": typed}).status_code == 400
    argv = ["keys", "--region", "korea", "set", "KOSIS_API_KEY", "TESTKEY-123"]
    assert client.post("/api/commands", json={"argv": argv}).status_code == 400
    # A misspelt `set` fails in the CLI only after the command is recorded.
    for typed in ("keys SET X TESTKEY-123", "keys se X TESTKEY-123"):
        assert client.post("/api/commands", json={"command": typed}).status_code == 400, typed
    for argv in (["keys", "set ", "X", "Y"], ["Keys", "set", "X", "Y"]):
        assert client.post("/api/commands", json={"argv": argv}).status_code == 400, argv
    assert client.get("/api/commands").json()["jobs"] == []
    status = client.post("/api/commands", json={"command": "keys --region korea --json"})
    assert status.status_code == 200
    client.app.state.runner.wait(status.json()["job"]["id"])
    assert client.post("/api/commands", json={"argv": 5}).status_code == 400
    assert client.post("/api/commands", json={"argv": "check"}).status_code == 400
    assert client.post("/api/commands", json={"argv": ["check", "x" * 200_000]}).status_code == 400
    assert client.post("/api/commands", json={"argv": ["--help"] * 2000}).status_code == 400


def test_a_running_command_can_be_cancelled(
    client: TestClient, slow_runner: commands.Runner, tmp_path: Path
) -> None:
    runner: commands.Runner = client.app.state.runner
    job = runner.start(["--help"])
    runner.wait(job.id)
    assert job.outcome == "ok" and any("usage" in line for line in job.lines)

    app = create_app(token=TOKEN, runner=slow_runner, settings_dir=tmp_path / "app2")
    with TestClient(app, base_url="http://127.0.0.1:8765") as slow_client:
        slow_client.cookies.set("aphiam_token_8765", TOKEN)
        slow = slow_runner.start(["run", "all"])
        time.sleep(0.3)
        assert slow.running
        slow_client.post(f"/api/commands/{slow.id}/cancel", json={})
        slow_runner.wait(slow.id, timeout=20)
        assert not slow.running and slow.outcome == "cancelled"


def test_exclusive_commands_do_not_overlap(slow_runner: commands.Runner) -> None:
    first = slow_runner.start(["inmap", "--region", "korea"])
    try:
        with pytest.raises(commands.CommandError, match="still running"):
            slow_runner.start(["run", "report", "--region", "korea"])
        assert slow_runner.start(["--help"]).kind == "--help"
    finally:
        slow_runner.shutdown()
        slow_runner.wait(first.id, timeout=20)


def test_keys_go_to_the_command_on_stdin_only(client: TestClient, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"  # conftest points APHIAM_ENV_FILE here
    assert client.post("/api/keys", json={"name": "KOSIS_API_KEY", "value": ""}).status_code == 400
    runner: commands.Runner = client.app.state.runner
    started = client.post(
        "/api/keys", json={"name": "KOSIS_API_KEY", "value": "secret-value-123"}
    ).json()["job"]
    runner.wait(started["id"])
    job = runner.get(started["id"])
    assert job.outcome == "ok", job.lines
    assert "secret-value-123" not in json.dumps(job.to_dict(lines=True))
    assert "secret-value-123" not in history.history_file().read_text()
    assert dotenv_values(env_file)["KOSIS_API_KEY"] == "secret-value-123"
    assert "secret-value-123" not in history.find(job.id).log_path.read_text()


def test_results_screen_is_empty_until_a_run_exists(client: TestClient) -> None:
    data = client.get("/api/results").json()
    for step in ("activity", "emissions", "inmap"):
        response = client.get(f"/api/results/{step}")
        assert response.status_code == 200 and "exists" in response.json()
    assert not data["outputs"]["steps"]["health"] and data["crfs"] == []
    assert client.get("/api/results/file?path=../../etc/passwd").status_code == 404
    analysis = client.get("/api/analysis").json()
    assert {f["name"] for f in analysis["features"]} >= {"sensitivity", "decomposition"}
    build = client.get("/api/build").json()
    assert [s["schema"] for s in build["schemas"]][1:] == [
        "aphiam/gcam-activity/1",
        "aphiam/emissions-bundle/2",
        "aphiam/health-baseline/1",
        "aphiam/airquality-obs/2",
    ]


def test_settings_screen_and_run_dir(client: TestClient) -> None:
    data = client.get("/api/settings").json()
    assert data["inmap"]["name"] == "global_inmap" and data["env_file"] == ".env"
    data = client.post("/api/settings", json={"run_dir": "results/elsewhere"}).json()
    assert data["run_dir"] == "results/elsewhere"
    run = client.get("/api/run").json()
    assert run["run_dir"] == "results/elsewhere"
    assert (
        "--run-dir"
        in client.post("/api/run/command", json={"step": "report", "dry_run": True}).json()[
            "command"
        ]
    )


def test_parse_typed_commands() -> None:
    assert commands.parse_typed("aphiam run health --population baseline") == [
        "run",
        "health",
        "--population",
        "baseline",
    ]
    assert commands.parse_typed("check") == ["check"]
    with pytest.raises(commands.CommandError):
        commands.parse_typed("python -c 1")


def test_dropped_files_are_staged_inside_their_batch_only(tmp_path: Path) -> None:
    from aphiam.app import state

    target = state.upload_target("abcdefgh12", "ref_db/inf.basex", root=tmp_path)
    assert target == (tmp_path / "abcdefgh12" / "ref_db" / "inf.basex").resolve()
    for bad in ("../escape.xml", "/etc/passwd", "a/../../b", ""):
        with pytest.raises(ValueError):
            state.upload_target("abcdefgh12", bad, root=tmp_path)
    with pytest.raises(ValueError):
        state.upload_target("../../x", "a.xml", root=tmp_path)


def test_upload_and_choose_endpoints(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from aphiam.app import state

    monkeypatch.setattr(state, "UPLOADS_DIR", tmp_path / "uploads")
    response = client.post(
        "/api/scenarios/upload?batch=batch12345&path=ref.xml", content=b"<xml/>"
    )
    assert response.status_code == 200 and response.json()["bytes"] == 6
    assert (tmp_path / "uploads" / "batch12345" / "ref.xml").read_bytes() == b"<xml/>"
    assert client.post("/api/scenarios/upload?batch=batch12345&path=../x").status_code == 400
    assert client.delete("/api/scenarios/upload?batch=batch12345").json() == {"removed": True}
    assert not (tmp_path / "uploads" / "batch12345").exists()

    monkeypatch.setattr(state, "choose_path", lambda kind, prompt: {"path": f"/chosen/{kind}"})
    assert client.post("/api/scenarios/choose", json={"kind": "folder"}).json() == {
        "path": "/chosen/folder"
    }


def test_only_the_apps_own_origin_may_send_requests(client: TestClient) -> None:
    """Another port of 127.0.0.1 is the same site, so the cookie goes with its requests.
    Only the Origin, port included, tells the app's own page from it."""
    for origin in ("http://127.0.0.1:9999", "http://127.0.0.1:8765.evil.example", "null"):
        refused = client.post(
            "/api/commands", json={"argv": ["--help"]}, headers={"origin": origin}
        )
        assert refused.status_code == 403, origin
    assert client.get("/api/commands").json()["jobs"] == []
    own = {"origin": "http://127.0.0.1:8765"}
    assert client.post("/api/notice", json={}, headers=own).status_code == 200
    started = client.post("/api/commands", json={"argv": ["--help"]}, headers=own)
    assert started.status_code == 200
    client.app.state.runner.wait(started.json()["job"]["id"])


def test_the_token_counts_only_in_the_link_the_cookie_or_the_header(tmp_path: Path) -> None:
    app = create_app(token=TOKEN, settings_dir=tmp_path / "app")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/state?token=" + TOKEN).status_code == 403
        page = client.get("/")
        assert page.status_code == 403 and "carries the token" in page.text
        # A non-ASCII token is refused, not a server error.
        assert client.get("/?token=%C3%A9").status_code == 403
        assert (
            client.get(
                "/api/state", headers={"cookie": "aphiam_token_8765=é".encode()}
            ).status_code
            == 403
        )
        assert (
            client.get("/api/state", headers={"authorization": "Bearer é".encode()}).status_code
            == 403
        )
        # The cookie is named for this port, so a cookie that another local server set
        # under the shared name neither works nor replaces it.
        assert (
            client.get("/api/state", headers={"cookie": f"aphiam_token={TOKEN}"}).status_code
            == 403
        )
        assert (
            client.get("/api/state", headers={"cookie": f"aphiam_token_8765={TOKEN}"}).status_code
            == 200
        )
    with TestClient(app, base_url="http://127.0.0.1:8766") as other:
        page = other.get("/?token=" + TOKEN, follow_redirects=False)
        assert "aphiam_token_8766=" in page.headers["set-cookie"]


def test_no_other_page_can_frame_the_app(client: TestClient) -> None:
    refused = client.get("/api/state", headers={"cookie": "aphiam_token_8765=wrong"})
    assert refused.status_code == 403
    for response in (client.get("/"), client.get("/static/app.css"), refused):
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["content-security-policy"] == "frame-ancestors 'none'"


def test_keys_take_only_the_regions_names_and_one_line(client: TestClient, tmp_path: Path) -> None:
    for name in ("PYTHONPATH", "APHIAM_ENV_FILE", "--help"):
        response = client.post("/api/keys", json={"name": name, "value": "TESTKEY-123"})
        assert (
            response.status_code == 400
            and "not a key this region uses" in response.json()["error"]
        )
    for value in ("TESTKEY-1\nTESTKEY-2", "TESTKEY-1\rTESTKEY-2"):
        two_lines = {"name": "KOSIS_API_KEY", "value": value}
        assert client.post("/api/keys", json=two_lines).status_code == 400
    assert client.get("/api/commands").json()["jobs"] == []
    assert not (tmp_path / ".env").exists()


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs a folder its owner cannot read"
)
def test_a_bad_folder_is_refused_and_a_saved_one_falls_back(
    client: TestClient, tmp_path: Path
) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        for value in ("bad\u0000dir", "x" * 300):
            assert client.post("/api/settings", json={"run_dir": value}).status_code == 400
        refused = client.post("/api/scenarios", json={"scenarios_dir": str(locked)})
        assert refused.status_code == 400 and "cannot read" in refused.json()["error"]
        assert client.get("/api/settings").status_code == 200
        # A settings file saved before this check heals: each screen uses the default.
        settings = client.app.state.settings
        settings.run_dirs = {"korea": "bad\u0000dir"}
        settings.scenarios_dirs = {"korea": str(locked)}
        for path in ("/api/settings", "/api/run", "/api/scenarios", "/api/results"):
            assert client.get(path).status_code == 200, path
        assert "bad" not in client.get("/api/settings").json()["run_dir"]
    finally:
        locked.chmod(0o755)


def test_the_app_refuses_a_folder_that_holds_the_project_or_home(
    client: TestClient, tmp_path: Path
) -> None:
    from aphiam.config.paths import PROJECT_ROOT

    project = PROJECT_ROOT.resolve()
    for value in ("/", str(Path.home()), str(project), str(project.parent), "..", "."):
        for path, field in (("/api/settings", "run_dir"), ("/api/scenarios", "scenarios_dir")):
            refused = client.post(path, json={field: value})
            assert refused.status_code == 400, (path, value)
            assert "holds the project" in refused.json()["error"]
    # A folder below the project, or outside it, is still fine.
    for value in ("results/elsewhere", str(tmp_path / "runs")):
        assert client.post("/api/settings", json={"run_dir": value}).status_code == 200
    # A root saved before this check gives way to the default, so no system file shows.
    client.app.state.settings.run_dirs = {"korea": "/"}
    assert client.get("/api/settings").json()["run_dir"] != "/"
    assert client.get("/api/results/file", params={"path": "etc/hosts"}).status_code == 404


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs a folder its owner cannot read"
)
def test_a_folder_holding_an_unreadable_folder_leaves_the_screens_usable(
    client: TestClient, tmp_path: Path
) -> None:
    scenarios, runs = tmp_path / "scenarios", tmp_path / "runs"
    for locked in (scenarios / "locked", runs / "emissions"):
        locked.mkdir(parents=True)
        locked.chmod(0)
    try:
        for path, field, folder in (
            ("/api/scenarios", "scenarios_dir", scenarios),
            ("/api/settings", "run_dir", runs),
        ):
            refused = client.post(path, json={field: str(folder)})
            assert refused.status_code == 400 and "cannot read" in refused.json()["error"]
        settings = client.app.state.settings
        assert not settings.scenarios_dirs and not settings.run_dirs
        # A folder that became unreadable after it was saved: the Scenarios screen still
        # shows its folder field, the one place to change it.
        settings.scenarios_dirs = {"korea": str(scenarios)}
        screen = client.get("/api/scenarios")
        assert screen.status_code == 200 and "cannot read" in screen.json()["error"]
        assert screen.json()["scenarios_dir"].endswith("scenarios")
        assert client.post("/api/scenarios", json={"scenarios_dir": ""}).status_code == 200
        assert not client.app.state.settings.scenarios_dirs
    finally:
        for locked in (scenarios / "locked", runs / "emissions"):
            locked.chmod(0o755)


def test_malformed_requests_get_a_readable_refusal(
    client: TestClient, slow_runner: commands.Runner, tmp_path: Path
) -> None:
    for content in (b"{bad", b"[1]"):
        assert client.post("/api/region", content=content).status_code == 400
    assert client.post("/api/region", json={}).status_code == 400
    assert client.post("/api/scenarios", json={"selected": 5}).status_code == 400
    for workers in ("1.5", "1e400", "nan", "-3"):
        assert client.get(f"/api/run?workers={workers}").status_code == 200, workers
    from aphiam.app import state

    asked = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(state, "run_screen", lambda *_, workers, **__: asked.append(workers) or {})
        client.get("/api/run?workers=1e21")
    assert asked == [256]
    odd = client.post("/api/run/command", json={"step": "all", "dry_run": True, "iterations": [1]})
    assert odd.status_code in (400, 500) and odd.json()["error"]

    # A body that is not JSON, or has no step, must not start `run all`.
    app = create_app(token=TOKEN, runner=slow_runner, settings_dir=tmp_path / "app2")
    try:
        with TestClient(app, base_url="http://127.0.0.1:8765") as slow_client:
            slow_client.cookies.set("aphiam_token_8765", TOKEN)
            assert slow_client.post("/api/run/command", content=b"{bad").status_code == 400
            assert slow_client.post("/api/run/command", json={}).status_code == 400
            assert slow_runner.list() == []
    finally:
        slow_runner.shutdown()


def test_a_command_log_starts_no_earlier_than_its_first_line(client: TestClient) -> None:
    runner: commands.Runner = client.app.state.runner
    job = runner.start(["--help"])
    runner.wait(job.id)
    assert len(job.lines) > 2
    lines = client.get(f"/api/commands/{job.id}?from=-2").json()["job"]["lines"]
    assert lines == job.lines
    assert client.get(f"/api/commands/{job.id}/stream?from=abc").status_code == 400
    with client.stream("GET", f"/api/commands/{job.id}/stream?from=-2") as stream:
        text = "".join(stream.iter_text())
    assert text.count('data: "') == len(job.lines)


def test_a_broken_upload_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from aphiam.app import state

    monkeypatch.setattr(state, "UPLOADS_DIR", tmp_path / "uploads")
    app = create_app(token=TOKEN, settings_dir=tmp_path / "app")
    messages = [
        {"type": "http.request", "body": b"<scenario", "more_body": True},
        {"type": "http.disconnect"},
    ]
    sent: list[dict] = []

    async def receive() -> dict:
        return messages.pop(0)

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/scenarios/upload",
        "raw_path": b"/api/scenarios/upload",
        "root_path": "",
        "query_string": b"batch=batch12345&path=ref.xml",
        "headers": [
            (b"host", b"127.0.0.1:8765"),
            (b"cookie", f"aphiam_token_8765={TOKEN}".encode()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8765),
    }
    asyncio.run(app(scope, receive, send))
    assert sent[0]["status"] >= 400
    assert not (tmp_path / "uploads" / "batch12345" / "ref.xml").exists()

    # An upload onto a folder reports that, not a failed attempt to remove the folder.
    (tmp_path / "uploads" / "batch12345" / "col").mkdir(parents=True)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set("aphiam_token_8765", TOKEN)
        onto = client.post("/api/scenarios/upload?batch=batch12345&path=col", content=b"<x/>")
    assert onto.status_code == 500 and "IsADirectoryError" in onto.json()["error"]
    assert (tmp_path / "uploads" / "batch12345" / "col").is_dir()


@pytest.mark.skipif(not hasattr(signal, "SIGHUP"), reason="no SIGHUP on this platform")
def test_serve_prints_the_link_at_once_and_stops_on_hangup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import uvicorn

    from aphiam.app import serve, server, state

    class Pipe(io.StringIO):
        """Standard output sent to a file: only what was flushed is seen."""

        flushed = ""

        def flush(self) -> None:
            self.flushed = self.getvalue()

    stale = tmp_path / "uploads" / "batch12345" / "ref.xml"
    stale.parent.mkdir(parents=True)
    stale.write_text("<scenario/>")
    monkeypatch.setattr(state, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(server, "create_app", lambda **_: "the app")
    started, handlers, kills = {}, {}, []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.update(options))
    monkeypatch.setattr(
        signal, "signal", lambda number, handler: handlers.update({number: handler})
    )
    monkeypatch.setattr(os, "kill", lambda pid, number: kills.append((pid, number)))
    pipe = Pipe()
    monkeypatch.setattr(sys, "stdout", pipe)

    serve(port=8899, open_browser=False, token="TESTKEY-123")

    assert "http://127.0.0.1:8899/?token=TESTKEY-123" in pipe.flushed
    assert not stale.parent.exists()
    assert 0 < started["timeout_graceful_shutdown"] <= 5
    handlers[signal.SIGHUP](signal.SIGHUP, None)
    assert kills == [(os.getpid(), signal.SIGINT)]
