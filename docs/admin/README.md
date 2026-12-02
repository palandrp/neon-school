# Administrator handbook

This is the installation and operating guide for a new NEON // Operations administrator. It assumes no existing Google OAuth client, Tailscale network, application database or user accounts. Use a dedicated Linux host (or VM) for the first public installation. No developer involvement is needed for the documented steps, but the operator must control the external provider accounts and obtain any approvals they require.

| Read in order | Outcome |
| --- | --- |
| [01 — Deploy and bootstrap](deployment.md) | Healthy local container, private configuration and first admin |
| [02 — Tailscale and Google OAuth](publication.md) | Public HTTPS origin and configured identity provider |
| [03 — User administration](accounts.md) | Authorized Google identities, roles, onboarding and recovery |
| [04 — Acceptance and troubleshooting](acceptance.md) | External verification, fault isolation and safe shutdown |

After installation, the in-app **Help & permissions** is the operator guide and live authorization matrix. For technical configuration, backups and restoration see [Security and operations](../operations.md); for diagnostics see [Diagnostics and support](../diagnostics.md). Developers start at [Developer handoff](../README.md).

## Access boundaries

- The host operator controls Docker, the data volume and private settings; shell access is more powerful than any application role.
- The Google project administrator controls OAuth credentials and audience. The Tailscale network administrator controls Funnel capability and the node's DNS name. One person may hold all these roles, but one role does not confer the others.
- The application Admin authorizes individual accounts and assigns roles. Google authentication does not automatically grant access. Funnel makes the HTTPS endpoint publicly reachable; it is not an application access control.
- The repository is public code, not public data. Never include actual settings, identities, source workbooks, diagnostic exports or snapshots in Git. Use fictional data for initial external testing.

This is a pre-release pilot. Complete the [acceptance checklist](acceptance.md) on the actual host before giving access to real student data. External-provider approval, organizational privacy obligations and security acceptance are not automated by this repository.
