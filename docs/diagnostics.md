# Diagnostics and support

## Components and access

`neon_operations/diagnostics.py` owns structured logging, capture limits, server function tracing, redaction, report storage and unread metadata. `web.py` wraps HTTP dispatch with `observed_request` and serves explicitly enumerated `/api/diagnostics/` routes. `static/diagnostics.js` owns capture controls, browser action events and the admin dashboard. `access.py` defines `diagnostic_submit` (all authenticated roles) and `diagnostic_admin` (admin only). The live help matrix uses the same policy.

Reports are stored in private `diagnostic_reports` and `diagnostic_receipts` tables in the persistent database, not in the static directory, general audit API or `/api/state`. Only admin endpoints expose metadata and content. Host/Docker administrators and anyone who possesses an unencrypted database backup remain trusted. There is no separate report database or web-accessible file directory. Reports participate in same-schema backup and restore. Do not expose the volume or backup directories via a file server.

## Operational logs

The service emits one JSON object per line to stdout and `/data/diagnostics/logs/application.jsonl`. File rotation is 2 MiB, four backups plus the current file; Compose limits Docker logs separately to three 5 MiB files. Directory permissions are `0700`, initial file mode `0600`; the server starts with umask `077`. File logger initialization failure leaves stdout logging active. Host CLI output remains separate from HTTP service logs. Successful `/healthz` requests are skipped. Diagnostics do not rely on a third-party collector.

Fields: `ts` (UTC ISO with milliseconds), `level`, `event`, `version`, `request_id`, `method`, `route` (allowlisted path, never query), `status`, `duration_ms`, `request_bytes` (declared length), `response_bytes`, role and safe record entity/operation where available. Internal errors add `error_type` and stack frame basename/function/line, never exception text or locals. Service startup, scheduled backup results, transport failures and diagnostic start/cancel/finish/download/ack/delete are separate events. Diagnostic lifecycle records include internal actor/report IDs. Ordinary HTTP log entries exclude request/response bodies, cookie headers, IP addresses, query strings, email addresses and authentication secrets. Audit history remains the durable ledger of actual business mutations.

The random `X-Request-ID` response header matches request logs and report entries. `status=0` means no status was generated. Duration is server wall time, not network round-trip. HTTP errors are WARN, internal/transport failures ERROR. Read logs through host `docker compose logs` or the private file; no arbitrary log-file HTTP endpoint exists.

## Capture lifecycle

1. Authorized user starts a capture explicitly from the toolbar or an open record dialog. Server returns an opaque capture ID and time limit. The client stores it only in memory and attaches `X-Diagnostic-Capture` to allowlisted business API requests. The server validates current session, role, same-origin write CSRF and the session binding before attaching a capture; an ID alone grants no access. Auth routes and diagnostic routes are excluded from capture.
2. Browser records action types, page, allowlisted field and entity names, internal record IDs, selected UI function entries, request correlation/status/latency, error categories and safe same-origin script basename/line/column, viewport and elapsed time. It never collects full DOM or form values, key strokes, screenshots, raw console/error messages, browser storage or uploaded file contents.
3. Server records selected function call/return events on the request thread (`sys.setprofile`, scoped and restored in `finally`). Trace allowlists `MODULES` and `FUNCTIONS` are explicit. No arguments, locals or return values are taken from frames. Return events do not distinguish exceptions; sanitized error type and stack are recorded separately. Request/response payload capture is limited to selected business IDs, amounts, dates, counts, enums and fixed safe error messages. State, account, audit and import results are summaries; file bytes, raw parser messages, preview tokens, notes and contact/name fields are omitted. Process CPU time, peak RSS (Linux KiB), thread count, free storage and database size are collected; request CPU deltas include other concurrent work, not isolated CPU attribution. Browser timings are relative to its own recording clock; join to server events with request ID, not absolute timestamp.
4. Stop & send submits browser events, revalidates the owner, refuses if requests are still running, freezes capture, and atomically stores the report. A repeated submission by the same session returns the receipt without creating a second report. Only a committed report appears in admin notifications. Business writes are real and are never reverted by cancel/finish.
5. Cancel, logout, timeout or service restart discards active recordings. On page close/reload, the browser attempts cancellation with keepalive; failed delivery leaves an unreachable capture until expiry. No client events are persisted locally. An expired or disconnected capture cannot be recovered after a process restart. If network access fails, keep the tab open and submit once it returns, within the time limit.

