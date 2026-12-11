/* APHIAM app: one page, plain JavaScript, no build step.
   Screens render from the JSON API. Every action posts an `aphiam` command and follows
   its output in the command log over server-sent events. */
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  // Safe in text and in attributes quoted either way.
  const esc = (v) => String(v == null ? "" : v)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  // A link from data opens only on http or https, so a javascript: URL cannot run.
  const safeUrl = (u) => /^https?:\/\//i.test(String(u || "")) ? u : "#";
  const fmt = (n, d) => (n == null || Number.isNaN(Number(n))) ? "" :
    Number(n).toLocaleString(undefined, { maximumFractionDigits: d == null ? 1 : d, minimumFractionDigits: 0 });
  const when = (iso) => iso ? iso.replace("T", " ").replace("+00:00", " UTC").replace("Z", " UTC") : "";

  const state = {
    screen: "setup",
    region: window.APHIAM.region,
    regions: [],
    jobs: {},
    following: null,
    shown: {},  // job id -> how many of its lines the console has printed
    typed: [],
    typedIndex: -1,
    cache: {},
  };

  // ------------------------------------------------------------------ API
  async function api(path, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (opts.body && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
      opts.headers["Content-Type"] = "application/json";
    }
    const response = await fetch(path, opts);
    let data = null;
    const type = response.headers.get("content-type") || "";
    if (type.includes("application/json")) data = await response.json();
    else data = await response.text();
    if (!response.ok) {
      const message = (data && data.error) || (typeof data === "string" ? data : response.statusText);
      throw new Error(message);
    }
    return data;
  }

  // ------------------------------------------------------------------ console / log
  const log = $("#log");
  const lineCount = { n: 0 };
  function logLine(text, cls) {
    const div = document.createElement("div");
    div.className = "line " + (cls || "");
    div.textContent = text;
    const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 8;
    log.appendChild(div);
    lineCount.n += 1;
    if (lineCount.n > 4000) { log.removeChild(log.firstChild); }
    if (atBottom) log.scrollTop = log.scrollHeight;
  }
  function classify(line) {
    if (/^(error|PROBLEM|Traceback|RuntimeError|ProviderError)/i.test(line) || /\bfailed\b/i.test(line) && !/0 failed/.test(line)) return "bad";
    if (/^warning/i.test(line) || /\bwarning\b/i.test(line)) return "warnline";
    if (/\b(ok|ready|complete|wrote|reusing|Reused)\b/i.test(line)) return "ok";
    return "";
  }
  function setConsoleStatus(text) { $("#console-status").textContent = text || ""; }

  function follow(job, fromLine) {
    if (state.following && state.following.id === job.id) return;
    if (state.following && state.following.source) state.following.source.close();
    const from = fromLine || 0;
    if (!(job.id in state.shown)) logLine(job.command, "cmd");
    state.shown[job.id] = from;
    const source = new EventSource("/api/commands/" + encodeURIComponent(job.id) + "/stream?from=" + from);
    state.following = { id: job.id, source: source };
    state.jobs[job.id] = job;
    setConsoleStatus("running: " + job.command);
    $("#cancel-button").disabled = false;
    $("#cancel-button").classList.remove("hidden");
    source.onmessage = (event) => {
      const line = JSON.parse(event.data);
      state.shown[job.id] += 1;
      logLine(line, classify(line));
    };
    source.addEventListener("done", (event) => {
      const done = JSON.parse(event.data);
      state.jobs[done.id] = done;
      const summary = done.outcome === "ok" ? "finished" :
        done.outcome === "cancelled" ? "cancelled" :
        done.outcome === "in_development" ? "in development" : "failed";
      logLine("(" + summary + (done.message && done.outcome !== "ok" ? ": " + done.message : "") + ")",
        done.outcome === "failed" ? "bad" : "meta");
      source.close();
      state.following = null;
      setConsoleStatus("");
      $("#cancel-button").classList.add("hidden");
      state.cache = {};
      if (["setup", "scenarios", "run", "results", "history", "settings", "analysis"].includes(state.screen)) render();
      pickUpRunning();
    });
    source.onerror = () => {
      /* the server closed the stream (a reload, or it stopped); poll once */
      source.close();
      state.following = null;
      setConsoleStatus("");
      $("#cancel-button").classList.add("hidden");
    };
  }

  async function runArgv(argv, note) {
    try {
      const data = await api("/api/commands", { method: "POST", body: { argv: argv, note: note || "" } });
      follow(data.job);
      return data.job;
    } catch (error) {
      logLine("aphiam " + argv.join(" "), "cmd");
      logLine("not started: " + error.message, "bad");
      return null;
    }
  }

  async function pickUpRunning() {
    const data = await api("/api/state");
    state.regions = data.regions;
    if (data.region) state.region = data.region;
    renderRegionPicker();
    if (data.running.length && !state.following) {
      const job = data.running[0];
      // A job followed before, then left for another one, prints only the lines it has not shown.
      const from = state.shown[job.id] || 0;
      if (job.id in state.shown) logLine("(back to " + job.command + ")", "meta");
      else {
        logLine("(picking up the running command after a reload)", "meta");
        logLine(job.command, "cmd");
      }
      const sofar = await api("/api/commands/" + encodeURIComponent(job.id) + "?from=" + from);
      sofar.job.lines.forEach((line) => logLine(line, classify(line)));
      state.shown[job.id] = from + sofar.job.lines.length;
      follow(job, state.shown[job.id]);
    }
    return data;
  }

  $("#command-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = $("#command-input");
    const text = input.value.trim();
    if (!text) return;
    state.typed.push(text);
    state.typedIndex = state.typed.length;
    input.value = "";
    try {
      const data = await api("/api/commands", { method: "POST", body: { command: text } });
      follow(data.job);
    } catch (error) {
      logLine((text.startsWith("aphiam") ? "" : "aphiam ") + text, "cmd");
      logLine("not started: " + error.message, "bad");
    }
  });
  $("#command-input").addEventListener("keydown", (event) => {
    if (event.key === "ArrowUp" && state.typed.length) {
      event.preventDefault();
      state.typedIndex = Math.max(0, state.typedIndex - 1);
      event.target.value = state.typed[state.typedIndex] || "";
    } else if (event.key === "ArrowDown" && state.typed.length) {
      event.preventDefault();
      state.typedIndex = Math.min(state.typed.length, state.typedIndex + 1);
      event.target.value = state.typed[state.typedIndex] || "";
    }
  });
  $("#cancel-button").addEventListener("click", async () => {
    if (!state.following) return;
    // One request is enough. follow() enables the button again for the next command.
    const button = $("#cancel-button");
    button.disabled = true;
    try {
      await api("/api/commands/" + encodeURIComponent(state.following.id) + "/cancel", { method: "POST", body: {} });
      logLine("(cancel requested)", "meta");
    } catch (error) {
      button.disabled = false;
      logLine("cancel failed: " + error.message, "bad");
    }
  });
  $("#console-toggle").addEventListener("click", (event) => {
    const console_ = $("#console");
    const collapsed = console_.classList.toggle("collapsed");
    event.target.textContent = collapsed ? "Show" : "Hide";
    event.target.setAttribute("aria-expanded", String(!collapsed));
  });

  // ------------------------------------------------------------------ modal helpers
  function confirmDialog(title, bodyHtml, yesLabel) {
    return new Promise((resolve) => {
      const modal = $("#confirm");
      $("#confirm-title").textContent = title;
      $("#confirm-body").innerHTML = bodyHtml;
      $("#confirm-yes").textContent = yesLabel || "Continue";
      modal.classList.remove("hidden");
      const close = (answer) => { modal.classList.add("hidden"); yes.removeEventListener("click", onYes); no.removeEventListener("click", onNo); resolve(answer); };
      const yes = $("#confirm-yes"), no = $("#confirm-no");
      const onYes = () => close(true), onNo = () => close(false);
      yes.addEventListener("click", onYes);
      no.addEventListener("click", onNo);
      yes.focus();
    });
  }

  // ------------------------------------------------------------------ region picker, banner
  function renderRegionPicker() {
    const select = $("#region-select");
    select.innerHTML = state.regions.map((r) =>
      `<option value="${esc(r.name)}" ${state.region && r.name === state.region.name ? "selected" : ""}>${esc(r.label)}${r.error ? " (config error)" : ""}</option>`
    ).join("");
    $("#region-note").textContent = state.region ? (state.region.synthetic ? "synthetic, not real data" : state.region.path) : "no region configs";
    const hint = $("#command-region-hint");
    if (hint && state.region) hint.textContent = "--region " + (state.region.synthetic ? state.region.path : state.region.name);
    const banner = $("#banner");
    if (state.region && state.region.synthetic) {
      banner.textContent = window.APHIAM.syntheticBanner;
      banner.classList.remove("hidden");
    } else banner.classList.add("hidden");
  }
  $("#region-select").addEventListener("change", async (event) => {
    const data = await api("/api/region", { method: "POST", body: { region: event.target.value } });
    state.region = data.region;
    state.cache = {};
    renderRegionPicker();
    render();
  });

  // ------------------------------------------------------------------ markdown (small)
  function inlineMd(text) {
    return esc(text)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m, label, href) => /^https?:/.test(href) ? `<a href="${href}" target="_blank" rel="noopener">${label}</a>` : `<span>${label}</span> <code class="small">${esc(href)}</code>`);
  }
  function markdown(text) {
    const lines = String(text || "").split("\n");
    let html = "", i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.startsWith("```")) {
        let code = []; i += 1;
        while (i < lines.length && !lines[i].startsWith("```")) { code.push(lines[i]); i += 1; }
        i += 1; html += `<pre><code>${esc(code.join("\n"))}</code></pre>`; continue;
      }
      const h = line.match(/^(#{1,4})\s+(.*)/);
      if (h) { html += `<h${h[1].length + 1}>${inlineMd(h[2])}</h${h[1].length + 1}>`; i += 1; continue; }
      if (/^\|/.test(line)) {
        const rows = [];
        while (i < lines.length && /^\|/.test(lines[i])) { rows.push(lines[i]); i += 1; }
        const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const head = cells(rows[0]);
        const body = rows.slice(2).map(cells);
        html += "<table><thead><tr>" + head.map((c) => `<th>${inlineMd(c)}</th>`).join("") + "</tr></thead><tbody>" +
          body.map((r) => "<tr>" + r.map((c) => `<td>${inlineMd(c)}</td>`).join("") + "</tr>").join("") + "</tbody></table>";
        continue;
      }
      if (/^\s*[-*]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
        const ordered = /^\s*\d+\./.test(line);
        const items = [];
        while (i < lines.length && (/^\s*[-*]\s+/.test(lines[i]) || /^\s*\d+\.\s+/.test(lines[i]) || /^\s{2,}\S/.test(lines[i]))) {
          if (/^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ""));
          else items[items.length - 1] += " " + lines[i].trim();
          i += 1;
        }
        html += `<${ordered ? "ol" : "ul"}>` + items.map((t) => `<li>${inlineMd(t)}</li>`).join("") + `</${ordered ? "ol" : "ul"}>`;
        continue;
      }
      if (!line.trim()) { i += 1; continue; }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(#|```|\||\s*[-*]\s|\s*\d+\.\s)/.test(lines[i])) { para.push(lines[i]); i += 1; }
      html += `<p>${inlineMd(para.join(" "))}</p>`;
    }
    return `<div class="md">${html}</div>`;
  }

  // ------------------------------------------------------------------ screens
  const screens = {};
  const titles = { setup: "Setup", scenarios: "Scenarios", run: "Run", results: "Results", analysis: "Analysis", history: "History", settings: "Settings", build: "Build a region" };

  // What each screen is for, in plain words, under its name in the sidebar.
  const purposes = {
    setup: "Check what this region needs before a run",
    scenarios: "Choose the GCAM scenarios to run and the reference",
    run: "Set the options, then run the steps",
    results: "Read what each step wrote",
    analysis: "Analyses of a finished run, in development",
    history: "Every command run, from the app or the terminal",
    settings: "Keys, the InMAP version, and where outputs go",
    build: "Check a data package before a region pins it",
  };
  function head(name, lead) {
    return `<div class="head"><h1>${esc(purposes[name])}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}</div>`;
  }
  // State is a square and a word (app.css, .status), never a coloured pill.
  function statusPill(text, cls) { return `<span class="status ${esc(cls || text)}">${esc(text)}</span>`; }
  function cmdLine(argv) { return `<span class="cmd">aphiam ${esc(argv.join(" "))}</span>`; }
  function regionArg(data) { return data.region_argument ? ["--region", data.region_argument] : []; }
  function syntheticNote(data) {
    /* The banner at the top already says so on every screen. This marks the data itself. */
    return (data.synthetic || (data.region && data.region.synthetic)) ?
      `<div class="callout"><strong>Synthetic data.</strong> These numbers were made up to try the app. They are not results.</div>` : "";
  }

  // ---- Setup
  screens.setup = async function () {
    const data = await api("/api/setup");
    const r = regionArg(data);
    const pkgRows = data.packages.map((p) => {
      const cls = !p.installed ? "missing" : p.matches_pin ? "ok" : "unpinned";
      const text = !p.installed ? "not installed" : p.matches_pin ? "installed at its pin" : "installed at another commit";
      return `<tr><td>${esc(p.role)}</td><td><code>${esc(p.package)}</code> ${p.version ? `<span class="mono">${esc(p.version)}</span>` : ""}</td>
        <td>${statusPill(text, cls)}${p.missing_credentials.length ? "<br>" + statusPill("missing " + p.missing_credentials.join(", "), "warn") : ""}</td>
        <td style="text-align:right"><button class="btn small" data-argv="${esc(JSON.stringify(["install", "--role", p.role, ...r]))}">${p.installed ? "Reinstall" : "Install"}</button></td></tr>`;
    }).join("");
    const inmap = data.inmap;
    const keyRows = data.keys.length ? data.keys.map((k) =>
      `<tr><td><code>${esc(k.env)}</code></td><td>${esc(k.description)} ${k.url ? `<a href="${esc(safeUrl(k.url))}" target="_blank" rel="noopener">get one</a>` : ""}</td><td>${k.set ? statusPill("set", "ok") : statusPill("missing", "missing") + `<div class="small"><a href="#settings">Enter it in Settings</a></div>`}</td></tr>`
    ).join("") : `<tr><td colspan="3" class="muted">This region's packages name no credentials.</td></tr>`;
    const needsUser = (status) => !["ok", "optional"].includes(status);
    // The chain at a glance: one box per step, red where the user has to act.
    const flow = data.chain.map((piece) => `
      <div class="box ${needsUser(piece.status) ? "attention" : ""}">
        <span class="t">${esc(piece.title)}</span>
        <span class="v">${esc(piece.kind.split(" (")[0])}</span>
        ${statusPill(piece.status, piece.status)}
      </div>`).join("");
    const chain = data.chain.map((piece) => `
      <tr>
        <td>${esc(piece.title)}<span class="kind">${esc(piece.kind)}</span></td>
        <td>${esc(piece.current)}${piece.version ? ` <span class="mono">${esc(piece.version)}</span>` : ""}${piece.commit ? `<div class="mono muted">${esc(piece.commit)}</div>` : ""}${piece.schema ? `<div class="mono muted">${esc(piece.schema)}</div>` : ""}</td>
        <td>${piece.method ? `<div>${esc(piece.method)}</div>` : ""}${piece.detail ? `<div class="muted">${esc(piece.detail)}</div>` : ""}</td>
        <td>${piece.alternatives.length ? `<ul class="alts">${piece.alternatives.map((a) =>
          `<li class="${a.available ? "" : "dim"} ${a.selected ? "on" : ""}" title="${esc(a.why || "")}"><span class="dot" aria-hidden="true"></span><span>${esc(a.name)}${a.available ? "" : " (in development)"}</span></li>`).join("")}</ul>` : `<span class="muted">none</span>`}</td>
      </tr>`).join("");
    const anyMissing = data.packages.some((p) => !p.installed);
    return `
      ${head("setup", `The data packages for ${esc(data.region.label)} at their pins and the keys they need, as <code>aphiam check</code> reports them, and InMAP.`)}
      <div class="band r2">
        <div class="card">
          <h2>Data packages</h2>
          <table><thead><tr><th>Role</th><th>Package</th><th>Status</th><th></th></tr></thead><tbody>${pkgRows}</tbody></table>
          <div class="row">
            <button class="btn ${anyMissing ? "primary" : ""}" data-argv="${esc(JSON.stringify(["install", ...r]))}">Install all</button>
            <button class="btn" data-argv="${esc(JSON.stringify(["check", ...r]))}">Run aphiam check</button>
          </div>
          ${cmdLine(["install", ...r])}
        </div>
        <div class="card">
          <h2>Keys</h2>
          <table><thead><tr><th>Key</th><th>For</th><th>Status</th></tr></thead><tbody>${keyRows}</tbody></table>
          <p class="muted small" style="margin-top:10px">Keys live in <code>.env</code> and are never shown back.</p>
        </div>
      </div>
      <div class="card">
        <h2>InMAP</h2>
        <dl class="kv">
          <dt>In use</dt><dd>${esc(inmap.label)} <span class="mono">${esc(inmap.version || "")}</span>, model data <span class="mono">${esc(inmap.model_data_version || "")}</span> ${inmap.release_url ? `<a href="${esc(safeUrl(inmap.release_url))}" target="_blank" rel="noopener">release</a>` : ""}</dd>
          <dt>Status</dt><dd>${inmap.installed ? statusPill("installed", "ok") + ` <span class="mono small">${esc(inmap.executable || "")}</span>` : statusPill("not installed", "missing")}</dd>
          <dt>Size</dt><dd>${inmap.disk_gb ? `downloads about <span class="mono">${esc(inmap.disk_gb.download)} GB</span>, takes about <span class="mono">${esc(inmap.disk_gb.total)} GB</span> of disk, <span class="mono">${esc(inmap.download_minutes)}</span> minutes` : "unknown"}</dd>
          ${inmap.newer_available ? `<dt>Newer</dt><dd>${statusPill("newer release exists: " + inmap.latest_check.latest.tag, "warn")} (see Settings)</dd>` : ""}
        </dl>
        <div class="row">
          <button class="btn ${inmap.installed ? "" : "primary"}" id="inmap-install">${inmap.installed ? "Reinstall InMAP" : "Install InMAP"}</button>
          ${cmdLine(["inmap", "--yes", ...r])}
        </div>
        <ul class="alts" style="margin-top:14px">
          <li class="on"><span class="dot" aria-hidden="true"></span>Default: the latest public Global InMAP pinned in <code>configs/inmap/${esc(inmap.name)}.yaml</code></li>
          ${data.features.map((f) => `<li class="dim" title="${esc(f.description)}"><span class="dot" aria-hidden="true"></span>${esc(f.name === "inmap_fork" ? "Use a fork (link)" : f.name === "inmap_data" ? "Other InMAP data files" : f.name)} (in development)</li>`).join("")}
        </ul>
      </div>
      <div class="card">
        <h2>The steps of this run</h2>
        <p class="muted small">Data packages are per region, and methods work in any region. Grey alternatives are in development.</p>
        <div class="flow">${flow}</div>
        <table class="chain"><thead><tr><th>Step</th><th>In use</th><th>What it does</th><th>Alternatives</th></tr></thead><tbody>${chain}</tbody></table>
      </div>`;
  };
  function wireSetup(data) {
    const button = $("#inmap-install");
    if (button) button.addEventListener("click", async () => {
      const setup = await api("/api/setup");
      const ok = await confirmDialog("Install InMAP", `<p>${esc(setup.inmap.notice)}</p><p class="muted small">The download starts only after you continue.</p>`, "Download and install");
      if (ok) runArgv(["inmap", "--yes", ...regionArg(setup)]);
    });
  }

  // ---- Scenarios
  screens.scenarios = async function () {
    const data = await api("/api/scenarios");
    const entries = Object.fromEntries((data.entries || []).map((e) => [e.name, e]));
    const holds = {};
    data.scenarios.forEach((s) => { holds[s.entry] = (holds[s.entry] || []).concat(s.label); });
    const keptAs = (name) => {
      const e = entries[name] || {};
      return e.link ? `read in place from <span class="mono small">${esc(e.target)}</span>` : `APHIAM's own copy`;
    };
    const removeButton = (name) => `<button class="btn small" data-remove-entry="${esc(name)}">${(entries[name] || {}).link ? "Remove" : "Clear copy"}</button>`;
    const rows = data.scenarios.map((s) => `
      <tr>
        <td><input type="checkbox" class="sel" value="${esc(s.label)}" ${data.selected.includes(s.label) ? "checked" : ""} aria-label="run ${esc(s.label)}"></td>
        <td><input type="radio" name="reference" class="ref" value="${esc(s.label)}" ${data.reference === s.label ? "checked" : ""} aria-label="${esc(s.label)} is the reference"></td>
        <td><strong class="mono">${esc(s.label)}</strong>${s.scenario_name ? ` <span class="muted small">(${esc(s.scenario_name)})</span>` : ""}${s.note ? `<div class="muted small">${esc(s.note)}</div>` : ""}</td>
        <td class="mono">${esc(s.kind)}</td><td>${keptAs(s.entry)}</td><td style="text-align:right">${removeButton(s.entry)}</td>
      </tr>`).join("");
    const problems = (data.entries || []).filter((e) => e.problem).map((e) =>
      `<li><code>${esc(e.name)}</code>: ${esc(e.problem)} ${removeButton(e.name)}</li>`).join("");
    const hasScenarios = data.scenarios.length > 0;
    return `
      ${head("scenarios", "Tick the scenarios to run and choose the reference every other one is compared with.")}
      ${data.error && !hasScenarios ? `<div class="card"><p class="error">${esc(data.error)}</p></div>` : ""}
      ${problems ? `<div class="card"><h2>Entries APHIAM can't read</h2><ul class="alts">${problems}</ul></div>` : ""}
      ${hasScenarios ? `<div class="card">
        <h2>Scenarios in the folder</h2>
        ${data.reference_in_folder ? "" : `<div class="callout warn"><strong>Choose a reference.</strong> The region config's default, <code>${esc(data.default_reference)}</code>, is not among these scenarios.</div>`}
        <table><thead><tr><th>Run</th><th>Reference</th><th>Label</th><th>Kind</th><th>Kept as</th><th></th></tr></thead><tbody>${rows}</tbody></table>
        <p class="muted small" style="margin-top:10px">Default reference from the region config: <code>${esc(data.default_reference)}</code>${data.reference_in_folder ? "" : " (not among these, so choose another)"}. Years: <span class="mono">${esc((data.years || []).join(", "))}</span>.</p>
        <div class="row"><button class="btn primary" id="scenarios-save">Save selection</button><span id="scenarios-saved" class="muted small"></span>
          <span class="grow"></span><button class="btn" id="scenarios-clear">Clear all</button></div>
      </div>` : `<div class="card"><div class="empty">No scenarios yet. Choose or drop one below.</div></div>`}
      <div class="band r2e">
        <div class="card">
          <h2>Add a scenario</h2>
          <div class="row" style="margin-top:0">
            <button class="btn ${hasScenarios ? "" : "primary"}" id="choose-file">Choose a GCAM file…</button>
            <button class="btn" id="choose-folder">Choose a BaseX database folder…</button>
          </div>
          <p class="muted small" style="margin-top:8px">Opens Finder. APHIAM reads what you choose where it is. Nothing is copied.</p>
          <div id="drop-zone" class="drop-zone" tabindex="0" role="button" aria-label="Drop GCAM files or database folders here">
            <strong>Or drop GCAM files or BaseX database folders here.</strong>
            <span class="muted small">APHIAM keeps its own copy, which you can clear later. Your original stays where it is.</span>
          </div>
          <div id="drop-status" class="muted small" aria-live="polite"></div>
          <details><summary class="small">Add by typing a path</summary>
            <div class="row"><input type="text" id="add-path" placeholder="/Users/you/GCAM/output/database_basexdb" style="flex:1">
            <button class="btn" id="add-path-go">Add</button></div>
            <p class="muted small" style="margin-top:6px">Read in place, like Choose. In Finder, select it and press ⌥⌘C to copy its path.</p></details>
        </div>
        <div class="card">
          <h2>Where APHIAM keeps scenarios</h2>
          <label class="field"><span>Scenarios folder (blank for the default)</span>
            <input type="text" id="scenarios-dir" value="${esc(data.scenarios_dir)}" placeholder="scenarios"></label>
          <div class="row"><button class="btn" id="scenarios-dir-choose">Choose folder…</button>
            <button class="btn" id="scenarios-dir-save">Use this folder</button>
            <button class="btn" data-argv="${esc(JSON.stringify(["scenarios", "--scenarios-dir", data.scenarios_dir]))}">Run aphiam scenarios</button></div>
          <p class="muted small" style="margin-top:10px">Point it at a folder that already holds your GCAM outputs and APHIAM reads every scenario in it, in place.</p>
        </div>
      </div>`;
  };

  async function waitJob(id) {
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 800));
      const data = await api("/api/commands/" + encodeURIComponent(id));
      const job = data.job || data;
      if (!job.running) return job;
    }
  }
  async function choose(kind, prompt) {
    const answer = await api("/api/scenarios/choose", { method: "POST", body: { kind: kind, prompt: prompt } });
    if (answer.unavailable) logLine("Couldn't open a chooser: " + answer.unavailable, "bad");
    return answer.path || null;
  }
  async function droppedFiles(dataTransfer) {
    const roots = Array.from(dataTransfer.items || []).map((item) => item.webkitGetAsEntry && item.webkitGetAsEntry()).filter(Boolean);
    const files = [];
    const readAll = (reader) => new Promise((resolve, reject) => {
      const out = [];
      const next = () => reader.readEntries((batch) => { if (!batch.length) resolve(out); else { out.push(...batch); next(); } }, reject);
      next();
    });
    async function walk(entry, prefix) {
      if (entry.isFile) files.push({ file: await new Promise((resolve, reject) => entry.file(resolve, reject)), path: prefix + entry.name });
      else if (entry.isDirectory) for (const child of await readAll(entry.createReader())) await walk(child, prefix + entry.name + "/");
    }
    if (roots.length) for (const entry of roots) await walk(entry, "");
    else Array.from(dataTransfer.files || []).forEach((file) => files.push({ file: file, path: file.name }));
    return { files: files, tops: [...new Set(files.map((f) => f.path.split("/")[0]))] };
  }
  async function importDropped(dataTransfer, scenariosDir) {
    const status = $("#drop-status");
    const { files, tops } = await droppedFiles(dataTransfer);
    if (!files.length) return;
    const total = files.reduce((n, f) => n + f.file.size, 0);
    const size = total >= 1e9 ? fmt(total / 1e9, 1) + " GB" : fmt(total / 1e6, 0) + " MB";
    if (total > 500e6 && !(await confirmDialog("Copy " + size + " into APHIAM?",
      `<p>APHIAM keeps its own copy of ${esc(tops.join(", "))}. Your original stays where it is.</p><p class="muted small">To avoid the copy, use <strong>Choose…</strong> instead, and APHIAM reads it where it is.</p>`, "Copy"))) return;
    const batch = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    let sent = 0, folder = "";
    try {
      for (const [i, f] of files.entries()) {
        status.textContent = `Copying ${i + 1} of ${files.length} files (${fmt(sent / 1e6, 0)} of ${fmt(total / 1e6, 0)} MB)…`;
        const response = await fetch(`/api/scenarios/upload?batch=${encodeURIComponent(batch)}&path=${encodeURIComponent(f.path)}`,
          { method: "POST", body: f.file, headers: { "Content-Type": "application/octet-stream" } });
        const answer = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(answer.error || response.statusText);
        folder = answer.folder; sent += f.file.size;
      }
      status.textContent = "Copied, now adding to APHIAM…";
      const job = await runArgv(["scenarios", "add", ...tops.map((top) => folder + "/" + top), "--move", "--scenarios-dir", scenariosDir]);
      if (job) await waitJob(job.id);
    } catch (error) {
      logLine("Copy failed: " + error.message, "bad");
    } finally {
      await api("/api/scenarios/upload?batch=" + encodeURIComponent(batch), { method: "DELETE" }).catch(() => {});
      status.textContent = "";
      state.cache = {}; render();
    }
  }
  // A file dropped anywhere else would make the browser open it. Only the drop zone takes files.
  ["dragover", "drop"].forEach((type) => window.addEventListener(type, (event) => {
    if (!event.target.closest || !event.target.closest("#drop-zone")) event.preventDefault();
  }));

  function wireScenarios() {
    const scenariosDir = ($("#scenarios-dir") || {}).value || "scenarios";
    const save = $("#scenarios-save");
    if (save) save.addEventListener("click", async () => {
      const selected = $$("input.sel:checked").map((e) => e.value);
      const ref = ($("input.ref:checked") || {}).value || "";
      await api("/api/scenarios", { method: "POST", body: { selected: selected, reference: ref } });
      $("#scenarios-saved").textContent = "saved: " + selected.length + " scenario(s), reference " + ref;
      state.cache = {};
    });
    const dir = $("#scenarios-dir-save");
    if (dir) dir.addEventListener("click", async () => {
      await api("/api/scenarios", { method: "POST", body: { scenarios_dir: $("#scenarios-dir").value.trim() } });
      state.cache = {}; render();
    });
    const dirChoose = $("#scenarios-dir-choose");
    if (dirChoose) dirChoose.addEventListener("click", async () => {
      const path = await choose("folder", "Choose the folder APHIAM reads GCAM scenarios from");
      if (!path) return;
      await api("/api/scenarios", { method: "POST", body: { scenarios_dir: path } });
      state.cache = {}; render();
    });
    const addPaths = (paths) => runArgv(["scenarios", "add", ...paths, "--link", "--scenarios-dir", scenariosDir]);
    const chooseFile = $("#choose-file");
    if (chooseFile) chooseFile.addEventListener("click", async () => {
      const path = await choose("file", "Choose a GCAM output file (.xml or .zip)");
      if (path) addPaths([path]);
    });
    const chooseFolder = $("#choose-folder");
    if (chooseFolder) chooseFolder.addEventListener("click", async () => {
      const path = await choose("folder", "Choose a GCAM BaseX database folder");
      if (path) addPaths([path]);
    });
    const typed = $("#add-path-go");
    if (typed) typed.addEventListener("click", () => {
      const input = $("#add-path");
      const path = input.value.trim();
      if (!path) { hint(input, "Paste a path first"); return; }
      addPaths([path]);
    });
    $$("button[data-remove-entry]").forEach((button) => button.addEventListener("click", async () => {
      const name = button.getAttribute("data-remove-entry");
      const data = state.cache["/api/scenarios"] || await api("/api/scenarios");
      const entry = (data.entries || []).find((e) => e.name === name) || {};
      const labels = data.scenarios.filter((s) => s.entry === name).map((s) => s.label);
      const what = labels.length > 1 ? ` (scenarios ${labels.join(", ")})` : "";
      const ok = await confirmDialog(entry.link ? `Remove ${name}?` : `Clear APHIAM's copy of ${name}?`,
        entry.link ? `<p>APHIAM stops reading it${esc(what)}. Your files at <code>${esc(entry.target)}</code> stay where they are.</p>`
          : `<p>Deletes APHIAM's copy${esc(what)}. The original you added it from is not affected.</p>`, entry.link ? "Remove" : "Clear copy");
      if (ok) runArgv(["scenarios", "remove", name, "--yes", "--scenarios-dir", scenariosDir]);
    }));
    const clear = $("#scenarios-clear");
    if (clear) clear.addEventListener("click", async () => {
      if (await confirmDialog("Clear all scenarios?", "<p>Removes every scenario from APHIAM and deletes APHIAM's own copies. Your original files are not affected.</p>", "Clear all"))
        runArgv(["scenarios", "remove", "--all", "--yes", "--scenarios-dir", scenariosDir]);
    });
    const zone = $("#drop-zone");
    if (zone) {
      ["dragenter", "dragover"].forEach((type) => zone.addEventListener(type, (event) => { event.preventDefault(); zone.classList.add("over"); }));
      ["dragleave", "drop"].forEach((type) => zone.addEventListener(type, () => zone.classList.remove("over")));
      zone.addEventListener("drop", (event) => { event.preventDefault(); importDropped(event.dataTransfer, scenariosDir); });
    }
  }

  // ---- Run
  // keep starts as null and takes the engine's default (run.DEFAULT_KEEP) on first load.
  const runForm = { population: "", power_sector: "gcam", emissions_mass: null, keep: null, iterations: 0, workers: 1, rebuild_data: false, allow_unpinned: false };
  screens.run = async function () {
    const data = await api("/api/run?workers=" + encodeURIComponent(runForm.workers || 1));
    const opt = data.options;
    if (runForm.keep === null) runForm.keep = opt.keep.default.slice();
    if (runForm.emissions_mass === null) runForm.emissions_mass = opt.emissions_mass.default;
    if (runForm.population === "") runForm.population = "";
    const outputs = data.outputs.steps;
    const stepRows = data.steps.concat(["all"]).map((step) => {
      const done = step === "all" ? Object.values(outputs).every(Boolean) : outputs[step];
      return `<tr class="${step === "all" ? "all" : ""}">
        <td class="step-name">${esc(step)}</td>
        <td class="step-state">${step === "all" ? `<span class="muted small">every step in order</span>` : statusPill(done ? "output present" : "no output", done ? "ok" : "gray")}</td>
        <td><span class="cmd" data-cmd-for="${esc(step)}"></span></td>
        <td class="step-go"><button class="btn ${step === "all" ? "primary" : ""}" data-step="${esc(step)}">Run ${esc(step)}</button></td>
      </tr>`;
    }).join("");
    const est = data.estimate;
    const macro = data.features.find((f) => f.name === "macro") || {};
    return `
      ${head("run", `Each step is one <code>aphiam run</code> command on ${esc(data.region.label)}. Outputs go to <code>${esc(data.run_dir)}</code>.`)}
      <div class="band r2">
        <div class="card">
          <h2>Time</h2>
          ${est ? `<div class="estimate"><span class="figure">${/^about /.test(est.text) ? `<span class="about">about</span>${esc(est.text.slice(6))}` : esc(est.text)}</span><p>for the InMAP step. ${esc(est.note)}</p></div>` : `<p class="muted">Select scenarios first to estimate the time.</p>`}
          ${est && est.suggest_cluster ? `<div class="callout warn" style="margin-top:16px"><strong>Consider a cluster.</strong> This run is more than one scenario-year. ${inlineMd(data.cluster_note)}</div>` : ""}
          <ul class="alts">${data.features.filter((f) => f.name.startsWith("cluster")).map((f) => `<li class="dim" title="${esc(f.description)}"><span class="dot" aria-hidden="true"></span><span>${esc(f.description)}. In development, <code>${esc(f.command)}</code>.</span></li>`).join("")}</ul>
        </div>
        <div class="card">
          <h2>This run</h2>
          <table><tbody>
            <tr><td>Scenarios</td><td class="num">${esc(data.scenario_count)}</td></tr>
            <tr><td>Years, at most</td><td class="num">${esc(data.year_count)}</td></tr>
            <tr><td>Reference</td><td class="num">${esc(data.reference || "")}</td></tr>
          </tbody></table>
          <p class="muted small" style="margin-top:10px">Each scenario runs to its own last period.</p>
        </div>
      </div>
      <div class="card">
        <h2>Options</h2>
        <fieldset class="frow"><legend>Population</legend><div class="fbody">
          <label class="inline"><input type="radio" name="population" value="" ${!runForm.population ? "checked" : ""}> region default (<code>${esc(opt.population.default)}</code>)</label>
          <label class="inline"><input type="radio" name="population" value="gcam" ${runForm.population === "gcam" ? "checked" : ""}> GCAM (recommended)</label>
          <label class="inline"><input type="radio" name="population" value="baseline" ${runForm.population === "baseline" ? "checked" : ""}> the health baseline's own</label>
          <div id="baseline-warning" class="callout warn small ${runForm.population === "baseline" ? "" : "hidden"}" style="margin-top:8px">${esc(opt.population.baseline_warning)}</div>
        </div></fieldset>
        <fieldset class="frow"><legend>Power sector</legend><div class="fbody">
          <label class="inline"><input type="radio" name="power" value="gcam" ${runForm.power_sector !== "macro" ? "checked" : ""}> GCAM</label>
          <label class="inline dim" title="${esc(macro.description || "")}"><input type="radio" name="power" value="macro" ${runForm.power_sector === "macro" ? "checked" : ""}> MACRO (in development)</label>
        </div></fieldset>
        <fieldset class="frow"><legend>Emission masses</legend><div class="fbody">
          <label class="inline"><input type="radio" name="emissions_mass" value="package" ${runForm.emissions_mass !== "gcam" ? "checked" : ""}> from the region's emissions package</label>
          <label class="inline ${opt.emissions_mass.gcam_available ? "" : "dim"}" title="${esc(opt.emissions_mass.note)}"><input type="radio" name="emissions_mass" value="gcam" ${runForm.emissions_mass === "gcam" ? "checked" : ""} ${opt.emissions_mass.gcam_available ? "" : "disabled"}> GCAM's own, spatially allocated by the package${opt.emissions_mass.gcam_available ? "" : " (this region's package cannot yet)"}</label>
        </div></fieldset>
        <fieldset class="frow"><legend>Keep which steps' outputs</legend><div class="fbody">
          <div class="row" style="margin-top:0;gap:20px">${opt.keep.choices.map((k) => `<label class="inline" style="margin:0"><input type="checkbox" name="keep" value="${esc(k)}" ${runForm.keep.includes(k) ? "checked" : ""}> <span class="mono">${esc(k)}</span></label>`).join("")}</div>
          <div class="muted small">Results (health, comparison with monitors, report) always stay. A kept output is reused when nothing that fed it changed, and the log says so.</div>
        </div></fieldset>
        <fieldset class="frow"><legend>InMAP</legend><div class="fbody">
          <label class="field"><span>Iterations (0 runs to convergence)</span><input type="number" id="iterations" min="0" value="${esc(runForm.iterations)}" style="width:8rem"></label>
          <label class="field"><span>Workers in parallel</span><input type="number" id="workers" min="1" value="${esc(runForm.workers)}" style="width:8rem"></label>
          <label class="inline"><input type="checkbox" id="rebuild" ${runForm.rebuild_data ? "checked" : ""}> rebuild fixed datasets (<code>--rebuild-data</code>)</label>
          <label class="inline"><input type="checkbox" id="unpinned" ${runForm.allow_unpinned ? "checked" : ""}> allow unpinned packages</label>
        </div></fieldset>
      </div>
      <div class="card">
        <h2>Steps</h2>
        <table class="steps"><thead><tr><th>Step</th><th>Output</th><th>Exact command</th><th></th></tr></thead><tbody>${stepRows}</tbody></table>
        <p class="muted small" style="margin-top:10px">The command runs in the log below. It survives a page reload, and Cancel stops it.</p>
      </div>`;
  };
  // A number too large to send exactly becomes the largest one that is, never the least.
  function wholeNumber(text, least) {
    const n = Math.floor(Number(text));
    return Number.isNaN(n) ? least : Math.min(Math.max(least, n), Number.MAX_SAFE_INTEGER);
  }
  function readRunForm() {
    runForm.population = ($("input[name=population]:checked") || {}).value || "";
    runForm.power_sector = ($("input[name=power]:checked") || {}).value || "gcam";
    runForm.emissions_mass = ($("input[name=emissions_mass]:checked") || {}).value || "package";
    runForm.keep = $$("input[name=keep]:checked").map((e) => e.value);
    // Whole numbers, at least 0 iterations and 1 worker. The fields show what is sent.
    runForm.iterations = wholeNumber($("#iterations").value, 0);
    runForm.workers = wholeNumber($("#workers").value, 1);
    $("#iterations").value = runForm.iterations;
    $("#workers").value = runForm.workers;
    runForm.rebuild_data = $("#rebuild").checked;
    runForm.allow_unpinned = $("#unpinned").checked;
    return {
      population: runForm.population || null, power_sector: runForm.power_sector, emissions_mass: runForm.emissions_mass, keep: runForm.keep,
      iterations: runForm.iterations, workers: runForm.workers, rebuild_data: runForm.rebuild_data, allow_unpinned: runForm.allow_unpinned,
    };
  }
  async function previewRunCommands() {
    const body = readRunForm();
    for (const el of $$("[data-cmd-for]")) {
      const step = el.getAttribute("data-cmd-for");
      try {
        const data = await api("/api/run/command", { method: "POST", body: Object.assign({ step: step, dry_run: true }, body) });
        el.textContent = data.command;
      } catch (e) { el.textContent = e.message; }
    }
  }
  function wireRun() {
    $$("input[name=population]").forEach((e) => e.addEventListener("change", () => {
      $("#baseline-warning").classList.toggle("hidden", e.value !== "baseline");
    }));
    $("#workers").addEventListener("change", () => { readRunForm(); state.cache = {}; render(); });
    // A workers change renders the screen again, which previews the commands itself.
    $$("#screen input, #screen select").filter((e) => e.id !== "workers")
      .forEach((e) => e.addEventListener("change", previewRunCommands));
    $$("button[data-step]").forEach((button) => button.addEventListener("click", async () => {
      const step = button.getAttribute("data-step");
      const body = readRunForm();
      if (body.power_sector === "macro") {
        /* still sent: the engine says it is in development, in the log */
      }
      try {
        const data = await api("/api/run/command", { method: "POST", body: Object.assign({ step: step }, body) });
        follow(data.job);
      } catch (error) {
        logLine("aphiam run " + step, "cmd");
        logLine("not started: " + error.message, "bad");
      }
    }));
    previewRunCommands();
  }

  // ---- Results
  const RESULT_STEPS = { activity: "Activity", emissions: "Emissions", inmap: "InMAP", correct: "Correction", health: "Health", compare: "Compare", report: "Report" };
  const NEEDS = { emissions: "activity", inmap: "emissions", correct: "InMAP", health: "InMAP", compare: "InMAP", report: "health" };
  const resultsForm = { step: "", crf: "", level: "", year: "", scenario: "", table: "avoided", actScenario: "", actType: "", emPart: "total_kt" };
  // Numbers of any size, readable: 3 significant digits, thousands separated.
  const num = (v) => (v == null || Number.isNaN(Number(v))) ? "" :
    Math.abs(Number(v)) >= 1000 ? Math.round(Number(v)).toLocaleString() : Number(Number(v).toPrecision(3)).toString();
  const fileLink = (path, label) => `<a href="/api/results/file?path=${encodeURIComponent(path)}" target="_blank">${esc(label || path)}</a>`;

  screens.results = async function () {
    const data = await api("/api/results");
    const r = data.outputs.steps;
    const order = Object.keys(RESULT_STEPS);
    if (!(resultsForm.step in RESULT_STEPS)) {
      const done = order.filter((step) => r[step]);
      resultsForm.step = done.length ? done[done.length - 1] : "activity";
    }
    const step = resultsForm.step;
    const tabs = `<div class="tabs" role="tablist">${order.map((s) => `<button class="tab ${s === step ? "active" : ""}" role="tab" aria-selected="${s === step}" data-result-step="${s}"><span>${esc(RESULT_STEPS[s])}</span>${statusPill(r[s] ? "done" : "not run", r[s] ? "ok" : "gray")}</button>`).join("")}</div>`;
    const body = r[step] ? await resultSections[step](data) :
      `<div class="card"><div class="empty">The ${esc(RESULT_STEPS[step].toLowerCase())} step hasn't run for ${esc(data.region.label)} yet${NEEDS[step] ? ` (it needs the ${esc(NEEDS[step])} outputs first)` : ""}. <a href="#run">Run it on the Run screen</a> and its output will appear here.</div></div>`;
    return `${head("results", `Run folder <code>${esc(data.run_dir)}</code>. One tab per step. Once a step has run, its output is here.`)}
      ${syntheticNote(data)}${tabs}${body}`;
  };

  const resultSections = {
    async activity(data) {
      const first = await api("/api/results/activity");
      if (!resultsForm.actScenario) resultsForm.actScenario = (first.scenarios[0] || {}).label || "";
      const q = new URLSearchParams({ scenario: resultsForm.actScenario });
      if (resultsForm.actType) q.set("sector_type", resultsForm.actType);
      const a = await api("/api/results/activity?" + q.toString());
      const t = a.table;
      const scenarioRows = a.scenarios.map((s) => {
        const pop = s.population_thousands || {};
        const years = Object.keys(pop).sort();
        // A scenario runs to its own last period, so only a listed year before it is a gap.
        const last = (s.model_years || []).slice(-1)[0];
        const gaps = (s.years_missing || []).filter((y) => last === undefined || y < last);
        return `<tr><td><strong>${esc(s.label)}</strong></td><td>${esc(s.scenario_name || "")}</td><td>${esc(s.kind)} <span class="mono small muted">${esc(s.source || "")}</span></td><td class="num">${num(s.rows)}</td><td class="mono small">${esc((s.model_years || s.years_found || []).join(", "))}${gaps.length ? ` <span class="status warn">missing ${esc(gaps.join(", "))}</span>` : ""}</td><td class="num">${years.length ? `${num(pop[years[0]] * 1000)} → ${num(pop[years[years.length - 1]] * 1000)}` : ""}</td></tr>`;
      }).join("");
      const shown = t.rows.slice(0, 500);
      const tableRows = shown.map((row) => `<tr><td>${esc(row.sector_type)}</td><td>${esc(row.sector)}</td><td>${esc(row.flow)}: ${esc(row.flow_name)}</td><td class="mono small">${esc(row.unit)}</td>${t.years.map((y) => `<td class="num">${num(row[String(y)])}</td>`).join("")}</tr>`).join("");
      return `
      <div class="card">
        <h2>Scenarios read from GCAM</h2>
        <p class="muted small">${esc(a.gcam_region || "")}, model years <span class="mono">${esc((a.years || []).join(", "))}</span>, each scenario to its own last period. Population is GCAM's, from the first to the last year.</p>
        <table><thead><tr><th>Label</th><th>GCAM scenario</th><th>Source</th><th class="num">Rows</th><th>Years</th><th class="num">Population</th></tr></thead><tbody>${scenarioRows}</tbody></table>
      </div>
      <div class="card">
        <h2>Activity by sector and year</h2>
        <div class="row">
          <label class="field"><span>Scenario</span><select id="act-scenario">${a.scenarios.map((s) => `<option ${s.label === resultsForm.actScenario ? "selected" : ""}>${esc(s.label)}</option>`).join("")}</select></label>
          <label class="field"><span>Sector type</span><select id="act-type"><option value="">all</option>${t.sector_types.map((x) => `<option ${x === resultsForm.actType ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
        </div>
        <div class="table-wrap"><table><thead><tr><th>Type</th><th>Sector</th><th>Flow</th><th>Unit</th>${t.years.map((y) => `<th class="num">${esc(y)}</th>`).join("")}</tr></thead><tbody>${tableRows || `<tr><td colspan="${4 + t.years.length}" class="muted">no rows</td></tr>`}</tbody></table></div>
        <p class="muted small">Summed over subsectors and technologies${t.rows.length > 500 ? ` (showing 500 of ${t.rows.length} rows, and the CSV has them all)` : ""}. ${fileLink("activity/" + resultsForm.actScenario + ".csv", "Download " + resultsForm.actScenario + ".csv")}</p>
      </div>`;
    },

    async emissions(data) {
      const e = await api("/api/results/emissions");
      const part = resultsForm.emPart;
      const rows = [];
      for (const pollutant of e.pollutants) for (const scenario of e.scenarios) {
        const values = Object.fromEntries(e.rows.filter((x) => x.pollutant === pollutant && x.scenario === scenario).map((x) => [x.year, x[part]]));
        rows.push(`<tr><td>${esc(pollutant.replace("_", "."))}</td><td>${esc(scenario)}</td>${e.years.map((y) => `<td class="num">${values[y] == null ? "" : fmt(values[y], 1)}</td>`).join("")}</tr>`);
      }
      const files = e.files.map((f) => `<li>${fileLink(f.path, f.path.replace(/^emissions\//, ""))} <span class="muted small">${num(f.bytes / 1024)} KB</span></li>`).join("");
      const producer = e.producer || {};
      return `
      <div class="card">
        <h2>Emissions by pollutant and year</h2>
        <p class="muted small">Kilotonnes a year, from the files InMAP reads, which are elevated stacks and the ground-level grid. Made by <code>${esc(producer.package || "")}</code> ${esc(producer.version || "")} <span class="mono small muted">${esc((producer.commit || "").slice(0, 12))}</span>.</p>
        <div class="row"><label class="field"><span>Show</span><select id="em-part">
          <option value="total_kt" ${part === "total_kt" ? "selected" : ""}>total</option>
          <option value="ground_kt" ${part === "ground_kt" ? "selected" : ""}>ground level</option>
          <option value="stacks_kt" ${part === "stacks_kt" ? "selected" : ""}>stacks</option></select></label></div>
        <div class="table-wrap"><table><thead><tr><th>Pollutant</th><th>Scenario</th>${e.years.map((y) => `<th class="num">${esc(y)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
        ${(e.notes || []).map((n) => `<div class="callout warn">${esc(n)}</div>`).join("")}
      </div>
      <div class="card">
        <h2>Other files the emissions package wrote</h2>
        <p class="muted small">Such as its emission factor table and checks. APHIAM doesn't read these. They're here to look at.</p>
        ${files ? `<ul class="files">${files}</ul>` : `<div class="empty">None.</div>`}
      </div>`;
    },

    async inmap(data) {
      const m = await api("/api/results/inmap");
      const rows = m.rows.map((x) => `<tr><td class="mono">${esc(x.scenario)}</td><td class="mono">${esc(x.year)}</td><td>${statusPill(x.status || "?", x.status === "complete" ? "ok" : "warn")}</td><td>${x.converged === false ? statusPill("no", "warn") : x.converged ? "yes" : ""}</td><td class="num">${fmt(x.pop_weighted_pm25, 2)}</td><td class="num">${fmt(x.max_pm25, 1)}</td><td class="num">${num(x.cells)}</td></tr>`).join("");
      return `
      <div class="card">
        <h2>InMAP simulations</h2>
        <p class="muted small"><span class="mono">${esc(m.completed_jobs)}</span> of <span class="mono">${esc(m.job_count)}</span> simulations complete. PM2.5 in µg/m³, weighted by InMAP's own population, and in the highest cell.</p>
        <div class="table-wrap"><table><thead><tr><th>Scenario</th><th>Year</th><th>Status</th><th>Converged</th><th class="num">PM2.5 weighted by InMAP population (whole grid)</th><th class="num">Highest PM2.5</th><th class="num">Cells</th></tr></thead><tbody>${rows || `<tr><td colspan="7" class="muted">no simulations recorded</td></tr>`}</tbody></table></div>
      </div>`;
    },

    async health(data) {
      if (!resultsForm.crf) resultsForm.crf = data.primary_crf;
      if (!resultsForm.level) resultsForm.level = data.levels[0] || "";
      if (!resultsForm.year) resultsForm.year = String(data.years[data.years.length - 1] || "");
      const crfRows = data.crfs.map((c) => `<tr><td>${esc(c.label)}${c.primary ? " <strong>(primary)</strong>" : ""}</td><td class="mono small">${esc(c.crf_id)}</td><td>${esc(c.endpoint)}</td><td>${esc(c.source)}</td><td>${statusPill(c.status.startsWith("complete") ? "ran" : c.status, c.status.startsWith("complete") ? "ok" : "gray")}</td></tr>`).join("");
      const regionRows = data.region_avoided.filter((row) => row.crf_id === resultsForm.crf).map((row) =>
      `<tr><td class="mono">${esc(row.scenario)}</td><td class="mono">${esc(row.year)}</td><td class="num">${fmt(row.avoided_deaths, 0)}</td><td class="num">${fmt(row.avoided_deaths_ci_low, 0)} to ${fmt(row.avoided_deaths_ci_high, 0)}</td></tr>`).join("");
      return `
      ${data.health.inmap_converged === false ? `<div class="callout warn">${esc(data.health.inmap_note)}</div>` : ""}
      ${(data.health.warnings || []).map((w) => `<div class="callout warn">${esc(w)}</div>`).join("")}
      <p class="muted">Deaths attributable to in-region PM2.5, and avoided deaths (reference <code>${esc(data.reference)}</code> minus scenario), by every level the health package declares.</p>
      <div class="card">
        <h2>Concentration-response functions</h2>
        <table><thead><tr><th>Function</th><th>ID</th><th>Endpoint</th><th>Source</th><th>Status</th></tr></thead><tbody>${crfRows}</tbody></table>
      </div>
      <div class="card">
        <h2>Avoided deaths for the whole region</h2>
        <label class="field"><span>Function</span><select id="crf-select">${data.crfs.filter((c) => c.status.startsWith("complete")).map((c) => `<option value="${esc(c.crf_id)}" ${c.crf_id === resultsForm.crf ? "selected" : ""}>${esc(c.label)}</option>`).join("")}</select></label>
        <table style="max-width:760px"><thead><tr><th>Scenario</th><th>Year</th><th class="num">Avoided deaths</th><th class="num">CRF range</th></tr></thead><tbody>${regionRows || `<tr><td colspan="4" class="muted">no rows for this function</td></tr>`}</tbody></table>
      </div>
      <div class="card">
        <h2>By admin level</h2>
        <div class="row">
          <label class="field"><span>Table</span><select id="table-select">
            <option value="avoided" ${resultsForm.table === "avoided" ? "selected" : ""}>avoided deaths</option>
            <option value="deaths" ${resultsForm.table === "deaths" ? "selected" : ""}>attributable deaths</option>
            <option value="exposure" ${resultsForm.table === "exposure" ? "selected" : ""}>population-weighted PM2.5 by admin unit</option></select></label>
          <label class="field"><span>Level</span><select id="level-select">${data.levels.map((l) => `<option ${l === resultsForm.level ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
          <label class="field"><span>Year</span><select id="year-select">${data.years.map((y) => `<option ${String(y) === resultsForm.year ? "selected" : ""}>${esc(y)}</option>`).join("")}</select></label>
          <label class="field"><span>Scenario</span><select id="scenario-select"><option value="">all</option>${data.scenarios.map((s) => `<option ${s === resultsForm.scenario ? "selected" : ""}>${esc(s)}</option>`).join("")}</select></label>
        </div>
        <div id="level-table" class="table-wrap"><div class="muted">loading…</div></div>
        <p class="muted small" style="margin-top:10px">Health is computed by admin unit. The InMAP grid is used only for the maps.</p>
      </div>`;
    },

    async correct(data) {
      const v = data.correction.manifest || {};
      const c = v.counts || {};
      const t = v.target || {};
      const rows = (data.correction.evaluation || []).filter((row) => row.monitors === "all");
      const names = (v.evaluation || {}).metrics || [];
      return `
      <div class="card">
        <h2>Bias correction</h2>
        <dl class="kv">
          <dt>Status</dt><dd>${statusPill(v.status || "", v.status === "decided" ? "ok" : "warn")}</dd>
          <dt>Form, target</dt><dd>${esc(v.form)}, ${esc(t.kind)} ${esc(t.product || "")} ${esc((t.years || []).join(", "))}</dd>
          <dt>Cells in the domain</dt><dd><span class="mono">${num((v.domain || {}).cells)}</span>, of which <span class="mono">${num(c.corrected)}</span> corrected, <span class="mono">${num(c.no_target)}</span> without a target value, <span class="mono">${num(c.nearest)}</span> from the nearest cell</dd>
        </dl>
        ${rows.length ? `<div class="table-wrap"><table><thead><tr><th>Field (all monitors)</th>${names.map((n) => `<th class="num">${esc(n)}</th>`).join("")}</tr></thead><tbody>
          ${rows.map((row) => `<tr><td>${esc(row.field)}</td>${names.map((n) => `<td class="num">${fmt(row[n], 2)}</td>`).join("")}</tr>`).join("")}
        </tbody></table></div>` : `<div class="empty">No evaluation against monitors.</div>`}
      </div>`;
    },

    async compare(data) {
      const v = data.compare.manifest || {};
      const d = v.diagnostics || {};
      const r = data.outputs.steps;
      return `
      <div class="card">
        <h2>Comparison with monitors</h2>
        ${r.compare ? `<table style="max-width:760px"><tbody>
          <tr><td>Year, pollutant</td><td class="num">${esc(v.year)}, ${esc(v.pollutant)}</td></tr>
          <tr><td>Monitors</td><td class="num">${esc(d.monitor_count)}</td></tr>
          <tr><td>Mean residual (observed − modeled), µg/m³</td><td class="num">${fmt(d.mean_residual_ugm3, 2)}</td></tr>
          <tr><td>RMSE, µg/m³</td><td class="num">${fmt(d.rmse_ugm3, 2)}</td></tr>
          <tr><td>Leave-one-out cross-validated RMSE of the fused surface at stations, µg/m³</td><td class="num">${fmt(d.loo_fused_rmse_ugm3, 2)}</td></tr>
          </tbody></table>
          <p class="muted small" style="margin-top:10px">${esc(v.note)}</p>
          <details><summary>Monitor table (${data.compare.comparison.length} rows)</summary>
            <div class="table-wrap"><table><thead><tr><th>Station</th><th class="num">Observed</th><th class="num">Modeled</th><th class="num">Residual</th></tr></thead><tbody>
            ${data.compare.comparison.map((m) => `<tr><td class="mono">${esc(m.station_id)}</td><td class="num">${fmt(m.observed_pm25_ugm3, 2)}</td><td class="num">${fmt(m.modeled_pm25_ugm3, 2)}</td><td class="num">${fmt(m.residual_ugm3, 2)}</td></tr>`).join("")}
            </tbody></table></div></details>` : `<div class="empty">No comparison outputs (the region may have no air quality package).</div>`}
      </div>`;
    },

    async report(data) {
      const figures = data.figures.map((f) => `<figure><img src="/api/results/file?path=figures/${encodeURIComponent(f)}" alt="${esc(f)}" loading="lazy"><figcaption>${esc(f)}</figcaption></figure>`).join("");
      const record = data.record || {};
      const providers = record.providers || {};
      const recordRows = Object.entries(providers).map(([role, p]) => `<tr><td>${esc(role)}</td><td><code>${esc(p.package)}</code> <span class="mono">${esc((p.producer || {}).version || "")}</span></td><td class="mono small">${esc(((p.producer || {}).commit || "").slice(0, 12))}</td><td>${!p.matches_pin ? statusPill("not at pin", "warn") : p.uncommitted_changes ? statusPill("at pin, uncommitted changes", "warn") : statusPill("at pin", "ok")}</td></tr>`).join("");
      const activity = record.activity || {};
      const scenarioRows = Object.entries(activity.scenarios || {}).map(([label, s]) => `<tr><td class="mono">${esc(label)}</td><td class="mono small">${esc(s.source)}</td><td class="mono small">${esc(Object.values(s.source_sha256 || {}).map((h) => h.slice(0, 12)).join(", "))}</td></tr>`).join("");
      return `
      <div class="card">
        <h2>Figures and maps</h2>
        ${figures ? `<div class="figures">${figures}</div>` : `<div class="empty">No figures: run the report step.</div>`}
        ${data.tables.length ? `<p class="small" style="margin-top:14px">Tables: ${data.tables.map((t) => `<a href="/api/results/file?path=tables/${encodeURIComponent(t)}" target="_blank">${esc(t)}</a>`).join(", ")}</p>` : ""}
      </div>
      <div class="card">
        <h2>Methods paragraph and bibliography</h2>
        ${data.methods ? markdown(data.methods) : `<div class="empty">Run the report step to write methods.md.</div>`}
        <div class="row"><button class="btn" data-argv="${esc(JSON.stringify(["methods", "--region", data.region.synthetic ? data.region.path : data.region.name]))}">Run aphiam methods</button></div>
      </div>
      <div class="card">
        <h2>What this run was built from</h2>
        <p class="muted small">From <code>run_record.json</code>, the version of every input.</p>
        <table><thead><tr><th>Role</th><th>Package</th><th>Commit</th><th>Pin</th></tr></thead><tbody>${recordRows || `<tr><td colspan="4" class="muted">no packages recorded</td></tr>`}</tbody></table>
        <dl class="kv" style="margin:16px 0">
          <dt>Region config</dt><dd class="mono small">${esc(record.region_config || "")} ${esc((record.region_config_sha256 || "").slice(0, 12))}</dd>
          <dt>InMAP</dt><dd><span class="mono">${esc((record.options || {}).inmap || "")}</span>, converged: <span class="mono">${esc(String(data.health.inmap_converged))}</span></dd>
          <dt>Population</dt><dd class="mono">${esc(data.health.population_source)}</dd>
          <dt>Options</dt><dd class="mono small">${Object.entries(record.options || {}).map(([k, v]) => esc(k + ": " + (Array.isArray(v) ? v.join(", ") : v))).join("<br>")}</dd>
          <dt>Health baseline</dt><dd>${esc((data.health.health_baseline || {}).admin_units)} ${esc((data.health.health_baseline || {}).admin_level)} units, from ${esc(((data.health.health_baseline || {}).producer || {}).package)} ${esc(((data.health.health_baseline || {}).producer || {}).version || "")} <span class="mono small muted">${esc((((data.health.health_baseline || {}).producer || {}).commit || "").slice(0, 12))}</span></dd>
        </dl>
        ${scenarioRows ? `<table><thead><tr><th>Scenario</th><th>Source</th><th>SHA-256</th></tr></thead><tbody>${scenarioRows}</tbody></table>` : ""}
      </div>
      <div class="card dim">
        <h2>For GCAM modelers (planned)</h2>
        <ul class="alts">${data.features.map((f) => `<li class="dim"><span class="dot" aria-hidden="true"></span><span>${esc(f.description)}. In development, <code>${esc(f.command)}</code>.</span></li>`).join("")}</ul>
      </div>`;
    },
  };
  async function loadLevelTable() {
    const box = $("#level-table");
    if (!box) return;
    const q = new URLSearchParams({ name: resultsForm.table, level: resultsForm.level, year: resultsForm.year });
    if (resultsForm.scenario) q.set("scenario", resultsForm.scenario);
    if (resultsForm.table !== "exposure") q.set("crf_id", resultsForm.crf);
    try {
      const data = await api("/api/results/table?" + q.toString());
      if (!data.rows.length) { box.innerHTML = `<div class="muted">no rows</div>`; return; }
      const columns = Object.keys(data.rows[0]).filter((c) => !["level"].includes(c));
      box.innerHTML = `<table><thead><tr>${columns.map((c) => `<th class="${typeof data.rows[0][c] === "number" ? "num" : ""}">${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
        data.rows.slice(0, 1000).map((row) => `<tr>${columns.map((c) => `<td class="${typeof row[c] === "number" ? "num" : /_id$/.test(c) ? "mono" : ""}">${typeof row[c] === "number" ? (c === "year" ? esc(row[c]) : fmt(row[c], 2)) : esc(row[c])}</td>`).join("")}</tr>`).join("") +
        `</tbody></table>` + (data.total > 1000 ? `<div class="muted small">showing 1000 of ${data.total} rows, and the CSV has them all</div>` : "");
    } catch (e) { box.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }
  function wireResults() {
    $$("button[data-result-step]").forEach((button) => button.addEventListener("click", () => { resultsForm.step = button.getAttribute("data-result-step"); render(); }));
    const bind = (id, key, rerender) => { const el = $(id); if (el) el.addEventListener("change", () => { resultsForm[key] = el.value; if (rerender) { state.cache = {}; render(); } else loadLevelTable(); }); };
    bind("#crf-select", "crf", true); bind("#table-select", "table"); bind("#level-select", "level"); bind("#year-select", "year"); bind("#scenario-select", "scenario");
    bind("#act-scenario", "actScenario", true); bind("#act-type", "actType", true); bind("#em-part", "emPart", true);
    loadLevelTable();
  }

  // ---- Analysis
  screens.analysis = async function () {
    const data = await api("/api/analysis");
    const rows = data.features.map((f) => {
      const argv = ["analysis", f.name, "--region", data.region_argument];
      return `<tr>
        <td class="mono" style="font-weight:600">${esc(f.name)}</td>
        <td>${esc(f.description)}</td>
        <td>${statusPill("in development", "in_development")}${cmdLine(argv)}</td>
        <td style="text-align:right"><button class="btn small" aria-disabled="true" data-argv="${esc(JSON.stringify(argv))}">Run (shows what is missing)</button></td>
      </tr>`;
    }).join("");
    return `
      ${head("analysis", `None of these is built yet. Each button runs its command, which says what is missing. The list comes from <code>src/aphiam/run/development.py</code>.`)}
      ${data.run_exists ? "" : `<div class="callout">No finished run for ${esc(data.region.label)} yet.</div>`}
      <div class="card">
        <h2>Analyses</h2>
        <table><thead><tr><th>Analysis</th><th>What it will do</th><th>Status and command</th><th></th></tr></thead><tbody>${rows}</tbody></table>
      </div>`;
  };

  // ---- History
  screens.history = async function () {
    const data = await api("/api/history");
    const rows = data.entries.map((e) => `
      <tr>
        <td class="mono small" style="white-space:nowrap">${esc(when(e.started))}</td>
        <td><code>${esc(e.command)}</code>${e.message && e.outcome !== "ok" ? `<div class="muted small">${esc(e.message)}</div>` : ""}</td>
        <td>${statusPill(e.outcome.replace("_", " "), e.outcome)}</td>
        <td class="mono small">${esc(e.origin)}</td>
        <td class="num small">${e.seconds == null ? "" : fmt(e.seconds, 0) + " s"}</td>
        <td style="white-space:nowrap;text-align:right">
          <button class="btn small" data-copy="${esc(e.command)}">Copy</button>
          <button class="btn small" data-argv="${esc(JSON.stringify(e.argv))}">Rerun</button>
          <a class="btn small" href="/api/history/${encodeURIComponent(e.id)}/log" target="_blank">Log</a>
        </td>
      </tr>`).join("");
    return `
      ${head("history", `With its outcome and log, from <code>${esc(data.file)}</code>. The command line shows the same list with <code>aphiam history</code>.`)}
      ${rows ? `<div class="card"><h2>Commands, newest first</h2><div class="table-wrap" style="max-height:70vh;border-top:0"><table><thead><tr><th>When</th><th>Command</th><th>Outcome</th><th>From</th><th class="num">Took</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></div>`
        : `<div class="card"><div class="empty">Nothing yet. Run a command.</div></div>`}`;
  };

  // ---- Settings
  screens.settings = async function () {
    const data = await api("/api/settings");
    const inmap = data.inmap;
    const latest = inmap.latest_check;
    const keys = data.keys.length ? data.keys.map((k) => `
      <div class="row">
        <label class="field" style="flex:1"><span><code>${esc(k.env)}</code> ${k.set ? statusPill("set", "ok") : statusPill("missing", "missing")}<br><span class="muted" style="font-weight:400">${esc(k.description)} (${esc(k.package)}) ${k.url ? `<a href="${esc(safeUrl(k.url))}" target="_blank" rel="noopener">Get one</a>` : ""}</span></span>
          <input type="password" autocomplete="off" data-key="${esc(k.env)}" placeholder="${k.set ? "enter a new value to replace it" : "paste the key"}"></label>
        <button class="btn" data-save-key="${esc(k.env)}">Save</button>
      </div>`).join("") : `<p class="muted">This region's packages name no credentials.</p>`;
    return `
      ${head("settings", "")}
      <div class="card">
        <h2>API keys</h2>
        <p class="muted small">Write only. A key goes to <code>aphiam keys set NAME</code> on its standard input, into <code>.env</code>, and is never shown, logged or recorded.</p>
        ${keys}
      </div>
      <div class="band r2e">
      <div class="card">
        <h2>InMAP version</h2>
        <dl class="kv">
          <dt>Pinned</dt><dd>${esc(inmap.label)} <span class="mono">${esc(inmap.version || "")}</span>, model data <span class="mono">${esc(inmap.model_data_version || "")}</span> (<code>configs/inmap/${esc(inmap.name)}.yaml</code>)</dd>
          <dt>Installed</dt><dd>${inmap.installed ? `<span class="mono">${esc(inmap.installed_version || "yes")}</span>` : statusPill("not installed", "missing")}</dd>
          <dt>Newer release?</dt><dd>${latest ? (inmap.newer_available ? statusPill("newer: " + latest.latest.tag, "warn") + ` <a href="${esc(safeUrl(latest.latest.url))}" target="_blank" rel="noopener">release</a>` : statusPill("pinned is the latest", "ok")) + ` <span class="muted small">checked ${esc(when(latest.checked_at_utc))}</span>` : `<span class="muted">Not checked. The button below checks, and it is the only time APHIAM contacts GitHub.</span>`}</dd>
          <dt>Available configs</dt><dd class="mono">${esc((inmap.configs || []).join(", "))}</dd>
        </dl>
        <div class="row"><button class="btn" data-argv="${esc(JSON.stringify(["inmap", "--check-newer", "--region", data.region.synthetic ? data.region.path : data.region.name]))}">Check for a newer Global InMAP</button></div>
        <p class="muted small" style="margin-top:10px">Adopting a new release changes every result, so it is a maintainer decision (<code>docs/how-to/releasing.md</code>).</p>
      </div>
      <div class="card">
        <h2>Where outputs go</h2>
        <dl class="kv">
          <dt>This region's run folder</dt><dd class="mono small">${esc(data.run_dir)}</dd>
          <dt>All runs</dt><dd class="mono small">${esc(data.results_root)}/&lt;region&gt;/</dd>
          <dt>Downloads and caches</dt><dd class="mono small">${esc(data.cache_dir)}</dd>
          <dt>Command history</dt><dd class="mono small">${esc(data.history_file)}</dd>
        </dl>
        <label class="field" style="margin-top:18px"><span>Run folder for ${esc(data.region.label)} (blank for the default, <code>${esc(data.default_run_dir)}</code>)</span>
          <input type="text" id="run-dir" value="${esc(data.run_dir === data.default_run_dir ? "" : data.run_dir)}" placeholder="${esc(data.default_run_dir)}"></label>
        <div class="row"><button class="btn" id="run-dir-save">Save</button><span id="run-dir-saved" class="muted small"></span></div>
      </div>
      </div>
      <div class="card">
        <h2>About</h2>
        <p>APHIAM ${esc(data.version)}. The app is a front end to the <code>aphiam</code> command and keeps everything on this machine.</p>
      </div>`;
  };
  function wireSettings() {
    $$("button[data-save-key]").forEach((button) => button.addEventListener("click", async () => {
      const name = button.getAttribute("data-save-key");
      const input = $(`input[data-key="${name}"]`);
      const value = input.value;
      if (!value.trim()) { hint(input, "Paste the key first"); return; }
      input.value = "";
      try {
        const data = await api("/api/keys", { method: "POST", body: { name: name, value: value } });
        follow(data.job);
      } catch (error) { logLine("not started: " + error.message, "bad"); }
    }));
    const save = $("#run-dir-save");
    if (save) save.addEventListener("click", async () => {
      await api("/api/settings", { method: "POST", body: { run_dir: $("#run-dir").value.trim() } });
      $("#run-dir-saved").textContent = "saved";
      state.cache = {};
    });
  }

  // A short message on an empty field, in the browser's own style.
  function hint(input, message) {
    input.setCustomValidity(message);
    input.reportValidity();
    input.addEventListener("input", () => input.setCustomValidity(""), { once: true });
  }

  // ---- Build a region
  screens.build = async function () {
    const data = await api("/api/build");
    return `
      ${head("build", "For data builders. A region runs once its data packages write the layouts in <code>docs/schemas/</code>. Check a package's output folder before its commit is pinned in a region config.")}
      <div class="card">
        <h2>Check a package's output</h2>
        <label class="field"><span>Folder holding the package's <code>manifest.json</code></span><input type="text" id="package-dir" placeholder="/path/to/output"></label>
        <div class="row"><button class="btn primary" id="package-check">Run aphiam check-package</button><span class="cmd" id="package-cmd">aphiam check-package &lt;folder&gt;</span></div>
      </div>
      <div class="card"><h2>How regions fit together</h2>${markdown(data.regions_doc)}</div>
      <div class="card"><h2>Example region config</h2><pre class="md"><code>${esc(data.example_config)}</code></pre></div>
      ${data.schemas.map((s) => `<div class="card"><h2><span class="mono">${esc(s.schema)}</span> <span class="muted small mono" style="font-weight:400">${esc(s.file)}</span></h2>${markdown(s.text)}</div>`).join("")}`;
  };
  function wireBuild() {
    const input = $("#package-dir");
    const update = () => { $("#package-cmd").textContent = "aphiam check-package " + (input.value.trim() || "<folder>"); };
    input.addEventListener("input", update);
    $("#package-check").addEventListener("click", () => {
      const dir = input.value.trim();
      if (!dir) { hint(input, "Enter the folder the package wrote first"); return; }
      runArgv(["check-package", dir]);
    });
  }

  // ------------------------------------------------------------------ rendering
  const wires = { setup: wireSetup, scenarios: wireScenarios, run: wireRun, results: wireResults, settings: wireSettings, build: wireBuild };
  async function render() {
    const name = screens[state.screen] ? state.screen : "setup";
    $$("#nav a").forEach((a) => {
      const active = a.getAttribute("data-screen") === name;
      a.classList.toggle("active", active);
      if (active) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    document.title = titles[name] + " · APHIAM";
    const box = $("#screen");
    box.innerHTML = `${head(name, "loading…")}`;
    try {
      box.innerHTML = await screens[name]();
    } catch (error) {
      box.innerHTML = `${head(name, "")}<div class="card"><div class="callout warn"><strong>This screen could not load.</strong> ${esc(error.message)}</div><p class="muted small">Check the region config and the command log.</p></div>`;
      return;
    }
    if (wires[name]) wires[name]();
    $$("#screen [data-argv]").forEach((button) => button.addEventListener("click", () => runArgv(JSON.parse(button.getAttribute("data-argv")))));
    $$("#screen [data-copy]").forEach((button) => button.addEventListener("click", async () => {
      const text = button.getAttribute("data-copy");
      try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; setTimeout(() => (button.textContent = "Copy"), 1200); }
      catch (e) { $("#command-input").value = text.replace(/^aphiam /, ""); $("#command-input").focus(); }
    }));
  }
  function route() {
    const hash = (location.hash || "#setup").slice(1);
    state.screen = screens[hash] ? hash : "setup";
    render();
  }
  window.addEventListener("hashchange", route);

  // ------------------------------------------------------------------ notice, start
  function showNotice() {
    const modal = $("#notice");
    $("#notice-list").innerHTML = window.APHIAM.notice.map((t) => `<li>${esc(t)}</li>`).join("");
    modal.classList.remove("hidden");
    $("#notice-accept").focus();
    $("#notice-accept").addEventListener("click", async () => {
      await api("/api/notice", { method: "POST", body: {} });
      modal.classList.add("hidden");
    }, { once: true });
  }

  (async function start() {
    if (!window.APHIAM.noticeAccepted) showNotice();
    try { await pickUpRunning(); } catch (e) { logLine("cannot reach the server: " + e.message, "bad"); }
    route();
  })();
})();
