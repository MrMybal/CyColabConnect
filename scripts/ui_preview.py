"""Isolated UI QA server with simulated Colab data; never uses a Google account."""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import math
import os
from pathlib import Path
import socket
import time

root = Path(__file__).resolve().parents[1]
home = root / "build" / "ui-preview"
home.mkdir(parents=True, exist_ok=True)
os.environ["COLABCONNECT_HOME"] = str(home)
os.environ["COLABCONNECT_NOTEBOOKS"] = str(home / "notebooks")

from colabconnect import api, config
from colabconnect.events import bus

with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
config.PORT = port
app = api.create_app()
service = app.api.state.service

class Credentials:
    valid = True
    token = "preview-only"

service.auth._creds = Credentials()
service.auth._method = "oauth"
service.auth._email = "Aperçu local · aucun compte Google utilisé"
service.client.domain = "http://127.0.0.1:1"
notebooks = service.notebooks.list()
notebook = notebooks[0]["id"] if notebooks else service.notebooks.create("Analyse GPU", cells=[
    {"cell_type": "markdown", "source": "# Espace de travail Colab\nSuivi des ressources, cellules réutilisables et journal du notebook."},
    {"cell_type": "code", "source": "import torch\nprint(torch.cuda.get_device_name())"},
])
for endpoint, name, bound in (("preview-t4", "T4", notebook), ("external-a100", "A100", None)):
    service.runtimes._records[endpoint] = {"endpoint": endpoint, "accelerator": name, "variant": "GPU", "high_mem": True,
        "notebook_id": bound, "managed": bound is not None, "proxy_url": "http://127.0.0.1:1", "proxy_token": "preview",
        "token_expires_at": float("inf"), "created_at": time.time() - 5400}
service.notebooks.update_settings(notebook, runtime_endpoint="preview-t4")
service.runtimes._records = {key:value for key,value in service.runtimes._records.items() if key in ("preview-t4", "external-a100")}

async def refresh():
    result = service.runtimes.list()
    bus.publish("runtimes", runtimes=result)
    return result

service.runtimes.refresh = refresh
async def balance():
    return {"balance": 87.4, "rate_per_hour": 1.76, "assignments": 2}
service.client.ccu_info = balance
counter = {}
async def resources(endpoint):
    counter[endpoint] = counter.get(endpoint, 0) + 1
    if counter[endpoint] % 5 == 0:
        return {"error": "Simulation : Colab n’a pas répondu. Nouvelle tentative automatique."}
    phase = time.time() / 15
    return {"cpu": {"utilization": .35 + .15 * math.sin(phase), "cores": 12},
        "memory": {"totalBytes": 32*1024**3, "freeBytes": 18*1024**3},
        "gpus": [{"name": "NVIDIA " + service.runtimes.get(endpoint)["accelerator"], "gpuUtilization": .65 + .2*math.sin(phase/2),
                  "memoryUsedBytes": 11*1024**3, "memoryTotalBytes": 16*1024**3}],
        "disks": [{"filesystem": {"label": "/", "totalBytes": 100*1024**3, "usedBytes": 38*1024**3}}]}
service.runtimes._fetch_resources = resources
store = app.api.state.telemetry
with store.lock:
    if not store.db.execute("SELECT count(*) FROM samples").fetchone()[0]:
        for endpoint in service.runtimes._records:
            rows = []
            for i in range(1440):
                t = time.time() - (1440-i)*120
                rows.append((t,endpoint,notebook if endpoint=="preview-t4" else None,.35+.2*math.sin(i/22),
                    (12+4*math.sin(i/80))*1024**3,32*1024**3,.6+.3*math.sin(i/33),
                    (9+3*math.sin(i/57))*1024**3,16*1024**3,38*1024**3,100*1024**3,None))
            store.db.executemany("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",rows)
        store.db.commit()
store.write("INFO","application","Aperçu local : données simulées, aucun accès Google")
store.write("ERROR","execution","ModuleNotFoundError: No module named 'example_model'",notebook,"preview-t4",{"traceback":"Traceback (most recent call last):\n  File <cell>, line 2\nModuleNotFoundError: No module named 'example_model'"})
store.write("INFO","execution","Préparation du runtime terminée",notebook,"preview-t4")
connections = app.api.state.mcp_connections
connections.touch("preview-session","Agent local de démonstration","1.0")
connections.start("preview-session","preview-call","run_code",notebook)
connections.finish("preview-session","preview-call")

files = {"content/readme.txt": b"Local UI test data", "content/dataset.csv": b"a,b\n1,2\n"}
async def request(endpoint, method, path, **kwargs):
    import httpx
    remote = path.removeprefix("/api/contents/").strip("/")
    await asyncio.sleep(.1 if method == "GET" else .35)
    def model(key):
        return {"name":key.rsplit('/',1)[-1],"path":key,"type":"file","size":len(files[key]),"last_modified":None}
    if method == "GET":
        if remote in files:
            return httpx.Response(200,json={**model(remote),"format":"base64","content":base64.b64encode(files[remote]).decode()})
        if remote in ("", "content"):
            return httpx.Response(200,json={"type":"directory","content":[model(key) for key in files if key.rpartition('/')[0]==remote]})
        return httpx.Response(404,json={"message":"not found"})
    if method == "PUT":
        body=kwargs["json"];data=base64.b64decode(body["content"])
        files[remote]=(files.get(remote,b"") if body.get("chunk") not in (None,1) else b"")+data
        return httpx.Response(200,json=model(remote))
    if method == "PATCH":
        target=kwargs["json"]["path"];files[target]=files.pop(remote)
        return httpx.Response(200,json=model(target))
    if method == "DELETE":
        files.pop(remote,None)
        return httpx.Response(204)
    return httpx.Response(404)
service.runtimes._runtime_request = request

@asynccontextmanager
async def terminal(endpoint):
    class TTY:
        def __init__(self):
            self.queue=asyncio.Queue()
            self.queue.put_nowait(json.dumps(["stdout","Aperçu du terminal · latence simulée 250 ms\r\n$ "]))
        async def send(self,message):
            kind,*values=json.loads(message)
            if kind=="stdin":
                await asyncio.sleep(.25)
                await self.queue.put(json.dumps(["stdout",values[0].replace('\r','\r\n')+"$ "]))
        def __aiter__(self):return self
        async def __anext__(self):return await self.queue.get()
    yield TTY()
service.runtimes.terminal=terminal

(home / "server.json").write_text(json.dumps({"url":f"http://127.0.0.1:{port}","notebook_id":notebook}))
if __name__ == "__main__":
    import uvicorn
    print(f"UI_PREVIEW=http://127.0.0.1:{port}",flush=True)
    uvicorn.run(app,host="127.0.0.1",port=port,log_level="warning")
