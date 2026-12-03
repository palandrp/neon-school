# Development and verification

## Prerequisites

Python 3.13, a POSIX shell, Git and optionally Docker Engine/Desktop with Compose v2.24+. Node.js is optional for JavaScript syntax checks only. Playwright and Chromium are optional test-host dependencies; neither ships in the image. The runtime has no third-party Python requirements.

## Isolated local environment

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
# Keep the database and configuration outside the repository.
export DATA_DIR="$(mktemp -d)"
export LOCAL_URL=http://localhost:8080 PORT=8080
unset PUBLIC_URL GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET
python -m neon_operations.cli user dev@example.test admin --local
python -m neon_operations.web
```

Open `http://localhost:8080`. The CLI prompts for a password of 14–1024 characters. `neon_operations.web` binds `0.0.0.0` when run directly: use only on an isolated development machine/firewall or prefer Compose for its loopback port binding. The Python entry point does not load `private/settings.env` automatically; Compose injects it. Use the same DATA_DIR for CLI and server. Do not use a real customer volume for development.

For container development use a distinct Compose project name, e.g. `COMPOSE_PROJECT_NAME=neon-operations-dev ./scripts/start.sh`. If another instance occupies 8080, set `NEON_OPERATIONS_PORT` and match `LOCAL_URL` in the private env file. Keep real settings outside the checkout. No hot reload: restart after Python changes, rebuild the image for copied source changes. `docker compose down` preserves data; `down -v` destroys the selected project's volumes. Use disposable test databases. Existing schema 5 installations and schema 4 backups are supported.

## Tests

```bash
python -m unittest discover -s tests -v
python -m compileall -q neon_operations core/neon_core scripts tests
(cd core && python -m unittest discover -s tests -v)
node --check static/app.js
node --check core/static/guide.js
node --check core/static/diagnostics.js
for f in scripts/*.sh; do bash -n "$f"; done
```

Tests create temporary databases, replace module configuration for each case, and clean up after themselves. Fixture classes mutate module globals and run sequentially within each interpreter. HTTP tests bind an ephemeral loopback port and use the real handler and test accounts.

| Suite | Scope |
| --- | --- |
| `test_pool.py` | Schema and validation, coverage and dates, gaps/waivers, audit/revisions, backup, linked ETL and conflict rollback |
| `test_http.py` | Real HTTP requests, authentication, RBAC and redaction, CSRF, replay/concurrency, role matrix, import preview/apply, guide asset |
| `test_publication.py` | Password confirmation/cancellation, node origin and Funnel configuration, OAuth-only listener and preflight |
| `browser_smoke.py` | Optional Chromium DOM tests: navigation, help, roles, mobile and import UI. Replays synthetic API responses through a browser test transport; not a live network session. |

Optional browser suite (separate test environment):

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

No external Google or Tailscale service is required for unit/HTTP tests. On the deployment host additionally verify container health, browser-to-server networking, authenticated OAuth round trip, unauthorized account rejection, import and backup/restore. Tests with simulated transport or fail-closed initiation do not establish successful live OAuth.

## Editing conventions

- Use English identifiers, comments, docs and UI; preserve exact source-language CSV headers in adapters and synthetic fixtures.
- Explain invariants, transaction boundaries, return shapes, failure behavior and why a nonobvious branch is required; avoid restating syntax. Keep comments synchronized with code. Prefer small functions with clear interfaces when refactoring.
- Keep business rules server-side; validate user input and use parameterized values in SQL. Table/column identifiers are internal allowlisted values. Untrusted writes pass through `pool.validate`.
- Use ISO dates, explicit inclusive bounds, integer AMD, Decimal for estimated debt, and explicit timezone semantics (see domain).
- Use `esc`/`attr` for all dynamic HTML; no inline scripts, external CDN, raw user HTML or sensitive browser persistence. Prefer accessible controls.
- For changes to permissions, ETL or writes, add a failure-path test (unauthorized, conflict, duplicate, rollback, or stale revision) as well as success.
- Keep the in-app handbook, guidance and live policy matrix current. Update developer docs only for current contracts, not change diaries.
- Before publishing, inspect the archive and Git changes. Real XLSX/CSV files, databases, private settings, backups and secrets must not be included. The ignore files are safeguards, not a substitute for reviewing tracked files. 

## Synthetic fixtures

Use `example.test` emails and invented student/group names, small deterministic date ranges, deliberate invalid references and known tariffs. The HTTP and pool tests show minimal validated fixture construction. For import tests build CSV rows from `etl.HEADERS` and `etl.NAMES` with fictional values. Fixtures use synthetic workbooks. Run the suite with disposable data and no external public publication.

Diagnostic changes must preserve the allowlists, session isolation and bounded storage described in [diagnostics](diagnostics.md). Use fictional IDs and values in fixtures; test forbidden report access through the HTTP API, not only navigation visibility.
