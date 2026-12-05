"""In-process CyMCPSDK 0.8.0 bridge. No subprocess or JavaScript runtime service."""
from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import contextvars
import ctypes
import json
import os
import sys
import uuid
import weakref
from pathlib import Path
from typing import Any, Callable

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_context, get_http_request
from fastmcp.tools import Tool, ToolResult
from jsonschema import Draft202012Validator
from pydantic import PrivateAttr


CATEGORIES = {
    "account": {"colab_status"},
    "notebooks": {"list_notebooks", "create_notebook", "get_notebook", "configure_notebook", "delete_notebook"},
    "cells": {"add_cell", "update_cell", "delete_cell", "move_cell"},
    "execution": {"run_cell", "run_notebook", "run_code", "run_shell", "install_packages", "interrupt_kernel", "restart_kernel"},
    "runtimes": {"connect_runtime", "disconnect_runtime", "list_runtimes", "stop_runtime", "runtime_resources", "colab_browser_url", "set_auto_stop"},
    "files": {"list_files", "upload_file", "download_file"},
}
READ_ONLY = {"colab_status", "list_notebooks", "get_notebook", "list_runtimes", "runtime_resources", "list_files", "colab_browser_url"}


def native_library() -> Path | None:
    if path := os.environ.get("COLABCONNECT_CYMCP_LIBRARY"):
        return Path(path).resolve(strict=True)
    filename = "colabconnect_mcp.dll" if os.name == "nt" else "libcolabconnect_mcp.so"
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    path = root / "native" / filename
    return path if path.is_file() else None


def native_features(library: Path) -> int:
    lib = ctypes.CDLL(str(library))
    lib.cc_features.argtypes = []
    lib.cc_features.restype = ctypes.c_uint
    return lib.cc_features()


class GatewayError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class NativeGateway:
    """One host-owned gateway, with bounded SDK resources and cooperative shutdown."""

    def __init__(self, library: Path, operations: list[dict], dispatch: Callable,
                 *, code_mode=False, documentation=(), documents=None,
                 authorize=None, trace_file="", page_size=20):
        self.lib = ctypes.CDLL(str(library))
        self.dispatch = dispatch
        self.authorize = authorize or (lambda principal, name, arguments: True)
        self.documents = documents or {}
        self.active: dict[str, dict] = {}
        self.closed = False
        self.owners = weakref.WeakKeyDictionary()
        self._callback_type = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_void_p)
        signatures = {
            "cc_create": ([ctypes.c_char_p, self._callback_type, ctypes.POINTER(ctypes.c_void_p)], ctypes.c_void_p),
            "cc_reply": ([ctypes.c_void_p, ctypes.c_char_p], None),
            "cc_free": ([ctypes.c_void_p], None),
            "cc_destroy": ([ctypes.c_void_p], None),
            "cc_request": ([ctypes.c_char_p, ctypes.c_char_p], ctypes.c_void_p),
            "cc_cancel": ([ctypes.c_void_p], None),
            "cc_request_free": ([ctypes.c_void_p], None),
            "cc_invoke": ([ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p], ctypes.c_void_p),
            "cc_resource": ([ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t], ctypes.c_void_p),
        }
        for name, (args, returns) in signatures.items():
            fn = getattr(self.lib, name)
            fn.argtypes, fn.restype = args, returns
        self.callback = self._callback_type(self._callback)
        self.host = ctypes.c_void_p()
        config = dict(operations=operations, code_mode=code_mode, documentation=list(documentation),
                      trace_file=trace_file, page_size=page_size)
        self.catalogue = self._decode(self.lib.cc_create(self._json(config), self.callback, ctypes.byref(self.host)))
        try:
            for uri, doc in self.documents.items():
                self._decode(self.lib.cc_resource(self.host, uri.encode(), doc["mime_type"].encode(), doc["size"]))
        except BaseException:
            self.lib.cc_destroy(self.host)
            self.host = None
            raise

    @staticmethod
    def _json(value):
        return json.dumps(value, ensure_ascii=False).encode("utf-8")

    def _decode(self, pointer):
        try:
            value = json.loads(ctypes.string_at(pointer))
        finally:
            self.lib.cc_free(pointer)
        if "error" in value:
            raise GatewayError(**value["error"])
        return value["result"]

    def _callback(self, raw, target):
        kind = "unknown"
        try:
            msg = json.loads(raw)
            kind = msg["kind"]
            if kind == "check_schema":
                Draft202012Validator.check_schema(msg["schema"])
                value = True
            elif kind == "validate":
                Draft202012Validator(msg["schema"]).validate(msg["value"])
                value = True
            elif kind == "authorize":
                value = self.authorize(msg["principal"], msg["name"], msg["arguments"])
            elif kind == "document":
                value = self.documents[msg["uri"]]["read"]()
            elif kind == "call":
                state = self.active[msg["request_id"]]
                async def tracked_call():
                    task = asyncio.current_task()
                    state["handlers"].add(task)
                    try:
                        return await self.dispatch(msg["name"], msg["arguments"])
                    finally:
                        state["handlers"].discard(task)
                future = state["context"].run(asyncio.run_coroutine_threadsafe,
                    tracked_call(), state["loop"])
                state["futures"].add(future)
                try:
                    if state["cancelled"]:
                        future.cancel()
                    value = future.result()
                finally:
                    state["futures"].discard(future)
            else:
                raise ValueError("Unknown host callback")
            response = {"result": value}
        except BaseException as exc:
            # Payloads and validator errors can contain credentials/scripts.
            code = "Cancelled" if isinstance(exc, (asyncio.CancelledError, concurrent.futures.CancelledError)) else "HostError"
            if kind in {"validate", "check_schema"}:
                code = "InvalidParameters" if kind == "validate" else "InvalidSchema"
            response = {"error": {"code": code, "message": "Host request rejected"}}
        self.lib.cc_reply(target, self._json(response))

    async def invoke(self, name: str, arguments: dict, principal: str):
        if self.closed:
            raise RuntimeError("Gateway is closed")
        request_id = uuid.uuid4().hex
        ctx = self.lib.cc_request(principal.encode(), request_id.encode())
        state = dict(context=contextvars.copy_context(), loop=asyncio.get_running_loop(),
                     futures=set(), handlers=set(), cancelled=False, ctx=ctx)
        self.active[request_id] = state
        task = asyncio.create_task(asyncio.to_thread(self.lib.cc_invoke, self.host, ctx, name.encode(), self._json(arguments)))
        state["task"] = task
        try:
            return self._decode(await asyncio.shield(task))
        except asyncio.CancelledError:
            state["cancelled"] = True
            self.lib.cc_cancel(ctx)
            for future in tuple(state["futures"]):
                future.cancel()
            # Drain the native worker before releasing its context or host.
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    pass
            pointer = task.result()
            self.lib.cc_free(pointer)
            raise
        finally:
            # Future.cancel() wakes the native callback before an asynchronous
            # handler's finally block has necessarily completed. This also
            # applies when aclose, rather than the caller, cancels the request.
            if state["handlers"]:
                drain = asyncio.gather(*tuple(state["handlers"]), return_exceptions=True)
                while not drain.done():
                    try:
                        await asyncio.shield(drain)
                    except asyncio.CancelledError:
                        pass
            self.active.pop(request_id, None)
            self.lib.cc_request_free(ctx)

    async def aclose(self):
        self.closed = True
        while self.active:
            for state in tuple(self.active.values()):
                state["cancelled"] = True
                self.lib.cc_cancel(state["ctx"])
                for future in tuple(state["futures"]):
                    future.cancel()
            await asyncio.sleep(0.01)
        if self.host:
            self.lib.cc_destroy(self.host)
            self.host = None


