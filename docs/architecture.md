# Architecture

## Runtime topology

```mermaid
flowchart TD
  B[Browser] -->|Local HTTP| W[neon_core.web: HTTP + session + RBAC]
  B -->|Public HTTPS| T[Optional Tailscale sidecar]
  T -->|OAuth-only loopback 8081| W
  W --> A[neon_core.access: policy]
  W --> P[neon_operations.pool: validation and projections]
  W --> I[neon_core.import_ui: bounded file ingestion]
  I --> E[neon_operations.etl: linked workbook adapter]
  E --> P
  P --> D[neon_core.db: transactions and audit]
  E --> D
  C[Trusted host CLI] --> E
  C --> D
  W --> D
  D --> S[(SQLite WAL /data)]
  D --> K[Private backup snapshots]
```

One Python 3.13 process serves static HTML/CSS/JS and JSON using `ThreadingHTTPServer`. No runtime packages beyond the Python standard library; no frontend build or CDN. Docker copies Core runtime/assets and the product runtime/assets. One application volume holds the database and snapshots. The optional Tailscale sidecar has a separate identity volume and shares the app network namespace. Public HTTPS terminates at Funnel and proxies to an OAuth-only loopback listener (8081). Application authentication is independent of Funnel.

## Source map

Shared runtime, UI, deployment, diagnostics, authorization, audit and ETL primitives are supplied by the pinned [`core/`](../core/README.md) dependency. See [Core integration](../core/docs/integration.md).

| File | Responsibility |
| --- | --- |
| `neon_operations/product.py` | Product manifest and domain schema |
| `neon_operations/domain_access.py` | Product role scopes and matrix rows |
| `neon_operations/domain_routes.py` | Snapshot and record policy callbacks |
| `neon_operations/pool.py` | Domain validation, schedule and billing projections |
| `neon_operations/etl.py` | Workbook identities, mapping and dependencies |
| `neon_operations/diagnostic_policy.py` | Product-specific diagnostic allowlists |
| `static/ui-config.js`, `product-guide.js`, `app.js` | Domain navigation, help and views |
| `scripts/` | Core launchers and domain-specific import/export |
| `compose.yaml`, `product.env` | Product identity and persistent volume names |
| `tests/` | Domain and integrated regression tests |

The old `neon_operations` runtime module paths are thin compatibility aliases to `neon_core`. Change shared code in Core, not in these aliases.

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
