"""Shared pytest fixtures for browser-level tests."""

import asyncio
import json
import gc
import sys
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path
import threading
import time

import httpx
import pytest
import pytest_asyncio
from _pytest.unraisableexception import collect_unraisable
from playwright.sync_api import Page, sync_playwright
import respx
import storage
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
import uvicorn
from request_cache import REQUEST_CACHE
from server import mcp
from storage import Base, create_database_engine, get_session_factory
from storage_models import Account, ServiceBearerToken, TokenUsageLog, TokenUsageStat, VetmanagerConnection
from web_security import reset_web_security_state
from tests.transport_diagnostics import (ResourceOracle, ownership_errors, reset_active_node,
                                         reset_fixture_scope, set_active_node,
                                         set_fixture_scope, start_session_diagnostics,
                                         transport_diagnostic, write_diagnostic)  # noqa: F401
import os


_ROOT = Path(__file__).resolve().parents[1]
_OFFLINE_FILES = frozenset(json.loads(
    (_ROOT / "scripts" / "offline_integration_files.json").read_text(encoding="utf-8")
)["files"])


def pytest_collection_modifyitems(items):
    """Mark measured expensive files without changing default collection."""
    for item in items:
        if item.path.relative_to(_ROOT).as_posix() in _OFFLINE_FILES:
            item.add_marker(pytest.mark.offline_integration)


def pytest_sessionstart(session):
    """Enable allocation trace before any real test setup or call."""
    start_session_diagnostics()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_setup(item):
    if os.environ.get('REAL_JUNIT_DIR'):
        item._diagnostic_node_token = set_active_node(item.nodeid)
    yield
    if os.environ.get('REAL_JUNIT_DIR'):
        item._resource_oracle = ResourceOracle(item.nodeid)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    yield
    oracle = getattr(item, '_resource_oracle', None)
    if oracle is not None:
        errors = []
        try:
            oracle.finish(getattr(item, '_transport_connections', []),
                          getattr(item, '_transport_refs', []),
                          Path(os.environ['REAL_JUNIT_DIR']) / oracle.evidence_filename)
        except Exception as exc:
            errors.append(exc)
        try:
            collect_unraisable(item.config)
        except Exception as exc:
            errors.append(exc)
    token = getattr(item, '_diagnostic_node_token', None)
    if token is not None:
        reset_active_node(token)
    if oracle is not None:
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup('Per-node resource cleanup failed', errors)


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(fixturedef, request):
    token = set_fixture_scope(fixturedef.scope) if os.environ.get('REAL_JUNIT_DIR') else None
    try:
        yield
    finally:
        if token is not None:
            reset_fixture_scope(token)


def pytest_sessionfinish(session, exitstatus):
    if not os.environ.get('REAL_JUNIT_DIR'):
        return
    gc.collect()
    errors = ownership_errors(final=True)
    try:
        collect_unraisable(session.config)
    except Exception:
        errors.append('session unraisable warning')
    write_diagnostic(Path(os.environ['REAL_JUNIT_DIR']) / 'resource-session.json',
                     {'schema_version': 1, 'ownership_errors': errors})
    if errors:
        session.exitstatus = 1
        print(f'stage459 session resource errors: {errors}', file=sys.stderr)


def pytest_unconfigure(config):
    if os.environ.get('REAL_JUNIT_DIR'):
        gc.collect()
        collect_unraisable(config)


@pytest.fixture(autouse=True)
def _clear_request_cache():
    """Clear the global request cache before each test to prevent cross-test contamination."""
    REQUEST_CACHE.metrics.hits = 0
    REQUEST_CACHE.metrics.misses = 0
    REQUEST_CACHE.metrics.invalidations = 0
    REQUEST_CACHE.metrics.evictions = 0
    REQUEST_CACHE._entries.clear()
    REQUEST_CACHE._tag_index.clear()
    yield
    REQUEST_CACHE.metrics.hits = 0
    REQUEST_CACHE.metrics.misses = 0
    REQUEST_CACHE.metrics.invalidations = 0
    REQUEST_CACHE.metrics.evictions = 0
    REQUEST_CACHE._entries.clear()
    REQUEST_CACHE._tag_index.clear()


