"""Git identity, applicability and private artifact access for train handoffs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess

from scripts.ci_test_impact import DOC_FILES


class EvidenceError(ValueError):
    """The submitted evidence cannot satisfy a gate."""


class ManualRequired(EvidenceError):
    """The workflow still requires an existing manual check."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_object(raw: bytes) -> dict:
    try:
        value = json.loads(raw, object_pairs_hook=_unique_items)
    except (ValueError, UnicodeError) as exc:
        raise EvidenceError("invalid evidence JSON") from exc
    if not isinstance(value, dict):
        raise EvidenceError("evidence JSON must be an object")
    return value


def _unique_items(items: list[tuple]) -> dict:
    value = dict(items)
    if len(value) != len(items):
        raise EvidenceError("duplicate evidence field")
    return value


def relative_artifact_path(name: str) -> Path:
    """Parse a canonical relative name without collapsing path segments."""
    if not isinstance(name, str) or "\\" in name or "\0" in name:
        raise EvidenceError("invalid relative evidence name")
    relative = Path(name)
    if relative.is_absolute() or not relative.parts or any(part in ("", ".", "..") for part in name.split("/")):
        raise EvidenceError("invalid relative evidence name")
    return relative


class ArtifactStore:
    """Resolve regular files under the lead's private evidence directory."""

    def __init__(self, root: Path):
        if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077:
            raise EvidenceError("evidence directory must be private")
        self.root = root.resolve()

    def path(self, name: str) -> Path:
        relative = relative_artifact_path(name)
        path = self.root
        try:
            for part in relative.parts:
                path /= part
                if path.is_symlink():
                    raise EvidenceError("symbolic evidence path")
            if not stat.S_ISREG(path.stat().st_mode):
                raise EvidenceError("evidence path must be a regular file")
        except OSError as exc:
            raise EvidenceError("missing or inaccessible evidence file") from exc
        return path

    def read(self, name: str, digest: str) -> bytes:
        path = self.path(name)
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise EvidenceError("unreadable evidence file") from exc
        if sha256(raw) != digest:
            raise EvidenceError("evidence digest mismatch")
        return raw

    def json(self, name: str, digest: str) -> dict:
        return json_object(self.read(name, digest))

    def checkpoint(self, generation: int, digest: str) -> dict:
        try:
            data = self.json("checkpoint.json", digest)
        except EvidenceError as exc:
            raise EvidenceError("current checkpoint digest or contents disagree") from exc
        if type(data.get("generation")) is not int or data["generation"] != generation:
            raise EvidenceError("current checkpoint generation disagrees")
        if data.get("state") != "sealed":
            raise EvidenceError("current checkpoint is open or failed")
        return data

    def verify_history(self, current: dict) -> None:
        generation = current["generation"]
        while generation > 1:
            previous = self.json(f"checkpoint-{generation - 1}.json", current.get("previous_sha256"))
            if previous.get("state") != "sealed" or previous.get("generation") != generation - 1:
                raise EvidenceError("invalid checkpoint history generation")
            journal = current.get("review_journal", {})
            if any(journal.get(key, [])[:len(attempts)] != attempts
                   for key, attempts in previous.get("review_journal", {}).items()):
                raise EvidenceError("current review journal discarded previous attempts")
            for attempts in previous.get("review_journal", {}).values():
                for attempt in attempts:
                    for field in ("prompt", "result_file", "transcript", "validation", "metadata", "execution",
                                  "validation_execution", "validator_input"):
                        name = attempt.get(field)
                        if name and current["files"].get(name) != previous["files"].get(name):
                            raise EvidenceError("previous review evidence was replaced")
            current = previous
            generation -= 1
        if current.get("previous_sha256") is not None:
            raise EvidenceError("initial checkpoint has an unexpected predecessor")


def _git_command(root: Path, args: tuple[str, ...]) -> list[str]:
    return ["git", "-C", str(root), "--no-replace-objects", "--no-optional-locks", "-c", "core.fsmonitor=false", *args]


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        _git_command(root, args),
        check=False, capture_output=True, text=True, encoding="utf-8",
    )


def git_output(root: Path, *args: str) -> str:
    result = run_git(root, *args)
    if result.returncode:
        raise EvidenceError("Git could not verify the candidate or its range")
    return result.stdout.strip()


def git_blob(root: Path, tree: str, path: str) -> bytes:
    result = subprocess.run(_git_command(root, ("show", f"{tree}:{path}")),
                            capture_output=True, check=False)
    if result.returncode:
        raise EvidenceError("Git could not read the reviewed document")
    return result.stdout


