"""Guard active workflow instructions against retired review and release commands."""

from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = (
    "docs/stage-workflow-template.md",
    ".codex/skills/super-review/SKILL.md",
)
RETIRED = ("/codex rescue", "gpt-5.6-", "gpt-6-luna", "gpt-6-astra", "-s read-only", "### 9. Codex review")
PUSH_MAIN = re.compile(r"\bgit\s+push\b[^\n`]*(?:\bmain\b|HEAD:main)")
REQUIRED = (
    "gpt-6.2-sol",
    "model_reasoning_effort=low",
    "gpt-6.3-astra",
    "scripts/validate_review_result.py",
    "dev/",
)


@pytest.mark.parametrize("name", DOCUMENTS)
def test_workflow_docs_require_current_review_and_release_contract(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    for retired in RETIRED:
        assert retired not in text, f"{name} still contains retired instruction: {retired}"
    assert not PUSH_MAIN.search(text), f"{name} instructs pushing to main"
    for required in REQUIRED:
        assert required in text, f"{name} omits current contract: {required}"
    assert "Исполнитель этапа — `gpt-6.2-sol`" in text or "Stage executor: `gpt-6.2-sol`" in text
    assert "Spark" in text and "Astra" in text and "Kimi" not in text
    assert "blocked" in text and "infrastructure" in text


def test_release_template_places_strong_review_before_push():
    text = (ROOT / DOCUMENTS[0]).read_text(encoding="utf-8")
    gate = text.index("Spark-review committed diff → Astra")
    push = text.index("Push только в назначенную")
    assert gate < push

    for name in ("AGENTS.md", "CLAUDE.md", ".cursor/rules/agent-workflow.mdc", DOCUMENTS[0]):
        workflow = (ROOT / name).read_text(encoding="utf-8")
        assert "только блокеры релиза" in workflow, f"{name} allows non-blocking final-review fixes"
        assert "non-blocking" in workflow and "Roadmap" in workflow
        assert "real-only" in workflow and "default-only" in workflow


@pytest.mark.parametrize("command", ("git push origin main", "git push origin HEAD:main", "git push main"))
def test_main_push_guard_catches_command_variants(command):
    assert PUSH_MAIN.search(command)
