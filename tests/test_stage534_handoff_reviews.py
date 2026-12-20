"""Independent mutations of review identity and budgets for the train handoff."""

from copy import deepcopy

import pytest


PRD = "PRD/этап-534-процесс.md"
OBJECT = "d" * 64
REVIEWED = {"target": OBJECT, "files": [PRD]}


def attempt(role, ordinal, *, target=OBJECT, failed=False, kind="prd", second=0):
    is_astra = role == "astra"
    return {
        "role": role, "ordinal": ordinal, "kind": kind, "target": target,
        "model": "gpt-6.3-astra" if is_astra else "gpt-6.2-sol",
        "reasoning": "default" if is_astra else "low", "cli": "0.178.0",
        "session": f"synthetic-{role}-{ordinal}", "independent": True,
        "started": f"2026-12-20T01:00:{second:02d}+00:00",
        "finished": f"2026-12-20T01:00:{second + 1:02d}+00:00",
        "files": [PRD], "exit": 1 if failed else 0, "validator_exit": 2 if failed else 0,
        "result": None if failed else ({"findings": []} if is_astra else {"findings": [], "files_read": [PRD]}),
    }


@pytest.mark.parametrize("mutation, diagnostic", [
    ("wrong-model", "model"), ("order", "preceding Spark"), ("different-target", "preceding Spark"),
    ("architecture-split", "attempt sequence"), ("bad-cli", "version"), ("missing-files", "files_read"),
    ("empty-result", "findings"), (None, None),
])
def test_exact_review_requires_valid_role_and_same_subject(mutation, diagnostic):
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    spark, astra = attempt("spark", 1), attempt("astra", 1, second=2)
    history = [spark, astra]
    if mutation == "wrong-model":
        astra["model"] = "gpt-6.2-sol"
    if mutation == "order":
        history.reverse()
    if mutation == "different-target":
        spark["target"] = "e" * 64
    if mutation == "architecture-split":
        history.insert(0, attempt("spark", 1, kind="architecture"))
    if mutation == "bad-cli":
        astra["cli"] = "0.154.8"
    if mutation == "missing-files":
        spark["result"]["files_read"] = []
    if mutation == "empty-result":
        astra["result"] = {}
    if diagnostic:
        with pytest.raises(EvidenceError, match=diagnostic):
            check_review_history("prd", history, REVIEWED)
    else:
        assert check_review_history("prd", history, REVIEWED) == []


def test_exhaustion_cannot_be_hidden_by_later_success():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    entries = [attempt("spark", 1), *(attempt("astra", i, failed=True, second=2 * i) for i in range(1, 4))]
    entries.append(attempt("astra", 4, second=8))
    with pytest.raises(EvidenceError, match="infrastructure budget"):
        check_review_history("prd", entries, REVIEWED)
    with pytest.raises(EvidenceError, match="attempt sequence"):
        check_review_history("prd", [entries[0], entries[-1]], REVIEWED)


def test_fourth_spark_is_rejected_except_separate_closure_role():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    entries = [attempt("spark", i, second=i * 2) for i in range(1, 4)]
    entries.extend((attempt("astra", 1, second=8), attempt("astra", 2, second=10)))
    test_attempt = attempt("spark", 4, target="f" * 64, second=12)
    with pytest.raises(EvidenceError, match="Spark budget"):
        check_review_history("prd", [*entries, test_attempt], REVIEWED)
    closure = deepcopy(test_attempt)
    closure.update(role="closure", ordinal=1)
    with pytest.raises(EvidenceError, match="missing valid Astra"):
        check_review_history("prd", [*entries, closure], {"target": "f" * 64, "files": [PRD]})
    assert check_review_history("prd", [*entries, closure], REVIEWED) == []


def test_failed_spark_starts_cannot_reset_preflight_budget():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    entries = [attempt("spark", i, failed=True, second=i * 2) for i in range(1, 4)]
    entries.append(attempt("spark", 4, second=8))
    with pytest.raises(EvidenceError, match="Spark budget"):
        check_review_history("prd", entries, REVIEWED)


def test_later_empty_verdict_does_not_discard_earlier_findings():
    from scripts.train_handoff_reviews import check_review_history

    first = attempt("astra", 1, second=2)
    finding = {"severity": "critical", "file": PRD, "line": 1, "reason": "synthetic control"}
    first["result"]["findings"] = [finding]
    history = [attempt("spark", 1), first, attempt("astra", 2, second=4)]
    assert check_review_history("prd", history, REVIEWED) == [finding]


def test_closure_cannot_start_before_second_astra_finishes():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    history = [attempt("spark", 1), attempt("astra", 1, second=2), attempt("astra", 2, second=4)]
    scout = attempt("spark", 1, second=4, failed=True)
    scout["role"] = "closure"
    scout["session"] = "synthetic-independent-overlap"
    with pytest.raises(EvidenceError, match="finished"):
        check_review_history("prd", [*history, scout], REVIEWED)


def test_astra_waits_for_the_spark_validator_exit():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    scout = attempt("spark", 1)
    scout["accepted_at"] = "2026-12-20T01:00:04+00:00"
    with pytest.raises(EvidenceError, match="preceding Spark"):
        check_review_history("prd", [scout, attempt("astra", 1, second=2)], REVIEWED)


def test_astra_retry_waits_for_its_prior_validator_exit():
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    first = attempt("astra", 1, second=2)
    first["accepted_at"] = "2026-12-20T01:00:06+00:00"
    with pytest.raises(EvidenceError, match="retry began"):
        check_review_history("prd", [attempt("spark", 1), first, attempt("astra", 2, second=4)], REVIEWED)
