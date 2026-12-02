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
