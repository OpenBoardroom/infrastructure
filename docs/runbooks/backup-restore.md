# Backups and restores

- **Nightly** (`backup.yml`, 07:17 UTC): `pg_dump -Fc --exclude-extension="*"` as `backup_ro`, run in the `postgres:17` image, uploaded to `s3://openboardroom-db-backups/daily/YYYY-MM-DD.dump` with each table's count in `YYYY-MM-DD.counts.json`. The run fails if the upload is empty.
- **Retention:** 30 days, by the bucket's lifecycle rule (Pulumi).
- **Monthly** (`restore-test.yml`, the 3rd at 08:23 UTC): restores the latest dump into the stock `postgres:17` image and compares every table's count. A pass proves the data can leave the provider.

## Restore after a loss

1. Download the dump and its counts from R2 (the Cloudflare dashboard, or `aws s3 cp` with R2's endpoint).
2. On the target host, with the roles created (`db/roles.sql`) and nothing else: `pg_restore --no-owner --exit-on-error -d "$OWNER_URL" backup.dump`. The dump carries the schema, the data, and dbmate's migration table, but no extensions: the host installs its own (Crunchy Bridge's `pgaudit`), and our schema uses none. Don't run dbmate first. If a migration ever adds an extension, the monthly restore test fails until the backup includes it.
3. Compare counts: `uv run python -m infra.backup compare backup.counts.json "$OWNER_URL"`.
4. Point the secrets at the host if it changed ([move-hosts.md](move-hosts.md) step 5).

The laptop's development database has its own backup steps in the backend README ("Pausing and resuming local development").
