# 02 — Publish with Tailscale Funnel and Google OAuth

[Administrator handbook](README.md) · Previous: [Deploy](deployment.md) · Next: [Accounts](accounts.md)

## 1. Understand the two independent gates

Funnel provides public HTTPS transport to a local reverse proxy target; users do not need Tailscale. Google authenticates the user. NEON // Operations then matches the verified identity against its enabled account list and enforces the assigned role. Do not publish password mode. Start with a synthetic database and keep real records off the public pilot until acceptance and privacy requirements are satisfied.

## 2. Enroll the Tailscale sidecar (not yet public)

The optional `tailscale` Compose service uses the official image and shares the app's network namespace. No Tailscale installation on the host, TUN device, privileged container or router port forwarding is needed. Keep the default `app` service running. The sidecar has its own persistent identity volume and no published host ports or access to the application database volume.

1. Sign into the organization's [Tailscale admin console](https://login.tailscale.com/admin). Enable MagicDNS and HTTPS certificates under DNS. In Access controls, authorize the intended dedicated node for the `funnel` node attribute. See [Funnel prerequisites](https://tailscale.com/docs/features/tailscale-funnel). Use the organization's existing policy; do not grant the attribute to all nodes just for this app. Use a generic node name if the DNS name must not reveal the organization (certificate names can be public).
2. Under Settings → Keys, generate a short-lived, single-use **non-ephemeral** auth key for the dedicated node. If using a tagged node, select the authorized tag (for example `tag:neon-operations`) and configure its owner and Funnel permission in your policy. Approve the device in Machines if approval is required. Keep the key private.
3. Create the sidecar's private environment file from the repository root. Do not put the key on the command line or in Git. Use an editor to enter the actual key; the commands below create only a template if absent.

   ```bash
   mkdir -p private
   chmod 700 private
   (umask 077; set -C; printf 'TS_HOSTNAME=neon-operations\nTS_AUTHKEY=\n' > private/tailscale.env)
   chmod 600 private/tailscale.env
   ```

   Open `private/tailscale.env` in a trusted editor and set the values (example only):

   ```dotenv
   TS_HOSTNAME=neon-operations
   TS_AUTHKEY=replace-with-issued-auth-key
   ```

4. Run the enrollment helper. It starts the sidecar with an empty Serve configuration, waits for an authenticated DNS name, and prints the actual HTTPS origin. It does not publish the application.

   ```bash
   ./scripts/publish.sh init
   ./scripts/publish.sh status
   ```

   If enrollment fails, inspect `docker compose --profile publication logs --tail=100 tailscale` privately and check key validity, device approval and network access. Retry after correcting the problem. Remove the `TS_AUTHKEY` line from the private env file after enrollment succeeds; the node's existing identity is kept in the `neon_operations_tailscale` named volume and `TS_AUTH_ONCE=true` prevents unnecessary reauthentication. A later `on` recreates the sidecar without the consumed key. Do not delete the identity volume in routine operation.
5. Record the emitted origin, e.g. `https://neon-operations.example.ts.net`, and confirm the corresponding node in Machines. Use the actual name, not the example. Do not add a port, path or trailing slash. Check that the policy permits Funnel for that node (a tagged node can be targeted by the tag in `nodeAttrs` with `"attr": ["funnel"]`; merge the rule into the existing policy, do not replace the whole policy).

For a tagged sidecar, a minimal policy fragment (merge into the existing policy and assign only trusted owners) is:

```json
{
  "tagOwners": {"tag:neon-operations": ["autogroup:admin"]},
  "nodeAttrs": [{"target": ["tag:neon-operations"], "attr": ["funnel"]}]
}
```

If upgrading from a host-managed Funnel, disable that old route on its original host before continuing. The new helper operates only on the Compose sidecar, not the host Tailscale daemon. A distinct new sidecar may get a different DNS name; configure the exact new name in Google.

## 3. Create a Google OAuth client

Use an organization-controlled Google Cloud project; do not reuse another application's credentials. The console labels below follow the [Google Auth Platform](https://console.cloud.google.com/auth/overview). See the official [web server OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server) and [app-state overview](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview).

