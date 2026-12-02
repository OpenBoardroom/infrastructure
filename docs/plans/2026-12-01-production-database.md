# Production Database: Infrastructure (BR-47) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the infrastructure repository. It provides:
- portable role setup for any Postgres 17 host
- Pulumi for Hyperdrive and the R2 backup bucket
- nightly backups and a restore test in GitHub Actions
- runbooks for setup, moving hosts, backups, credentials, and running the pipeline

**Architecture:**
- **The database host (Crunchy Bridge) is provisioned by hand,** following a runbook. `db/roles.sql` makes it usable.
- **Pulumi (Python) manages only Cloudflare resources.** State lives in an org-owned R2 bucket, and secrets use a passphrase provider.
- **Backups are plain `pg_dump` files.** The restore test proves them on the stock `postgres:17` image.

**Tech Stack:**
- Python 3.13 and uv
- Pulumi with `pulumi-cloudflare`
- psycopg 3
- pytest with Testcontainers, ruff, pyright strict
- GitHub Actions, the AWS CLI for R2's S3 API, gitleaks, lefthook

**Spec:** `architecture/docs/specs/2026-12-01-production-database-design.md` (approved 2026-12-01); ADR-0005. Sibling plans: `backend/docs/plans/2026-12-01-production-database.md` (its `backup_ro` grant comes first) and `frontend/docs/plans/2026-12-01-database-connection.md` (needs this plan's Hyperdrive ID).

## Global Constraints

- **Plain Postgres 17.**
  - No provider features.
  - The host appears only in secrets and Pulumi config.
  - Every URL uses `sslmode=require`.
- **Roles:** `obr_owner` (owns the schema), `pipeline_rw`, `web_ro` and `backup_ro`. All are login roles with no superuser, `createdb` or `createrole`. The host's admin role runs only `roles.sql`.
- **`database.access`:** `direct` (built) or `tunnel` (documented, not built: Pulumi fails with a pointer to the runbook).
- **Credentials:**
  - Quinn creates every token by hand, one per purpose, and none can create tokens.
  - They're held as org Actions secrets or Pulumi encrypted config.
  - `pulumi up` runs only from CI on `main`.
- **Backups:** nightly, kept 30 days in R2. The restore test runs monthly on `postgres:17`.
- **This repo is public.** No secret, host name or password is ever committed. gitleaks runs in pre-commit and CI.
- **Commits:** `[BR-47] TYPE: message`, on `task/BR-47`. The repo's first commit, on `main`, is the bootstrap in Task 0.

## Review Focus

1. **`roles.sql` run on a host where some roles already exist** (a re-run, or a host moved to): it succeeds, and updates passwords rather than failing. Test in Task 2.
2. **A password containing a quote or a backslash:** passed through psql variables, it never breaks or injects SQL. Test in Task 2.
3. **`database.access = "tunnel"`:** Pulumi fails with a message naming the move-hosts runbook, rather than half-building. Test in Task 3.
4. **A backup that ran but uploaded nothing,** or a restore whose counts differ: the workflow fails, naming the table. Test in Task 4.
5. **A secret used by a workflow but missing from the credentials runbook:** a test fails, naming it. Test in Task 5.

---

### Task 0: Bootstrap `main` (needs Quinn's go-ahead to push)

- [ ] **Step 1:** On `main`, commit:
  - `README.md` (one paragraph from the repo description)
  - `LICENSE` (AGPL-3.0-only, copied from `backend/LICENSE`)
  - `.gitignore` (Python, `.venv`, `.pulumi`, `*.dump`, `.env*` except `.env.example`)

  Commit message: `[BR-47] NEW: start the infrastructure repository`.
- [ ] **Step 2:** Ask Quinn to push `main`, since it's the repo's first commit. Then `git switch -c task/BR-47`.

### Task 1: Project scaffold and CI

**Files:**
- Create:
  - `pyproject.toml`
  - `CLAUDE.md` (from `architecture/templates/CLAUDE.md`, filled in for this repo)
  - `.claude/settings.json` (copied from `architecture/templates/claude-settings.json`, unchanged)
  - `lefthook.yml` (as the backend's)
  - `.github/workflows/ci.yml` (gitleaks history scan, ruff check and format, pyright, pytest)
  - `infra/__init__.py`
- Test: `tests/test_scaffold.py`

- [ ] **Step 1: Write the failing test.** `test_claude_settings_match_template`: the file equals `../architecture/templates/claude-settings.json` when that sibling exists; otherwise skip.
- [ ] **Step 2: Run it.** Expected: FAIL (missing file).
- [ ] **Step 3: Create the scaffold.**
  - `pyproject.toml`: project `openboardroom-infrastructure`, `requires-python >=3.13`, license AGPL-3.0-only, ruff line length 100 and pyright strict as the backend's.
  - Dependencies: `pulumi`, `pulumi-cloudflare`, `psycopg[binary]`, `boto3`.
  - Dev dependencies: `pytest`, `testcontainers[postgres]`, `ruff`, `pyright`.
- [ ] **Step 4: Run** `uv sync && uv run pytest -q && uv run ruff check && uv run pyright`. Expected: PASS.
- [ ] **Step 5: Commit** `[BR-47] NEW: scaffold the infrastructure repo with CI`.

### Task 2: Portable roles (`db/roles.sql`)

**Files:**
- Create: `db/roles.sql`
- Test: `tests/test_roles.py`, against a Testcontainers `postgres:17` running the script with `psql -v`

**Interfaces:**
- **Produces:** `db/roles.sql`, run as `psql "$ADMIN_URL" -v ON_ERROR_STOP=1 -v db=openboardroom -v obr_owner_password=… -v pipeline_rw_password=… -v web_ro_password=… -v backup_ro_password=… -f db/roles.sql`.
- **Effect:**
  - Creates or alters the four roles, with LOGIN and the given password.
  - Makes `obr_owner` own the database and schema `public`.
  - Revokes `create` on schema `public` from `PUBLIC`.

- [ ] **Step 1: Write the failing tests:**
  - `test_creates_the_four_roles`: `pg_roles` has all four, with `rolcanlogin` and without `rolsuper`, `rolcreatedb` or `rolcreaterole`.
  - `test_owner_owns_database_and_schema`
  - `test_rerun_is_idempotent` (Review Focus 1): run twice, with new passwords the second time. Both exit 0, and login works with the new password.
  - `test_password_with_quotes_is_safe` (Review Focus 2): the password `it's a "test" \ value;` logs in, and no other statement runs.
  - `test_each_role_logs_in`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write `roles.sql`.**
  - Use psql variables with `:'name'` quoting only.
  - Create each role with a `do` block, or with `\if` on a `select exists(...) \gset`, then `alter role … password :'…'`.
  - Use `alter database :"db" owner to obr_owner` and `alter schema public owner to obr_owner`.
- [ ] **Step 4: Run** `uv run pytest -q tests/test_roles.py`. Expected: PASS.
- [ ] **Step 5: Commit** `[BR-47] NEW: create the database roles portably on any Postgres 17`.

### Task 3: Pulumi stack (Hyperdrive and the R2 backup bucket)

**Files:**
- Create:
  - `Pulumi.yaml` (project `openboardroom`, runtime python with uv)
  - `Pulumi.production.yaml` (non-secret config only: `database.access: direct`, `database.port: 5432`, `database.name: openboardroom`, `backup.retention_days: 30`)
  - `__main__.py` (it only calls `infra.stack.build`)
  - `infra/stack.py`
- Test: `tests/test_stack.py`, with `pulumi.runtime.set_mocks`

**Interfaces:**
- **Produces:**
  - `infra.stack.build(cfg: StackConfig) -> StackOutputs`
  - `StackConfig(account_id: str, access: Literal["direct","tunnel"], host: str, port: int, database: str, web_ro_user: str, web_ro_password: pulumi.Output[str], retention_days: int)`
  - `load_config() -> StackConfig`, reading `cloudflare:accountId` and the config keys `database.host` (secret) and `database.web_ro_password` (secret)
  - Exported outputs `hyperdrive_id` and `backup_bucket`, the name `openboardroom-db-backups`
- **Resources:**
  - `cloudflare.HyperdriveConfig` named `openboardroom-web-ro`: origin `{scheme: "postgres", host, port, database, user: "web_ro", password}`, caching left at its defaults.
  - `cloudflare.R2Bucket`, plus its lifecycle rule deleting objects after `retention_days` days.
  - The resource names follow the installed `pulumi-cloudflare` major version's API **(verify against its docs)**.

- [ ] **Step 1: Write the failing tests:**
  - `test_hyperdrive_points_at_the_host_as_web_ro`: the mocked resource inputs have `origin.user == "web_ro"`, the given host and port, and `scheme == "postgres"`. The password is marked secret.
  - `test_backup_bucket_expires_after_retention`: the lifecycle rule's age is 30.
  - `test_tunnel_access_is_not_built` (Review Focus 3): `build(cfg with access="tunnel")` raises `ValueError` whose message contains `docs/runbooks/move-hosts.md`.
  - `test_outputs_exported`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `infra/stack.py`.**
- [ ] **Step 4: Run** `uv run pytest -q`, `uv run pyright`. Expected: PASS.
- [ ] **Step 5: Commit** `[BR-47] NEW: define Hyperdrive and the backup bucket in Pulumi`.

### Task 4: Backups and the restore test

**Files:**
- Create:
  - `infra/backup.py`
  - `.github/workflows/backup.yml` (cron `17 7 * * *` UTC, plus `workflow_dispatch`)
  - `.github/workflows/restore-test.yml` (cron `23 8 3 * *`, plus `workflow_dispatch`, with a `postgres:17` service)
  - `.github/workflows/pulumi.yml`: `pulumi preview` on PRs from this repo, `pulumi up` on push to `main`, in a GitHub environment `production`. It logs in to the R2 state backend `s3://openboardroom-pulumi-state?endpoint=…&region=auto`.
- Test: `tests/test_backup.py`

**Interfaces:**
- **Produces:**
  - `dump_key(day: date) -> str`, which gives `daily/YYYY-MM-DD.dump`, with counts at `daily/YYYY-MM-DD.counts.json`
  - `table_counts(conn) -> dict[str, int]`: exact `count(*)` for every table in `public`
  - `compare_counts(expected: dict[str,int], actual: dict[str,int]) -> list[str]`: one message per table missing or different, as `"{table}: expected {n}, restored {m}"`
  - A CLI, `python -m infra.backup {counts|compare} …`, which the workflows call
- **Secrets the workflows use:**
  - `BACKUP_DATABASE_URL` (`backup_ro`)
  - `R2_BACKUP_ACCESS_KEY_ID`, `R2_BACKUP_SECRET_ACCESS_KEY`, `R2_ACCOUNT_ID`
  - `CLOUDFLARE_API_TOKEN` (Pulumi's)
  - `PULUMI_CONFIG_PASSPHRASE`
  - `R2_STATE_ACCESS_KEY_ID`, `R2_STATE_SECRET_ACCESS_KEY`

- [ ] **Step 1: Write the failing tests:**
  - `test_dump_key`
  - `test_compare_counts_names_differences` (Review Focus 4): `{"a": 3, "b": 1}` against `{"a": 3, "b": 2}` gives `["b: expected 1, restored 2"]`, and a missing table gives `"c: expected 4, restored missing"`.
  - `test_round_trip`: Testcontainers `postgres:17`.
    1. Create two tables with rows.
    2. `pg_dump -Fc`, then restore into a second database.
    3. Compare `table_counts`. The result is `[]`.
  - `test_backup_workflow_fails_on_empty_upload`: `backup.yml` contains a step that checks the uploaded object's size is above 0, with `aws s3api head-object` and a test on `ContentLength`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `infra/backup.py` and the three workflows.**
  - Upload with `aws s3 cp --endpoint-url https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com`.
  - The restore test downloads the latest dump and its counts, runs `pg_restore --no-owner --no-privileges` into the service database, and fails on any `compare_counts` message.
- [ ] **Step 4: Run** `uv run pytest -q`, plus `actionlint` if available. Expected: PASS.
- [ ] **Step 5: Commit** `[BR-47] NEW: back up nightly to R2 and test the restore monthly`.

### Task 5: Runbooks

**Files:**
- Create, under `docs/runbooks/`:
  - `setup-database.md`: Crunchy Bridge sign-up under the org email; a Postgres 17 cluster on the smallest plan in a US East region; then `roles.sql`, the backend's dbmate migrations, and the data carry-over (the spec's five steps)
  - `move-hosts.md`: the spec's seven steps, the `tunnel` path, and the hybrid note
  - `backup-restore.md`
  - `credentials.md`: one row per secret, with where it lives, who creates it, its scope, and how to rotate it without downtime
  - `pipeline-by-hand.md`: the season's stages in order, with which are paid and their recent costs from `05-cost-tracking.md`
  - `scheduled-host.md`
- Test: `tests/test_runbooks.py`

- [ ] **Step 1: Write the failing tests:**
  - `test_every_workflow_secret_is_documented` (Review Focus 5): every `secrets.NAME` in `.github/workflows/*.yml` appears in `credentials.md`.
  - `test_runbooks_exist`
  - `test_no_host_or_password_in_docs`: no `*.crunchybridge.com` host and no `password=` with a value in `docs/` or the config files.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the runbooks.**
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `[BR-47] NEW: add runbooks for setup, moving hosts, backups, credentials and the pipeline`.

### Task 6: First run with Quinn (outward; each step needs his go-ahead)

- [ ] **Quinn creates**, following `credentials.md`:
  - the R2 buckets `openboardroom-pulumi-state` and `openboardroom-db-backups`, or lets Pulumi create the second
  - the R2 access keys
  - the Cloudflare API token for Pulumi
  - the passphrase
  - the Crunchy Bridge cluster

  Then he adds the Actions secrets.
- [ ] **With Quinn's go-ahead,** run `setup-database.md` from the laptop: roles, migrations (after the backend's `backup_ro` migration merges), data carry-over, row-count comparison. Record the counts in the PR.
- [ ] **Quinn merges the PR.** CI runs `pulumi up`. Record `hyperdrive_id` for the frontend plan.
- [ ] **Trigger `backup.yml` and `restore-test.yml`** once by `workflow_dispatch`. Both are green.
