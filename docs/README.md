# Developer handoff

NEON // Operations is a local-first school operations application. The swimming module is implemented; other modules are not yet present. This directory describes the current code and its interfaces, not development history. All examples are fictional. The root [README](../README.md) is the operator/deployment entry point. New administrators should use the step-by-step [Administrator handbook](admin/README.md).

| Document | Use it to find |
| --- | --- |
| [Architecture](architecture.md) | Component boundaries, request lifecycle, extension points |
| [Development](development.md) | Local setup, synthetic data, workflow, tests and conventions |
| [Data model and domain](domain.md) | Entities, constraints, dates, billing and attendance semantics |
| [HTTP API](api.md) | Routes, request/response contracts, error and retry handling |
| [Workbook integration](etl.md) | Input schema, identity mapping, merge, validation, import limits |
| [Frontend and help](frontend.md) | View state, form flow, safe rendering, contextual guidance |
| [Diagnostics and support](diagnostics.md) | JSON logging, report capture, protected download, notifications and maintenance |
| [Security and operations](operations.md) | Configuration, roles, trust boundaries, deployment, backup and restore |

Read architecture and development first, then the relevant contract before changing a component. Source code is authoritative; update the matching documentation and tests whenever a contract changes. Do not put real workbooks, customer names, account emails, credentials, dumps or backups in this directory.
