"""Prepare and stage a checked EU image without using the RU release path."""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
import ipaddress
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit
import zipfile

from scripts.ci_scope import GitHub, SHA, valid_reuse
from scripts.drcloudy_source import IMAGE_RECORD, SOURCE_RECORD, archive_git_tree
from oauth_metadata import DEFAULT_SITE_BASE_URL

IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}\Z")
REQUIRED_JOBS = {"scope-and-reuse", "build-image", "inventory-preflight",
                 "fast-aggregate", "default", "postgres-activation-telemetry"} | {
                     f"fast ({shard})" for shard in range(12)
                 }
TRUSTED_REPOSITORY = "otis22/vetmanager-mcp"
GATE_FILES = (".github/workflows/test.yml", "Dockerfile", "pytest.ini", "warning_policy.py",
              "test_contours.py", "requirements/test.txt", "scripts/test_impact_map.json",
              "scripts/ci_scope.py", "scripts/ci_test_impact.py", "scripts/run_default_test_suite.py",
              "scripts/run_split_default_suite.py", "scripts/run_fast_test_suite.py",
              "scripts/split_default_gate.py", "scripts/offline_gate_manifest.py",
              "scripts/check_roadmap_structure.py", "scripts/check_stage190_compose.py",
              "scripts/check_stage384_compose_config.py", "scripts/check_stage424_postgres_results.py")
RELEASE_ROOT = "/opt/drcloudy"
DOCKER = ("docker", "--host", "unix:///var/run/docker.sock")


def run(argv, *, timeout=120, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout, **kwargs)


def address_set(host: str) -> set[str]:
    return {entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}


def host_for_origin(origin: str) -> str:
    parsed = urlsplit(origin)
    host = parsed.hostname or ""
    labels = host.split(".")
    if (parsed.scheme != "https" or origin != f"https://{host}" or len(labels) < 2 or
            len(host) > 253 or not any(char.isalpha() for char in labels[-1]) or
            not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in labels)):
        raise ValueError("DrCloudy origin must be a canonical HTTPS DNS origin")
    return host


@dataclass(frozen=True)
class Target:
    expected_origin: str
    expected_ipv4: str
    ssh_target: str

    def verify(self, origin: str, *, resolve=address_set) -> None:
        host = host_for_origin(origin)
        ip = str(ipaddress.IPv4Address(self.expected_ipv4))
        user, separator, address = self.ssh_target.partition("@")
        if (origin != self.expected_origin or origin == DEFAULT_SITE_BASE_URL or
                not separator or address != ip or not re.fullmatch(r"[a-z_][a-z0-9_-]*", user)):
            raise ValueError("DrCloudy SSH target and HTTPS origin do not match approved binding")
        if resolve(host) != {ip}:
            raise ValueError("DrCloudy DNS must resolve only to its approved IPv4")

    def ssh(self, known_hosts: Path, identity: Path | None = None) -> list[str]:
        if not known_hosts.is_file():
            raise ValueError("DrCloudy pinned SSH known_hosts file is required")
        args = ["ssh", "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "GlobalKnownHostsFile=/dev/null", "-o", "VerifyHostKeyDNS=no",
                "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "ConnectTimeout=10",
                "-o", f"UserKnownHostsFile={known_hosts.resolve()}"]
        if identity:
            args.extend(["-o", "IdentitiesOnly=yes", "-i", str(identity.resolve())])
        return [*args, self.ssh_target]


def check_remote_origin(target: Target, known_hosts: Path | None = None,
                        identity: Path | None = None, *, ssh: list[str] | None = None) -> None:
    target.verify(target.expected_origin, resolve=address_set)
    read_origin = """
from pathlib import Path
import os
import stat
p = Path('/opt/drcloudy/.env.drcloudy')
info = p.lstat()
if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
    raise SystemExit('DrCloudy private env file is required')
values = [line.partition('=')[2].strip() for line in p.read_text().splitlines()
          if line.partition('=')[0].strip() == 'SITE_BASE_URL']
if len(values) != 1:
    raise SystemExit('DrCloudy origin must be configured exactly once')
print(values[0])
"""
    command = ssh if ssh is not None else target.ssh(known_hosts or Path(""), identity)
    result = run([*command, "python3 -c " + shlex.quote(read_origin)])
    if result.stdout.strip() != target.expected_origin:
        raise ValueError("DrCloudy server origin does not match approved binding")


