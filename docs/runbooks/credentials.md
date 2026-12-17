# Credentials

Every credential belongs to the organization's accounts and is created by Quinn by hand, one per purpose (ADR-0005). None can create other credentials. Nothing here holds a real value: this repository is public.

**R2 must be activated first** (Cloudflare dashboard → R2 → Purchase R2; the free tier needs a card on file). Until it is, the account's S3 endpoint refuses every connection with "tls: handshake failure", and after activation it took about five minutes to start answering (2026-12-02). Create the state bucket and its API token after activation. Create the backup bucket's token after the first `pulumi up`: Pulumi creates that bucket, and a token can only be scoped to a bucket that exists. Until it's set, the backup fails at the upload with "Unable to locate credentials" (2026-12-03).

## GitHub Actions secrets

Set as **environment secrets** of the `infrastructure` repository, not as org-level or repository secrets: only environment secrets are guarded by an environment's rules. A required reviewer applies to every job that uses its environment, so the scheduled backups have an environment of their own (2026-12-04). Set up both environments before adding secrets (Quinn, repository settings → Environments):

| Environment | Rules | Secrets | Used by |
|---|---|---|---|
| `production` | You as a **required reviewer**. Every run waits for your approval (a pull request's `pulumi preview`, the `pulumi up` after a merge), so no branch's code gets these secrets unreviewed | `CLOUDFLARE_API_TOKEN`, `R2_ACCOUNT_ID`, `R2_STATE_ACCESS_KEY_ID`, `R2_STATE_SECRET_ACCESS_KEY`, `PULUMI_CONFIG_PASSPHRASE`, `DB_HOST`, `WEB_RO_PASSWORD`, `WEB_REPORT_PASSWORD` | `pulumi.yml` |
| `backups` | No reviewer, so the nightly backup and monthly restore test run unattended. **Deployment branches: Selected branches, `main` only**, so only code merged to `main` gets these secrets | `BACKUP_DATABASE_URL`, `R2_BACKUP_ACCESS_KEY_ID`, `R2_BACKUP_SECRET_ACCESS_KEY`, `R2_ACCOUNT_ID` | `backup.yml`, `restore-test.yml` |

The `main`-only rule is only as strong as `main` itself: protect it with a ruleset that requires a pull request and blocks force pushes and deletion. Without review, `backups` exposes read-only database access and the backup bucket to whatever is on `main`, and nothing more.

| Secret | What it is | Scope | Used by | Rotate |
|---|---|---|---|---|
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token for Pulumi | Account: Hyperdrive Edit, Workers R2 Storage Edit, on the org's account only | `pulumi.yml` | Create a new token, update the secret, run `pulumi preview` on a PR, then delete the old token |
| `R2_ACCOUNT_ID` | The org's Cloudflare account ID (not secret, kept with the others) | — | all three workflows (set in both environments) | Only if the account changes |
| `R2_STATE_ACCESS_KEY_ID`, `R2_STATE_SECRET_ACCESS_KEY` | R2 S3 credentials for Pulumi's state | Object Read & Write on bucket `openboardroom-pulumi-state` only | `pulumi.yml` | Create a new R2 API token for that bucket, update both secrets, delete the old token |
| `PULUMI_CONFIG_PASSPHRASE` | Encrypts Pulumi's secret config in the state | — | `pulumi.yml` | `pulumi stack change-secrets-provider` with the new passphrase from a trusted machine, then update the secret. Losing it means re-setting the secret config, not losing resources |
| `DB_HOST` | The database host name | — | `pulumi.yml` (Hyperdrive's origin) | Changes only when moving hosts (`move-hosts.md`) |
| `WEB_RO_PASSWORD` | `web_ro`'s password | — | `pulumi.yml` (Hyperdrive) | Rerun `db/roles.sql` with a new password, update the secret, rerun `pulumi.yml` on `main`. Hyperdrive reconnects with the new password |
| `WEB_REPORT_PASSWORD` | `web_report`'s password | — | `pulumi.yml` (Hyperdrive) | Rerun `db/roles.sql` with a new password, update the secret, rerun `pulumi.yml` on `main`. Hyperdrive reconnects with the new password |
| `BACKUP_DATABASE_URL` | `postgres://backup_ro:<password>@<host>:5432/openboardroom?sslmode=require` | read-only | `backup.yml` | Rerun `db/roles.sql` with a new `backup_ro` password, update the secret |
| `R2_BACKUP_ACCESS_KEY_ID`, `R2_BACKUP_SECRET_ACCESS_KEY` | R2 S3 credentials for backups | Object Read & Write on bucket `openboardroom-db-backups` only | `backup.yml`, `restore-test.yml` | Create a new R2 API token for that bucket, update both secrets, delete the old token |

## Database passwords

| Role | Where it lives | Rotate |
|---|---|---|
| host admin (Crunchy Bridge's) | The Crunchy Bridge dashboard only; used only to run `db/roles.sql` | In the dashboard |
| `obr_owner` | Quinn's password manager; the laptop's `DATABASE_URL` for dbmate | Rerun `db/roles.sql` |
| `pipeline_rw` | Quinn's password manager; the laptop's `OBR_DATABASE_URL` | Rerun `db/roles.sql`, update the laptop's `.env` |
| `web_ro` | `WEB_RO_PASSWORD`, and Hyperdrive | As above |
| `web_report` | `WEB_REPORT_PASSWORD`, and Hyperdrive | As above |
| `backup_ro` | `BACKUP_DATABASE_URL` | As above |

`db/roles.sql` is safe to rerun: it keeps the roles and only sets new passwords. It takes all five passwords on every run, so rotating one means passing the other four unchanged. Update the rotated role's one consumer straight away; nothing else uses it.

It refuses to run if any password is empty, before changing any role. Postgres treats an empty password as "no password": on 2026-12-17 a rerun to add `web_report` cleared `web_ro`'s password, likely from an unset shell variable. Hyperdrive's open connections kept working and every new one failed, so most pages that read item texts showed "unavailable".

**To set one role's password without the script**, connect as the host admin and use psql's prompt. It hashes the password on your machine and never echoes it:

```
psql "$ADMIN_URL" -c '\password web_ro'
```

Enter the value its consumer already holds (`WEB_RO_PASSWORD` for `web_ro`), so nothing else changes. If you no longer have that value, set a new one, update the secret, then rerun `pulumi.yml` on `main`.

To check which roles have a password, run as the host admin (`pg_authid` needs a superuser; Crunchy Bridge's `postgres` role is one **(verify)**):

```sql
select rolname, rolpassword is not null as has_password
from pg_authid
where rolname in ('obr_owner', 'pipeline_rw', 'web_ro', 'web_report', 'backup_ro')
order by rolname;
```

## Accounts

- **Crunchy Bridge:** a team under an org address (`quinn@openboardroom.org`). Add a second owner, or move to a role address, before the handover to the nonprofit.
- **Cloudflare, GitHub:** the organization's accounts.
