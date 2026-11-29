"""MCP transport sessions and per-notebook tool activity."""
import time
from contextvars import ContextVar
from .events import bus

http_metadata = ContextVar("mcp_http_metadata", default=None)


class McpConnections:
    def __init__(self):
        self.sessions = {}

    def touch(self, session_id, name=None, version=None):
        now = time.time()
        fresh = {"id": session_id, "name": "Client MCP", "version": None,
                 "connected_at": now, "last_seen": now, "notebooks": [], "active_calls": {}}
        # Transport initialization and internal calls do not identify a client.
        session = fresh if session_id in ("pending-initialize", "internal") else self.sessions.setdefault(session_id, fresh)
        session["last_seen"] = now
        if name:
            session.update(name=name, version=version)
        return session

    def close(self, session_id):
        self.sessions.pop(session_id, None)
        bus.publish("mcp_connections")

    def start(self, session_id, call_id, tool, notebook_id):
        session = self.touch(session_id)
        if notebook_id and notebook_id not in session["notebooks"]:
            session["notebooks"].append(notebook_id)
        session["active_calls"][call_id] = {"tool": tool, "notebook_id": notebook_id, "started_at": time.time()}
        bus.publish("mcp_connections", notebook_id=notebook_id)

    def finish(self, session_id, call_id):
        session = self.touch(session_id)
        session["active_calls"].pop(call_id, None)
        bus.publish("mcp_connections")

    def list(self, notebook_id=None):
        return [{**s, "active_calls": list(s["active_calls"].values()),
                 "state": "busy" if s["active_calls"] else "idle" if time.time() - s["last_seen"] < 120 else "quiet"}
                for s in self.sessions.values() if not notebook_id or notebook_id in s["notebooks"]]
