"""FastAPI app: REST API for the web UI, live events websocket, MCP endpoint."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import uuid
import traceback
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, config
from . import settings as app_settings
from .auth import NotAuthenticatedError
from .colab_client import ACCELERATORS, ColabApiError
from .cyeip_bridge import CyEIPBridge
from .events import bus
from .kernel import KernelError
from .lifecycle import EditorShutdown
from .cell_library import CellLibrary
from .observability import TelemetryStore, JournalHandler, redact
from .mcp_server import activity_log, create_mcp
from .mcp_connections import http_metadata
from .notebooks import CellNotFound, NotebookNotFound
from .paths import frontend_dist, installation_root
from .runtimes import RuntimeNotFound
from .service import ColabService, validate_accelerator
from .updater import UpdateError, install_mode, updater
from .uploads import UploadError, read_blocks

logger = logging.getLogger(__name__)
request_notebook = ContextVar("request_notebook", default=None)

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _is_local(host_header: str | None, origin: str | None) -> bool:
    host = urlsplit(f"//{host_header or ''}").hostname
    if host not in ALLOWED_HOSTS:
        return False
    return not origin or urlsplit(origin).hostname in ALLOWED_HOSTS
FRONTEND_DIST = frontend_dist()


# -- request bodies -----------------------------------------------------------


class LoginFinish(BaseModel):
    code: str


class NewRuntime(BaseModel):
    accelerator: str = "NONE"
    high_mem: bool = False


class NewNotebook(BaseModel):
    name: str
    accelerator: str = "NONE"
    high_mem: bool = False


class Rename(BaseModel):
    name: str


class Settings(BaseModel):
    accelerator: str | None = None
    high_mem: bool | None = None
    pip_packages: list[str] | None = None
    env: dict[str, str] | None = None
    setup_code: str | None = None


class NewCell(BaseModel):
    source: str = ""
    cell_type: str = "code"
    index: int | None = None


class CellPatch(BaseModel):
    source: str | None = None
    cell_type: str | None = None


class Move(BaseModel):
    index: int


class RunAll(BaseModel):
    stop_on_error: bool = True
    from_cell_id: str | None = None


class Disconnect(BaseModel):
    stop_runtime: bool = True


class Attach(BaseModel):
    endpoint: str


class AppSettings(BaseModel):
    auto_stop_minutes: int | None = None


class UploadRequestReply(BaseModel):
    cancelled: bool = False
    errors: list[str] = []


class LibraryCell(BaseModel):
    name: str
    description: str = ""
    source: str
    cell_type: str = "code"


# -- app ------------------------------------------------------------------------


def create_app() -> FastAPI:
    service = ColabService()
    bridge = CyEIPBridge(service)
    editor_shutdown = EditorShutdown()
    telemetry = TelemetryStore(config.APP_DIR / "telemetry.sqlite3")
    library = CellLibrary(config.APP_DIR / "cell-library.json")
    service.runtimes.on_resource_sample = telemetry.sample
    mcp = create_mcp(service)
    mcp_app = mcp.http_app(path="/mcp", host_origin_protection=False, stateless_http=False)
    tasks: set[asyncio.Task[Any]] = set()

    async def _check_updates_periodically():
        while True:
            with contextlib.suppress(Exception):
                await updater.check()
            await asyncio.sleep(3600)

    async def sample_resources():
        while True:
            endpoints = [runtime["endpoint"] for runtime in service.runtimes.list()]
            await asyncio.gather(*(service.runtimes.resources(endpoint) for endpoint in endpoints), return_exceptions=True)
            await asyncio.sleep(15)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.loop = asyncio.get_running_loop()
        bus.add_recorder(telemetry.event)
        handler = JournalHandler(telemetry)
        targets = [logging.getLogger(), logging.getLogger("uvicorn"), logging.getLogger("uvicorn.access")]
        for target in targets:
            target.addHandler(handler)
        telemetry.write("INFO", "application", "Démarrage de ColabConnect")
        try:
            async with mcp_app.lifespan(app):
                if service.auth.status()["authenticated"]:
                    with contextlib.suppress(Exception):
                        await service.runtimes.refresh()
                await updater.confirm()
                monitor = asyncio.create_task(service.monitor())
                update_checker = asyncio.create_task(_check_updates_periodically())
                sampler = asyncio.create_task(sample_resources())
                async def stop_monitors():
                    for task in (monitor, update_checker, sampler):
                        task.cancel()
                    await asyncio.gather(monitor, update_checker, sampler, return_exceptions=True)
                app.state.stop_monitors = stop_monitors
                try:
                    yield
                finally:
                    pending = [monitor, update_checker, sampler, *tasks]
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
        finally:
            # MCP sessions and native callbacks must stop before their service
            # and journal are released.
            await service.aclose()
            telemetry.write("INFO", "application", "Arrêt normal de ColabConnect")
            for target in targets:
                target.removeHandler(handler)
            bus.remove_recorder(telemetry.event)
            await asyncio.to_thread(telemetry.close)

    app = FastAPI(title="ColabConnect", version=__version__, lifespan=lifespan)
    app.state.service = service
    app.state.cyeip_bridge = bridge
    app.state.editor_shutdown = editor_shutdown
    app.state.telemetry = telemetry
    app.state.library = library
    app.state.mcp_connections = mcp.connections
    app.state.shutting_down = False

    @app.middleware("http")
    async def request_journal(request: Request, call_next):
        if app.state.shutting_down and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            return JSONResponse({"detail": "CyColabConnect est en cours de fermeture."}, status_code=503)
        path = request.url.path
        notebook = path.split("/")[3] if path.startswith("/api/notebooks/") else None
        token = request_notebook.set(notebook)
        try:
            response = await call_next(request)
        except Exception as exc:
            telemetry.write("ERROR", "http", f"{request.method} {path}: {type(exc).__name__}: {exc}", notebook, detail={"traceback": traceback.format_exc()})
            raise
        finally:
            request_notebook.reset(token)
        if response.status_code >= 400 or request.method in ("POST", "PUT", "PATCH", "DELETE"):
            telemetry.write("ERROR" if response.status_code >= 400 else "INFO", "http",
                            f"{request.method} {path} · HTTP {response.status_code}", notebook)
        return response

    # -- errors -------------------------------------------------------------

    def _err(status: int, exc: Exception) -> JSONResponse:
        telemetry.write("ERROR" if status >= 500 else "WARNING", type(exc).__name__, str(exc), request_notebook.get(),
                        detail={"traceback": "".join(traceback.format_exception(exc))})
        return JSONResponse({"detail": str(exc)}, status_code=status)

    app.add_exception_handler(NotAuthenticatedError, lambda r, e: _err(401, e))
    for exc_type in (NotebookNotFound, CellNotFound, RuntimeNotFound, FileNotFoundError):
        app.add_exception_handler(exc_type, lambda r, e: _err(404, e))
    app.add_exception_handler(ValueError, lambda r, e: _err(400, e))
    app.add_exception_handler(ColabApiError, lambda r, e: _err(502, e))
    app.add_exception_handler(KernelError, lambda r, e: _err(502, e))
    app.add_exception_handler(UpdateError, lambda r, e: _err(409, e))
    app.add_exception_handler(UploadError, lambda r, e: _err(502, e))

    def background(coro: Any, *, notebook_id: str | None = None) -> None:
        async def runner():
            try:
                await coro
            except Exception as e:
                logger.exception("Background task failed")
                bus.publish("error", notebook_id=notebook_id, message=str(e))

        task = asyncio.create_task(runner())
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    # -- info & auth ------------------------------------------------------------

    @app.get("/api/info")
    async def info(request: Request):
        base = f"http://{config.HOST}:{config.PORT}"
        return {
            "version": __version__,
            "mcp_url": f"{base}/mcp",
            "cyeip_url": f"ws://{config.HOST}:{config.PORT}/cyeip",
            "notebooks_dir": str(service.notebooks.root),
            "backend_dir": str(Path(__file__).resolve().parents[2]),
            "mcp_stdio": (
                  {"command": str(Path(sys.executable).with_name("CyColabConnect-cli" + (".exe" if os.name == "nt" else ""))), "args": ["mcp-stdio", "--url", f"{base}/mcp"]}
                if getattr(sys, "frozen", False) else
                {"command": "uv", "args": ["--directory", str(Path(__file__).resolve().parents[2]), "run", "colabconnect", "mcp-stdio", "--url", f"{base}/mcp"]}
            ),
            "install_mode": install_mode(),
            "accelerators": ACCELERATORS,
        }

    @app.get("/api/activity")
    async def activity():
        return list(activity_log)

    @app.get("/api/logs")
    async def logs(q: str = "", notebook_id: str | None = None, endpoint: str | None = None,
                   level: str | None = None, before: int | None = None, limit: int = Query(200, ge=1, le=1000), since: float | None = None):
        return await asyncio.to_thread(telemetry.logs, q, notebook_id, endpoint, level, before, limit, since)

    @app.get("/api/logs/export")
    async def export_logs(q: str = "", notebook_id: str | None = None, endpoint: str | None = None,
                          level: str | None = None, since: float | None = None):
        def lines():
            before = None
            while True:
                result = telemetry.logs(q, notebook_id, endpoint, level, before, 1000, since)
                for entry in result["entries"]:
                    yield json.dumps(entry, ensure_ascii=False) + "\n"
                if not result["has_more"]:
                    break
                before = result["entries"][-1]["id"]
        return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Content-Disposition": 'attachment; filename="colabconnect-journal.jsonl"'})

    @app.get("/api/mcp/connections")
    async def mcp_connections(notebook_id: str | None = None):
        return mcp.connections.list(notebook_id)

    @app.get("/api/library")
    async def library_list():
        return library.list()

    @app.post("/api/library")
    async def library_save(body: LibraryCell):
        return library.save(body.model_dump())

    @app.put("/api/library/{item_id}")
    async def library_update(item_id: str, body: LibraryCell):
        return library.save(body.model_dump(), item_id)

    @app.delete("/api/library/{item_id}")
    async def library_delete(item_id: str):
        library.delete(item_id)
        return {"ok": True}

    @app.get("/api/drive")
    async def drive_prompts():
        return service.runtimes.drive_prompts()

    @app.post("/api/drive/{prompt_id}/{action}")
    async def drive_action(prompt_id: str, action: str):
        if action not in ("retry", "cancel"):
            raise ValueError("Action Drive inconnue.")
        service.runtimes.drive_action(prompt_id, action)
        return {"ok": True}

    @app.get("/api/cyeip")
    async def cyeip_info():
        return bridge.info()

    @app.websocket("/cyeip")
    async def cyeip_websocket(ws: WebSocket):
        await bridge.websocket(ws)

    @app.get("/api/auth/status")
    async def auth_status():
        return service.auth.status()

    @app.post("/api/auth/login/start")
    async def login_start():
        return {"url": service.auth.start_login()}

    @app.post("/api/auth/login/finish")
    async def login_finish(body: LoginFinish):
        status = await service.auth.finish_login(body.code)
        background(service.runtimes.refresh())
        return status

    @app.post("/api/auth/adc")
    async def login_adc():
        status = await service.auth.use_adc()
        if not status.get("email"):
            with contextlib.suppress(Exception):
                service.auth._email = await service.client.user_email()
                service.auth._save()
        return service.auth.status()

    @app.post("/api/auth/logout")
    async def logout():
        service.auth.logout()
        return service.auth.status()

    @app.get("/api/usage")
    async def usage():
        return await service.client.ccu_info()

    # -- runtimes ---------------------------------------------------------------

    @app.get("/api/runtimes")
    async def list_runtimes(refresh: bool = True):
        return await service.runtimes.refresh() if refresh else service.runtimes.list()

    @app.post("/api/runtimes")
    async def create_runtime(body: NewRuntime):
        return await service.runtimes.create(validate_accelerator(body.accelerator), body.high_mem)

    @app.delete("/api/runtimes/{endpoint}")
    async def stop_runtime(endpoint: str):
        await service.stop_runtime(endpoint)
        return {"ok": True}

    @app.websocket("/api/runtimes/{endpoint}/terminal")
    async def terminal(ws: WebSocket, endpoint: str):
        """Translate between the browser and Jupyter terminal protocols."""
        await ws.accept()
        try:
            async with service.runtimes.terminal(endpoint) as remote:
                # Kept as a separate message so old clients still accept stdout.
                await ws.send_json({"ready": True})
                notebook_id=service.runtimes.get(endpoint).get("notebook_id")
                telemetry.write("INFO","terminal","Terminal connecté",notebook_id,endpoint)

                async def upstream():
                    while True:
                        incoming = await ws.receive_json()
                        if incoming.get("command") and isinstance(incoming.get("data"), str):
                            telemetry.write("INFO", "terminal.command", incoming["data"], notebook_id, endpoint)
                        match incoming:
                            case {"data": str(data)}:
                                await remote.send(json.dumps(["stdin", data]))
                            case {"rows": int(rows), "cols": int(cols)} if rows > 0 and cols > 0:
                                await remote.send(json.dumps(["set_size", rows, cols, 0, 0]))

                async def downstream():
                    async for message in remote:
                        match json.loads(message):
                            case ["stdout", str(data)]:
                                await ws.send_json({"data": data})
                                telemetry.write("INFO", "terminal.output", data, notebook_id, endpoint)
                            case ["disconnect", *_]:
                                return

                tasks_ = [asyncio.create_task(upstream()), asyncio.create_task(downstream())]
                try:
                    done, _ = await asyncio.wait(tasks_, return_when=asyncio.FIRST_COMPLETED)
                    for task in done:
                        task.result()
                finally:
                    for task in tasks_:
                        task.cancel()
                    await asyncio.gather(*tasks_, return_exceptions=True)
        except WebSocketDisconnect:
            return
        except Exception as e:
            telemetry.write("ERROR", "terminal", str(e), endpoint=endpoint)
            with contextlib.suppress(Exception):
                await ws.send_json({"data": f"\r\n\x1b[31m[ColabConnect] Terminal indisponible : {e}\x1b[0m\r\n"})
        with contextlib.suppress(Exception):
            await ws.close()

    # -- app settings ---------------------------------------------------------------

    @app.get("/api/settings")
    async def get_settings():
        return app_settings.public()

    @app.put("/api/settings")
    async def put_settings(body: AppSettings):
        app_settings.update(**body.model_dump(exclude_none=True))
        return app_settings.public()

    # -- self-update ----------------------------------------------------------------

    @app.get("/api/update")
    async def update_status():
        return updater.status()

    @app.post("/api/update/check")
    async def update_check():
        return await updater.check(force=True)

    @app.post("/api/update/install")
    async def update_install():
        return await updater.install()

    @app.get("/api/runtimes/{endpoint}/resources")
    async def runtime_resources(endpoint: str):
        return await service.runtimes.resources(endpoint)

    @app.get("/api/runtimes/{endpoint}/resources/history")
    async def resource_history(endpoint: str, hours: float = Query(24, gt=0, le=720)):
        return await asyncio.to_thread(telemetry.history, endpoint, hours)

    @app.get("/api/runtimes/{endpoint}/files")
    async def list_files(endpoint: str, path: str = "content"):
        return await service.runtimes.list_files(endpoint, path)

    @app.post("/api/runtimes/{endpoint}/files")
    async def upload_file(endpoint: str, file: UploadFile = File(...), directory: str = Form("content")):
        if file.size is None or not file.filename:
            raise ValueError("Nom ou taille du fichier manquant.")
        remote = f"{directory.strip('/')}/{file.filename}"
        return await service.runtimes.upload_file(endpoint, remote, read_blocks(file.read), file.size)

    @app.put("/api/runtimes/{endpoint}/files")
    async def stream_upload(
        request: Request, endpoint: str, name: str, size: int = Query(ge=0),
        directory: str = "content", request_id: str | None = None,
        transfer_id: str | None = None,
    ):
        if not name or "/" in name or "\\" in name:
            raise ValueError("Nom de fichier invalide.")
        remote = f"{directory.strip('/')}/{name}"
        return await service.runtimes.upload_file(endpoint, remote, request.stream(), size, request_id=request_id, transfer_id=transfer_id)

    @app.post("/api/uploads/{transfer_id}/cancel")
    async def cancel_upload(transfer_id: str):
        return {"cancelled": service.runtimes.uploads.cancel(transfer_id)}

    @app.get("/api/uploads")
    async def upload_activity():
        return {"transfers": service.runtimes.uploads.list(), "requests": service.runtimes.uploads.prompts()}

    @app.post("/api/uploads/requests/{request_id}")
    async def finish_upload_request(request_id: str, reply: UploadRequestReply):
        service.runtimes.uploads.finish_request(request_id, reply.cancelled, reply.errors)
        return {"ok": True}

    @app.get("/api/runtimes/{endpoint}/files/download")
    async def download_file(endpoint: str, path: str):
        data = await service.runtimes.download_file(endpoint, path)
        name = path.rstrip("/").split("/")[-1]
        return Response(
            data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    @app.delete("/api/runtimes/{endpoint}/files")
    async def delete_file(endpoint: str, path: str):
        await service.runtimes.delete_file(endpoint, path)
        return {"ok": True}

    # -- notebooks ----------------------------------------------------------------

    nbs = service.notebooks

    def notebook_payload(notebook_id: str) -> dict[str, Any]:
        data = nbs.to_json(notebook_id)
        endpoint = service.notebook_endpoint(notebook_id)
        data["runtime"] = service.runtimes.get(endpoint) if endpoint else None
        data["running_cell"] = service.running_cell(notebook_id)
        return data

    @app.get("/api/notebooks")
    async def list_notebooks():
        return nbs.list()

    @app.post("/api/notebooks")
    async def create_notebook(body: NewNotebook):
        notebook_id = nbs.create(
            body.name,
            settings={"accelerator": validate_accelerator(body.accelerator), "high_mem": body.high_mem},
        )
        return notebook_payload(notebook_id)

    @app.post("/api/notebooks/import")
    async def import_notebook(file: UploadFile = File(...)):
        name = (file.filename or "notebook").removesuffix(".ipynb")
        return notebook_payload(nbs.import_notebook(name, await file.read()))

    @app.get("/api/notebooks/{notebook_id}")
    async def get_notebook(notebook_id: str):
        return notebook_payload(notebook_id)

    @app.get("/api/notebooks/{notebook_id}/download")
    async def download_notebook(notebook_id: str):
        return Response(
            nbs.raw(notebook_id),
            media_type="application/x-ipynb+json",
            headers={"Content-Disposition": f'attachment; filename="{notebook_id}.ipynb"'},
        )

    @app.delete("/api/notebooks/{notebook_id}")
    async def delete_notebook(notebook_id: str):
        if service.notebook_endpoint(notebook_id):
            await service.disconnect(notebook_id, stop_runtime=True)
        nbs.delete(notebook_id)
        return {"ok": True}

    @app.post("/api/notebooks/{notebook_id}/rename")
    async def rename_notebook(notebook_id: str, body: Rename):
        endpoint = service.notebook_endpoint(notebook_id)
        new_id = nbs.rename(notebook_id, body.name)
        if endpoint:
            service.runtimes.bind_notebook(endpoint, new_id)
        return notebook_payload(new_id)

    @app.put("/api/notebooks/{notebook_id}/settings")
    async def update_settings(notebook_id: str, body: Settings):
        changes = body.model_dump(exclude_none=True)
        if "accelerator" in changes:
            changes["accelerator"] = validate_accelerator(changes["accelerator"])
        return nbs.update_settings(notebook_id, **changes)

    @app.post("/api/notebooks/{notebook_id}/cells")
    async def add_cell(notebook_id: str, body: NewCell):
        return {"cell_id": nbs.add_cell(notebook_id, body.source, body.cell_type, body.index)}

    @app.patch("/api/notebooks/{notebook_id}/cells/{cell_id}")
    async def patch_cell(notebook_id: str, cell_id: str, body: CellPatch):
        nbs.update_cell(notebook_id, cell_id, body.source, body.cell_type)
        return {"ok": True}

    @app.delete("/api/notebooks/{notebook_id}/cells/{cell_id}")
    async def delete_cell(notebook_id: str, cell_id: str):
        nbs.delete_cell(notebook_id, cell_id)
        return {"ok": True}

    @app.post("/api/notebooks/{notebook_id}/cells/{cell_id}/move")
    async def move_cell(notebook_id: str, cell_id: str, body: Move):
        nbs.move_cell(notebook_id, cell_id, body.index)
        return {"ok": True}

    # -- execution -----------------------------------------------------------------

    @app.post("/api/notebooks/{notebook_id}/cells/{cell_id}/run", status_code=202)
    async def run_cell(notebook_id: str, cell_id: str):
        nbs.get_cell(notebook_id, cell_id)
        background(service.run_cell(notebook_id, cell_id), notebook_id=notebook_id)
        return {"accepted": True}

    @app.post("/api/notebooks/{notebook_id}/run-all", status_code=202)
    async def run_all(notebook_id: str, body: RunAll):
        nbs.load(notebook_id)
        background(
            service.run_all(notebook_id, body.stop_on_error, None, body.from_cell_id),
            notebook_id=notebook_id,
        )
        return {"accepted": True}

    @app.post("/api/notebooks/{notebook_id}/connect", status_code=202)
    async def connect(notebook_id: str):
        nbs.load(notebook_id)
        background(service.connect(notebook_id), notebook_id=notebook_id)
        return {"accepted": True}

    @app.post("/api/notebooks/{notebook_id}/attach")
    async def attach(notebook_id: str, body: Attach):
        await service.attach(notebook_id, body.endpoint)
        return notebook_payload(notebook_id)

    @app.post("/api/notebooks/{notebook_id}/disconnect")
    async def disconnect(notebook_id: str, body: Disconnect):
        await service.disconnect(notebook_id, body.stop_runtime)
        return notebook_payload(notebook_id)

    @app.post("/api/notebooks/{notebook_id}/interrupt")
    async def interrupt(notebook_id: str):
        await service.interrupt(notebook_id)
        return {"ok": True}

    @app.post("/api/notebooks/{notebook_id}/restart", status_code=202)
    async def restart(notebook_id: str):
        background(service.restart(notebook_id), notebook_id=notebook_id)
        return {"accepted": True}

    @app.post("/api/notebooks/{notebook_id}/clear-outputs")
    async def clear_outputs(notebook_id: str):
        nbs.clear_outputs(notebook_id)
        return {"ok": True}

    # -- live events -------------------------------------------------------------------

    @app.websocket("/api/events")
    async def events(ws: WebSocket):
        await ws.accept()
        client = uuid.uuid4().hex
        editor_shutdown.clients.add(client)

        async def receive_acknowledgements():
            while True:
                reply = await ws.receive_json()
                if isinstance(reply, dict) and reply.get("type") == "shutdown_ready":
                    editor_shutdown.acknowledge(client, reply.get("request_id", ""), reply.get("saved") is True)

        with bus.subscribe() as queue:
            receiver = asyncio.create_task(receive_acknowledgements())
            try:
                while True:
                    next_event = asyncio.create_task(queue.get())
                    try:
                        done, _ = await asyncio.wait([next_event, receiver], return_when=asyncio.FIRST_COMPLETED)
                        if receiver in done:
                            receiver.result()
                            return
                        await ws.send_json(next_event.result())
                    finally:
                        next_event.cancel()
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
                editor_shutdown.clients.discard(client)
                editor_shutdown.acknowledge(client, editor_shutdown.request_id, False)

    # -- MCP + frontend -------------------------------------------------------------------

    documentation = installation_root() / "Documentation"
    if (documentation / "Documentation.html").is_file():
        app.mount("/Documentation", StaticFiles(directory=documentation), name="documentation")

    if FRONTEND_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str):
            candidate = (FRONTEND_DIST / path).resolve()
            if path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return LocalDispatcher(app, mcp_app)


class LocalDispatcher:
    """Top-level ASGI app: routes /mcp to the MCP server, the rest to FastAPI.

    Also rejects non-local Host/Origin headers (DNS rebinding, cross-site
    requests): this server can run arbitrary code on Colab with the user's
    Google credentials.
    """

    def __init__(self, api: FastAPI, mcp_app: Any) -> None:
        self.api = api
        self.mcp_app = mcp_app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket"):
            headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
            if not _is_local(headers.get("host"), headers.get("origin")):
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await JSONResponse({"detail": "Requête non locale refusée"}, status_code=403)(
                        scope, receive, send
                    )
                return
            path = scope["path"]
            if path == "/mcp" or path.startswith("/mcp/"):
                if self.api.state.shutting_down and scope["type"] == "http" and scope["method"] == "POST":
                    await JSONResponse({"detail": "CyColabConnect est en cours de fermeture."}, status_code=503)(scope, receive, send)
                    return
                metadata = {"session_id": headers.get("mcp-session-id")}
                token = http_metadata.set(metadata)
                async def tracked_send(message):
                    if message["type"] == "http.response.start":
                        session = next((value.decode() for key, value in message.get("headers", []) if key.lower() == b"mcp-session-id"), None)
                        if session:
                            metadata["session_id"] = session
                            self.api.state.mcp_connections.touch(session, metadata.get("name"), metadata.get("version"))
                    await send(message)
                try:
                    await self.mcp_app(scope, receive, tracked_send)
                finally:
                    http_metadata.reset(token)
                if scope.get("method") == "DELETE" and headers.get("mcp-session-id"):
                    self.api.state.mcp_connections.close(headers["mcp-session-id"])
                return
        await self.api(scope, receive, send)
