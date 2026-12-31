import asyncio
import os
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import urlencode

import httpx

from exceptions import (
    HostResolutionTimeoutError,
    AuthError,
    NotFoundError,
    VetmanagerError,
    VetmanagerUpstreamUnavailable,
    VetmanagerTimeoutError,
)
import cache_write_barrier
from host_resolver import resolve_vetmanager_host
from observability_logging import RUNTIME_LOGGER
from request_cache import REQUEST_CACHE
from request_auth import get_bearer_token
from request_context import get_current_request_context
from domain_validation import validate_domain as validate_runtime_domain
from runtime_auth import get_current_runtime_credentials, resolve_runtime_credentials
from service_metrics import (
    record_rest_unmapped_read,
    record_upstream_failure,
    record_upstream_request,
)
from tool_access_registry import SCOPE_DENIED_ERROR_CODE, get_presets_granting_scope
from token_scopes import REQUEST_NOT_MAPPED, is_cash_expense_order_path, required_scope_for_request
from upstream_transport import classify_http_status, classify_transport_error
from vetmanager_auth import VetmanagerAuthContext

_pet_status_internal_read: ContextVar[str | None] = ContextVar(
    "pet_status_internal_read", default=None)


@contextmanager
def allow_pet_status_internal_read(path: str):
    """Allow one exact pet or clinic GET while handling a pets.write call."""
    if not (path.startswith("/rest/api/pet/") or path.startswith("/rest/api/clinics/")):
        raise ValueError("Unsupported internal pet status read")
    token = _pet_status_internal_read.set(path)
    try:
        yield
    finally:
        _pet_status_internal_read.reset(token)
from vm_transport.breaker import (
    BREAKER_COOLDOWN_SECONDS as _BREAKER_COOLDOWN_SECONDS,
    BREAKER_FAILURE_THRESHOLD as _BREAKER_FAILURE_THRESHOLD,
    BREAKER_WINDOW_SECONDS as _BREAKER_WINDOW_SECONDS,
    DomainBreaker as _DomainBreaker,
    _breakers,
    _breakers_global_lock,
    breaker_record_failure as _breaker_record_failure,
    breaker_record_success as _breaker_record_success,
    check_breaker_allows as _check_breaker_allows,
    force_breaker_open,
    get_breaker as _get_breaker,
    get_breaker_state,
    reset_breakers,
)
from vm_transport.cache_policy import (
    CACHE_TTL_SECONDS,
    CACHE_TTL_SHORT_SECONDS,
    SHORT_TTL_ENTITIES as _SHORT_TTL_ENTITIES,
    entity_from_path as _entity_from_path_fn,
    get_cache_entities,
    ttl_for_entity,
)
from vm_transport.pool import (
    HTTP_LIMITS as _HTTP_LIMITS,
    REQUEST_TIMEOUTS as _REQUEST_TIMEOUTS,
    _shared_http_client_lock,
    _shared_http_clients,
    current_loop_key as _current_loop_key,
    get_shared_http_client as _get_shared_http_client,
    reset_shared_http_client,
)
from vm_transport.retry import (
    BACKOFF_BASE_SECONDS as _BACKOFF_BASE_SECONDS,
    BACKOFF_MAX_SECONDS as _BACKOFF_MAX_SECONDS,
    MAX_RETRIES_READ,
    MAX_RETRIES_WRITE,
    RETRY_AFTER_MAX_SECONDS as _RETRY_AFTER_MAX_SECONDS,
    RETRY_STATUS_CODES as _RETRY_STATUS_CODES,
    backoff_seconds as _backoff_seconds,
    parse_retry_after as _parse_retry_after,
)

REQUEST_GAP_SECONDS = 0.05
READ_REQUEST_BUDGET_SECONDS = 30.0
_READ_REQUEST_MIN_REMAINING_SECONDS = 0.25




