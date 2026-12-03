# Deploy and bootstrap

Requirements: Git, Bash, Docker Engine/Desktop with Compose v2.24+, curl, browser. Linux host or Linux VM (WSL2 with Docker Desktop integration is supported). The host must remain powered, awake and connected for remote access. Install Docker using the [official instructions](https://docs.docker.com/engine/install/).

## Start

Clone the product with its pinned Core submodule or use the complete product source ZIP. From the product root:

```sh
git submodule update --init --recursive  # Git checkouts only
export NEON_PORT=8080
./scripts/start.sh
docker compose ps
curl -fsS http://127.0.0.1:8080/healthz
```

Bootstrap creates `private/settings.env`, `private/tailscale.env`, import, backup and Tailscale config directories with private permissions. Existing settings are preserved. Set the tenant name, timezone and exact local origin in `private/settings.env`.

```dotenv
ORG_NAME=Example Organization
APP_TIMEZONE=UTC
LOCAL_URL=http://localhost:8080
```

If using another port, set `NEON_PORT` in the host environment and match `LOCAL_URL`. Restart with `./scripts/start.sh` after changing settings. Local mode binds the host port to loopback. Use an SSH local tunnel for remote host administration.

## First account

```sh
printf 'Administrator Google account email: '
read -r ADMIN_EMAIL
docker compose exec app python -m neon_core.cli user "$ADMIN_EMAIL" admin --local
```

Enter and confirm a 14–1024 character password. Open the configured local URL and sign in. Create additional authorized accounts through Access control. Continue to [publication](publication.md) for public OAuth-only access.

## Update

Fetch the reviewed product revision and its pinned Core dependency, then run `./scripts/update.sh`. Preserve `private/`, the Compose project name, both volume keys and database filename. The script retains the volumes and publication identity. Sessions are revoked on restart. `docker compose down -v` deletes both volumes.
