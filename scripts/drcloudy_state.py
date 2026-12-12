"""Durable EU release state and the shared host-side operation lock."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

PHASES = {"new", "preparing", "migrating", "local_ready", "publishing", "public",
          "stopping", "stopped", "blocked"}


class ReleaseBusy(BlockingIOError):
    """Another operation owns the DrCloudy release lock."""


def atomic_write(path: Path, content: str) -> None:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    sync_directory(path.parent)


def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def durable_unlink(path: Path) -> None:
    path.unlink(missing_ok=True)
    sync_directory(path.parent)


@dataclass(frozen=True)
class ReleaseState:
    generation: int = 0
    phase: str = "new"
    current: dict | None = None
    previous: dict | None = None
    candidate: dict | None = None

    def check_generation(self, expected: int) -> None:
        if self.generation != expected:
            raise RuntimeError("DrCloudy release generation changed")


class StateStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.control = root / "control"
        self.path = root / "release-state.json"
        self.ingress = self.control / "ingress-open"
        self.stopped = self.control / "stopped"

    def setup_control(self) -> None:
        self.root.mkdir(mode=0o755, parents=True, exist_ok=True)
        self.control.mkdir(mode=0o755, exist_ok=True)
        self.control.chmod(0o755)

    @contextmanager
    def locked(self):
        self.setup_control()
        with (self.root / "release.lock").open("a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ReleaseBusy("DrCloudy release operation is busy") from exc
            yield

    def request_stop(self) -> None:
        """Close ingress even if a different operation holds the release lock."""
        self.setup_control()
        token = self.stopped / uuid4().hex
        while True:
            self.stopped.mkdir(mode=0o755, exist_ok=True)
            try:
                atomic_write(token, "stopped\n")
            except FileNotFoundError:
                continue
            sync_directory(self.control)
            return

    def stop_requests(self) -> tuple[Path, ...]:
        try:
            return tuple(self.stopped.iterdir())
        except FileNotFoundError:
            return ()

    def clear_stop(self, requests: tuple[Path, ...]) -> None:
        for request in requests:
            durable_unlink(request)
        try:
            self.stopped.rmdir()
        except OSError as exc:
            raise RuntimeError("DrCloudy received a new stop request during resume") from exc
        sync_directory(self.control)

    def read(self) -> ReleaseState:
        if not self.path.exists():
            return ReleaseState()
        try:
            state = ReleaseState(**json.loads(self.path.read_text()))
        except (ValueError, TypeError, OSError) as exc:
            raise RuntimeError("DrCloudy release state is invalid") from exc
        if (type(state.generation) is not int or state.generation < 0 or
                not isinstance(state.phase, str) or state.phase not in PHASES or
                any(value is not None and not isinstance(value, dict)
                    for value in (state.current, state.previous, state.candidate))):
            raise RuntimeError("DrCloudy release state is invalid")
        return state

    def write(self, state: ReleaseState) -> ReleaseState:
        atomic_write(self.path, json.dumps(asdict(state), sort_keys=True) + "\n")
        return state

    def close_ingress(self) -> None:
        durable_unlink(self.ingress)

    def ingress_matches(self, generation: int) -> bool:
        try:
            return self.ingress.read_bytes() == f"{generation}\n".encode()
        except FileNotFoundError:
            return False

    def start_stop(self) -> ReleaseState:
        state = self.read()
        self.request_stop()
        phase = "preparing" if state.phase == "preparing" else "stopping"
        pending = self.write(replace(state, generation=state.generation + 1, phase=phase))
        self.close_ingress()
        return pending

    def start_publish(self, expected: int) -> ReleaseState:
        state = self.read()
        state.check_generation(expected)
        if self.stopped.exists() or state.phase != "local_ready" or not state.current:
            raise RuntimeError("DrCloudy ingress requires an accepted local release")
        pending = self.write(replace(state, phase="publishing"))
        atomic_write(self.ingress, str(pending.generation) + "\n")
        return pending
