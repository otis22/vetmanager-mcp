"""Read authoritative local host identity before relying on the RU launch lock."""

import os
from pathlib import Path
import socket
import struct


def kernel_processes():
    """Require a stable kernel process inventory, not entered process IDs."""
    if os.geteuid() != 0:
        raise ValueError("host_root_process_inventory_required")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.connect("/var/run/docker.sock")
        pid, uid, _gid = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if (pid <= 0 or uid != 0 or os.stat("/proc/self/ns/pid").st_ino != os.stat(f"/proc/{pid}/ns/pid").st_ino):
        raise ValueError("local_docker_host_pid_namespace_unconfirmed")
    before = {path.name for path in Path("/proc").iterdir() if path.name.isdecimal()}
    result = {}
    for identity in before:
        path = Path("/proc") / identity
        fields = (path / "stat").read_text().rsplit(")", 1)[1].split()
        parent, birth = int(fields[1]), fields[19]
        if fields[0] in {"Z", "X"} or int(fields[6]) & 0x200000:
            continue
        cwd = os.readlink(path / "cwd")
        argv = (path / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", errors="replace")
        again = (path / "stat").read_text().rsplit(")", 1)[1].split()
        if again[19] != birth:
            raise ValueError("host_process_identity_changed")
        result[int(identity)] = {"parent": parent, "birth": birth, "cwd": cwd, "argv": argv}
    after = {path.name for path in Path("/proc").iterdir() if path.name.isdecimal()}
    if before != after:
        raise ValueError("host_process_inventory_changed")
    for identity, item in result.items():
        fields = (Path("/proc") / str(identity) / "stat").read_text().rsplit(")", 1)[1].split()
        if fields[19] != item["birth"] or int(fields[1]) != item["parent"]:
            raise ValueError("host_process_identity_changed")
    return result


def no_legacy_launchers(root: Path):
    """Refuse an already running host launcher that predates the shared lock."""
    processes = kernel_processes()
    own = set()
    identity = os.getpid()
    while identity in processes:
        if identity in own:
            raise ValueError("host_process_ancestry_unconfirmed")
        own.add(identity)
        identity = processes[identity]["parent"]
    if os.getpid() not in own:
        raise ValueError("operator_process_identity_unconfirmed")
    prefix = str(root / "releases") + "/"
    for identity, item in processes.items():
        if identity not in own and (prefix in item["cwd"] or prefix in item["argv"]):
            raise ValueError("an_existing_ru_host_launcher_is_not_finished")
