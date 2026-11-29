from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
from contextlib import suppress
from pathlib import Path

import msgpack
import httpx
import pytest
import uvicorn
import websockets

from colabconnect.cyeip_bridge import APP_ID, CONTRACTS, decode_frame, encode_frame, token_file


@pytest.fixture
async def bridge_server(service, monkeypatch):
    from colabconnect import api
    monkeypatch.setattr(api, "ColabService", lambda: service)
    app = api.create_app()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", ws_max_size=16 * 1024 * 1024 + 16))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    for _ in range(200):
        if server.started:
            break
        if task.done():
            task.result()
        await asyncio.sleep(0.025)
    assert server.started
    try:
        yield f"ws://127.0.0.1:{port}/cyeip", app.api.state.cyeip_bridge
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 15)
        sock.close()


async def hello(ws, token, **changes):
    meta = {"protocol": [1], "app": APP_ID, "appVersion": "1.0.0", "token": token, "features": []}
    meta.update(changes)
    await ws.send(encode_frame(1, meta=meta))
    return decode_frame(await ws.recv())


async def result(ws, job=1):
    while True:
        # The first local Jupyter kernel may still be completing its handshake.
        kind, wire, meta, payload = decode_frame(await asyncio.wait_for(ws.recv(), 90))
        if kind == 40:
            await ws.send(encode_frame(41, meta=meta))
        if wire == job and kind in (23, 24):
            return kind, meta, msgpack.unpackb(payload, raw=False) if payload else None


async def call(ws, capability, request, job=1, **changes):
    meta = {"capability": capability, "major": 1, "minor": 0, "resources": []}
    meta.update(changes)
    await ws.send(encode_frame(10, job, meta, request))
    kind, meta, value = await result(ws, job)
    assert kind == 23, meta
    return value


async def test_handshake_status_ping_and_no_secrets(bridge_server):
    url, bridge = bridge_server
    async with websockets.connect(url) as ws:
        kind, _, welcome, _ = await hello(ws, bridge.token)
        assert kind == 2
        assert {c["name"] for c in welcome["capabilities"]} == set(CONTRACTS)
        assert welcome["resumeGraceMs"] == 0
        status = await call(ws, "colab.status", {})
        assert json.loads(status["json"])["authenticated"] is True
        assert "fake-access-token" not in str(status)
        assert bridge.token not in str(bridge.info())
        await ws.send(encode_frame(40, meta={"time": 12345}))
        assert decode_frame(await ws.recv())[2] == {"time": 12345}


@pytest.mark.parametrize("changes,code", [
    ({"token": "bad"}, "unauthenticated"),
    ({"app": "another.product"}, "permissionDenied"),
    ({"protocol": [99]}, "versionMismatch"),
])
async def test_rejects_invalid_handshakes(bridge_server, changes, code):
    url, bridge = bridge_server
    async with websockets.connect(url) as ws:
        token = changes.pop("token", bridge.token)
        kind, _, meta, _ = await hello(ws, token, **changes)
        assert kind == 3 and meta["code"] == code


async def test_code_shell_file_roundtrip_and_release(bridge_server):
    url, bridge = bridge_server
    async with websockets.connect(url) as ws:
        await hello(ws, bridge.token)
        nb = (await call(ws, "colab.notebook.create", {"name": "bridge-e2e", "accelerator": "T4"}))["notebookId"]
        try:
            code = await call(ws, "colab.code.execute", {"notebookId": nb, "code": "print(6 * 7)"})
            assert code["status"] == "ok" and "42" in code["text"]
            assert json.loads(code["outputsJson"])[0]["output_type"] == "stream"
            shell = await call(ws, "colab.shell.execute", {"notebookId": nb, "command": "echo bridge-shell"})
            assert "bridge-shell" in shell["text"]
            data = base64.b64encode(b"file through CyEIP").decode()
            await call(ws, "colab.file.write", {"notebookId": nb, "path": "content/bridge.txt", "base64": data})
            read = await call(ws, "colab.file.read", {"notebookId": nb, "path": "content/bridge.txt"})
            assert read == {"base64": data, "size": 18}
        finally:
            endpoint = bridge.service.notebook_endpoint(nb)
            if endpoint:
                with suppress(FileNotFoundError):
                    await bridge.service.runtimes.delete_file(endpoint, "content/bridge.txt")
            await call(ws, "colab.runtime.disconnect", {"notebookId": nb})


