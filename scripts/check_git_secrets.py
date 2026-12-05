#!/usr/bin/env python3
"""Scan Git changes with pinned Gitleaks and emit only masked findings."""

import argparse
import csv
import io
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


IMAGE = (
    "ghcr.io/gitleaks/gitleaks:v8.30.1@"
    "sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
)
FINDINGS_EXIT = 42
SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
FINDING = re.compile(r"(?:WORKTREE|[a-f0-9]{40}|[a-f0-9]{64}) [a-zA-Z0-9_.-]+ [0-9]+ REDACTED")
REPORT_TEMPLATE = (
    "{{range .}}{{if .Commit}}{{.Commit}}{{else}}WORKTREE{{end}}"
    " {{.RuleID}} {{.StartLine}} REDACTED\n{{end}}"
)


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        env={**os.environ, "GIT_GRAFT_FILE": "/dev/null"}, stderr=subprocess.DEVNULL, text=True
    ).strip()


def revision(repo: Path, ref: str) -> str:
    if not SHA.fullmatch(ref) or git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}") != ref:
        raise ValueError("Invalid revision")
    return ref


def bind_mount(source: Path | str, target: Path | str, *, readonly: bool = True) -> str:
    buffer = io.StringIO()
    fields = ["type=bind", f"source={source}", f"target={target}"]
    if readonly:
        fields.append("readonly")
    csv.writer(buffer, lineterminator="").writerow(fields)
    return buffer.getvalue()


def scan_target(args: argparse.Namespace) -> list[str]:
    repo = args.repo
    if args.mode == "files":
        source = (repo / args.path).resolve(strict=True)
        if not source.is_relative_to(repo):
            raise ValueError("Path is outside the repository")
        destination = Path("/source") / source.relative_to(repo)
        mount = bind_mount(source, destination)
        return ["--mount", mount, IMAGE, "dir", str(destination)]

    if git(repo, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Git history is incomplete")
    git_dir = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    mount = bind_mount(git_dir, "/source")
    if args.mode == "history":
        refs = f"--all {git(repo, 'rev-parse', 'HEAD')}"
    else:
        base = revision(repo, args.base)
        head = revision(repo, args.head)
        refs = f"{base}..{head}"
    return ["--mount", mount, "--env", "GIT_DIR=/source", "--env", "GIT_NO_REPLACE_OBJECTS=1",
            "--env", "GIT_GRAFT_FILE=/scan/grafts-disabled", IMAGE, "git", "/source", f"--log-opts=--root --full-history -m --text {refs}"]


def ensure_image() -> None:
    inspect = subprocess.run(["docker", "image", "inspect", IMAGE],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if inspect.returncode:
        subprocess.run(["docker", "pull", "--quiet", IMAGE],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def scan(args: argparse.Namespace) -> int:
    args.repo = args.repo.resolve(strict=True)
    target = scan_target(args)
    ensure_image()
    with tempfile.TemporaryDirectory() as workdir:
        scratch = Path(workdir)
        (scratch / "policy.toml").write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
        (scratch / "ignore").touch()
        (scratch / "report.tmpl").write_text(REPORT_TEMPLATE, encoding="utf-8")
        run = subprocess.run([
            "docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only", "--log-driver=none",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--mount", bind_mount(scratch, "/scan", readonly=False),
            *target, "--config", "/scan/policy.toml", "--gitleaks-ignore-path", "/scan/ignore",
            "--ignore-gitleaks-allow", "--redact=100", "--exit-code", str(FINDINGS_EXIT),
            "--no-banner", "--log-level", "error",
            "--report-format", "template", "--report-template", "/scan/report.tmpl",
            "--report-path", "/scan/summary.txt",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        if run.returncode not in (0, FINDINGS_EXIT) or run.stderr.strip():
            raise ValueError("Unexpected scanner exit")
        rows = (scratch / "summary.txt").read_text(encoding="utf-8").splitlines()
        if bool(rows) != (run.returncode == FINDINGS_EXIT) or not all(FINDING.fullmatch(row) for row in rows):
            raise ValueError("Unexpected scanner report")
    if rows:
        print("\n".join(rows))
        print(f"Потенциальные секреты: {len(rows)}")
        return 1
    print("Потенциальных секретов не обнаружено.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    modes = parser.add_subparsers(dest="mode", required=True)
    incoming = modes.add_parser("incoming")
    incoming.add_argument("base")
    incoming.add_argument("head")
    modes.add_parser("history")
    files = modes.add_parser("files")
    files.add_argument("path", type=Path)
    try:
        return scan(parser.parse_args())
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Проверка секретов не завершилась. Проверьте Docker, полный checkout и Git SHA.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
