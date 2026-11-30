from __future__ import annotations

import io
import zipfile

import pytest

# noinspection PyPackageRequirements
from packaging.version import Version

from scripts import pypi_release_decision as release

PUBLISHED_SOURCE = "def fetch(ticket_id: int) -> int:\n    return ticket_id\n"

METADATA = """Metadata-Version: 2.4
Name: repairshopr-api
Version: {version}
Requires-Python: {requires_python}
Requires-Dist: requests>=2.34.2
Requires-Dist: {extra_requirement}
Provides-Extra: sync

{description}
"""

WHEEL = """Wheel-Version: 1.0
Generator: hatchling {generator}
Root-Is-Purelib: true
Tag: py3-none-any
"""


def build_wheel(
    version: str = "0.4.6",
    module_source: str = PUBLISHED_SOURCE,
    extra_requirement: str = "pytz>=2026.5",
    requires_python: str = ">=3.14",
    description: str = "Python client for RepairShopr.",
    generator: str = "1.32.4",
) -> bytes:
    dist_info = f"repairshopr_api-{version}.dist-info"
    metadata = METADATA.format(
        version=version, requires_python=requires_python, extra_requirement=extra_requirement, description=description
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repairshopr_api/__init__.py", module_source)
        archive.writestr(f"{dist_info}/METADATA", metadata)
        archive.writestr(f"{dist_info}/WHEEL", WHEEL.format(generator=generator))
        archive.writestr(f"{dist_info}/entry_points.txt", "[console_scripts]\nimport = repairshopr_api.run_django:main\n")
        archive.writestr(f"{dist_info}/RECORD", f"{dist_info}/RECORD,,\n{version}\n")
    return buffer.getvalue()


def pypi_state(*versions: str, latest: str = "0.4.6", has_sdist: bool = True) -> release.PypiState:
    return release.PypiState(
        every_version=[Version(version) for version in versions or (latest,)],
        latest=Version(latest),
        latest_has_wheel=True,
        latest_has_sdist=has_sdist,
        latest_wheel_url="https://files.example/wheel.whl",
    )


def decide_against_published(local: bytes, state: release.PypiState | None = None) -> release.Decision:
    return release.decide(state or pypi_state(), local, build_wheel(), None)


def test_version_description_and_build_tool_changes_do_not_release() -> None:
    local = build_wheel(version="0.4.5", description="Reworded README.", generator="1.40.0")

    assert decide_against_published(local).action == "none"


def test_fix_without_api_change_releases_a_patch() -> None:
    local = build_wheel(module_source="def fetch(ticket_id: int) -> int:\n    return ticket_id + 0\n")

    assert decide_against_published(local).version == "0.4.7"


def test_runtime_dependency_change_releases_a_patch() -> None:
    assert decide_against_published(build_wheel(extra_requirement="pytz>=2027.1")).version == "0.4.7"


@pytest.mark.parametrize(
    "module_source",
    [
        pytest.param("VALUE = 1\n", id="removed function"),
        pytest.param(PUBLISHED_SOURCE + "def fetch_comments() -> None:\n    pass\n", id="added function"),
        pytest.param("def fetch(ticket_id: int, *, cached: bool = True) -> int:\n    return ticket_id\n", id="added parameter"),
    ],
)
def test_public_api_change_releases_a_minor_on_zero_versions(module_source: str) -> None:
    assert decide_against_published(build_wheel(module_source=module_source)).version == "0.5.0"


@pytest.mark.parametrize("requires_python", [">=3.15", "==3.15.*"])
def test_raised_python_floor_releases_a_minor_on_zero_versions(requires_python: str) -> None:
    assert decide_against_published(build_wheel(requires_python=requires_python)).version == "0.5.0"


def test_re_export_under_all_releases_a_minor() -> None:
    local = build_wheel(module_source=PUBLISHED_SOURCE + "from json import loads\n__all__ = ['fetch', 'loads']\n")

    assert decide_against_published(local).version == "0.5.0"


def test_helper_left_out_of_all_releases_a_patch() -> None:
    local = build_wheel(module_source=PUBLISHED_SOURCE + "__all__ = ['fetch']\ndef helper() -> None:\n    pass\n")

    assert decide_against_published(local).version == "0.4.7"


def test_breaking_change_after_one_point_zero_releases_a_major() -> None:
    assert release.next_version([Version("1.2.3")], release.Level.MAJOR) == Version("2.0.0")


def test_next_version_skips_a_yanked_higher_version() -> None:
    state = pypi_state("0.4.5", "0.4.6", "0.4.7", latest="0.4.6")

    assert decide_against_published(build_wheel(extra_requirement="pytz>=2027.1"), state).version == "0.4.8"


def test_incomplete_latest_release_stops_instead_of_guessing() -> None:
    with pytest.raises(SystemExit):
        decide_against_published(build_wheel(), pypi_state(has_sdist=False))


def test_requested_version_must_be_above_every_published_version() -> None:
    with pytest.raises(SystemExit):
        release.decide(pypi_state("0.4.6", "0.5.0"), build_wheel(), build_wheel(), "0.5.0")


def test_declared_version_above_pypi_sets_a_deliberate_major() -> None:
    local = build_wheel(version="1.0.0", module_source="VALUE = 1\n")

    decision = decide_against_published(local)

    assert (decision.version, decision.reason.startswith("declared in pyproject.toml")) == ("1.0.0", True)


def test_declared_version_below_the_computed_level_is_ignored() -> None:
    local = build_wheel(version="0.4.7", module_source="VALUE = 1\n")

    assert decide_against_published(local).version == "0.5.0"


def test_declared_version_does_not_release_identical_contents() -> None:
    assert decide_against_published(build_wheel(version="1.0.0")).action == "none"
