# Runtime operations

| Setting | Meaning |
| --- | --- |
| `NEON_PRODUCT` | Trusted product manifest module |
| `DATA_DIR` | Persistent data directory (`/data` in Compose) |
| `ORG_NAME`, `APP_TIMEZONE` | Private display name and IANA timezone |
| `LOCAL_URL` | Exact loopback HTTP origin |
| `PUBLIC_URL` | Exact public HTTPS origin; enables OAuth-only mode |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Web application client credentials |
| `PORT`, `PUBLIC_PROXY_PORT` | Runtime HTTP and OAuth-only proxy listener ports |
| `NEON_PORT` | Host loopback port (default 8080) |

Core uses a single Python process, SQLite WAL, one application volume, and an optional Tailscale sidecar with separate persistent state. Private configuration, imports, backups and node credentials are deployment-owned. The app container runs as UID 10001 with read-only root filesystem, dropped Linux capabilities, and no new privileges. Tailscale userspace mode does not require TUN or NET_ADMIN.

Core scripts are invoked via product-root wrappers. `product.env` provides `NEON_SLUG`, `NEON_TITLE`, `NEON_TIMEZONE`, `NEON_RUNTIME_MODULE`; tenant settings live in `private/settings.env`. Preserve volume keys and Compose project identity when updating. `scripts/update.sh` builds first, detects publication mode, stops Funnel, exports a verified backup, recreates the app without removing volumes, checks the database and restores the prior publication mode. A failed update requires operator inspection; automatic image rollback is not implemented.

SQLite snapshots include all product and Core tables. Logs outside SQLite are not included in database snapshots. A local host administrator with volume access can read all persisted data. Store external backups on independently protected storage. See [administrator handbook](admin/README.md) for startup, publication, accounts, recovery and acceptance.