@pytest.fixture(autouse=True)
def _reset_service_metrics_state():
    """Stage 115.3: clear process-global service_metrics counters before
    each test to prevent leakage (business_events_total, auth_failures,
    upstream requests etc.). Stage 110 tests called this manually; this
    autouse fixture makes it impossible to forget.
    """
    from service_metrics import reset_service_metrics
    from tools.report_ai import _reset_report_ai_queue_observations
    _reset_report_ai_queue_observations()
    reset_service_metrics()
    yield
    _reset_report_ai_queue_observations()
    reset_service_metrics()


@pytest_asyncio.fixture(autouse=True)
async def _reset_billing_resolver_state(monkeypatch, request):
    """Stage 113.F7: drop billing-api resolver cache + shared client between
    tests. Without this, the first test to successfully resolve a domain
    poisons subsequent tests expecting respx mocks to be hit.
    """
    if not request.node.get_closest_marker("real_api"):
        monkeypatch.delenv("BILLING_RESOLVER_PRIMARY", raising=False)
    from host_resolver import reset_billing_resolver
    await reset_billing_resolver()
    yield
    await reset_billing_resolver()


@pytest_asyncio.fixture(autouse=True)
async def _reset_vm_client_state():
    """Reset shared httpx.AsyncClient and per-domain circuit breakers between tests.

    Stage 91 introduced module-level shared state (singleton client + breaker
    registry). respx patches httpx globally, but shared client state carries
    open-breaker flags or keep-alive connections across tests unless reset.
    """
    import vetmanager_client as _vm_client

    async def _reset() -> None:
        await _vm_client.reset_shared_http_client()
        _vm_client._breakers.clear()

    await _reset()
    yield
    await _reset()


TEST_ENCRYPTION_KEY = "2M4BZ-HQ_z5oz8OnVwvj4zNQoBL8e50cdjOMoGlWifA="


@dataclass
class DeterministicUpstreamMock:
    """State holder for deterministic Vetmanager upstream auth mocks."""

    domain: str
    resolved_host: str
    api_key: str | None = None
    user_token: str | None = None
    app_name: str = "vetmanager-mcp"
    login: str | None = None
    password: str | None = None
    billing_route: object | None = None
    token_auth_route: object | None = None
    validation_route: object | None = None
    token_exchange_requests: list[httpx.Request] = field(default_factory=list)
    validation_requests: list[httpx.Request] = field(default_factory=list)


@dataclass
class BrowserCleanupReport:
    """Snapshot of browser-test database residue before and after cleanup."""

    deleted_accounts: int
    before: dict[str, int]
    after: dict[str, int]


class BrowserAccountCleanup:
    """Track browser-created accounts and remove all related records via ORM cascades."""

    def __init__(self) -> None:
        self._tracked_emails: set[str] = set()
        self.last_report: BrowserCleanupReport | None = None

    def track_account_email(self, email: str) -> None:
        normalized_email = email.strip().lower()
        if normalized_email:
            self._tracked_emails.add(normalized_email)

    async def _count_entities(self) -> dict[str, int]:
        async with get_session_factory()() as session:
            return {
                "accounts": int(
                    (await session.scalar(select(func.count()).select_from(Account))) or 0
                ),
                "vetmanager_connections": int(
                    (await session.scalar(select(func.count()).select_from(VetmanagerConnection))) or 0
                ),
                "service_bearer_tokens": int(
                    (await session.scalar(select(func.count()).select_from(ServiceBearerToken))) or 0
                ),
                "token_usage_stats": int(
                    (await session.scalar(select(func.count()).select_from(TokenUsageStat))) or 0
                ),
                "token_usage_logs": int(
                    (await session.scalar(select(func.count()).select_from(TokenUsageLog))) or 0
                ),
            }

    async def _cleanup_async(self) -> BrowserCleanupReport:
        before = await self._count_entities()
        deleted_accounts = 0

        if self._tracked_emails:
            async with get_session_factory()() as session:
                accounts = (
                    await session.execute(
                        select(Account).where(Account.email.in_(sorted(self._tracked_emails)))
                    )
                ).scalars().all()
                for account in accounts:
                    await session.delete(account)
                    deleted_accounts += 1
                await session.commit()
            self._tracked_emails.clear()

        after = await self._count_entities()
        report = BrowserCleanupReport(
            deleted_accounts=deleted_accounts,
            before=before,
            after=after,
        )
        self.last_report = report
        return report

    def cleanup_now(self) -> BrowserCleanupReport:
        report = _run_coro_in_thread(self._cleanup_async())
        assert isinstance(report, BrowserCleanupReport)
        return report


