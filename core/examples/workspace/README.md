# NEON // Workspace example

Copy this directory into a new repository outside Core. Attach the Core repository as the `core/` submodule, then run `./scripts/start.sh`. The example has a task table, three roles, and the shared UI, auth, deployment and diagnostics. Create an administrator with `docker compose exec app python -m neon_core.cli user admin@example.test admin --local`. See Core's product integration guide.
