#!/usr/bin/env python3
"""Check Git changes for secrets and private material with masked diagnostics."""

import argparse
import csv
import io
import os
import re
import subprocess
import sys
import tempfile
from html.entities import html5
from pathlib import Path
from string import punctuation


IMAGE = (
    "ghcr.io/gitleaks/gitleaks:v8.30.1@"
    "sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
)
FINDINGS_EXIT = 42
SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
FINDING = re.compile(r"(?:WORKTREE|[a-f0-9]{40}|[a-f0-9]{64}) [a-zA-Z0-9_.-]+ [0-9]+ REDACTED")
OBJECT_ID = rb"(?:[a-f0-9]{40}|[a-f0-9]{64})"
REGULAR_MODES = {b"100644", b"100755"}
BLOB_MODES = REGULAR_MODES | {b"120000"}
RAW_CHANGE = re.compile(
    rb":(000000|100644|100755|120000|160000) (000000|100644|100755|120000|160000) "
    rb"(" + OBJECT_ID + rb") (" + OBJECT_ID + rb") ([ADMT])"
)
HUNK = re.compile(rb"@@ -[0-9]+(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@(?: .*)?")
PUBLICATION_RULES = {
    "local-user-path": re.compile(
        rb"(?<![\w./\\-])(?:file:(?://(?:localhost)?)?|(?-i:-[IL]))?"
        rb"(?:/(?:home|Users)/[^/\s\x00]+|/?[a-z]:(?:/|\\{1,2})Users(?:/|\\{1,2})[^/\\\s\x00]+)",
        re.IGNORECASE,
    ),
    "private-dns-url": re.compile(
        rb"(?:(?<![a-z0-9+.-])[a-z][a-z0-9+.-]*://|(?<![\w./\\:+-])//"
        rb"|(?<=\]:)//)"
        rb"(?:[^/\s\x00@]+@)?"
        rb"(?:[a-z0-9-]+\.)+(?:internal|localdomain|local|lan|corp|intranet|private|home\.arpa)"
        rb"\.?(?![a-z0-9_.-])",
        re.IGNORECASE,
    ),
}
MARKDOWN_BACKSLASH_ESCAPE = rb"\\([" + re.escape(punctuation.encode("ascii")) + rb"])"
MARKDOWN_ESCAPE = re.compile(
    MARKDOWN_BACKSLASH_ESCAPE
    + rb"|&(?:#([0-9]{1,7})|#[xX]([0-9a-fA-F]{1,6})|([a-zA-Z][a-zA-Z0-9]{1,31}));"
)
MARKDOWN_LINE_PREFIX = re.compile(rb"[ \t]*(?:>[ \t]*)*")
MARKDOWN_DESTINATION_START = re.compile(MARKDOWN_BACKSLASH_ESCAPE + rb"|\][(:][ \t]*")
MARKDOWN_DESTINATION_TOKEN = re.compile(MARKDOWN_BACKSLASH_ESCAPE + rb"|[()<>\s\x00]")
ENV_EXAMPLES = {b".env.example", b".env.drcloudy.example"}
REPORT_TEMPLATE = (
    "{{range .}}{{if .Commit}}{{.Commit}}{{else}}WORKTREE{{end}}"
    " {{.RuleID}} {{.StartLine}} REDACTED\n{{end}}"
)


def git_bytes(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        env={**os.environ, "GIT_GRAFT_FILE": "/dev/null", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
        stderr=subprocess.DEVNULL,
    )


def git(repo: Path, *args: str) -> str:
    return git_bytes(repo, *args).decode().strip()


def revision(repo: Path, ref: str) -> str:
    if not SHA.fullmatch(ref) or git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}") != ref:
        raise ValueError("Invalid revision")
    return ref


def incoming_range(args: argparse.Namespace) -> tuple[str, str]:
    repo = args.repo
    base = revision(repo, args.base)
    head = revision(repo, args.head)
    if args.verify_origin_main:
        remote_main = git_bytes(repo, "ls-remote", "--exit-code", "origin", "refs/heads/main")
        if remote_main != base.encode() + b"\trefs/heads/main\n":
            raise ValueError("Base is not origin main")
    revision(repo, git(repo, "merge-base", base, head))
    return base, head


