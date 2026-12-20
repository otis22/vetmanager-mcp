"""Exercise the CI scanner in a disposable repository using a synthetic marker."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


SCANNER = Path(__file__).with_name("check_git_secrets.py")
MARKER = "ghp_" + "Aa9Bb8Cc7Dd6Ee5Ff4Gg3Hh2Jj1Kk0Lm9Nn8"
FILENAME = "synthetic-private-filename,513.env"
PRIVATE_PATH = "/" + "home" + "/synthetic-person/draft.txt"
PRIVATE_HOST = "synthetic-publication" + "." + "local"
PRIVATE_URL = "https://" + PRIVATE_HOST + "/draft"
PRIVATE_NAME = "." + "env"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True, stderr=subprocess.DEVNULL).strip()


def commit(repo, title):
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "-m", title)
    return git(repo, "rev-parse", "HEAD")


def scan(repo, expected, *args, masked_commit=None, scanner=SCANNER, cwd=None, hidden=(), case=None, timeout=None):
    label = case or args[0]
    try:
        result = subprocess.run([sys.executable, scanner, "--repo", repo, *args],
                                cwd=cwd, capture_output=True, text=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AssertionError(f"{label} exceeded its deadline") from None
    combined = result.stdout + result.stderr
    assert all(value not in combined for value in (MARKER, FILENAME, *hidden)), f"{label} exposed input"
    assert result.returncode == expected, f"{label} returned {result.returncode}, expected {expected}"
    if masked_commit is not None:
        assert re.search(rf"^{masked_commit} github-pat \d+ REDACTED$", combined, re.M), "masked finding missing"

    return result


def publication_scan(repo, expected, base, head, case, *, hidden=(), finding=None, positions=(), verify=False,
                     scanner=SCANNER, cwd=None, timeout=None, rule=None):
    options = ("--verify-origin-main",) if verify else ()
    result = scan(
        repo, expected, "incoming", *options, base, head, case=case, scanner=scanner, cwd=cwd, timeout=timeout,
        hidden=(PRIVATE_PATH, "synthetic-person", PRIVATE_HOST, PRIVATE_URL, PRIVATE_NAME, "Traceback", "fatal:", *hidden),
    )
    if finding:
        sha, field = finding
        rule = rule or {
            "content": "local-user-path",
            "message": "private-dns-url",
            "path": "private-env-file",
        }[field]
        prefix = rf"{sha} {rule} {field} "
        rows = [row for stream in (result.stdout, result.stderr) for row in stream.splitlines()
                if re.match(prefix, row)]
        if positions:
            assert len(rows) == len(positions), f"{case} returned {len(rows)} masked findings, expected {len(positions)}"
            for position in positions:
                assert any(re.fullmatch(rf"{prefix}{position} REDACTED", row) for row in rows), (
                    f"{case} missing expected masked position"
                )
        else:
            number = r"[1-9]\d*"
            position = rf"{number}:{number}" if field == "content" else number
            assert any(re.fullmatch(rf"{prefix}{position} REDACTED", row) for row in rows), (
                f"{case} missing rule and position"
            )
    return result


def add_publication_fixture(repo, filename, content, title):
    (repo / filename).write_bytes(content)
    return commit(repo, title)


def publication_files(repo, base):
    git(repo, "switch", "--detach", base)
    path_bytes = PRIVATE_PATH.encode()
    filename = "publication-fixture.txt"
    added = add_publication_fixture(repo, filename, path_bytes, "add synthetic publication fixture")
    publication_scan(repo, 1, base, added, "new private path", hidden=(filename,), finding=(added, "content"))

    git(repo, "switch", "--detach", base)
    git(repo, "commit", "--allow-empty", "-qm", PRIVATE_URL)
    message = git(repo, "rev-parse", "HEAD")
    publication_scan(repo, 1, base, message, "local DNS in message", finding=(message, "message"))

    neutral_name = "harmless-settings.txt"
    before_rename = add_publication_fixture(repo, neutral_name, b"example=value\n", "add harmless settings")
    git(repo, "mv", neutral_name, PRIVATE_NAME)
    renamed = commit(repo, "rename settings")
    (repo / PRIVATE_NAME).unlink()
    removed = commit(repo, "remove renamed settings")
    publication_scan(repo, 1, before_rename, removed, "renamed and removed file",
                     hidden=(neutral_name,), finding=(renamed, "path"))

    git(repo, "switch", "--detach", added)
    copied_name = "copied.txt"
    copied = add_publication_fixture(repo, copied_name, (repo / filename).read_bytes(), "copy unchanged bytes")
    publication_scan(repo, 1, added, copied, "copied unchanged bytes",
                     hidden=(filename, copied_name), finding=(copied, "content"))

    git(repo, "switch", "--detach", added)
    safe_name = "relocated.txt"
    git(repo, "mv", filename, safe_name)
    moved = commit(repo, "relocate unchanged bytes")
    publication_scan(repo, 1, added, moved, "unchanged bytes under a safe name",
                     hidden=(filename, safe_name), finding=(moved, "content"))

    git(repo, "switch", "--detach", added)
    (repo / filename).unlink()
    (repo / filename).symlink_to(PRIVATE_PATH)
    type_changed = commit(repo, "change file type with the same bytes")
    publication_scan(repo, 1, added, type_changed, "changed type",
                     hidden=(filename,), finding=(type_changed, "content"))

    git(repo, "switch", "--detach", base)
    binary_name = "publication-fixture.dat"
    binary = add_publication_fixture(repo, binary_name, b"\0\n" + path_bytes, "add binary fixture")
    publication_scan(repo, 1, base, binary, "binary blob", hidden=(binary_name,), finding=(binary, "content"))

    link_name = "publication-link"
    link = repo / link_name
    link.symlink_to(PRIVATE_PATH)
    linked = commit(repo, "store synthetic link")
    assert git(repo, "show", f"{linked}:{link_name}") == PRIVATE_PATH, "unexpected stored link target"
    link.unlink()
    link.symlink_to("README.md")
    publication_scan(repo, 1, binary, linked, "stored link target",
                     hidden=(link_name,), finding=(linked, "content"))
    link.unlink()
    return added


def publication_blob_edits(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-edit.txt"
    original = PRIVATE_PATH.encode() + b"\nold public line\n"
    before_edit = add_publication_fixture(repo, name, original, "store synthetic baseline text")
    safe_edit = add_publication_fixture(
        repo, name, original.replace(b"old public", b"new public"), "edit only public text",
    )
    publication_scan(repo, 0, before_edit, safe_edit, "unchanged baseline marker", hidden=(name,))

    edited = add_publication_fixture(
        repo, name, (repo / name).read_bytes() + PRIVATE_PATH.encode() + b"\n", "append synthetic marker",
    )
    publication_scan(repo, 1, safe_edit, edited, "modified blob", hidden=(name,),
                     finding=(edited, "content"), positions=("1:3",))


def publication_baseline_deletion(repo, base):
    git(repo, "switch", "--detach", base)
    before_delete = add_publication_fixture(repo, PRIVATE_NAME, b"example=value\n", "store baseline settings")
    (repo / PRIVATE_NAME).unlink()
    removed = commit(repo, "delete settings present only in base")
    publication_scan(repo, 0, before_delete, removed, "baseline-only private filename deletion")


def publication_file_uri(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-uri.txt"
    locator = "file" + "://" + PRIVATE_PATH
    added = add_publication_fixture(repo, name, locator.encode() + b"\n", "add synthetic file URI")
    publication_scan(repo, 1, base, added, "file URI", hidden=(name, locator),
                     finding=(added, "content"), positions=("1:1",), rule=r"[a-z][a-z0-9-]*")


def publication_json_windows_path(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-path.json"
    components = ("Users", "synthetic-person", "draft.txt")
    relative = "\\".join(("..", *components))
    clean_json = json.dumps({"path": relative})
    clean = add_publication_fixture(repo, name, (clean_json + "\n").encode(), "add relative JSON path")
    publication_scan(repo, 0, base, clean, "relative Windows path in JSON", hidden=(name, relative, clean_json))

    absolute = "\\".join(("C" + ":", *components))
    private_json = json.dumps({"path": absolute})
    added = add_publication_fixture(repo, name, (private_json + "\n").encode(), "add absolute JSON path")
    publication_scan(repo, 1, clean, added, "JSON-escaped Windows path",
                     hidden=(name, absolute, json.dumps(absolute)[1:-1], private_json),
                     finding=(added, "content"), positions=("1:1",))


def publication_compiler_paths(repo, base, flag):
    git(repo, "switch", "--detach", base)
    name = "synthetic-compiler-options.txt"
    relative = "../" + PRIVATE_PATH.lstrip("/")
    clean = add_publication_fixture(
        repo, name, f"cc {flag}{relative}\ncc {flag} {relative}\n".encode(), "add relative compiler paths",
    )
    publication_scan(repo, 0, base, clean, f"{flag} relative paths", hidden=(name, relative))

    options = f"cc {flag}{PRIVATE_PATH}\ncc {flag} {PRIVATE_PATH}\n"
    added = add_publication_fixture(repo, name, options.encode(), "add absolute compiler paths")
    publication_scan(repo, 1, clean, added, f"{flag} absolute paths", hidden=(name,),
                     finding=(added, "content"), positions=("1:1", "1:2"))


def publication_markdown_network_path(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-links.md"
    public_links = (
        b"[Relative guide](./guide.md)\n[Public guide](//example.com/docs)\n"
        b"[Relative reference]:./guide.md\n[Public reference]://example.com/docs\n"
    )
    clean = add_publication_fixture(repo, name, public_links, "add public Markdown links")
    publication_scan(repo, 0, base, clean, "public Markdown links", hidden=(name,))

    network_path = "/" + "/" + PRIVATE_HOST + "/draft"
    private_link = f"[Synthetic guide]({network_path})\n".encode()
    added = add_publication_fixture(repo, name, public_links + private_link, "add synthetic Markdown network path")
    publication_scan(repo, 1, clean, added, "private Markdown network path", hidden=(name, network_path),
                     finding=(added, "content"), positions=("1:5",), rule="private-dns-url")

    private_reference = f"[Synthetic reference]:{network_path}\n".encode()
    referenced = add_publication_fixture(
        repo, name, public_links + private_link + private_reference, "add synthetic Markdown reference",
    )
    publication_scan(repo, 1, added, referenced, "private Markdown reference definition", hidden=(name, network_path),
                     finding=(referenced, "content"), positions=("1:6",), rule="private-dns-url")


def publication_markdown_reference_forms(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-reference-forms.md"
    network_path = "/" + "/" + PRIVATE_HOST + "/draft"
    public_links = (
        "[Public reference]://example.com/docs\n\n"
        "[Relative reference]:./guide.md\n\n"
        f"[Public DNS suffix control]://{PRIVATE_HOST}.example.com/docs\n\n"
        f"[Relative double slash control]:docs{network_path}\n"
    )
    clean = add_publication_fixture(repo, name, public_links.encode(), "add public reference controls")
    publication_scan(repo, 0, base, clean, "public and relative Markdown references", hidden=(name, network_path))

    private_links = (
        f"\n> [Quoted reference]:{network_path}\n\n"
        f"- [Listed reference]:{network_path}\n\n"
        f"[Multiline reference\ncontinued]:{network_path}\n"
    )
    added = add_publication_fixture(
        repo, name, (public_links + private_links).encode(), "add synthetic Markdown reference forms",
    )
    publication_scan(repo, 1, clean, added, "private Markdown reference forms", hidden=(name, network_path),
                     finding=(added, "content"), positions=("1:9", "1:11", "1:14"), rule="private-dns-url")


def publication_markdown_encoded_destinations(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-encoded-links.md"
    label, dot, suffix = PRIVATE_HOST.rpartition(".")
    escaped_slash, escaped_dot = "\\" + "/", "\\" + dot
    named_slash, named_dot = "&" + "sol;", "&" + "period;"
    numeric_slash, numeric_dot = "&" + "#47;", "&" + "#x2e;"
    escaped_host = label + escaped_dot + suffix
    network = "/" + "/"
    public_links = (
        f"[Public inline]({named_slash}/example{escaped_dot}com/docs)",
        f"[Relative reference]:.{escaped_slash}guide.md",
        f"[Relative embedded host](docs/{numeric_slash}{escaped_host}/docs)",
        f"[Doubled escape]({network}{label}\\{escaped_dot}{suffix}/docs)",
        f"[Nested entity]:&amp;sol;/{escaped_host}/docs",
        f"[Unterminated entity](/&#47{escaped_host}/docs)",
        f"[Public DNS suffix]:{network}{escaped_host}.example.com/docs",
        f"[Extended DNS label]({network}{escaped_host}-guide.example.com/docs)",
    )
    public_markdown = "\n\n".join(public_links) + "\n\n"
    clean = add_publication_fixture(repo, name, public_markdown.encode(), "add safe encoded Markdown destinations")
    publication_scan(repo, 0, base, clean, "safe encoded Markdown destinations", hidden=(name,))

    private_destinations = (
        f"/{escaped_slash}{escaped_host}/docs",
        f"{escaped_slash}/{label}{dot}{suffix}/docs",
        f"{named_slash}/{label}{named_dot}{suffix}/docs",
        f"/{numeric_slash}{label}{numeric_dot}{suffix}/docs",
        f"{network}{escaped_host}{named_dot}/docs",
    )
    mixed_inline, mixed_reference, named_reference, numeric_inline, trailing_dot = private_destinations
    private_links = (
        f"[Escaped inline]({mixed_inline})",
        f"[Escaped reference]:{mixed_reference}",
        f"[Named reference]:{named_reference}",
        f"[Numeric inline]({numeric_inline})",
        f"[Trailing DNS dot]({trailing_dot})",
    )
    markdown = public_markdown + "\n\n".join(private_links) + "\n"
    added = add_publication_fixture(repo, name, markdown.encode(), "add encoded private Markdown destinations")
    first = len(public_markdown.splitlines()) + 1
    positions = tuple(f"1:{first + 2 * index}" for index in range(len(private_links)))
    publication_scan(repo, 1, clean, added, "encoded private Markdown destinations",
                     hidden=(name, *private_destinations), finding=(added, "content"),
                     positions=positions, rule="private-dns-url")


def publication_markdown_decoded_boundary(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-markdown-boundary.md"
    slash, opening_parenthesis = "&" + "sol;", "&" + "lpar;"
    network = slash + slash + PRIVATE_HOST + "/draft"
    relative = f"[Relative guide](docs{opening_parenthesis}{network})\n\n"
    clean = add_publication_fixture(repo, name, relative.encode(), "add relative Markdown destination")
    mixed = relative + f"[Synthetic network guide]({network})\n"
    added = add_publication_fixture(repo, name, mixed.encode(), "add synthetic network destination")
    publication_scan(repo, 1, clean, added, "encoded network destination at link boundary",
                     hidden=(name, network), finding=(added, "content"), positions=("1:3",), rule="private-dns-url")
    publication_scan(repo, 0, base, clean, "encoded parenthesis inside relative destination", hidden=(name, network))


def publication_markdown_balanced_destination(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-markdown-destination.md"
    label, _, suffix = PRIVATE_HOST.rpartition(".")
    network = "/" + "/" + label + "&" + "period;" + suffix + "/draft"
    relative = (
        f"[Balanced relative](docs(guide){network})\n"
        f"[Relative inside parentheses](docs(guide{network}))\n"
        f"[Nested relative](docs(guide(part)){network})\n"
        f"[Angle relative](<docs(guide){network}>)\n\n"
    )
    clean = add_publication_fixture(repo, name, relative.encode(), "add relative Markdown punctuation")
    mixed = relative + f"[Balanced network]({network}(guide))\n[Angle network](<{network}(guide(part))>)\n"
    added = add_publication_fixture(repo, name, mixed.encode(), "add network Markdown punctuation")
    publication_scan(repo, 1, clean, added, "network destinations with literal parentheses",
                     hidden=(name, network), finding=(added, "content"),
                     positions=("1:6", "1:7"), rule="private-dns-url")
    publication_scan(repo, 0, base, clean, "relative destinations with literal parentheses", hidden=(name, network))

    safe_multiline = mixed + f"\n[Relative continuation](\n  docs(guide){network})\n"
    continued = add_publication_fixture(repo, name, safe_multiline.encode(), "add relative Markdown continuation")
    publication_scan(repo, 0, added, continued, "relative Markdown destination on the next line", hidden=(name, network))

    private_multiline = (
        f"\n[Inline continuation](\n  <{network}>)\n\n"
        f"[Reference continuation]:\n  {network}\n\n"
        f"> [Quoted reference continuation]:\n> {network}\n\n"
        f"> > [Nested reference continuation]:\n> > <{network}>\n"
    )
    resumed = add_publication_fixture(
        repo, name, (safe_multiline + private_multiline).encode(), "add network Markdown continuations",
    )
    publication_scan(repo, 1, continued, resumed, "network Markdown destinations on the next line",
                     hidden=(name, network), finding=(resumed, "content"),
                     positions=("1:13", "1:16", "1:19", "1:22"), rule="private-dns-url")


def publication_positions(repo, base):
    git(repo, "switch", "--detach", base)
    names = ("synthetic-first.txt", "synthetic-second.txt")
    for name in names:
        (repo / name).write_bytes(b"synthetic heading\n" + PRIVATE_PATH.encode() + b"\n")
    added = commit(repo, "add two synthetic files with matching line positions")
    publication_scan(repo, 1, base, added, "same line in two files", hidden=names,
                     finding=(added, "content"), positions=("1:2", "2:2"))


def publication_long_line(repo, base):
    git(repo, "switch", "--detach", base)
    name = "synthetic-long-line.txt"
    line = b"a" * (128 * 1024) + b" " + PRIVATE_URL.encode() + b"\n"
    added = add_publication_fixture(repo, name, line, "add long synthetic line with a trailing URL")
    publication_scan(repo, 1, base, added, "long alphabetic line", hidden=(name, "a" * 50),
                     finding=(added, "content"), positions=("1:1",), rule="private-dns-url", timeout=8)


def commit_tree(repo, tree_commit, title, *parents):
    parent_args = [arg for parent in parents for arg in ("-p", parent)]
    return git(repo, "commit-tree", f"{tree_commit}^{{tree}}", *parent_args, "-m", title)


def publication_merges(repo, base, bad):
    git(repo, "switch", "--detach", base)
    filename = "publication-fixture.txt"
    left = commit_tree(repo, base, "left side", base)
    right = commit_tree(repo, base, "right side", base)
    resolution = commit_tree(repo, bad, "merge resolution", left, right)
    publication_scan(repo, 1, base, resolution, "merge resolution",
                     hidden=(filename,), finding=(resolution, "content"))

    keep_file = commit_tree(repo, bad, "keep baseline tree", bad)
    remove_file = commit_tree(repo, base, "remove baseline file on second side", bad)
    for label, parents in (("first", (remove_file, keep_file)), ("second", (keep_file, remove_file))):
        merged = commit_tree(repo, keep_file, "merge restores baseline tree", *parents)
        publication_scan(repo, 1, bad, merged, f"merge change relative to {label} parent",
                         hidden=(filename,), finding=(merged, "content"))

    side_added = commit_tree(repo, bad, "add file on side branch", right)
    side_removed = commit_tree(repo, base, "remove file on side branch", side_added)
    merged = commit_tree(repo, base, "merge clean side tip", left, side_removed)
    publication_scan(repo, 1, base, merged, "intermediate side commit",
                     hidden=(filename,), finding=(side_added, "content"))

    root = commit_tree(repo, bad, "independent synthetic root")
    publication_scan(repo, 2, base, root, "unrelated history", hidden=(filename,))
    merged = commit_tree(repo, base, "merge independent root with two related parents", left, right, root)
    publication_scan(repo, 1, base, merged, "incoming independent root",
                     hidden=(filename,), finding=(root, "content"))


def publication_errors(repo, base):
    git(repo, "switch", "--detach", base)
    invalid_name_prefix = "synthetic-unreadable-name-"
    invalid_name = os.fsdecode(invalid_name_prefix.encode() + b"\xff")
    invalid = add_publication_fixture(repo, invalid_name, b"harmless\n", "add unreadable name")
    bad_name = publication_scan(repo, 2, base, invalid, "invalid filename",
                                hidden=(invalid_name_prefix, "error:"))

    git(repo, "switch", "--detach", base)
    filename = "synthetic-missing-object.txt"
    damaged = add_publication_fixture(repo, filename, PRIVATE_PATH.encode(), "add blob to be removed")
    blob = git(repo, "rev-parse", f"{damaged}:{filename}")
    git_dir = Path(git(repo, "rev-parse", "--absolute-git-dir"))
    (git_dir / "objects" / blob[:2] / blob[2:]).unlink()
    failed = subprocess.run(
        ["git", "-C", repo, "cat-file", "blob", blob], capture_output=True, text=True, check=False,
    )
    assert failed.returncode and failed.stderr.strip(), "fixture did not produce a Git error"
    missing = publication_scan(repo, 2, base, damaged, "missing blob",
                               hidden=(filename, blob, failed.stderr.strip(), "error:"))
    assert missing.stderr.strip() and missing.stderr == bad_name.stderr, "expected common safe diagnostic"
    assert missing.stdout == bad_name.stdout, "expected common safe output"


def publication_push(repo, origin, base, fork, bad, scanner):
    git(repo, "remote", "add", "origin", origin.as_uri())
    assert git(repo, "remote", "get-url", "--all", "origin") == origin.as_uri(), "unexpected read URL"
    assert git(repo, "remote", "get-url", "--push", "--all", "origin") == origin.as_uri(), "unexpected push URL"
    git(repo, "update-ref", "refs/remotes/origin/main", fork)
    git(repo, "branch", "bad-publication", bad)
    git(repo, "switch", "-c", "publication", fork)
    (repo / "guide").mkdir()
    clean_name = "guide/example.md"
    clean = add_publication_fixture(
        repo, clean_name, b"See ../README.md and https://example.com/docs.\n", "add public documentation",
    )
    assert git(repo, "merge-base", base, clean) == fork and base != fork, "branch must be behind main"
    publication_scan(repo, 2, fork, clean, "existing base differs from origin main",
                     verify=True, scanner=scanner, cwd=scanner.parent)

    git(repo, "config", "push.followTags", "true")
    git(repo, "tag", "-a", "synthetic-publication-tag", "-m", "synthetic annotated tag", clean)
    main_ref = f"refs/heads/main {base}"
    ref_format = "--format=%(refname) %(objectname)"
    assert git(origin, "for-each-ref", ref_format) == main_ref, "unexpected initial origin refs"
    destination = "refs/heads/publication"
    for candidate, expected, finding in ((bad, 1, (bad, "content")), (clean, 0, None)):
        checked = publication_scan(
            repo, expected, base, candidate, "publication before push", verify=True, finding=finding,
            scanner=scanner, cwd=scanner.parent, hidden=(clean_name, "publication-fixture.txt"),
        )
        expected_refs = main_ref
        if checked.returncode == 0:
            later = add_publication_fixture(repo, "later.txt", b"later\n", "advance HEAD after checking")
            assert later != candidate, "HEAD did not move"
            git(repo, "push", "--quiet", "--no-follow-tags", "--recurse-submodules=no",
                "origin", f"{candidate}:{destination}")
            expected_refs += f"\n{destination} {candidate}"
        assert git(origin, "for-each-ref", ref_format) == expected_refs, "unexpected refs after publication"
    return clean


def publication_bare(workdir, origin, repo, base, clean, bad, scanner):
    bare = workdir / "trusted.git"
    git(workdir, "clone", "--bare", "--no-local", "--quiet", origin.as_uri(), str(bare))
    assert git(bare, "rev-parse", "--is-bare-repository") == "true", "expected standalone bare repository"
    publication_scan(bare, 0, base, clean, "standalone clean range", scanner=scanner, cwd=scanner.parent)
    git(bare, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", repo.as_uri(), bad)
    publication_scan(bare, 1, base, bad, "standalone private range",
                     scanner=scanner, cwd=scanner.parent, hidden=("publication-fixture.txt",), finding=(bad, "content"))


def publication_repo(workdir):
    repo = workdir / "repo"
    repo.mkdir()
    git(repo, "init", "--template=", "-q", "-b", "main")
    git(repo, "config", "user.name", "Synthetic test")
    git(repo, "config", "user.email", "synthetic@example.invalid")
    fork = add_publication_fixture(repo, "README.md", b"Synthetic repository\n", "synthetic common base")
    base = add_publication_fixture(repo, "main.txt", b"public\n", "advance main")
    return repo, fork, base


def publication(workdir):
    repo, fork, base = publication_repo(workdir)
    publication_blob_edits(repo, base)
    publication_baseline_deletion(repo, base)
    publication_file_uri(repo, base)
    publication_json_windows_path(repo, base)
    for flag in ("-I", "-L"):
        publication_compiler_paths(repo, base, flag)
    publication_markdown_network_path(repo, base)
    publication_markdown_reference_forms(repo, base)
    publication_markdown_encoded_destinations(repo, base)
    publication_markdown_decoded_boundary(repo, base)
    publication_markdown_balanced_destination(repo, base)
    publication_positions(repo, base)
    publication_long_line(repo, base)
    bad = publication_files(repo, base)
    publication_merges(repo, base, bad)
    origin = workdir / "origin.git"
    git(workdir, "clone", "--bare", "--no-local", "--quiet", repo.as_uri(), str(origin))
    trusted = workdir / "trusted"
    trusted.mkdir()
    scanner = trusted / SCANNER.name
    scanner.write_bytes(SCANNER.read_bytes())
    clean = publication_push(repo, origin, base, fork, bad, scanner)
    publication_bare(workdir, origin, repo, base, clean, bad, scanner)
    publication_errors(repo, base)


def run_publication(case=None):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_SYSTEM=os.devnull,
        GIT_ALLOW_PROTOCOL="file",
        GIT_AUTHOR_DATE="2000-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2000-01-01T00:00:00Z",
    )
    try:
        with tempfile.TemporaryDirectory() as workdir:
            if case is None:
                publication(Path(workdir))
            else:
                repo, _, base = publication_repo(Path(workdir))
                case(repo, base)
    except AssertionError as error:
        raise SystemExit(str(error)) from None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise SystemExit("Synthetic publication fixture could not be exercised") from None
    print("Синтетические проверки публикации пройдены.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("files", "incoming", "history", "merge", "publication", "publication-long-line"))
    args = parser.parse_args()
    if args.only == "publication":
        run_publication()
        return
    if args.only == "publication-long-line":
        run_publication(publication_long_line)
        return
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
    if args.only is None:
        run_publication()


if __name__ == "__main__":
    main()