async def test_validation_and_job_errors(bridge_server):
    url, bridge = bridge_server
    async with websockets.connect(url) as ws:
        await hello(ws, bridge.token)
        cases = [
            ("not.exposed", {}, {}, "notFound"),
            ("colab.status", {}, {"major": 99}, "versionMismatch"),
            ("colab.code.execute", {"notebookId": "a", "code": "1", "timeout": -1}, {}, "invalidArgument"),
            ("colab.runtime.connect", {"notebookId": "missing-notebook"}, {}, "notFound"),
            ("colab.status", {}, {"resources": ["sha256:x"]}, "invalidArgument"),
        ]
        for cap, req, changes, expected in cases:
            await ws.send(encode_frame(10, 1, {"capability": cap, "major": 1, **changes}, req))
            kind, meta, _ = await result(ws)
            assert kind == 24 and meta["code"] == expected


async def test_cancel_interrupts_and_bridge_remains_usable(bridge_server):
    url, bridge = bridge_server
    async with websockets.connect(url) as ws:
        await hello(ws, bridge.token)
        nb = (await call(ws, "colab.notebook.create", {"name": "cancel-test"}))["notebookId"]
        await call(ws, "colab.code.execute", {"notebookId": nb, "code": "print('ready')"})
        await ws.send(encode_frame(10, 2, {"capability": "colab.code.execute", "major": 1},
                                   {"notebookId": nb, "code": "while True:\n    pass"}))
        await asyncio.sleep(0.5)
        await ws.send(encode_frame(13, 2))
        kind, meta, _ = await result(ws, 2)
        assert kind == 24 and meta["code"] == "cancelled"
        value = await call(ws, "colab.code.execute", {"notebookId": nb, "code": "print('after-cancel')"}, 3)
        assert value["status"] == "ok" and "after-cancel" in value["text"]
        await call(ws, "colab.runtime.disconnect", {"notebookId": nb}, 4)


async def test_host_origin_protection(bridge_server):
    url, _ = bridge_server
    with pytest.raises(websockets.exceptions.InvalidStatus):
        async with websockets.connect(url, origin="https://untrusted.example"):
            pass


async def test_cancel_immediately_releases_job_slots(bridge_server, monkeypatch):
    url, bridge = bridge_server

    async def slow_dispatch(*_):
        await asyncio.sleep(60)

    monkeypatch.setattr(bridge, "dispatch", slow_dispatch)
    async with websockets.connect(url) as ws:
        await hello(ws, bridge.token)
        for job in range(1, 20):
            await ws.send(encode_frame(10, job, {"capability": "colab.status", "major": 1}, {}))
            await ws.send(encode_frame(13, job))
            kind, meta, _ = await result(ws, job)
            assert kind == 24 and meta["code"] == "cancelled"
        assert bridge.active_jobs == 0


async def test_errors_do_not_expose_runtime_proxy_tokens(bridge_server, monkeypatch):
    url, bridge = bridge_server

    async def failure(*_):
        raise RuntimeError("Connection failed: https://runtime/api?colab-runtime-proxy-token=private-secret&authuser=0")

    monkeypatch.setattr(bridge, "dispatch", failure)
    async with websockets.connect(url) as ws:
        await hello(ws, bridge.token)
        await ws.send(encode_frame(10, 1, {"capability": "colab.status", "major": 1}, {}))
        kind, meta, _ = await result(ws)
        assert kind == 24 and meta["code"] == "providerError"
        assert "private-secret" not in meta["message"]
        assert "[masked]" in meta["message"]


async def test_actual_cpp_peer(bridge_server, jupyter_url):
    executable = os.environ.get("COLABCONNECT_CYEIP_TEST_CLIENT")
    if not executable:
        pytest.skip("Set COLABCONNECT_CYEIP_TEST_CLIENT to the compiled CyEIP example")
    url, _ = bridge_server
    proc = await asyncio.create_subprocess_exec(executable, url, str(token_file()), "smoke",
                                               stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), 90)
        assert proc.returncode == 0, (stdout.decode(), stderr.decode())
        assert b"CyEIP / Colab bridge OK" in stdout
    finally:
        # The fake Colab shares one Jupyter disk across VMs; a real unassign
        # destroys that VM. Keep this test's file out of later upload tests.
        async with httpx.AsyncClient() as http:
            await http.delete(jupyter_url + "/api/contents/content/cyeip-test.txt")
