"""Exercise the CI scanner in a disposable repository using a synthetic marker."""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path


SCANNER = Path(__file__).with_name("check_git_secrets.py")
MARKER = "ghp_" + "Aa9Bb8Cc7Dd6Ee5Ff4Gg3Hh2Jj1Kk0Lm9Nn8"
FILENAME = "synthetic-private-filename,513.env"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True, stderr=subprocess.DEVNULL).strip()


def commit(repo, title):
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "-m", title)
    return git(repo, "rev-parse", "HEAD")


def scan(repo, expected, *args, masked_commit=None):
    result = subprocess.run([sys.executable, SCANNER, "--repo", repo, *args],
                            capture_output=True, text=True, check=False)
    combined = result.stdout + result.stderr
    assert MARKER not in combined and FILENAME not in combined, "scanner exposed input"
    assert result.returncode == expected, f"scan {args[0]} returned {result.returncode}"
    if masked_commit is not None:
        assert re.search(rf"^{masked_commit} github-pat \d+ REDACTED$", combined, re.M), "masked finding missing"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("files", "incoming", "history", "merge"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as workdir:
        repo = Path(workdir) / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.name", "Synthetic test")
        git(repo, "config", "user.email", "synthetic@example.invalid")
        source = repo / FILENAME
        source.write_text(f"GITHUB_TOKEN={MARKER}\n")
        first = commit(repo, "root with synthetic fixture")
        git(repo, "config", "log.showRoot", "false")
        source.write_text("harmless=example\n")
        initial = commit(repo, "remove root fixture")
        source.write_text("harmless=changed\n")
        base = commit(repo, "update harmless value")
        if args.only in (None, "files"):
            scan(repo, 0, "files", FILENAME)
        source.write_text(f"GITHUB_TOKEN={MARKER}\n")
        (repo / ".gitleaks.toml").write_text('[allowlist]\nregexes = [".*"]\n')
        added = commit(repo, "add synthetic fixture")
        if args.only in (None, "files"):
            scan(repo, 1, "files", FILENAME, masked_commit="WORKTREE")
        source.unlink()
        removed = commit(repo, "remove synthetic fixture")
        binary = repo / "synthetic.dat"
        binary.write_bytes(b"\0GITHUB_TOKEN=" + MARKER.encode() + b"\n")
        binary_added = commit(repo, "add synthetic binary fixture")
        if args.only in (None, "incoming"):
            scan(repo, 1, "incoming", base, removed, masked_commit=added)
            git(repo, "replace", added, base)
            scan(repo, 1, "incoming", base, added, masked_commit=added)
            git(repo, "replace", "-d", added)
            grafts = repo / ".git" / "info" / "grafts"
            grafts.write_text(f"{removed}\n")
            scan(repo, 1, "incoming", base, removed, masked_commit=added)
            grafts.unlink()
            scan(repo, 1, "incoming", removed, binary_added, masked_commit=binary_added)
            scan(repo, 0, "incoming", initial, base)
            shallow = Path(workdir) / "shallow"
            git(repo, "clone", "--quiet", "--depth", "1", repo.as_uri(), str(shallow))
            scan(shallow, 2, "history")
            scan(repo, 2, "incoming", "0" * 40, removed)
        if args.only in (None, "history"):
            git(repo, "tag", "historic-fixture", added)
            git(repo, "reset", "--hard", base)
            scan(repo, 1, "history", masked_commit=added)
            scan(repo, 1, "history", masked_commit=first)
        if args.only in (None, "merge"):
            git(repo, "reset", "--hard", base)
            git(repo, "switch", "-c", "side")
            (repo / "side.txt").write_text("harmless\n")
            commit(repo, "side branch")
            git(repo, "switch", "main")
            git(repo, "merge", "--no-ff", "--no-commit", "side")
            source.write_text(f"GITHUB_TOKEN={MARKER}\n")
            merged = commit(repo, "merge with synthetic fixture")
            scan(repo, 1, "incoming", base, merged, masked_commit=merged)
    print("Проверки маскирования и диапазона Git пройдены.")


if __name__ == "__main__":
    main()
