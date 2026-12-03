# Diagnostics and support

See [NEON Core: Diagnostics and support](../core/docs/diagnostics.md) for the shared implementation and operational contract. School uses the same runtime, with product-specific diagnostic allowlists in `neon_school/diagnostic_policy.py`. Existing deployments retain `neon_school` as their CLI compatibility module, `neon-school.sqlite3` and the original Compose volume keys.
