# Move the database to another host

The host is a replaceable part (ADR-0005). The same steps move it to another managed cloud, to a home server, or back.

## Steps

1. **Provision** Postgres 17 on the new host, and run [`db/roles.sql`](../../db/roles.sql) as its admin.
2. **Migrate** the schema as `obr_owner` with the backend's dbmate (`setup-database.md` step 3).
3. **Load the data.** Pause the pipeline, then load data only, as in `setup-database.md` step 4, from the old host (or from the latest backup: `pg_restore --data-only`). Step 2 already made the schema and its grants. (A full restore with no dbmate, as in `backup-restore.md`, is the alternative; don't combine the two.)
4. **Compare** every table's count against the counts saved with that backup (`python -m infra.backup compare`).
5. **Switch the secrets:** `DB_HOST`, `WEB_RO_PASSWORD` and `WEB_REPORT_PASSWORD`, then rerun `pulumi.yml` on `main` (Hyperdrive's origin); `BACKUP_DATABASE_URL`; the laptop's `.env`.
6. **Verify** `https://openboardroom.org/healthz/db` prints `ok`.
7. **Keep the old host read-only for a week** as the fallback: `alter role pipeline_rw nologin` on it. Then delete it.

## A home server (the `tunnel` path)

A host with no public address, such as a box at home, is reached through a Cloudflare Tunnel, never through an open port:

- Run `cloudflared` beside Postgres (Compose), with a tunnel to a hostname under the org's domain.
- Protect it with Cloudflare Access and a service token for Hyperdrive.
- Set Pulumi config `access: tunnel` and add the Access client credentials to Hyperdrive's origin (`access_client_id`, `access_client_secret`). This path is designed but not built: `infra/stack.py` refuses `tunnel` until it is.

The handbook forbids user personal data on home hardware, so a home primary is for Phase 1 only.

## A hybrid

Postgres's built-in logical replication can keep a second copy on another host: a home replica of the cloud primary, or a cloud standby of a home primary. It needs `wal_level = logical` on the primary (a host setting), a replication role, the same schema on both (migrate both with dbmate), and a publication and subscription. Nothing in the design depends on a provider, so this stays open. It isn't built.
