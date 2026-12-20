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
    ("architecture-split", "attempt sequence"), ("bad-cli", "version"), ("missing-files", "preceding Spark"),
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


@pytest.mark.parametrize("findings_only_validation", [False, True])
def test_spark_exhaustion_uses_finished_attempts_for_astra_retry(findings_only_validation):
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_reviews import check_review_history

    older = "e" * 64
    invalid = attempt("spark", 1, target=older, failed=True)
    invalid["exit"] = 0
    if findings_only_validation:
        invalid.update(validator_exit=0, result={"findings": [], "files_read": ["not-a-repository-file"]})
    first = attempt("astra", 1, target=older, second=4)
    third = attempt("spark", 3, target=older, second=6)
    retry = attempt("astra", 2, second=8)
    entries = [invalid, attempt("spark", 2, target=older, second=2), first, third, retry]
    subject = {**REVIEWED, "spark_exception": "synthetic rationale"}
    assert check_review_history("prd", entries, subject) == []

    third["accepted_at"] = "2026-12-20T01:00:09+00:00"
    with pytest.raises(EvidenceError, match="preceding Spark"):
        check_review_history("prd", entries, subject)
    third.pop("accepted_at")
    with pytest.raises(EvidenceError, match="preceding Spark"):
        check_review_history("prd", entries, REVIEWED)
    with pytest.raises(EvidenceError, match="preceding Spark"):
        check_review_history("prd", [invalid, entries[1], third, {**retry, "ordinal": 1}], subject)


def test_rejected_spark_validator_must_consume_the_observed_findings(monkeypatch):
    from scripts import train_handoff as handoff

    row = attempt("spark", 1, failed=True)
    row.update(exit=0, metadata="metadata", execution="review", transcript="review.log",
               validation_execution="validator", validation="validator.log", result_file="response.json",
               validator_input="input.json")
    findings = [{"severity": "medium", "file": PRD, "line": 1, "reason": "synthetic finding"}]
    recorded = {"response.json": {"files_read": [PRD], "findings": findings}, "input.json": {"findings": []}}
    receipts = {"review": {"argv": ["codex", "exec", "-m", row["model"]], "started": row["started"],
                           "finished": row["finished"], "exit": 0, "outputs": {"response.json": "digest"}},
                "validator": {"argv": ["python3", "scripts/validate_review_result.py", "--plain"],
                              "started": row["finished"], "finished": row["finished"], "exit": 2}}

    class Evidence:
        def read(self, name, _digest):
            return (f"model={row['model']}\nexit=0\nvalidator_exit=2\n" if name == "metadata"
                    else f"session id: {row['session']}\n").encode()

    monkeypatch.setattr(handoff, "_observed", lambda _store, _hashes, name, **_: receipts[name])
    monkeypatch.setattr(handoff, "_json_file", lambda _store, _hashes, name: recorded[name])
    hashes = {"response.json": "digest", "input.json": "input digest"}
    with pytest.raises(handoff.EvidenceError, match="different findings"):
        handoff._review_transcript(Evidence(), hashes, row, "synthetic prompt", None)
    recorded["input.json"] = {"findings": findings}
    assert handoff._review_transcript(Evidence(), hashes, row, "synthetic prompt", None) == handoff.datetime.fromisoformat(row["finished"])


def test_complete_review_material_includes_binary_patch(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    from scripts import train_handoff as handoff

    path = "synthetic.bin"
    monkeypatch.setattr(handoff, "changed_paths", lambda *_: {path})

    def diff(_repo, *args):
        patch = "GIT binary patch\nliteral 4\n" if "--binary" in args else "Binary files differ\n"
        return CompletedProcess(args, 0, patch, "")

    monkeypatch.setattr(handoff, "run_git", diff)
    supplied, = handoff._review_content(tmp_path, "committed", {"files": [path]}, "1" * 40, "2" * 40)
    assert supplied.startswith(f"=== {path} ===\nGIT binary patch\n")


@pytest.mark.parametrize("mutation", [None, "head", "base"])
def test_committed_review_checks_delivered_range_and_keeps_findings_private(tmp_path, monkeypatch, mutation):
    import json

    from scripts import train_handoff as handoff

    base, head, tree, alternate = (digit * 40 for digit in "1234")
    file = "scripts/runner.py"
    fragment = f"=== {file} ===\nPublic Git diff\n"
    findings = [{"severity": "medium", "file": "/synthetic/private/path", "line": 1,
                 "reason": "synthetic private review payload"}]
    spark = attempt("spark", 1, kind="committed", target=head)
    astra = attempt("astra", 1, kind="committed", target=head, second=2)
    for row in (spark, astra):
        row.update(files=[file], prompt=f"{row['role']}.prompt", result_file=f"{row['role']}.json")
    spark["result"]["files_read"] = [file]
    astra["result"]["findings"] = findings

    def prompt(delivered_head, delivered_base):
        return (f"Exact committed candidate {delivered_head}, tree {tree}, trusted base {delivered_base}.\n\n"
                f"{fragment}")

    payloads = {"spark.prompt": prompt(head, base),
                "astra.prompt": prompt(alternate if mutation == "head" else head,
                                        alternate if mutation == "base" else base)}
    for name, value in payloads.items():
        (tmp_path / name).write_text(value)
    for row in (spark, astra):
        (tmp_path / row["result_file"]).write_text(json.dumps(row["result"]))
    hashes = {path.name: handoff.sha256(path.read_bytes()) for path in tmp_path.iterdir()}
    state = {"files": hashes, "review_journal": {"release:committed": [spark, astra]}}
    target = {"committed": {"target": head, "files": [file]}}
    monkeypatch.setattr(handoff, "_review_content", lambda *_: [fragment])
    monkeypatch.setattr(handoff, "_review_transcript",
                        lambda _store, _hashes, row, *_: handoff.datetime.fromisoformat(row["finished"]))

    def exact_git(_repo, *args):
        assert args[0] == "--no-replace-objects"
        args = args[1:]
        if args == ("rev-parse", "--verify", f"{head}^{{commit}}"):
            return head
        if args == ("rev-parse", f"{head}^{{tree}}"):
            return tree
        assert args == ("merge-base", "--is-ancestor", base, head)
        return ""

    monkeypatch.setattr(handoff, "git_output", exact_git)
    store = handoff.ArtifactStore(tmp_path)
    if mutation:
        with pytest.raises(handoff.EvidenceError, match="delivered committed range"):
            handoff._check_reviews(tmp_path, store, state, target, "release", {"committed"}, base, head)
    else:
        result, = handoff._check_reviews(tmp_path, store, state, target, "release", {"committed"}, base, head)
        assert result["status"] == "verified" and result["findings"] == 1
        assert result["astra_attempts"][0]["finding_count"] == 1
        assert "synthetic private" not in json.dumps(result) and "/synthetic/private" not in json.dumps(result)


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
