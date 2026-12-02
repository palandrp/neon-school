# Architecture

## Runtime topology

```mermaid
flowchart TD
  B[Browser] -->|Local HTTP| W[neon_operations.web: HTTP + session + RBAC]
  B -->|Public HTTPS| T[Optional Tailscale sidecar]
  T -->|OAuth-only loopback 8081| W
  W --> A[neon_operations.access: policy]
  W --> P[neon_operations.pool: validation and projections]
  W --> I[neon_operations.import_ui: bounded file ingestion]
  I --> E[neon_operations.etl: linked workbook adapter]
  E --> P
  P --> D[neon_operations.db: transactions and audit]
  E --> D
  C[Trusted host CLI] --> E
  C --> D
  W --> D
  D --> S[(SQLite WAL /data)]
  D --> K[Private backup snapshots]
```

One Python 3.13 process serves static HTML/CSS/JS and JSON using `ThreadingHTTPServer`. No runtime packages beyond the Python standard library; no frontend build or CDN. Docker copies only `neon_operations/` and `static/`. One application volume holds the database and snapshots. The optional Tailscale sidecar has a separate identity volume and shares the app network namespace. Public HTTPS terminates at Funnel and proxies to an OAuth-only loopback listener (8081). Application authentication is independent of Funnel.

## Source map

| File | Responsibility / entry points |
| --- | --- |
| `neon_operations/db.py` | `init`, `connect`, `transaction`, `save`, `delete`, `audit`, `backup`; schema and credential primitives |
| `neon_operations/access.py` | `ROLES`, `TABLES`, `WRITE`, `READ`, `matrix`; shared server role policy |
| `neon_operations/pool.py` | `FIELDS`, `validate`, `monthly_end`, `schedule`, `check_attendance`, `check_payment_coverage`, `snapshot`; swimming rules |
| `neon_operations/etl.py` | `NAMES`, `HEADERS`, `import_folder`; five-sheet batch parsing and reconciliation |
| `neon_operations/import_ui.py` | `workbook`, `prepare`, `issue`, `verify`, `run`; upload validation and signed preview |
| `neon_operations/web.py` | `Server`, `Handler`, `main`; routing, identity, transport limits, backup thread |
| `neon_operations/publication.py` | Node origin, live OAuth preflight and declarative Funnel config verification |
| `neon_operations/cli.py` | Trusted host account, import, backup, check, restore commands |
| `neon_operations/diagnostics.py` | Operational logging, bounded opt-in request tracing, report persistence and notification state |
| `static/diagnostics.js` | Session-local recorder controls, browser events, admin reports and notification polling |
| `static/index.html` | Persistent root, dialog, toast mounts; script order |
| `static/app.js` | API client, state, views, forms, navigation |
| `static/guide.js` | Contextual help, onboarding and task recipes |
| `static/style.css` | Theme, layout, status and responsive UI styles |
| `scripts/` | Host operational wrappers and trusted offline XLSX export |
| `tests/` | Synthetic domain/ETL tests, real HTTP integration and optional browser smoke |

## Request and transaction lifecycle

1. `Handler.handle_request` checks method/path, Host and (for non-GET) Origin; bounded JSON parser rejects duplicate keys and nonfinite numbers.
2. Protected routes resolve a session against current enabled account and mode. Writes check CSRF and role inside the transaction.
3. `/api/record` validates record identity, revision and allowed table, handles replay, then calls `pool.validate` and `db.save`/`delete`. Schedule mutations also call `check_attendance` and `check_payment_coverage` before commit.
4. `db.transaction(write=True)` uses `BEGIN IMMEDIATE`; rollback includes audit and request-id records. Reads use a single transaction for a coherent view. `db.save` is a persistence primitive, **not** a validator or access controller.
5. `pool.snapshot` loads records, computes schedule and financial state, removes restricted data, then returns a projection. The HTTP layer adds role and writable tables. Snapshots are role-filtered on the server.
6. Frontend reloads state after successful writes, rebuilding lookup maps; no browser-side database or authoritative financial calculation.

## Adding a module

The following is an extension checklist, not an existing plugin framework. The current router, schema and frontend are explicit registries rather than dynamically discovered modules.

- Add explicit schema tables, foreign keys, uniqueness and indexes; reuse existing stable student and account IDs where appropriate. Add module domain validation/projections separately from swimming-specific logic.
- Register read/write scopes in `access.py`; keep matrix and backend authorization aligned. Review derived data, audit access, and instructor redaction, not just button visibility.
- Add routes or dispatch registrations; preserve transaction, CSRF, revision and retry contracts. Restrict SQL identifiers to trusted registry keys.
- Create a workbook-specific adapter for the entire linked workbook. Define stable source identity, input schema, reconciliation, preview and apply. Extend `import_ui` and import UI dispatch explicitly; current browser import is swimming-only.
- Extend page registry, editor metadata, navigation and contextual help. Add field and role guidance, empty states, task recipes, and tests as part of the same feature.
- Add synthetic domain, HTTP and import tests, plus role and browser checks. Update the relevant docs. Use disposable development volumes for incompatible schema changes; deployed data requires an explicit compatible upgrade.

## Current boundaries

The application is single-process, single-organization, laptop-scale. `snapshot` reads the full module; the browser filters in memory. Locks, OAuth pending state and preview signing key are process-local. SQLite serializes writers. Do not deploy replicas sharing a volume or assume tenant isolation, group-scoped instructor permissions, independently scalable modules, or production-grade HTTP service. See [operations](operations.md) for deployment/security boundaries.
