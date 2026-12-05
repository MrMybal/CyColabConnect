"""One stateful backend connection for the lifetime of a stdio proxy process."""
from contextlib import asynccontextmanager

from fastmcp import Client
from fastmcp.server import create_proxy


@asynccontextmanager
async def stdio_proxy(url: str):
    # Keep the client entered between requests: otherwise each proxy tool call
    # reconnects and retained private result handles lose their owning session.
    async with Client(url, mode="legacy") as backend:
        yield create_proxy(backend, name="colabconnect")
