"""Exercise the real native SDK through the application's in-process ABI."""
import asyncio
import json
import os
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from colabconnect.mcp_gateway import GatewayError, NativeGateway
from colabconnect.mcp_server import create_mcp
from colabconnect.service import ColabService

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = "colabconnect_mcp.dll" if os.name == "nt" else "libcolabconnect_mcp.so"


@pytest.fixture(params=["off", "on"])
def native_build(request):
    path = Path(os.environ.get("COLABCONNECT_CYMCP_TEST_ROOT", ROOT / "build")) / f"native-{request.param}" / LIBRARY
    if not path.is_file():
        pytest.skip(f"Build native-{request.param} to run native integration tests")
    return path, request.param == "on"


def operation(name="probe.get", schema=None):
    return dict(name=name, description="Inspect diagnostic errors and counters",
                inputSchema=schema or {"type": "object", "properties": {}, "additionalProperties": False})


@pytest.mark.asyncio
async def test_default_code_mode_and_documentation(native_build, monkeypatch):
    path, code = native_build
    monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(path))
    monkeypatch.delenv("COLABCONNECT_MCP_DOCUMENTATION", raising=False)
    service = ColabService()
    try:
        async with Client(create_mcp(service, mode="auto")) as client:
            assert ("cy_tools_execute" in {t.name for t in await client.list_tools()}) == code
            docs = (await client.call_tool("cy_tools_search", {"view": "documentation"})).structured_content
            assert docs["total_documents"] == 4
            assert sum(bool(d["readable"]) for d in docs["documentation"]) == 2
    finally:
        await service.aclose()


@pytest.mark.asyncio
async def test_native_discovery_grep_policy_and_ownership(native_build):
    path, code = native_build
    calls = []

    async def dispatch(name, arguments):
        calls.append(name)
        return "start\nERROR one\ncontext\nerror two\nend"

    gateway = NativeGateway(path, [operation()], dispatch, code_mode=code,
        authorize=lambda principal, name, args: principal != "denied")
    try:
        invoke = lambda name, args, owner="alice": gateway.invoke(name, args, owner)
        assert len(gateway.catalogue) == (6 if code else 5)
        groups = await invoke("cy_tools_search", {"view": "categories"})
        assert groups["total_functions"] == 1
        assert groups["categories"] == [{"name": "probe", "functions": 1}]
        found = await invoke("cy_tools_search", {"category": "probe", "query": "COUNTERS"})
        assert found["tools"][0]["name"] == "probe.get"
        assert "inputSchema" not in found["tools"][0]
        desc = await invoke("cy_tools_describe", {"name": "probe.get"})
        assert desc["inputSchema"]["additionalProperties"] is False
        with pytest.raises(GatewayError):
            await invoke("cy_tools_call", {"name": "probe.get", "arguments": {"unexpected": 1}})
        with pytest.raises(GatewayError):
            await invoke("cy_tools_call", {"name": "probe.get"}, "denied")
        with pytest.raises(GatewayError):
            await invoke("cy_tools_call", {"name": "probe.get", "grep": {"text": ""}})
        assert calls == []
        grep = dict(text="error", ignore_case=True, limit=1, context_lines=1)
        page = await invoke("cy_tools_call", {"name": "probe.get", "grep": grep})
        uri = page["resource"]["uri"]
        assert page["matches"][0]["line"] == 2
        assert page["matches"][0]["before"]
        assert page["matches"][0]["after"]
        second = await invoke("cy_resources_grep", dict(grep, uri=uri, cursor=page["nextCursor"]))
        assert second["matches"][0]["line"] == 4
        assert calls == ["probe.get"]
        with pytest.raises(GatewayError):
            await invoke("cy_resources_read", {"uri": uri}, "bob")
        with pytest.raises(GatewayError):
            await invoke("cy_resources_grep", dict(grep, text="changed", uri=uri, cursor=page["nextCursor"]))
        if code:
            result = await invoke("cy_tools_execute", {"code": "const a = await tools.call('probe.get', {}); const b = await tools.call('probe.get', {}); return [a.length, b.length];"})
            assert result["calls"] == 2
            assert result["result"][0] > 0
            with pytest.raises(GatewayError):
                await invoke("cy_tools_execute", {"code": "return require('fs');"})
        else:
            assert await invoke("cy_tools_call", {"name": "probe.get"}) == await invoke("cy_tools_call", {"name": "probe.get"})
            with pytest.raises(GatewayError):
                await invoke("cy_tools_execute", {"code": "return 1;"})
    finally:
        await gateway.aclose()


