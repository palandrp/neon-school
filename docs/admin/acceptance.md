# 04 — Acceptance, troubleshooting and handover

[Administrator handbook](README.md) · Previous: [Accounts](accounts.md)

## 1. Verify from a separate network

Use a separate device or mobile connection not signed into your tailnet. Use the actual public origin reported by Funnel, not a localhost URL. The following shell checks do not need any user secrets:

```bash
printf 'Public HTTPS origin (no trailing slash): '
read -r PUBLIC_ORIGIN
curl -fsS "$PUBLIC_ORIGIN/healthz"
curl -fsS "$PUBLIC_ORIGIN/api/session"
curl -sS -o /dev/null -w '%{http_code}\n' "$PUBLIC_ORIGIN/api/state"
```

Expected: health returns `ok: true`, anonymous session has `user: null`, `oauth: true`, `local: false`, and protected state returns HTTP 401. HTTP 400 Unexpected host suggests an origin/Host mismatch. Do not use `curl -k`, disable TLS checks, send cookies on the command line, or override the public Host header to make acceptance pass. The health endpoint is intentionally public and is not proof of authorization.

## 2. Acceptance checklist

Record pass/fail privately with date, operator and deployed source revision. Use only synthetic data until authorized for real data.

- [ ] Fresh container healthy, only host loopback published, no host mapping for port 8081, no public local-password form.
- [ ] Funnel advertises the exact configured HTTPS origin; browser certificate is valid on an independent network.
- [ ] Unauthenticated request to protected API returns 401, and the initial page contains no private data.
- [ ] Authorized Google administrator signs in, sees Access control and Diagnostic reports, and account shows LINKED.
- [ ] A second authorized employee signs in with the intended role; their visible actions agree with Help & permissions.
- [ ] A Google account not in the application allowlist fails to enter. If the provider itself blocks the account, also test a provider-permitted but application-unlisted identity; do not add it to the app allowlist to make the negative test pass.
- [ ] Instructor cannot see contacts or finances; non-admin cannot open diagnostic reports (including direct API access).
- [ ] Disable the test employee while logged in; their next protected request is denied. Re-enable only if intended.
- [ ] Logout denies subsequent protected requests; re-login works.
- [ ] Admin/Manager can validate and import the agreed synthetic workbook and confirm expected linked records; repeated import does not duplicate records.
- [ ] A non-admin submits a synthetic diagnostic report; an admin sees a notification within the polling interval under normal connectivity, can download it, and non-admin cannot read it.
- [ ] Export a verified database snapshot to independent encrypted storage; test restore in an isolated installation.
- [ ] Recreate/reboot the intended host, confirm Docker and the Tailscale sidecar recover, check Funnel status and sign in again (sessions are revoked on server restart).
- [ ] Test stopping Funnel and verify the public endpoint no longer works; restore public mode only after successful verification.
- [ ] Owner approves privacy, access scope, retention, backup and support arrangements before admitting real student records.

If any required check fails, do not share the operational URL or import real records until resolved. Provider restrictions and a security/privacy assessment are external acceptance requirements, not guaranteed by a successful Docker build. See [Security and operations](../operations.md) for current limitations.

## 3. Troubleshoot by layer

| Symptom | Action |
| --- | --- |
| Docker missing or daemon unavailable | Check `docker version`, `docker compose version`, `docker info`; fix the host installation or permissions. |
| Container unhealthy | Run `docker compose ps` and `docker compose logs --tail=100 app`; check configuration, schema, disk and port collision. Do not remove the volume. |
| Local health works, public DNS/TLS fails | Check `./scripts/publish.sh status`, `docker compose --profile publication logs --tail=100 tailscale`, MagicDNS, HTTPS and Funnel policy, actual node FQDN and external DNS/network. Check host sleep and daemon state. |
| Funnel reports permission denied | Ask the tailnet administrator to authorize the intended node; verify the sidecar node or tag has the `funnel` attribute. |
| Proxy returns 502 or cannot connect | Check `docker compose exec -T app python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8081/healthz",timeout=3).status)'`; in OAuth mode expect 200. Check shared namespace and republish after recreating app. |
| Unexpected host / origin | Use exact PUBLIC_URL in browser and matching Funnel hostname; check port, scheme, path and stale configuration. In public mode localhost UI is intentionally rejected. Do not weaken Host/Origin validation. |
| Local password form on public URL | Stop Funnel immediately. Correct private settings, run `./scripts/start.sh`, check OAuth is enabled before reopening. |
| Google redirect_uri_mismatch | In the same Cloud project/client, register exactly PUBLIC_URL plus `/auth/callback`; verify scheme, hostname, path, no extra slash. |
| Google invalid_client / deleted_client | Check the issued web client and secret in the correct project, update private settings, run `./scripts/start.sh` then `./scripts/publish.sh on`. Never paste credentials into a ticket. |
| Google access_denied / org_internal / admin_policy_enforced / unverified warnings | Check audience, test accounts, organization policy and required verification. Consult Google project/Workspace admin. Do not bypass warnings or claim an unowned domain. |
| Invalid/Expired OAuth state | Start again from the public login page, enable normal first-party cookies and complete the flow within five minutes; restart invalidates pending sign-ins. Do not reuse callback URLs. |
| Google sign-in failed | Check host outbound HTTPS, DNS, system clock, configured client credentials and exact callback. Inspect sanitized server logs. |
| Verified Google identity required | Use an eligible verified Google account; first linking requires Gmail or managed Workspace. |
| Account not authorized | Verify correct Google email, Enabled state, provider account and subject binding. Google consent is not application authorization. See [Accounts](accounts.md). |
| Role/actions missing, 401 or 403 | Reauthenticate after account updates/restart; inspect Help & permissions; verify intended role and request origin. |
| Lost all administrator access | Stop Funnel and follow the host recovery workflow in [Accounts](accounts.md). |
| Too many attempts (429) | Wait for the short sign-in rate window and retry normally; check repeated failed attempts rather than disabling protections. |

Use the provider's current documentation if console labels change: [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel), [Google web server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), [Google OAuth app states](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview).

## 4. Support and routine operations

```bash
docker compose ps
./scripts/publish.sh status
docker compose logs --tail=100 app
docker compose exec app python -m neon_operations.cli check
./scripts/backup.sh
```

The UI's **Report a problem** records a voluntary diagnostic trace after login. Admins use **Diagnostic reports** to review metadata, acknowledge notifications and download a private report. Reports may contain internal identifiers and financial metadata; review and share through an approved protected channel only. Login failures before authentication cannot be recorded by the in-app recorder: use sanitized operational logs and request IDs, time, HTTP status and error category. Never share a callback URL, cookie, client secret, password, full database, or unredacted provider response. See [Diagnostics and support](../diagnostics.md).

Keep the host online and awake, monitor available storage and backup success, rotate provider credentials as needed, review enabled users, remove departed users and check the public endpoint after changes. Use `docker compose down` to stop the application without deleting the volume. To remove public exposure first use `./scripts/publish.sh off`. Keep off-device backups; `docker compose --profile publication down -v` destroys both in-volume data and Tailscale identity and is not a routine maintenance action.

Store deployment-specific information privately: host and node owner, origin, Google project/client identifier (not secret in an ordinary handover note), intended account roles, recovery owner, backup location and date of last acceptance. Share the repository and documentation publicly, not this private deployment inventory.