def publication_findings(repo: Path, base: str, head: str) -> list[str]:
    rows = []
    commits = git_bytes(repo, "rev-list", f"{base}..{head}").split(b"\n")
    if commits.pop():
        raise ValueError("Invalid commit list framing")
    for object_id in commits:
        commit = revision(repo, object_id.decode())
        headers, separator, message = git_bytes(repo, "cat-file", "commit", commit).partition(b"\n\n")
        if not separator or not re.fullmatch(rb"tree " + OBJECT_ID, headers.split(b"\n", 1)[0]):
            raise ValueError("Invalid commit object")
        parents = [line[7:].decode() for line in headers.split(b"\n")[1:] if line.startswith(b"parent ")]
        findings = set()
        for position, line in enumerate(message.split(b"\n"), 1):
            findings.update(publication_matches(line, "message", position))
        file_ordinal = 0
        for parent in parents or [None]:
            if parent is not None:
                revision(repo, parent)
            for path, change in publication_changes(repo, parent, commit):
                file_ordinal += 1
                if path is not None:
                    findings.update(publication_matches(path, "path", file_ordinal))
                for line_number, line in publication_lines(repo, *change):
                    findings.update(publication_matches(line, "content", f"{file_ordinal}:{line_number}"))
        rows.extend(f"{commit} {rule} {field} {position} REDACTED"
                    for rule, field, position in sorted(findings))
    return rows


def decode_markdown_escape(match: re.Match[bytes]) -> bytes:
    escaped, decimal, hexadecimal, name = match.groups()
    if escaped is not None:
        return escaped
    if name is not None:
        decoded = html5.get(name.decode("ascii") + ";")
        return decoded.encode("utf-8") if decoded is not None else match[0]
    codepoint = int(decimal, 10) if decimal is not None else int(hexadecimal, 16)
    if codepoint in (9, 10, 12, 13) or (
        0x20 <= codepoint <= 0x10FFFF
        and not (
            0x7F <= codepoint <= 0x9F
            or 0xD800 <= codepoint <= 0xDFFF
            or 0xFDD0 <= codepoint <= 0xFDEF
            or (codepoint & 0xFFFF) in (0xFFFE, 0xFFFF)
        )
    ):
        return chr(codepoint).encode("utf-8")
    return match[0]


def markdown_destination_end(value: bytes, start: int, angled: bool) -> tuple[int, bool]:
    depth = 0
    for match in MARKDOWN_DESTINATION_TOKEN.finditer(value, start):
        token = match[0]
        if len(token) != 1:
            continue
        if angled:
            if token in (b"<", b">", b"\n", b"\r", b"\x00"):
                return match.start(), token == b">"
        elif token == b"(":
            depth += 1
        elif token == b")" and depth:
            depth -= 1
        elif token not in (b"<", b">"):
            return match.start(), depth == 0
    return len(value), not angled and depth == 0


def match_markdown_destination(pattern: re.Pattern[bytes], value: bytes, position: int) -> tuple[int, bool]:
    angled = value[position:position + 1] == b"<"
    start = position + angled
    end, bounded = markdown_destination_end(value, start, angled)
    if not bounded:
        return end, False
    decoded = MARKDOWN_ESCAPE.sub(decode_markdown_escape, value[start:end])
    return end, pattern.match(decoded) is not None


def search_decoded_dns(pattern: re.Pattern[bytes], value: bytes) -> bool:
    if MARKDOWN_ESCAPE.search(value) is None:
        return False

    position = MARKDOWN_LINE_PREFIX.match(value).end()
    _, found = match_markdown_destination(pattern, value, position)
    if found:
        return True

    while match := MARKDOWN_DESTINATION_START.search(value, position):
        position = match.end()
        if match[1] is not None:
            continue
        position, found = match_markdown_destination(pattern, value, position)
        if found:
            return True
    return False


def publication_matches(value: bytes, field: str, position: int | str):
    for rule, pattern in PUBLICATION_RULES.items():
        if pattern.search(value) or (
            rule == "private-dns-url"
            and field in ("message", "content")
            and search_decoded_dns(pattern, value)
        ):
            yield rule, field, position
    if field == "path" and any(
        (part == b".env" or part.startswith(b".env.")) and part not in ENV_EXAMPLES
        for part in value.split(b"/")
    ):
        yield "private-env-file", field, position


