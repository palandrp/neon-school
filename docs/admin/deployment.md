# 01 — Deploy and bootstrap

[Administrator handbook](README.md) · Next: [Publication](publication.md)

## 1. Prepare the host

Reference path: dedicated Linux host or Linux VM, Bash, Git, Docker Engine and Compose v2.24+, curl and a browser. Install Docker from the [official instructions for your OS](https://docs.docker.com/engine/install/) or [Docker Desktop](https://docs.docker.com/desktop/). Follow Docker's guidance for daemon access; membership in the Docker group is effectively root-equivalent. Keep host access limited to trusted operators.

Use a machine with disk encryption, reliable network connectivity, sufficient free disk space and automatic OS security updates. A laptop must stay powered, connected and awake for remote users to reach it. Docker must start after reboot; verify the optional publication sidecar after reboot. No router port forwarding is needed.

Run in the shell that will manage the application:

```bash
git --version
docker version
docker compose version
docker info >/dev/null
curl --version
```

On Windows with Docker Desktop, use a WSL Linux shell with Docker integration or a dedicated Linux VM. On macOS use a supported Docker Desktop installation. The optional Tailscale sidecar shares the app's Docker network namespace on all supported Docker hosts. No host Tailscale installation is needed. The Compose host port binds to loopback.

## 2. Obtain the source

Clone the actual repository URL displayed by your Git hosting service or extract its release ZIP. For example, after copying the clone URL, run:

```bash
printf 'Repository clone URL: '
read -r REPO_URL
git clone --recurse-submodules "$REPO_URL" neon-school
cd neon-school
```

For a ZIP, enter the extracted `neon-school` directory instead. All remaining repository commands are run there. Select a reviewed source version; no customer data is shipped.

## 3. Start locally

```bash
export NEON_PORT=8080
./scripts/start.sh
docker compose ps
curl -fsS http://127.0.0.1:8080/healthz
```

Expected: app is healthy and the last command returns `{"ok":true}` (whitespace may differ). The initial database is empty. The helper creates missing `private/settings.env`, `private/tailscale.env`, `private/import/`, `private/backups/` and `private/tailscale-config/`. Files use mode 0600 and directories 0700. Existing settings are preserved. Accounts are provisioned separately.

Set the organization display name and IANA timezone using a text editor in `private/settings.env`. Example (use your actual values, not customer data in Git):

```dotenv
ORG_NAME=Example Organization
APP_TIMEZONE=Asia/Yerevan
LOCAL_URL=http://localhost:8080
```

Leave `PUBLIC_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` commented or absent for now. For the first start, `NEON_PORT` sets the initial port. After bootstrap, lifecycle scripts derive the host port from `LOCAL_URL`. Use a literal loopback HTTP origin. The container port remains 8080. For direct Compose commands, run from the product root or export its absolute path as `NEON_ROOT`. Export the matching `NEON_PORT` before creating containers.

```bash
chmod 700 private
chmod 600 private/settings.env
./scripts/start.sh
```

If using a remote Linux VM, open an SSH local tunnel rather than publishing password mode (run on your workstation, with the actual host): `ssh -N -L 8080:127.0.0.1:8080 operator@your-host`. Open the exact configured `LOCAL_URL` in your browser. If a different local port is used, set the matching origin in the application first.

## 4. Create the first administrator

Choose the administrator's real Gmail or managed Google Workspace sign-in email now, so the same allowlist record can later be linked to Google. Read the email interactively:

```bash
printf 'Administrator Google account email: '
read -r ADMIN_EMAIL
docker compose exec app python -m neon_school.cli user "$ADMIN_EMAIL" admin --local
```

Enter a unique strong password (14–1024 characters) at the two hidden prompts; mismatched entries are rejected and requested again.  Open `http://localhost:8080`, sign in with that email/password and verify that **Access control**, **Help & permissions** and **Diagnostic reports** are visible. The role is `admin`. Local passwords are for local mode only.

You can create a second trusted administrator now through Access control. See [User administration](accounts.md) for account lifecycle. Keep a recovery path through a trusted host operator even when only one person initially operates the system.

## 5. Test the workspace

In local mode, use synthetic records or an approved private workbook. Open **Data import**, upload the original XLSX (saved with current formula results) or all five input CSVs, click **Validate files**, read warnings and counts, and click **Apply verified import** only if correct. Check students, groups, enrollments, payments and the coverage calendar. The ETL is documented in [Workbook integration](../etl.md).

```bash
docker compose exec app python -m neon_school.cli check
./scripts/backup.sh
```

Store the exported snapshot independently on encrypted storage. The named Docker volume persists across normal `docker compose down`; `down -v` destroys it.  Verify `private/` is ignored (`git check-ignore private/settings.env` for a Git checkout). 

Continue to [Publication](publication.md) only once local startup and administrator login work.


## 6. Update an existing installation

Merge or extract the new source into the existing checkout, retaining `private/`, the Compose project name and the existing named volumes. From that checkout:

```bash
./scripts/update.sh
```

The script builds the app image before interrupting service, detects the previous publication mode, removes the sidecar, exports a verified database snapshot, recreates the app, checks database integrity and restores the previous publication mode. Both named volumes and the host port are retained. Sessions are revoked on restart. If publication fails, inspect logs and retry `./scripts/publish.sh on`; the existing database and node identity remain available. Schema 5 is retained. Schema 4 backups remain supported.

If the update fails after recreation, retain the exported snapshot in `private/backups/` and inspect the application logs. Use the restore procedure in [Operations](../operations.md) for a verified backup. `docker compose down -v` deletes both persistent volumes.

## 7. Deployment identity

The School brand and Python package are independent of persistent deployment identity. Compose defaults to project `neon-operations`, volume keys `neon_operations_data` and `neon_operations_tailscale`, and database filename `neon-operations.sqlite3`. These identifiers remain stable across updates. The authentication cookie prefix is `neon_operations`.

For an existing installation, retain `private/`, the original Compose project name (including any `COMPOSE_PROJECT_NAME` override), and both volumes. The update helper detects the runtime module in the running image before replacing it. Existing `TS_HOSTNAME`, `PUBLIC_URL`, OAuth credentials, Tailscale tags and provider redirect URI remain unchanged. New installations default to hostname `neon-school`; use `tag:neon-school` for new tagged nodes.

For an isolated new installation, set `COMPOSE_PROJECT_NAME=neon-school` in the ignored root `.env` before startup. Do not change the project name of an existing installation: Compose would select different volumes.
