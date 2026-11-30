from __future__ import annotations

import argparse
import configparser
import io
import json
import tempfile
import urllib.request
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from email.message import Message
from email.parser import Parser
from enum import StrEnum
from pathlib import Path

# noinspection PyPackageRequirements
import griffe

# noinspection PyPackageRequirements
from packaging.specifiers import SpecifierSet

# noinspection PyPackageRequirements
from packaging.version import Version

PYPI_TIMEOUT_SECONDS = 30
DIST_INFO_SUFFIX = ".dist-info/"
ApiObject = griffe.Object | griffe.Alias
PUBLIC_DUNDER_MEMBERS = {"__init__", "__call__"}
PYTHON_3_MINOR_PROBES = [Version(f"3.{minor}") for minor in range(100)]


class Level(StrEnum):
    PATCH = "patch"
    MINOR = "minor"
    MAJOR = "major"


@dataclass(frozen=True)
class PypiState:
    every_version: list[Version]
    latest: Version
    latest_has_wheel: bool
    latest_has_sdist: bool
    latest_wheel_url: str


@dataclass(frozen=True)
class Decision:
    action: str
    version: str
    reason: str


@dataclass(frozen=True)
class ApiChange:
    breaking: list[str]
    additions: list[str]


def read_pypi_state(package: str) -> PypiState:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{package}/json", timeout=PYPI_TIMEOUT_SECONDS) as response:
        index = json.load(response)
    latest = index["info"]["version"]
    latest_files = index["releases"][latest]
    wheel_urls = [file["url"] for file in latest_files if file["packagetype"] == "bdist_wheel"]
    return PypiState(
        every_version=[Version(version) for version in index["releases"]],
        latest=Version(latest),
        latest_has_wheel=bool(wheel_urls),
        latest_has_sdist=any(file["packagetype"] == "sdist" for file in latest_files),
        latest_wheel_url=wheel_urls[0] if wheel_urls else "",
    )


def download_wheel(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=PYPI_TIMEOUT_SECONDS) as response:
        return response.read()


def wheel_signature(wheel: bytes) -> dict[str, object]:
    signature: dict[str, object] = {}
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        for name in archive.namelist():
            if name.endswith("/"):
                continue
            content = archive.read(name)
            if DIST_INFO_SUFFIX not in name:
                signature[name] = content
                continue
            metadata_name = name.split(DIST_INFO_SUFFIX, 1)[1]
            if metadata_name == "RECORD":
                continue
            signature[f"dist-info/{metadata_name}"] = _metadata_signature(metadata_name, content.decode())
    return signature


def _metadata_signature(metadata_name: str, text: str) -> object:
    if metadata_name == "METADATA":
        return _installed_requirements(text)
    if metadata_name == "WHEEL":
        return _wheel_compatibility(text)
    if metadata_name == "entry_points.txt":
        return _entry_points(text)
    return text


def _installed_requirements(text: str) -> tuple[object, ...]:
    metadata = Parser().parsestr(text)
    return (
        sorted(metadata.get_all("Requires-Dist") or []),
        metadata.get("Requires-Python"),
        sorted(metadata.get_all("Provides-Extra") or []),
    )


def _wheel_compatibility(text: str) -> tuple[object, ...]:
    wheel = Parser().parsestr(text)
    return sorted(wheel.get_all("Tag") or []), wheel.get("Root-Is-Purelib")


def _entry_points(text: str) -> dict[str, dict[str, str]]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    return {section: dict(parser[section]) for section in parser.sections()}


def release_level(published_wheel: bytes, local_wheel: bytes) -> tuple[Level, str]:
    api_change = compare_public_api(published_wheel, local_wheel)
    if api_change.breaking or _raises_python_floor(published_wheel, local_wheel):
        return Level.MAJOR, f"breaking change: {', '.join(api_change.breaking[:5]) or 'Requires-Python floor raised'}"
    if api_change.additions:
        return Level.MINOR, f"public API added: {', '.join(api_change.additions[:5])}"
    return Level.PATCH, "installed contents changed without a public API change"


def compare_public_api(published_wheel: bytes, local_wheel: bytes) -> ApiChange:
    with tempfile.TemporaryDirectory() as published_dir, tempfile.TemporaryDirectory() as local_dir:
        packages = _extract(published_wheel, Path(published_dir)) | _extract(local_wheel, Path(local_dir))
        breaking: list[str] = []
        additions: list[str] = []
        for package in sorted(packages):
            published = _load_package(package, Path(published_dir))
            local = _load_package(package, Path(local_dir))
            if published is None or local is None:
                (additions if published is None else breaking).append(package)
                continue
            breaking += [change.obj.path for change in griffe.find_breaking_changes(published, local)]
            additions += _added_public_api(published, local)
        return ApiChange(breaking=breaking, additions=additions)


