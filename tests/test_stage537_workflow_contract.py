"""Verify that workflow clients use one navigable authority map."""

from pathlib import Path
import json
import re
import subprocess
import sys

import pytest

from scripts.train_handoff_core import ArtifactStore, EvidenceError, sha256
from scripts.train_handoff_reviews import check_review_history
from tests.test_stage534_handoff_reviews import attempt

ROOT = Path(__file__).resolve().parents[1]
AUTHORITY = ROOT / "docs/workflow-authority.md"
RECEIVER = ROOT / "docs/train-acceptance.md"
LEAD = ROOT / ".codex/skills/release-train-lead/SKILL.md"


def links(text):
    return re.findall(r"\[[^\]\n]+\]\(([^\s)]+)\)", text)


def local_targets(source):
    return {
        ((source.parent / path).resolve(), fragment)
        for path, _, fragment in (href.partition("#") for href in links(source.read_text()))
        if path and "://" not in path
    }


def test_authority_map_assigns_one_existing_source_per_requirement():
    expected = {
        "roadmap": ROOT / "Roadmap.md",
        "workflow": ROOT / "CLAUDE.md",
        "roles": ROOT / "AGENT_ONBOARDING.md",
        "attestation": ROOT / "CLAUDE.md",
        "review": ROOT / "AGENTS.md",
        "checks": ROOT / "CLAUDE.md",
        "publication": ROOT / "docs/stage-workflow-template.md",
    }
    assert AUTHORITY.is_file(), "Workflow authority map is missing"
    rows = re.findall(r"^\|\s*\`([a-z-]+)\`\s*\|\s*([^|]+)\|", AUTHORITY.read_text(), re.M)
    assert len(rows) == len(expected), "Each requirement needs exactly one primary source"
    assert {requirement for requirement, _ in rows} == set(expected)
    for requirement, primary in rows:
        references = links(primary)
        assert len(references) == 1, requirement
        target = (AUTHORITY.parent / references[0].partition("#")[0]).resolve()
        assert target.is_file() and target == expected.pop(requirement)
    assert not expected


def test_clients_link_to_one_authority_map():
    clients = ("AGENTS.md", "AGENT_ONBOARDING.md", "CLAUDE.md", ".cursor/rules/agent-workflow.mdc")
    for client in clients:
        assert (AUTHORITY, "") in local_targets(ROOT / client), client


def test_report_entry_points_link_to_supplemental_review_boundary():
    clients = (".codex/skills/super-review/SKILL.md", ".claude/commands/super-review.md")
    for client in clients:
        assert (AUTHORITY, "факультативный-обзор") in local_targets(ROOT / client), client


def review_contract(text):
    assertions = {
        "strong reviewer": r"сильное ревью — `([^\x60]+)`",
        "Spark pre-gate budget": r"Spark-бюджет — не более (\d+) запуск",
        "Astra valid verdict budget": r"У Astra (\d+) валидных запуск",
        "Astra budget scope": r"У Astra \d+ валидных запуск\w* на каждый (\w+)",
        "Astra infrastructure budget": r"У Astra \d+ валидных запуск\w* на каждый \w+ и не более (\d+) infrastructure",
    }
    contract = {}
    for requirement, pattern in assertions.items():
        values = set(re.findall(pattern, text))
        assert len(values) == 1, requirement
        contract[requirement], = values
    return contract


def assert_mandatory_review_route(client, text):
    expected = review_contract((ROOT / "AGENTS.md").read_text())
    actual = review_contract(text)
    for requirement, value in expected.items():
        assert actual[requirement] == value, f"{client}: {requirement}"
    status_rules = re.findall(r"Коммит статусов[^.\n]*Spark → Astra[^.\n]*", text)
    assert status_rules and all("на своём SHA" in rule for rule in status_rules), (
        f"{client}: status commit has its own mandatory verdict"
    )


@pytest.mark.parametrize("client", ["CLAUDE.md", ".cursor/rules/agent-workflow.mdc"])
def test_client_review_route_matches_mandatory_contract(client):
    assert_mandatory_review_route(client, (ROOT / client).read_text())


