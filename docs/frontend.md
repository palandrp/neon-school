# Frontend and contextual help

No JS framework, package manager or frontend build. `index.html` loads `guide.js` before `app.js` with defer; both are classic scripts, not modules. Persistent mounts: `#root`, `#modal` (native dialog), `#toast` (status). CSS defines theme tokens, layouts, tables, cards, forms, status colors, responsive breakpoints and popup styling.

## State and rendering

`boot` gets session, renders sign-in or calls `load`; `load` fetches `/api/state` and rebuilds record, coverage and season lookup maps via `indexState`. Current page, season, group, search, audit cursor and account/help/import data live in memory. `navs` chooses visible destinations; `render` rebuilds shell; `renderView` dispatches the current view and attaches transient controls. Season/group changes preserve valid selections or choose available defaults. Detail dialogs resolve foreign keys through indexed state rather than copying objects. All financial figures are server projections except advisory form previews. Refresh after successful write; never treat local arrays as persistent data.

## Adding/editing a view

- Register label, navigation entry, view renderer and relevant scope. `columns` and `refs` describe form metadata and relationships. Match `pool.FIELDS` and use server-returned `state.write` for editing controls.
- Shared helpers construct tables, cards, badges, action buttons and links; data attributes are dispatched by delegated click handlers. Render dynamic text via `esc`/`attr`; table helpers accept HTML fragments, so escape values before passing them in. Avoid interpolating untrusted values into styles, handlers or raw HTML. CSP allows same-origin assets only, no inline scripts.
- `editForm` builds forms, applies presets (e.g. exact unpaid date bounds), keeps request ID for retry, supplies revision and sends via `api`. The `saving` guard prevents navigation/dismissal while writing. A failure must display a useful message without silently changing stored state. Payment preview uses the same calendar-month rule as server; server validates and recomputes independently. Account changes use a separate form and route.
- `calendar(false)` shows coverage; `calendar(true)` shows actual attendance. Instructor schedule must not expose billing state. Server redaction is authoritative.
- `bindImport` keeps selected bytes in memory, invalidates preview on change, locks controls during upload, and sends token with same files on apply. `importReport` maps aggregate counts and warning keys. No file persistence in localStorage.

## Contextual guidance contract

`GUIDE` is a closure exported from `core/static/guide.js`. Static English copy only; no customer values or secret data. Public methods: `tip(key)`, `header(label,context)`, `overview(role,navs,handbook)`, `pageGuide(page,role)`, `form(scope)`, `recipes(role,navs)`, `close()`. `fields` holds `[title, explanation]` values; keys are entity.field or named metrics/status/header keys. Unknown key returns no control. `formField` injects `tip(table+'.'+field)` beside associated labels. Header help disambiguates status by context. Use explicit keys on KPIs, actions and legends as appropriate.

The help control is a type=button with accessible label and `aria-describedby` pointing at screen-reader-only copy. One visible popup at a time; hover/focus opens transiently, click/touch pins, Escape/outside click closes. The popup is inserted into current dialog or body, uses native Popover when available, and is clamped to viewport. `GUIDE.close` runs before shell rerender and dialog close to prevent orphaned popups. Do not add focus traps or submit handlers to help controls.

For each new workflow add only non-obvious field tips (meaning, dependency, consequences), page purpose, role-appropriate Start here steps, empty-state next actions, and practical recipes. Filter links through available navigation; read-only users must not be directed to unavailable writes. The Help & permissions screen fetches its policy matrix from `/api/help`; do not maintain a second hard-coded permission matrix. Update handbook and guide copy with domain/API changes, then test hover, keyboard, touch, narrow viewport, form submission, read-only role and empty workspace.

## Performance and boundaries

Lookup Maps avoid repeated ID scans; browser still downloads and renders a full role-filtered module snapshot. Indexing reduces lookup complexity but does not bound snapshot size. For larger deployments add server pagination and bounded module queries before introducing new client caches. Keep visual style consistent using existing tokens and status classes; status meanings must stay consistent across calendars, debt cards and guide. Test accessibility and visual appearance in a real target browser; DOM smoke tests alone do not replace acceptance testing.

## Diagnostic controls

`DIAGNOSTICS` is loaded before `app.js`. The common API client calls `before(path,opt)` and `after(observation,response)`; selected UI functions emit `call(name)`, and view changes emit `view()`. Shell and dialogs render `controls()` and call `update()` after DOM replacement. All authenticated roles can submit; only admin navigation exposes the reports panel. Polling checks the current administrator’s unread metadata every 10 seconds. Do not log DOM text, field values, arbitrary event objects or query strings. See [diagnostics](diagnostics.md) for the report schema and extension contract.

Monetary values use the product `money()` formatter (`25,000֏`, no intervening space); amounts remain numeric AMD in storage and API contracts. The session and directory expose administrator-managed display names, with email fallback.

Product-specific navigation, views and guide content live in `static/ui-config.js`, `static/app.js` and `static/product-guide.js`. See [Core integration](../core/docs/integration.md) for the shared hook contract.