def usable_test_run(run_data: dict, jobs: list[dict], *, sha: str, repo_id: int,
                    workflow_id: int) -> bool:
    completed = {job.get("name") for job in jobs if job.get("conclusion") == "success"}
    return (
        run_data.get("repository", {}).get("id") == repo_id
        and run_data.get("head_repository", {}).get("id") == repo_id
        and run_data.get("workflow_id") == workflow_id
        and run_data.get("path") == ".github/workflows/test.yml"
        and run_data.get("event") in {"push", "workflow_dispatch"}
        and run_data.get("head_branch") == "main"
        and run_data.get("head_sha") == sha
        and run_data.get("run_attempt") == 1
        and run_data.get("status") == "completed" and run_data.get("conclusion") == "success"
        and REQUIRED_JOBS <= completed
    )


def current_main(api: GitHub) -> str:
    sha = api.get("/git/ref/heads/main")["object"]["sha"]
    if not SHA.fullmatch(sha):
        raise ValueError("Invalid trusted GitHub main reference")
    return sha


def run_jobs(api: GitHub, result: dict) -> list[dict]:
    run_id, attempt = result.get("id"), result.get("run_attempt")
    if not isinstance(run_id, int) or attempt != 1:
        return []
    return api.get(f"/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100").get("jobs", [])


def trusted_gate_blob(api: GitHub, checkout: Path, sha: str, main: str) -> str:
    required = {}
    for path in GATE_FILES:
        resolved = api.get(f"/contents/{path}?" + urlencode({"ref": main}))["sha"]
        actual = run(["git", "rev-parse", f"{sha}:{path}"], cwd=checkout).stdout.strip()
        if resolved != actual:
            raise RuntimeError(f"Trusted Tests configuration differs at {path}")
        required[path] = resolved
    return required[".github/workflows/test.yml"]


def proven_ci_tree(api: GitHub, sha: str, tree: str, workflow_blob: str) -> bool:
    repo_id = api.get("")["id"]
    workflow_id = api.get("/actions/workflows/test.yml")["id"]
    runs = api.get(f"/actions/workflows/test.yml/runs?branch=main&head_sha={sha}&status=success")
    for result in runs.get("workflow_runs", []):
        if usable_test_run(result, run_jobs(api, result), sha=sha,
                           repo_id=repo_id, workflow_id=workflow_id):
            return True

    main_tree_matches = None
    query = urlencode({"name": f"validated-tree-{tree}", "per_page": 100})
    for artifact in api.get(f"/actions/artifacts?{query}").get("artifacts", []):
        try:
            run_id = int(artifact["workflow_run"]["id"])
            result = api.get(f"/actions/runs/{run_id}")
            if (result.get("event") != "pull_request" or result.get("conclusion") != "success" or
                    result.get("run_attempt") != 1):
                continue
            tested_sha = api.artifact_commit(artifact["archive_download_url"])
            if sha not in {tested_sha, result["head_sha"]}:
                if main_tree_matches is None:
                    main_tree_matches = sha == current_main(api) and (
                        api.get(f"/git/commits/{sha}").get("tree", {}).get("sha") == tree
                    )
                if not main_tree_matches:
                    continue
            tested = api.get(f"/git/commits/{tested_sha}")
            producer = api.get("/contents/.github/workflows/test.yml?" +
                               urlencode({"ref": result["head_sha"]}))
            if not valid_reuse(tree, artifact, result, tested, producer["sha"], repo_id=repo_id,
                               workflow_id=workflow_id, expected_blob=workflow_blob, tested_sha=tested_sha):
                continue
            passed = {job.get("name") for job in run_jobs(api, result) if job.get("conclusion") == "success"}
            if REQUIRED_JOBS | {"validated-tree"} <= passed:
                return True
        except (KeyError, ValueError, TypeError, OSError, zipfile.BadZipFile):
            continue
    return False


