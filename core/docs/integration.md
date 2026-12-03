# Product integration

## Repository contract

```text
product-repository/
  core/                     Git submodule: NEON Core
  product/                  Python package (name configurable)
    product.py              Trusted manifest
    domain.py               Business rules and projections
  static/                   Product views and guidance
  compose.yaml              Extends Core services
  product.env               Public deployment metadata
  scripts/                  Thin launchers into Core scripts
  private/                  Tenant settings and inputs (ignored)
  tests/                    Product integration tests
```

`NEON_PRODUCT` selects a single trusted Python manifest before runtime modules load. Each deployment has one process and one SQLite database. Product routes and schema are not loaded from HTTP input. `REQUIRES_CORE_API=1` binds the manifest to Core API 1; incompatible manifests fail at startup.

## Manifest

| Attribute | Contract |
| --- | --- |
| `SLUG`, `TITLE`, `VERSION` | Technical identity, UI name, product version |
| `COOKIE_PREFIX`, `DB_FILENAME`, `TIMEZONE` | Persistent deployment identity and date convention |
| `SCHEMA_VERSION`, `DOMAIN_SCHEMA` | Product schema number and SQL DDL; combine with Core tables |
| `LEGACY_VERSIONS` | Empty for new products. The supplied legacy adapter supports the historical addition of user display names only; other migrations require an explicit implementation and tests. |
| `ROLES`, `WRITE`, `TABLES` | Role list (includes `admin`), allowed table writes, trusted entity names |
| `READ`, `PERMISSIONS` | Domain scopes and role matrix rows; `module_audit` and `imports` optional, account/diagnostic scopes reserved by Core |
| `ADAPTER` | Python module with `snapshot(connection, role)` and `handle(handler, path, method)`; `None` for no domain |
| `ETL` | Module with `NAMES`, `import_folder`; `None` disables import endpoints |
| `STATIC_ASSETS` | URL-to-relative-file allowlist; `app.js` loads after Core, other JS files before guide/shell |
| `DIAGNOSTIC_ROUTES`, `diagnostics` | Optional route, typed field, enum, function and browser-event allowlists |

See `examples/workspace/product/product.py` for an independent consumer. `neon_core.default_product` is the standalone manifest.

## Runtime boundaries

- `neon_core.db`: `transaction(write=True)`, `get`, `rows`, `save`, `delete`, `audit`, `backup`, `check_snapshot`. Use validated table and column identifiers, stable IDs and revision checks. Keep credentials out of audit snapshots.
- `neon_core.records.handle(handler, policy)`: protected `/api/record` writes with transaction, current role, CSRF, revision and request-ID replay. Policy exposes `check_request`, `check_delete`, `validate`, `after_write`. The policy owns field and cross-record invariants. Raise `neon_core.errors.Error(status,message)` for expected failures. Custom routes must call `handler.require` in their read/write transaction and redact responses by role.
- `neon_core.etl.import_transaction` and `Reconciler`: transactional preview, audit-revision binding, snapshot, normalized source baseline and conflict detection. Adapter resolves source identity and dependencies, validates values and returns summary/warnings. `import_ui` provides bounded file decoding, XLSX cached-value extraction and signed preview tokens.
- `neon_core.access`: system scopes are reserved. Domain scopes and write policy come from the manifest. `matrix()` provides the same policy to the UI.
- `neon_core.web`: fixed routes for sessions, login, OAuth, logout, accounts, audit, help, imports (optional), diagnostics and health. Unhandled authenticated domain routes dispatch to the trusted adapter. The adapter must authenticate custom routes itself.
- `neon_core.diagnostics`: structured logs and bounded opt-in traces; product extends only explicitly typed allowlists.

## Browser extension

The Core HTML loads `ui-defaults.js`, product config/guide scripts, `guide.js`, `diagnostics.js`, `core.js`, then `app.js`. `core.js` starts at DOMContentLoaded. Product JavaScript extends the `NEON_UI` object before startup.

| Hook | Purpose |
| --- | --- |
| `title`, `labels`, `moduleLabel`, `roles` | Workspace identity and labels |
| `nav(role)`, `label(page,role)` | Product destinations and role-specific labels |
| `onLoad()` | Index or normalize the current role-filtered `state` |
| `views()` | Map of page names to HTML render functions |
| `tools()`, `subtitle()`, `breadcrumb(page)` | Workspace-specific shell controls |
| `empty()`, `bind(page)`, `enter(page)` | Empty state, transient controls and async page data |
| `action(dataset, button)` | Delegated product-specific actions |
| `guide` | `fields`, `pages`, `forms`, `tasks`, `entries`, optional `headerKey` and `pageGuideCopy` |
| `topics`, `topicCommands` | Product handbook topics and command examples |
| `diagnosticRoutes`, `diagnosticActions`, `diagnosticControls` | Browser recording metadata allowlist |

Common globals: `api`, `esc`, `attr`, `fmt`, `table`, `kpi`, `badge`, `empty`, `tip`, `showModal`, `formField`, `toast`, `load`, `render`, `renderView`, `session`, `state`, `page`, `query`, `saving`. Render dynamic values using `esc`/`attr`; do not add inline scripts. Core owns sign-in, user administration, audit, role matrix, diagnostic reports and contextual popup behavior. Product code owns domain navigation and views. `state.write` is the server-derived write allowlist; it is not an authorization boundary.

## Deployment

Use the shared Dockerfile and Compose services under `core/deploy/`. Extend `app` and `tailscale` in the product's Compose file; declare its persistent volumes and manifest environment. All paths in the shared fragment are relative to the product root. Existing installations must retain their Compose project name, logical volume keys, database filename and cookie prefix. See [deployment](admin/deployment.md).

When renaming a product package, set `NEON_PREVIOUS_RUNTIME_MODULE` in `product.env` to its previous import name. The update helper detects the installed package for pre-update backup and publication inspection; the new package is used after recreation.
