# Credentials

Every credential belongs to the organization's accounts and is created by Quinn by hand, one per purpose (ADR-0005). None can create other credentials. Nothing here holds a real value: this repository is public.

**R2 must be activated first** (Cloudflare dashboard → R2 → Purchase R2; the free tier needs a card on file). Until it is, the account's S3 endpoint refuses every connection with "tls: handshake failure", and after activation it took about five minutes to start answering (2026-12-02). Create the state bucket and its API token after activation. Create the backup bucket's token after the first `pulumi up`: Pulumi creates that bucket, and a token can only be scoped to a bucket that exists. Until it's set, the backup fails at the upload with "Unable to locate credentials" (2026-12-03).

## GitHub Actions secrets

Set as **environment secrets** of the `infrastructure` repository's `production` environment, not as org-level or repository secrets: only environment secrets wait for the environment's approval.

**Set up the environment first** (Quinn, repository settings → Environments → `production`): add yourself as a **required reviewer**. Then every run that uses these secrets (a pull request's `pulumi preview`, the `pulumi up` after a merge, each backup and restore test) waits for your approval, so no branch's code gets them unreviewed. For the nightly backup to run unattended, allow the `backup.yml` and `restore-test.yml` runs from `main` to skip review, or approve them as they come **(verify the cleanest setting at setup)**.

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

`db/roles.sql` is safe to rerun: it keeps the roles and only sets new passwords. It takes all four passwords on every run, so rotating one means passing the other three unchanged. Update the rotated role's one consumer straight away; nothing else uses it.

## Accounts

- **Crunchy Bridge:** a team under an org address (`quinn@openboardroom.org`). Add a second owner, or move to a role address, before the handover to the nonprofit.
- **Cloudflare, GitHub:** the organization's accounts.
