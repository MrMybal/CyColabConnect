import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastmcp import Client

from colabconnect.cell_library import CellLibrary
from colabconnect.events import bus
from colabconnect.mcp_server import create_mcp
from colabconnect.observability import TelemetryStore
from colabconnect.runtimes import RuntimeManager
from colabconnect.uploads import FileUploads
from test_cyeip_bridge import bridge_server  # shared real HTTP app fixture


def test_persistent_journal_filter_redaction_and_history(tmp_path):
    path = tmp_path / "telemetry.sqlite3"
    store = TelemetryStore(path)
    store.event({"type": "runtimes", "runtimes": [{"endpoint": "gpu", "notebook_id": "book"}]})
    store.event({"type": "error", "endpoint": "gpu", "message": "Traceback: test failure", "token": "private"})
    store.event({"type": "cell_status", "notebook_id": "other", "status": "ok"})
    store.sample("gpu", "book", {"cpu": {"utilization": .8}, "memory": {"totalBytes": 1000, "freeBytes": 200}})
    store.sample("gpu", "book", {"stale": True, "error": "offline", "cpu": {"utilization": .8}})
    assert store.logs(q="test failure", notebook="book", level="ERROR")["entries"][0]["notebook_id"] == "book"
    assert "private" not in str(store.logs())
    points = store.history("gpu", 24)["points"]
    assert points and points[-1]["cpu"] == .8 and points[-1]["samples"] == 2
    assert points[-1]["ram"] == 800
    store.close()
    reopened = TelemetryStore(path)
    try:
        assert reopened.logs(notebook="other")["entries"][0]["category"] == "cell_status"
        assert reopened.history("gpu", 720)["points"]
    finally:
        reopened.close()


def test_library_is_reusable_and_survives_restart(tmp_path):
    path = tmp_path / "library.json"
    library = CellLibrary(path)
    assert any("drive.mount" in item["source"] for item in library.list())
    entry = library.save({"name": "Reusable", "source": "print(42)", "cell_type": "code", "description": "Example"})
    reopened = CellLibrary(path)
    assert any(item["id"] == entry["id"] and not item["builtin"] for item in reopened.list())
    reopened.save({**entry, "source": "print(43)"}, entry["id"])
    assert next(item for item in reopened.list() if item["id"] == entry["id"])["source"] == "print(43)"
    reopened.delete(entry["id"])
    assert not reopened.custom()
    with pytest.raises(FileNotFoundError):
        reopened.delete("google-drive")


async def test_resource_failure_keeps_last_measure_without_reallocating():
    manager = RuntimeManager(SimpleNamespace())
    manager._fetch_resources = AsyncMock(side_effect=[
        {"memory": {"totalBytes": 1000, "freeBytes": 300}, "cpu": {"utilization": .5}},
        {"error": "network failed"},
    ])
    try:
        first = await manager.resources("external", force=True)
        failed = await manager.resources("external", force=True)
        assert failed["memory"] == first["memory"]
        assert failed["cpu"] == first["cpu"]
        assert failed["updated_at"] == first["updated_at"]
        assert failed["stale"] and failed["error"] == "network failed"
        assert not manager._kernels
    finally:
        await manager.close()


def drive_manager(results):
    client = SimpleNamespace(drive_authorization_token=AsyncMock(return_value="drive-challenge"), propagate_drive_credentials=AsyncMock(side_effect=results), browser_url=lambda _: "https://colab.research.google.com")
    manager = RuntimeManager(client)
    manager._records["gpu"] = {"endpoint": "gpu", "accelerator": "T4", "variant": "GPU", "high_mem": False,
        "managed": False, "notebook_id": "drive-book"}
    return manager


async def test_drive_consent_retry_and_final_propagation():
    manager = drive_manager([{"success": False, "unauthorized_redirect_uri": "https://accounts.google.com/consent"}, {"success": True}])
    try:
        with bus.subscribe() as events:
            task = asyncio.create_task(manager._colab_request("gpu", {"content": {"request": {"authType": "dfs_ephemeral"}}}))
            prompt = await asyncio.wait_for(events.get(), 5)
            assert prompt["notebook_id"] == "drive-book" and prompt["status"] == "waiting"
            assert manager.drive_prompts()[0]["id"] == prompt["id"]
            manager.drive_action(prompt["id"], "retry")
            assert await asyncio.wait_for(task, 5) == {"data": {"success": True}}
            assert manager.client.propagate_drive_credentials.call_args.kwargs["dry_run"] is False
            assert manager.client.drive_authorization_token.await_count == 1
            assert [call.kwargs for call in manager.client.propagate_drive_credentials.call_args_list] == [
                {"dry_run": True, "token": "drive-challenge"}, {"dry_run": False, "token": "drive-challenge"}]
    finally:
        await manager.close()


