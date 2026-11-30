# repairshopr-api

Python client and sync utilities for RepairShopr.

- `repairshopr_api`: API models and helpers
- `repairshopr_sync`: Django-based sync service (optional; install the `sync`
  extra, which brings Django and `mysqlclient`)

## Project direction

The Director's [overall direction](https://github.com/cbusillo/direction/blob/HEAD/DIRECTION.md)
applies; this repository has no DIRECTION.md of its own.
[AGENTS.md](AGENTS.md) is the only agent-instruction file and owns the
repository's agent workflow and quality requirements. Workflow facts and
validation commands are recorded in [.github/github.json](.github/github.json).

## Development

- Python compatibility follows [package metadata](pyproject.toml) and the
  [CI test matrix](.github/workflows/tests.yml).
- Install project dependencies (including the default `dev` group): `uv sync --locked`
- Install runtime dependencies only: `uv sync --locked --no-dev`
- Install development dependencies explicitly: `uv sync --locked --group dev`
- Build package: `uv build`

### Display client settings

Run `uv run python -m repairshopr_api.config.display_settings` from the project
root, or use PyCharm's **Display Client Settings** run configuration. The command
prints the Repairshopr and Django settings as JSON, including defaults. Credential
values and additional fields outside the known public settings are shown as
`[REDACTED]`; the existing `display_settings()` callable still returns raw fields.
The command uses the normal settings initializer, which can create or rewrite the
configured TOML file and prompt for values marked `from_terminal`.

## Lockfile Guardrails

This repo treats `uv.lock` as a committed artifact and enforces lockfile
consistency with local checks and CI.

- Check lockfile consistency: `./scripts/check-lockfile.sh`
- For dependency changes, follow the shared
  [Python uv workflow](https://github.com/cbusillo/codex-skills/blob/main/skills/python-uv-workflow/SKILL.md).

## Tests

The repository uses `pytest` with coverage gates.

- Install test dependencies: `uv sync --locked --group dev`
- Select focused local tests through [AGENTS.md — Tests](AGENTS.md#tests) and
  the canonical commands in `.github/github.json`.
- For schema/migration changes, use `qualityGate.test.mariadbIntegration` against
  a disposable local test database initialized with its declared CI defaults.

Notes:

- Tests do not call the live RepairShopr API.
- Shell tests for `scripts/repairshopr-sync-entrypoint.sh` run with command stubs.
- A dedicated CI job runs MariaDB-backed integration checks for
  schema/migrations using the database image declared by the production Compose
  contract.
- Renovate opens Django-stack updates separately from other Python dependency
  updates and monitors the production Compose database image directly.

## Sync coverage

See [incremental pagination and ticket comments](docs/incremental-pagination.md)
for endpoint filters, pagination windows, comment fetching and historical
recovery limits.

## Line Item Forensics

Use the dedicated reconcile command to diagnose invoice line-item drift without
waiting for a full sync cycle.

`reconcile_invoice_line_items` is forensic-only. The older repair flags
`--apply` and `--max-repair-invoices` are no longer supported.

See the production runbook in
`docs/ops/repairshopr-sync-confidence-runbook.md`.

- Forensic scan only:

  ```bash
  uv run python repairshopr_sync/manage.py reconcile_invoice_line_items
  ```

- Optional deep metric (`db_not_in_api_unique`):

  ```bash
  uv run python repairshopr_sync/manage.py reconcile_invoice_line_items \
    --compute-db-not-in-api
  ```

## Code Quality Gates

See [AGENTS.md — Code Quality](AGENTS.md#code-quality) for inspection thresholds,
suppression requirements, and worktree-safe inspection routing.

## Release (PyPI)

After `Build` passes on `main`, `Publish to PyPI` uses the
[shared release workflow](https://github.com/cbusillo/.github#python-package-releases)
to build the package and compare it with PyPI's latest release:

- Nothing users install changed: no release.
- A public API object was removed, changed incompatibly or added, a public
  function gained a parameter, or the `Requires-Python` floor rose: the next
  minor version while on 0.x (breaking changes become major from 1.0).
- Anything else that users install changed: the next patch version.

The workflow sets the version at publish time, so the `version` in
`pyproject.toml` can trail PyPI. Each pull request shows the release its merge
would make as a `PyPI release` notice.

To choose a higher level deliberately, such as a 1.0.0 or a behavior change
with no API change, set `version` in `pyproject.toml` in the same pull
request. A version above every release PyPI has had is used when it is higher
than the computed one; otherwise the computed version wins. The pull request's
notice shows the result before merge.

## Sync images and promotion

RepairShopr Sync runs as the `sync` container in
[`addons/repairshopr-sync/compose.yml`](addons/repairshopr-sync/compose.yml).

A merge to `main` runs the `Build` workflow: tests pass before it publishes a
commit-addressed sync image to GHCR and uploads an artifact manifest.
Launchplane consumes that completed push run for the testing lane; this
repository does not call Launchplane directly. Production promotion follows
the [overall direction](https://github.com/cbusillo/direction/blob/HEAD/DIRECTION.md)
and the [sync operations runbook](docs/ops/repairshopr-sync-confidence-runbook.md).
The remaining release-routing work is tracked in
[#103](https://github.com/cbusillo/repairshopr_api/issues/103).

## Data coverage and historical recovery

[The October 12 coverage report](docs/repairshopr-data-coverage.md) compares table,
field and monthly coverage with CM's richer RepairShopr copy and explains the
invoice-line and comment gaps. `refresh_related` prepares bounded comparisons
and historical child recovery without resetting the incremental watermark;
follow the [runbook](docs/ops/repairshopr-sync-confidence-runbook.md#bounded-historical-child-recovery)
for scope, apply, interruption and release requirements.

## Security reporting

Use the repository's [security policy](https://github.com/cbusillo/repairshopr_api/security/policy) to report a vulnerability.

Include the package version or sync image commit. Omit ticket and invoice
contents.

### Supported versions

The API package supports only the latest release on PyPI. The sync service
supports the current image built from `main`. Package fixes ship in a new
PyPI release; sync service fixes ship in a new image.

### Scope

Relevant reports include:

- API keys or database passwords showing up in logs, output, or saved
  settings;
- the sync service exposing customer data or writing it to the wrong
  database;
- unsafe handling of data the RepairShopr API sends back; and
- dependency, package publishing, or GitHub Actions supply-chain problems.

Problems in RepairShopr itself should go to RepairShopr.
