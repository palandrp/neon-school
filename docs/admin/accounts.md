# 03 — Register and manage users

[Administrator handbook](README.md) · Previous: [Publication](publication.md) · Next: [Acceptance](acceptance.md)

## 1. Authorize a new employee

There is no public registration form. The employee already needs an individual Gmail or managed Google Workspace account. Do not share accounts or ask for their Google password. Confirm the exact primary sign-in email with the employee through a trusted channel; an alias or forwarding address may differ from Google's returned identity.

1. Sign into the application as Admin (locally before publication, or through Google after publication).
2. Open **Access control → Allow Google account**.
3. Enter the employee's Google email, select the appropriate role, leave **Enabled = Yes**, and click **Save access**.
4. Confirm the row shows the correct email, role, **ENABLED**, and **NOT LINKED** for a new identity.
5. If required by your Google project's audience or Workspace policy, authorize that account at the provider too. Adding an account at Google alone never creates an application account.
6. Send the exact public HTTPS origin through an approved communication channel. Do not send credentials. Employees do not install Tailscale or receive an OAuth client secret.

### Message to send to an employee

> Open the provided HTTPS workspace address in your browser, choose **Continue with Google**, and select the Google account that we authorized. If Google asks for consent, verify the application and account before accepting. You should then see the workspace for your role. Open **Start here** for your first tasks and **Help & permissions** for the role matrix. If access fails, tell the administrator the error category and the email you intended to use; never send passwords, cookies, callback links or authorization codes.

After the first successful Google sign-in, refresh Access control. The row should show **LINKED**. The server checks Google's verified email and binds its stable subject to the account. Subsequent sign-ins must match both. A non-Gmail unmanaged Google identity cannot be linked initially, even if its email is verified. Local login does not link a Google identity.

## 2. Assign least privilege

| Role | Intended work | Sensitive access |
| --- | --- | --- |
| Admin | Accounts, data, imports, audit, diagnostic reports | Full |
| Manager | Manage module records, imports, module audit | Contacts and finances; no account management or report downloads |
| Finance | Record/correct/void payments | Full module read, including contacts and finances |
| Instructor | View roster/schedule and mark attendance | All groups, not contacts, notes or billing |
| Viewer | Read-only review | Includes contacts and finances; not anonymized |

Use the generated matrix in **Help & permissions** for individual operations. All roles may submit problem reports, but only Admin may view, download, acknowledge or delete them. Roles are global, not scoped to specific students or teaching groups. Do not give external guests Viewer access to private production data merely because it is read-only.

## 3. Change or revoke access

Open **Access control → Edit** for the account. Change role or set **Enabled = No**, then **Save access**. Updates revoke that user's existing application sessions; the next successful login uses the new role. Verify the row and test the revoked access. A disabled account cannot sign in even if Google still permits authentication. Do not reuse someone else's identity. The UI protects the last enabled administrator and requires another admin to change your own admin permissions.

An existing email is immutable in the UI. To replace an account, authorize the new verified email, verify its access and disable the old account. Do not transfer or reset Google subject bindings by editing SQLite. There is no supported UI/CLI unlink operation; if an identity has changed subject but has the same email, keep the account disabled until identity ownership is resolved and a supported recovery procedure is established. A new independently verified identity with a different email can be provisioned instead.

## 4. Host CLI provisioning and recovery

These commands require trusted host/Docker access, not application credentials. Run from the repository root; use actual addresses in place of examples. Do not grant shell access to ordinary application users.

```bash
# OAuth-only new account, or update/enable an existing account with this email.
docker compose exec app python -m neon_operations.cli user employee@gmail.com instructor
# Disable access; the role argument must be the intended role.
docker compose exec app python -m neon_operations.cli user employee@gmail.com instructor --disable
# Authorize a separately controlled recovery admin (no local password needed for OAuth).
docker compose exec app python -m neon_operations.cli user recovery-admin@gmail.com admin
```

The command upserts by email, sets the supplied role, enables unless `--disable` is specified, and revokes sessions. It retains the existing Google subject and local password unless `--local` changes the password. Check the existing role before using it; the last enabled admin cannot be disabled or demoted. CLI access can repair roles even when the public UI is unavailable.

If Google login is unavailable or all admins are locked out:

1. Stop the publication sidecar (`./scripts/publish.sh off`). Verify that the service is no longer public.
2. Remove/comment `PUBLIC_URL`, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in private settings, keeping a protected record of the correct values. Ensure `LOCAL_URL` matches the host port. Recreate the container: `./scripts/start.sh`.
3. Create or reset a local administrator password from a trusted terminal:

   ```bash
   printf 'Recovery admin email: '
   read -r RECOVERY_EMAIL
   docker compose exec app python -m neon_operations.cli user "$RECOVERY_EMAIL" admin --local
   ```

   Use a strong unique password at both hidden prompts. Open the configured local origin. Do not expose local mode through Funnel.
4. Correct the allowlist/provider configuration, establish a known working Google administrator, and repeat the publication/acceptance procedure. The recovery password cannot be used in public mode. No database deletion is required.

For a disabled employee, inspect account status, identity and role first; only re-enable after authorization. Audit trail records provisioning and changes, including host CLI changes. A Google client secret rotation is not a user identity reset; see [Publication](publication.md).
