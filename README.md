# OpenBoardroom infrastructure

Infrastructure as code, backups, and runbooks for OpenBoardroom: a public platform for reading and discussing proxy materials.

- `db/roles.sql` creates the database roles on any Postgres 17 host.
- Pulumi (Python) manages the Cloudflare resources: the Hyperdrive configuration and the R2 backup bucket.
- GitHub Actions back the database up nightly and test the restore monthly.
- `docs/runbooks/` covers setup, moving hosts, backups, credentials, running the pipeline, and the reader-reports checks after deploy.

Design: `OpenBoardroom/architecture`, `docs/specs/2026-12-01-production-database-design.md` and ADR-0005. Licensed under AGPL-3.0-only.