__all__ = [
    "CACHE_TTL_SECONDS",
    "CACHE_TTL_SHORT_SECONDS",
    "MAX_RETRIES_READ",
    "MAX_RETRIES_WRITE",
    "REQUEST_GAP_SECONDS",
    "VetmanagerClient",
    "VetmanagerError",
    "_BACKOFF_BASE_SECONDS",
    "_BACKOFF_MAX_SECONDS",
    "_BREAKER_COOLDOWN_SECONDS",
    "_BREAKER_FAILURE_THRESHOLD",
    "_BREAKER_WINDOW_SECONDS",
    "_DomainBreaker",
    "_HTTP_LIMITS",
    "_REQUEST_TIMEOUTS",
    "_RETRY_AFTER_MAX_SECONDS",
    "_RETRY_STATUS_CODES",
    "_SHORT_TTL_ENTITIES",
    "_backoff_seconds",
    "_breaker_record_failure",
    "_breaker_record_success",
    "_breakers",
    "_breakers_global_lock",
    "_check_breaker_allows",
    "_current_loop_key",
    "_entity_from_path_fn",
    "_get_breaker",
    "_get_shared_http_client",
    "_parse_retry_after",
    "_shared_http_client_lock",
    "_shared_http_clients",
    "force_breaker_open",
    "get_breaker_state",
    "get_shared_http_client_state",
    "reset_breakers",
    "reset_shared_http_client",
    "resolve_runtime_credentials",
    "ttl_for_entity",
]


def get_shared_http_client_state() -> dict:
    """Return an aggregate snapshot of the per-loop shared-client pool.

    Stage 106.7 (H21 fix): previously read a dead module-level sentinel
    (`_shared_http_client`, always None after the stage 103d split) and
    returned misleading `{"exists": False, "closed": True}` even when
    N live per-loop clients existed. Now reports observable facts about
    the real `_shared_http_clients` dict:

    - `loop_keys`: loop ids registered in the pool.
    - `open_count`: number of non-closed `AsyncClient` instances.
    - `current_loop_registered`: whether the running loop has a client.
    """
    current_key = _current_loop_key()
    return {
        "loop_keys": [id(loop) for loop in _shared_http_clients.keys()],
        "open_count": sum(1 for c in _shared_http_clients.values() if not c.is_closed),
        "current_loop_registered": current_key is not None and current_key in _shared_http_clients,
    }




def _masked_secret(value: str) -> str:
    if not value:
        return "***"
    if len(value) <= 4:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


