"""Smoke a packaged app with isolated data and a normal WM_CLOSE shutdown."""

import argparse
import asyncio
import ctypes
from ctypes import wintypes
import json
import os
import signal
from pathlib import Path
import socket
import subprocess
import time
import urllib.request
import uuid

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
import websockets
import psutil


def windows_lifecycle_window(pid: int) -> int:
    user32 = ctypes.WinDLL("user32")
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found = []

    @callback_type
    def callback(hwnd, _):
        window_pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, name, len(name))
        if window_pid.value == pid and name.value.startswith("CyColabConnectLifecycle-"):
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    assert len(found) == 1, "Expected one application lifecycle window"
    return found[0]


def verify_tray(pid: int) -> None:
    class Identifier(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("guidItem", ctypes.c_byte * 16)]
    shell32 = ctypes.WinDLL("shell32")
    shell32.Shell_NotifyIconGetRect.argtypes = [ctypes.POINTER(Identifier), ctypes.POINTER(wintypes.RECT)]
    shell32.Shell_NotifyIconGetRect.restype = ctypes.c_long
    identifier = Identifier(cbSize=ctypes.sizeof(Identifier), hWnd=windows_lifecycle_window(pid), uID=1)
    rectangle = wintypes.RECT()
    assert shell32.Shell_NotifyIconGetRect(ctypes.byref(identifier), ctypes.byref(rectangle)) == 0


def close_process(pid: int, *, tray_menu: bool = False) -> None:
    if os.name != "nt":
        os.kill(pid, signal.SIGTERM)
        return
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    # Exercise the tray's actual Quit command, as well as CyInstaller's WM_CLOSE.
    user32.PostMessageW(windows_lifecycle_window(pid), 0x111 if tray_menu else 0x10, 1002 if tray_menu else 0, 0)


async def verify_stdio(info: dict, env: dict, port: int) -> None:
    command = info["mcp_stdio"]
    transport = StdioTransport(command["command"], command["args"], env=env)
    async with Client(transport) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        assert names == {"cy_tools_search", "cy_tools_describe", "cy_tools_call", "cy_tools_execute", "cy_resources_read", "cy_resources_grep"}, names
        categories = (await client.call_tool("cy_tools_search", {"view": "categories"})).structured_content
        assert categories["total_functions"] == 27
        documents = (await client.call_tool("cy_tools_search", {"view": "documentation"})).structured_content
        assert documents["total_documents"] == 4
        assert any(item["kind"] == "ai" and item["readable"] for item in documents["documentation"])
        result = await client.call_tool("cy_tools_execute", {
            "code": "const values = await tools.call('notebooks.list_notebooks', {}); const status = await tools.call('account.colab_status', {}); return {notebooks: values, authenticated: status.auth.authenticated};"})
        assert result.structured_content["calls"] == 2
        await client.call_tool("cy_resources_read", {"uri": "colabconnect://documentation/ai"})


async def save_and_close(pid: int, port: int) -> None:
    async with websockets.connect(f"ws://127.0.0.1:{port}/api/events") as events:
        close_process(pid)
        async with asyncio.timeout(10):
            while True:
                message = json.loads(await events.recv())
                if message["type"] == "app_closing":
                    break
            await events.send(json.dumps({"type": "shutdown_ready", "request_id": message["request_id"], "saved": False}))
            while json.loads(await events.recv())["type"] != "close_cancelled":
                pass
            assert psutil.pid_exists(pid)
            close_process(pid, tray_menu=True)
            while True:
                message = json.loads(await events.recv())
                if message["type"] == "app_closing":
                    break
            # An editor must have time to flush before the server exits.
            await asyncio.sleep(0.2)
            assert psutil.pid_exists(pid)
            await events.send(json.dumps({"type": "shutdown_ready", "request_id": message["request_id"], "saved": True}))
            try:
                while True:
                    await events.recv()
            except websockets.ConnectionClosed:
                pass


async def verify_quit_with_idle_clients(process: subprocess.Popen, port: int) -> None:
    # Keep a real MCP SSE session and an unfinished HTTP request open while
    # quitting. Closing the UI alone does not exercise these connections.
    async with Client(f"http://127.0.0.1:{port}/mcp", mode="legacy") as client:
        await client.call_tool("cy_tools_call", {"name": "notebooks.list_notebooks"})
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(f"GET /api/info HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n".encode())
        await writer.drain()
        try:
            await save_and_close(process.pid, port)
            async with asyncio.timeout(12):
                # poll() also reaps the child on Unix; a zombie still has a PID.
                while process.poll() is None:
                    await asyncio.sleep(.05)
        finally:
            writer.close()
            await writer.wait_closed()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "build" / ("smoke-" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "COLABCONNECT_HOME": str(root), "COLABCONNECT_PORT": str(port)}
    for name in ("COLABCONNECT_CYMCP_LIBRARY", "COLABCONNECT_MCP_MODE", "COLABCONNECT_MCP_DOCUMENTATION", "COLABCONNECT_MCP_TRACE_FILE"):
        env.pop(name, None)
    proc = subprocess.Popen([str(args.executable.resolve()), "--no-browser"], env=env)
    try:
        for _ in range(200):
            log = root / "application.log"
            if log.exists() and "Traceback" in log.read_text(encoding="utf-8", errors="replace"):
                raise RuntimeError("Packaged application failed; see log below")
            if proc.poll() is not None:
                raise RuntimeError(f"Application exited with {proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1) as response:
                    info = json.load(response)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Packaged application didn't start")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/cyeip", timeout=5) as response:
            bridge = json.load(response)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            assert b"<html" in response.read()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/Documentation/Documentation.html", timeout=5) as response:
            assert b"DocData/viewer.js" in response.read()
        assert len(bridge["capabilities"]) == 10
        assert Path(bridge["token_file"]).is_file()
        if os.name == "nt":
            verify_tray(proc.pid)
        # A first frozen CLI launch can be slow while Windows scans its bundled
        # Python libraries. Keep this cold-start check bounded independently.
        asyncio.run(asyncio.wait_for(verify_stdio(info, env, port), 90))
        # Allow the transport setup to finish on a loaded host. The actual
        # save handshake and process exit retain their own 10/12 second bounds.
        asyncio.run(asyncio.wait_for(verify_quit_with_idle_clients(proc, port), 90))
        assert proc.wait(15) == 0
        print(json.dumps({"version": info["version"], "mode": info["install_mode"], "ui": "ok", "documentation": "ok", "bridge": "ok", "MCP_stdio": "ok", "editor_save_refusal": "ok", "editor_save_ack": "ok", "normal_close": "ok", "idle_MCP_and_HTTP_shutdown": "ok", "windows_tray": "ok" if os.name == "nt" else "n/a"}))
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(10)
        log = root / "application.log"
        if log.exists():
            print(log.read_text(encoding="utf-8")[-4000:])


if __name__ == "__main__":
    main()
