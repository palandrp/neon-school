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

On Windows with Docker Desktop, use a WSL Linux shell with Docker integration or a dedicated Linux VM. On macOS use a supported Docker Desktop installation. The optional Tailscale sidecar shares the app's Docker network namespace on all supported Docker hosts. No host Tailscale installation is needed. Do not bind the application to all host interfaces.

## 2. Obtain the source

Clone the actual repository URL displayed by your Git hosting service or extract its release ZIP. For example, after copying the clone URL, run:

```bash
printf 'Repository clone URL: '
read -r REPO_URL
git clone "$REPO_URL" neon-operations
cd neon-operations
```

For a ZIP, enter the extracted `neon-operations` directory instead. All remaining repository commands are run there. Select a reviewed source version; no customer data is shipped.

## 3. Start locally

```bash
export NEON_OPERATIONS_PORT=8080
./scripts/start.sh
docker compose ps
curl -fsS http://127.0.0.1:8080/healthz
```

Expected: app is healthy and the last command returns `{"ok":true}` (whitespace may differ). The initial database is empty. The helper creates `private/settings.env` and private directories if missing. It never creates a default account.

Set the organization display name and IANA timezone using a text editor in `private/settings.env`. Example (use your actual values, not customer data in Git):

```dotenv
ORG_NAME=Example Organization
APP_TIMEZONE=Asia/Yerevan
LOCAL_URL=http://localhost:8080
```

Leave `PUBLIC_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` commented or absent for now. If using a different host port, export `NEON_OPERATIONS_PORT` in every shell running Compose or publication helpers and update `LOCAL_URL` to match. The container port is always 8080. Persist the host port in your private shell/service configuration; `private/settings.env` is a container env file, not Compose interpolation input.

```bash
chmod 700 private
chmod 600 private/settings.env
./scripts/start.sh
```

If using a remote Linux VM, open an SSH local tunnel rather than publishing password mode (run on your workstation, with the actual host): `ssh -N -L 8080:127.0.0.1:8080 operator@your-host`. Open the exact configured `LOCAL_URL` in your browser. If a different local port is used, set the matching origin in the application first.

## 4. Create the first administrator

Choose the administrator's real Gmail or managed Google Workspace sign-in email now, so the same allowlist record can later be linked to Google. The following address is fictional; replace it interactively:

```bash
printf 'Administrator Google account email: '
read -r ADMIN_EMAIL
docker compose exec app python -m neon_operations.cli user "$ADMIN_EMAIL" admin --local
```

Enter a unique strong password (14–1024 characters) at the two hidden prompts; mismatched entries are rejected and requested again. Do not supply it on the command line or share it with users. Open `http://localhost:8080`, sign in with that email/password and verify that **Access control**, **Help & permissions** and **Diagnostic reports** are visible. The role is `admin`. Local passwords are for local mode only.

You can create a second trusted administrator now through Access control. See [User administration](accounts.md) for account lifecycle. Keep a recovery path through a trusted host operator even when only one person initially operates the system.

## 5. Test the workspace

In local mode, use synthetic records or an approved private workbook. Open **Data import**, upload the original XLSX (saved with current formula results) or all five input CSVs, click **Validate files**, read warnings and counts, and click **Apply verified import** only if correct. Check students, groups, enrollments, payments and the coverage calendar. The ETL is documented in [Workbook integration](../etl.md).

```bash
docker compose exec app python -m neon_operations.cli check
./scripts/backup.sh
```

Store the exported snapshot independently on encrypted storage. The named Docker volume persists across normal `docker compose down`; `down -v` destroys it. Never delete the volume as a troubleshooting step. Verify `private/` is ignored (`git check-ignore private/settings.env` for a Git checkout). Do not put OAuth keys, diagnostics or snapshots into Git, including renamed copies.

Continue to [Publication](publication.md) only once local startup and administrator login work.
