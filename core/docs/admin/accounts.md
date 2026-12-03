# Accounts and access

Admin opens **Access control**, selects **Allow Google account**, enters the exact Gmail or managed Workspace address, first/last name and role, and enables the account. Send the configured HTTPS URL to the employee. The first verified Google sign-in binds the immutable Google subject to the allowlisted identity. Display names are independent of authentication. The live **Help & permissions** matrix describes product roles.

`LINKED` indicates a completed Google identity binding. `DISABLED` blocks sign-in and revokes existing sessions. A role change revokes existing sessions. At least one enabled administrator must remain; an administrator cannot demote or disable their own account through the UI.

## Host recovery

If Google sign-in is unavailable, stop publication, comment out `PUBLIC_URL` in private settings, set the exact `LOCAL_URL`, and recreate the app. Provision or reset the existing admin account using:

```sh
./scripts/publish.sh off
./scripts/start.sh
printf 'Administrator email: '
read -r ADMIN_EMAIL
docker compose exec app python -m neon_core.cli user "$ADMIN_EMAIL" admin --local
```

Resolve the provider/configuration problem, restore public settings, recreate the app and run `./scripts/publish.sh on`. Existing OAuth subjects remain bound. CLI access is a host-operator privilege outside web RBAC.
