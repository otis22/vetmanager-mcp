#!/usr/bin/env python3
"""Bounded, authenticated availability probe for fixed worker and proxy routes."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SLOTS = ("mcp", "mcp2", "mcp3")
TIMEOUT_SECONDS = 4.0
MAX_HEALTH_BYTES = 65536


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def _open_no_redirect(request: Request, timeout: float):
    return build_opener(_NoRedirect()).open(request, timeout=timeout)


def _service_health_url(base: str) -> str:
    parsed = urlsplit(base)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ("", "/")
            or parsed.port not in (None, 443)):
        raise ValueError("SITE_BASE_URL must be an HTTPS origin")
    return base.rstrip("/") + "/healthz"


def _fetch_json(url: str, timeout: float) -> tuple[int, dict] | None:
    request = Request(url, headers={"Accept": "application/json"})
    try:
        with _open_no_redirect(request, timeout=timeout) as response:
            payload = response.read(MAX_HEALTH_BYTES + 1)
            if len(payload) > MAX_HEALTH_BYTES:
                return None
            body = json.loads(payload)
            return response.status, body if isinstance(body, dict) else {}
    except HTTPError as exc:
        return exc.code, {}
    except (URLError, TimeoutError, OSError):
        return None
    except (ValueError, json.JSONDecodeError):
        return 200, {}


def _configured_slots(count: str) -> tuple[str, ...]:
    if count not in ("1", "3"):
        raise ValueError("MCP_WORKER_SLOTS must be 1 or 3")
    return SLOTS[:int(count)]


def collect(
    base_url: str, token: str, authorization: str | None, *, worker_slots: str = "3",
) -> str | None:
    """Return only fixed, non-identifying metrics; None means authorization failed."""
    if not token or not hmac.compare_digest(authorization or "", "Bearer " + token):
        return None
    service_url = _service_health_url(base_url)
    slots = _configured_slots(worker_slots)
    targets = [(slot, f"http://{slot}:8000/readyz") for slot in slots]
    targets.append(("service", service_url))
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        responses = list(pool.map(lambda item: _fetch_json(item[1], TIMEOUT_SECONDS), targets))
    lines = ["# HELP vetmanager_worker_ready Worker readiness through independent probe.",
             "# TYPE vetmanager_worker_ready gauge",
             "# HELP vetmanager_service_healthz Nginx health route status.",
             "# TYPE vetmanager_service_healthz gauge",
             "# HELP vetmanager_probe_unknown Probe could not classify target state.",
             "# TYPE vetmanager_probe_unknown gauge"]
    unknown = []
    for slot, result in zip(slots, responses[:-1]):
        if result is None:
            unknown.append(slot)
            continue
        code, body = result
        ready = int(code == 200 and body.get("status") == "ok"
                    and body.get("probe") == "readiness")
        lines.append(f'vetmanager_worker_ready{{slot="{slot}"}} {ready}')
    if responses[-1] is None:
        unknown.append("service")
    else:
        code, body = responses[-1]
        route_ok = int(code == 200 and body.get("status") == "ok"
                       and body.get("probe") == "liveness")
        lines.append(f"vetmanager_service_healthz {route_ok}")
    lines.extend(f'vetmanager_probe_unknown{{slot="{slot}"}} 1' for slot in unknown)
    return "\n".join(lines) + "\n"


def main() -> None:
    base = os.environ["SITE_BASE_URL"]
    token = os.environ["METRICS_AUTH_TOKEN"]
    worker_slots = os.environ.get("MCP_WORKER_SLOTS", "3")
    _configured_slots(worker_slots)
    _service_health_url(base)
    if not token:
        raise RuntimeError("METRICS_AUTH_TOKEN is required")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/probe-metrics":
                self.send_error(404)
                return
            body = collect(base, token, self.headers.get("Authorization"), worker_slots=worker_slots)
            if body is None:
                self.send_error(403)
                return
            encoded = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *args: object) -> None:
            pass

    ThreadingHTTPServer(("0.0.0.0", 8003), Handler).serve_forever()


if __name__ == "__main__":
    main()
