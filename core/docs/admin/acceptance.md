# Acceptance and troubleshooting

| Check | Expected |
| --- | --- |
| `docker compose ps` | Healthy app; sidecar running only when configured |
| Local port | Loopback binding |
| `./scripts/publish.sh status` | Correct node and exactly one HTTPS Funnel target |
| Public browser | Google sign-in; no local password form |
| Account tests | Authorized login works; unknown or disabled identity denied |
| RBAC | Read/write scopes match live matrix; diagnostic downloads admin-only |
| Product workflows | Product-specific acceptance suite passes |
| Backup and restore | Verified external snapshot; isolated restore returns expected records |
| Restart and update | Data, node identity and publication mode retained |

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `redirect_uri_mismatch` | Exact HTTPS origin + `/auth/callback` in Google Web client |
| `invalid_client` | Client ID/secret in private settings |
| `org_internal` / `admin_policy_enforced` | Google audience / Workspace policy |
| Account not authorized | Exact allowlist email, enabled status, existing Google binding |
| Expired OAuth state | Restart sign-in; state expires after five minutes |
| Unexpected host/origin | Exact `PUBLIC_URL` or `LOCAL_URL` |
| HTTP 502 | Sidecar state, OAuth-only listener, `publish.sh status`, app logs |
| HTTP 409 | Refresh and reconcile conflicting revisions before retry |
| HTTP 429 | Sign-in rate limit or resource limit |

```sh
docker compose --profile publication logs --tail=100 app tailscale
docker compose exec app python -m neon_core.cli check
./scripts/backup.sh
```

Restore offline from a verified snapshot: `./scripts/restore.sh /path/to/backup.sqlite3`. Restore replaces live data and revokes sessions; a pre-restore backup is created. Re-enable publication after checking the restored workspace. For a damaged database that cannot be copied, preserve the damaged volume and restore into a new isolated deployment. Test the restored database before replacing the working installation.
