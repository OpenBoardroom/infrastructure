# infrastructure: OpenBoardroom

Infrastructure as code, backups, and runbooks: the portable database roles (`db/roles.sql`), the Cloudflare resources (Pulumi in Python), the nightly backup and monthly restore test (GitHub Actions), and the runbooks in `docs/runbooks/`. Design: `architecture/docs/specs/2026-12-01-production-database-design.md` and ADR-0005.

## Rules that always apply

- Ask Quinn before any write to GitHub (issues, comments, labels, board, pushes, PRs). Commit locally freely. Never merge, force-push, deploy, or change settings.
- Commits: `[BR-N] TYPE: message` (TYPE: NEW, UPDATE, FIX, REVERT). Branches: `task/BR-N`, `bug/BR-N`. Issues live in `OpenBoardroom/architecture`; close them with `Closes OpenBoardroom/architecture#N`.
- Workflow: issue → spec (in `architecture/docs/specs/`) → plan (in this repo's `docs/plans/`) → test-first implementation → review → PR; Quinn merges.
- Never read `.env*` files or commit secrets.
- Full rules: @../architecture/docs/handbook.md
- If that import didn't load (this repo was cloned without `../architecture`), read https://github.com/OpenBoardroom/architecture/blob/main/docs/handbook.md before acting.

## Commands

- `uv sync`, then `uv run pytest -q`, `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`. Tests that need Postgres start a `postgres:17` container through Testcontainers (Docker must be running).
- Never run `pulumi up` or `pulumi destroy`. `pulumi up` runs only in CI after Quinn merges. `pulumi preview` needs the state backend's credentials, which only CI holds.

## Style

- Python 3.13 and uv; ruff (line length 100, Google docstrings); pyright strict.
- The database host is never named in code or config committed here: it lives in secrets and Pulumi encrypted config.

## Contracts with other repos

- **backend:** its migrations grant to the roles `db/roles.sql` creates (`obr_owner`, `pipeline_rw`, `web_ro`, `backup_ro`, `web_report`: the website's insert-only login for reader reports; the backend migration grants it INSERT on four columns of `reader_reports`). A new role or a renamed one changes both repos, producer (this repo) first.
- **frontend:** reads the Pulumi output `hyperdrive_id` into `wrangler.jsonc`.

## Pitfalls

- This repository is public. A host name, password, or token in a commit is a leak: gitleaks runs in pre-commit and CI, and nothing in `docs/` may carry a real value.
- Keep the database portable: no provider-only features, extensions, or provider resources in Pulumi (ADR-0005).