def _extract(wheel: bytes, destination: Path) -> set[str]:
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        archive.extractall(destination)
        return {name.split("/", 1)[0] for name in archive.namelist() if name.endswith("/__init__.py") and name.count("/") == 1}


def _load_package(package: str, search_path: Path) -> ApiObject | None:
    if not (search_path / package / "__init__.py").exists():
        return None
    return griffe.load(package, search_paths=[search_path], try_relative_path=False)


def _added_public_api(published: ApiObject, local: ApiObject) -> list[str]:
    published_api = dict(_public_objects(published))
    added: list[str] = []
    for path, obj in _public_objects(local):
        if path not in published_api:
            added.append(path)
            continue
        if _has_new_parameters(published_api[path], obj):
            added.append(f"{path} parameters")
    return added


def _public_objects(obj: ApiObject) -> Iterator[tuple[str, ApiObject]]:
    for member in obj.members.values():
        if not (member.is_public or member.name in PUBLIC_DUNDER_MEMBERS):
            continue
        yield member.path, member
        if not member.is_alias and (member.is_module or member.is_class):
            yield from _public_objects(member)


def _has_new_parameters(published: ApiObject, local: ApiObject) -> bool:
    if not (isinstance(published, griffe.Function) and isinstance(local, griffe.Function)):
        return False
    published_names = {parameter.name for parameter in published.parameters}
    return any(parameter.name not in published_names for parameter in local.parameters)


def _raises_python_floor(published_wheel: bytes, local_wheel: bytes) -> bool:
    published = SpecifierSet(_requires_python(published_wheel))
    local = SpecifierSet(_requires_python(local_wheel))
    return any(probe in published and probe not in local for probe in PYTHON_3_MINOR_PROBES)


def _requires_python(wheel: bytes) -> str:
    return _wheel_metadata(wheel).get("Requires-Python") or ""


def _declared_version(wheel: bytes) -> Version:
    return Version(_wheel_metadata(wheel)["Version"])


def _wheel_metadata(wheel: bytes) -> Message:
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        metadata_name = next(name for name in archive.namelist() if name.endswith(f"{DIST_INFO_SUFFIX}METADATA"))
        return Parser().parsestr(archive.read(metadata_name).decode())


def next_version(every_version: list[Version], level: Level) -> Version:
    highest = max(every_version)
    if level is Level.MAJOR and highest.major == 0:
        level = Level.MINOR
    if level is Level.MAJOR:
        return Version(f"{highest.major + 1}.0.0")
    if level is Level.MINOR:
        return Version(f"{highest.major}.{highest.minor + 1}.0")
    return Version(f"{highest.major}.{highest.minor}.{highest.micro + 1}")


def decide(
    state: PypiState,
    local_wheel: bytes,
    published_wheel: bytes | None,
    requested_version: str | None,
) -> Decision:
    if requested_version:
        return _decide_requested(state, Version(requested_version))
    if published_wheel is None or not state.latest_has_sdist:
        raise SystemExit(f"PyPI's {state.latest} is missing its wheel or sdist; upload the missing file by hand first.")
    if wheel_signature(local_wheel) == wheel_signature(published_wheel):
        return Decision("none", str(state.latest), f"installed contents match {state.latest}")
    level, reason = release_level(published_wheel, local_wheel)
    computed = next_version(state.every_version, level)
    declared = _declared_version(local_wheel)
    if declared > max(state.every_version) and declared > computed:
        return Decision("publish", str(declared), f"declared in pyproject.toml; {reason}")
    return Decision("publish", str(computed), reason)


def _decide_requested(state: PypiState, requested: Version) -> Decision:
    highest = max(state.every_version)
    if requested <= highest:
        raise SystemExit(f"Requested version {requested} is not above {highest}, the highest version PyPI has had.")
    return Decision("publish", str(requested), "requested by hand")


def main() -> None:
    arguments = _parse_arguments()
    state = read_pypi_state(arguments.package)
    needs_comparison = state.latest_has_wheel and not arguments.requested_version
    published_wheel = download_wheel(state.latest_wheel_url) if needs_comparison else None
    decision = decide(state, arguments.wheel.read_bytes(), published_wheel, arguments.requested_version)
    print(f"action={decision.action}")
    print(f"version={decision.version}")
    print(f"reason={decision.reason}")


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Decide whether a built wheel needs a PyPI release.")
    parser.add_argument("--package", required=True)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--requested-version")
    return parser.parse_args()


if __name__ == "__main__":
    main()
