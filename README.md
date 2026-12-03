# NEON // School

A lightweight, local-first web application for school administration. One application container, persistent local storage, and a shared runtime powered by [NEON Core](core/README.md).

## Features

- Linked records, scheduling, attendance, period-based billing, and outstanding balances.
- Validated XLSX/CSV import through schema-specific adapters, with conflict detection and atomic updates.
- Role-based access, local authentication, and Google OAuth.
- Change history, backups, and recovery.
- Structured logs, opt-in defect recording, administrator-only diagnostic reports, and internal notifications.
- Contextual help and role-specific onboarding in a responsive neon-punk interface.

## Stack

Python 3.13 · SQLite (WAL) · Vanilla HTML/CSS/JavaScript · Docker Compose

No frontend build, CDN, external telemetry, or cloud database required. Optional HTTPS publication through a Tailscale Funnel sidecar.

## Quick start

Requires Docker with Compose v2.24+ and Bash. Clone with `--recurse-submodules` or use the complete distribution. From the repository root:

```bash
./scripts/start.sh
docker compose exec app python -m neon_school.cli user you@example.com admin --local
```

Enter and confirm a password when prompted, then open [http://localhost:8080](http://localhost:8080).

For an existing running installation, use `./scripts/update.sh` to rebuild and retain data and publication. See [deployment identity](docs/admin/deployment.md#7-deployment-identity).

The workspace starts empty. Organization settings and credentials belong in `private/settings.env`; private inputs and runtime data must stay out of Git.

## Documentation

- [Administrator handbook](docs/admin/README.md) — deployment, OAuth, publication, account management, and acceptance.
- [Developer handbook](docs/README.md) — architecture, API, data model, integrations, and testing.
- [Diagnostics and support](docs/diagnostics.md) — logging, defect reports, and troubleshooting.

## Development

```bash
python3 -m unittest discover -s tests -v
(cd core && python3 -m unittest discover -s tests -v)
```

Pre-release software.
