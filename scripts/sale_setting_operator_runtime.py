"""Bounded evidence and isolated client code for a manual host operation."""

import hashlib
import re
from pathlib import Path

GUARD_FILES = (
    "sale_setting_attempts.py", "sale_setting_receipts.py", "sale_setting_recovery.py", "storage_models.py",
    "storage.py", "auth/vetmanager.py", "vetmanager_auth.py", "token_scopes.py",
    "tool_access_registry.py", "cache_write_barrier.py", "vm_transport/cache_policy.py",
    "scripts/sale_setting_recovery_reader.py", "scripts/sale_setting_operator_runtime.py",
    "scripts/sale_setting_operator_ru.py", "scripts/sale_setting_ru_history.py",
    "scripts/sale_setting_host_proof.py",
    "tools/warehouse.py", "tools/crud_helpers.py", "vetmanager_client.py",
    "runtime_auth.py", "pet_status_confirmation.py", "write_admission.py", "server.py",
    "alembic/versions/20261226_000036_sale_setting_attempts.py",
)
CONTROLLER_FILES = (
    "scripts/drcloudy_cutover.py", "scripts/drcloudy_state.py", "scripts/drcloudy_start.py",
    "scripts/drcloudy_release.py", "scripts/deploy_mcp_probe.py",
)
REVISION = "20261226_000036"


def files_digest(root: Path, names) -> str:
    """Bind named source files without importing or disclosing their contents."""
    digest = hashlib.sha256()
    for name in sorted(names):
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("unconfirmed_source_file")
        digest.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def stopped_workers(workers: list[dict], expected_ids: list[str], project: str, *, services=("mcp",)) -> str:
    """Require authoritative complete Docker stop and one shared named data volume."""
    if len(workers) != len(expected_ids) or {item.get("Id") for item in workers} != set(expected_ids):
        raise ValueError("writer_inventory_changed")
    volumes = set()
    found_services = []
    for item in workers:
        if not re.fullmatch(r"[0-9a-f]{64}", item.get("Id", "")):
            raise ValueError("invalid_container_identity")
        labels = item.get("Config", {}).get("Labels", {})
        found_services.append(labels.get("com.docker.compose.service"))
        state = item.get("State", {})
        host = item.get("HostConfig", {})
        if (labels.get("com.docker.compose.project") != project
                or labels.get("com.docker.compose.service") not in services
                or labels.get("com.docker.compose.oneoff") not in {"False", "false"}
                or state.get("Status") != "exited"
                or any(state.get(field) is not False for field in ("Running", "Restarting", "Paused", "Dead"))
                or type(state.get("Pid")) is not int or state["Pid"] != 0
                or host.get("RestartPolicy", {}).get("Name") != "no"
                or host.get("Privileged") is not False
                or "SYS_ADMIN" in (host.get("CapAdd") or [])):
            raise ValueError("writer_termination_or_restart_fence_unconfirmed")
        mounts = [mount for mount in item.get("Mounts", []) if mount.get("Destination") == "/app/data"]
        if (len(mounts) != 1 or mounts[0].get("Type") != "volume"
                or mounts[0].get("RW") is not True or not mounts[0].get("Name")):
            raise ValueError("shared_data_volume_unconfirmed")
        volumes.add(mounts[0]["Name"])
    if len(found_services) != len(services) or set(found_services) != set(services):
        raise ValueError("incomplete_writer_service_set")
    if len(volumes) != 1:
        raise ValueError("writers_use_different_data_volumes")
    return volumes.pop()


def stopped_state(before: dict, after: dict, request_names: list[str], expected_request: str | None = None):
    """Require the one standard published-to-stopped transition without an intervening operation."""
    if (before.get("phase") != "public" or before.get("candidate") is not None
            or type(before.get("generation")) is not int
            or after.get("phase") != "stopped" or after.get("candidate") is not None
            or after.get("generation") != before["generation"] + 1
            or before.get("current") != after.get("current")
            or before.get("previous") != after.get("previous")
            or len(request_names) != 1
            or expected_request is not None and request_names != [expected_request]):
        raise ValueError("published_stop_transition_unconfirmed")


IMAGE_PROBE = r'''
import ast,hashlib,json,sys
from pathlib import Path
root=Path('/app')
names=json.loads(sys.argv[1])
revisions=[]
for path in (root/'alembic/versions').glob('*.py'):
    if path.name=='__init__.py':continue
    tree=ast.parse(path.read_text())
    found=[]
    for node in tree.body:
        plain=isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='revision' for t in node.targets)
        annotated=isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id=='revision'
        if plain or annotated:
            value=ast.literal_eval(node.value)
            if not isinstance(value,str):raise ValueError('unknown revision')
            found.append(value)
    if len(found)!=1:raise ValueError('unconfirmed migration revision')
    revisions.extend(found)
if not revisions or len(revisions)!=len(set(revisions)):raise ValueError('incomplete revision inventory')
digest=hashlib.sha256()
complete=True
for name in sorted(names):
    path=root/name
    if path.is_symlink() or not path.is_file():complete=False;break
    digest.update(name.encode()+b'\0'+path.read_bytes()+b'\0')
print(json.dumps({'revisions':sorted(revisions),'guard_digest':digest.hexdigest() if complete else None}))
'''

SQL_CLIENT = r'''
import asyncio,json,os,sys
import asyncpg
from storage import get_database_url
async def run():
    query=sys.argv[1]
    operation=os.environ['SALE_SETTING_OPERATION_ID']
    connection=await asyncpg.connect(get_database_url().replace('postgresql+asyncpg:','postgresql:'),
        server_settings={'application_name':'mcp-sale-'+operation},timeout=10)
    try:
        async with connection.transaction():
            rows=await connection.fetch(query)
        result=[str(row['attempt_id']) for row in rows]
    finally:
        await connection.close()
    print(json.dumps({'sql_acknowledged':True,'attempt_ids':result}))
asyncio.run(run())
'''
