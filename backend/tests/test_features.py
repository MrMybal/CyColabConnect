from __future__ import annotations

import asyncio
import json
import time

import pytest
import websockets
from starlette.testclient import TestClient

from colabconnect import settings as app_settings
from colabconnect.events import bus

pytestmark = pytest.mark.asyncio


async def test_run_shell_and_install_packages(service):
    nb = service.notebooks.create("shell")
    try:
        result = await service.run_shell(nb, "echo bonjour-shell")
        text = "".join(o.get("text", "") for o in result.outputs)
        assert "bonjour-shell" in text
        assert "[exit code 0]" in text

        # Already installed locally: exercises %pip without downloading anything.
        result = await service.install_packages(nb, ["nbformat"])
        assert result.status == "ok"
        assert service.notebooks.settings(service.notebooks.load(nb))["pip_packages"] == ["nbformat"]
    finally:
        await service.disconnect(nb)
        await service.aclose()


async def test_auto_stop_idle_runtimes(service, fake_colab):
    app_settings.update(auto_stop_minutes=30)
    idle_nb = service.notebooks.create("idle")
    busy_nb = service.notebooks.create("busy", cells=[{"cell_type": "code", "source": "import time\nfor _ in range(40): time.sleep(0.1)"}])
    try:
        idle = (await service.connect(idle_nb))["endpoint"]
        busy = (await service.connect(busy_nb))["endpoint"]
        busy_cell = service.notebooks.to_json(busy_nb)["cells"][0]["id"]
        running = asyncio.create_task(service.run_cell(busy_nb, busy_cell))
        await asyncio.sleep(0.5)

        # Pretend both have been idle for an hour; only the idle one must stop.
        service.runtimes._last_activity[idle] = time.time() - 3600
        service.runtimes._last_activity[busy] = time.time() - 3600
        with bus.subscribe() as events:
            stopped = await service.monitor_once()
        assert stopped == [idle]
        assert idle not in fake_colab[1]["assignments"]
        assert service.notebook_endpoint(idle_nb) is None
        assert service.notebook_endpoint(busy_nb) == busy
        seen = []
        while not events.empty():
            seen.append(events.get_nowait())
        auto = [e for e in seen if e["type"] == "runtime_auto_stopped"]
        assert [(e["endpoint"], e["notebook_id"]) for e in auto] == [(idle, idle_nb)]

        await running
        app_settings.update(auto_stop_minutes=0)
        service.runtimes._last_activity[busy] = time.time() - 3600
        assert await service.monitor_once() == []
    finally:
        app_settings.update(auto_stop_minutes=60)
        await service.disconnect(busy_nb)
        await service.aclose()


async def test_runtime_reclaimed_by_colab(service, fake_colab):
    nb = service.notebooks.create("lost", cells=[{"cell_type": "code", "source": "1 + 1"}])
    cell = service.notebooks.to_json(nb)["cells"][0]["id"]
    try:
        endpoint = (await service.connect(nb))["endpoint"]
        assert (await service.run_cell(nb, cell)).status == "ok"

        # Colab reclaims the VM: assignment disappears and the proxy stops answering.
        fake_colab[1]["assignments"].pop(endpoint)
        await service.runtimes.kernel(endpoint).close()
        service.runtimes._records[endpoint]["proxy_url"] = "http://127.0.0.1:9"

        result = await service.run_cell(nb, cell)
        assert result.status == "error"
        assert result.outputs[0]["ename"] == "RuntimeLost"
        assert service.notebook_endpoint(nb) is None

        # Next run transparently allocates a fresh runtime.
        assert (await service.run_cell(nb, cell)).status == "ok"
        assert service.notebook_endpoint(nb) not in (None, endpoint)
    finally:
        await service.disconnect(nb)
        await service.aclose()


