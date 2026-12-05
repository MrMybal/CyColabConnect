import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
import uvicorn
import websockets
from fastmcp import Client

from colabconnect.api import create_app
from colabconnect.server import ApplicationServer, GRACEFUL_SHUTDOWN_SECONDS


async def test_unfinished_idle_transport_does_not_block_application_cleanup():
    closed = asyncio.Event()
    cancelled = asyncio.Event()

    async def wait_closed():
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    server = ApplicationServer(uvicorn.Config(None, timeout_graceful_shutdown=.05))
    server.servers = [SimpleNamespace(close=closed.set, wait_closed=wait_closed)]
    server.lifespan = SimpleNamespace(shutdown=AsyncMock())
    await asyncio.wait_for(server.shutdown(), 1)
    assert closed.is_set() and cancelled.is_set()
    server.lifespan.shutdown.assert_awaited_once()
    assert ApplicationServer(uvicorn.Config(None)).config.timeout_graceful_shutdown == GRACEFUL_SHUTDOWN_SECONDS


async def test_drain_deadline_aborts_partial_request_before_lifespan_cleanup():
    server = ApplicationServer(uvicorn.Config(None, timeout_graceful_shutdown=.02))
    server.servers = []
    aborted = asyncio.Event()

    class PartialRequest:
        def __init__(self):
            self.transport = SimpleNamespace(abort=self.abort)

        def shutdown(self):
            pass  # No ASGI request task exists yet to cancel.

        def abort(self):
            aborted.set()
            server.server_state.connections.discard(self)

    server.server_state.connections.add(PartialRequest())
    async def cleanup():
        assert aborted.is_set()
    server.lifespan = SimpleNamespace(shutdown=cleanup)
    await asyncio.wait_for(server.shutdown(), 1)
    assert not server.server_state.connections


async def test_mcp_stops_before_releasing_application_service():
    app = create_app()
    service = app.api.state.service
    service.auth._creds = None
    lifecycle = app.mcp_app.lifespan
    closed = []

    @asynccontextmanager
    async def tracked_lifecycle(application):
        async with lifecycle(application):
            yield
        closed.append("mcp")

    app.mcp_app.router.lifespan_context = tracked_lifecycle
    close_service = service.aclose
    async def checked_close():
        assert closed == ["mcp"]
        await close_service()
    service.aclose = checked_close
    async with app.api.router.lifespan_context(app.api):
        pass


@pytest.mark.parametrize("mode", ["legacy", "code"])
async def test_quit_with_live_mcp_session_and_partial_http_request(mode, monkeypatch):
    monkeypatch.setenv("COLABCONNECT_MCP_MODE", mode)
    if mode == "code":
        root = Path(os.environ.get("COLABCONNECT_CYMCP_TEST_ROOT", Path(__file__).resolve().parents[2] / "build"))
        library = root / "native-on" / ("colabconnect_mcp.dll" if os.name == "nt" else "libcolabconnect_mcp.so")
        if not library.is_file():
            pytest.skip("Build native-on to verify Code Mode shutdown")
        monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(library))
    app = create_app()
    app.api.state.service.auth._creds = None
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = ApplicationServer(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=.1))
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    writer = None
    try:
        async with asyncio.timeout(5):
            while not server.started:
                await asyncio.sleep(.01)
        async with Client(f"http://127.0.0.1:{port}/mcp", mode="legacy") as client:
            if mode == "code":
                await client.call_tool("cy_tools_call", {"name": "notebooks.list_notebooks"})
            else:
                await client.call_tool("list_notebooks", {})
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"GET /api/info HTTP/1.1\r\nHost: localhost\r\n")
            await writer.drain()
            await app.api.state.stop_monitors()
            server.should_exit = True
            await asyncio.wait_for(asyncio.shield(serving), 3)
    finally:
        if writer:
            writer.close()
            await writer.wait_closed()
        server.should_exit = True
        await asyncio.wait_for(serving, 3)
        sock.close()


async def test_quit_saves_editor_then_cancels_slow_background_http():
    app = create_app()
    service = app.api.state.service
    service.auth._creds = None  # isolate the test from real accounts
    entered = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow_usage():
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    service.client.ccu_info = slow_usage
    notebook = service.notebooks.create('Saved on exit')
    cell = service.notebooks.to_json(notebook)['cells'][0]['id']
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    server = ApplicationServer(uvicorn.Config(app, log_level='warning', timeout_graceful_shutdown=.1))
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    slow = None
    try:
        for _ in range(200):
            if server.started:
                break
            await asyncio.sleep(.01)
        assert server.started
        async with httpx.AsyncClient(base_url=base, timeout=5) as http:
            slow = asyncio.create_task(http.get('/api/usage'))
            await asyncio.wait_for(entered.wait(), 2)
            async with websockets.connect(base.replace('http:', 'ws:') + '/api/events') as events:
                preparing = asyncio.create_task(app.api.state.editor_shutdown.prepare())
                while True:
                    message = json.loads(await events.recv())
                    if message['type'] == 'app_closing':
                        break
                saved = await http.patch(f'/api/notebooks/{notebook}/cells/{cell}', json={'source': 'print("saved before exit")'})
                assert saved.is_success
                await events.send(json.dumps({'type': 'shutdown_ready', 'request_id': message['request_id'], 'saved': True}))
                assert await preparing is True
                app.api.state.shutting_down = True
                refused = await http.post(f'/api/notebooks/{notebook}/cells', json={'source': 'must not be added'})
                assert refused.status_code == 503
                await app.api.state.stop_monitors()
                server.should_exit = True
                await asyncio.wait_for(serving, 3)
            assert cancelled.is_set()
            assert service.notebooks.get_cell(notebook, cell)['source'] == 'print("saved before exit")'
            assert len(service.notebooks.to_json(notebook)['cells']) == 1
    finally:
        if slow:
            slow.cancel()
            await asyncio.gather(slow, return_exceptions=True)
        server.should_exit = True
        await asyncio.wait_for(serving, 3)
        sock.close()
