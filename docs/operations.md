# Security and operations

For a first deployment, start with the [Administrator handbook](admin/README.md), including provider setup, account provisioning, recovery and external acceptance. This document is the technical reference.

## Configuration

Runtime configuration is read at Python module import. Compose reads `private/settings.env` if present; host shell variables control Compose interpolation. Use `./scripts/start.sh` after changes and republish explicitly if needed. Private settings are Git-ignored.

| Setting | Default / contract |
| --- | --- |
| `ORG_NAME` | NEON // Operations; visible to authenticated users |
| `APP_TIMEZONE` | Asia/Yerevan; IANA timezone for business date |
| `DATA_DIR` | `data` direct Python; `/data` container |
| `PORT` | 8080 internal listener; Compose fixes this at 8080 |
| `PUBLIC_PROXY_PORT` | 8081 in Compose; loopback-only listener created only in OAuth mode; never mapped to the host |
| `TS_HOSTNAME`, `TS_AUTHKEY` | private/tailscale.env; node name and initial single-use non-ephemeral auth key |
| `NEON_OPERATIONS_PORT` | 8080 host port; shell/Compose interpolation, match LOCAL_URL |
| `LOCAL_URL` | http://localhost:8080; loopback HTTP origin for local mode |
| `PUBLIC_URL` | unset; exact HTTPS origin (no path/query/credentials) enables public mode |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | unset; both required for public mode |

## Roles and trust boundary

| Role | Module read | Module write | Other |
| --- | --- | --- | --- |
| admin | full | all 8 business tables | accounts, account/module audit, import |
| manager | full | all 8 business tables | module audit, import |
| finance | full | payments | none |
| instructor | roster, schedule, attendance; no contacts or billing | attendance | none |
| viewer | full including contacts/finances | none | none |

`access.READ`/`WRITE` and server checks are authoritative. Instructor access spans all groups; no assignment/row-level or tenant restriction. Viewer is not anonymized. Host shell/Docker/SQLite access is a separate trusted admin boundary that can bypass web RBAC; never grant it to ordinary operators. Use synthetic isolated data for customer demos unless real data sharing is expressly authorized.

Local passwords salted scrypt. No default account/self-registration. Google authorization code + state cookie + process-local PKCE, token exchange and HTTPS UserInfo; verified email must match enabled allowlist, first link Gmail or managed Workspace (`hd`), then stable Google subject checked. Provider tokens not persisted. Sessions use opaque random tokens stored as digests, eight-hour expiry, bound to mode; startup and role/access changes revoke sessions. Exact Host/Origin, CSRF on authenticated writes, secure cookies in public mode, no-store, CSP, HSTS in public mode. Request threads bounded to 40, sign-in initiation global process throttle 30/min, socket timeout 15 seconds, browser import serialized. Operational request logs use structured JSON with request IDs, route names, status, duration and sizes; unexpected failures include only exception types and sanitized stack locations. See [diagnostics](diagnostics.md) for retention, access and protected report handling. This is basic local/pilot protection, not audited production security or compliance certification.

## Deployment and publication

```bash
./scripts/start.sh
docker compose exec app python -m neon_operations.cli user dev@example.test admin --local
docker compose ps
docker compose logs --tail=50 app
```

Container runs UID/GID 10001, read-only root, tmpfs `/tmp` 32 MiB, dropped capabilities, no-new-privileges, healthcheck and restart policy. Named `neon_operations_data` volume mounted `/data`; host port bound 127.0.0.1. The direct Python server binds all interfaces; use Compose or isolated development networking. `start.sh` creates private directories/settings only if absent, not accounts. On initial setup it generates a local origin matching the exported host port. The runtime image includes IANA timezone data. For source upgrades use `./scripts/update.sh`; it exports a backup and restores the prior publication mode. Settings changes use `start.sh`, then explicit publication. Schema 4 upgrades transactionally to 5; unsupported versions are rejected. Clean reset `docker compose --profile publication down -v` is destructive (accounts, data, audit and internal backups). Keep host source inputs and exported snapshots separate.

For public access, the `publication` Compose profile adds the official Tailscale userspace sidecar. It shares `app` networking, has no host port mappings, mounts only `private/tailscale-config` and its own `neon_operations_tailscale` identity volume, and does not need NET_ADMIN or a TUN device. `publish.sh init` enrolls without a public route; `on` checks exact node DNS, enabled admin and live OAuth mode before writing `serve.json`, applies and verifies hardened client preferences, then checks the daemon's exact active config. The target is exclusively 127.0.0.1:8081, not the local-password listener. `off` removes the sidecar and clears configuration, retaining identity; `status` reports current state. The `stable` image tag tracks the supported stable release; update deliberately with `docker compose --profile publication pull tailscale` and repeat acceptance. Recreating the app requires recreating the sidecar network namespace. Public mode rejects localhost UI and disables password login; Funnel is transport, not authorization. Follow [Publication](admin/publication.md) for setup, OAuth, operation and external acceptance.

## Backups and restore

SQLite WAL DB `/data/neon-operations.sqlite3`; use online backup API, never copy just the live main file while WAL is active. `db.backup` creates verified snapshot, writes temporary file and atomically renames with mode 0600. Worker checks hourly and creates snapshot if latest is ≥24h old (or absent); retention 30 days with at least seven retained. Applied imports also back up. In-volume backups fail with volume/laptop loss; export independently:

```bash
./scripts/backup.sh
docker compose exec app python -m neon_operations.cli check
# Stop Funnel before restore (if enabled).
./scripts/restore.sh /absolute/path/to/backup.sqlite3
```

Host backup helper copies to `private/backups`. Restore script confirms, stops app, transfers snapshot through stdin, validates the complete schema, SQLite integrity and foreign keys, backs up live DB, restores using SQLite backup API, revokes sessions and restarts. Restore accepts verified schema 4 or 5 snapshots. The temporary restore file is staged in the data volume, not the bounded /tmp filesystem. If the live database is damaged and cannot be backed up, preserve it offline and restore the verified external snapshot into a fresh volume. Store external copies on encrypted access-controlled independent storage, test restore on disposable environment. Backups contain student records, audit, account identifiers and password hashes. No automatic off-device backup/encryption or field-level encryption. Configure host disk encryption, access controls and independent backup policy.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Container unhealthy / restart | `docker compose logs app`, schema compatibility, volume permissions/free space, timezone/config |
| Unexpected host/origin | Browser URL exactly matches configured origin, NEON_OPERATIONS_PORT and LOCAL_URL agree; public mode uses only public origin |
| 401 / expired session | Reauthenticate; restart/account changes invalidate sessions |
| 403 | Role matrix, CSRF, origin and enabled account;  |
| OAuth rejected | Exact redirect URI, verified allowlisted identity, consent test user, provider credentials, stable linked subject |
| Import conflict | Validate again if token stale; inspect source identity and baseline rules in ETL docs; no partial commit |
| Backup failure | Space/permissions, trusted snapshot schema and integrity; inspect service logs |
| Missing or unexpected debt | Season, enrollment bounds, schedule exceptions, receipt intervals, approved pauses, as-of date and current tariff |

## Production acceptance boundary

Before real public use, verify Docker startup, direct browser networking, OAuth/Funnel, permissions, recovery and independent backups on target host. Current service has no external monitoring, immutable audit store, tenant isolation, row-scoped instructor access, distributed locks/sessions or production server. Only schema 4 to 5 upgrade is supported. For future production changes review privacy and retention obligations, deployment/security posture, rate limiting, backup monitoring, logging and data access scope. Accounting certification and privacy-compliance assessment are outside the product scope.
