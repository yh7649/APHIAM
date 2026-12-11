"""The page script (``static/app.js``) run in Node, with a small stand-in for the browser.

The stand-in knows the shell's ids from ``templates/index.html`` and finds a screen's
elements in the HTML the screen rendered, so an element is gone once the screen renders
again, as in a browser. A disabled button takes no clicks.
"""

from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from aphiam.app import STATIC_DIR, TEMPLATES_DIR

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")

APP_JS = STATIC_DIR / "app.js"

HARNESS = r"""
const fs = require("fs");
const [appPath, templatePath, scenarioPath] = process.argv.slice(2);
const scenario = JSON.parse(fs.readFileSync(scenarioPath, "utf8"));
const shellIds = new Set([...fs.readFileSync(templatePath, "utf8").matchAll(/id="([^"]+)"/g)].map((m) => m[1]));
const errors = [];
process.on("unhandledRejection", (e) => errors.push(String((e && e.message) || e)));

let screenEls = {};
const shell = {};
class El {
  constructor(id) {
    this.id = id || ""; this.handlers = {}; this.children = []; this.attrs = {}; this.html = "";
    this.textContent = ""; this.value = ""; this.checked = false; this.disabled = false;
    this.scrollTop = 0; this.clientHeight = 0; this.scrollHeight = 0;
    const set = new Set();
    this.classList = { add: (c) => set.add(c), remove: (c) => set.delete(c), contains: (c) => set.has(c),
      toggle: (c, on) => { on = on === undefined ? !set.has(c) : on; if (on) set.add(c); else set.delete(c); return on; } };
  }
  get innerHTML() { return this.html; }
  set innerHTML(v) { this.html = v; if (this.id === "screen") screenEls = {}; }
  addEventListener(t, f) { (this.handlers[t] = this.handlers[t] || []).push(f); }
  removeEventListener(t, f) { this.handlers[t] = (this.handlers[t] || []).filter((g) => g !== f); }
  dispatch(t) {
    if (t === "click" && this.disabled) return;
    for (const f of (this.handlers[t] || []).slice()) {
      try { f({ type: t, target: this, currentTarget: this, preventDefault() {} }); }
      catch (e) { errors.push(String(e.message)); }
    }
  }
  appendChild(c) { this.children.push(c); }
  removeChild(c) { this.children.splice(this.children.indexOf(c), 1); }
  get firstChild() { return this.children[0]; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  focus() {} setCustomValidity() {} reportValidity() {}
}
function byId(id) {
  if (shellIds.has(id)) return (shell[id] = shell[id] || new El(id));
  const tag = (byId("screen").html.match(new RegExp('<[^>]*\\bid="' + id + '"[^>]*>')) || [])[0];
  if (!tag) return null;
  if (!screenEls[id]) {
    const el = new El(id);
    el.value = (tag.match(/\bvalue="([^"]*)"/) || [null, ""])[1];
    el.checked = /\schecked\b/.test(tag);
    screenEls[id] = el;
  }
  return screenEls[id];
}
const winHandlers = {};
globalThis.window = {
  APHIAM: { region: null, notice: [], noticeAccepted: true, syntheticBanner: "" },
  addEventListener: (t, f) => { (winHandlers[t] = winHandlers[t] || []).push(f); },
};
globalThis.location = { hash: "#" + scenario.screen };
globalThis.navigator = {};
globalThis.document = {
  title: "",
  createElement: () => new El(),
  querySelector: (sel) => /^#[\w-]+$/.test(sel) ? byId(sel.slice(1)) : null,
  querySelectorAll: (sel) => {
    const html = byId("screen").html;
    if (sel === "#screen input, #screen select")
      return [...html.matchAll(/<(?:input|select)\b[^>]*\bid="([^"]+)"/g)].map((m) => byId(m[1]));
    if (sel === "[data-cmd-for]")
      return [...html.matchAll(/data-cmd-for="([^"]+)"/g)].map((m) => {
        const el = (screenEls["cmd:" + m[1]] = screenEls["cmd:" + m[1]] || new El());
        el.attrs["data-cmd-for"] = m[1];
        return el;
      });
    return [];
  },
};

const calls = [];
const sources = [];
let posted = 0;
let aRunning = false;
globalThis.fetch = async (url, opts) => {
  opts = opts || {};
  const method = opts.method || "GET";
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({ url: url, method: method, body: body });
  const u = new URL(url, "http://127.0.0.1");
  const from = Number(u.searchParams.get("from") || 0);
  let data = scenario.responses[u.pathname];
  if (u.pathname === "/api/state") data = { regions: [], region: null, running: aRunning ? [scenario.jobs[0]] : [] };
  if (u.pathname === "/api/commands" && method === "POST") data = { job: scenario.jobs[posted++] };
  if (/^\/api\/commands\/[^/]+$/.test(u.pathname))
    data = { job: Object.assign({}, scenario.jobs[0], { lines: scenario.lines.slice(from) }) };
  if (/\/cancel$/.test(u.pathname)) data = { job: scenario.jobs[0] };
  if (u.pathname === "/api/run/command") data = { command: "--iterations " + body.iterations + " --workers " + body.workers };
  const status = data === undefined ? 404 : 200;
  if (data === undefined) data = { error: "not in this test" };
  return { ok: status < 400, status: status, statusText: "", headers: { get: () => "application/json" },
    json: async () => data, text: async () => JSON.stringify(data) };
};
globalThis.EventSource = class {
  constructor(url) { this.url = url; this.closed = false; this.listeners = {}; sources.push(this); }
  addEventListener(t, f) { this.listeners[t] = f; }
  close() { this.closed = true; }
};

const settle = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };
const type = async (text) => { byId("command-input").value = text; byId("command-form").dispatch("submit"); await settle(); };
const logText = () => byId("log").children.map((c) => c.textContent);

(async () => {
  (0, eval)(fs.readFileSync(appPath, "utf8"));
  await settle();
  const out = {};
  if (scenario.name === "render") {
    out.screens = {};
    for (const name of scenario.visit) {
      location.hash = "#" + name;
      winHandlers.hashchange.forEach((f) => f());
      await settle();
      out.screens[name] = byId("screen").html;
    }
  } else if (scenario.name === "cancel") {
    await type("history");
    byId("cancel-button").dispatch("click");
    byId("cancel-button").dispatch("click");
    await settle();
    out.cancels = calls.filter((c) => /\/cancel$/.test(c.url)).length;
    sources[0].listeners.done({ data: JSON.stringify(Object.assign({}, scenario.jobs[0], { running: false, outcome: "cancelled" })) });
    await settle();
    await type("history");
    out.enabledForNext = !byId("cancel-button").disabled;
  } else if (scenario.name === "follow") {
    await type("run slow");
    ["a1", "a2", "a3"].forEach((line) => sources[0].onmessage({ data: JSON.stringify(line) }));
    await type("history");
    sources[1].onmessage({ data: JSON.stringify("b1") });
    aRunning = true;
    sources[1].listeners.done({ data: JSON.stringify(Object.assign({}, scenario.jobs[1], { running: false, outcome: "ok" })) });
    await settle();
    out.log = logText();
    out.streams = sources.map((s) => s.url);
  } else if (scenario.name === "run") {
    byId("iterations").value = "-5";
    byId("workers").value = "1.5";
    byId("iterations").dispatch("change");
    await settle();
    const previews = calls.filter((c) => c.url === "/api/run/command");
    out.preview = previews[previews.length - 1].body;
    out.fields = [byId("iterations").value, byId("workers").value];
    byId("iterations").value = "1e21";
    byId("iterations").dispatch("change");
    await settle();
    out.large = calls.filter((c) => c.url === "/api/run/command").pop().body.iterations;
    byId("workers").value = "2.7";
    byId("workers").dispatch("change");
    await settle();
    out.screenUrls = calls.filter((c) => c.url.startsWith("/api/run?")).map((c) => c.url);
  }
  out.errors = errors;
  process.stdout.write(JSON.stringify(out));
})();
"""

