"""Materialize the exact Git tree and verify its immutable staged contents."""

from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tarfile

SOURCE_RECORD = ".drcloudy-source.tar"
IMAGE_RECORD = ".drcloudy-image-id"
MODES = {b"100644": 0o644, b"100755": 0o755}


def archive_git_tree(checkout: Path, tree: str, output: Path) -> None:
    entries = subprocess.run(["git", "ls-tree", "-r", "-z", tree], cwd=checkout,
                             capture_output=True, check=True, timeout=30).stdout.split(b"\0")
    with subprocess.Popen(["git", "cat-file", "--batch"], cwd=checkout,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as blobs:
        assert blobs.stdin is not None and blobs.stdout is not None
        with tarfile.open(output, "w") as archive:
            for entry in filter(None, entries):
                metadata, path = entry.split(b"\t", 1)
                mode, kind, oid = metadata.split()
                name = PurePosixPath(path.decode())
                if (kind != b"blob" or mode not in MODES or name.is_absolute() or
                        ".." in name.parts or name.as_posix() in {SOURCE_RECORD, IMAGE_RECORD}):
                    raise ValueError(f"Unsupported DrCloudy release tree entry: {name}")
                blobs.stdin.write(oid + b"\n")
                blobs.stdin.flush()
                actual, object_type, length = blobs.stdout.readline().split()
                if actual != oid or object_type != b"blob":
                    raise RuntimeError("Git returned an unexpected release blob")
                member = tarfile.TarInfo(name.as_posix())
                member.mode = MODES[mode]
                member.size = int(length)
                archive.addfile(member, blobs.stdout)
                if blobs.stdout.read(1) != b"\n":
                    raise RuntimeError("Unexpected Git blob size")
        blobs.stdin.close()
        if blobs.wait(timeout=30):
            raise RuntimeError("Git failed to produce the approved DrCloudy tree")


def verify_source(root: Path, source: Path, digest: str) -> None:
    if not stat.S_ISREG(source.lstat().st_mode):
        raise RuntimeError("Staged DrCloudy source archive is not a regular file")
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise RuntimeError("Staged DrCloudy source archive does not match the approved tree")
    expected = {SOURCE_RECORD, IMAGE_RECORD}
    with tarfile.open(source, "r") as archive:
        for member in archive:
            relative = PurePosixPath(member.name)
            path = root / relative
            if (not member.isfile() or relative.is_absolute() or ".." in relative.parts or
                    not stat.S_ISREG(path.lstat().st_mode) or
                    stat.S_IMODE(path.stat().st_mode) != member.mode):
                raise RuntimeError("Staged DrCloudy source metadata changed")
            content = archive.extractfile(member)
            assert content is not None
            with path.open("rb") as actual, content:
                if hashlib.file_digest(actual, "sha256").digest() != hashlib.file_digest(content, "sha256").digest():
                    raise RuntimeError("Staged DrCloudy source contents changed")
            expected.add(relative.as_posix())
    observed = {path.relative_to(root).as_posix() for path in root.rglob("*")
                if path.is_symlink() or not path.is_dir()}
    if observed - expected:
        raise RuntimeError("Staged DrCloudy source contains unexpected files")
