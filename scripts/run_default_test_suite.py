#!/usr/bin/env python3
"""Run the default test contour with blocking warnings promoted to errors."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from test_contours import DEFAULT_TEST_CONTOUR
from warning_policy import DEFAULT_SUITE_WARNING_POLICY, build_warning_error_flags
from scripts.offline_gate_manifest import check_gate, check_inventory, source_fingerprint
from scripts.train_handoff_results import check_coverage


def _output_version(path: Path | int) -> tuple | None:
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _run_locked(manifest: Path, junit: Path, lock_fds: tuple[int, int]) -> int:
    if DEFAULT_SUITE_WARNING_POLICY.warnings_allowed != 0:
        raise SystemExit("Default suite warning policy must require zero warnings.")

    try:
        check_inventory("default")
    except ValueError as exc:
        print(f"Default inventory preflight rejected: {exc}", file=sys.stderr)
        return 1

    gate = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "check_known_issue_tool_names.py")],
        env=dict(os.environ),
        check=False,
    )
    if gate.returncode != 0:
        return gate.returncode

    coverage = PROJECT_ROOT / "coverage.xml"
    initial_junit = _output_version(lock_fds[1])
    initial_coverage = _output_version(coverage)
    command = [
        sys.executable,
        *[item for flag in build_warning_error_flags() for item in ("-W", flag)],
        "-m",
        "pytest",
        "tests/",
        "-v",
        "--cov",
        "--cov-config=.coveragerc",
        "--cov-report=term-missing:skip-covered",
        "--cov-report=xml:coverage.xml",
        f"--junitxml={junit}",
        "-m",
        DEFAULT_TEST_CONTOUR.marker_expression,
    ]
    env = dict(os.environ)
    starting_fingerprint = source_fingerprint()
    completed = subprocess.run(command, cwd=PROJECT_ROOT, env=env, check=False, pass_fds=lock_fds)
    print(f"Default pytest: exit {completed.returncode}", flush=True)
    if completed.returncode:
        return completed.returncode
    try:
        if _output_version(coverage) == initial_coverage:
            raise ValueError("coverage output is not fresh")
        check_coverage(coverage)
    except ValueError as exc:
        print(f"Default coverage: exit 1 ({exc})", file=sys.stderr)
        return 1
    print("Default coverage: exit 0", flush=True)
    try:
        current_junit = _output_version(junit)
        if current_junit is None or current_junit[:2] != initial_junit[:2] or current_junit == initial_junit:
            raise ValueError("JUnit output is not fresh")
        check_gate("default", junit, manifest, starting_fingerprint)
    except ValueError as exc:
        print(f"Default manifest: exit 1 ({exc})", file=sys.stderr)
        return 1
    print("Default manifest: exit 0", flush=True)
    return 0


def main() -> int:
    lock_fd = os.open(PROJECT_ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Default outputs are already owned by an active run", file=sys.stderr)
            return 1
        manifest = PROJECT_ROOT / ".stage465-default-gate.json"
        fd = os.open(manifest, os.O_CREAT | os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        junit = PROJECT_ROOT / Path(os.environ.get("DEFAULT_JUNIT_XML", "/tmp/stage465-default.xml"))
        junit.parent.mkdir(parents=True, exist_ok=True)
        junit_fd = os.open(junit, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(junit_fd).st_mode):
                raise ValueError("Default JUnit destination must be a regular file")
            try:
                fcntl.flock(junit_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("Default JUnit is already owned by an active run", file=sys.stderr)
                return 1
            return _run_locked(manifest, junit, (lock_fd, junit_fd))
        finally:
            os.close(junit_fd)
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
