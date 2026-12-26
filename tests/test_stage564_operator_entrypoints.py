"""The current RU entrypoint must share the operator's kernel operation lock."""

import fcntl

import pytest

from scripts import stage385_deploy


def test_current_ru_launch_cannot_cross_the_operator_lock(tmp_path, monkeypatch):
    live = tmp_path / "live"
    live.mkdir()
    (live / ".env").write_text("synthetic-only\n")
    release = tmp_path / ("a" * 40)
    release.mkdir()
    (release / "docker-compose.yml").write_text("services: {}\n")
    lock = live / "release-state" / "sale-setting-operation.lock"
    lock.parent.mkdir()
    reached = []

    def launch():
        reached.append(True)
        raise AssertionError("the launcher crossed the operator fence")

    monkeypatch.setattr(stage385_deploy, "_check_observability_secrets", lambda _: None)
    monkeypatch.setattr(stage385_deploy, "_project_and_image", launch)
    with lock.open("w") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            stage385_deploy.deploy(release, live, "a" * 40, pepper="synthetic")
    assert reached == []
