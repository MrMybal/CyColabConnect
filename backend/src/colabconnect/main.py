"""Command line entry point.

    colabconnect serve        # web UI + MCP (http://127.0.0.1:8420, MCP at /mcp)
    colabconnect mcp-stdio    # stdio MCP proxy to a running `serve`, for stdio-only clients
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import socket
import sys
import threading
import webbrowser

from . import config


class _RuntimeLogFormatter(logging.Formatter):
    _token = re.compile(r"(colab-runtime-proxy-token=)[^&#\s'\"]+", re.IGNORECASE)

    def format(self, record: logging.LogRecord) -> str:
        return self._token.sub(r"\1[masqué]", super().format(record))


def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .api import create_app
    from .server import ApplicationServer
    from .updater import updater

    config.PORT = args.port
    if asyncio.run(updater.startup()):
        return

    with socket.socket() as probe:
        if probe.connect_ex((config.HOST, config.PORT)) == 0:
            raise SystemExit(
                f"Le port {config.PORT} est déjà utilisé par une autre application. "
                "Choisissez-en un autre avec --port (ou COLABCONNECT_PORT)."
            )
    url = f"http://{config.HOST}:{config.PORT}"
    print(f"ColabConnect  ->  {url}")
    print(f"MCP endpoint  ->  {url}/mcp")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    app = create_app()
    # Keep one portable loop for the in-process native callbacks.
    server = ApplicationServer(uvicorn.Config(app, host=config.HOST, port=config.PORT,
                                             log_level=args.log_level, loop="asyncio"))

    from .windows_lifecycle import CloseWindow

    close_task: asyncio.Task | None = None

    def request_close() -> bool:
        loop = getattr(app.api.state, "loop", None)
        if loop is None:
            tray.notify("L’application démarre. Réessayez dans quelques instants.")
            return False
        def schedule_close():
            nonlocal close_task
            if close_task is None or close_task.done():
                close_task = asyncio.create_task(close_if_idle())
        loop.call_soon_threadsafe(schedule_close)
        return True

    async def close_if_idle() -> None:
        service = app.api.state.service
        def is_busy():
            return (app.api.state.cyeip_bridge.active_jobs or service._running
                    or any(r["busy"] or r["terminals"] for r in service.runtimes.list()))

        if is_busy():
            from .events import bus
            message = "Terminez les exécutions, transferts et terminaux avant de quitter CyColabConnect."
            bus.publish("error", message=message)
            tray.notify(message)
            return
        if await app.api.state.editor_shutdown.prepare():
            if is_busy():
                from .events import bus
                message = "Une opération a démarré pendant l’enregistrement. Terminez-la puis réessayez de quitter."
                bus.publish("close_cancelled", message=message)
                tray.notify(message)
            else:
                app.api.state.shutting_down = True
                tray.set_closing()
                if stop_monitors := getattr(app.api.state, "stop_monitors", None):
                    await stop_monitors()
                server.should_exit = True
        else:
            tray.notify("Un onglet n’a pas confirmé l’enregistrement. Rouvrez l’interface, enregistrez votre travail puis réessayez de quitter.")

    tray = CloseWindow(request_close, on_open=lambda: webbrowser.open(url))
    server.request_close = request_close
    with tray:
        server.run()


def _mcp_stdio(args: argparse.Namespace) -> None:
    from .mcp_stdio import stdio_proxy

    async def run():
        async with stdio_proxy(args.url) as proxy:
            await proxy.run_stdio_async(show_banner=False)

    asyncio.run(run())


def main() -> None:
    parser = argparse.ArgumentParser(prog="colabconnect")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="Lance l'interface web et le serveur MCP")
    serve.add_argument("--port", type=int, default=config.PORT)
    serve.add_argument("--no-browser", action="store_true")
    serve.add_argument("--log-level", default="info")
    serve.add_argument("--cy-updated-from", help=argparse.SUPPRESS)
    serve.set_defaults(func=_serve)

    stdio = sub.add_parser("mcp-stdio", help="Proxy MCP stdio vers un serveur ColabConnect lancé")
    stdio.add_argument("--url", default=f"http://{config.HOST}:{config.PORT}/mcp")
    stdio.set_defaults(func=_mcp_stdio)

    argv = sys.argv[1:]
    if not argv or argv[0].startswith("--"):
        argv.insert(0, "serve")
    args = parser.parse_args(argv)
    if sys.stderr is None or sys.stdout is None:
        config.ensure_dirs()
        log = (config.APP_DIR / "application.log").open("a", encoding="utf-8", buffering=1)
        sys.stderr = sys.stderr or log
        sys.stdout = sys.stdout or log
    handler = logging.StreamHandler()
    handler.setFormatter(_RuntimeLogFormatter("%(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    args.func(args)
