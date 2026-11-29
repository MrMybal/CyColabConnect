"""Tracks Colab runtimes (VMs), their kernels, and the runtime file API."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from typing import Any
from uuid import uuid4
from urllib.parse import quote

import contextlib
from typing import AsyncIterator
from urllib.parse import urlencode, urlparse

import httpx
import websockets

from . import config
from .colab_client import XSSI_PREFIX, Assignment, ColabApiError, ColabClient
from .events import bus
from .kernel import KernelSession
from .uploads import CHUNK_SIZE, FileUploads

logger = logging.getLogger(__name__)

DRIVE_CONSENT_TIMEOUT = 110


class RuntimeNotFound(Exception):
    pass


class TerminalError(Exception):
    pass


class RuntimeManager:
    def __init__(self, client: ColabClient) -> None:
        self.client = client
        self._records: dict[str, dict[str, Any]] = {}
        self._kernels: dict[str, KernelSession] = {}
        self._lock = asyncio.Lock()
        # In-memory activity tracking (for idle auto-stop).
        self._last_activity: dict[str, float] = {}
        self._terminals: dict[str, int] = {}
        self._cpu_samples: dict[str, tuple[int, int]] = {}
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10), limits=httpx.Limits(max_connections=16, max_keepalive_connections=8))
        self._resource_locks: dict[str, asyncio.Lock] = {}
        self._resource_cache: dict[str, dict] = {}
        self.on_resource_sample = None
        self._drive_prompts: dict[str, dict] = {}
        self._drive_waiters: dict[str, asyncio.Event] = {}
        self.uploads = FileUploads(self._runtime_request)
        self._load()
        now = time.time()
        for endpoint in self._records:
            self._last_activity[endpoint] = now

    # -- persistence -----------------------------------------------------------

    def _load(self) -> None:
        if config.RUNTIMES_PATH.exists():
            try:
                self._records = json.loads(config.RUNTIMES_PATH.read_text())
            except Exception:
                self._records = {}

    def _save(self) -> None:
        config.ensure_dirs()
        config.RUNTIMES_PATH.write_text(json.dumps(self._records, indent=2))

    def _public(self, rec: dict[str, Any]) -> dict[str, Any]:
        kernel = self._kernels.get(rec["endpoint"])
        return {
            "endpoint": rec["endpoint"],
            "accelerator": rec["accelerator"],
            "variant": rec["variant"],
            "high_mem": rec["high_mem"],
            "notebook_id": rec.get("notebook_id"),
            "created_at": rec.get("created_at"),
            "managed": rec.get("managed", True),
            "kernel_id": rec.get("kernel_id"),
            "kernel_connected": bool(kernel and kernel.connected),
            "kernel_state": kernel.execution_state if kernel else "disconnected",
            "colab_url": self.client.browser_url(rec["endpoint"]),
            "last_activity": self._last_activity.get(rec["endpoint"]),
            "busy": self.is_busy(rec["endpoint"]),
            "terminals": self._terminals.get(rec["endpoint"], 0),
        }

    # -- activity ----------------------------------------------------------------

    def touch(self, endpoint: str) -> None:
        self._last_activity[endpoint] = time.time()

    def is_busy(self, endpoint: str) -> bool:
        kernel = self._kernels.get(endpoint)
        running = bool(kernel and (kernel.busy or kernel.execution_state == "busy"))
        return running or self._terminals.get(endpoint, 0) > 0 or self.uploads.busy(endpoint)

    def idle_endpoints(self, max_idle_seconds: float) -> list[str]:
        """Managed runtimes with no activity for ``max_idle_seconds``."""
        now = time.time()
        return [
            endpoint
            for endpoint, rec in self._records.items()
            if rec.get("managed", True)
            and not self.is_busy(endpoint)
            and now - self._last_activity.get(endpoint, now) >= max_idle_seconds
        ]

    # -- lifecycle -------------------------------------------------------------

    async def refresh(self) -> list[dict[str, Any]]:
        """Sync local records with the assignments that exist server-side."""
        assignments = await self.client.list_assignments()
        async with self._lock:
            live = {a.endpoint for a in assignments}
            for a in assignments:
                rec = self._records.get(a.endpoint)
                if rec is None:
                    rec = {**a.to_dict(), "created_at": time.time(), "managed": False}
                    self._records[a.endpoint] = rec
                    self._last_activity.setdefault(a.endpoint, time.time())
                else:
                    rec.update(proxy_url=a.proxy_url, proxy_token=a.proxy_token,
                               token_expires_at=a.token_expires_at)
            for endpoint in list(self._records):
                if endpoint not in live:
                    self.uploads.cancel_requests(endpoint)
                    self._records.pop(endpoint)
                    self._last_activity.pop(endpoint, None)
                    self._cpu_samples.pop(endpoint, None)
                    kernel = self._kernels.pop(endpoint, None)
                    if kernel:
                        await kernel.close()
            self._save()
        runtimes = self.list()
        bus.publish("runtimes", runtimes=runtimes)
        return runtimes

    def list(self) -> list[dict[str, Any]]:
        return [self._public(r) for r in self._records.values()]

    def get(self, endpoint: str) -> dict[str, Any]:
        rec = self._records.get(endpoint)
        if rec is None:
            raise RuntimeNotFound(f"Runtime inconnu : {endpoint}")
        return self._public(rec)

    def exists(self, endpoint: str | None) -> bool:
        return bool(endpoint) and endpoint in self._records

    async def create(
        self, accelerator: str = "NONE", high_mem: bool = False, notebook_id: str | None = None
    ) -> dict[str, Any]:
        bus.publish("runtime_status", status="assigning", accelerator=accelerator, notebook_id=notebook_id)
        try:
            a: Assignment = await self.client.assign(accelerator, high_mem)
        except Exception as e:
            bus.publish("runtime_status", status="error", error=str(e), notebook_id=notebook_id)
            raise
        async with self._lock:
            self._records[a.endpoint] = {
                **a.to_dict(),
                "notebook_id": notebook_id,
                "created_at": time.time(),
                "managed": True,
            }
            self._save()
        self.touch(a.endpoint)
        bus.publish("runtime_status", status="ready", endpoint=a.endpoint, notebook_id=notebook_id)
        bus.publish("runtimes", runtimes=self.list())
        return self.get(a.endpoint)

    async def stop(self, endpoint: str) -> None:
        self.uploads.cancel_requests(endpoint)
        kernel = self._kernels.pop(endpoint, None)
        if kernel:
            await kernel.close(shutdown=True)
        try:
            await self.client.unassign(endpoint)
        except ColabApiError as e:
            if e.status != 404:
                raise
        async with self._lock:
            self._records.pop(endpoint, None)
            self._last_activity.pop(endpoint, None)
            self._cpu_samples.pop(endpoint, None)
            self._save()
        bus.publish("runtime_status", status="stopped", endpoint=endpoint)
        bus.publish("runtimes", runtimes=self.list())

    def bind_notebook(self, endpoint: str, notebook_id: str | None) -> None:
        rec = self._records.get(endpoint)
        if rec is not None:
            rec["notebook_id"] = notebook_id
            self._save()

    # -- credentials -----------------------------------------------------------

    async def credentials(self, endpoint: str) -> tuple[str, str]:
        rec = self._records.get(endpoint)
        if rec is None:
            raise RuntimeNotFound(f"Runtime inconnu : {endpoint}")
        if rec["token_expires_at"] - time.time() < config.PROXY_TOKEN_REFRESH_MARGIN:
            await self.refresh()
            rec = self._records.get(endpoint)
            if rec is None:
                raise RuntimeNotFound(f"Le runtime {endpoint} n'existe plus côté Colab.")
        return rec["proxy_url"], rec["proxy_token"]

    # -- kernels ---------------------------------------------------------------

    def kernel(self, endpoint: str) -> KernelSession:
        if endpoint not in self._records:
            raise RuntimeNotFound(f"Runtime inconnu : {endpoint}")
        kernel = self._kernels.get(endpoint)
        if kernel is None:
            def remember(kernel_id: str) -> None:
                rec = self._records.get(endpoint)
                if rec is not None:
                    rec["kernel_id"] = kernel_id
                    self._save()

            kernel = KernelSession(
                credentials=lambda: self.credentials(endpoint),
                kernel_id=self._records[endpoint].get("kernel_id"),
                on_kernel_id=remember,
                colab_request_handler=lambda msg: self._colab_request(endpoint, msg),
                on_activity=lambda: self.touch(endpoint),
            )
            self._kernels[endpoint] = kernel
        return kernel

    async def _colab_request(self, endpoint: str, msg: dict[str, Any]) -> dict[str, Any] | None:
        request = (msg.get("content") or {}).get("request") or {}
        if (msg.get("metadata") or {}).get("colab_request_type") == "colabconnect_upload":
            directory = request.get("directory", "content")
            if not isinstance(directory, str):
                return {"error": "Le dossier de destination doit être une chaîne."}
            return await self.uploads.request_upload(endpoint, self.get(endpoint)["notebook_id"], directory)
        if request.get("authType") != "dfs_ephemeral":
            logger.info("Unsupported colab_request: %s", request)
            return {"error": f"Requête Colab non supportée : {request.get('authType') or request}"}

        prompt_id = uuid4().hex
        prompt = {"id": prompt_id, "endpoint": endpoint, "notebook_id": self.get(endpoint).get("notebook_id"),
                  "created_at": time.time(), "expires_at": time.time() + DRIVE_CONSENT_TIMEOUT, "status": "checking", "url": None, "error": None}
        self._drive_prompts[prompt_id] = prompt
        wake = self._drive_waiters[prompt_id] = asyncio.Event()
        try:
            token = await self.client.drive_authorization_token(endpoint)
            result = await self.client.propagate_drive_credentials(endpoint, dry_run=True, token=token)
            if not result.get("success"):
                uri = result.get("unauthorized_redirect_uri")
                if not isinstance(uri, str) or urlparse(uri).scheme != "https":
                    raise RuntimeError("Google n'a pas fourni de lien d'autorisation Drive valide.")
                prompt.update(status="waiting", url=uri)
                bus.publish("drive_auth_required", **prompt)
                await asyncio.wait_for(wake.wait(), timeout=max(0, prompt["expires_at"] - time.time()))
            if prompt["status"] == "cancelled":
                return {"error": "Autorisation Google Drive annulée."}
            prompt.update(status="checking", error=None)
            bus.publish("drive_auth_required", **prompt)
            applied = await self.client.propagate_drive_credentials(endpoint, dry_run=False, token=token)
            if prompt["status"] == "cancelled":
                return {"error": "Autorisation Google Drive annulée."}
            if applied.get("success") is False or applied.get("error"):
                raise RuntimeError("Google a refusé la propagation des autorisations Drive. Relancez la cellule et autorisez le même compte que ColabConnect.")
            prompt.update(status="done", error=None)
            bus.publish("drive_auth_done", **prompt)
            return {"data": {"success": True}}
        except TimeoutError:
            prompt.update(status="error", error="Autorisation Drive expirée. Relancez la cellule pour réessayer.")
            bus.publish("drive_auth_failed", **prompt)
            return {"error": prompt["error"]}
        except ColabApiError as exc:
            status = f" (HTTP {exc.status})" if exc.status else ""
            message = (f"Autorisation Drive non transmise{status}. "
                       "Relancez la cellule, terminez l’autorisation Google avec le même compte que ColabConnect, "
                       "puis cliquez sur « J’ai autorisé · Vérifier ».")
            prompt.update(status="error", error=message)
            bus.publish("drive_auth_failed", **prompt)
            return {"error": message}
        except Exception as exc:
            prompt.update(status="error", error=str(exc))
            bus.publish("drive_auth_failed", **prompt)
            return {"error": str(exc)}
        finally:
            self._drive_waiters.pop(prompt_id, None)
            if prompt["status"] == "cancelled":
                bus.publish("drive_auth_failed", **prompt)

    def drive_prompts(self):
        return list(self._drive_prompts.values())[-30:]

    def drive_action(self, prompt_id, action):
        prompt = self._drive_prompts.get(prompt_id)
        if prompt is None or prompt_id not in self._drive_waiters:
            raise ValueError("Cette demande Drive est terminée ; relancez la cellule.")
        if action == "cancel":
            prompt.update(status="cancelled", error="Autorisation annulée.")
        self._drive_waiters[prompt_id].set()

    # -- runtime-side HTTP (files, resources) ---------------------------------

    async def _runtime_request(
        self, endpoint: str, method: str, path: str, *, http: httpx.AsyncClient | None = None,
        track_activity: bool = True, **kwargs: Any,
    ) -> httpx.Response:
        url, token = await self.credentials(endpoint)
        if track_activity:
            self.touch(endpoint)
        params = {"colab-runtime-proxy-token": token, "authuser": "0", **kwargs.pop("params", {})}
        async with contextlib.AsyncExitStack() as stack:
            if http is None:
                http = self._http
            return await http.request(
                method,
                url.rstrip("/") + path,
                params=params,
                headers={"X-Colab-Runtime-Proxy-Token": token, "X-Colab-Client-Agent": "colab-cli"},
                **kwargs,
            )

    @staticmethod
    def _contents_path(path: str) -> str:
        return "/api/contents/" + quote(path.strip("/"), safe="/")

    async def list_files(self, endpoint: str, path: str = "content") -> list[dict[str, Any]]:
        resp = await self._runtime_request(endpoint, "GET", self._contents_path(path), timeout=15, track_activity=False)
        if resp.status_code == 404:
            raise FileNotFoundError(path)
        resp.raise_for_status()
        data = resp.json()
        if data.get("type") != "directory":
            return [_file_entry(data)]
        entries = [_file_entry(e) for e in data.get("content") or []]
        return sorted(entries, key=lambda e: (e["type"] != "directory", e["name"].lower()))

    async def upload_file(
        self, endpoint: str, remote_path: str, content: bytes | AsyncIterator[bytes], size: int | None = None,
        *, origin: str = "manual", request_id: str | None = None,
        transfer_id: str | None = None,
    ) -> dict[str, Any]:
        if isinstance(content, bytes):
            data = content

            async def blocks() -> AsyncIterator[bytes]:
                for start in range(0, len(data), CHUNK_SIZE):
                    yield data[start:start + CHUNK_SIZE]

            content, size = blocks(), len(data)
        if size is None:
            raise ValueError("Taille du fichier manquante.")
        entry = await self.uploads.send(endpoint, remote_path, content, size, origin, request_id, transfer_id)
        return _file_entry(entry)

    async def download_file(self, endpoint: str, remote_path: str) -> bytes:
        resp = await self._runtime_request(
            endpoint, "GET", self._contents_path(remote_path), params={"content": "1"}
        )
        if resp.status_code == 404:
            raise FileNotFoundError(remote_path)
        resp.raise_for_status()
        data = resp.json()
        if data.get("type") == "directory":
            raise IsADirectoryError(remote_path)
        content = data.get("content") or ""
        if data.get("format") == "base64":
            return base64.b64decode(content)
        if data.get("format") == "json":
            return json.dumps(content, indent=1).encode()
        return str(content).encode("utf-8")

    async def delete_file(self, endpoint: str, remote_path: str) -> None:
        resp = await self._runtime_request(endpoint, "DELETE", self._contents_path(remote_path))
        if resp.status_code == 404:
            raise FileNotFoundError(remote_path)
        resp.raise_for_status()
        bus.publish("files_changed", endpoint=endpoint, path=remote_path.rpartition("/")[0])

    async def resources(self, endpoint: str, *, force=False) -> dict[str, Any]:
        async with self._resource_locks.setdefault(endpoint, asyncio.Lock()):
            previous = self._resource_cache.get(endpoint, {})
            if not force and time.time() - previous.get("last_attempt", 0) < 2:
                return previous
            data = await self._fetch_resources(endpoint)
            if data.get("error"):
                data = {**previous, "error": data["error"], "stale": True}
            else:
                data.update(updated_at=time.time(), stale=False)
            data["last_attempt"] = time.time()
            self._resource_cache[endpoint] = data
            if self.on_resource_sample:
                self.on_resource_sample(endpoint, self._records.get(endpoint, {}).get("notebook_id"), data)
            return data

    async def _fetch_resources(self, endpoint: str) -> dict[str, Any]:
        try:
            resp = await self._runtime_request(
                endpoint, "GET", "/api/colab/resources", track_activity=False, timeout=8,
            )
        except httpx.RequestError as e:
            return {"error": f"Connexion à Colab indisponible ({type(e).__name__})."}
        if not resp.is_success:
            return {"error": f"HTTP {resp.status_code}"}
        try:
            data = json.loads(resp.text.removeprefix(XSSI_PREFIX))
        except ValueError:
            return {"error": "Colab a renvoyé une réponse de ressources illisible."}
        if not isinstance(data, dict):
            return {"error": "Format des ressources Colab inattendu."}

        try:
            data["cpu"] = await self._cpu_usage(endpoint)
        except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
            data["cpu"] = {"error": "Mesure CPU indisponible sur ce runtime."}
        return data

    async def _cpu_usage(self, endpoint: str) -> dict[str, Any]:
        response = await self._runtime_request(
            endpoint, "GET", self._contents_path("proc/stat"), params={"format": "text"},
            track_activity=False, timeout=8,
        )
        response.raise_for_status()
        lines = response.json()["content"].splitlines()
        label, *times = lines[0].split() if lines else ("",)
        if label != "cpu" or len(times) < 8:
            raise ValueError("Compteurs CPU indisponibles")
        counters = [int(value) for value in times[:8]]
        total, idle = sum(counters), counters[3] + counters[4]
        previous = self._cpu_samples.get(endpoint)
        self._cpu_samples[endpoint] = total, idle
        utilization = None
        if previous and total > previous[0]:
            utilization = max(0.0, min(1.0, 1 - (idle - previous[1]) / (total - previous[0])))
        return {"utilization": utilization, "cores": sum(line.startswith("cpu") for line in lines[1:])}

    # -- terminal ----------------------------------------------------------------

    @contextlib.asynccontextmanager
    async def terminal(self, endpoint: str) -> AsyncIterator[Any]:
        """Open a Jupyter terminal and release it when the browser disconnects."""
        try:
            created = await self._runtime_request(
                endpoint, "POST", "/api/terminals", json={"cwd": "/content"}, timeout=15,
            )
        except httpx.RequestError as e:
            raise TerminalError(f"Impossible de joindre Colab ({type(e).__name__}).") from e
        if not created.is_success:
            raise TerminalError(f"Colab a refusé la création du terminal (HTTP {created.status_code}).")
        try:
            name = quote(created.json()["name"], safe="")
        except (ValueError, KeyError, TypeError) as e:
            raise TerminalError("Colab a renvoyé une réponse de terminal invalide.") from e

        try:
            url, token = await self.credentials(endpoint)
            parsed = urlparse(url)
            scheme = "wss" if parsed.scheme == "https" else "ws"
            query = urlencode({"colab-runtime-proxy-token": token, "authuser": "0"})
            path = f"{parsed.path.rstrip('/')}/terminals/websocket/{name}"
            async with websockets.connect(
                f"{scheme}://{parsed.netloc}{path}?{query}",
                additional_headers={"X-Colab-Runtime-Proxy-Token": token, "X-Colab-Client-Agent": "colab-cli"},
                origin=f"{parsed.scheme}://{parsed.netloc}",
                max_size=None,
            ) as ws:
                self._terminals[endpoint] = self._terminals.get(endpoint, 0) + 1
                bus.publish("runtimes", runtimes=self.list())
                try:
                    yield ws
                finally:
                    self._terminals[endpoint] -= 1
                    self.touch(endpoint)
                    bus.publish("runtimes", runtimes=self.list())
        except websockets.InvalidStatus as e:
            raise TerminalError(f"Colab a refusé le WebSocket du terminal (HTTP {e.response.status_code}).") from e
        finally:
            try:
                closed = await self._runtime_request(endpoint, "DELETE", f"/api/terminals/{name}", timeout=10)
                if not closed.is_success and closed.status_code != 404:
                    logger.warning("Colab terminal cleanup failed (HTTP %s)", closed.status_code)
            except RuntimeNotFound:
                pass
            except Exception as e:
                logger.warning("Colab terminal cleanup failed (%s)", type(e).__name__)

    async def close(self) -> None:
        for prompt_id in list(self._drive_waiters):
            self.drive_action(prompt_id, "cancel")
        for endpoint in self._records:
            self.uploads.cancel_requests(endpoint)
        for kernel in self._kernels.values():
            await kernel.close()
        self._kernels.clear()
        await self._http.aclose()


def _file_entry(e: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": e.get("name"),
        "path": e.get("path"),
        "type": e.get("type"),
        "size": e.get("size"),
        "last_modified": e.get("last_modified"),
    }
