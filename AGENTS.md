# AGENTS.md

AGENTS.md is this repository's only agent-instruction file.
This repository has no DIRECTION.md; read the Director's
[overall direction](https://github.com/cbusillo/direction/blob/HEAD/DIRECTION.md)
first and follow the shared
[executing loop](https://github.com/cbusillo/codex-skills/blob/main/skills/references/executing-loop.md)
and its stop boundaries.
Use `model-review` for execution-guidance changes such as this file; weigh findings
under the shared review reference.

This repo is managed with uv and publishes to PyPI via GitHub Actions.
Use `.github/github.json` for non-secret repo workflow facts,
validation commands, GitHub signal availability, and docs routing.

## What RepairShopr API does

RepairShopr API is a Python client for RepairShopr, with models and API helpers.
Its optional Django sync service stores supported RepairShopr records in a database.
Evidence: [README.md](README.md#sync-coverage).

## Setup

- Python version: `3.14`
- Install dependencies: `uv sync --locked`
- Build package: `uv build`

## Lockfile policy

- Follow the shared [Python uv workflow](https://github.com/cbusillo/codex-skills/blob/main/skills/python-uv-workflow/SKILL.md).
- Check consistency with: `./scripts/check-lockfile.sh`
- CI intentionally uses locked installs (`uv sync --locked ...`) and will fail on
  lockfile drift.

## Release

Package releases are automatic; see [README.md — Release (PyPI)](README.md#release-pypi).
Do not open version-bump pull requests or push release tags. When a merged
change alters behavior without changing the public API, run the `Publish to PyPI`
workflow by hand with the version it needs.

Sync image builds and production promotion are separate from package releases;
see [README.md — Sync images and promotion](README.md#sync-images-and-promotion).

## Tests

- Install test dependencies: `uv sync --locked --group dev`
- Follow the [local/CI test command contract](https://github.com/cbusillo/codex-skills/blob/HEAD/skills/github/references/config-schema.md#workflow-metadata).
  Replace `{test_paths}` in `qualityGate.test.local` with a nonempty selection.
  Select whole safety modules for affected flush/recovery commands (`tests/sync`),
  bootstrap/entrypoint/health wrappers (`tests/scripts`), or home-config isolation
  (`tests/test_home_config_isolation.py`); trace callers for other affected modules.
  Focused local runs omit whole-project coverage; CI requires the complete
  `test.ci` coverage gate and the existing MariaDB integration job before ready
  or merge.

Follow the [shared Tests rule](https://github.com/cbusillo/codex-skills/blob/HEAD/instructions/global.md#tests).

## Code Quality

- Shared IDE configuration targets PyCharm 2026.2 or newer and the
  `pyproject.toml`-linked module name `repairshopr-api`.
- Keep `.idea/pyLspTools.xml` and `.idea/db-forest-config.xml` local and
  untracked; they contain plugin-specific project state.
- Treat inspections as a hard gate: zero `error`, `warning`, and
  `weak_warning` findings on touched files.
- New or changed suppression comments (`# noinspection`, `# noqa`,
  `# type: ignore`, etc.)
  must be narrow: one line or one rule, never a whole file. Include a written
  reason on the same line and name each suppression in the PR body so the
  second-model review sees it.
  For `# noinspection`, use one identifier-style reason token, for example
  `# noinspection PyProtectedMember frameworkRequiresProtectedAccess`, to keep
  the comment compatible with PyCharm's suppression parser.
- Use the `jetbrains-inspection` skill for exact-worktree inspection routing.
