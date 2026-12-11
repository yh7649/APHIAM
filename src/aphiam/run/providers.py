"""Install, run and record a region's data packages, as its region config names them.

A region config (``configs/regions/<region>.yaml``) lists the region's data packages by role
(``emissions``, ``health``, ``air_quality``). The code calls them providers. Each is a
Python package pinned to a commit, with a command that writes a ``manifest.json`` of a
known schema into an output folder (``docs/regions.md``, ``docs/schemas/``)::

    providers:
      emissions:
        package: nzk-emissions
        extras: [spatial]
        source: git+https://github.com/yh7649/nzk-emissions.git@<commit>
        commit: <commit>
        command: [nzk-emissions, build, --activity, "{activity_dir}",
                  --output-dir, "{output_dir}"]
        home_env: NZK_EMISSIONS_HOME
        schema: aphiam/emissions-bundle/2
        plugins:                           # optional: packages installed beside it when
          - package: some-plugin           # this account can read them, skipped otherwise
            source: git+https://github.com/<owner>/some-plugin.git@<commit>
            commit: <commit>
        credentials:                       # optional: keys the package reads from .env
          - env: SOME_API_KEY
            description: what it is for
            url: https://where.to/get/one
        gcam_mass_args: [--mass-source, gcam]  # optional (emissions): arguments that make
                                               # the package spatially allocate GCAM's own
                                               # emission masses instead of computing them

APHIAM installs the pinned source, runs the command with ``home_env`` set to the
provider's own workspace, checks the manifest's schema and that its ``producer`` commit is
the pinned one, and records the producer in the run's ``run_record.json``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from urllib.parse import unquote, urlparse

import yaml

from aphiam.config.paths import PROJECT_ROOT, PROVIDERS_CACHE_DIR, REGIONS_CONFIG_DIR
from aphiam.run import citations as cite
from aphiam.run import credentials as credentials_module
from aphiam.run.credentials import Credential

PROVIDER_FIELDS = ("package", "source", "commit", "command", "home_env", "schema")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
# A pin the region config has not filled in yet (a release that does not exist yet).
PLACEHOLDER_COMMIT = "0" * 40
RECORD_FILENAME = "run_record.json"


class ProviderError(RuntimeError):
    """Raised when a region config, an install or a provider's output is not as pinned."""


@dataclass(frozen=True)
class Plugin:
    """An optional package installed beside a provider when this account can read it."""

    package: str
    source: str
    commit: str


@dataclass(frozen=True)
class Provider:
    role: str
    package: str
    source: str
    commit: str
    command: tuple[str, ...]
    home_env: str
    schema: str
    extras: tuple[str, ...] = ()
    credentials: tuple[Credential, ...] = ()
    citations: tuple[cite.Citation, ...] = ()
    # Extra command arguments for a run that takes emission masses from GCAM itself, or
    # empty when the package cannot.
    gcam_mass_args: tuple[str, ...] = ()
    plugins: tuple[Plugin, ...] = ()

    @property
    def extras_suffix(self) -> str:
        return f"[{','.join(self.extras)}]" if self.extras else ""

    def requirement(self, source: str | None = None) -> list[str]:
        """pip arguments for the pinned source, or for a local checkout or another URL."""
        source = source or self.source
        if Path(source).expanduser().is_dir():
            return ["-e", f"{Path(source).expanduser().resolve()}{self.extras_suffix}"]
        return [f"{self.package}{self.extras_suffix} @ {source}"]


@dataclass(frozen=True)
class Region:
    name: str
    label: str
    path: Path
    providers: dict[str, Provider]
    settings: dict[str, Any] = field(default_factory=dict)

    def provider(self, role: str) -> Provider:
        if role not in self.providers:
            raise ProviderError(f"region {self.name!r} names no {role} provider ({self.path})")
        return self.providers[role]


