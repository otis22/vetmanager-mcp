"""Persist isolated test progress and coordinate use of the shared real stand."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


REAL_LEASE_ROOT = Path("/var/tmp/vetmanager-mcp-real-runner")


def write_record(path: Path, record: dict | list) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def verify_empty_project(project: str) -> None:
    if not re.fullmatch(r"vm-test-[a-f0-9]{12}", project):
        raise RuntimeError("Invalid isolated project owner")
    label = f"label=com.docker.compose.project={project}"
    for args in (("ps", "-aq"), ("network", "ls", "-q"), ("volume", "ls", "-q")):
        if subprocess.check_output(["docker", *args, "--filter", label]).strip():
            raise RuntimeError("Isolated project still owns Docker resources")


class RealLease:
    """Use one inherited lock and keep unverified live results after exit."""

    def __init__(self, root: Path, descriptor: int):
        self.active = root / "active.json"
        self.history = root / "reconciled.json"
        self.pass_fds = (descriptor,)
        self.owner = None

    def pending(self) -> dict:
        return json.loads(self.active.read_text())

    def _reconciled(self) -> list:
        if not self.history.exists():
            return []
        return json.loads(self.history.read_text())

    def check_scope(self, fingerprint: str, scope: str) -> None:
        for item in self._reconciled():
            if (item["phase"] == "live" and item["fingerprint"] == fingerprint
                    and (item["scope"] == scope or "*" in (item["scope"], scope))):
                raise RuntimeError("A live attempt for these inputs and group was already reconciled")

    def was_reconciled(self, evidence: Path, scope: str, phase: str) -> bool:
        return any((item["evidence"], item["scope"], item["phase"]) == (str(evidence), scope, phase)
                   for item in self._reconciled())

    def claim(self, project: str, fingerprint: str, scope: str, evidence: Path) -> None:
        if self.active.exists():
            raise RuntimeError("The previous real attempt requires reconciliation")
        self.check_scope(fingerprint, scope)
        self.owner = {"project": project, "pid": os.getpid(), "fingerprint": fingerprint,
                      "scope": scope, "evidence": str(evidence), "phase": "preparation"}
        write_record(self.active, self.owner)

    def _require_owner(self) -> None:
        if self.owner is None or self.pending() != self.owner:
            raise RuntimeError("Real lease owner changed")

    def mark_live(self) -> None:
        self._require_owner()
        self.owner["phase"] = "live"
        write_record(self.active, self.owner)

    def complete(self, *, publish=None) -> None:
        self._require_owner()
        verify_empty_project(self.owner["project"])
        if publish is not None:
            publish()
        self.active.unlink()

    def reconcile(self, proof: dict) -> None:
        owner = self.pending()
        if (not isinstance(proof, dict)
                or (proof.get("project"), proof.get("pid")) != (owner["project"], owner["pid"])):
            raise RuntimeError("Reconciliation does not identify the previous owner")
        if _process_alive(owner["pid"]):
            raise RuntimeError("The previous owner process is still alive")
        live = owner["phase"] == "live"
        outcome = "external-state-verified" if live else "preparation-only"
        evidence = proof.get("evidence")
        if proof.get("outcome") != outcome or not isinstance(evidence, str) or not evidence.strip():
            raise RuntimeError("Reconciliation requires documented preparation or external state")
        verify_empty_project(owner["project"])
        history = self._reconciled()
        if not any(all(item[key] == value for key, value in owner.items()) for item in history):
            write_record(self.history, [*history, {**owner, "resolution": evidence}])
        self.active.unlink()


@contextmanager
def real_lease(*, recovery: bool = False):
    REAL_LEASE_ROOT.mkdir(mode=0o700, exist_ok=True, parents=True)
    try:
        fd = os.open(REAL_LEASE_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except PermissionError as exc:
        raise RuntimeError("Real runs must use the account that owns the host lease") from exc
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise RuntimeError("Real lease directory must be private")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another real run is active") from exc
        lease = RealLease(REAL_LEASE_ROOT, fd)
        if not recovery and lease.active.exists():
            raise RuntimeError("The previous real attempt requires reconciliation")
        yield lease
    finally:
        os.close(fd)
