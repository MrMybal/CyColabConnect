"""Bounded-memory transfers from the local machine to a runtime."""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx
from starlette.requests import ClientDisconnect

from .events import bus

CHUNK_SIZE = 4 * 1024 * 1024
logger = logging.getLogger(__name__)


class UploadError(Exception):
    pass


def upload_path(path: str) -> str:
    path = path.strip("/")
    if "\\" in path or "\0" in path or any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError("Chemin de destination invalide.")
    return path


async def read_blocks(read: Callable[[int], Awaitable[bytes]]) -> AsyncIterator[bytes]:
    while block := await read(CHUNK_SIZE):
        yield block


@dataclass
class Transfer:
    id: str
    endpoint: str
    path: str
    size: int
    source: str
    started_at: float = field(default_factory=time.time)
    status: str = "sending"
    sent: int = 0
    error: str | None = None
    finished_at: float | None = None


@dataclass
class UploadRequest:
    id: str
    endpoint: str
    notebook_id: str | None
    directory: str
    reply: asyncio.Future[dict[str, Any]]
    files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    active: int = 0

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "endpoint": self.endpoint, "notebook_id": self.notebook_id,
                "directory": self.directory, "active": self.active}


class FileUploads:
    def __init__(self, request: Callable[..., Awaitable[httpx.Response]]) -> None:
        self._request = request
        self._active: dict[tuple[str, str], Transfer] = {}
        self._history: deque[Transfer] = deque(maxlen=50)
        self._prompts: dict[str, UploadRequest] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def cancel(self, transfer_id: str) -> bool:
        task = self._tasks.get(transfer_id)
        if task and not task.done():
            task.cancel()
            return True
        return False

    def list(self) -> list[dict[str, Any]]:
        return [asdict(item) for item in sorted(
            [*self._active.values(), *self._history], key=lambda item: item.started_at, reverse=True,
        )]

    def busy(self, endpoint: str) -> bool:
        return any(key[0] == endpoint for key in self._active)

    def prompts(self) -> list[dict[str, Any]]:
        return [item.public() for item in self._prompts.values() if not item.reply.done()]

    def _publish_prompts(self) -> None:
        bus.publish("upload_requests", requests=self.prompts())

    async def request_upload(self, endpoint: str, notebook_id: str | None, directory: str) -> dict[str, Any]:
        directory = upload_path(directory) if directory.strip("/") else ""
        prompt = UploadRequest(uuid4().hex, endpoint, notebook_id, directory, asyncio.get_running_loop().create_future())
        self._prompts[prompt.id] = prompt
        self._publish_prompts()
        try:
            return await asyncio.wait_for(prompt.reply, timeout=3600)
        except TimeoutError:
            return {"error": "Délai de sélection ou d'envoi des fichiers dépassé."}
        finally:
            del self._prompts[prompt.id]
            self._publish_prompts()

    def _prompt(self, request_id: str) -> UploadRequest:
        prompt = self._prompts.get(request_id)
        if prompt is None or prompt.reply.done():
            raise FileNotFoundError("Cette demande d'envoi est terminée.")
        return prompt

    def finish_request(self, request_id: str, cancelled: bool, errors: list[str]) -> None:
        prompt = self._prompt(request_id)
        if prompt.active:
            raise ValueError("Un fichier est encore en cours d'envoi.")
        combined_errors = list(dict.fromkeys([*prompt.errors, *errors]))
        prompt.reply.set_result({"data": {"files": prompt.files, "errors": combined_errors, "cancelled": cancelled}})
        self._publish_prompts()

    def cancel_requests(self, endpoint: str) -> None:
        changed = False
        for prompt in self._prompts.values():
            if prompt.endpoint == endpoint and not prompt.reply.done():
                prompt.reply.set_result({"error": "L'exécution du notebook a été interrompue."})
                changed = True
        if changed:
            self._publish_prompts()

    @staticmethod
    def _update(transfer: Transfer) -> None:
        bus.publish("upload_progress", transfer=asdict(transfer))

    async def send(
        self, endpoint: str, path: str, source: AsyncIterator[bytes], size: int, origin: str,
        request_id: str | None = None,
        transfer_id: str | None = None,
    ) -> dict[str, Any]:
        path = upload_path(path)
        prompt = self._prompt(request_id) if request_id else None
        if prompt and (prompt.endpoint != endpoint or prompt.directory != path.rpartition("/")[0]):
            raise ValueError("Ce fichier ne correspond pas à la destination demandée par le notebook.")
        key = (endpoint, path)
        transfer_id = transfer_id or uuid4().hex
        if len(transfer_id) > 64 or not transfer_id.isalnum():
            raise ValueError("Identifiant de transfert invalide.")
        if transfer_id in self._tasks:
            raise ValueError("Identifiant de transfert déjà utilisé.")
        transfer = Transfer(transfer_id, endpoint, path, size, "notebook" if prompt else origin)
        try:
            if key in self._active:
                raise UploadError("Un transfert est déjà en cours vers ce fichier.")
            self._active[key] = transfer
            self._tasks[transfer.id] = asyncio.current_task()
            if prompt:
                prompt.active += 1
                self._publish_prompts()
            self._update(transfer)
            async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as http:
                entry = await self._transfer(http, transfer, source)
            transfer.status = "done"
            if prompt:
                prompt.files.append(f"/{path}")
            return entry
        except (ClientDisconnect, asyncio.CancelledError) as e:
            transfer.error = "Connexion interrompue pendant l'envoi."
            transfer.status = "cancelled"
            if isinstance(e, asyncio.CancelledError):
                raise
            raise UploadError(transfer.error) from e
        except Exception as e:
            transfer.error = str(e) or type(e).__name__
            raise
        finally:
            self._tasks.pop(transfer.id, None)
            if self._active.get(key) is transfer:
                del self._active[key]
                if prompt:
                    prompt.active -= 1
                    self._publish_prompts()
            if transfer.error:
                if transfer.status != "cancelled":
                    transfer.status = "error"
                if prompt:
                    prompt.errors.append(f"/{path} · {transfer.error}")
                logger.warning("Upload %s failed after %s/%s bytes: %s", transfer.id, transfer.sent, size, transfer.error)
            transfer.finished_at = time.time()
            self._history.append(transfer)
            self._update(transfer)
            if transfer.status == "done":
                bus.publish("files_changed", endpoint=endpoint, path=path.rpartition("/")[0])

    async def _transfer(self, http: httpx.AsyncClient, transfer: Transfer, source: AsyncIterator[bytes]) -> dict[str, Any]:
        path, endpoint, size = transfer.path, transfer.endpoint, transfer.size
        directory = path.rpartition("/")[0]
        prefix = f"{directory}/" if directory else ""
        chunked = size > CHUNK_SIZE
        stage = f"{prefix}colabconnect-{transfer.id}.part" if chunked else path
        buffer = bytearray()
        started = False
        try:
            async for data in source:
                if transfer.sent + len(buffer) + len(data) > size:
                    raise UploadError("Les données reçues dépassent la taille annoncée.")
                buffer.extend(data)
                while len(buffer) >= CHUNK_SIZE and transfer.sent + CHUNK_SIZE < size:
                    chunk = transfer.sent // CHUNK_SIZE + 1
                    started = True
                    await self._put(http, endpoint, stage, buffer[:CHUNK_SIZE], chunk)
                    del buffer[:CHUNK_SIZE]
                    transfer.sent += CHUNK_SIZE
                    self._update(transfer)
            if transfer.sent + len(buffer) != size:
                raise UploadError("Le fichier source est incomplet ou sa taille a changé.")
            entry = await self._put(http, endpoint, stage, buffer, -1 if chunked else None)
            transfer.sent = size
            if chunked:
                if entry.get("size") != size:
                    raise UploadError("La taille du fichier reçu par Colab diffère de la taille annoncée.")
                transfer.status = "finishing"
                self._update(transfer)
                entry = await self._commit(http, endpoint, stage, path, f"{stage}.bak")
                started = False
            return entry
        finally:
            if started:
                await self._remove(http, endpoint, stage)

    async def _put(
        self, http: httpx.AsyncClient, endpoint: str, path: str, data: bytearray, chunk: int | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"name": path.rsplit("/", 1)[-1], "path": path, "type": "file",
                                   "format": "base64", "content": base64.b64encode(data).decode("ascii")}
        if chunk is not None:
            payload["chunk"] = chunk
        step = "Envoi du fichier" if chunk is None else ("Dernier bloc" if chunk == -1 else f"Bloc {chunk}")
        response = await self._call(http, endpoint, "PUT", path, step, json=payload)
        return self._model(response, step)

    async def _commit(
        self, http: httpx.AsyncClient, endpoint: str, stage: str, path: str, backup: str,
    ) -> dict[str, Any]:
        existing = await self._call(http, endpoint, "GET", path, "Vérification de la destination",
                                    allow_missing=True, params={"content": "0"})
        has_backup = existing.status_code != 404
        if has_backup:
            if self._model(existing, "Vérification de la destination").get("type") == "directory":
                raise UploadError("Un dossier porte déjà le nom du fichier.")
            try:
                await self._call(http, endpoint, "PATCH", path, "Mise de côté du fichier existant", json={"path": backup})
            except UploadError as error:
                if isinstance(error.__cause__, httpx.RequestError):
                    raise UploadError(f"{error} · Le fichier précédent peut être sous /{backup}.") from error
                raise
        try:
            response = await self._call(http, endpoint, "PATCH", stage, "Enregistrement du fichier", json={"path": path})
        except BaseException:
            if has_backup:
                try:
                    await self._call(http, endpoint, "PATCH", backup, "Restauration du fichier existant", json={"path": path})
                except Exception as restore_error:
                    raise UploadError(f"Le fichier précédent est conservé sous /{backup}. {restore_error}") from restore_error
            raise
        if has_backup:
            await self._remove(http, endpoint, backup)
        return self._model(response, "Enregistrement du fichier")

    @staticmethod
    def _model(response: httpx.Response, step: str) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as e:
            raise UploadError(f"{step} · Réponse de Colab illisible.") from e
        if not isinstance(data, dict):
            raise UploadError(f"{step} · Réponse de Colab inattendue.")
        return data

    async def _remove(self, http: httpx.AsyncClient, endpoint: str, path: str) -> None:
        try:
            await self._call(http, endpoint, "DELETE", path, "Nettoyage du transfert", allow_missing=True, timeout=10)
        except Exception as e:
            logger.warning("Could not remove upload temporary file %r: %s", path, type(e).__name__)

    async def _call(
        self, http: httpx.AsyncClient, endpoint: str, method: str, path: str, step: str,
        allow_missing: bool = False, **kwargs: Any,
    ) -> httpx.Response:
        try:
            response = await self._request(endpoint, method, "/api/contents/" + quote(path, safe="/"), http=http, **kwargs)
        except httpx.TimeoutException as e:
            raise UploadError(f"{step} · Colab n'a pas répondu dans le délai imparti.") from e
        except httpx.RequestError as e:
            raise UploadError(f"{step} · Connexion à Colab interrompue ({type(e).__name__}).") from e
        if response.is_success or (allow_missing and response.status_code == 404):
            return response
        message = {403: "accès refusé", 404: "fichier ou dossier introuvable", 409: "destination déjà utilisée",
                   413: "bloc trop volumineux", 507: "espace disque insuffisant"}.get(response.status_code, response.reason_phrase)
        try:
            detail = response.json().get("message")
            if isinstance(detail, str):
                message = " ".join(detail.split())[:300] or message
        except (ValueError, AttributeError):
            pass
        raise UploadError(f"{step} · HTTP {response.status_code} · {message}")
