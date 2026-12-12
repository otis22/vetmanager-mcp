"""Regression guards for the independent single-worker production profile."""
from pathlib import Path

import pytest
import yaml

from scripts import availability_probe
from storage import StorageError, validate_mcp_pool_budget


ROOT = Path(__file__).resolve().parents[1]


def test_single_worker_uses_the_same_aggregate_db_limit(monkeypatch):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "1")
    monkeypatch.setenv("DB_POOL_SIZE", "8")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "5")
    assert validate_mcp_pool_budget() == (8, 5)
    monkeypatch.setenv("DB_MAX_OVERFLOW", "33")
    with pytest.raises(StorageError):
        validate_mcp_pool_budget()


def test_probe_targets_only_single_worker_and_public_health(monkeypatch):
    def health(url, timeout):
        probe = "readiness" if url.endswith("/readyz") else "liveness"
        return 200, {"status": "ok", "probe": probe}

    monkeypatch.setattr(availability_probe, "_fetch_json", health)
    response = availability_probe.collect(
        "https://example.org", "test-token", "Bearer test-token", worker_slots="1"
    )
    assert 'vetmanager_worker_ready{slot="mcp"} 1' in response
    assert "mcp2" not in response and "mcp3" not in response
    assert "vetmanager_service_healthz 1" in response
    with pytest.raises(ValueError):
        availability_probe.collect(
            "https://example.org", "test-token", "Bearer test-token", worker_slots="2"
        )


def test_eu_prometheus_uses_one_worker_with_region_label():
    config = yaml.safe_load((ROOT / "ops/prometheus/prometheus.drcloudy.yml").read_text())
    assert config["global"]["external_labels"] == {"deployment": "drcloudy"}
    jobs = {job["job_name"]: job for job in config["scrape_configs"]}
    assert jobs["vetmanager-mcp"]["static_configs"] == [{"targets": ["mcp:8000"], "labels": {"deployment": "drcloudy"}}]
    assert jobs["vetmanager-workers"]["static_configs"] == [
        {"targets": ["mcp:8000"], "labels": {"slot": "mcp", "deployment": "drcloudy"}}
    ]
    assert jobs["vetmanager-availability"]["static_configs"] == [
        {"targets": ["availability-probe:8003"], "labels": {"deployment": "drcloudy"}}
    ]


@pytest.mark.parametrize("value", ["", "*", "172.20.0.1/16", "172.20.0.1,172.20.0.2",
                                   "proxy.local", "::1", "127.0.0.1", "198.51.100.27"])
def test_drcloudy_proxy_requires_exact_private_ipv4(value):
    from scripts.drcloudy_start import proxy_ipv4

    with pytest.raises(ValueError):
        proxy_ipv4(value)
    assert proxy_ipv4("172.20.0.1") == "172.20.0.1"


def test_drcloudy_worker_declares_successful_migration_dependency():
    spec = yaml.compose((ROOT / "docker-compose.drcloudy.yml").read_text())
    services = next(node for key, node in spec.value if key.value == "services")
    worker = next(node for key, node in services.value if key.value == "mcp")
    dependencies = next(node for key, node in worker.value if key.value == "depends_on")
    migrate = next((node for key, node in dependencies.value if key.value == "migrate"), None)
    assert migrate is not None
    condition = next(node.value for key, node in migrate.value if key.value == "condition")
    assert condition == "service_completed_successfully"