def verify_version(root: Path, base: str, tree: str, head: str | None, purpose: str) -> str:
    if purpose not in ("prepare", "local", "release"):
        raise EvidenceError("unknown handoff purpose")
    if purpose != "prepare" and head is None:
        raise EvidenceError("handoff requires committed candidate SHA")
    if any(not isinstance(oid, str) or not re.fullmatch(r"[0-9a-f]{40}", oid) for oid in (base, tree)):
        raise EvidenceError("expected full Git object IDs")
    if head is not None and (not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head)):
        raise EvidenceError("expected full committed SHA")
    if git_output(root, "rev-parse", "--verify", f"{base}^{{commit}}") != base:
        raise EvidenceError("base is not the expected commit")
    if git_output(root, "rev-parse", "--verify", f"{tree}^{{tree}}") != tree:
        raise EvidenceError("candidate is not the expected tree")
    current = git_output(root, "rev-parse", "HEAD")
    git_output(root, "merge-base", "--is-ancestor", base, current)
    if head is not None and (current != head or git_output(root, "rev-parse", "HEAD^{tree}") != tree):
        raise EvidenceError("committed SHA or tree differs")
    tracked = git_output(root, "ls-files", "-v", "-z").split("\0")
    if any(item and (item[0].islower() or item[0] == "S") for item in tracked):
        raise EvidenceError("working tree has hidden tracked changes")
    if (run_git(root, "diff", "--no-ext-diff", "--quiet", "--").returncode
            or git_output(root, "ls-files", "--others", "--exclude-standard", "-z")):
        raise EvidenceError("working tree differs from the verified index")
    if run_git(root, "diff", "--cached", "--no-ext-diff", "--quiet", tree, "--").returncode:
        raise EvidenceError("Git index differs from the candidate tree")
    return "provisional" if purpose == "prepare" else "verified"


def changed_paths(root: Path, base: str, end: str) -> set[str]:
    raw = run_git(root, "--no-replace-objects", "diff", "--no-renames", "--name-only", "-z", base, end, "--")
    if raw.returncode:
        raise EvidenceError("Git could not enumerate the changed paths")
    raw = raw.stdout
    return set(raw.rstrip("\0").split("\0")) if raw else set()


def container_command(argv: list[str]) -> tuple[str | None, list[str]]:
    if argv[:2] != ["docker", "run"]:
        return None, argv
    takes_value = {"--network", "--volume", "-v", "--workdir", "-w", "--env", "-e", "--user", "-u"}
    flags = {"--rm", "--init", "-i", "-t"}
    position = 2
    while position < len(argv) and argv[position].startswith("-"):
        option, equals, _ = argv[position].partition("=")
        if option in takes_value:
            position += 1 if equals else 2
        elif option in flags and not equals:
            position += 1
        else:
            return None, []
    if position >= len(argv):
        return None, []
    return argv[position], argv[position + 1:]


def applicable_gates(paths: set[str], before: dict, after: dict, purpose: str,
                     gaps: list[str] | None = None, *, changes: dict | None = None) -> set[str]:
    contour_names = {"default", "postgres", "real"}
    inputs = {name: set(before.get(name, ())) | set(after.get(name, ())) for name in contour_names}
    owned = set().union(*inputs.values())
    effective = {name: paths & members if changes is None else set(changes[name])
                 for name, members in inputs.items()}
    gates = {name for name, affected in effective.items() if affected}
    if changes and changes.get("real_runtime"):
        gates.add("real")
    for path in paths - owned:
        if path in DOC_FILES or (path.startswith(("docs/", "PRD/")) and path.endswith(".md")):
            continue
        if gaps is None:
            raise ManualRequired("unclassified changed path requires applicability review")
        gaps.append(path)
    affected_paths = paths.union(*effective.values())
    if any(path.startswith("scripts/") and path.endswith(".sh") for path in affected_paths):
        gates.add("shell")
    if any(path.startswith("tools/") and path.endswith(".py") for path in affected_paths):
        gates.add("live")
    if any(path.startswith(("web_", "auth_web", "web/", "templates/", "static/", "landing_page")) for path in affected_paths):
        gates.update(("default", "browser", "visual"))
    if affected_paths & {"scripts/capture_visual_matrix.py", "tests/account_page_fixtures.py"}:
        gates.add("visual")
    if "default" in gates:
        gates.update(("focused", "owning", "fast"))
    return gates