class GatewayTool(Tool):
    _gateway: NativeGateway = PrivateAttr()

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            return await self._run_gateway(arguments)
        except GatewayError as error:
            # Deliver diagnostics to the calling agent without FastMCP logging
            # a dynamic JavaScript exception (which may contain private text).
            return ToolResult(content=str(error), is_error=True)

    async def _run_gateway(self, arguments: dict[str, Any]) -> ToolResult:
        ctx = get_context()
        connection = getattr(ctx.session, "_connection", None)
        principal = getattr(connection, "session_id", None)
        if principal is None:
            try:
                request = get_http_request()
            except RuntimeError:
                request = None
            if request is not None:
                # The modern sessionless HTTP protocol has no client identity
                # for private retained results. Never merge clients by IP/name.
                raise GatewayError("SessionRequired", "Use stateful MCP (Client mode='legacy') or colabconnect mcp-stdio")
            # Modern duplex MCP creates a fresh Connection per request, but
            # keeps the same outbound channel for the lifetime of the pipe.
            outbound = getattr(connection, "outbound", None)
            if outbound is None or not connection.has_standalone_channel:
                raise GatewayError("SessionRequired", "A persistent MCP connection is required")
            principal = self._gateway.owners.setdefault(outbound, uuid.uuid4().hex)
        value = await self._gateway.invoke(self.name, arguments, principal)
        return ToolResult(structured_content=value if isinstance(value, dict) else {"result": value})