@pytest.mark.asyncio
async def test_native_documentation_is_lazy_and_paginated(native_build):
    path, code = native_build
    reads = []
    body = "Application guide\nPrivate document body"
    uri = "colabconnect://documentation/ai"
    entries = [dict(id="ai", title="AI guide", uri=uri, kind="ai", format="markdown")]
    entries += [dict(id=f"manual-{fmt}", title=f"Manual {fmt}", uri=f"https://example.invalid/{fmt}", format=fmt)
                for fmt in ("cydoc", "html", "pdf", "openapi", "custom")]
    docs = {uri: dict(mime_type="text/markdown", size=len(body.encode()),
                     read=lambda: reads.append(True) or body)}
    gateway = NativeGateway(path, [], None, code_mode=code, documentation=entries, documents=docs, page_size=2)
    try:
        assert "example.invalid" not in json.dumps(gateway.catalogue)
        page = await gateway.invoke("cy_tools_search", {"view": "documentation"}, "alice")
        assert page["total_documents"] == 6
        assert page["documentation"][0]["readable"] is True
        assert page["documentation"][1]["readable"] is False
        assert reads == []
        second = await gateway.invoke("cy_tools_search", {"view": "documentation", "cursor": page["nextCursor"]}, "alice")
        assert second["documentation"] != page["documentation"]
        result = await gateway.invoke("cy_resources_read", {"uri": uri}, "alice")
        assert "Application guide" in json.dumps(result)
        await gateway.invoke("cy_resources_read", {"uri": uri}, "alice")
        assert len(reads) == 1
        if code:
            result = await gateway.invoke("cy_tools_execute", {"code": "return resources.read(input.uri);", "input": {"uri": uri}}, "alice")
            assert "Application guide" in json.dumps(result)
    finally:
        await gateway.aclose()


@pytest.mark.asyncio
async def test_native_cancellation_parallel_and_no_replay(native_build):
    path, code = native_build
    entered = asyncio.Event()
    finished = []
    calls = []

    async def dispatch(name, args):
        calls.append(name)
        entered.set()
        try:
            await asyncio.sleep(30)
        finally:
            await asyncio.sleep(0.05)
            finished.append(True)
        return {}

    gateway = NativeGateway(path, [operation()], dispatch, code_mode=code)
    try:
        name, args = ("cy_tools_execute", {"code": "await tools.call('probe.get', {}); return 1;"}) if code else ("cy_tools_call", {"name": "probe.get"})
        task = asyncio.create_task(gateway.invoke(name, args, "alice"))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert calls == ["probe.get"] and finished == [True]
        results = await asyncio.gather(*(gateway.invoke("cy_tools_search", {"view": "categories"}, f"owner-{i}") for i in range(8)))
        assert all(result["total_functions"] == 1 for result in results)
        if code:
            gateway.dispatch = lambda *a: asyncio.sleep(0, result={"ok": True})
            results = await asyncio.gather(*(gateway.invoke("cy_tools_execute", {"code": "return await tools.call('probe.get', {});"}, f"owner-{i}") for i in range(4)))
            assert all(result["calls"] == 1 for result in results)
    finally:
        await gateway.aclose()


@pytest.mark.asyncio
async def test_real_application_tools_through_mcp(native_build, monkeypatch):
    path, code = native_build
    monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(path))
    service = ColabService()
    try:
        async with Client(create_mcp(service, mode="code" if code else "gateway")) as client:
            names = {tool.name for tool in await client.list_tools()}
            assert len(names) == (6 if code else 5)
            groups = (await client.call_tool("cy_tools_search", {"view": "categories"})).structured_content
            assert groups["total_functions"] == 27
            assert len(groups["categories"]) == 6
            created = (await client.call_tool("cy_tools_call", {"name": "notebooks.create_notebook", "arguments": {"name": "Gateway integration", "cells": []}})).structured_content
            notebook_id = created["id"]
            initial_cells = len(created["cells"])
            await client.call_tool("cy_tools_call", {"name": "cells.add_cell", "arguments": {"notebook_id": notebook_id, "source": "print(42)"}})
            if code:
                result = (await client.call_tool("cy_tools_execute", {"code": "const nb = await tools.call('notebooks.get_notebook', {notebook_id: input.id}); await tools.call('cells.add_cell', {notebook_id: input.id, source: 'print(43)'}); return nb.cells.length;", "input": {"id": notebook_id}})).structured_content
                assert result == {"calls": 2, "result": initial_cells + 1}
            got = (await client.call_tool("cy_tools_call", {"name": "notebooks.get_notebook", "arguments": {"notebook_id": notebook_id}})).structured_content
            assert len(got["cells"]) == initial_cells + (2 if code else 1)
    finally:
        await service.aclose()


@pytest.mark.asyncio
async def test_mcp_private_results_are_session_owned(native_build, monkeypatch):
    path, code = native_build
    monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(path))
    service = ColabService()
    notebook_id = service.notebooks.create("Private result")
    server = create_mcp(service, mode="code" if code else "gateway")
    try:
        async with Client(server) as alice, Client(server) as bob:
            result = (await alice.call_tool("cy_tools_call", {
                "name": "notebooks.get_notebook", "arguments": {"notebook_id": notebook_id},
                "grep": {"text": "Private result"}})).structured_content
            uri = result["resource"]["uri"]
            with pytest.raises(ToolError, match="ResourceNotFound"):
                await bob.call_tool("cy_resources_read", {"uri": uri})
            assert "Private result" in str((await alice.call_tool("cy_resources_read", {"uri": uri})).structured_content)
    finally:
        await service.aclose()