@pytest.mark.parametrize(("original", "changed", "requirement"), [
    ("сильное ревью — `gpt-6.3-astra`", "сильное ревью — `gpt-6.2-sol`", "strong reviewer"),
    ("Spark-бюджет — не более 3 запуск", "Spark-бюджет — не более 2 запуск", "Spark pre-gate budget"),
    ("У Astra 2 валидных", "У Astra 1 валидных", "Astra valid verdict budget"),
    ("на каждый гейт и не более 3 infrastructure", "на каждый поезд и не более 3 infrastructure",
     "Astra budget scope"),
    ("не более 3 infrastructure", "не более 2 infrastructure", "Astra infrastructure budget"),
    ("Spark → Astra на своём SHA", "Spark → Astra на SHA реализации", "status commit has its own mandatory verdict"),
])
def test_conflicting_client_route_names_the_mandatory_requirement(original, changed, requirement):
    client = ".cursor/rules/agent-workflow.mdc"
    text = (ROOT / client).read_text()
    assert original in text
    with pytest.raises(AssertionError, match=requirement):
        assert_mandatory_review_route(client, text.replace(original, changed))


def assert_separate_report_budget(text):
    authority = " ".join(text.split())
    assert "не расходуют их слоты" in authority, "supplemental spending of mandatory slots"


def test_supplemental_report_does_not_spend_mandatory_slots():
    actual = AUTHORITY.read_text()
    assert_separate_report_budget(actual)
    with pytest.raises(AssertionError, match="supplemental spending of mandatory slots"):
        assert_separate_report_budget(actual.replace("не расходуют их слоты", "расходуют их слоты"))


def test_lead_skill_routes_to_read_only_acceptance():
    assert LEAD.is_file() and RECEIVER.is_file()
    targets = local_targets(LEAD)
    assert {(AUTHORITY, ""), (RECEIVER, "")} <= targets
    assert all(path.is_file() for path, _fragment in targets)


def test_supplemental_report_cannot_supply_a_structured_verdict():
    argv = [sys.executable, "scripts/validate_review_result.py", "--plain"]
    report = subprocess.run(argv, input="# Синтетический отчёт\nРекомендации рассмотрены.\n",
                            capture_output=True, text=True, cwd=ROOT, check=False)
    verdict = subprocess.run(argv, input='{"findings": []}\n',
                             capture_output=True, text=True, cwd=ROOT, check=False)
    assert report.returncode != 0
    assert verdict.returncode == 0


def test_status_commit_requires_its_own_astra_despite_supplemental_verdict():
    previous, status = "1" * 40, "2" * 40
    prior = [attempt("spark", 1, kind="committed", target=previous),
             attempt("astra", 1, kind="committed", target=previous, second=2)]
    scout = attempt("spark", 1, kind="committed", target=status)
    report = attempt("astra", 1, kind="supplemental", target=status, second=2)
    subject = {"target": status, "files": scout["files"]}

    assert check_review_history("committed", prior, {**subject, "target": previous}) == []
    with pytest.raises(EvidenceError, match="missing valid Astra"):
        check_review_history("committed", prior, subject)
    with pytest.raises(EvidenceError, match="missing valid Astra"):
        check_review_history("committed", [scout], subject)
    with pytest.raises(EvidenceError, match="different gate"):
        check_review_history("committed", [scout, report], subject)
    astra = attempt("astra", 1, kind="committed", target=status, second=2)
    assert check_review_history("committed", [scout, astra], subject) == []


def decision_requirements(route):
    rows = re.findall(r"^\|\s*`([a-z-]+)`\s*\|\s*`([a-z-]+)`\s*\|\s*`([a-z-]+)`\s*\|\s*$",
                      RECEIVER.read_text(), re.M)
    requirements = {criterion: recipient for subject, criterion, recipient in rows if subject == route}
    assert requirements, f"Missing documented decision route: {route}"
    return requirements


def first_open_decision(route, matched):
    requirements = decision_requirements(route)
    return next(((criterion, recipient) for criterion, recipient in requirements.items() if criterion not in matched), None)


@pytest.mark.parametrize(("approval", "blocked"), [
    (None, True),
    (("curator", "synthetic-group", "synthetic-right"), True),
    (("owner", "another-group", "synthetic-right"), True),
    (("owner", "synthetic-group", "different-right"), True),
    (("owner", "synthetic-group", "synthetic-right"), False),
])
def test_rights_change_waits_for_exact_owner_decision(approval, blocked):
    requested = ("synthetic-group", "synthetic-right")
    matched = {"owner-decision"} if approval == ("owner", *requested) else set()
    assert first_open_decision("rights-change", matched) == (
        ("owner-decision", "owner") if blocked else None
    )