def load_region(region: str | Path, config_dir: Path = REGIONS_CONFIG_DIR) -> Region:
    """Read and check a region config, by name (``korea``) or path."""
    path = Path(region)
    if not path.is_file():
        path = config_dir / f"{region}.yaml"
    if not path.is_file():
        known = sorted(p.stem for p in config_dir.glob("*.yaml"))
        raise ProviderError(f"no region config {path}; known regions: {known}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    providers = {}
    errors = []
    for role, entry in (raw.get("providers") or {}).items():
        missing = [key for key in PROVIDER_FIELDS if not entry.get(key)]
        if missing:
            errors.append(f"{role}: missing {missing}")
            continue
        commit = str(entry["commit"])
        errors += _pin_errors(role, str(entry["source"]), commit)
        plugins = []
        for item in entry.get("plugins") or ():
            if not isinstance(item, dict) or not all(
                item.get(key) for key in ("package", "source", "commit")
            ):
                errors.append(f"{role}: each plugin needs package, source and commit")
                continue
            plugin = Plugin(str(item["package"]), str(item["source"]), str(item["commit"]))
            errors += _pin_errors(f"{role} plugin {plugin.package}", plugin.source, plugin.commit)
            plugins.append(plugin)
        command = tuple(str(part) for part in entry["command"])
        if not any("{output_dir}" in part for part in command):
            errors.append(f"{role}: command must take {{output_dir}}")
        try:
            credentials = credentials_module.parse(entry.get("credentials"))
        except ValueError as error:
            errors.append(f"{role}: {error}")
            credentials = ()
        try:
            citations = tuple(cite.check(c) for c in entry.get("citations") or ())
        except cite.CitationError as error:
            errors.append(f"{role}: {error}")
            citations = ()
        gcam_mass_args = entry.get("gcam_mass_args") or ()
        if not isinstance(gcam_mass_args, (list, tuple)) or not all(
            isinstance(part, str) for part in gcam_mass_args
        ):
            errors.append(f"{role}: gcam_mass_args must be a list of strings")
            gcam_mass_args = ()
        providers[role] = Provider(
            role=role,
            package=str(entry["package"]),
            source=str(entry["source"]),
            commit=commit,
            command=command,
            home_env=str(entry["home_env"]),
            schema=str(entry["schema"]),
            extras=tuple(entry.get("extras") or ()),
            credentials=credentials,
            citations=citations,
            gcam_mass_args=tuple(gcam_mass_args),
            plugins=tuple(plugins),
        )
    if not raw.get("region"):
        errors.append("missing region")
    if errors:
        raise ProviderError(f"{path} is inconsistent:\n  " + "\n  ".join(errors))
    settings = {k: v for k, v in raw.items() if k not in {"region", "name", "providers"}}
    return Region(
        str(raw["region"]), str(raw.get("name", raw["region"])), path, providers, settings
    )


def _pin_errors(label: str, source: str, commit: str) -> list[str]:
    errors = []
    if not COMMIT.match(commit):
        errors.append(f"{label}: commit must be a full 40-character SHA, not {commit!r}")
    if source.startswith("git+") and not source.endswith(commit):
        errors.append(f"{label}: source must end with @<commit> so the install is pinned")
    return errors


def config_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- install


def _pip_install(
    requirement: list[str],
    *,
    pinned: str | None,
    installed: str | None,
    python: str,
    env: dict[str, str] | None = None,
) -> None:
    """pip keeps an installed copy of the same version even when the pin has moved to another
    commit, so a copy at the wrong commit is reinstalled first, without its dependencies. The
    second call then brings any dependency that changed."""
    commands = [[python, "-m", "pip", "install", *requirement]]
    if pinned and installed and installed != pinned:
        reinstall = [python, "-m", "pip", "install", "--force-reinstall", "--no-deps"]
        commands.insert(0, [*reinstall, *requirement])
    for command in commands:
        print(" ".join(command), flush=True)
        subprocess.run(command, check=True, env=env)


def install(
    provider: Provider, *, source: str | None = None, python: str = sys.executable
) -> None:
    """pip-install the provider's pinned source (or ``source``), then its plug-ins."""
    if source is None and provider.commit == PLACEHOLDER_COMMIT:
        raise ProviderError(
            f"the region config's pin for {provider.package} is a placeholder (all zeros): "
            "fill in its release's commit, or install a local checkout with --source"
        )
    _pip_install(
        provider.requirement(source),
        pinned=None if source else provider.commit,
        installed=installed_producer(provider.package).get("commit"),
        python=python,
    )
    for plugin in provider.plugins:
        install_plugin(plugin, python=python)


def install_plugin(plugin: Plugin, *, python: str = sys.executable) -> bool:
    """pip-install an optional plug-in at its pin. When it cannot be, say so and go on."""
    if plugin.commit == PLACEHOLDER_COMMIT:
        print(f"skipped {plugin.package}: its pin is a placeholder (all zeros)", flush=True)
        return False
    try:
        _pip_install(
            [f"{plugin.package} @ {plugin.source}"],
            pinned=plugin.commit,
            installed=installed_producer(plugin.package).get("commit"),
            python=python,
            # No password prompt: without read access, git fails at once.
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.CalledProcessError:
        print(
            f"skipped {plugin.package}: it could not be installed (no read access to "
            f"{plugin.source}?); the package runs without it",
            flush=True,
        )
        return False
    return True


def _git(checkout: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def installed_producer(package: str) -> dict[str, Any]:
    """The installed version of ``package`` and the commit it came from, if known."""
    record: dict[str, Any] = {"package": package, "version": None, "commit": None}
    try:
        distribution = metadata.distribution(package)
    except metadata.PackageNotFoundError:
        return record
    record["version"] = distribution.version
    info = json.loads(distribution.read_text("direct_url.json") or "{}")
    record["source"] = info.get("url")
    if info.get("vcs_info", {}).get("commit_id"):
        record["commit"] = info["vcs_info"]["commit_id"]
    elif info.get("dir_info", {}).get("editable") and str(info.get("url", "")).startswith("file:"):
        record["commit"] = _git(Path(unquote(urlparse(info["url"]).path)), "rev-parse", "HEAD")
    return record


# aphiam-R2 (warn-on-uncommitted-changes)
def pin_status(provider: Provider, producer: dict[str, Any]) -> dict[str, Any]:
    """The producer's commit against the pin, and whether it was built with uncommitted
    changes (``producer.uncommitted_changes``, or None when the package does not say)."""
    return {
        "pinned_commit": provider.commit,
        "commit": producer.get("commit"),
        "matches_pin": producer.get("commit") == provider.commit,
        "uncommitted_changes": producer.get("uncommitted_changes"),
    }


# aphiam-R1 (record-package-command-and-plugin-pins)
def plugin_pins(provider: Provider) -> list[dict[str, Any]]:
    """Each plug-in's pin and the commit installed now (None when it is not installed)."""
    return [
        {
            "package": plugin.package,
            "pinned_commit": plugin.commit,
            "installed_commit": installed_producer(plugin.package).get("commit"),
        }
        for plugin in provider.plugins
    ]


# aphiam-R2 (warn-on-uncommitted-changes)
def require_pin(provider: Provider, producer: dict[str, Any], allow_unpinned: bool) -> None:
    status = pin_status(provider, producer)
    if status["uncommitted_changes"]:
        # Accepted, so development runs work, but said and recorded (run_record.json).
        print(
            f"warning: {provider.package} was built at {status['commit']} with uncommitted "
            "changes, so its output may differ from that commit's. The run record says so.",
            flush=True,
        )
    if status["matches_pin"] or allow_unpinned:
        if not status["matches_pin"]:
            print(
                f"warning: {provider.package} at {status['commit']} is not the pinned "
                f"{provider.commit}. The run record says so.",
                flush=True,
            )
        return
    raise ProviderError(
        f"{provider.package} is at {status['commit']}, but the region config pins "
        f"{provider.commit}. Run `aphiam install`, or pass --allow-unpinned to use the "
        "installed copy for a development run."
    )


# --------------------------------------------------------------------------- run


def resolve_command(provider: Provider, values: dict[str, str | list[str]]) -> list[str]:
    """The package's command with its placeholders filled in.

    A part that is only a placeholder for a list, such as ``"{years}"``, becomes one argument
    per item. Every other part is filled in with ``str.format``.
    """
    command: list[str] = []
    for part in provider.command:
        value = values.get(part[1:-1]) if part.startswith("{") and part.endswith("}") else None
        if isinstance(value, list):
            command.extend(value)
        else:
            command.append(part.format(**values))
    beside_python = Path(sys.executable).parent / command[0]
    if beside_python.exists():
        command[0] = str(beside_python)
    return command


def withheld_credentials(region: Region, provider: Provider) -> set[str]:
    """Keys the region's other packages declare, which this package must not see."""
    own = {credential.env for credential in provider.credentials}
    every = {c.env for other in region.providers.values() for c in other.credentials}
    return every - own


def run(
    provider: Provider,
    *,
    output_dir: Path,
    workspace: Path,
    values: dict[str, str | list[str]] | None = None,
    allow_unpinned: bool = False,
    withhold: set[str] | frozenset[str] = frozenset(),
    extra_args: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run the provider's command and return its checked manifest.

    ``extra_args`` go after the configured command (``gcam_mass_args`` for a run that takes
    emission masses from GCAM).

    A credential the package names but ``.env`` lacks is asked for first when a terminal is
    attached. Otherwise the run stops and says how to add it. Keys in ``withhold`` (other
    packages' credentials) are left out of the package's environment.
    """
    require_pin(provider, installed_producer(provider.package), allow_unpinned)
    try:
        credentials_module.require(provider)
    except credentials_module.CredentialError as error:
        raise ProviderError(str(error)) from error
    output_dir.mkdir(parents=True, exist_ok=True)
    workspace.mkdir(parents=True, exist_ok=True)
    command = resolve_command(provider, {**(values or {}), "output_dir": str(output_dir)})
    command += list(extra_args)
    print(f"{provider.home_env}={workspace} {' '.join(command)}", flush=True)
    env = {name: value for name, value in os.environ.items() if name not in withhold}
    try:
        subprocess.run(command, env={**env, provider.home_env: str(workspace)}, check=True)
    except subprocess.CalledProcessError as error:
        raise ProviderError(
            f"{provider.package} stopped (exit code {error.returncode}); its message is above"
        ) from None
    return read_manifest(provider, output_dir, allow_unpinned=allow_unpinned)


def read_manifest(
    provider: Provider, output_dir: Path, *, allow_unpinned: bool = False
) -> dict[str, Any]:
    path = output_dir / "manifest.json"
    if not path.is_file():
        raise ProviderError(f"{provider.package} wrote no manifest.json in {output_dir}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("schema") != provider.schema:
        raise ProviderError(
            f"{path} has schema {manifest.get('schema')!r}; the region config expects "
            f"{provider.schema!r}"
        )
    require_pin(provider, manifest.get("producer") or {}, allow_unpinned)
    return manifest


def default_workspace(region: Region, provider: Provider) -> Path:
    return PROVIDERS_CACHE_DIR / region.name / provider.role


def _portable(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path.resolve())


# aphiam-R1 (record-package-command-and-plugin-pins)
def record(
    run_dir: Path,
    region: Region,
    provider: Provider,
    manifest: dict[str, Any],
    *,
    command: list[str] | None = None,
) -> Path:
    """Add the provider's producer, pin status, command and plug-ins to run_record.json.

    ``command`` is the package's command as the region config gives it, placeholders
    unfilled, with any extra arguments: it says which options built the output (for
    example which factors), without paths of this machine. It defaults to the config's.
    """
    path = run_dir / RECORD_FILENAME
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    producer = manifest.get("producer") or {}
    existing.update(
        {
            "region": region.name,
            "region_config": _portable(region.path),
            "region_config_sha256": config_digest(region.path),
        }
    )
    existing.setdefault("providers", {})[provider.role] = {
        "package": provider.package,
        "source": provider.source,
        "schema": provider.schema,
        "producer": producer,
        **pin_status(provider, producer),
        "command": list(command if command is not None else provider.command),
        "plugins": plugin_pins(provider),
        "citations": list(manifest.get("citations") or provider.citations or ()),
        "sources": manifest.get("sources"),
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- CLI


def parse_sources(pairs: list[str]) -> dict[str, str]:
    """``ROLE=PATH_OR_URL`` pairs from the command line."""
    out = {}
    for pair in pairs:
        role, _, source = pair.partition("=")
        if not source:
            raise ProviderError(f"--source takes ROLE=PATH_OR_URL, not {pair!r}")
        out[role] = source
    return out


def status(region: Region, roles: list[str] | None = None) -> list[dict[str, Any]]:
    """What ``aphiam check`` reports for each role: the installed copy against its pin."""
    rows = []
    for role in roles or sorted(region.providers):
        provider = region.provider(role)
        producer = installed_producer(provider.package)
        rows.append(
            {
                "role": role,
                "package": provider.package,
                "version": producer.get("version"),
                "installed": producer.get("version") is not None,
                "missing_credentials": [c.env for c in credentials_module.missing(provider)],
                **pin_status(provider, producer),
            }
        )
    return rows


def print_status(region: Region, roles: list[str]) -> None:
    for row in status(region, roles):
        if not row["installed"]:
            state = "NOT INSTALLED"
        elif row["matches_pin"]:
            state = "ok"
        else:
            state = "NOT PINNED"
        if row["missing_credentials"]:
            state += "; missing " + ", ".join(row["missing_credentials"])
        print(f"{row['role']:12} {row['package']:16} {row['commit']}  {state}")
