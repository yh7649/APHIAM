"""Install a pinned InMAP and its model data, as a ``configs/inmap/<name>.yaml`` names them."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import md5, sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

import shapefile
import yaml

from aphiam.config.paths import INMAP_CACHE_DIR, INMAP_CONFIG_DIR

WGS84_PRJ = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]'
)


def file_checksum(path: Path, algorithm: str = "sha256") -> str:
    digest = sha256() if algorithm == "sha256" else md5()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    existing = partial.stat().st_size if partial.exists() else 0
    request = Request(url, headers={"User-Agent": "APHIAM/0.3 Global-InMAP installer"})
    if existing:
        request.add_header("Range", f"bytes={existing}-")
    mode = "ab" if existing else "wb"
    with urlopen(request, timeout=120) as response, partial.open(mode) as output:
        shutil.copyfileobj(response, output, length=1024 * 1024)
    partial.replace(destination)


def _platform_asset(version: str) -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    system_name = {"darwin": "darwin", "linux": "linux", "windows": "windows"}.get(system)
    if system_name is None:
        raise RuntimeError(f"Unsupported InMAP platform: {platform.system()} {platform.machine()}")
    arch = "arm64" if machine in {"arm64", "aarch64"} else "amd64"
    if system_name != "darwin" and arch == "arm64":
        raise RuntimeError("The pinned release has no official Linux/Windows ARM64 binary.")
    suffix = ".exe" if system_name == "windows" else ""
    return f"inmap-{version}-{system_name}-{arch}{suffix}"


def detect_executable(cache_path: Path, version: str) -> Path | None:
    """Find an explicit, cached, or PATH InMAP executable."""
    explicit = os.environ.get("INMAP_EXECUTABLE")
    candidates = [
        Path(explicit) if explicit else None,
        cache_path / "bin" / _platform_asset(version),
        Path(found) if (found := shutil.which("inmap")) else None,
    ]
    for candidate in candidates:
        if candidate and candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    return None


def executable_version(executable: Path) -> str:
    result = subprocess.run(
        [str(executable), "version"], capture_output=True, text=True, check=False
    )
    return (result.stdout or result.stderr).strip()


def install_executable(cache_path: Path, version: str, *, force: bool = False) -> Path:
    asset = _platform_asset(version)
    destination = cache_path / "bin" / asset
    if force or not destination.exists():
        url = f"https://github.com/spatialmodel/inmap/releases/download/{version}/{asset}"
        _download(url, destination)
        destination.chmod(destination.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)
    return destination.resolve()


def _safe_extract(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    destination_root = destination.resolve()
    with ZipFile(archive) as zip_file:
        for member in zip_file.infolist():
            target = (destination / member.filename).resolve()
            if destination_root not in target.parents and target != destination_root:
                raise ValueError(f"Unsafe archive path: {member.filename}")
        zip_file.extractall(destination)


def resolve_model_files(data_root: Path) -> dict[str, Path]:
    regular = sorted(
        path for path in data_root.rglob("InMAPData_v1*.ncf") if "__MACOSX" not in path.parts
    )
    variable = sorted(data_root.rglob("global_inmap_004x003_v1*.gob"))
    population = sorted(
        path for path in data_root.rglob("Pop.ncf") if "__MACOSX" not in path.parts
    )
    if len(regular) != 1 or len(variable) != 1 or len(population) != 1:
        raise FileNotFoundError(
            "Expected one GlobalInMAPData, one global variable-grid file, and one "
            f"population NetCDF under {data_root}; found regular={regular}, "
            f"variable={variable}, population={population}."
        )
    return {
        "inmap_data": regular[0].resolve(),
        "variable_grid_data": variable[0].resolve(),
        "population_file": population[0].resolve(),
    }


def ensure_unused_mortality_file(cache_path: Path) -> Path:
    """Create the polygon InMAP requires when no mortality output is requested.

    The Global InMAP v1.1.0 evaluation archive explicitly excludes mortality data.
    APHIAM calculates health impacts from the region's health baseline, so the configuration
    supplies an empty mortality-column map and this zero-valued global polygon is only
    a loader compatibility input. Its values cannot enter any requested model output.
    """
    shape_path = cache_path / "support" / "unused_mortality_loader_input.shp"
    required = [shape_path, shape_path.with_suffix(".shx"), shape_path.with_suffix(".dbf")]
    if all(path.exists() for path in required):
        return shape_path.resolve()
    shape_path.parent.mkdir(parents=True, exist_ok=True)
    writer = shapefile.Writer(str(shape_path), shapeType=shapefile.POLYGON)
    writer.field("unused", "F", size=10, decimal=1)
    writer.poly(
        [
            [
                [-180.0, -89.999],
                [-180.0, 89.999],
                [180.0, 89.999],
                [180.0, -89.999],
                [-180.0, -89.999],
            ]
        ]
    )
    writer.record(0.0)
    writer.close()
    shape_path.with_suffix(".prj").write_text(WGS84_PRJ, encoding="ascii")
    return shape_path.resolve()


def install_model_data(
    cache_path: Path,
    *,
    filename: str,
    expected_md5: str,
    version: str,
    force: bool = False,
    skip_download: bool = False,
) -> dict[str, Path]:
    archive = cache_path / "downloads" / filename
    data_root = cache_path / "data" / version
    if not archive.exists():
        if skip_download:
            raise FileNotFoundError(
                f"Global InMAP archive is absent at {archive}; rerun without --skip-inmap-download."
            )
        url = f"https://zenodo.org/api/records/6189451/files/{filename}/content"
        _download(url, archive)
    actual_md5 = file_checksum(archive, "md5")
    if actual_md5 != expected_md5:
        raise ValueError(
            f"Global InMAP data checksum mismatch: expected {expected_md5}, got {actual_md5}."
        )
    if force or not data_root.exists():
        _safe_extract(archive, data_root)
    nested_archives = sorted(data_root.rglob("global_inmap_004x003_v1.1.0.zip"))
    if nested_archives and not list(data_root.rglob("global_inmap_004x003_v1*.gob")):
        _safe_extract(nested_archives[0], nested_archives[0].parent)
    return resolve_model_files(data_root)


def load_settings(name: str = "global_inmap") -> dict[str, Any]:
    """The pinned InMAP release and model data in ``configs/inmap/<name>.yaml``."""
    path = INMAP_CONFIG_DIR / f"{name}.yaml"
    if not path.is_file():
        known = sorted(p.stem for p in INMAP_CONFIG_DIR.glob("*.yaml"))
        raise FileNotFoundError(f"no InMAP config {path}; known: {known}")
    settings = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if settings.get("build_from"):
        from aphiam.run.development import not_available

        not_available("inmap_fork")
    return settings | {"name": name}


def install_notice(settings: dict[str, Any]) -> str:
    """What installing takes, said before anything is downloaded."""
    disk = settings.get("disk_gb", {})
    return (
        f"Installing {settings.get('label', settings['name'])}: InMAP {settings['version']} "
        f"and model data {settings['model_data_version']}. This downloads about "
        f"{disk.get('download', '?')} GB once and takes about {disk.get('total', '?')} GB "
        f"of disk under {INMAP_CACHE_DIR}; expect {settings.get('download_minutes', '?')} "
        "minutes on a fast connection."
    )


def install_global_inmap(
    settings: dict[str, Any],
    *,
    cache_path: Path = INMAP_CACHE_DIR,
    force: bool = False,
    skip_download: bool = False,
) -> dict[str, Any]:
    """Install and record the pinned executable and Global InMAP model data."""
    inmap = settings
    cache_path = Path(cache_path)
    executable = detect_executable(cache_path, inmap["version"])
    if executable is None:
        if skip_download:
            raise FileNotFoundError("No InMAP executable found and download was disabled.")
        executable = install_executable(cache_path, inmap["version"], force=force)
    model = install_model_data(
        cache_path,
        filename=inmap["model_data_filename"],
        expected_md5=inmap["model_data_md5"],
        version=inmap["model_data_version"],
        force=force,
        skip_download=skip_download,
    )
    mortality_file = ensure_unused_mortality_file(cache_path)
    version_output = executable_version(executable)
    expected_version_output = inmap["expected_executable_version_output"]
    if version_output != expected_version_output:
        raise ValueError(
            f"Unexpected InMAP executable version output: expected "
            f"{expected_version_output!r}, got {version_output!r}."
        )
    manifest = {
        "settings": inmap.get("name"),
        "executable": str(executable),
        "executable_asset": executable.name,
        "requested_version": inmap["version"],
        "executable_version_output": version_output,
        "expected_executable_version_output": expected_version_output,
        "source_commit": inmap["source_commit"],
        "version_output_note": (
            "The official v1.9.6 source tag retains the internal Version constant 1.9.0; "
            "release tag, asset name, source commit, and executable SHA-256 identify the binary."
        ),
        "executable_sha256": file_checksum(executable),
        "source_release": inmap["release_url"],
        "model_data_version": inmap["model_data_version"],
        "model_data_record": inmap["model_data_record"],
        "model_data_archive_md5": inmap["model_data_md5"],
        "mortality_rate_file": str(mortality_file),
        "mortality_rate_file_role": (
            "zero-valued loader compatibility polygon; mortality outputs disabled and "
            "health impacts calculated by APHIAM from the region's health baseline"
        ),
        **{key: str(value) for key, value in model.items()},
    }
    manifest_path = cache_path / "installation_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


# --------------------------------------------------------------------------- versions

RELEASES_API = "https://api.github.com/repos/spatialmodel/inmap/releases/latest"
LATEST_RELEASE_FILENAME = "latest_release.json"


def _version_tuple(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", tag))


def installed_manifest(cache_path: Path = INMAP_CACHE_DIR) -> dict[str, Any] | None:
    """The installation manifest of the InMAP in use, or None when none is installed."""
    path = cache_path / "installation_manifest.json"
    if not path.is_file():
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    manifest["manifest_path"] = str(path)
    manifest["files_present"] = all(
        Path(manifest.get(field, "")).is_file()
        for field in ("executable", "inmap_data", "variable_grid_data", "population_file")
    )
    return manifest


def check_newer(
    settings: dict[str, Any],
    *,
    cache_path: Path = INMAP_CACHE_DIR,
    timeout: float = 8.0,
    fetch=None,
) -> dict[str, Any]:
    """Ask GitHub for the latest Global InMAP release and compare it with the pin.

    Works offline: when the request fails, the answer says so and repeats the last answer
    kept in ``.cache/inmap/latest_release.json``, if any. Only runs when asked (``aphiam
    inmap --check-newer`` or the app's button). APHIAM never contacts GitHub on its own.
    """
    pinned = str(settings["version"])
    record_path = cache_path / LATEST_RELEASE_FILENAME
    previous = None
    if record_path.is_file():
        try:
            previous = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = None
    latest, error = None, None
    try:
        if fetch is not None:
            latest = fetch()
        else:
            request = Request(
                RELEASES_API,
                headers={"User-Agent": "APHIAM", "Accept": "application/vnd.github+json"},
            )
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            latest = {
                "tag": payload.get("tag_name"),
                "url": payload.get("html_url"),
                "published": payload.get("published_at"),
            }
    except (URLError, OSError, ValueError, KeyError) as problem:
        error = str(problem) or type(problem).__name__
    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if latest and latest.get("tag"):
        record = {"checked_at_utc": checked, "latest": latest}
        record_path.parent.mkdir(parents=True, exist_ok=True)
        record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    else:
        record = previous
    result: dict[str, Any] = {
        "pinned": pinned,
        "checked_at_utc": record.get("checked_at_utc") if record else None,
        "latest": record.get("latest") if record else None,
        "online": error is None,
        "error": error,
    }
    tag = (result["latest"] or {}).get("tag")
    result["newer"] = bool(tag) and _version_tuple(tag) > _version_tuple(pinned)
    if tag and result["newer"]:
        text = (
            f"A newer Global InMAP exists: {tag} ({(result['latest'] or {}).get('url')}). "
            f"This APHIAM pins {pinned}; adopting a new release is a maintainer decision "
            "(docs/how-to/releasing.md) because it changes every result."
        )
    elif tag:
        text = f"Global InMAP {pinned} is the latest release."
    else:
        text = f"Could not reach GitHub to check for a newer Global InMAP than {pinned}."
    if error and tag:
        text += f" (offline; last checked {result['checked_at_utc']})"
    result["text"] = text
    return result
