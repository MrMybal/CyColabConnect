"""Process adapter to the installed CyInstaller engine (no application updater)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from . import __version__, config
from .events import bus
from .paths import installation_root

APP_ID = "mrmybal.cycolabconnect"
REPO = "MrMybal/CyColabConnect"
INSTALL_ROOT = installation_root()


class UpdateError(Exception):
    pass


def install_mode() -> str:
    if (INSTALL_ROOT / ".git").exists():
        return "git"
    engine = INSTALL_ROOT / "_cyinstall"
    suffix = ".exe" if os.name == "nt" else ""
    try:
        receipt = json.loads((engine / "app-install.json").read_text(encoding="utf-8"))
        if receipt.get("app_id") == APP_ID and all(
            (engine / f"{name}{suffix}").is_file() for name in ("cyinstall", "cyinstall-ui")
        ):
            return "managed"
    except (OSError, ValueError, TypeError):
        pass
    return "repair" if engine.exists() else "portable"


class Updater:
    def __init__(self) -> None:
        self._last: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._window: subprocess.Popen | None = None

    def status(self) -> dict[str, Any]:
        verification = None
        try:
            manifest = json.loads((INSTALL_ROOT / "_cyinstall/cyinstaller.json").read_text(encoding="utf-8"))
            verification = manifest.get("signing", {}).get("mode", "ed25519")
        except (OSError, ValueError, TypeError):
            pass
        return {
            **self._last, "current": __version__, "repo": REPO,
            "install_mode": install_mode(), "installing": False,
            "window_open": self._window is not None and self._window.poll() is None,
            "verification_mode": verification,
        }

    def _engine(self, ui: bool = False) -> Path:
        mode = install_mode()
        if mode == "git":
            raise UpdateError("Compilation de développement : utilisez git pull. Les recherches automatiques sont désactivées.")
        if mode != "managed":
            raise UpdateError(
                "Installation ou réparation CyInstaller nécessaire. Exécutez le setup officiel "
                "dans un dossier vide distinct ; vos données ~/.colabconnect sont conservées."
            )
        name = "cyinstall-ui" if ui else "cyinstall"
        return INSTALL_ROOT / "_cyinstall" / (name + (".exe" if os.name == "nt" else ""))

    async def _run(self, *args: str) -> tuple[int, dict[str, Any]]:
        engine = self._engine()
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            proc = await asyncio.create_subprocess_exec(
                str(engine), "--json", *args, cwd=str(engine.parent),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, **options,
            )
        except OSError as exc:
            raise UpdateError(f"Impossible de lancer CyInstaller : {exc}") from exc
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=90)
        except (TimeoutError, asyncio.CancelledError):
            proc.kill()
            await proc.wait()
            raise
        result = None
        for line in stdout.decode("utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
                if isinstance(event, dict) and event.get("type") == "result":
                    result = event
            except ValueError:
                continue
        if result is None:
            details = stderr.decode("utf-8", errors="replace").strip()
            raise UpdateError(f"CyInstaller n'a pas retourné de résultat (code {proc.returncode}). {details}")
        return int(proc.returncode), result

    @staticmethod
    def _validate(code: int, result: dict[str, Any], allowed: tuple[int, ...]) -> None:
        if code not in allowed or result.get("code", code) != code:
            raise UpdateError(f"CyInstaller ({code}) : {result.get('message') or result.get('error') or result}")

    async def check(self, force: bool = False) -> dict[str, Any]:
        if not force and install_mode() == "git":
            return self.status()
        async with self._lock:
            try:
                code, result = await self._run("check", *([] if force else ["--auto"]))
                self._validate(code, result, (0, 100, 102))
                if "latest_version" in result:
                    notes = []
                    for entry in result.get("changelog", []):
                        text = entry.get("notes", "")
                        if isinstance(text, dict):
                            text = text.get("fr") or text.get("en") or ""
                        notes.append(str(text))
                    self._last = {
                        "checked_at": time.time(), "error": None,
                        "latest": result["latest_version"], "update_available": code in (100, 102),
                        "notes": "\n\n".join(notes), "html_url": result.get("release_url"),
                        "downloaded": code == 102, "mandatory": result.get("mandatory", False),
                        "engine_result": result,
                    }
                else:
                    self._last["error"] = None
            except (UpdateError, TimeoutError, OSError) as exc:
                self._last = {"checked_at": time.time(), "error": str(exc) or "CyInstaller : délai dépassé."}
            if self._last.get("update_available"):
                bus.publish("update_available", **self.status())
            return self.status()

    def _launch_window(self, command: str) -> None:
        if self._window is not None and self._window.poll() is None:
            return
        engine = self._engine(ui=True)
        args = [str(engine), command]
        if command == "update":
            args.append("ui")
        args.extend(["--wait-pid", str(os.getpid()), "--relaunch"])
        args.append(f"--relaunch-args=--no-browser --port {config.PORT}")
        options = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                   if os.name == "nt" else {"start_new_session": True})
        try:
            self._window = subprocess.Popen(args, cwd=str(engine.parent), **options)
        except OSError as exc:
            raise UpdateError(f"Impossible d'ouvrir CyInstaller : {exc}") from exc

    async def install(self) -> dict[str, Any]:
        async with self._lock:
            self._launch_window("update")
        return {"opened": True}

    async def startup(self) -> bool:
        if install_mode() != "managed":
            return False
        async with self._lock:
            code, result = await self._run("startup")
            self._validate(code, result, (0, 103))
            if code == 103:
                self._launch_window("startup")
                return True
        return False

    async def confirm(self) -> None:
        if install_mode() == "managed":
            async with self._lock:
                code, result = await self._run("confirm")
                self._validate(code, result, (0,))


updater = Updater()
