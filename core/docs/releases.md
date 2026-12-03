# Core dependency lifecycle

The product Git tree records an exact Core commit as a submodule gitlink. The default branch of Core contains tested revisions. Tags identify versions; Core API changes require a compatible product manifest. Runtime instances never fetch Core or restart themselves.

## Attach to a new product

```sh
printf 'NEON Core repository URL: '
read -r CORE_URL
git submodule add "$CORE_URL" core
git -C core checkout v0.1.0
git add .gitmodules core
git commit -m 'Attach NEON Core'
```

The source ZIP includes a snapshot for offline execution. For a Git checkout, use a real submodule rather than tracking the snapshot as ordinary product files. Clone with `git clone --recurse-submodules` or run `git submodule update --init --recursive` after checkout.

## Update Core in a consumer

```sh
./scripts/sync-core.sh v0.1.0  # or a reviewed newer tag / commit
```

The helper fetches refs, checks out the requested revision, runs Core and product tests, and stages the new gitlink only after success. A failed test restores the previous checkout. Review and commit the staged pointer. Deploy a reviewed product revision using `./scripts/update.sh` on the installation host.

## Automated updates

For GitHub consumers, enable Dependabot version updates with the supplied `gitsubmodule` configuration. It proposes gitlink updates from Core's default branch. The supplied CI runs both suites and browser smoke tests on each PR. Require those checks before merging. On other Git hosts use a scheduled job to invoke `sync-core.sh` and propose a merge request. Keep a single maintained Core repository; product repositories must not contain forks of the shared implementation.

Core and product version numbers are independent. Backward-compatible Core changes retain `API_VERSION`; breaking changes increment it and require coordinated product updates. Schema changes require product-level upgrade and restore tests before deployment. Shared security fixes propagate via the same reviewed dependency updates.