RUN_SCREEN = {
    "options": {
        "keep": {"default": ["inmap"], "choices": ["activity", "inmap"]},
        "emissions_mass": {"default": "package", "gcam_available": False, "note": ""},
        "population": {"default": "gcam", "baseline_warning": ""},
    },
    "outputs": {"steps": {"activity": False}},
    "steps": ["activity"],
    "estimate": None,
    "features": [],
    "region": {"label": "Test region"},
    "run_dir": "results/test",
    "scenario_count": 1,
    "year_count": 1,
    "reference": "ref",
    "cluster_note": "",
}


def run_page(tmp_path: Path, scenario: dict) -> dict:
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    spec = tmp_path / "scenario.json"
    spec.write_text(json.dumps({"responses": {}, "jobs": [], "lines": [], **scenario}))
    done = subprocess.run(
        ["node", str(harness), str(APP_JS), str(TEMPLATES_DIR / "index.html"), str(spec)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(done.stdout)


class Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.attrs: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.attrs.append(dict(attrs))


def tags(html: str) -> list[dict[str, str | None]]:
    parser = Tags()
    parser.feed(html)
    return parser.attrs


def test_a_quote_in_data_cannot_leave_its_attribute(tmp_path: Path) -> None:
    # Payloads from the app attack test: a dropped file name and a scenarios folder.
    dropped = (
        "r' autofocus onfocus=fetch(['api','commands'].join(String.fromCharCode(47)),"
        "{method:'POST',body:JSON.stringify({argv:['history'],note:'x'})}) y='.xml"
    )
    folder = "x\" autofocus onfocus=alert(1) y=\"' autofocus onfocus=alert(2) y='"
    rerun = ["scenarios", "add", dropped]
    history_entry = {
        "id": "h1",
        "started": "",
        "command": "aphiam scenarios add " + dropped,
        "outcome": "ok",
        "origin": "app",
        "seconds": 1,
        "argv": rerun,
        "message": "",
    }
    scenarios = {
        "entries": [],
        "scenarios": [],
        "selected": [],
        "reference": "",
        "scenarios_dir": folder,
        "default_reference": "",
        "reference_in_folder": True,
        "years": [],
        "error": None,
    }
    out = run_page(
        tmp_path,
        {
            "name": "render",
            "screen": "build",
            "visit": ["history", "scenarios"],
            "responses": {
                "/api/history": {"entries": [history_entry], "file": "history.jsonl"},
                "/api/scenarios": scenarios,
            },
        },
    )
    assert out["errors"] == []
    found = []
    for html in out["screens"].values():
        for attrs in tags(html):
            assert not {"onfocus", "autofocus", "y"} & attrs.keys(), attrs
            if "data-argv" in attrs:
                found.append(json.loads(attrs["data-argv"] or ""))
    assert rerun in found
    assert ["scenarios", "--scenarios-dir", folder] in found
    assert re.search(r"[\w-]+\s*=\s*'[^'\n]*\$\{", APP_JS.read_text(encoding="utf-8")) is None


def test_a_link_from_data_opens_only_on_http(tmp_path: Path) -> None:
    bad = "javascript:fetch('/api/commands')"
    key = {"env": "TESTKEY", "description": "", "package": "p", "url": bad, "set": False}
    inmap = {
        "label": "InMAP",
        "name": "global",
        "installed": False,
        "configs": [],
        "release_url": bad,
        "newer_available": True,
        "latest_check": {"latest": {"tag": "v2", "url": bad}, "checked_at_utc": ""},
    }
    setup = {"packages": [], "keys": [key], "inmap": inmap, "chain": [], "features": []}
    setup["region"] = {"label": "Test region"}
    settings = {"keys": [key], "inmap": inmap, "region": {"name": "test", "label": "Test region"}}
    out = run_page(
        tmp_path,
        {
            "name": "render",
            "screen": "build",
            "visit": ["setup", "settings"],
            "responses": {"/api/setup": setup, "/api/settings": settings},
        },
    )
    assert out["errors"] == []
    hrefs = [a["href"] for html in out["screens"].values() for a in tags(html) if "href" in a]
    assert hrefs.count("#") == 4
    assert not [h for h in hrefs if "javascript" in (h or "").lower()]


def test_cancel_sends_one_request_and_comes_back_for_the_next_command(tmp_path: Path) -> None:
    jobs = [
        {"id": "j1", "command": "aphiam history", "running": True},
        {"id": "j2", "command": "aphiam history", "running": True},
    ]
    out = run_page(tmp_path, {"name": "cancel", "screen": "build", "jobs": jobs})
    assert out["errors"] == []
    assert out["cancels"] == 1
    assert out["enabledForNext"]


def test_the_console_prints_each_line_once_after_following_another_command(
    tmp_path: Path,
) -> None:
    jobs = [
        {"id": "a", "command": "aphiam run slow", "running": True},
        {"id": "b", "command": "aphiam history", "running": True},
    ]
    out = run_page(
        tmp_path,
        {
            "name": "follow",
            "screen": "build",
            "jobs": jobs,
            "lines": ["a1", "a2", "a3", "a4"],
        },
    )
    assert out["errors"] == []
    log = out["log"]
    assert [log.count(line) for line in ("a1", "a2", "a3", "a4", "b1")] == [1, 1, 1, 1, 1]
    assert log.count("aphiam run slow") == 1
    assert out["streams"][-1] == "/api/commands/a/stream?from=4"


def test_the_run_form_sends_whole_numbers_and_survives_a_workers_change(
    tmp_path: Path,
) -> None:
    out = run_page(
        tmp_path, {"name": "run", "screen": "run", "responses": {"/api/run": RUN_SCREEN}}
    )
    assert out["errors"] == []
    assert (out["preview"]["iterations"], out["preview"]["workers"]) == (0, 1)
    assert out["fields"] == [0, 1]
    # A huge iteration count stays huge, not 0, which would mean run to convergence.
    assert out["large"] == 2**53 - 1
    assert out["screenUrls"][-1] == "/api/run?workers=2"
