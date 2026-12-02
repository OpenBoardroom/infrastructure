"""Tests for the repository scaffold (BR-47)."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT.parent / "architecture" / "templates" / "claude-settings.json"


def test_claude_settings_match_template() -> None:
    if not TEMPLATE.is_file():
        pytest.skip("../architecture isn't cloned beside this repo")
    ours = json.loads((ROOT / ".claude" / "settings.json").read_text())
    assert ours == json.loads(TEMPLATE.read_text())


def test_claude_md_has_no_template_placeholders() -> None:
    assert "{{" not in (ROOT / "CLAUDE.md").read_text()


def test_python_is_pinned_for_ci() -> None:
    # Pulumi's test mocks fail on Python 3.14 (no default event loop); CI took 3.14.
    assert (ROOT / ".python-version").read_text().strip() == "3.13"


def test_pulumi_action_only_installs_the_cli() -> None:
    # pulumi/actions accepts only up, update, refresh, destroy, preview or output as
    # `command`; without one it installs the CLI, which is all this step needs.
    workflow = (ROOT / ".github" / "workflows" / "pulumi.yml").read_text()
    assert "command:" not in workflow


def test_pulumi_waits_for_setup_on_prs_but_not_on_main() -> None:
    # Until the production environment's secrets exist, a PR's preview is skipped
    # with a notice; an apply on main without them fails loudly.
    workflow = (ROOT / ".github" / "workflows" / "pulumi.yml").read_text()
    assert "id: ready" in workflow
    assert "steps.ready.outputs.ok == 'true'" in workflow
    assert "::notice::" in workflow and "::error::" in workflow


def test_stack_salt_is_committed() -> None:
    # CI only selects the stack; it decrypts with this salt and the passphrase.
    assert "encryptionsalt: v1:" in (ROOT / "Pulumi.production.yaml").read_text()


def test_r2_state_backend_uses_path_style() -> None:
    # R2's certificate covers <account>.r2.cloudflarestorage.com, not a bucket
    # subdomain of it, so the state backend must address buckets by path.
    workflow = (ROOT / ".github" / "workflows" / "pulumi.yml").read_text()
    runbook = (ROOT / "docs" / "runbooks" / "setup-database.md").read_text()
    assert "use_path_style=true" in workflow
    assert "use_path_style=true" in runbook
