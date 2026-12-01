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
from token_scopes import REQUEST_NOT_MAPPED, required_scope_for_request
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
# Stage 103d BC note: the `_BREAKER_*` names below are re-exports of the
# canonical constants in `vm_transport.breaker`. They are snapshots — the
# breaker logic itself reads `vm_transport.breaker.BREAKER_*` at call time,
# so tests that want to override thresholds must patch those module
# attributes directly (`monkeypatch.setattr("vm_transport.breaker.BREAKER_COOLDOWN_SECONDS", ...)`),
# not the re-exported underscore names here.
#
# Stage 114b policy (2026-04-19): **KEEP** — explicit owner decision.
# Rationale: these underscore re-exports serve an active test-patch
# surface (stage91/96/101/105 tests read them as reference values).
# Stage 113.1 migrated runtime to `breaker_failure_threshold()` accessor
# so the snapshot-vs-live divergence is documented + tested.
# Stage 113.1 also documents that runtime reads go through accessors,
# not through these re-exports. Removal would touch 5+ test files;
# ROI low until a next-generation refactor.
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

# Stage 108.9: legacy REQUEST_TIMEOUT removed — actual timeouts live in
# vm_transport/pool.py::REQUEST_TIMEOUTS (connect=5, read=20, write=10, pool=2).
REQUEST_GAP_SECONDS = 0.05
# Bound a whole retrying GET even when upstream repeatedly advises a long
# Retry-After. There is no inbound MCP request deadline in this runtime.
READ_REQUEST_BUDGET_SECONDS = 30.0
_READ_REQUEST_MIN_REMAINING_SECONDS = 0.25

# Shared httpx.AsyncClient pool (stage 99.4) lives in vm_transport.pool —
# re-exported above.


# ── Public test-helpers (stage 101.2, rewritten in 106.7) ───────────────────

# Stage 265.3: this module stayed the import point for pieces that moved into
# `vm_transport` when it was split (stage 103d). Callers and tests still reach
# them through here — `tests/test_stage109_bc_invariants.py` asserts on that
# identity — so the re-exports are a deliberate facade, listed explicitly
# rather than left looking like forgotten imports.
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