class VetmanagerClient:
    """Async Vetmanager REST API client.

    Each instance is bound to a specific (domain, api_key) pair,
    enabling multi-tenant usage: create a new instance per request.

    Credentials source:
      Authorization: Bearer <service_token> from the current MCP request.
    """

    def __init__(self) -> None:
        if get_current_runtime_credentials() is None:
            get_bearer_token()
        self._vetmanager_auth: VetmanagerAuthContext | None = None
        self._domain: str | None = None
        self._api_key: str | None = None
        self._auth_source: str | None = None
        self._account_id: int | None = None
        self._bearer_token_id: int | None = None
        self._connection_id: int | None = None
        self._scopes: tuple[str, ...] = ()
        self._base_url: str | None = None
        self._last_request_started_at = 0.0
        self._pace_lock = asyncio.Lock()
        self._credentials_lock = asyncio.Lock()
        self.last_outbound_correlation_id: str | None = None
        self.last_response_status_code: int | None = None
        self.captured_post_response: Any = None
        self.generated_outbound_correlation = False
        self.prepared_correlation_id: str | None = None
        self._write_dispatch_started = False

    def prepare_generated_correlation(self) -> None:
        """Reserve a safe id before host resolution; dispatch remains unstarted."""
        self.generated_outbound_correlation = True
        self.prepared_correlation_id = str(uuid.uuid4())

    async def _ensure_runtime_credentials(self) -> None:
        """Resolve runtime credentials lazily from bearer auth."""
        if self._domain and self._api_key:
            return
        async with self._credentials_lock:
            if self._domain and self._api_key:
                return
            resolved = await resolve_runtime_credentials()
            self._vetmanager_auth = VetmanagerAuthContext(
                auth_mode=resolved.vetmanager_auth.auth_mode,
                domain=validate_runtime_domain(resolved.domain),
                credential=resolved.vetmanager_auth.credential,
                credential_header=resolved.vetmanager_auth.credential_header,
                app_name=resolved.vetmanager_auth.app_name,
            )
            self._domain = self._vetmanager_auth.domain
            self._api_key = self._vetmanager_auth.api_key
            self._auth_source = resolved.source
            self._account_id = resolved.account_id
            self._bearer_token_id = resolved.bearer_token_id
            self._connection_id = resolved.connection_id
            self._scopes = resolved.scopes

    def _api_key_fingerprint(self) -> str:
        if not self._vetmanager_auth:
            raise AuthError("Runtime credentials are not initialized.", status_code=401)
        return self._vetmanager_auth.api_key_fingerprint()

    def _canonical_url(self, base_url: str, params: dict | None) -> str:
        if not params:
            return base_url
        pairs: list[tuple[str, str]] = []
        for key, value in params.items():
            if isinstance(value, (list, tuple)):
                for item in value:
                    pairs.append((str(key), str(item)))
            else:
                pairs.append((str(key), str(value)))
        pairs.sort(key=lambda item: (item[0], item[1]))
        query = urlencode(pairs, doseq=True)
        return f"{base_url}?{query}"

    def _cache_key(self, method: str, full_url: str) -> str:
        account_segment = f"acct:{self._account_id}" if self._account_id is not None else "acct:none"
        return f"{method.upper()}|{full_url}|{self._api_key_fingerprint()}|{account_segment}"

    def _entity_from_path(self, path: str) -> str:
        return _entity_from_path_fn(path)

    @staticmethod
    def _should_cache_get(path: str) -> bool:
        normalized = path.split("?", 1)[0].strip("/")
        lowered = normalized.lower()
        if lowered in {"rest/api/report/startreport", "rest/api/report/reportfile"}:
            return False
        parts = normalized.split("/")
        if (
            len(parts) == 4
            and parts[0].lower() == "rest"
            and parts[1].lower() == "api"
            and parts[2] == "report-ai-job"
        ):
            return False
        return True

    def _entity_tag(self, path: str) -> str:
        if not self._domain:
            raise AuthError("Runtime credentials are not initialized.", status_code=401)
        return f"{self._domain}:{self._entity_from_path(path)}"

    async def _pace_requests(self) -> None:
        """Enforce minimal wait between sequential HTTP requests for one client."""
        async with self._pace_lock:
            now = time.monotonic()
            gap = now - self._last_request_started_at
            if gap < REQUEST_GAP_SECONDS:
                await asyncio.sleep(REQUEST_GAP_SECONDS - gap)
            self._last_request_started_at = time.monotonic()

    async def _resolve_host(self) -> str:
        await self._ensure_runtime_credentials()
        if self._base_url is not None:
            return self._base_url
        if not self._domain:
            raise VetmanagerError("Missing Vetmanager domain in runtime credentials.")
        await self._pace_requests()
        generated = getattr(self, "generated_outbound_correlation", False)
        context = {} if generated else get_current_request_context()
        self._base_url = await resolve_vetmanager_host(
            self._domain,
            correlation_id=(getattr(self, "prepared_correlation_id", None) if generated
                            else context.get("correlation_id")),
        )
        return self._base_url

    def _headers(self) -> dict[str, str]:
        if not self._vetmanager_auth:
            raise AuthError("Runtime credentials are not initialized.", status_code=401)
        headers = self._vetmanager_auth.build_headers()
        generated_correlation = getattr(self, "generated_outbound_correlation", False)
        ctx = {} if generated_correlation else get_current_request_context()
        correlation_id = ctx.get("correlation_id") if ctx else None
        generated_id = (getattr(self, "prepared_correlation_id", None) or str(uuid.uuid4())
                        if generated_correlation else uuid.uuid4().hex)
        self.last_outbound_correlation_id = correlation_id or generated_id
        headers["X-Correlation-ID"] = self.last_outbound_correlation_id
        return headers

    def _require_scope(self, method: str, path: str) -> None:
        required_scope = required_scope_for_request(method, path)
        if (method.upper() == "GET" and required_scope in {"pets.read", "reference.read"}
                and "pets.write" in self._scopes and _pet_status_internal_read.get()
                and path == _pet_status_internal_read.get()):
            return
        if required_scope == REQUEST_NOT_MAPPED:
            RUNTIME_LOGGER.warning(
                "rest_scope_request_not_mapped",
                extra={"event": "rest_scope_request_not_mapped", "http_method": method.upper()},
            )
            raise AuthError(
                "This operation is not available through this service.",
                status_code=403,
                error_code=SCOPE_DENIED_ERROR_CODE,
            )
        if required_scope is None:
            record_rest_unmapped_read()
            entity = "/".join(path.split("?", 1)[0].strip("/").split("/")[:3])
            RUNTIME_LOGGER.warning(
                "rest_scope_unmapped_read",
                extra={"event": "rest_scope_unmapped_read", "entity": entity},
            )
            return
        if required_scope not in self._scopes:
            granting = get_presets_granting_scope(required_scope)
            grants = f" Access presets that include it: {', '.join(granting)}." if granting else ""
            raise AuthError(
                f"This operation exists, but this token's access does not cover it: "
                f"it requires the '{required_scope}' scope.{grants}"
                " Ask your account administrator for a token with that access;"
                " repeating the call with the current token will fail the same way.",
                status_code=403,
                error_code=SCOPE_DENIED_ERROR_CODE,
            )

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if method.upper() == "GET" and kwargs.get("retry", True):
            read_deadline = time.monotonic() + READ_REQUEST_BUDGET_SECONDS
            budget = asyncio.timeout_at(read_deadline)
            try:
                async with budget:
                    return await self._request_core(
                        method, path, _read_deadline=read_deadline,
                        _read_budget=budget, **kwargs
                    )
            except TimeoutError as exc:
                if not budget.expired():
                    raise
                raise VetmanagerTimeoutError(
                    "Vetmanager request time budget was exhausted. Please retry shortly."
                ) from exc
        if os.environ.get("MCP_WORKER_SLOTS") != "3" or method.upper() not in {
            "POST", "PUT", "DELETE", "PATCH",
        }:
            return await self._request_core(method, path, **kwargs)
        await self._ensure_runtime_credentials()
        self._require_scope(method, path)
        tag = cache_write_barrier.tag_hash(
            domain=self._domain or "", entity=self._entity_from_path(path))
        try:
            await cache_write_barrier.begin_write(tag)
        except Exception as exc:
            RUNTIME_LOGGER.error("Cache write barrier unavailable", extra={
                "event_name": "cache_write_barrier_unavailable",
                "error_class": type(exc).__name__,
            })
            raise VetmanagerUpstreamUnavailable(
                "Storage is unavailable; the write was not sent to Vetmanager.") from exc
        self._write_dispatch_started = False
        try:
            result = await self._request_core(method, path, **kwargs)
        except VetmanagerError as exc:
            if (not self._write_dispatch_started or
                    exc.status_code is not None and 400 <= exc.status_code < 500):
                await self._finish_cache_write_barrier(tag)
            else:
                RUNTIME_LOGGER.warning("Cache write outcome needs verification", extra={
                    "event_name": "cache_write_outcome_unconfirmed",
                    "error_class": type(exc).__name__,
                })
            raise
        except BaseException as exc:
            if not self._write_dispatch_started:
                await self._finish_cache_write_barrier(tag)
            else:
                RUNTIME_LOGGER.warning("Cache write outcome needs verification", extra={
                    "event_name": "cache_write_outcome_unconfirmed",
                    "error_class": type(exc).__name__,
                })
            raise
        await self._finish_cache_write_barrier(tag)
        return result

    @staticmethod
    async def _finish_cache_write_barrier(tag: str) -> None:
        try:
            await asyncio.shield(cache_write_barrier.finish_write(tag))
        except Exception as exc:
            RUNTIME_LOGGER.error("Cache write barrier remains active", extra={
                "event_name": "cache_write_barrier_finish_failed",
                "error_class": type(exc).__name__,
            })

    async def _cache_generation(self, entities: tuple[str, ...]) -> int | tuple[int, ...] | None:
        versions = []
        for entity in entities:
            version = await cache_write_barrier.read_generation(
                cache_write_barrier.tag_hash(domain=self._domain or "", entity=entity)
            )
            if version is None:
                return None
            versions.append(version)
        return versions[0] if len(versions) == 1 else tuple(versions)

    async def _request_core(
        self, method: str, path: str, *, _read_deadline: float | None = None,
        _read_budget: asyncio.Timeout | None = None,
        **kwargs: Any,
    ) -> Any:
        await self._ensure_runtime_credentials()
        self._require_scope(method, path)
        try:
            base = await self._resolve_host()
        except VetmanagerTimeoutError:
            record_upstream_failure(target="host_resolution", reason="timeout")
            raise
        except asyncio.CancelledError:
            if _read_budget is not None and _read_budget.expired():
                record_upstream_failure(target="host_resolution", reason="timeout")
                raise HostResolutionTimeoutError(
                    "Vetmanager request time budget was exhausted during host "
                    "resolution. Please retry shortly."
                )
            raise
        url = f"{base}{path}"
        retry_enabled = bool(kwargs.pop("retry", True))
        fresh = bool(kwargs.pop("fresh", False))
        cache_enabled = bool(kwargs.pop("cache", True))
        capture_post_response = bool(kwargs.pop("capture_post_response", False))
        params = kwargs.get("params")
        cache_key = ""
        entity_tag = self._entity_tag(path)
        upper_method = method.upper()
        cash_expense_read = upper_method == "GET" and is_cash_expense_order_path(path)
        should_cache_get = (
            cache_enabled and upper_method == "GET" and not cash_expense_read and self._should_cache_get(path)
        )
        shared_cache = os.environ.get("MCP_WORKER_SLOTS") == "3"
        cache_generation = None
        if should_cache_get:
            cache_entities = get_cache_entities(path)
            invalidation_version = REQUEST_CACHE.invalidation_version if "goodtag" in cache_entities else None
            full_url = self._canonical_url(url, params if isinstance(params, dict) else None)
            cache_key = self._cache_key(method, full_url)
            if shared_cache:
                try:
                    cache_generation = await self._cache_generation(cache_entities)
                except Exception as exc:
                    RUNTIME_LOGGER.warning("Cache version unavailable", extra={
                        "event_name": "cache_version_unavailable",
                        "error_class": type(exc).__name__,
                    })
            if not fresh and (not shared_cache or cache_generation is not None):
                cached = await REQUEST_CACHE.get(cache_key, generation=cache_generation)
                if cached is not None:
                    return cached

        domain_key = self._domain or "unknown"
        _holding_the_probe = await _check_breaker_allows(domain_key)

        _corr_ctx = {} if getattr(self, "generated_outbound_correlation", False) else get_current_request_context()
        outbound_correlation_id = _corr_ctx.get("correlation_id") if _corr_ctx else None

        if not retry_enabled:
            max_retries = 0
        else:
            max_retries = MAX_RETRIES_READ if upper_method == "GET" else MAX_RETRIES_WRITE
        read_deadline = (
            (_read_deadline if _read_deadline is not None
             else time.monotonic() + READ_REQUEST_BUDGET_SECONDS)
            if upper_method == "GET" and retry_enabled
            else None
        )

        def remaining_read_budget() -> float | None:
            if read_deadline is None:
                return None
            return read_deadline - time.monotonic()

        def bounded_request_timeout(remaining: float | None) -> httpx.Timeout | None:
            if remaining is None:
                return None
            return httpx.Timeout(
                connect=min(_REQUEST_TIMEOUTS.connect, remaining),
                read=min(_REQUEST_TIMEOUTS.read, remaining),
                write=min(_REQUEST_TIMEOUTS.write, remaining),
                pool=min(_REQUEST_TIMEOUTS.pool, remaining),
            )

        def budget_timeout_error() -> VetmanagerTimeoutError:
            return VetmanagerTimeoutError(
                "Vetmanager request time budget was exhausted. Please retry shortly."
            )

        attempt = 0
        _breaker_resolved = False

        async def settle_probe_before_budget_timeout() -> VetmanagerTimeoutError:
            """Release an admitted HALF_OPEN probe before raising local timeout.

            A logical GET budget is client-side policy, so it does not add a
            failure for ordinary CLOSED requests.  A probe is different: it
            already owns the breaker slot and must report an outcome before
            the 106.1 finally guard is suppressed.
            """
            nonlocal _breaker_resolved
            if _holding_the_probe:
                await _breaker_record_failure(domain_key)
            _breaker_resolved = True
            return budget_timeout_error()

        try:
            while True:
                if attempt > 0 and not _holding_the_probe:
                    try:
                        await _check_breaker_allows(domain_key)
                    except VetmanagerUpstreamUnavailable:
                        _breaker_resolved = True
                        raise
                remaining = remaining_read_budget()
                if remaining is not None and remaining < _READ_REQUEST_MIN_REMAINING_SECONDS:
                    raise await settle_probe_before_budget_timeout()
                try:
                    await self._pace_requests()
                    remaining = remaining_read_budget()
                    if remaining is not None and remaining < _READ_REQUEST_MIN_REMAINING_SECONDS:
                        raise await settle_probe_before_budget_timeout()
                    started = time.monotonic()
                    client = await _get_shared_http_client()
                    request_kwargs = dict(kwargs)
                    timeout = bounded_request_timeout(remaining)
                    if timeout is not None:
                        request_kwargs["timeout"] = timeout
                    headers = self._headers()
                    if cash_expense_read:
                        headers["X-REST-TIME-ZONE"] = "+00:00"
                    if upper_method in {"POST", "PUT", "DELETE", "PATCH"}:
                        self._write_dispatch_started = True
                    response = await client.request(method, url, headers=headers, **request_kwargs)
                    self.last_response_status_code = response.status_code
                    elapsed = time.monotonic() - started
                    record_upstream_request(
                        target="vetmanager_api",
                        status=f"http_{response.status_code}",
                        duration_seconds=elapsed,
                    )

                    if (
                        upper_method == "GET"
                        and response.status_code in _RETRY_STATUS_CODES
                        and attempt < max_retries
                    ):
                        if response.status_code in {502, 503, 504}:
                            await _breaker_record_failure(domain_key)
                        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                        delay = _backoff_seconds(attempt, retry_after)
                        remaining = remaining_read_budget()
                        if remaining is not None and delay + _READ_REQUEST_MIN_REMAINING_SECONDS > remaining:
                            if response.status_code in {502, 503, 504}:
                                _breaker_resolved = True
                            self._raise_for_status(response, path=path, cash_expense_read=cash_expense_read)
                        RUNTIME_LOGGER.debug(
                            "VM upstream retryable status",
                            extra={
                                "event_name": "vm_upstream_retry",
                                "correlation_id": self.last_outbound_correlation_id or outbound_correlation_id,
                                "domain": self._domain,
                                "method": upper_method,
                                "entity": _entity_from_path_fn(path),
                                "status_code": response.status_code,
                                "attempt": attempt + 1,
                                "backoff_seconds": round(delay, 3),
                            },
                        )
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue

                    if response.status_code >= 500:
                        await _breaker_record_failure(domain_key)
                        _breaker_resolved = True

                    self._raise_for_status(response, path=path, cash_expense_read=cash_expense_read)
                    if capture_post_response:
                        self.captured_post_response = response.json()
                    await _breaker_record_success(domain_key)
                    _breaker_resolved = True
                    if cash_expense_read:
                        return self._cash_expense_payload(response)
                    payload = self.captured_post_response if capture_post_response else response.json()
                    if should_cache_get:
                        entity_name = self._entity_from_path(path)
                        ttl = (
                            CACHE_TTL_SHORT_SECONDS
                            if entity_name in _SHORT_TTL_ENTITIES
                            else CACHE_TTL_SECONDS
                        )
                        can_store = True
                        if shared_cache:
                            try:
                                final_generation = await self._cache_generation(cache_entities)
                                can_store = (cache_generation is not None
                                             and final_generation == cache_generation)
                            except Exception as exc:
                                can_store = False
                                RUNTIME_LOGGER.warning("Cache version unavailable", extra={
                                    "event_name": "cache_version_unavailable",
                                    "error_class": type(exc).__name__,
                                })
                        if can_store:
                            await REQUEST_CACHE.set(
                                key=cache_key, value=payload, ttl_seconds=ttl,
                                tags=tuple(f"{self._domain}:{entity}" for entity in cache_entities),
                                generation=cache_generation, invalidation_version=invalidation_version)
                    elif upper_method in {"POST", "PUT", "DELETE"}:
                        await REQUEST_CACHE.invalidate_tag(entity_tag)
                    return payload
                except httpx.TimeoutException as exc:
                    elapsed = time.monotonic() - started
                    if isinstance(exc, httpx.PoolTimeout) and attempt == 0 and upper_method in {
                        "POST", "PUT", "DELETE", "PATCH",
                    }:
                        self._write_dispatch_started = False
                    if attempt < max_retries:
                        RUNTIME_LOGGER.debug(
                            "VM upstream timeout on retry attempt",
                            extra={
                                "event_name": "vm_upstream_timeout_retry",
                                "correlation_id": self.last_outbound_correlation_id or outbound_correlation_id,
                                "domain": self._domain,
                                "method": upper_method,
                                "entity": _entity_from_path_fn(path),
                                "attempt": attempt + 1,
                                "elapsed_ms": round(elapsed * 1000, 2),
                            },
                        )
                        delay = _backoff_seconds(attempt)
                        remaining = remaining_read_budget()
                        if remaining is not None and delay + _READ_REQUEST_MIN_REMAINING_SECONDS > remaining:
                            raise await settle_probe_before_budget_timeout() from exc
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue
                    await _breaker_record_failure(domain_key)
                    _breaker_resolved = True
                    reason = classify_transport_error(exc)
                    record_upstream_failure(target="vetmanager_api", reason=reason)
                    record_upstream_request(
                        target="vetmanager_api",
                        status=reason,
                        duration_seconds=elapsed,
                    )
                    RUNTIME_LOGGER.warning(
                        "VM upstream timeout",
                        extra={
                            "event_name": "vm_upstream_timeout",
                            "correlation_id": self.last_outbound_correlation_id or outbound_correlation_id,
                            "domain": self._domain,
                            "method": upper_method,
                            "entity": _entity_from_path_fn(path),
                            "elapsed_ms": round(elapsed * 1000, 2),
                            "attempt": attempt + 1,
                        },
                    )
                    raise VetmanagerTimeoutError(
                        "Timeout requesting Vetmanager upstream. Please retry shortly."
                    ) from exc
                except (AuthError, NotFoundError):
                    await _breaker_record_success(domain_key)
                    _breaker_resolved = True
                    raise
                except VetmanagerError as exc:
                    if exc.status_code is not None and 400 <= exc.status_code < 500:
                        await _breaker_record_success(domain_key)
                        _breaker_resolved = True
                    raise
                except httpx.RequestError as exc:
                    elapsed = time.monotonic() - started
                    if attempt < max_retries:
                        delay = _backoff_seconds(attempt)
                        remaining = remaining_read_budget()
                        if remaining is not None and delay + _READ_REQUEST_MIN_REMAINING_SECONDS > remaining:
                            raise await settle_probe_before_budget_timeout() from exc
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue
                    await _breaker_record_failure(domain_key)
                    _breaker_resolved = True
                    reason = classify_transport_error(exc)
                    record_upstream_failure(target="vetmanager_api", reason=reason)
                    record_upstream_request(
                        target="vetmanager_api",
                        status=reason,
                        duration_seconds=elapsed,
                    )
                    RUNTIME_LOGGER.warning(
                        "VM upstream network error",
                        extra={
                            "event_name": "vm_upstream_network_error",
                            "correlation_id": self.last_outbound_correlation_id or outbound_correlation_id,
                            "domain": self._domain,
                            "method": upper_method,
                            "entity": _entity_from_path_fn(path),
                            "elapsed_ms": round(elapsed * 1000, 2),
                            "attempt": attempt + 1,
                            "error_class": exc.__class__.__name__,
                        },
                    )
                    raise VetmanagerError(
                        "Network error requesting Vetmanager upstream. Please retry shortly."
                    ) from exc
        finally:
            if not _breaker_resolved and (
                _holding_the_probe or _read_budget is None or not _read_budget.expired()
            ):
                await _breaker_record_failure(domain_key)

    @staticmethod
    def _cash_expense_payload(response: httpx.Response) -> dict:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if isinstance(payload, dict) and payload.get("success") is True:
            return payload
        if isinstance(payload, dict) and payload.get("success") is False:
            message = "Vetmanager refused the cash expense order request."
            code = "cash_expense_application_failure"
        else:
            message = "Invalid cash expense order response from Vetmanager."
            code = "cash_expense_invalid_response"
        status = response.status_code
        del payload, response
        raise VetmanagerError(message, status_code=status, error_code=code)

    def _raise_for_status(
        self, response: httpx.Response, *, path: str = "", cash_expense_read: bool = False
    ) -> None:
        if cash_expense_read:
            status = response.status_code
            if status == 200:
                return
            del response
            if status == 401:
                raise AuthError("Vetmanager authentication failed.", status_code=status)
            if status == 403:
                raise AuthError("Access forbidden by Vetmanager.", status_code=status)
            if status == 404:
                raise NotFoundError("Cash expense order resource not found.", status_code=status)
            if status >= 500:
                record_upstream_failure(target="vetmanager_api", reason=classify_http_status(status))
            raise VetmanagerError(
                f"Cash expense order request failed (HTTP {status}).", status_code=status
            )
        if response.status_code == 401:
            try:
                body = response.json()
            except ValueError:
                body = None
            vm_message = body.get("message") if isinstance(body, dict) else None
            normalized_path = path.split("?", 1)[0].strip("/").lower()
            if (
                normalized_path == "rest/api/report/reportfile"
                and isinstance(vm_message, str)
                and vm_message
            ):
                raise VetmanagerError(vm_message, status_code=401)
            error = AuthError(
                f"Invalid or missing API key ({_masked_secret(self._api_key)})",
                status_code=401,
            )
            if normalized_path == "rest/api/report-ai-job" or normalized_path.startswith(
                "rest/api/report-ai-job/"
            ):
                data = body.get("data") if isinstance(body, dict) else None
                if isinstance(data, dict) and data.get("error_code") == "UNAUTHORIZED":
                    error.observed_error_code = "UNAUTHORIZED"
            raise error
        if response.status_code == 403:
            normalized_path = path.split("?", 1)[0].strip("/").lower()
            vm_message = None
            vm_error_code = None
            retry_after_seconds = None
            try:
                body = response.json()
                if isinstance(body, dict):
                    vm_message = body.get("message") if isinstance(body.get("message"), str) else None
                    data = body.get("data")
                    if isinstance(data, dict):
                        code = data.get("error_code")
                        vm_error_code = code if isinstance(code, str) and code else None
                        delay = data.get("retry_after_seconds")
                        if delay is None and isinstance(data.get("details"), dict):
                            delay = data["details"].get("retry_after_seconds")
                        if type(delay) is int and 1 <= delay <= 3600:
                            retry_after_seconds = delay
            except ValueError:
                pass
            if normalized_path == "rest/api/report/startreport" and (vm_message or vm_error_code):
                raise VetmanagerError(
                    vm_message or "Report export refused", status_code=403,
                    error_code=vm_error_code, retry_after_seconds=retry_after_seconds,
                )
            error = AuthError("Access forbidden", status_code=403)
            if normalized_path.startswith("rest/api/report-ai-job"):
                error.observed_error_code = vm_error_code
            raise error
        if response.status_code == 404:
            vm_error_code = None
            try:
                body = response.json()
                data = body.get("data") if isinstance(body, dict) else None
                code = data.get("error_code") if isinstance(data, dict) else None
                vm_error_code = code if isinstance(code, str) and code else None
            except ValueError:
                pass
            raise NotFoundError("Resource not found", status_code=404, error_code=vm_error_code)
        if response.status_code >= 400:
            vm_error_code: str | None = None
            vm_message: str | None = None
            vm_details: dict = {}
            retry_after_seconds = None
            try:
                body = response.json()
                if isinstance(body, dict):
                    vm_message = body.get("message") if isinstance(body.get("message"), str) else None
                    data = body.get("data")
                    if isinstance(data, dict):
                        value = data.get("error_code")
                        if isinstance(value, str) and value:
                            vm_error_code = value
                        details = data.get("details")
                        if isinstance(details, dict):
                            vm_details = details
                        delay = data.get("retry_after_seconds")
                        if delay is None:
                            delay = vm_details.get("retry_after_seconds")
                        if type(delay) is int and 1 <= delay <= 3600:
                            retry_after_seconds = delay
            except ValueError:
                pass
            if response.status_code >= 500:
                record_upstream_failure(
                    target="vetmanager_api", reason=classify_http_status(response.status_code)
                )
            message = f"Upstream API error (HTTP {response.status_code})"
            if vm_error_code:
                message += f": {vm_error_code}"
            if vm_message:
                message += f" — {vm_message}"
            raise VetmanagerError(
                message,
                status_code=response.status_code,
                error_code=vm_error_code,
                details=vm_details,
                retry_after_seconds=retry_after_seconds,
            )

    async def get(self, path: str, params: dict | None = None, *, retry: bool = True,
                  fresh: bool = False, cache: bool = True) -> Any:
        return await self._request(
            "GET", path, params=params, retry=retry, fresh=fresh, cache=cache
        )

    @property
    def write_dispatch_started(self) -> bool:
        """Whether the current one-shot write reached transport dispatch."""
        return self._write_dispatch_started

    async def invalidate_cached_reads(self, path: str) -> bool:
        """Expire reads after an independently verified change in this domain."""
        await self._ensure_runtime_credentials()
        self._require_scope("GET", path)
        await REQUEST_CACHE.invalidate_tag(self._entity_tag(path))
        if os.environ.get("MCP_WORKER_SLOTS") == "3":
            try:
                await cache_write_barrier.invalidate(cache_write_barrier.tag_hash(
                    domain=self._domain or "", entity=self._entity_from_path(path),
                ))
            except Exception as exc:
                RUNTIME_LOGGER.warning("Shared cache invalidation unavailable", extra={
                    "event_name": "cache_invalidation_unavailable", "error_class": type(exc).__name__,
                })
                return False
        return True

    async def post(self, path: str, json: Any = None, *, retry: bool = True, capture_response: bool = False) -> Any:
        self._write_dispatch_started = False
        self.captured_post_response = None
        options = {"capture_post_response": True} if capture_response else {}
        return await self._request("POST", path, json=json, retry=retry, **options)

    async def put(self, path: str, json: Any = None) -> Any:
        return await self._request("PUT", path, json=json)

    async def delete(self, path: str) -> Any:
        return await self._request("DELETE", path)
