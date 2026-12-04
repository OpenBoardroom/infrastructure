"""Tests that the runbooks exist, document every secret, and leak nothing (BR-47)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNBOOKS = ROOT / "docs" / "runbooks"
NAMES = ("setup-database", "move-hosts", "backup-restore", "credentials", "pipeline-by-hand",
         "scheduled-host")  # fmt: skip


def workflow_secrets() -> set[str]:
    found: set[str] = set()
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        found |= set(re.findall(r"secrets\.([A-Z0-9_]+)", workflow.read_text()))
    return found


@pytest.mark.parametrize("name", NAMES)
def test_runbooks_exist(name: str) -> None:
    assert (RUNBOOKS / f"{name}.md").is_file()


def test_every_workflow_secret_is_documented() -> None:
    credentials = (RUNBOOKS / "credentials.md").read_text()
    missing = sorted(s for s in workflow_secrets() if f"`{s}`" not in credentials)
    assert missing == []


def test_workflows_use_secrets() -> None:
    # Guards the test above against a regex that finds nothing.
    assert {"BACKUP_DATABASE_URL", "PULUMI_CONFIG_PASSPHRASE", "DB_HOST"} <= workflow_secrets()


def test_no_host_or_password_in_docs_or_config() -> None:
    files = [*ROOT.glob("docs/**/*.md"), *ROOT.glob("Pulumi*.yaml"), ROOT / "README.md"]
    leaks = [
        f"{path.relative_to(ROOT)}: {match}"
        for path in files
        for match in re.findall(
            r"[a-z0-9-]+\.(?:db\.)?postgresbridge\.com|[a-z0-9.-]+\.crunchybridge\.com"
            r"|password=(?!\.\.\.|…|<)[^\s&'\"`]+|postgres(?:ql)?://[^\s:]+:(?!\.\.\.|…|<|PASSWORD)[^@\s]+@",
            path.read_text(),
        )
    ]
    assert leaks == []


def test_data_load_needs_no_superuser() -> None:
    # Final review: --disable-triggers needs a superuser; obr_owner runs the load.
    assert "--disable-triggers" not in (RUNBOOKS / "setup-database.md").read_text()


def test_secrets_are_environment_secrets() -> None:
    # Final review: only environment secrets wait for the production approval.
    credentials = (RUNBOOKS / "credentials.md").read_text()
    assert "environment secrets" in credentials
    assert "required reviewer" in credentials


def workflow(name: str) -> str:
    return (ROOT / ".github" / "workflows" / name).read_text()


def secrets_of(*names: str) -> set[str]:
    return {s for n in names for s in re.findall(r"secrets\.([A-Z0-9_]+)", workflow(n))}


def test_backups_run_in_their_own_environment() -> None:
    # 2026-12-04: required reviewers apply to every job in an environment, so the
    # nightly backup gets its own unreviewed, main-only environment, and
    # production keeps its review for Pulumi.
    assert "environment: backups" in workflow("backup.yml")
    assert "environment: backups" in workflow("restore-test.yml")
    assert "environment: production" in workflow("pulumi.yml")
    shared = secrets_of("backup.yml", "restore-test.yml") & secrets_of("pulumi.yml")
    assert shared == {"R2_ACCOUNT_ID"}


def test_credentials_document_the_backups_environment() -> None:
    credentials = (RUNBOOKS / "credentials.md").read_text()
    assert "`backups`" in credentials
    assert "Selected branches" in credentials
    assert "verify the cleanest setting" not in credentials


@pytest.mark.parametrize("name", ["credentials", "setup-database"])
def test_backup_token_comes_after_first_apply(name: str) -> None:
    # First run (2026-12-03): the backup bucket the token is scoped to exists only
    # once `pulumi up` creates it, so the first backup ran without credentials.
    assert "after the first `pulumi up`" in (RUNBOOKS / f"{name}.md").read_text()