# Circuit breaker (per-domain) lives in vm_transport.breaker — see
# import block above. Re-exports cover: _DomainBreaker, _breakers,
# _breakers_global_lock, _get_breaker, _check_breaker_allows,
# _breaker_record_success, _breaker_record_failure, get_breaker_state,
# force_breaker_open, reset_breakers, _BREAKER_* constants.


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
        # Bearer is required unless the tool wrapper already resolved and set
        # request-local credentials for this MCP call.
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
        # One client instance serves one Report AI tool call. Keep only safe
        # transport metadata so uncertain writes can be reconciled by operator.
        self.last_outbound_correlation_id: str | None = None
        self.last_response_status_code: int | None = None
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
        # Include account_id for strict isolation between accounts even if they
        # share identical credentials. Falls back to fingerprint-only key for
        # legacy callers without account context.
        account_segment = f"acct:{self._account_id}" if self._account_id is not None else "acct:none"
        return f"{method.upper()}|{full_url}|{self._api_key_fingerprint()}|{account_segment}"

    def _entity_from_path(self, path: str) -> str:
        # Stage 103d: thin wrapper over vm_transport.cache_policy.entity_from_path
        # kept as an instance method for back-compat with tests that call it via
        # the client; the free function is the canonical location.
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
        # Propagate correlation id to upstream so VM-side logs can be
        # joined with our incoming request logs. For non-HTTP transports
        # (stdio, tests) get_current_request_context() returns {} — fall
        # back to a fresh UUID so upstream logs are still distinguishable.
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
        # Stage 475: only the two internal reads of the protected write tool
        # may use pets.write in place of their normal read scopes.
        if (method.upper() == "GET" and required_scope in {"pets.read", "reference.read"}
                and "pets.write" in self._scopes and _pet_status_internal_read.get()
                and path == _pet_status_internal_read.get()):
            return
        if required_scope == REQUEST_NOT_MAPPED:
            # Stage 274: the layer exists to catch a tool reaching past its own
            # declaration. Letting through what it does not recognise made it
            # agree with every such mistake.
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
            # Stage 274: an unmapped read still goes through, and is counted.
            # Refusing reads by mistake breaks every listing at once, so the
            # door closes on them only after a release of watching this number.
            record_rest_unmapped_read()
            # Only the entity, never the rest of the path: an unmapped path is
            # by definition one nobody has looked at, and its later segments
            # may carry a record id or a phone number.
            entity = "/".join(path.split("?", 1)[0].strip("/").split("/")[:3])
            RUNTIME_LOGGER.warning(
                "rest_scope_unmapped_read",
                extra={"event": "rest_scope_unmapped_read", "entity": entity},
            )
            return
        if required_scope not in self._scopes:
            # Stage 264: a bare "lacks required scope" leaves the caller unable
            # to tell a missing capability from a malformed request, so it
            # retries or gives up. Say that the operation exists, name the
            # access that grants it in the words the account page uses, and say
            # who can grant it — retrying with this token changes nothing.
            granting = get_presets_granting_scope(required_scope)
            grants = f" Access presets that include it: {', '.join(granting)}." if granting else ""
            raise AuthError(
                f"This operation exists, but this token's access does not cover it: "
                f"it requires the '{required_scope}' scope.{grants}"
                " Ask your account administrator for a token with that access;"
                " repeating the call with the current token will fail the same way.",
                status_code=403,
                # Callers used to recognise this by a substring of the message,
                # which quietly went stale the moment the wording improved.
                error_code=SCOPE_DENIED_ERROR_CODE,
            )

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        # Stage 403: the retry budget must include host resolution and a
        # continuously progressing transfer, which httpx phase timeouts do
        # not bound. Keep the deadline for one logical, retry-enabled GET.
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
            # A timeout or server error can occur after Vetmanager applied the
            # write. Keep the durable fence until the outcome is checked.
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
            # The committed active_writes fence stays in PG; do not make a
            # completed upstream write look safe to retry automatically.
            RUNTIME_LOGGER.error("Cache write barrier remains active", extra={
                "event_name": "cache_write_barrier_finish_failed",
                "error_class": type(exc).__name__,
            })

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
            # The caller's GET deadline can expire while billing is still
            # resolving. A voluntary client cancellation is not a timeout.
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
        params = kwargs.get("params")
        cache_key = ""
        entity_tag = self._entity_tag(path)
        upper_method = method.upper()
        should_cache_get = cache_enabled and upper_method == "GET" and self._should_cache_get(path)
        shared_cache = os.environ.get("MCP_WORKER_SLOTS") == "3"
        cache_generation = None
        if should_cache_get:
            full_url = self._canonical_url(url, params if isinstance(params, dict) else None)
            cache_key = self._cache_key(method, full_url)
            if shared_cache:
                try:
                    cache_generation = await cache_write_barrier.read_generation(
                        cache_write_barrier.tag_hash(
                            domain=self._domain or "", entity=self._entity_from_path(path)))
                except Exception as exc:
                    RUNTIME_LOGGER.warning("Cache version unavailable", extra={
                        "event_name": "cache_version_unavailable",
                        "error_class": type(exc).__name__,
                    })
            if not fresh and (not shared_cache or cache_generation is not None):
                cached = await REQUEST_CACHE.get(cache_key, generation=cache_generation)
                if cached is not None:
                    return cached

        # Circuit breaker fast-path: if domain is currently OPEN and cooldown
        # has not elapsed, fail fast instead of waiting the full timeout.
        domain_key = self._domain or "unknown"
        # Этап 291: запоминаем, впущены ли мы как проба. Повторная проверка
        # перед вторым заходом иначе видит наш же `probe_in_flight` и решает,
        # что пробует кто-то другой, — так домен `alternativa` заперся
        # 04.09.2026 на серии 429 от Ветменеджера.
        _holding_the_probe = await _check_breaker_allows(domain_key)

        # Stage 98.1: capture correlation_id once so structured warnings on
        # timeout / network / retry can tie back to the inbound MCP request.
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
        # Stage 106.1 (F2 fix): `_check_breaker_allows` above may have
        # transitioned to HALF_OPEN with probe_in_flight=True. If the retry
        # loop terminates via an UNEXPECTED exception (asyncio CancelledError
        # on task cancel, shutdown, KeyboardInterrupt), none of the
        # record_success/record_failure branches runs and probe_in_flight
        # stays True forever — wedging the domain in HALF_OPEN.
        # Flag gets set True after any normal branch ran its breaker hook;
        # finally records failure if nothing ran (unexpected exit).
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
                # Stage 105.2 (B2 fix): re-check breaker before each retry attempt.
                # If a concurrent request tripped the breaker between our initial
                # check (above the while loop) and this retry, abort immediately
                # with VetmanagerUpstreamUnavailable instead of wasting more
                # round-trips against a known-dead upstream.
                # Держателю пробы перепроверяться не о чем: он и есть тот,
                # кого ждёт брейкер.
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
                    # Started AFTER pace_requests so upstream latency metric
                    # reflects only the httpx round-trip, not client-side pacing.
                    started = time.monotonic()
                    client = await _get_shared_http_client()
                    request_kwargs = dict(kwargs)
                    timeout = bounded_request_timeout(remaining)
                    if timeout is not None:
                        request_kwargs["timeout"] = timeout
                    headers = self._headers()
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

                    # Retryable HTTP status for idempotent reads only.
                    if (
                        upper_method == "GET"
                        and response.status_code in _RETRY_STATUS_CODES
                        and attempt < max_retries
                    ):
                        # Stage 113b.2: sustained 502/503/504 should pressure the
                        # breaker per ATTEMPT, not per logical GET call.
                        # Keep 429 out of breaker accounting — rate limiting is
                        # not an upstream health signal.
                        if response.status_code in {502, 503, 504}:
                            await _breaker_record_failure(domain_key)
                        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                        delay = _backoff_seconds(attempt, retry_after)
                        remaining = remaining_read_budget()
                        if remaining is not None and delay + _READ_REQUEST_MIN_REMAINING_SECONDS > remaining:
                            # Preserve an already received 429/5xx rather than
                            # disguising it as a local timeout. A 5xx was
                            # already accounted for immediately above.
                            if response.status_code in {502, 503, 504}:
                                _breaker_resolved = True
                            self._raise_for_status(response, path=path)
                        # Stage 112.5 (super-review 2026-04-19): all retry
                        # decisions at DEBUG to avoid false alert noise for
                        # self-healing retries. Terminal failure still
                        # escalates at WARNING via vm_upstream_timeout /
                        # vm_upstream_network_error at the raise site.
                        # Stage 112.3: emit entity instead of full path to
                        # avoid leaking customer IDs into log aggregation.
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

                    # 5xx response — breaker needs to know BEFORE we raise.
                    if response.status_code >= 500:
                        await _breaker_record_failure(domain_key)
                        _breaker_resolved = True

                    self._raise_for_status(response, path=path)
                    await _breaker_record_success(domain_key)
                    _breaker_resolved = True
                    payload = response.json()
                    if should_cache_get:
                        # TTLs read through module-level names so existing tests
                        # that monkey-patch `vetmanager_client.CACHE_TTL_*` keep
                        # working. Stage 103d: cache_policy.ttl_for_entity is
                        # the canonical location, but we don't route through it
                        # here to preserve the patch surface.
                        entity_name = self._entity_from_path(path)
                        ttl = (
                            CACHE_TTL_SHORT_SECONDS
                            if entity_name in _SHORT_TTL_ENTITIES
                            else CACHE_TTL_SECONDS
                        )
                        can_store = True
                        if shared_cache:
                            try:
                                final_generation = await cache_write_barrier.read_generation(
                                    cache_write_barrier.tag_hash(
                                        domain=self._domain or "", entity=self._entity_from_path(path)))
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
                                tags=(entity_tag,), generation=cache_generation)
                    elif upper_method in {"POST", "PUT", "DELETE"}:
                        await REQUEST_CACHE.invalidate_tag(entity_tag)
                    return payload
                except httpx.TimeoutException as exc:
                    elapsed = time.monotonic() - started
                    if attempt < max_retries:
                        # Stage 107.10: DEBUG log for intermediate retries so
                        # latency investigations can see how many attempts
                        # timed out and at which backoff each.
                        # Stage 112.3 (super-review 2026-04-19): emit entity
                        # name instead of full path to avoid leaking customer
                        # IDs (e.g. /rest/api/client/12345 → "client") into
                        # log aggregation. Full path is reconstructable via
                        # correlation_id join if debugging needs it.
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
                    # Stage 105.2 (B2 fix): ONE breaker failure per logical call.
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
                    # True 4xx (401/403/404) — upstream is alive, just rejected
                    # the request. During HALF_OPEN probe this MUST clear
                    # probe_in_flight (stage 96.4).
                    await _breaker_record_success(domain_key)
                    _breaker_resolved = True
                    raise
                except VetmanagerError as exc:
                    # Final 4xx (including exhausted 429 retries) means the
                    # upstream is reachable and replied coherently; do not
                    # count it as breaker failure. 5xx / transport-like VM
                    # errors were already recorded above.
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
                    # Stage 105.2 (B2 fix): one breaker failure per logical call.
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
            # Stage 106.1 (F2 fix): clear breaker probe_in_flight on any
            # UNEXPECTED exit (CancelledError, shutdown, KeyboardInterrupt).
            # Normal branches set `_breaker_resolved = True` after running
            # their record_success/record_failure hook.
            #
            # Local budget cancellation is not an upstream transport failure
            # in CLOSED state. A HALF_OPEN probe still must release its slot.
            if not _breaker_resolved and (
                _holding_the_probe or _read_budget is None or not _read_budget.expired()
            ):
                await _breaker_record_failure(domain_key)

    def _raise_for_status(self, response: httpx.Response, *, path: str = "") -> None:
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
            # Stage 98.5: only 5xx counts as upstream failure (upstream health
            # signal). 4xx >=400 (400/405/409/422 etc.) is a client-side issue
            # — surfacing it as upstream_failures_total inflates the counter
            # on local bugs and wakes SRE on-call with false positives.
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

    async def post(self, path: str, json: Any = None) -> Any:
        return await self._request("POST", path, json=json)

    async def put(self, path: str, json: Any = None) -> Any:
        return await self._request("PUT", path, json=json)

    async def delete(self, path: str) -> Any:
        return await self._request("DELETE", path)