async def test_terminal_bridge(monkeypatch):
    """Exercise terminal creation, the Jupyter wire protocol, and cleanup."""
    import threading
    from urllib.parse import parse_qs, urlsplit

    import httpx
    import uvicorn

    from colabconnect.api import create_app
    from conftest import _free_port, _wait_http

    endpoint = "cpu-test"
    received: list[list] = []
    closed = threading.Event()

    async def fake_tty(ws):
        url = urlsplit(ws.request.path)
        assert url.path == "/proxy/terminals/websocket/1"
        assert parse_qs(url.query)["colab-runtime-proxy-token"] == ["proxy-token"]
        assert ws.request.headers["X-Colab-Runtime-Proxy-Token"] == "proxy-token"
        await ws.send(json.dumps(["setup", {}]))
        await ws.send(json.dumps(["stdout", "$ "]))
        async for raw in ws:
            msg = json.loads(raw)
            received.append(msg)
            if msg[0] == "stdin":
                await ws.send(json.dumps(["stdout", msg[1].upper()]))

    async with websockets.serve(fake_tty, "127.0.0.1", 0) as tty_server:
        tty_port = tty_server.sockets[0].getsockname()[1]

        app = create_app()
        manager = app.api.state.service.runtimes
        manager._records[endpoint] = {
            "endpoint": endpoint, "accelerator": "NONE", "variant": "DEFAULT", "high_mem": False,
            "proxy_url": f"http://127.0.0.1:{tty_port}/proxy/",
            "proxy_token": "proxy-token", "token_expires_at": float("inf"),
        }

        async def terminal_request(runtime_endpoint, method, path, **kwargs):
            assert runtime_endpoint == endpoint
            if method == "POST":
                assert path == "/api/terminals"
                assert kwargs["json"] == {"cwd": "/content"}
                return httpx.Response(200, json={"name": "1"})
            assert (method, path) == ("DELETE", "/api/terminals/1")
            closed.set()
            return httpx.Response(204)

        monkeypatch.setattr(manager, "_runtime_request", terminal_request)

        port = _free_port()
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        await asyncio.to_thread(_wait_http, base + "/api/info")
        try:
            async with httpx.AsyncClient(base_url=base, timeout=30) as http:
                terminal_url = f"ws://127.0.0.1:{port}/api/runtimes/{endpoint}/terminal"
                async with websockets.connect(terminal_url) as ws:
                    assert json.loads(await asyncio.wait_for(ws.recv(), 10)) == {"ready": True}
                    assert json.loads(await asyncio.wait_for(ws.recv(), 10)) == {"data": "$ "}
                    await ws.send(json.dumps({"cols": 100, "rows": 30}))
                    await ws.send(json.dumps({"data": "ls"}))
                    assert json.loads(await asyncio.wait_for(ws.recv(), 10)) == {"data": "LS"}
                    runtime = next(r for r in (await http.get("/api/runtimes?refresh=false")).json()
                                   if r["endpoint"] == endpoint)
                    assert runtime["terminals"] == 1 and runtime["busy"]
                assert await asyncio.to_thread(closed.wait, 5)
                assert received == [["set_size", 30, 100, 0, 0], ["stdin", "ls"]]
                assert not manager.is_busy(endpoint)

                # Foreign origins cannot open a terminal.
                with pytest.raises(websockets.InvalidStatus):
                    async with websockets.connect(
                        terminal_url,
                        origin="https://evil.example",
                    ):
                        pass
        finally:
            server.should_exit = True
            await asyncio.to_thread(thread.join, 10)


async def test_resources_decode_colab_prefix_and_sample_cpu(monkeypatch):
    import httpx

    from colabconnect.api import create_app
    from colabconnect.colab_client import XSSI_PREFIX

    manager = create_app().api.state.service.runtimes
    memory = {"totalBytes": 16_000, "freeBytes": 4_000}
    samples = iter(["cpu 10 0 10 80 0 0 0 0", "cpu 20 0 10 90 0 0 0 0"])

    async def request(endpoint, method, path, *, track_activity, **kwargs):
        assert endpoint == "cpu-test" and method == "GET"
        assert not track_activity
        if path == "/api/colab/resources":
            return httpx.Response(200, text=XSSI_PREFIX + json.dumps({"memory": memory, "gpus": []}))
        assert path == "/api/contents/proc/stat"
        content = f"{next(samples)}\ncpu0 0 0 0 0\ncpu1 0 0 0 0\n"
        return httpx.Response(200, json={"content": content}, request=httpx.Request("GET", "https://example.test"))

    monkeypatch.setattr(manager, "_runtime_request", request)
    first = await manager.resources("cpu-test", force=True)
    second = await manager.resources("cpu-test", force=True)
    assert first["memory"] == second["memory"] == memory
    assert first["cpu"] == {"utilization": None, "cores": 2}
    assert second["cpu"] == {"utilization": 0.5, "cores": 2}


async def test_runtime_token_is_masked_in_http_logs():
    import logging

    from colabconnect.main import _RuntimeLogFormatter

    record = logging.LogRecord("httpx", logging.INFO, __file__, 1, "HTTP Request: %s", (
        "https://example.test/api?colab-runtime-proxy-token=synthetic.secret&authuser=0",
    ), None)
    output = _RuntimeLogFormatter().format(record)
    assert "synthetic.secret" not in output
    assert "colab-runtime-proxy-token=[masqué]&authuser=0" in output
