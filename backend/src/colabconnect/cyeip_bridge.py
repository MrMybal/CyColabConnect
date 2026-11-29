"""Local CyEIP v1 host, compatible with CyEIP::Peer's binary MessagePack wire.

This bridge serves its own application identity. Other products use a separate
Runtime with APP_ID and the contracts in integrations/cyeip/ColabConnect.h.
No Google credential or runtime proxy token crosses this interface.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import platform
import re
import secrets
import struct
from collections import defaultdict
from pathlib import Path
from typing import Any

import msgpack
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import __version__, config
from .auth import NotAuthenticatedError
from .events import bus
from .notebooks import NotebookNotFound
from .service import ColabService, outputs_to_text, validate_accelerator

APP_ID = "mrmybal.cycolabconnect"
MAX_FRAME = 16 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_JOBS = 16
HEADER = struct.Struct(">BBHQI")


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateNotebook(Empty):
    name: str = Field(min_length=1, max_length=200)
    accelerator: str = "NONE"
    highMem: bool = False
    pipPackages: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    setupCode: str = ""


class NotebookRequest(Empty):
    notebookId: str = Field(min_length=1, max_length=128)


class CodeRequest(NotebookRequest):
    code: str = Field(min_length=1, max_length=1024 * 1024)
    timeout: float = Field(default=3600, gt=0, le=86400)


class ShellRequest(NotebookRequest):
    command: str = Field(min_length=1, max_length=1024 * 1024)
    timeout: float = Field(default=3600, gt=0, le=86400)


class DisconnectRequest(NotebookRequest):
    stopRuntime: bool = True


class FileRequest(NotebookRequest):
    path: str = Field(min_length=1, max_length=4096)


class WriteFileRequest(FileRequest):
    base64: str = Field(max_length=12 * 1024 * 1024)


CONTRACTS: dict[str, type[BaseModel]] = {
    "colab.status": Empty,
    "colab.notebook.list": Empty,
    "colab.notebook.create": CreateNotebook,
    "colab.code.execute": CodeRequest,
    "colab.shell.execute": ShellRequest,
    "colab.runtime.connect": NotebookRequest,
    "colab.runtime.disconnect": DisconnectRequest,
    "colab.runtime.resources": NotebookRequest,
    "colab.file.read": FileRequest,
    "colab.file.write": WriteFileRequest,
}


def encode_frame(kind: int, job: int = 0, meta: dict | None = None, payload: Any = None) -> bytes:
    metadata = msgpack.packb(meta or {}, use_bin_type=True)
    body = b"" if payload is None else msgpack.packb(payload, use_bin_type=True)
    if len(metadata) + len(body) > MAX_FRAME:
        raise ValueError("CyEIP frame exceeds 16 MiB")
    return HEADER.pack(kind, 0, 0, job, len(metadata)) + metadata + body


def decode_frame(data: bytes) -> tuple[int, int, dict, bytes]:
    if len(data) < HEADER.size or len(data) > MAX_FRAME + HEADER.size:
        raise ValueError("Invalid CyEIP frame size")
    kind, flags, reserved, job, size = HEADER.unpack_from(data)
    if flags or reserved or size > len(data) - HEADER.size:
        raise ValueError("Invalid CyEIP frame header")
    meta = msgpack.unpackb(data[HEADER.size:HEADER.size + size], raw=False, strict_map_key=True)
    if not isinstance(meta, dict):
        raise ValueError("CyEIP metadata must be a map")
    return kind, job, meta, data[HEADER.size + size:]


def token_file() -> Path:
    return config.APP_DIR / "cyeip-token"


def load_token() -> str:
    if token := os.environ.get("COLABCONNECT_CYEIP_TOKEN"):
        if len(token) < 24:
            raise ValueError("COLABCONNECT_CYEIP_TOKEN doit contenir au moins 24 caractères.")
        return token
    config.ensure_dirs()
    path = token_file()
    try:
        token = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        token = secrets.token_urlsafe(32)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            token = path.read_text(encoding="utf-8").strip()
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(token + "\n")
    if len(token) < 24:
        raise ValueError("Jeton CyEIP invalide : utilisez au moins 24 caractères.")
    return token


def json_result(value: Any) -> dict[str, str]:
    return {"json": json.dumps(value, ensure_ascii=False)}


class CyEIPBridge:
    def __init__(self, service: ColabService) -> None:
        self.service = service
        self.token = load_token()
        self._notebook_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.active_jobs = 0
        self._connections = 0

    def info(self) -> dict[str, Any]:
        return {
            "app_id": APP_ID, "protocol": 1,
            "url": f"ws://{config.HOST}:{config.PORT}/cyeip",
            "token_file": None if os.environ.get("COLABCONNECT_CYEIP_TOKEN") else str(token_file()),
            "token_env": "COLABCONNECT_CYEIP_TOKEN",
            "capabilities": list(CONTRACTS), "active_jobs": self.active_jobs,
            "connections": self._connections,
        }

    async def dispatch(self, capability: str, request: BaseModel) -> dict[str, Any]:
        svc = self.service
        if capability == "colab.status":
            auth = svc.auth.status()
            return json_result({"authenticated": auth["authenticated"], "runtimes": svc.runtimes.list()})
        if capability == "colab.notebook.list":
            return json_result(svc.notebooks.list())
        if capability == "colab.notebook.create":
            notebook_id = svc.notebooks.create(request.name, settings={
                "accelerator": validate_accelerator(request.accelerator), "high_mem": request.highMem,
                "pip_packages": request.pipPackages, "env": request.env, "setup_code": request.setupCode,
            })
            return {"notebookId": notebook_id}
        notebook_id = request.notebookId
        if capability in ("colab.code.execute", "colab.shell.execute"):
            operation = svc.run_code if capability == "colab.code.execute" else svc.run_shell
            source = request.code if capability == "colab.code.execute" else request.command
            result = await operation(notebook_id, source, request.timeout)
            return {
                "status": result.status, "executionCount": result.execution_count,
                "text": outputs_to_text(result.outputs),
                "outputsJson": json.dumps(result.outputs, ensure_ascii=False),
            }
        if capability == "colab.runtime.connect":
            return json_result(await svc.connect(notebook_id))
        if capability == "colab.runtime.disconnect":
            await svc.disconnect(notebook_id, request.stopRuntime)
            return json_result({"disconnected": True})
        endpoint = svc.notebook_endpoint(notebook_id)
        if not endpoint:
            raise ValueError("Aucun runtime connecté : appelez colab.runtime.connect.")
        if capability == "colab.runtime.resources":
            return json_result(await svc.runtimes.resources(endpoint))
        if capability == "colab.file.read":
            # Contents metadata is checked before loading the file into memory.
            entries = await svc.runtimes.list_files(endpoint, str(Path(request.path).parent).replace("\\", "/"))
            entry = next((e for e in entries if e["name"] == Path(request.path).name), None)
            if entry is None or entry.get("type") != "file":
                raise FileNotFoundError(request.path)
            if entry.get("size") is None or entry["size"] > MAX_FILE:
                raise ValueError("Fichier trop volumineux pour CyEIP (8 Mio) ; utilisez l'API de fichiers HTTP.")
            data = await svc.runtimes.download_file(endpoint, request.path)
            if len(data) > MAX_FILE:
                raise ValueError("Fichier trop volumineux pour CyEIP (8 Mio).")
            return {"base64": base64.b64encode(data).decode("ascii"), "size": len(data)}
        data = base64.b64decode(request.base64, validate=True)
        if len(data) > MAX_FILE:
            raise ValueError("Fichier trop volumineux pour CyEIP (8 Mio).")

        async def blocks():
            for offset in range(0, len(data), 256 * 1024):
                yield data[offset:offset + 256 * 1024]

        return json_result(await svc.runtimes.upload_file(endpoint, request.path, blocks(), len(data), origin="cyeip"))

    async def websocket(self, ws: WebSocket) -> None:
        await ws.accept()
        jobs: dict[int, asyncio.Task] = {}
        send_lock = asyncio.Lock()
        received = 0

        async def send(kind: int, job: int = 0, meta: dict | None = None, payload: Any = None):
            frame = encode_frame(kind, job, meta, payload)
            async with send_lock:
                await ws.send_bytes(frame)

        async def error(job: int, code: str, message: str):
            message = re.sub(r"(colab-runtime-proxy-token=)[^&#\s]+", r"\1[masked]", message, flags=re.IGNORECASE)
            await send(24, job, {"code": code, "message": message})

        async def acknowledge_early_cancel(job: int):
            with contextlib.suppress(Exception):
                await error(job, "cancelled", "Job cancelled before execution.")

        def completed(task: asyncio.Task, job: int):
            # A task cancelled before its first instruction never enters the
            # coroutine's finally block. Release its slot and acknowledge it.
            if jobs.get(job) is task:
                jobs.pop(job, None)
                if task.cancelled():
                    asyncio.create_task(acknowledge_early_cancel(job))

        async def execute(job: int, capability: str, request: BaseModel):
            notebook_id = getattr(request, "notebookId", None)
            self.active_jobs += 1
            bus.publish("cyeip_call", id=str(job), capability=capability, status="running", notebook_id=notebook_id)
            try:
                if notebook_id:
                    async with self._notebook_locks[notebook_id]:
                        result = await self.dispatch(capability, request)
                else:
                    result = await self.dispatch(capability, request)
                await send(23, job, {"resources": []}, result)
                bus.publish("cyeip_call", id=str(job), capability=capability, status="ok", notebook_id=notebook_id)
            except asyncio.CancelledError:
                with contextlib.suppress(Exception):
                    await error(job, "cancelled", "Job cancelled; running code was interrupted.")
                bus.publish("cyeip_call", id=str(job), capability=capability, status="cancelled", notebook_id=notebook_id)
            except Exception as exc:
                code = ("unauthenticated" if isinstance(exc, NotAuthenticatedError) else
                        "notFound" if isinstance(exc, (NotebookNotFound, FileNotFoundError)) else
                        "invalidArgument" if isinstance(exc, ValueError) else "providerError")
                await error(job, code, str(exc))
                bus.publish("cyeip_call", id=str(job), capability=capability, status="error", notebook_id=notebook_id)
            finally:
                jobs.pop(job, None)
                self.active_jobs -= 1

        try:
            try:
                kind, job, hello, payload = decode_frame(await asyncio.wait_for(ws.receive_bytes(), 10))
            except (ValueError, TimeoutError, msgpack.UnpackException):
                await send(3, meta={"code": "invalidArgument", "message": "Expected binary CyEIP HELLO"})
                return
            reason = None
            if kind != 1 or job or payload:
                reason = ("invalidArgument", "Expected HELLO")
            elif hello.get("app") != APP_ID:
                reason = ("permissionDenied", f"This bridge serves {APP_ID}; use a dedicated Runtime.")
            elif not isinstance(hello.get("protocol"), list) or 1 not in hello["protocol"]:
                reason = ("versionMismatch", "CyEIP protocol 1 required")
            elif not isinstance(hello.get("token"), str) or not secrets.compare_digest(hello["token"].encode(), self.token.encode()):
                reason = ("unauthenticated", "Invalid bridge token")
            if reason:
                await send(3, meta={"code": reason[0], "message": reason[1]})
                return
            if self._connections >= 32:
                await send(3, meta={"code": "resourceExhausted", "message": "Too many bridge clients"})
                return
            self._connections += 1
            await send(2, meta={
                "protocol": 1, "session": "", "resumeKey": "", "resumeGraceMs": 0,
                "resumed": False, "received": 0, "app": APP_ID, "appVersion": __version__,
                "capabilities": [{"name": name, "major": 1, "minor": 0, "shape": "unary"} for name in CONTRACTS],
                "machine": {"os": platform.system().lower(), "arch": platform.machine(),
                            "cpuCores": os.cpu_count() or 0, "memoryMB": 0, "extra": {"backend": "Google Colab"}},
                "limits": {"maxFrameBytes": MAX_FRAME, "maxJobs": MAX_JOBS, "maxResourceBytes": 0},
            })
            try:
                while True:
                    kind, job, meta, payload = decode_frame(await ws.receive_bytes())
                    if kind in (10, 11, 12, 13, 30):
                        received += 1
                        await send(42, meta={"received": received})
                    if kind == 40:
                        await send(41, meta=meta)
                    elif kind == 50:
                        break
                    elif kind == 13:
                        if task := jobs.get(job):
                            task.cancel()
                    elif kind == 10:
                        capability = meta.get("capability", "")
                        if not job or job in jobs:
                            await error(job, "invalidArgument", "Job id must be nonzero and unique")
                        elif meta.get("major", 1) != 1 or meta.get("minor", 0) != 0:
                            await error(job, "versionMismatch", "Capability version 1.0 required")
                        elif capability not in CONTRACTS:
                            await error(job, "notFound", "Capability not exposed")
                        elif meta.get("resources"):
                            await error(job, "invalidArgument", "Use colab.file.read/write; blob resources are not supported")
                        elif len(jobs) >= MAX_JOBS or self.active_jobs >= 64:
                            await error(job, "resourceExhausted", "Too many active jobs")
                        else:
                            try:
                                value = msgpack.unpackb(payload, raw=False, strict_map_key=True)
                                request = CONTRACTS[capability].model_validate(value)
                            except (ValueError, TypeError, ValidationError, msgpack.UnpackException) as exc:
                                await error(job, "invalidArgument", str(exc))
                                continue
                            await send(20, job, {"queuePosition": 0})
                            task = asyncio.create_task(execute(job, capability, request))
                            jobs[job] = task
                            task.add_done_callback(lambda done, wire=job: completed(done, wire))
                    elif kind == 30:
                        await send(31, job, {"digests": []})
                    elif kind not in (41, 42):
                        await error(job, "invalidArgument", "Unsupported message for unary Colab bridge")
            finally:
                self._connections -= 1
        except (WebSocketDisconnect, RuntimeError, ValueError, msgpack.UnpackException):
            pass
        finally:
            # No advertised resume: disconnects interrupt pending executions.
            pending = list(jobs.values())
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            with contextlib.suppress(Exception):
                await ws.close()