def assert_checkout(sha: str, approved_tree: str, checkout: Path) -> None:
    if run(["git", "rev-parse", "HEAD"], cwd=checkout).stdout.strip() != sha:
        raise ValueError("Checkout HEAD is not the approved DrCloudy commit")
    if run(["git", "rev-parse", f"{sha}^{{tree}}"], cwd=checkout).stdout.strip() != approved_tree:
        raise ValueError("Checkout tree is not the approved DrCloudy tree")


def build_image(sha: str, source: Path) -> str:
    local_env = {"PATH": os.defpath}
    with TemporaryDirectory(prefix="drcloudy-build-") as directory:
        image_record = Path(directory) / "image-id"
        with source.open("rb") as archive:
            subprocess.run([*DOCKER, "build", "--target", "production", "--iidfile", str(image_record),
                            "--label", f"org.opencontainers.image.revision={sha}",
                            "--build-arg", f"ERROR_TRACKING_RELEASE={sha}", "-"],
                           stdin=archive, env=local_env, check=True, timeout=900)
        image = image_record.read_text().strip()
    if not IMAGE_ID.fullmatch(image):
        raise ValueError("Invalid built DrCloudy image ID")
    return image


def receive_archive(ssh: list[str], command: str, producer: list[str], *, cwd: Path,
                    env: dict[str, str] | None = None) -> None:
    with subprocess.Popen(producer, cwd=cwd, env=env, stdout=subprocess.PIPE) as archive:
        assert archive.stdout is not None
        try:
            subprocess.run([*ssh, command], stdin=archive.stdout, check=True, timeout=600)
        finally:
            archive.stdout.close()
        if archive.wait(timeout=30):
            raise RuntimeError("DrCloudy archive source failed")


def stage_artifact(checkout: Path, source: Path, sha: str, image: str, target: Target,
                   known_hosts: Path, identity: Path | None = None) -> None:
    if not SHA.fullmatch(sha) or not IMAGE_ID.fullmatch(image):
        raise ValueError("Invalid DrCloudy release identifiers")
    ssh = target.ssh(known_hosts, identity)
    check_remote_origin(target, ssh=ssh)
    with source.open("rb") as archive:
        digest = hashlib.file_digest(archive, "sha256").hexdigest()
    verification_script = run(["git", "show", f"{sha}:scripts/drcloudy_source.py"], cwd=checkout).stdout
    verification_script += "\nimport sys\nverify_source(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])\n"
    verify = "python3 -B -c " + shlex.quote(verification_script)
    release_dir = f"{RELEASE_ROOT}/releases/{sha}"
    local_docker = "env -i PATH=/usr/bin:/bin docker --host unix:///var/run/docker.sock"
    lock = f"flock -w 30 {RELEASE_ROOT}/release.lock /bin/bash -c "
    inspect_label = shlex.quote('{{index .Config.Labels "org.opencontainers.image.revision"}}')
    check_image = f'test "$({local_docker} image inspect --format {inspect_label} {image})" = {sha}; '
    check_bundle = (f'test "$(cat {release_dir}/{IMAGE_RECORD})" = {image}; ' + check_image +
                    f"{verify} {release_dir} {release_dir}/{SOURCE_RECORD} {digest}; ")
    existing = (f"set -eu; if [ -e {release_dir} ]; then " + check_bundle +
                "printf 'staged'; else printf 'missing'; fi")
    if run([*ssh, lock + shlex.quote(existing)]).stdout == "staged":
        return
    stage = (
        f"set -eu; umask 077; mkdir -p {RELEASE_ROOT}/releases; "
        f"if [ -e {release_dir} ]; then " + check_bundle + "cat >/dev/null; exit 0; fi; "
        f"tmp=$(mktemp -d {RELEASE_ROOT}/releases/.incoming.XXXXXX); "
        "trap 'rm -rf -- \"$tmp\"' EXIT; tar -xf - -C \"$tmp\"; mkdir \"$tmp/source\"; "
        f'printf "%s  %s\\n" {digest} "$tmp/source.tar" | sha256sum --check --status; '
        f"{local_docker} image load --input \"$tmp/image.tar\"; " + check_image +
        "tar --same-permissions --no-same-owner -xf \"$tmp/source.tar\" -C \"$tmp/source\"; "
        f"mv -- \"$tmp/source.tar\" \"$tmp/source/{SOURCE_RECORD}\"; "
        f"printf '%s\\n' {image} > \"$tmp/source/{IMAGE_RECORD}\"; "
        f'{verify} "$tmp/source" "$tmp/source/{SOURCE_RECORD}" {digest}; '
        f"mv -T -- \"$tmp/source\" {release_dir}"
    )
    local_env = {"PATH": os.defpath}
    with TemporaryDirectory(prefix="drcloudy-stage-") as directory:
        bundle = Path(directory)
        run([*DOCKER, "image", "save", "--output", str(bundle / "image.tar"), image],
            env=local_env, timeout=600)
        shutil.copyfile(source, bundle / "source.tar")
        receive_archive(ssh, lock + shlex.quote(stage), ["tar", "-cf", "-", "image.tar", "source.tar"],
                        cwd=bundle, env=local_env)