def _build_http_app():
    return mcp.http_app(path="/mcp", transport="streamable-http")


def _dispose_engine_sync(engine) -> None:
    _run_coro_in_thread(engine.dispose())


def _run_coro_in_thread(coro):
    error: list[BaseException] = []
    result: list[object] = []

    def _runner() -> None:
        try:
            result.append(asyncio.run(coro))
        except BaseException as exc:  # pragma: no cover
            error.append(exc)

    worker = threading.Thread(target=_runner, name="pytest-async-fixture-worker", daemon=True)
    worker.start()
    worker.join()
    if error:
        raise error[0]
    if result:
        return result[0]
    return None


@pytest.fixture
def prepared_web_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Prepare isolated SQLite storage and web security state for live web tests."""
    database_path = tmp_path / "browser-live.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("WEB_SESSION_SECRET", "browser-live-session-secret")
    monkeypatch.setenv("WEB_SESSION_SECURE", "0")
    monkeypatch.setenv("STORAGE_ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)

    storage.reset_storage_state()
    reset_web_security_state()

    engine = create_database_engine(f"sqlite:///{database_path}")
    async def _bootstrap() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    _run_coro_in_thread(_bootstrap())

    try:
        yield database_path
    finally:
        _dispose_engine_sync(engine)
        storage.reset_storage_state()
        reset_web_security_state()


@pytest.fixture
def upstream_mock_router():
    """Patch httpx process-wide so live server requests also hit deterministic mocks."""
    router = respx.mock(assert_all_mocked=True, assert_all_called=False)
    router.route(host="127.0.0.1").pass_through()
    router.route(host="localhost").pass_through()
    router.start()
    try:
        yield router
    finally:
        router.stop()
        router.reset()


@pytest.fixture
def mock_domain_api_key_upstream(upstream_mock_router):
    """Create deterministic billing + API-key validation mocks for one clinic."""

    def _factory(
        *,
        domain: str = "browser-api-key-clinic",
        resolved_host: str | None = None,
        api_key: str = "browser-api-key-secret",
    ) -> DeterministicUpstreamMock:
        host = resolved_host or f"https://{domain}.vetmanager.cloud"
        state = DeterministicUpstreamMock(
            domain=domain,
            resolved_host=host.rstrip("/"),
            api_key=api_key,
        )

        def _capture_validation(request: httpx.Request) -> httpx.Response:
            state.validation_requests.append(request)
            return httpx.Response(200, json={"data": []})

        state.billing_route = upstream_mock_router.get(
            f"https://billing-api.vetmanager.cloud/host/{domain}"
        ).mock(return_value=httpx.Response(200, json={"data": {"url": state.resolved_host}}))
        state.validation_route = upstream_mock_router.get(
            f"{state.resolved_host}/rest/api/client"
        ).mock(side_effect=_capture_validation)
        return state

    return _factory


@pytest.fixture
def mock_user_token_upstream(upstream_mock_router):
    """Create deterministic billing + token exchange + token validation mocks."""

    def _factory(
        *,
        domain: str = "browser-user-token-clinic",
        resolved_host: str | None = None,
        login: str = "browser-doctor",
        password: str = "browser-password-123",
        user_token: str = "browser-issued-user-token",
        app_name: str = "vetmanager-mcp",
    ) -> DeterministicUpstreamMock:
        host = resolved_host or f"https://{domain}.vetmanager.cloud"
        state = DeterministicUpstreamMock(
            domain=domain,
            resolved_host=host.rstrip("/"),
            login=login,
            password=password,
            user_token=user_token,
            app_name=app_name,
        )

        def _capture_token_exchange(request: httpx.Request) -> httpx.Response:
            state.token_exchange_requests.append(request)
            return httpx.Response(200, json={"data": {"token": state.user_token}})

        def _capture_validation(request: httpx.Request) -> httpx.Response:
            state.validation_requests.append(request)
            return httpx.Response(200, json={"data": []})

        state.billing_route = upstream_mock_router.get(
            f"https://billing-api.vetmanager.cloud/host/{domain}"
        ).mock(return_value=httpx.Response(200, json={"data": {"url": state.resolved_host}}))
        state.token_auth_route = upstream_mock_router.post(
            f"{state.resolved_host}/token_auth.php"
        ).mock(side_effect=_capture_token_exchange)
        state.validation_route = upstream_mock_router.get(
            f"{state.resolved_host}/rest/api/user"
        ).mock(side_effect=_capture_validation)
        return state

    return _factory


@pytest.fixture
def live_server_url(prepared_web_db, free_tcp_port: int) -> Generator[str, None, None]:
    """Run the app on a real localhost HTTP port for browser-level navigation."""
    app = _build_http_app()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=free_tcp_port,
        log_level="warning",
        access_log=False,
        ws="none",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="pytest-live-http-server", daemon=True)
    thread.start()

    deadline = time.time() + 10.0
    while not getattr(server, "started", False):
        if not thread.is_alive():
            raise RuntimeError("Live HTTP test server stopped before startup completed.")
        if time.time() >= deadline:
            raise RuntimeError("Timed out waiting for live HTTP test server startup.")
        time.sleep(0.05)

    try:
        yield f"http://127.0.0.1:{free_tcp_port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10.0)
        if thread.is_alive():
            raise RuntimeError("Live HTTP test server did not stop cleanly.")


@pytest.fixture
def browser_account_cleanup(prepared_web_db) -> Generator[BrowserAccountCleanup, None, None]:
    """Cleanup helper for browser tests that create real account-linked rows."""
    helper = BrowserAccountCleanup()
    try:
        yield helper
    finally:
        helper.cleanup_now()


@pytest_asyncio.fixture
async def sale_setting_storage(tmp_path, monkeypatch, sqlite_session_factory_builder):
    """Keep sale-row reservations isolated for each public-tool scenario."""
    factory = await sqlite_session_factory_builder(tmp_path / "sale-settings.db")
    monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
    monkeypatch.setenv("WEB_SESSION_SECRET", "synthetic-sale-settings-secret")
    return factory


@pytest_asyncio.fixture
async def sqlite_session_factory_builder():
    """Build disposable SQLite session factories for async tests."""
    engines = []

    async def _build(database_path: Path) -> async_sessionmaker:
        engine = create_database_engine(f"sqlite:///{database_path}")
        engines.append(engine)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    try:
        yield _build
    finally:
        for engine in reversed(engines):
            await engine.dispose()


@pytest.fixture
def run_async():
    """Close loop-owned HTTP clients before the temporary loop exits."""
    from tests.live_test_lifecycle import close_loop_http_clients

    def run(coro):
        async def invoke():
            try:
                return await coro
            finally:
                await close_loop_http_clients()

        return _run_coro_in_thread(invoke())

    return run


@pytest.fixture
def browser_name() -> str:
    """Return the default browser used by the project browser stack."""
    return "chromium"


@pytest.fixture
def page(browser_name: str) -> Generator[Page, None, None]:
    """Provide an isolated Playwright page without loading external plugins."""
    with sync_playwright() as playwright:
        browser_launcher = getattr(playwright, browser_name)
        browser = browser_launcher.launch()
        context = browser.new_context()
        current_page = context.new_page()
        try:
            yield current_page
        finally:
            context.close()
            browser.close()