@pytest.mark.asyncio
async def test_http_and_stdio_proxy_use_stateful_backend(native_build, monkeypatch):
    import threading
    import uvicorn
    from colabconnect.mcp_stdio import stdio_proxy
    from conftest import _free_port, _wait_http

    path, code = native_build
    monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(path))
    service = ColabService()
    notebook_id = service.notebooks.create("HTTP private result")
    mcp = create_mcp(service, mode="code" if code else "gateway")
    port = _free_port()
    url = f"http://127.0.0.1:{port}/mcp"
    server = uvicorn.Server(uvicorn.Config(mcp.http_app(path="/mcp", host_origin_protection=False),
                                         host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        _wait_http(url)
        async with Client(url, mode="legacy") as alice, Client(url, mode="legacy") as bob:
            result = (await alice.call_tool("cy_tools_call", {
                "name": "notebooks.get_notebook", "arguments": {"notebook_id": notebook_id},
                "grep": {"text": "HTTP private result"}})).structured_content
            uri = result["resource"]["uri"]
            assert (await alice.call_tool("cy_resources_read", {"uri": uri})).structured_content
            with pytest.raises(ToolError, match="ResourceNotFound"):
                await bob.call_tool("cy_resources_read", {"uri": uri})
        async with Client(url) as sessionless:
            with pytest.raises(ToolError, match="SessionRequired"):
                await sessionless.call_tool("cy_tools_search", {})
        # Same proxy construction as the mcp-stdio command, with a modern
        # front connection and a pinned stateful HTTP backend.
        async with stdio_proxy(url) as proxy, Client(proxy) as client:
            result = (await client.call_tool("cy_tools_call", {
                "name": "notebooks.get_notebook", "arguments": {"notebook_id": notebook_id},
                "grep": {"text": "HTTP private result"}})).structured_content
            assert (await client.call_tool("cy_resources_read", {"uri": result["resource"]["uri"]})).structured_content
    finally:
        server.should_exit = True
        await asyncio.to_thread(thread.join, 10)
        await service.aclose()


def test_missing_library_modes(monkeypatch):
    monkeypatch.delenv("COLABCONNECT_CYMCP_LIBRARY", raising=False)
    monkeypatch.setattr("colabconnect.mcp_gateway.native_library", lambda: None)
    service = ColabService()
    assert create_mcp(service, mode="legacy")
    assert create_mcp(service, mode="auto")
    with pytest.raises(RuntimeError):
        create_mcp(service, mode="gateway")


@pytest.mark.asyncio
async def test_runtime_execution_result_filter(native_build, service, monkeypatch):
    path, code = native_build
    monkeypatch.setenv("COLABCONNECT_CYMCP_LIBRARY", str(path))
    notebook_id = service.notebooks.create("Native result filter")
    calls = []
    principals = []
    invoke = NativeGateway.invoke
    async def audited(self, name, arguments, principal):
        principals.append(principal)
        return await invoke(self, name, arguments, principal)
    monkeypatch.setattr(NativeGateway, "invoke", audited)
    original = service.run_code
    async def counted(*args, **kwargs):
        calls.append(True)
        return await original(*args, **kwargs)
    monkeypatch.setattr(service, "run_code", counted)
    try:
        async with Client(create_mcp(service, mode="code" if code else "gateway")) as client:
            result = (await client.call_tool("cy_tools_call", {
                "name": "execution.run_code", "arguments": {
                    "notebook_id": notebook_id,
                    "code": "print('before'); print('ERROR native filter'); print('after')"},
                "grep": {"text": "ERROR", "limit": 1, "context_lines": 1},
            })).structured_content
            assert result["matches"]
            assert "ERROR native filter" in result["matches"][0]["text"]
            try:
                await client.call_tool("cy_resources_read", {"uri": result["resource"]["uri"]})
            finally:
                assert len(set(principals)) == 1, "Transport changed the result owner between calls"
            assert calls == [True]
    finally:
        await service.disconnect(notebook_id)
        await service.aclose()


@pytest.mark.asyncio
async def test_trace_has_no_application_payload(tmp_path):
    library = Path(os.environ.get("COLABCONNECT_CYMCP_TEST_ROOT", ROOT / "build")) / "native-insight" / LIBRARY
    if not library.is_file():
        pytest.skip("Build native-insight for the trace privacy test")
    marker = "PRIVATE_APPLICATION_PAYLOAD_" + os.urandom(8).hex()
    async def dispatch(name, args):
        return marker
    trace = tmp_path / "application.cytrace"
    gateway = NativeGateway(library, [operation()], dispatch, code_mode=True, trace_file=str(trace))
    try:
        result = await gateway.invoke("cy_tools_execute", {
            "code": "await tools.call('probe.get', {}); return input.value;",
            "input": {"value": marker}}, "private-owner")
        assert result["result"] == marker
    finally:
        await gateway.aclose()
    raw = trace.read_bytes()
    assert len(raw) > 100
    assert b"ColabConnect/GatewayCall" in raw
    assert marker.encode() not in raw
    assert b"private-owner" not in raw
