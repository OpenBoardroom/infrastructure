# Set up the production database

The first run of [move-hosts.md](move-hosts.md): from the development database on the laptop to Crunchy Bridge. Each step that writes to production needs Quinn's go-ahead.

## 1. Provision the host (Quinn, in the Crunchy Bridge dashboard)

- A cluster on the smallest plan (Hobby), **Postgres 17**, in a US East region.
- Create the database `openboardroom` if the cluster doesn't make one by that name.
- Keep the admin connection URL in the password manager. It's used only for step 2.

## 2. Create the roles

Choose five passwords and keep them in the password manager. From the laptop, with the admin URL in `ADMIN_URL` (never typed into a file in a repository):

```sh
psql "$ADMIN_URL" -v ON_ERROR_STOP=1 -v db=openboardroom \
  -v obr_owner_password=… -v pipeline_rw_password=… \
  -v web_ro_password=… -v web_report_password=… \
  -v backup_ro_password=… -f db/roles.sql
```

If the host's admin can't change the database's owner, it needs membership in `obr_owner` first (`grant obr_owner to <admin>`) **(verify on Crunchy Bridge)**.

## 3. Apply the schema as `obr_owner`

From `backend`, with the owner's URL (`sslmode=require`):

```sh
DATABASE_URL="postgres://obr_owner:…@<host>:5432/openboardroom?sslmode=require" dbmate --no-dump-schema up
```

Always migrate as `obr_owner`: the backup role's grant on future tables follows the role that runs the migration.

## 4. Load today's data

From the development database, data only, in one transaction:

```sh
cd backend
docker compose exec -T postgres pg_dump -U obr_owner --data-only --exclude-table=schema_migrations -Fc openboardroom > /tmp/data.dump
docker run --rm -i -e PGURL="postgres://obr_owner:…@<host>:5432/openboardroom?sslmode=require" postgres:17 \
  sh -c 'pg_restore --data-only --no-owner --single-transaction --exit-on-error -d "$PGURL"' < /tmp/data.dump
```

`pg_dump` writes data-only output in foreign-key order, so the load needs no superuser and no trigger tricks. Identity sequences come across with the data. Both databases must be at the same migration version: compare `select max(version) from schema_migrations` on each first.

## 5. Compare and switch

1. Compare every table's count: run `python -m infra.backup counts` against both databases and diff the two files. Record the counts in the PR.
2. As `web_ro`, check `select count(*) from published_disclosure_findings` returns 70, and that `select 1 from ballot_items` is refused.
3. Point the laptop's `.env` at production (`OBR_DATABASE_URL` as `pipeline_rw`). Keep the development database for development and tests.
4. Create the Pulumi stack once, from the laptop, with the state bucket's credentials and the passphrase in the environment:
   - `pulumi login "s3://openboardroom-pulumi-state?endpoint=<account>.r2.cloudflarestorage.com&region=auto&use_path_style=true"`. Path style is required: R2's certificate covers `<account>.r2.cloudflarestorage.com` but not a bucket subdomain of it, and without `use_path_style=true` the login fails with "tls: handshake failure".
   - `pulumi stack init production --secrets-provider passphrase`. `passphrase` names the provider; the passphrase itself comes from `PULUMI_CONFIG_PASSPHRASE`, so export the stored one first or Pulumi prompts for a different one. Check it with a throwaway `pulumi config set --secret passphrase_check ok`, `get`, then `rm`. Commit the `encryptionsalt` line it adds to `Pulumi.production.yaml` (not a secret). CI never creates the stack.
5. Set up the `production` and `backups` environments and their secrets ([credentials.md](credentials.md)), then merge: CI runs `pulumi up` after your approval. Leave the backup secrets for now: create the R2 token for `openboardroom-db-backups` after the first `pulumi up` (that run creates the bucket), then set `R2_BACKUP_ACCESS_KEY_ID` and `R2_BACKUP_SECRET_ACCESS_KEY`. Then run `backup.yml` and, once it's green, `restore-test.yml` by hand.
