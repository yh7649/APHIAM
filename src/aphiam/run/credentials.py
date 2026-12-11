"""The credentials a region's data packages need, kept in ``.env`` and never shown back.

A region config lists each package's credentials under ``credentials:`` (``docs/regions.md``).
APHIAM reads ``.env`` at start, tells users which keys are missing (``aphiam check``,
``aphiam keys``), stores a key a user types (``aphiam keys set NAME``, value from stdin, never
from the command line), and asks for a missing key the moment a package needs one when a
terminal is attached. Values are never printed, logged or recorded.
"""

from __future__ import annotations

from dataclasses import dataclass
import getpass
import os
from pathlib import Path
import re
import sys
from typing import TYPE_CHECKING, Any

from aphiam.config.paths import ENV_FILE

if TYPE_CHECKING:
    from aphiam.run.providers import Provider, Region

NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def env_file() -> Path:
    """``.env`` at the project root, or ``APHIAM_ENV_FILE`` (tests point it elsewhere)."""
    return Path(os.environ.get("APHIAM_ENV_FILE") or ENV_FILE)


class CredentialError(RuntimeError):
    """A credential is missing and cannot be asked for."""


@dataclass(frozen=True)
class Credential:
    env: str
    description: str = ""
    url: str = ""

    def is_set(self) -> bool:
        return bool(current(self.env).strip())


def file_values() -> dict[str, str]:
    """What ``.env`` says now. A long-running process (the app) reads it again each time, so
    a key saved by another command counts at once."""
    from dotenv import dotenv_values

    path = env_file()
    if not path.is_file():
        return {}
    return {name: value for name, value in dotenv_values(path).items() if value is not None}


def current(name: str) -> str:
    """A setting's value: ``.env`` first, then the environment."""
    return file_values().get(name) or os.environ.get(name, "")


def parse(entries: list[Any] | None) -> tuple[Credential, ...]:
    """The ``credentials:`` list of a provider entry in a region config."""
    out = []
    for entry in entries or ():
        if isinstance(entry, str):
            entry = {"env": entry}
        env = str(entry.get("env", "")).strip()
        if not NAME.match(env):
            raise ValueError(f"credential names must look like KOSIS_API_KEY, not {env!r}")
        out.append(Credential(env, str(entry.get("description", "")), str(entry.get("url", ""))))
    return tuple(out)


def missing(provider: Provider) -> list[Credential]:
    return [credential for credential in provider.credentials if not credential.is_set()]


def status(region: Region) -> list[dict[str, Any]]:
    """Every credential the region's packages name, and whether it is set (never its value)."""
    rows = []
    for role, provider in sorted(region.providers.items()):
        for credential in provider.credentials:
            rows.append(
                {
                    "env": credential.env,
                    "description": credential.description,
                    "url": credential.url,
                    "role": role,
                    "package": provider.package,
                    "set": credential.is_set(),
                }
            )
    return rows


def store(name: str, value: str, env_file: Path | None = None) -> Path:
    """Write ``NAME=value`` into ``.env`` (replacing an existing line) and the environment."""
    env_file = env_file or globals()["env_file"]()
    if not NAME.match(name):
        raise CredentialError(f"credential names must look like KOSIS_API_KEY, not {name!r}")
    value = value.strip()
    if not value or any(character in value for character in "\r\n"):
        raise CredentialError(f"{name} needs a one-line value")
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    pattern = re.compile(rf"^\s*(export\s+)?{re.escape(name)}\s*=")
    replaced = False
    for index, line in enumerate(lines):
        if pattern.match(line):
            lines[index] = f"{name}={value}"
            replaced = True
    if not replaced:
        lines.append(f"{name}={value}")
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        env_file.chmod(0o600)
    except OSError:
        pass
    os.environ[name] = value
    return env_file


def read_value(name: str, *, stream=None) -> str:
    """A credential's value from the terminal (hidden) or from a piped stdin."""
    stream = sys.stdin if stream is None else stream
    if hasattr(stream, "isatty") and stream.isatty():
        return getpass.getpass(f"{name}: ")
    return stream.readline().rstrip("\r\n")


def require(provider: Provider, *, env_file: Path | None = None, stream=None) -> None:
    """Ask for each missing credential of ``provider``, or say how to add it."""
    env_file = env_file or globals()["env_file"]()
    absent = missing(provider)
    if not absent:
        return
    stream = sys.stdin if stream is None else stream
    interactive = hasattr(stream, "isatty") and stream.isatty()
    for credential in absent:
        if not interactive:
            hint = f" ({credential.description})" if credential.description else ""
            where = f"; get one at {credential.url}" if credential.url else ""
            raise CredentialError(
                f"{provider.package} needs {credential.env}{hint}{where}. "
                f"Add it with `aphiam keys set {credential.env}` or in .env, then run again."
            )
        print(f"{provider.package} needs {credential.env}: {credential.description}")
        if credential.url:
            print(f"  get one at {credential.url}")
        value = read_value(credential.env, stream=stream)
        if not value.strip():
            raise CredentialError(f"no value given for {credential.env}")
        store(credential.env, value, env_file)
        print(f"  {credential.env} saved to {env_file.name}")
