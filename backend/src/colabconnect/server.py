"""Bound the network-draining phase after work and editor saves are complete."""

from __future__ import annotations

import os
import signal
from collections.abc import Callable

import uvicorn

GRACEFUL_SHUTDOWN_SECONDS = 5


class ApplicationServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, request_close: Callable[[], bool] | None = None):
        if config.timeout_graceful_shutdown is None:
            # Idle keep-alive/SSE transports must not leave Server.wait_closed()
            # waiting forever after the listening socket has already closed.
            config.timeout_graceful_shutdown = GRACEFUL_SHUTDOWN_SECONDS
        super().__init__(config)
        self.request_close = request_close

    def handle_exit(self, sig, frame):
        # CyInstaller uses SIGTERM on Linux and WM_CLOSE on Windows.
        if os.name != "nt" and sig == signal.SIGTERM and self.request_close and self.request_close():
            return
        super().handle_exit(sig, frame)