@pytest.mark.parametrize(("problem", "current_sha", "recipient"), [
    ("status-head", False, "lead"),
    ("ci-head", False, "curator"),
    ("mock-head", False, "lead"),
    ("real-head", False, "lead"),
    ("ci-head", True, "curator"),
    ("mock-head", True, "lead"),
    ("real-head", True, "lead"),
    (None, False, None),
])
def test_final_pr_acceptance_requires_evidence_for_current_head(problem, current_sha, recipient):
    head, previous = "2" * 40, "1" * 40
    proofs = {criterion: (head, True) for criterion in ("status-head", "ci-head", "mock-head", "real-head")}
    if problem:
        proofs[problem] = (head, False) if current_sha else (previous, True)
    matched = {"mechanical-verified"} | {criterion for criterion, proof in proofs.items() if proof == (head, True)}
    assert first_open_decision("pr-acceptance", matched) == ((problem, recipient) if problem else None)


def test_replaced_checkpoint_and_index_cannot_confirm_resume(tmp_path):
    checkpoint = tmp_path / "checkpoint.json"
    index = tmp_path / "index.json"
    store = ArtifactStore(tmp_path)

    def seal(selected):
        index.write_text(json.dumps({"selected": selected}))
        checkpoint.write_text(json.dumps({
            "generation": 1,
            "state": "sealed",
            "files": {"index.json": sha256(index.read_bytes())},
        }))
        return sha256(checkpoint.read_bytes())

    retained = seal("original")
    first = store.checkpoint(1, retained)
    assert store.json("index.json", first["files"]["index.json"])["selected"] == "original"
    replacement = seal("replacement")
    changed = store.checkpoint(1, replacement)
    assert store.json("index.json", changed["files"]["index.json"])["selected"] == "replacement"
    with pytest.raises(EvidenceError, match="current checkpoint digest"):
        store.checkpoint(1, retained)
    independent = {"accepted-base", "workflow-rules", "review-object", "contour-inputs"}
    assert first_open_decision("resume", independent) == ("prd-review", "lead")


@pytest.mark.parametrize(("invalidated", "first"), [
    ({"accepted-base", "contour-inputs"}, "accepted-base"),
    ({"workflow-rules", "prd-review"}, "workflow-rules"),
    ({"review-object", "publication-gates"}, "review-object"),
    ({"contour-inputs"}, "contour-inputs"),
    ({"prd-review", "working-review"}, "prd-review"),
    ({"working-review"}, "working-review"),
    ({"publication-gates"}, "publication-gates"),
    (set(), None),
])
def test_resume_selects_first_unconfirmed_gate_before_publication(invalidated, first):
    earlier = {"accepted-base", "workflow-rules", "review-object", "contour-inputs",
               "prd-review", "working-review", "publication-gates"}
    decision = first_open_decision("resume", earlier - invalidated)
    assert decision == ((first, "lead") if first else None)


def test_resume_preserves_valid_working_review_but_requires_missing_prd_verdict():
    targets = {"prd": "1" * 64, "working": "2" * 40}
    reviews = {}
    for kind, target in targets.items():
        spark = attempt("spark", 1, kind=kind, target=target)
        astra = attempt("astra", 1, kind=kind, target=target, second=2)
        reviews[kind] = ([spark, astra], {"target": target, "files": spark["files"]})

    confirmed = {"accepted-base", "workflow-rules", "review-object", "contour-inputs", "publication-gates"}
    for kind, (journal, subject) in reviews.items():
        assert check_review_history(kind, journal, subject) == []
        confirmed.add(f"{kind}-review")
    publication_requirements = set(decision_requirements("resume"))

    prd_journal, prd_subject = reviews["prd"]
    with pytest.raises(EvidenceError, match="missing valid Astra verdict"):
        check_review_history("prd", prd_journal[:1], prd_subject)
    assert check_review_history("working", *reviews["working"]) == []
    remaining = confirmed - {"prd-review"}
    assert first_open_decision("resume", remaining) == ("prd-review", "lead")
    assert publication_requirements - remaining == {"prd-review"}
    assert first_open_decision("resume", confirmed) is None
    assert publication_requirements <= confirmed
