# The `web_report` Role and Its Hyperdrive Config (BR-74/75) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the `web_report` database login, and a second Hyperdrive config that the frontend uses to insert reader reports.

**Architecture:** `db/roles.sql` creates the login with no grants, as for the other roles; the backend migration grants to it. `infra/stack.py` adds a second `HyperdriveConfig` with caching off, and exports its id.

**Tech Stack:** Python with uv, Pulumi (pulumi-cloudflare 6), psql, pytest with Testcontainers.

**Spec:** `architecture/docs/specs/2026-12-10-unchecked-texts-and-reader-reports-design.md` (approved 2026-12-11), *Decided → Infrastructure*, and ADR-0006. Issues: OpenBoardroom/architecture#74 and #75.

## Global Constraints

- **Role name `web_report`:** a login, created with Postgres's defaults (no superuser, no createdb, no createrole), and given no grants here.
- **Hyperdrive config `openboardroom-web-report`:** user `web_report`, with caching disabled. It has the same host, port, database and `direct`-only access rule as `openboardroom-web-ro`.
- **Secret names:** the Pulumi config key is `webReportPassword`, and the GitHub Actions secret is `WEB_REPORT_PASSWORD`. The psql variable is `web_report_password`.
- **Stack output name:** `report_hyperdrive_id`.
- **Rollout order (spec Constraints):**
  1. Quinn sets the GitHub Actions secret `WEB_REPORT_PASSWORD` in the `production` environment.
  2. Quinn reruns `db/roles.sql` on production with `web_report_password`.
  3. Merge; CI's `pulumi up` creates the Hyperdrive config. This ships before the backend migration, which is safe because `web_report` can only connect until the migration grants it anything.
  4. Then the backend migration's grants (backend plan), then the frontend.

## Review Focus

1. **Rerunning `roles.sql`** (to rotate passwords) must not fail now that `web_report` exists, and must rotate its password. Covered by Task 1.
2. **A password with quotes** must be safe for `web_report` too. Covered by Task 1.
3. **Caching must be off on the report config.** A cached `insert` would be wrong, and caching on a write-only role is pointless. Covered by Task 2.
4. **The report config must never use `web_ro`, and the read config must never use `web_report`.** Covered by Task 2.
5. **`tunnel` access** must still raise before creating anything. That's the existing test; it stays green.

---

### Task 1: `roles.sql` creates `web_report`

**Files:**
- Modify: `db/roles.sql` (the usage comment, plus a block like `backup_ro`'s)
- Modify: `tests/test_roles.py`
- Modify: `docs/runbooks/setup-database.md` and `docs/runbooks/credentials.md`. Add the `-v web_report_password=…` variable to every `roles.sql` command shown, a `WEB_REPORT_PASSWORD` row, and a `web_report` row like `web_ro`'s.

- [ ] **Step 1: Write the failing tests.** In `tests/test_roles.py`, make `test_creates_the_four_roles` into `test_creates_the_five_roles`, including `web_report` and its login. Extend `test_rerun_is_idempotent_and_rotates_passwords` and `test_password_with_quotes_is_safe` to cover `web_report`. Add `test_web_report_has_no_privileges`: as `web_report`, `select 1 from pg_tables` works, but `create table x ()` in `public` is refused.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_roles.py -q`. Expected: FAIL, because `web_report` doesn't exist or the variable is undefined.
- [ ] **Step 3: Implement** the `web_report` block in `db/roles.sql`, and update the runbooks.
- [ ] **Step 4: Run them.** `uv run pytest -q`. Expected: all pass. Also `uv run pyright` and `uv run ruff check` are clean, and `tests/test_runbooks.py` passes.
- [ ] **Step 5: Commit:** `[BR-74] NEW: Create the web_report role`.

### Task 2: The report Hyperdrive config

**Files:**
- Modify: `infra/stack.py`:
  - `StackConfig.web_report_password: pulumi.Output[str]`, read by `load_config` with `cfg.require_secret("webReportPassword")`;
  - the constant `REPORT_HYPERDRIVE_NAME = "openboardroom-web-report"`;
  - `StackOutputs.report_hyperdrive_id`.
- Modify: `__main__.py`, to export `report_hyperdrive_id`.
- Modify: `.github/workflows/pulumi.yml`. Set `webReportPassword` from `secrets.WEB_REPORT_PASSWORD` exactly as `webRoPassword` is set.
- Modify: `docs/runbooks/move-hosts.md`. Step 5 also switches `WEB_REPORT_PASSWORD`.
- Test: `tests/test_stack.py`

**Interfaces:**
- Produces: the stack output `report_hyperdrive_id`. The frontend's `wrangler.jsonc` binding `HYPERDRIVE_REPORT` uses it (frontend plan).

- [ ] **Step 1: Write the failing tests:**
  - `test_report_hyperdrive_points_at_the_host_as_web_report`: name `openboardroom-web-report`, origin user `web_report`, the same host, port and database as the read config, and `caching.disabled is True`.
  - Extend `test_outputs_exported` with `report_hyperdrive_id`.
  - `test_workflow_sets_web_report_password`: `pulumi.yml` pipes `WEB_REPORT_PASSWORD` into `pulumi config set --secret webReportPassword`.
  - `test_hyperdrive_points_at_the_host_as_web_ro` additionally asserts the read config's user is still `web_ro`.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_stack.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Use `cloudflare.HyperdriveConfigCachingArgs(disabled=True)` **(verify the argument name against pulumi-cloudflare 6)**.
- [ ] **Step 4: Run them.** `uv run pytest -q`, `uv run pyright`, and `uv run ruff check`. Expected: all clean. `pulumi preview` runs in CI on the PR, after Quinn's approval.
- [ ] **Step 5: Commit:** `[BR-74] NEW: Add the report Hyperdrive config`.

## Before merging (Quinn, by hand)

1. Generate a password, and set the GitHub Actions secret `WEB_REPORT_PASSWORD` in the `production` environment.
2. Rerun `db/roles.sql` on production as the admin, with every password variable, including the new `web_report_password`.
3. Merge. After your approval, CI's `pulumi up` creates the config. Record `report_hyperdrive_id` in the frontend PR.
4. Then the backend migration's grants (backend plan), then the frontend.
