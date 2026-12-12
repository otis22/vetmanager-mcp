"""MCP and OAuth preflight probes for a locally bound candidate worker."""

import json
import urllib.error
import urllib.request


def stateless_protocol_ready(port: int) -> None:
    """Prove each new slot accepts discovery with and without an old session ID."""
    initialize = {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "deploy-preflight", "version": "1"},
    }
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for method, params in (("initialize", initialize), ("tools/list", {})):
        body = json.dumps({"jsonrpc": "2.0", "id": 1,
                           "method": method, "params": params}).encode()
        for headers in ({}, {"Mcp-Session-Id": "previous-worker-session"}):
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp", data=body, method="POST",
                headers={"Content-Type": "application/json",
                         "Accept": "application/json, text/event-stream", **headers},
            )
            try:
                with opener.open(request, timeout=10) as response:
                    raw = response.read(2_097_153).decode()
                    session_id = response.headers.get("mcp-session-id")
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
                raise RuntimeError(f"slot {port} failed stateless MCP preflight") from exc
            if len(raw) > 2_097_152:
                raise RuntimeError(f"slot {port} MCP preflight body is too large")
            data = next((line[6:] for line in raw.splitlines() if line.startswith("data: ")), raw)
            try:
                payload = json.loads(data)
            except ValueError as exc:
                raise RuntimeError(f"slot {port} returned invalid MCP preflight body") from exc
            result = payload.get("result", {}) if isinstance(payload, dict) else {}
            valid = (result.get("protocolVersion") == "2025-03-26" if method == "initialize"
                     else isinstance(result.get("tools"), list))
            if session_id or not valid:
                raise RuntimeError(f"slot {port} is not stateless MCP")



def has_bearer_metadata(challenge: str, expected: str) -> bool:
    scheme, separation, params = challenge.strip().partition(" ")
    if not separation or scheme.casefold() != "bearer":
        return False
    metadata = []
    for field in urllib.request.parse_http_list(params):
        key, equals, value = field.partition("=")
        if equals and key.strip().casefold() == "resource_metadata":
            metadata.append(value.strip())
    return metadata == [f'"{expected}"']


def oauth_origin_ready(port: int, origin: str) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    local = f"http://127.0.0.1:{port}"
    issuer_path = "/.well-known/oauth-authorization-server"
    resource_path = "/.well-known/oauth-protected-resource/mcp"
    with opener.open(local + issuer_path, timeout=5) as response:
        issuer = json.load(response)
    with opener.open(local + resource_path, timeout=5) as response:
        resource = json.load(response)
    require_oauth_metadata(issuer, resource, origin)
    request = urllib.request.Request(local + "/mcp",
                                     headers={"Authorization": "Bearer drcloudy-preflight-invalid-token"})
    try:
        with opener.open(request, timeout=5):
            pass
    except urllib.error.HTTPError as error:
        challenges = error.headers.get_all("WWW-Authenticate", [])
        if error.code == 401 and len(challenges) == 1 and has_bearer_metadata(challenges[0], origin + resource_path):
            return
    raise RuntimeError("DrCloudy MCP did not provide the expected bearer challenge")


def require_oauth_metadata(issuer: dict, resource: dict, origin: str) -> None:
    if (issuer.get("issuer") != origin or issuer.get("authorization_endpoint") != f"{origin}/oauth/authorize" or
            issuer.get("token_endpoint") != f"{origin}/oauth/token" or
            issuer.get("registration_endpoint") != f"{origin}/oauth/register" or
            resource.get("resource") != f"{origin}/mcp" or
            resource.get("authorization_servers") != [origin]):
        raise RuntimeError("DrCloudy OAuth metadata does not match the approved origin")
