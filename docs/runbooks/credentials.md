# Credentials

Every credential belongs to the organization's accounts and is created by Quinn by hand, one per purpose (ADR-0005). None can create other credentials. Nothing here holds a real value: this repository is public.

## GitHub Actions secrets

Set as org-level secrets in `OpenBoardroom`, available to the `infrastructure` repository's `production` environment.

| Secret | What it is | Scope | Used by | Rotate |
|---|---|---|---|---|
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token for Pulumi | Account: Hyperdrive Edit, Workers R2 Storage Edit, on the org's account only | `pulumi.yml` | Create a new token, update the secret, run `pulumi preview` on a PR, then delete the old token |
| `R2_ACCOUNT_ID` | The org's Cloudflare account ID (not secret, kept with the others) | — | all three workflows | Only if the account changes |
| `R2_STATE_ACCESS_KEY_ID`, `R2_STATE_SECRET_ACCESS_KEY` | R2 S3 credentials for Pulumi's state | Object Read & Write on bucket `openboardroom-pulumi-state` only | `pulumi.yml` | Create a new R2 API token for that bucket, update both secrets, delete the old token |
| `PULUMI_CONFIG_PASSPHRASE` | Encrypts Pulumi's secret config in the state | — | `pulumi.yml` | `pulumi stack change-secrets-provider` with the new passphrase from a trusted machine, then update the secret. Losing it means re-setting the secret config, not losing resources |
| `DB_HOST` | The database host name | — | `pulumi.yml` (Hyperdrive's origin) | Changes only when moving hosts (`move-hosts.md`) |
| `WEB_RO_PASSWORD` | `web_ro`'s password | — | `pulumi.yml` (Hyperdrive) | Rerun `db/roles.sql` with a new password, update the secret, rerun `pulumi.yml` on `main`. Hyperdrive reconnects with the new password |
| `BACKUP_DATABASE_URL` | `postgres://backup_ro:<password>@<host>:5432/openboardroom?sslmode=require` | read-only | `backup.yml` | Rerun `db/roles.sql` with a new `backup_ro` password, update the secret |
| `R2_BACKUP_ACCESS_KEY_ID`, `R2_BACKUP_SECRET_ACCESS_KEY` | R2 S3 credentials for backups | Object Read & Write on bucket `openboardroom-db-backups` only | `backup.yml`, `restore-test.yml` | Create a new R2 API token for that bucket, update both secrets, delete the old token |

## Database passwords

| Role | Where it lives | Rotate |
|---|---|---|
| host admin (Crunchy Bridge's) | The Crunchy Bridge dashboard only; used only to run `db/roles.sql` | In the dashboard |
| `obr_owner` | Quinn's password manager; the laptop's `DATABASE_URL` for dbmate | Rerun `db/roles.sql` |
| `pipeline_rw` | Quinn's password manager; the laptop's `OBR_DATABASE_URL` | Rerun `db/roles.sql`, update the laptop's `.env` |
| `web_ro` | `WEB_RO_PASSWORD`, and Hyperdrive | As above |
| `backup_ro` | `BACKUP_DATABASE_URL` | As above |

`db/roles.sql` is safe to rerun: it keeps the roles and only sets new passwords. Rotate one role at a time and update its one consumer straight away; nothing else uses it.

## Accounts

- **Crunchy Bridge:** a team under an org address (`quinn@openboardroom.org`). Add a second owner, or move to a role address, before the handover to the nonprofit.
- **Cloudflare, GitHub:** the organization's accounts.