Limits: 15 minutes, one active capture per account, up to 20 active captures per process, 100 traced requests per capture, 160 function events per request, 512 KiB cumulative serialized server request records, 300 browser events, 128 KiB HTTP finish envelope, 100 completed reports. Partial capture/trace limits set `truncated`; a full report store refuses new submissions rather than silently deleting reports. In-memory expired captures are pruned regularly. Browser event input is untrusted and schema-filtered; use it as troubleshooting evidence, not an audit trail.

## HTTP contract

All writes use JSON, same-origin and `X-CSRF-Token`. All routes below require a valid session. `id` is a 32-character lowercase UUID hex. Admin routes check the current role on every request. All return JSON unless noted.

| Method/path | Scope | Input | Output |
| --- | --- | --- | --- |
| POST `/api/diagnostics/start` | Any role | `{}` | `{id, expires_in, max_requests}` |
| POST `/api/diagnostics/finish` | Recording owner + same session | `{id, events, truncated}` | `{id, submitted:true}` |
| POST `/api/diagnostics/cancel` | Recording owner + same session | `{id}` | `{ok:true}` |
| GET `/api/diagnostics/notifications` | Admin | — | `{unread, latest}` (newest unread ID or null) |
| GET `/api/diagnostics/reports` | Admin | — | `{reports, unread, latest}`; metadata only |
| GET `/api/diagnostics/download?id=...` | Admin | Query ID | JSON attachment with `Content-Disposition`, no-store |
| POST `/api/diagnostics/ack` | Admin | `{id}` | `{ok:true}`; per-admin receipt, idempotent |
| POST `/api/diagnostics/delete` | Admin | `{id}` | `{ok:true}`; removes live report and read receipts |

Unauthorized requests return 401/403; missing report on an authorized admin operation 404; invalid, expired or busy capture, full report store or invalid envelope 400. Report submission returns only a receipt to its owner, never report contents. Browser sends diagnostic ID in `X-Diagnostic-Capture` only on allowlisted domain paths. Ordinary requests without the header still execute and log normally.

## Report format 1

JSON object: `format_version`, `application_version`, `id`, `reporter_id`, `reporter_role`, `started_at`, `finished_at`, `duration_ms`, `truncated`, `metrics_start`, `metrics_end`, `browser_events`, `requests`, `notes`. Requests sorted by initiation sequence; parallel requests may finish out of order. Each includes `sequence`, `request_id`, `route`, `method`, `offset_ms`, `duration_ms`, declared request size, response size, HTTP status, process CPU delta, peak RSS, thread count, allowlisted `request`/`response` summary where applicable, `functions` array, optional error type/stack and `functions_truncated`. Browser event objects contain `action`, elapsed `ms`, `page` and allowed fields for their type; no free-text message field. Exact response error text is only included when it matches `SAFE_ERRORS`. Internal exceptions use stack locations and request ID instead of raw messages. The format is versioned independently from application schema.

The report list includes reporter email, role, timestamp, duration, request/HTTP error counts, browser event/client error counts, byte count, application version, truncation and acknowledgment. An administrator can mark each report read or delete it. Notifications poll every 10 seconds in the signed-in admin tab and show a count plus toast; the browser may throttle inactive tabs. Refresh reports to reload metadata. This is not email or external push delivery.

## Support operation and retention

Match request IDs to operational logs around the recorded timestamps; inspect function paths, failure location, timing and known response summaries. Compare with the relevant source version. If a report omits necessary source values, request narrowly scoped synthetic reproduction or a specifically authorized extract rather than expanding capture to full credentials or personal records. Store downloaded reports outside Git and use protected transfer. Do not send real pupil information to an external developer without authorized handling. Reports are sensitive even after minimization: internal IDs, dates and amounts can identify people when combined with other data. Host disk encryption is recommended; no application-level encryption at rest is provided. Review retention with the organization, and delete old reports from the dashboard. Earlier backups, exported JSON and unallocated SQLite pages may still retain deleted data; ordinary deletion is not secure erasure. Operational logs are separately rotated and not included in SQLite backup files.

## Extending instrumentation

When adding a business module, explicitly extend `CAPTURE_ROUTES` in Python and JavaScript, safe field/enum and browser action allowlists, `MODULES`/`FUNCTIONS`, and only fixed developer-authored safe error messages. Preserve the rule that no raw exception strings, query strings, request headers or arbitrary payloads enter log/report storage. Keep tracing opt-in and bounded. Add role/CSRF/session-crossing tests, secret-marker redaction tests, concurrency and report limits tests, and browser tests with synthetic data. Any future multi-process deployment requires shared capture state or sticky routing and a process-safe logging sink; current implementation is single-process only.

Report metadata resolves the current account display name from `user_directory`. Exported report bodies retain stable `reporter_id` and role.