def documentation_config():
    """Links are metadata; only explicitly registered documents can be read."""
    from .paths import installation_root
    if filename := os.environ.get("COLABCONNECT_MCP_DOCUMENTATION"):
        data = json.loads(Path(filename).read_text(encoding="utf-8"))
        entries = data.get("entries", []) if data.get("enabled", False) else []
        if data.get("enabled", False) and not entries:
            raise ValueError("An enabled documentation index requires entries")
    root = installation_root() / "Documentation"
    if not filename:
        from . import __version__
        entries = [
            dict(id="ai-guide", title="CyColabConnect AI guide", uri="colabconnect://documentation/ai",
                 kind="ai", format="markdown", mime_type="text/markdown", version=__version__),
            dict(id="manual-content", title="Complete bilingual manual content",
                 uri="colabconnect://documentation/manual", kind="app", format="json", mime_type="application/json",
                 description="Complete CyDoc manifest, including page text; follow resource chunk links."),
        ]
        for language in ("en", "fr"):
            entries.append(dict(id=f"manual-{language}", title=f"CyColabConnect manual ({language})",
                uri=(root / "Documentation.html").as_uri() + f"#/{language}/overview",
                kind="app", format="cydoc", mime_type="text/html", language=language, version=__version__))
    documents = {}
    # Only this application-owned guide is authorized for filesystem reading.
    # Arbitrary file/http entries remain links and are never downloaded.
    for uri, path, mime in (
        ("colabconnect://documentation/ai", root / "DocAI.md", "text/markdown"),
        ("colabconnect://documentation/manual", root / "DocData" / "manifest.json", "application/json"),
    ):
        if path.is_file() and any(e["uri"] == uri for e in entries):
            size = path.stat().st_size
            if size > 8 * 1024 * 1024:
                raise ValueError("Application documentation exceeds its read quota")
            def read_snapshot(path=path, size=size):
                with path.open("rb") as stream:
                    body = stream.read(size + 1)
                if len(body) != size:
                    raise ValueError("Documentation changed; restart the application")
                return body.decode("utf-8")
            documents[uri] = {"mime_type": mime, "size": size, "read": read_snapshot}
    return entries, documents


async def configure_gateway(original: FastMCP, exposed: FastMCP, library: Path, mode: str):
    tools = await original.list_tools()
    mapping = {}
    operations = []
    for tool in tools:
        category = next((key for key, names in CATEGORIES.items() if tool.name in names), None)
        if category is None:
            raise ValueError(f"Missing MCP category for {tool.name}")
        name = f"{category}.{tool.name}"
        mapping[name] = tool.name
        operations.append(dict(name=name, description=tool.description or "",
            inputSchema=tool.parameters, outputSchema=tool.output_schema or {}, read_only=tool.name in READ_ONLY))

    async def dispatch(name, arguments):
        result = await original.call_tool(mapping.get(name, name), arguments)
        if result.is_error:
            raise RuntimeError("Application operation failed")
        if result.structured_content is not None:
            return result.structured_content
        # Preserve text and image blocks from execution operations.
        return {"content": [item.model_dump(mode="json", by_alias=True) for item in result.content]}

    entries, documents = documentation_config()
    gateway = NativeGateway(library, operations, dispatch, code_mode=mode == "code",
        documentation=entries, documents=documents, trace_file=os.environ.get("COLABCONNECT_MCP_TRACE_FILE", ""))
    for definition in gateway.catalogue:
        tool = GatewayTool(name=definition["name"], description=definition["description"], parameters=definition["inputSchema"])
        tool._gateway = gateway
        exposed.add_tool(tool)
    return gateway


def wrap_mcp(original: FastMCP, mode: str | None = None) -> FastMCP:
    mode = mode or os.environ.get("COLABCONNECT_MCP_MODE", "auto")
    if mode not in {"auto", "legacy", "gateway", "code"}:
        raise ValueError("COLABCONNECT_MCP_MODE must be auto, legacy, gateway or code")
    if mode == "legacy":
        return original
    library = native_library()
    if library is None:
        if mode == "auto":
            return original
        raise RuntimeError("Build the CyMCPSDK application library or select legacy mode")
    if mode == "auto":
        mode = "code" if native_features(library) & 1 else "gateway"

    @contextlib.asynccontextmanager
    async def lifespan(server):
        gateway = await configure_gateway(original, server, library, mode)
        try:
            yield {}
        finally:
            await gateway.aclose()

    server = FastMCP("colabconnect", instructions="""Discover operations with cy_tools_search
(view: categories for groups, category for filtered summaries). Load only needed
schemas with cy_tools_describe, then invoke cy_tools_call. Use grep to filter once; continue the
retained resource with cy_resources_grep, copying all options and nextCursor.
Never replay a mutation to recover results. Optional view: documentation lists
links only; use cy_resources_read for readable documents. If cy_tools_execute is
present, it runs an async JavaScript function body inside this application;
tools.call chains APIs and only the return value is sent back. No host OS APIs.
Colab GPU execution consumes quota; release runtimes after use.
""", lifespan=lifespan)
    server.connections = original.connections
    # Same connection tracking, with payload-free records for gateway requests.
    from .mcp_server import ActivityMiddleware
    server.add_middleware(ActivityMiddleware(server.connections))
    return server
