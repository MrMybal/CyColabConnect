"""Persistent application journal and 30-day runtime telemetry."""
from __future__ import annotations

import json
import logging
import queue
import re
import sqlite3
import threading
import time
import traceback
from pathlib import Path
from typing import Any

SECRET = re.compile(r"(colab-runtime-proxy-token=|Bearer\s+)[^&#\s'\"]+", re.I)
PRIVATE_FIELDS = {"token", "access_token", "refresh_token", "proxy_token", "authorization", "password", "client_secret", "api_key", "secret", "env"}


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): "[masqué]" if str(k).lower() in PRIVATE_FIELDS else redact(v)
                for k, v in value.items() if k not in ("image/png", "image/jpeg", "image/svg+xml", "text/html")}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        value = SECRET.sub(r"\1[masqué]", value)
        return re.sub(r"(?i)((?:api_key|password|access_token|refresh_token|secret)\s*=\s*)[^;\s]+", r"\1[masqué]", value)[:200_000]
    return value


class TelemetryStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY,ts REAL,level TEXT,category TEXT,
                notebook_id TEXT,endpoint TEXT,message TEXT,detail TEXT);
            CREATE INDEX IF NOT EXISTS journal_notebook ON journal(notebook_id,id);
            CREATE TABLE IF NOT EXISTS samples(ts REAL,endpoint TEXT,notebook_id TEXT,cpu REAL,ram REAL,
                ram_total REAL,gpu REAL,vram REAL,vram_total REAL,disk REAL,disk_total REAL,error TEXT);
            CREATE INDEX IF NOT EXISTS samples_time ON samples(endpoint,ts);
        """)
        self.db.commit()
        self.pending: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._writer, daemon=True, name="application-journal")
        self.thread.start()
        self.endpoint_notebooks: dict[str, str] = {}
        self._pruned = 0.0
        self.write_error = None
        self._resource_errors = {}

    def _writer(self):
        while True:
            item = self.pending.get()
            if item is None:
                self.pending.task_done()
                return
            try:
                sql, args = item
                with self.lock:
                    self.db.execute(sql, args)
                    self.db.commit()
            except sqlite3.Error as exc:
                self.write_error = str(exc)
            finally:
                self.pending.task_done()

    def flush(self):
        self.pending.join()

    def close(self):
        self.flush()
        self.pending.put(None)
        self.thread.join(5)
        self.db.close()

    def event(self, event: dict):
        kind = event["type"]
        if kind == "runtimes":
            for runtime in event.get("runtimes", []):
                if runtime.get("notebook_id"):
                    self.endpoint_notebooks[runtime["endpoint"]] = runtime["notebook_id"]
            return
        if kind in {"cell_output", "upload_requests", "resources_sample", "log_entry", "mcp_connections"}:
            return
        body = redact(event)
        if kind.startswith("drive_"):
            body["url"] = "[lien d’autorisation Google]"
        if kind == "upload_progress":
            transfer = body.get("transfer", {})
            if transfer.get("status") not in ("done", "error", "cancelled"):
                return
            body.update(endpoint=transfer.get("endpoint"), status=transfer.get("status"))
        notebook = body.get("notebook_id") or self.endpoint_notebooks.get(body.get("endpoint", ""))
        level = "ERROR" if body.get("status") in ("error", "setup_error", "timeout") or kind == "error" or body.get("error") else "INFO"
        message = body.get("message") or body.get("error") or " · ".join(str(x) for x in
            (kind, body.get("tool") or body.get("capability"), body.get("status"), body.get("cell_id")) if x)
        self.write(level, kind, str(message), notebook, body.get("endpoint"), body, body.get("ts"))

    def write(self, level: str, category: str, message: str, notebook=None, endpoint=None, detail=None, ts=None):
        self.pending.put(("INSERT INTO journal(ts,level,category,notebook_id,endpoint,message,detail) VALUES(?,?,?,?,?,?,?)",
            (ts or time.time(), level, category, notebook, endpoint, redact(message), json.dumps(redact(detail or {}), ensure_ascii=False, default=str))))

    def logs(self, q="", notebook=None, endpoint=None, level=None, before=None, limit=200, since=None):
        self.flush()
        clauses, values = [], []
        for column, value in (("notebook_id", notebook), ("endpoint", endpoint), ("level", level)):
            if value:
                clauses.append(f"{column}=?")
                values.append(value)
        if q:
            clauses.append("(instr(lower(message),lower(?))>0 OR instr(lower(detail),lower(?))>0 OR instr(lower(category),lower(?))>0)")
            values += [q, q, q]
        if before:
            clauses.append("id < ?")
            values.append(before)
        if since:
            clauses.append("ts >= ?")
            values.append(since)
        sql = "SELECT * FROM journal" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY id DESC LIMIT ?"
        with self.lock:
            rows = [dict(row) for row in self.db.execute(sql, [*values, limit + 1])]
        return {"entries": rows[:limit], "has_more": len(rows) > limit, "retention_days": 30, "write_error": self.write_error}

    def sample(self, endpoint: str, notebook: str | None, data: dict):
        error = data.get("error")
        if error != self._resource_errors.get(endpoint):
            self.write("WARNING" if error else "INFO", "resources", error or "Mesures de ressources à nouveau disponibles", notebook, endpoint)
            self._resource_errors[endpoint] = error
        if data.get("stale"):
            data = {"error": data.get("error")}
        memory = data.get("memory") or {}
        gpus = data.get("gpus") or []
        disks = [d["filesystem"] for d in data.get("disks", []) if d.get("filesystem")]
        total = memory.get("totalBytes")
        used = total - memory.get("freeBytes", total) if total is not None else None
        values = (time.time(), endpoint, notebook, (data.get("cpu") or {}).get("utilization"), used, total,
                  max((g.get("gpuUtilization", 0) or 0 for g in gpus), default=None),
                  sum(g.get("memoryUsedBytes", 0) or 0 for g in gpus) if gpus else None,
                  sum(g.get("memoryTotalBytes", 0) or 0 for g in gpus) if gpus else None,
                  sum(d.get("usedBytes", 0) or 0 for d in disks) if disks else None,
                  sum(d.get("totalBytes", 0) or 0 for d in disks) if disks else None, data.get("error"))
        self.pending.put(("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", values))
        if time.time() - self._pruned > 3600:
            self._pruned = time.time()
            for table in ("samples", "journal"):
                self.pending.put((f"DELETE FROM {table} WHERE ts < ?", (time.time() - 30 * 86400,)))

    def history(self, endpoint: str, hours: float):
        self.flush()
        since = time.time() - hours * 3600
        step = max(15, int(hours * 3600 / 720))
        fields = ",".join(f"avg({name}) AS {name}" for name in ("cpu", "ram", "ram_total", "gpu", "vram", "vram_total", "disk", "disk_total"))
        with self.lock:
            rows = [dict(row) for row in self.db.execute(
                f"SELECT max(ts) AS ts,{fields},max(cpu) AS cpu_peak,max(vram) AS vram_peak,count(*) AS samples "
                "FROM samples WHERE endpoint=? AND ts>=? GROUP BY CAST(ts/? AS INTEGER) ORDER BY ts", (endpoint, since, step))]
        return {"points": rows, "bucket_seconds": step, "retention_days": 30}


class JournalHandler(logging.Handler):
    def __init__(self, store: TelemetryStore):
        super().__init__(logging.INFO)
        self.store = store

    def emit(self, record):
        try:
            detail = {"traceback": "".join(traceback.format_exception(*record.exc_info))} if record.exc_info else {}
            self.store.write(record.levelname, record.name, record.getMessage(), detail=detail, ts=record.created)
        except Exception:
            pass