async def test_drive_does_not_report_success_when_final_propagation_fails():
    manager = drive_manager([{"success": True}, {"success": False}])
    try:
        reply = await manager._colab_request("gpu", {"content": {"request": {"authType": "dfs_ephemeral"}}})
        assert "error" in reply
        assert manager.drive_prompts()[-1]["status"] == "error"
    finally:
        await manager.close()


async def test_drive_cancel_unblocks_waiting_cell():
    manager = drive_manager([{"success": False, "unauthorized_redirect_uri": "https://accounts.google.com/consent"}])
    try:
        with bus.subscribe() as events:
            task = asyncio.create_task(manager._colab_request("gpu", {"content": {"request": {"authType": "dfs_ephemeral"}}}))
            prompt = await asyncio.wait_for(events.get(), 5)
            manager.drive_action(prompt["id"], "cancel")
            assert "annulée" in (await asyncio.wait_for(task, 5))["error"]
    finally:
        await manager.close()


async def test_mcp_connections_are_linked_to_notebook(service):
    mcp = create_mcp(service)
    notebook = service.notebooks.create("MCP session")
    try:
        async with Client(mcp) as client:
            await client.call_tool("get_notebook", {"notebook_id": notebook})
            sessions = mcp.connections.list(notebook)
            assert len(sessions) == 1
            assert notebook in sessions[0]["notebooks"]
            assert sessions[0]["active_calls"] == []
    finally:
        await service.aclose()


async def test_http_mcp_session_disappears_after_disconnect(bridge_server):
    url, bridge = bridge_server
    base = url.replace("ws://", "http://").removesuffix("/cyeip")
    async with httpx.AsyncClient(base_url=base) as http:
        # Handshake-era HTTP has a negotiated session and a DELETE on close.
        async with Client(base + "/mcp", mode="legacy") as client:
            notebook = bridge.service.notebooks.create("HTTP MCP")
            await client.call_tool("get_notebook", {"notebook_id": notebook})
            sessions = (await http.get("/api/mcp/connections", params={"notebook_id": notebook})).json()
            assert len(sessions) == 1 and sessions[0]["state"] == "idle"
        assert not (await http.get("/api/mcp/connections")).json()


async def test_modern_stateless_http_does_not_leave_phantom_sessions(bridge_server):
    url, bridge = bridge_server
    base = url.replace("ws://", "http://").removesuffix("/cyeip")
    async with Client(base + "/mcp") as client:
        notebook = bridge.service.notebooks.create("Stateless HTTP")
        await client.call_tool("get_notebook", {"notebook_id": notebook})
    async with httpx.AsyncClient(base_url=base) as http:
        assert not (await http.get("/api/mcp/connections")).json()


async def test_upload_can_be_cancelled_during_remote_transfer():
    started = asyncio.Event()

    async def request(endpoint, method, path, **kwargs):
        if method == "PUT":
            started.set()
            await asyncio.sleep(60)
        return httpx.Response(204)

    uploads = FileUploads(request)

    async def blocks():
        yield b"content"

    task = asyncio.create_task(uploads.send("gpu", "content/test.bin", blocks(), 7, "manual", transfer_id="testcancel"))
    await asyncio.wait_for(started.wait(), 5)
    assert uploads.cancel("testcancel")
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not uploads.busy("gpu")
    assert uploads.list()[0]["status"] == "cancelled"


async def test_journal_and_library_http_api(tmp_path, monkeypatch):
    from colabconnect import api as api_module, config
    monkeypatch.setattr(config, "APP_DIR", tmp_path)
    app = api_module.create_app()
    store = app.api.state.telemetry
    try:
        store.write("ERROR", "execution", "Needle failure", "book", detail={"traceback": "Full traceback"})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as http:
            rows = (await http.get("/api/logs", params={"q": "needle", "notebook_id": "book", "since": time.time()-10})).json()
            assert rows["entries"][0]["message"] == "Needle failure"
            exported = await http.get("/api/logs/export", params={"notebook_id": "book"})
            assert "Full traceback" in exported.text
            entry = (await http.post("/api/library", json={"name": "API cell", "source": "print(1)"})).json()
            assert entry["id"]
            assert (await http.get("/api/library")).status_code == 200
            assert (await http.delete("/api/library/google-drive")).status_code == 404
    finally:
        await app.api.state.service.aclose()
        store.close()
