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
