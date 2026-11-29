"""Wait for every open editor to save before accepting a normal update close."""

import asyncio
import secrets

from .events import bus


class EditorShutdown:
    def __init__(self) -> None:
        self.clients: set[str] = set()
        self.pending: dict[str, asyncio.Future] = {}
        self.request_id = ""

    def acknowledge(self, client: str, request_id: str, saved: bool) -> None:
        if request_id == self.request_id and (future := self.pending.get(client)) and not future.done():
            future.set_result(saved)

    async def prepare(self) -> bool:
        if self.pending:
            return False
        self.request_id = secrets.token_hex(16)
        self.pending = {client: asyncio.get_running_loop().create_future() for client in self.clients}
        bus.publish("app_closing", request_id=self.request_id)
        try:
            saved = await asyncio.wait_for(asyncio.gather(*self.pending.values()), timeout=5)
            if all(saved):
                return True
        except TimeoutError:
            pass
        finally:
            self.pending.clear()
        bus.publish("close_cancelled", message="Fermeture annulée : un onglet n'a pas confirmé l'enregistrement. Enregistrez votre travail puis réessayez.")
        return False
