"""One host-side lock shared by supported RU cutover and manual maintenance."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from uuid import UUID


@contextmanager
def operation_lock(live: Path):
    """Reject a concurrent local operation before reading or changing the contour."""
    state = live / "release-state"
    state.mkdir(mode=0o700, exist_ok=True)
    path = state / "sale-setting-operation.lock"
    if state.is_symlink() or path.is_symlink():
        raise ValueError("The operation lock must use the existing local release state")
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def require_operation_owner(live: Path, expected: str | None = None) -> None:
    """Bind every supported operation to one existing private contour record."""
    directory = live / "sale-setting-operations"
    if not directory.exists() and not directory.is_symlink():
        if expected is not None:
            raise ValueError("The contour operation is missing")
        return
    if (directory.is_symlink() or not directory.is_dir() or directory.stat().st_uid != os.geteuid()
            or directory.stat().st_mode & 0o077):
        raise ValueError("The private contour operation directory is unconfirmed")
    active = []
    phases = {"preparing", "prepared", "sql_started", "sql_unknown", "completed", "retained",
              "resuming", "resume_failed", "resumed"}
    for path in sorted(directory.iterdir()):
        if (path.is_symlink() or not path.is_file() or path.suffix != ".json"
                or path.stat().st_uid != os.geteuid() or path.stat().st_mode & 0o077):
            raise ValueError("The contour operation record is unconfirmed")
        record = json.loads(path.read_text())
        if (str(UUID(path.stem)) != path.stem or record.get("id") != path.stem
                or record.get("root") != str(live) or record.get("phase") not in phases):
            raise ValueError("The contour operation binding is unconfirmed")
        if record["phase"] != "resumed":
            active.append(record["id"])
    if active != ([] if expected is None else [expected]):
        raise ValueError("Another unfinished operator operation owns this contour")