def deploy_local(target: Target, sha: str, generation: int, known_hosts: Path,
                 identity: Path | None = None) -> None:
    if generation < 0 or not SHA.fullmatch(sha):
        raise ValueError("Invalid DrCloudy cutover generation or commit")
    ssh = target.ssh(known_hosts, identity)
    check_remote_origin(target, ssh=ssh)
    command = (f"cd {RELEASE_ROOT}/releases/{sha} && python3 -B -m scripts.drcloudy_cutover deploy "
               f"--generation {generation} --sha {sha} --origin {shlex.quote(target.expected_origin)}")
    run([*ssh, command], timeout=900)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    parser.add_argument("tested_tree")
    parser.add_argument("--require-current-main", action="store_true")
    parser.add_argument("--stage", action="store_true")
    parser.add_argument("--deploy-generation", type=int)
    parser.add_argument("--known-hosts", type=Path)
    parser.add_argument("--identity", type=Path)
    args = parser.parse_args()
    checkout = Path.cwd()
    if args.deploy_generation is not None and not args.stage:
        parser.error("--deploy-generation requires --stage")
    if args.stage and args.known_hosts is None:
        parser.error("--stage requires --known-hosts")
    if not SHA.fullmatch(args.sha) or not SHA.fullmatch(args.tested_tree):
        raise SystemExit("DrCloudy requires full commit and tree IDs")
    assert_checkout(args.sha, args.tested_tree, checkout)
    api = GitHub(TRUSTED_REPOSITORY, os.environ["GITHUB_TOKEN"])
    main_sha = current_main(api)
    if args.require_current_main and main_sha != args.sha:
        raise SystemExit("GitHub main moved before DrCloudy release")
    expected_blob = trusted_gate_blob(api, checkout, args.sha, main_sha)
    if not proven_ci_tree(api, args.sha, args.tested_tree, expected_blob):
        raise SystemExit("Required GitHub Tests evidence is missing for the exact DrCloudy tree")
    target = None
    if args.stage:
        target = Target(os.environ["DRCLOUDY_TARGET_ORIGIN"], os.environ["DRCLOUDY_TARGET_IPV4"],
                        os.environ["DRCLOUDY_SSH_TARGET"])
        check_remote_origin(target, args.known_hosts, args.identity)
    with TemporaryDirectory(prefix="drcloudy-tree-") as directory:
        source = Path(directory) / "source.tar"
        archive_git_tree(checkout, args.tested_tree, source)
        image = build_image(args.sha, source)
        if target is not None:
            stage_artifact(checkout, source, args.sha, image, target, args.known_hosts, args.identity)
    if target is not None:
        if args.deploy_generation is not None:
            latest_main = current_main(api)
            if args.require_current_main and latest_main != args.sha:
                raise SystemExit("GitHub main moved before DrCloudy cutover")
            expected_blob = trusted_gate_blob(api, checkout, args.sha, latest_main)
            if not proven_ci_tree(api, args.sha, args.tested_tree, expected_blob):
                raise SystemExit("Required DrCloudy Tests evidence changed before cutover")
            deploy_local(target, args.sha, args.deploy_generation, args.known_hosts, args.identity)
    print(image)


if __name__ == "__main__":
    main()
