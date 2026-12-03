# HTTP API reference

No external SDK or API version prefix. All paths are same-origin; requests and responses use UTF-8 JSON unless indicated. `core/neon_core/web.py` is the shared router; `neon_operations/domain_routes.py` handles domain routes. All protected routes require the configured authentication boundary.

## Transport and authentication

- Set Host to the exact configured origin authority; `/healthz` is the exception. For POST, Origin must equal `LOCAL_URL` or `PUBLIC_URL` (trailing slash removed). Use `Content-Type: application/json`. Normal JSON limit 65,536 bytes; import envelope 12 MiB.
- Local login or Google OAuth establishes `neon_operations_session` HttpOnly SameSite=Lax cookie, Secure in public mode. Session lifetime eight hours. `GET /api/session` supplies user ID, email, first_name, last_name, display_name, role and CSRF value if signed in. Use `X-CSRF-Token` with the session cookie on authenticated POSTs. No bearer token or cross-origin API mode.
- All responses are no-store; JSON errors have `{"error":"message"}`. Expected errors: 400 invalid request/domain, 401 no valid session, 403 origin/CSRF/role or identity denial, 404 unknown/unavailable path, 409 revision/constraint/replay/import conflict, 413 body limit, 415 content type, 429 sign-in throttle, 500 unexpected failure. Some ETL conflicts are returned as 400 with an explanatory message. Do not branch solely on error text.

## Routes

| Method and path | Authorization | Request / response |
| --- | --- | --- |
| GET `/healthz` | none | `{"ok":true}` if DB read succeeds |
| GET `/`, `/app.js`, `/guide.js`, `/style.css` | none | Static assets; exact paths only |
| GET `/api/session` | optional | `{user, organization, oauth, local}`; unauthenticated user null and generic organization |
| POST `/api/login` | local mode | `{email,password}` → `{ok:true}` + cookie |
| GET `/auth/google` | public mode | Redirect to Google authorization endpoint; state cookie |
| GET `/auth/callback` | public mode | Google `code,state` → redirect `/` + session cookie, or rejection |
| POST `/api/logout` | authenticated + CSRF | `{}` → `{ok:true}` and cleared cookie |
| GET `/api/state` | all authenticated roles | Domain snapshot, `role`, `write` table list (see domain) |
| GET `/api/help` | all authenticated roles | `{role,roles,permissions:[{label,allowed:{role:boolean}}]}` |
| POST `/api/record` | allowed table write scope + CSRF | Record write/delete envelope; saved record or `{ok:true}` |
| GET `/api/users` | admin | Array of `{id,email,first_name,last_name,display_name,role,enabled,rev,linked}`; no password or subject |
| POST `/api/users` | admin + CSRF | `{id?,rev?,email,first_name?,last_name?,role,enabled}` → `{ok:true}` |
| GET `/api/audit` | admin/manager | Optional `entity`, `id`, `before` query; latest 100 below cursor, actor_label and before/after JSON strings |
| GET `/api/import` | admin/manager | `{history:[{id,at,actor,summary}]}`, latest 30 applied batches |
| POST `/api/import/preview` | admin/manager + CSRF | `{files}` → `{summary,warnings,applied:false,preview_token}` |
| POST `/api/import/apply` | admin/manager + CSRF | `{files,preview_token}` → `{summary,warnings,applied:true}` |

## Record writes

New fictional payment example (the enrollment ID must already exist):

```json
{
  "table": "payments",
  "id": null,
  "request_id": "6aa3f829-72a6-493f-9a88-3a213c878751",
  "values": {
    "enrollment_id": "existing-enrollment-id",
    "date": "2026-12-01",
    "coverage_mode": "monthly",
    "period_start": "2026-12-01",
    "modules": 1,
    "amount": 10000,
    "method": "Cash",
    "void": 0
  }
}
```

`pool.FIELDS` is the field allowlist; required fields and defaults are defined by `validate`. For updates include `id` and the integer `rev` from the latest response; omitted fields are taken from the old record. Example delete for an existing exception: `{"table":"exceptions","id":"existing-id","rev":2,"delete":true}`. Physical delete only exceptions, attendance and pauses. Reload state on 409; do not blindly retry with a new revision.

`request_id` is required for new payments, optional for other supported writes; use a canonical lowercase hyphenated UUID. The server stores `(user_id, request_id)` with fingerprint of the parsed entire request and saved response. Retrying the identical request returns the original result even after restart. Reusing a key for different payload is 409. After a confirmed success or intentional new action generate a fresh ID. Keep identical request body and ID for ambiguous network failure; don't generate a new payment ID on retry. This does not deduplicate logically identical payments submitted under different IDs (period overlap and import checks are separate protections).

`/api/users` updates require current `rev` and immutable email; role and enabled-state changes revoke sessions; name-only edits preserve sessions. Last enabled admin cannot be disabled/demoted. Admin's own demotion/disable is restricted by the handler; local CLI provisions passwords. `enabled` is 0/1. Audit responses include raw historical snapshots. Actor labels resolve the current display name by stable account ID.

## Upload protocol

Each file is `{ "name": "groups.csv", "data": "<standard base64 of file bytes>" }`. The array must contain either one `.xlsx` or all five expected CSV aliases, one per logical sheet. Use the exact same bytes on apply; tokens are signed, bound to user, fingerprint, workspace revision and 15-minute expiry. Revalidate after any stale report, changed file, session/process restart or expired token. The preview performs the full transactional work then rolls it back; apply revalidates and backs up before commit. Counts are named `<entity>_changed` or `<entity>_unchanged`, with additional counters/warnings defined in `etl.py`. No upload storage endpoint or arbitrary CSV importer exists.

## Example local smoke request

```bash
curl --fail http://localhost:8080/healthz
curl --fail http://localhost:8080/api/session
```

Use a disposable development environment and an authenticated browser or the HTTP test client for writes; do not paste real credentials into shell history. Public mode requires real provider configuration and HTTPS.

## Diagnostics API

The diagnostic endpoints are authenticated and use the same CSRF/origin enforcement as other writes. The detailed request/response contracts, session-bound capture header and access restrictions are in [diagnostics](diagnostics.md#http-contract). Every handled response exposes `X-Request-ID` for correlation.
