from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from colabconnect import __version__, updater


def test_version_is_consistent():
    pyproject = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'(?m)^version = "([^"]+)"', pyproject).group(1) == __version__
    changelog = Path(__file__).parents[2] / "CHANGELOG.md"
    assert f"## [{__version__}]" in changelog.read_text(encoding="utf-8")


@pytest.fixture
def managed(monkeypatch, tmp_path):
    root = tmp_path / "Application with spaces"
    engine = root / "_cyinstall"
    engine.mkdir(parents=True)
    suffix = ".exe" if os.name == "nt" else ""
    for name in ("cyinstall", "cyinstall-ui"):
        (engine / (name + suffix)).touch()
    (engine / "app-install.json").write_text(json.dumps({"app_id": updater.APP_ID}))
    monkeypatch.setattr(updater, "INSTALL_ROOT", root)
    return root


def test_installation_requires_matching_receipt_and_engines(managed):
    assert updater.install_mode() == "managed"
    (managed / "_cyinstall/app-install.json").write_text('{"app_id": "other.app"}')
    assert updater.install_mode() == "repair"


async def test_development_disables_automatic_check(monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(updater, "INSTALL_ROOT", tmp_path)
    client = updater.Updater()
    client._run = AsyncMock()
    assert (await client.check())["install_mode"] == "git"
    client._run.assert_not_called()
    client._run = updater.Updater()._run
    assert "git pull" in (await client.check(force=True))["error"]
    with pytest.raises(updater.UpdateError, match="git pull"):
        await client.install()


@pytest.mark.parametrize("code", [0, 100, 102])
async def test_engine_selects_release_and_manual_bypasses_interval(managed, code):
    client = updater.Updater()
    client._run = AsyncMock(return_value=(code, {
        "code": code, "latest_version": "0.3.0", "changelog": [{"notes": {"fr": "Nouveautés"}}],
    }))
    result = await client.check(force=True)
    client._run.assert_awaited_once_with("check")
    assert result["update_available"] is (code in (100, 102))
    assert result["notes"] == "Nouveautés"
    await client.check()
    client._run.assert_awaited_with("check", "--auto")


async def test_failed_check_is_not_up_to_date(managed):
    client = updater.Updater()
    client._run = AsyncMock(return_value=(100, {"code": 100, "latest_version": "0.3.0"}))
    await client.check(force=True)
    client._run.return_value = (24, {"code": 24, "message": "signature invalid"})
    result = await client.check(force=True)
    assert "signature invalid" in result["error"]
    assert "update_available" not in result


async def test_parses_last_result_and_passes_argument_array(managed, monkeypatch):
    proc = Mock(returncode=102)
    proc.communicate = AsyncMock(return_value=(
        b'{"type":"result","code":0}\n{"type":"log","message":"test"}\n'
        b'{"type":"result","code":102,"latest_version":"0.3.0"}\n', b""))
    launch = AsyncMock(return_value=proc)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    code, result = await updater.Updater()._run("check", "--auto")
    assert code == result["code"] == 102
    assert launch.call_args.args[1:] == ("--json", "check", "--auto")
    assert Path(launch.call_args.args[0]).parent == managed / "_cyinstall"


async def test_missing_result_is_an_error(managed, monkeypatch):
    proc = Mock(returncode=0)
    proc.communicate = AsyncMock(return_value=(b'{"type":"log"}', b"diagnostic"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=proc))
    with pytest.raises(updater.UpdateError, match="diagnostic"):
        await updater.Updater()._run("check")


async def test_window_opens_once_without_claiming_installation(managed, monkeypatch):
    launch = Mock(return_value=Mock(poll=Mock(return_value=None)))
    monkeypatch.setattr(updater.subprocess, "Popen", launch)
    client = updater.Updater()
    assert await client.install() == {"opened": True}
    await client.install()
    launch.assert_called_once()
    args = launch.call_args.args[0]
    assert args[1:] == ["update", "ui", "--wait-pid", str(os.getpid()), "--relaunch",
                        f"--relaunch-args=--no-browser --port {updater.config.PORT}"]


async def test_startup_103_opens_rollback_and_confirmation_is_separate(managed):
    client = updater.Updater()
    client._run = AsyncMock(return_value=(103, {"code": 103}))
    client._launch_window = Mock()
    assert await client.startup() is True
    client._launch_window.assert_called_once_with("startup")
    client._run.return_value = (0, {"code": 0})
    await client.confirm()
    client._run.assert_awaited_with("confirm")


async def test_portable_requires_setup_and_does_not_create_receipt(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "INSTALL_ROOT", tmp_path)
    with pytest.raises(updater.UpdateError, match="setup officiel"):
        await updater.Updater().install()
    assert not list(tmp_path.iterdir())