1. In [Google Cloud Console](https://console.cloud.google.com/), select or create a project. Select that project before configuring any OAuth settings.
2. Open **Google Auth Platform → Overview** and choose **Get started** if the project is new. Under **Branding**, enter an app name (e.g. NEON Operations), support email and developer contact. Supply truthful organization-owned website/privacy information when required; do not claim ownership of Tailscale's `ts.net` parent domain.
3. Under **Audience**, choose **Internal** only if the Cloud project is in your Google Workspace organization and every intended user belongs to it. Otherwise select **External**. For initial acceptance use the provider's Testing configuration where available. Add intended test accounts (including the first administrator) if the console offers or requires this. The app requests only basic identity scopes; Google's current identity-only exception may allow other Google accounts to reach consent even in Testing. The application's allowlist remains mandatory. Workspace policy can independently block a client. Never rely on the Google test-user list as the application's authorization boundary.
4. Under **Data Access**, request only `openid`, `email` and `profile` (the console may display canonical userinfo scope URLs). No Drive, Gmail, Calendar or other data APIs are needed. This is a server-side OAuth authorization-code integration, not a service account or API key.
5. Under **Clients → Create client**, select **Web application**. Enter an internal label. Under **Authorized redirect URIs** add exactly:

   ```text
   https://your-node.your-tailnet.ts.net/auth/callback
   ```

   Replace the example hostname. No trailing slash, wildcard or localhost callback. Authorized JavaScript origins are not required by this server-side flow. Save. Copy the generated Client ID and Client Secret securely while available. If the console does not show a secret, consult the web-server client credential instructions; this application requires one for the token exchange. Do not download/store credential JSON in the repository.
6. Review provider status. For ongoing external use, follow Google's [OAuth policies](https://developers.google.com/identity/protocols/oauth2/policies) and any brand/domain verification or publishing requirements shown for your project. A `ts.net` hostname is not an organization-owned registrable domain; do not assume Google will approve it for every verification workflow. If Google rejects the hostname or requires domain ownership you cannot demonstrate, stop and arrange an approved deployment origin and corresponding TLS reverse proxy (outside the current Funnel-only runbook). Do not circumvent verification or encourage staff to ignore security warnings. Internal Workspace deployment may need organization administrator approval. No provider approval is guaranteed by the app.

## 4. Allowlist the first Google administrators

While local mode still works, authorize every initial administrator's actual Google sign-in email. If the same email was used at bootstrap, it already exists and can link on first login. Add other users through **Access control → Allow Google account** or the host CLI. Example:

```bash
printf 'Second administrator Google email: '
read -r SECOND_ADMIN_EMAIL
docker compose exec app python -m neon_operations.cli user "$SECOND_ADMIN_EMAIL" admin
```

Do not use `--local` for OAuth-only accounts. Provision at least one working Gmail/managed Workspace admin before switching; an unrelated Google account with a non-Gmail unmanaged email cannot link initially. See [Accounts](accounts.md).

## 5. Configure the application, then publish

Use the exact origin printed by `init` in both the Google redirect URI and `private/settings.env`. Edit the file in a trusted editor:

```dotenv
ORG_NAME=Example Organization
APP_TIMEZONE=Asia/Yerevan
LOCAL_URL=http://localhost:8080
PUBLIC_URL=https://neon-operations.example.ts.net
GOOGLE_CLIENT_ID=replace-with-issued-client-id
GOOGLE_CLIENT_SECRET=replace-with-issued-client-secret
```

Replace the placeholders. Preserve existing private organization settings and the host port. Public mode disables local password login and enables a separate loopback-only proxy listener at container port 8081. Only this listener is the Funnel target; it is absent in local mode.

```bash
chmod 600 private/settings.env
export NEON_OPERATIONS_PORT=8080
./scripts/start.sh
./scripts/publish.sh on
./scripts/publish.sh status
docker compose --profile publication ps
```

`start.sh` first removes the sidecar and clears its publication configuration, then builds/starts the app. `on` enrolls or reuses the persistent node, confirms the actual DNS name matches the configured public origin, checks that an enabled administrator exists and queries the live OAuth-only listener. It atomically writes the private Funnel configuration and checks that Tailscale applied HTTPS port 443 and the expected target `http://127.0.0.1:8081`. A failed check stops publication; no Google credentials or node state are written to Git. Successful configuration is not proof of external DNS/TLS or OAuth success. Compare the emitted origin with Google and complete [external acceptance](acceptance.md) before sharing it.

## 6. Stop, restart, or change the public endpoint

```bash
./scripts/publish.sh status
./scripts/publish.sh off
```

`off` stops/removes only the dedicated sidecar, clears its private Serve config and retains the node identity and application data. Confirm that the public route is unreachable from an external network. To restart publication with the same settings, run `./scripts/publish.sh on`. To change app settings or rebuild the app, use `./scripts/start.sh`, then explicitly republish with `on`. Do not recreate the app under a running sidecar: its shared network namespace may be stale. A normal Docker/host restart should preserve the volumes and configuration; verify both services and the public endpoint after reboot, and run `on` if needed. After `docker compose down` (without `-v`), use `start.sh` and `on` again.

To return to local mode, run `off`, remove/comment the three public/OAuth settings and run `start.sh`. Use a local password as in [Accounts](accounts.md). The old Funnel target will not exist in local mode. For a hostname change, update the Google redirect URI and exact `PUBLIC_URL` before `on`; for Google secret rotation, update the private file, run `start.sh` then `on`, verify login and revoke the prior secret. Revoke the node in the Tailscale admin console when decommissioning it. Never share the key, node state volume, credentials or unredacted Compose inspection output.

References: [Tailscale Funnel CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel), [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect), [Google OAuth policy compliance](https://developers.google.com/identity/protocols/oauth2/production-readiness/policy-compliance).