def publication_changes(repo: Path, parent: str | None, commit: str):
    trees = ["--root", commit] if parent is None else [parent, commit]
    raw = git_bytes(repo, "diff-tree", "-r", "--raw", "--no-commit-id", "--no-abbrev", "-z",
                    "--no-renames", "--no-relative", "--ignore-submodules=none", *trees, "--")
    fields = raw.split(b"\0")
    if fields.pop() or len(fields) % 2:
        raise ValueError("Invalid raw diff framing")
    for metadata, path in zip(fields[::2], fields[1::2]):
        change = RAW_CHANGE.fullmatch(metadata)
        if change is None or not path:
            raise ValueError("Invalid raw diff entry")
        path.decode()
        old_mode, new_mode, old_id, new_id, status = change.groups()
        zero = b"0" * len(commit)
        if (len(old_id) != len(commit) or len(new_id) != len(commit)
                or (old_mode == b"000000") != (old_id == zero) or (new_mode == b"000000") != (new_id == zero)
                or (status == b"A") != (old_id == zero) or (status == b"D") != (new_id == zero)
                or (status == b"T") != (old_mode[:2] != new_mode[:2] and status in (b"M", b"T"))):
            raise ValueError("Inconsistent raw diff entry")
        yield (None if status == b"D" else path), (old_mode, new_mode, old_id.decode(), new_id.decode())


def read_blob(repo: Path, object_id: str) -> bytes:
    if git_bytes(repo, "cat-file", "-t", object_id) != b"blob\n":
        raise ValueError("Invalid blob type")
    return git_bytes(repo, "cat-file", "blob", object_id)


def publication_lines(repo: Path, old_mode: bytes, new_mode: bytes, old_id: str, new_id: str):
    if old_mode in REGULAR_MODES and new_mode in REGULAR_MODES and old_id != new_id:
        yield from added_blob_lines(repo, old_id, new_id)
        return
    if old_mode in BLOB_MODES:
        read_blob(repo, old_id)
    if new_mode in BLOB_MODES and (old_id != new_id or old_mode[:2] != new_mode[:2]):
        yield from enumerate(read_blob(repo, new_id).split(b"\n"), 1)


def added_blob_lines(repo: Path, old_id: str, new_id: str):
    diff = git_bytes(
        repo, "diff", "--patch", "--text", "--no-ext-diff", "--no-textconv", "--no-color",
        "--no-renames", "--unified=0", "--inter-hunk-context=0", "--full-index",
        "--src-prefix=a/", "--dst-prefix=b/", "--output-indicator-new=+",
        "--output-indicator-old=-", "--output-indicator-context= ", old_id, new_id, "--",
    )
    lines = diff.split(b"\n")
    old, new = old_id.encode(), new_id.encode()
    if (lines.pop() or lines[:4] != [b"diff --git a/" + old + b" b/" + new,
                                     b"index " + old + b".." + new + b" 100644",
                                     b"--- a/" + old, b"+++ b/" + new] or len(lines) < 6):
        raise ValueError("Invalid blob diff header")
    removed = added = position = 0
    for line in lines[4:]:
        hunk = HUNK.fullmatch(line)
        if hunk and not (removed or added):
            removed, position, added = (int(value or b"1") for value in hunk.groups())
            if not (removed or added) or (added and not position):
                raise ValueError("Invalid blob diff hunk")
        elif line.startswith(b"-") and removed:
            removed -= 1
        elif line.startswith(b"+") and added:
            yield position, line[1:]
            position += 1
            added -= 1
        elif line != rb"\ No newline at end of file":
            raise ValueError("Invalid blob diff body")
    if removed or added:
        raise ValueError("Incomplete blob diff")


def bind_mount(source: Path | str, target: Path | str, *, readonly: bool = True) -> str:
    buffer = io.StringIO()
    fields = ["type=bind", f"source={source}", f"target={target}"]
    if readonly:
        fields.append("readonly")
    csv.writer(buffer, lineterminator="").writerow(fields)
    return buffer.getvalue()


def scan_target(args: argparse.Namespace, incoming: tuple[str, str] | None) -> list[str]:
    repo = args.repo
    if args.mode == "files":
        source = (repo / args.path).resolve(strict=True)
        if not source.is_relative_to(repo):
            raise ValueError("Path is outside the repository")
        destination = Path("/source") / source.relative_to(repo)
        mount = bind_mount(source, destination)
        return ["--mount", mount, IMAGE, "dir", str(destination)]

    git_dir = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    mount = bind_mount(git_dir, "/source")
    if args.mode == "history":
        refs = f"--all {git(repo, 'rev-parse', 'HEAD')}"
    else:
        base, head = incoming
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
    if args.mode != "files" and git(args.repo, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Git history is incomplete")
    incoming = incoming_range(args) if args.mode == "incoming" else None
    target = scan_target(args, incoming)
    publication = publication_findings(args.repo, *incoming) if incoming is not None else []
    secrets = scan_secrets(target)
    if publication:
        print("\n".join(publication))
        return 1
    return secrets


def scan_secrets(target: list[str]) -> int:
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
    incoming.add_argument("--verify-origin-main", action="store_true")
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
