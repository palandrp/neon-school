# Diagnostics and support

See [NEON Core: Diagnostics and support](../core/docs/diagnostics.md) for the shared implementation and operational contract. Operations uses the same runtime, with product-specific diagnostic allowlists in `neon_operations/diagnostic_policy.py`. Existing deployments retain `neon_operations` as their CLI compatibility module, `neon-operations.sqlite3` and the original Compose volume keys.
