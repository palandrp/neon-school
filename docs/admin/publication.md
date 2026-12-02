# 02 — Publish with Tailscale Funnel and Google OAuth

[Administrator handbook](README.md) · Previous: [Deploy](deployment.md) · Next: [Accounts](accounts.md)

Funnel provides public HTTPS transport; Google verifies identity; the application allowlist and RBAC control access. Employees need only a browser and an authorized Google account. The optional Compose sidecar shares the app network namespace, uses userspace networking and retains its identity in a separate named volume.

## 1. Enroll the sidecar

1. In the [Tailscale admin console](https://login.tailscale.com/admin), enable MagicDNS and HTTPS certificates under DNS. Configure the Funnel attribute for the dedicated node tag.
2. In Access controls, create the tag `neon-operations` (the UI adds `tag:`). In policy and CLI syntax use `tag:neon-operations`. The following policy fragment grants the tagged node Funnel capability and disables remote web client access. Merge it with existing policy.

   ```json
   {
     "tagOwners": {"tag:neon-operations": ["autogroup:admin"]},
     "nodeAttrs": [{"target": ["tag:neon-operations"], "attr": ["funnel", "disable-web-client"]}]
   }
   ```

   Funnel does not require a tailnet-wide grant. For a dedicated deployment, omit grants originating from or targeting the sidecar unless required. A wildcard `src`/`dst` grant includes tagged nodes and permits lateral tailnet access. Preserve explicit grants for unrelated workloads; Tailscale policy does not restrict ordinary Docker/LAN egress.
3. Generate a short-lived single-use, non-ephemeral tagged auth key under Settings → Keys. Edit `private/tailscale.env`, created by `start.sh`:

   ```dotenv
   TS_HOSTNAME=neon-operations
   TS_AUTHKEY=replace-with-issued-auth-key
   ```

4. Enroll the sidecar without publication:

   ```bash
   ./scripts/publish.sh init
   ./scripts/publish.sh status
   ```

   Approve the device in Machines if required. The helper prints the actual HTTPS origin. Remove the consumed auth key from `private/tailscale.env` after successful enrollment. The identity volume retains node registration. If an older host-managed Funnel exists, disable that route separately.

The helper applies and checks SSH, remote web client, DNS, routes, exit-node and auto-update preferences before publication. The sidecar exposes no outbound SOCKS/HTTP proxy. `on` rejects unexpected routes and verifies the OAuth-only listener. See [Tailscale Docker parameters](https://tailscale.com/docs/features/containers/docker/docker-params) and [Funnel prerequisites](https://tailscale.com/docs/features/tailscale-funnel).

## 2. Configure Google OAuth

First provision at least one enabled administrator with the intended Google email (see [Accounts](accounts.md)). Run the interactive host-side wizard:

```bash
./scripts/configure-oauth.sh
```

Requires Python 3 on the host; `gcloud` is optional. The wizard resolves the enrolled node origin, optionally creates/selects a GCP project, prints project-specific links and the exact redirect URI, imports the downloaded Web application client JSON, validates the project and callback, and updates the private settings atomically. Keep the downloaded credential file in private storage. Rebuild and publish are separately confirmed.

Google Auth Platform requires these console operations, whether using the wizard or configuring manually:

| Console | Configuration |
| --- | --- |
| [Branding](https://console.cloud.google.com/auth/branding) | Application name, support and developer contacts |
| [Audience](https://console.cloud.google.com/auth/audience) | Internal for eligible Workspace-only users; otherwise External. Configure test accounts where required. |
| [Data Access](https://console.cloud.google.com/auth/scopes) | `openid`, `email`, `profile` only |
| [Clients](https://console.cloud.google.com/auth/clients) | Web application; exact HTTPS origin plus `/auth/callback`; download client JSON |

Select the same project in all four sections. Authorized JavaScript origins and additional data APIs are not required. The application's allowlist controls access independently of Google's audience settings. Google may require domain verification for external OAuth applications. If the `ts.net` hostname is rejected, use a verified custom domain with a TLS reverse proxy. Internal Workspace applications may require administrator approval.

### Manual configuration

Set the actual node origin and issued client credentials in `private/settings.env`:

```dotenv
PUBLIC_URL=https://neon-operations.example.ts.net
GOOGLE_CLIENT_ID=replace-with-issued-client-id
GOOGLE_CLIENT_SECRET=replace-with-issued-client-secret
```

```bash
./scripts/start.sh
./scripts/publish.sh on
./scripts/publish.sh status
```

Public mode disables local-password login and opens the loopback-only OAuth listener at container port 8081. Funnel routes HTTPS 443 exclusively to that listener. The host port remains unchanged. Complete [external acceptance](acceptance.md) on a separate network.

## 3. Manage publication

| Command | Effect |
| --- | --- |
| `./scripts/publish.sh init` | Enroll or reuse identity without publishing |
| `./scripts/publish.sh origin` | Print authenticated node origin |
| `./scripts/publish.sh on` | Apply hardening, validate OAuth configuration, publish |
| `./scripts/publish.sh off` | Remove sidecar and public route; retain identity |
| `./scripts/publish.sh status` | Display current route |
| `./scripts/update.sh` | Rebuild application, back up database, preserve volumes, restore previous publication mode |

`start.sh` clears publication before rebuilding. Use `update.sh` for source upgrades on a running installation. For configuration changes, run `start.sh` then `publish.sh on`; for a hostname change, update the Google redirect URI as well. For secret rotation, verify the new client secret before revoking the previous one. To return to local mode, stop publication, remove the three OAuth settings and run `start.sh`. Local access requires a local password (see [Accounts](accounts.md)).

Inspect `docker compose --profile publication logs --tail=100 tailscale` for enrollment or Funnel failures. Verify the actual node name, approval, DNS, HTTPS and policy. For other failures see [Acceptance](acceptance.md).

References: [Tailscale CLI](https://tailscale.com/docs/reference/tailscale-cli), [Google web server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), [Google OAuth policies](https://developers.google.com/identity/protocols/oauth2/policies).
