#!/usr/bin/env python3
"""Run the opt-in real contour with blocking warnings as errors."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import argparse
import base64
import csv
from datetime import date
import hashlib
from importlib import metadata
import re
import stat
from zipfile import ZipFile

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _verify_profile_checkout_bytecode():
    cache_tag = sys.implementation.cache_tag
    valid_cache = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\." + re.escape(cache_tag) + r"(?:\.opt-\d+|-pytest-[\d.]+)?\.pyc")
    if any(path.parent.name != "__pycache__" or not valid_cache.fullmatch(path.name)
           for path in PROJECT_ROOT.rglob("*.pyc")):
        raise ValueError("the profile refuses unverified executable bytecode")


if __name__ == "__main__" and any(
    option == "--profile-child" or (option.startswith("--r") and "--release-profile".startswith(option))
    for option in (arg.partition("=")[0] for arg in sys.argv[1:])
):
    try:
        if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
                and sys.pycache_prefix == "/dev/null"):
            raise ValueError("the profile requires isolated Python with site and bytecode disabled")
        _verify_profile_checkout_bytecode()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.isolated_run_state import real_lease, write_record
from scripts.real_group_gate import (
    PROFILE_PYTHON, SCHEDULE_PROFILE, manifest_hash, profile_site_packages,
    select_release_profile, validate_profile_result,
)
from scripts.offline_gate_manifest import source_fingerprint
from scripts.train_handoff_core import git_output, json_object, sha256, verify_version
from test_contours import OPT_IN_REAL_TEST_CONTOUR
from warning_policy import build_warning_error_flags


def configuration_errors(env: dict[str, str]) -> list[str]:
    """Reject partial opt-in configuration without exposing values."""
    errors = []
    required_sets = {
        "API key": ("TEST_DOMAIN", "TEST_API_KEY"),
        "login/password": ("TEST_USER_TOKEN_BASE_URL", "TEST_USER_LOGIN", "TEST_USER_PASSWORD"),
        "stage 385 isolated": ("STAGE385_REDIS_URL", "STAGE385_PG_URL", "STAGE385_PG_HOOK_DIR"),
    }
    for name, keys in required_sets.items():
        if name == "API key":
            continue
        present = [key for key in keys if env.get(key)]
        if present and len(present) != len(keys):
            errors.append(f"{name}: incomplete configuration; required: {', '.join(keys)}")
    if env.get("TEST_API_KEY") and not env.get("TEST_DOMAIN"):
        errors.append("API key: TEST_DOMAIN is required")
    if env.get("TEST_DOMAIN") and not any((
        env.get("TEST_API_KEY"), env.get("TEST_USER_TOKEN"),
        all(env.get(key) for key in required_sets["login/password"]),
    )):
        errors.append("TEST_DOMAIN requires an API key or user-token configuration")
    if env.get("TEST_USER_TOKEN") and not env.get("TEST_DOMAIN"):
        errors.append("direct user token: TEST_DOMAIN is required")
    if env.get("RUN_REAL_WEB_TESTS") == "1" and not all(env.get(key) for key in required_sets["API key"]):
        errors.append("web flow: TEST_DOMAIN and TEST_API_KEY are required")
    browser_enabled = env.get("RUN_REAL_BROWSER_TESTS", "").strip().lower() in {"1", "true", "yes", "on"}
    if browser_enabled and not all(env.get(key) for key in required_sets["API key"]):
        errors.append("browser API-key flow: TEST_DOMAIN and TEST_API_KEY are required")
    if env.get("STAGE400_PG_URL") and not all(env.get(key) for key in required_sets["API key"]):
        errors.append("stage 400: TEST_DOMAIN and TEST_API_KEY are required")
    if any(env.get(key) for key in required_sets["stage 385 isolated"]) and not all(
        env.get(key) for key in required_sets["API key"]
    ):
        errors.append("stage 385: TEST_DOMAIN and TEST_API_KEY are required")
    return errors


def contour_inventory(env: dict[str, str]) -> dict[str, bool]:
    return {
        "api-key": bool(env.get("TEST_DOMAIN") and env.get("TEST_API_KEY")),
        "direct-user-token": bool(env.get("TEST_USER_TOKEN")),
        "login-password-token": bool(env.get("TEST_USER_TOKEN_BASE_URL") and env.get("TEST_USER_LOGIN") and env.get("TEST_USER_PASSWORD")),
        "web-account": env.get("RUN_REAL_WEB_TESTS") == "1",
        "real-browser-api-key": env.get("RUN_REAL_BROWSER_TESTS", "").strip().lower() in {"1", "true", "yes", "on"} and bool(env.get("TEST_DOMAIN") and env.get("TEST_API_KEY")),
        "real-browser-user-token": env.get("RUN_REAL_BROWSER_TESTS", "").strip().lower() in {"1", "true", "yes", "on"} and bool(env.get("TEST_USER_TOKEN_BASE_URL") and env.get("TEST_USER_LOGIN") and env.get("TEST_USER_PASSWORD")),
        "stage385-isolated": bool(env.get("STAGE385_REDIS_URL") and env.get("STAGE385_PG_URL") and env.get("STAGE385_PG_HOOK_DIR") and env.get("TEST_DOMAIN") and env.get("TEST_API_KEY")),
        "stage400-postgres": bool(env.get("STAGE400_PG_URL")),
    }


def read_outcome(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    counts = data["counts"]
    if data["collected"] < 1 or any(
        not isinstance(counts[key], int) or counts[key] < 0
        for key in ("passed", "failed", "skipped-not-configured", "skipped-error")
    ) or sum(counts.values()) < data["collected"]:
        raise ValueError("invalid or empty real test outcome")
    return data


PROFILE_ENTRYPOINT = "scripts/run_opt_in_real_test_suite.py"
PROFILE_RUNNER = [*PROFILE_PYTHON, PROFILE_ENTRYPOINT, "--release-profile", SCHEDULE_PROFILE]


def profile_command(argv):
    """Authenticate the fixed profile invocation shape and expose its bound arguments."""
    position = len(PROFILE_RUNNER) + 1
    if (argv[1:position] != PROFILE_RUNNER or not Path(argv[0]).is_absolute()
            or not re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(argv[0]).name)):
        raise ValueError("unexpected release profile entrypoint")
    strings = argv[position:]
    options = dict(zip(strings[::2], strings[1::2], strict=True))
    required = {"--base", "--tree", "--profile-config", "--profile-wheels", "--evidence-dir", "--attempt"}
    if (len(options) * 2 != len(strings) or set(options) - {"--head"} != required
            or not Path(options["--evidence-dir"]).is_absolute()
            or not Path(options["--profile-config"]).is_absolute()
            or not Path(options["--profile-wheels"]).is_absolute()
            or not re.fullmatch(r"schedule-get-[a-f0-9]{12}", options["--attempt"])):
        raise ValueError("unexpected release profile arguments")
    return options


def _profile_configuration(path):
    if not path.is_absolute():
        raise ValueError("use an absolute private fixture configuration")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("use a regular private fixture configuration owned by this user")
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise ValueError("fixture configuration is too large")
    config = json_object(raw)
    if (set(config) != {"domain", "key", "host", "day", "clinic_id", "rows"} or config["domain"] != "devtr6"
            or config["host"] != "devtr6.vetmanager2.ru"
            or not isinstance(config["key"], str) or not config["key"]
            or type(config["clinic_id"]) is not int or config["clinic_id"] < 1):
        raise ValueError("unsupported schedule stand credentials or fixture")
    day = date.fromisoformat(config["day"])
    rows = config["rows"]
    if (not isinstance(rows, list) or len(rows) != 3 or any(
        not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str)
        or not row[0].startswith(f"{day} ") or type(row[1]) is not int or row[1] < 1
        for row in rows
    ) or rows != sorted(rows) or len({row[1] for row in rows}) != 3
            or len({row[0] for row in rows}) != 2):
        raise ValueError("fixture needs three sorted synthetic records and one equal-time seam")
    return config, sha256(raw)


def _package_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _verify_pinned_wheels(directory, site):
    if not directory.is_absolute() or not directory.is_dir():
        raise ValueError("use an absolute directory of pinned wheels")
    lock = (PROJECT_ROOT / "requirements/test.txt").read_text()
    allowed = set(re.findall(r"--hash=sha256:([a-f0-9]{64})", lock))
    proven = set()
    fingerprints = []
    for wheel in sorted(directory.glob("*.whl")):
        with wheel.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest not in allowed:
                raise ValueError("dependency archive is not a pinned wheel")
            fingerprints.append(digest)
            stream.seek(0)
            with ZipFile(stream) as archive:
                record, = (name for name in archive.namelist() if name.endswith(".dist-info/RECORD"))
                entries = csv.reader(archive.read(record).decode().splitlines())
                for name, checksum, _ in entries:
                    path = Path(name)
                    if path.parts[0].endswith(".data"):
                        if path.parts[1] not in ("purelib", "platlib"):
                            continue
                        path = Path(*path.parts[2:])
                    if not checksum and name == record:
                        continue
                    target = (site / path).resolve()
                    if not target.is_relative_to(site.resolve()) or target in proven or not target.is_file():
                        raise ValueError("installed dependency inventory differs from the pinned wheel")
                    content = hashlib.sha256(target.read_bytes()).digest()
                    encoded = base64.urlsafe_b64encode(content).decode().rstrip("=")
                    if checksum != "sha256=" + encoded:
                        raise ValueError("installed dependency bytes differ from the pinned wheel")
                    proven.add(target)
    if not proven:
        raise ValueError("no pinned wheels were verified")
    return proven, fingerprints


def _environment_fingerprint(directory):
    site = profile_site_packages()
    if next(site.rglob("*.pyc"), None) is not None:
        raise ValueError("the profile refuses unverified executable bytecode")
    _verify_profile_checkout_bytecode()
    proven, wheels = _verify_pinned_wheels(directory, site)
    prefix = site.parents[2]
    expected = {_package_name(name): version for name, version in (
        line.split("==") for line in (PROJECT_ROOT / "requirements/test-installed.txt").read_text().splitlines()
        if line.strip()
    )}
    installed = list(metadata.distributions(path=[str(site)]))
    actual = {_package_name(dist.metadata["Name"]): dist.version for dist in installed}
    if actual != expected or len(installed) != len(expected):
        raise ValueError("installed dependency versions differ from the pinned test environment")
    digest = hashlib.sha256(Path(sys.executable).read_bytes())
    digest.update((prefix / "pyvenv.cfg").read_bytes())
    digest.update(json.dumps(wheels).encode())
    metadata_outputs = {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json", "uv_cache.json", "uv_build.json"}
    recorded = set()
    for dist in sorted(installed, key=lambda entry: _package_name(entry.metadata["Name"])):
        if dist.files is None:
            raise ValueError("incomplete installed dependency inventory")
        for entry in sorted(dist.files):
            if entry.suffix == ".pyc":
                continue
            path = Path(dist.locate_file(entry)).resolve()
            if not path.is_relative_to(prefix.resolve()) or not path.is_file():
                raise ValueError("missing or external installed dependency input")
            generated = path.parent.name.endswith(".dist-info") and path.name in metadata_outputs
            if path.is_relative_to(site.resolve()) and path not in proven and not generated:
                raise ValueError("installed dependency input has no pinned wheel")
            content = hashlib.sha256(path.read_bytes()).digest()
            if entry.hash is not None:
                expected_digest = base64.urlsafe_b64encode(content).decode().rstrip("=")
                if entry.hash.mode != "sha256" or entry.hash.value != expected_digest:
                    raise ValueError("installed dependency differs from its wheel record")
            elif entry.name != "RECORD":
                raise ValueError("installed dependency has an unhashed input")
            digest.update(str(entry).encode() + b"\0" + content)
            recorded.add(path)
    if any(path.is_file() and path.resolve() not in recorded for path in site.rglob("*")):
        raise ValueError("unknown file in the pinned test environment")
    return digest.hexdigest()


def profile_inputs(args):
    verify_version(PROJECT_ROOT, args.base, args.tree, args.head, "release" if args.head else "prepare")
    profile = select_release_profile(PROJECT_ROOT, args.base, args.tree)
    if profile is None or args.release_profile != SCHEDULE_PROFILE:
        raise ValueError("release delta does not match the schedule GET profile")
    config, config_hash = _profile_configuration(args.profile_config)
    return profile, config, {
        "base": args.base, "tree": args.tree, "head": git_output(PROJECT_ROOT, "rev-parse", "HEAD"),
        "purpose": "release" if args.head else "prepare",
        "profile": args.release_profile, "profile_hash": manifest_hash(profile),
        "sources": source_fingerprint(contour="real"), "environment": _environment_fingerprint(args.profile_wheels),
        "configuration": config_hash,
    }


def _journal_state(lease):
    return [path.read_bytes() if path.exists() else None for path in (lease.active, lease.history)]


def append_profile_attempt(root, attempt):
    """Register a profile attempt under the caller's ordinary host lease."""
    if (root.is_relative_to(PROJECT_ROOT) or root.stat().st_uid != os.getuid()
            or root.stat().st_mode & 0o077 or not re.fullmatch(r"schedule-get-[a-f0-9]{12}", attempt)):
        raise ValueError("closed profile evidence root and unique attempt are required")
    journal = root / "profile-attempts.jsonl"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    with os.fdopen(os.open(journal, flags, 0o600), "a", encoding="utf-8") as stream:
        stream.write(json.dumps({"attempt": attempt}) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return journal


def run_release_profile(args):
    if args.profile_inputs:
        print(json.dumps(profile_inputs(args)[2], sort_keys=True))
        return 0
    root = args.evidence_dir.resolve(strict=True)
    directory = root / args.attempt
    with real_lease(recovery=True) as lease:
        prior = _journal_state(lease)
        journal = append_profile_attempt(root, args.attempt)
        directory.mkdir(mode=0o700)
        profile, config, inputs = profile_inputs(args)
        try:
            completed = subprocess.run(
                [sys.executable, *PROFILE_PYTHON, PROFILE_ENTRYPOINT, "--profile-child", str(directory)], cwd=PROJECT_ROOT,
                env={"PATH": os.defpath, "LANG": "C.UTF-8", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                     "HOME": str(directory), "TMPDIR": str(directory)},
                input=json.dumps({"profile": profile, "config": config}).encode(),
                pass_fds=lease.pass_fds, check=False,
            )
        finally:
            if _journal_state(lease) != prior:
                raise ValueError("ordinary real runner state changed during the release profile")
        if completed.returncode:
            return completed.returncode
        if profile_inputs(args)[2] != inputs:
            raise ValueError("release profile inputs changed during execution")
        validate_profile_result(profile, json_object((directory / "operations.json").read_bytes()),
                                directory / "profile.xml")
        write_record(directory / "result.json", {
            "inputs": inputs, "attempt": args.attempt, "journal_sha256": sha256(journal.read_bytes()),
            "test": 0, "cleanup": 0,
        })
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--group-nodes-file", type=Path)
    selection.add_argument("--release-profile", choices=(SCHEDULE_PROFILE,))
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--tree")
    parser.add_argument("--profile-config", type=Path)
    parser.add_argument("--profile-wheels", type=Path)
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--attempt")
    parser.add_argument("--profile-inputs", action="store_true")
    args = parser.parse_args([] if argv is None else argv)
    if args.release_profile:
        if not all((args.base, args.tree, args.profile_config, args.profile_wheels, args.evidence_dir, args.attempt)):
            parser.error("release profile needs base, tree, configuration, pinned wheels, evidence directory and attempt")
        try:
            return run_release_profile(args)
        except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
            print(f"release profile refused ({type(exc).__name__})", file=sys.stderr)
            return 2
    if any((args.base, args.head, args.tree, args.profile_config, args.profile_wheels, args.evidence_dir, args.attempt, args.profile_inputs)):
        parser.error("profile arguments require --release-profile")
    warning_flags = [item for flag in build_warning_error_flags() for item in ("-W", flag)]
    base_command = [
        sys.executable,
        *warning_flags,
        "-m",
        "pytest",
        "-p",
        "tests.real_suite_outcomes",
        "-v",
        "-m",
        OPT_IN_REAL_TEST_CONTOUR.marker_expression,
    ]
    env = dict(os.environ)
    env.setdefault("PYTHONTRACEMALLOC", "5")
    env.setdefault("VM_HTTP_CLIENT_CLOSE_GRACE_SECONDS", "0.5")
    errors = configuration_errors(env)
    if errors:
        for error in errors:
            print(f"real suite configuration error: {error}", file=sys.stderr)
        return 2
    for name, configured in contour_inventory(env).items():
        print(f"real contour {name}: {'live' if configured else 'dead (not configured)'}", flush=True)
    commands = [
        [
            *base_command,
            "tests/",
            "-k",
            "not test_real_web_account_can_issue_bearer_and_call_tool",
        ],
        [
            *base_command,
            "tests/test_e2e_real.py::test_real_web_account_can_issue_bearer_and_call_tool",
        ],
    ]
    if args.group_nodes_file is not None:
        nodes = json.loads(args.group_nodes_file.read_text())
        if not isinstance(nodes, list) or not nodes or any(not isinstance(n, str) or not n.startswith("tests/") for n in nodes):
            print("invalid group node list", file=sys.stderr)
            return 2
        commands = [[*base_command, *nodes]]
    junit_dir = Path(env["REAL_JUNIT_DIR"]) if env.get("REAL_JUNIT_DIR") else None
    if junit_dir is not None:
        if not junit_dir.is_absolute() or not junit_dir.is_dir():
            print("real suite JUnit directory must exist and be absolute", file=sys.stderr)
            return 2
    totals = {key: 0 for key in ("passed", "failed", "skipped-not-configured", "skipped-error")}
    failed = False
    with tempfile.TemporaryDirectory(prefix="real-suite-outcomes-") as temp_dir:
        for index, command in enumerate(commands, 1):
            label = f"real-group-{index}" if args.group_nodes_file is None else "group"
            path = (junit_dir / f"{label}.outcome.json" if junit_dir is not None
                    else Path(temp_dir) / f"group-{index}.json")
            group_env = {**env, "PYTEST_REAL_OUTCOME_FILE": str(path)}
            if junit_dir is not None:
                if args.group_nodes_file is None:
                    diagnostic_dir = junit_dir / label
                    diagnostic_dir.mkdir()
                    group_env["REAL_JUNIT_DIR"] = str(diagnostic_dir)
                command = [*command, f"--junitxml={junit_dir / (label + '.xml')}"]
            path.unlink(missing_ok=True)
            completed = subprocess.run(command, env=group_env, check=False)
            if completed.returncode != 0:
                failed = True
            try:
                outcome = read_outcome(path)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"real suite group {index}: missing/invalid outcome ({type(exc).__name__})", file=sys.stderr)
                failed = True
                continue
            for key in totals:
                totals[key] += outcome["counts"][key]
            print(f"real suite group {index}: collected={outcome['collected']} "
                  + " ".join(f"{key}={outcome['counts'][key]}" for key in totals), flush=True)
            for nodeid in outcome["not_configured"]:
                print(f"skipped-not-configured: {nodeid}", flush=True)
            for nodeid in outcome["skip_errors"]:
                print(f"skipped-error: {nodeid}", flush=True)
            if outcome["counts"]["failed"] or outcome["counts"]["skipped-error"]:
                failed = True
    print("real suite total: " + " ".join(f"{key}={value}" for key, value in totals.items()), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--profile-child"]:
        site = profile_site_packages()
        if next(site.rglob("*.pyc"), None) is not None:
            raise SystemExit("the profile refuses unverified executable bytecode")
        sys.path.append(str(site))
        from scripts.schedule_release_probe import run_probe

        settings = json.load(sys.stdin)
        raise SystemExit(run_probe(settings["profile"], settings["config"], Path(sys.argv[2])))
    raise SystemExit(main(sys.argv[1:]))
