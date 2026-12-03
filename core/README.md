# NEON // Core

Local-first application runtime and design system for NEON products.

- Python HTTP runtime, SQLite transactions, revisions, audit and backups.
- Local authentication, Google OAuth, RBAC and account directory.
- Structured logging, opt-in defect recording and administrator notifications.
- Shared browser shell, theme, contextual guidance and role matrix.
- Atomic CSV/XLSX ingestion, preview tokens and three-way reconciliation.
- Docker Compose, optional Tailscale Funnel sidecar, OAuth bootstrap and non-destructive updates.

## Integration

Attach this repository as `core/` in a product checkout. The product supplies its manifest, schema, adapters, views, guide content and Compose volume names. Runtime dependencies: Python 3.13 and the standard library.

[Product integration](docs/integration.md) · [Operations](docs/admin/README.md) · [Diagnostics](docs/diagnostics.md) · [Dependency updates](docs/releases.md)

## Standalone workspace

```sh
python -m neon_core.cli user admin@example.test admin --local
python -m neon_core.web
```

Open `http://localhost:8080` on an isolated development host. The standalone workspace has accounts, audit, help and diagnostics; it has no business module. For container deployment use a product checkout or the example template.

## Tests

```sh
python -m unittest discover -s tests -v
```
