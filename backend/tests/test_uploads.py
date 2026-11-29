import asyncio
from urllib.parse import quote

import httpx
import pytest
from fastmcp import Client

from colabconnect import uploads
from colabconnect.api import create_app
from colabconnect.mcp_server import create_mcp
from colabconnect.service import outputs_to_text
from conftest import FakeCreds


async def test_manual_mcp_and_notebook_uploads(fake_colab, monkeypatch, tmp_path):
    monkeypatch.setattr(uploads, "CHUNK_SIZE", 4)
    app = create_app()
    service = app.api.state.service
    service.client.domain = fake_colab[0]
    service.auth._creds = FakeCreds()
    notebook_id = service.notebooks.create("Transfers")
    runtime = await service.connect(notebook_id)
    endpoint = runtime["endpoint"]
    path = f"/api/runtimes/{quote(endpoint, safe='')}/files"
    kernel_task = None
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as http:
            params = {"name": "test.bin", "size": 11}
            data = bytes(range(11))
            response = await http.post(path, files={"file": ("test.bin", b"old data")})
            assert response.status_code == 200, response.text
            response = await http.put(path, params=params, content=data)
            assert response.status_code == 200, response.text
            assert response.json()["size"] == 11
            assert await service.runtimes.download_file(endpoint, "content/test.bin") == data

            # Partial input must leave an overwritten file unchanged and clean up staging.
            response = await http.put(path, params=params, content=data[:9])
            assert response.status_code == 502
            assert "incomplet" in response.json()["detail"]
            assert await service.runtimes.download_file(endpoint, "content/test.bin") == data

            source = tmp_path / "mcp.bin"
            source.write_bytes(data)
            async with Client(create_mcp(service)) as client:
                result = await client.call_tool("upload_file", {
                    "notebook_id": notebook_id, "local_path": str(source), "remote_path": "content/mcp.bin",
                })
                assert result.structured_content["size"] == 11
            assert await service.runtimes.download_file(endpoint, "content/mcp.bin") == data

            code = '''
from time import monotonic, sleep
import zmq
kernel = get_ipython().kernel
kernel.session.send(kernel.iopub_socket, 'colab_request',
    content={'request': {'directory': 'content'}},
    metadata={'colab_request_type': 'colabconnect_upload', 'colab_msg_id': 42})
deadline = monotonic() + 10
while monotonic() < deadline:
    _, reply = kernel.session.recv(kernel.stdin_socket, zmq.NOBLOCK)
    if reply:
        print(reply['content']['value']['data'])
        break
    sleep(.025)
else:
    raise TimeoutError('No upload reply')
'''
            kernel_task = asyncio.create_task(service.run_code(notebook_id, code, timeout=12))
            async with asyncio.timeout(8):
                while not (requests := (await http.get("/api/uploads")).json()["requests"]):
                    await asyncio.sleep(.05)
            request_id = requests[0]["id"]
            assert requests[0]["notebook_id"] == notebook_id
            response = await http.put(path, params={"name": "notebook.bin", "size": 11, "request_id": request_id}, content=data)
            assert response.status_code == 200, response.text
            response = await http.post(f"/api/uploads/requests/{request_id}", json={"cancelled": False})
            assert response.status_code == 200
            result = await kernel_task
            assert result.status == "ok", outputs_to_text(result.outputs)
            assert "/content/notebook.bin" in outputs_to_text(result.outputs)

            activity = (await http.get("/api/uploads")).json()
            assert not activity["requests"]
            assert {item["source"] for item in activity["transfers"]} == {"manual", "mcp", "notebook"}
            assert any(item["status"] == "error" and item["sent"] == 8 for item in activity["transfers"])
            assert {item["name"] for item in await service.runtimes.list_files(endpoint)} == {
                "test.bin", "mcp.bin", "notebook.bin",
            }
    finally:
        if kernel_task and not kernel_task.done():
            service.runtimes.uploads.cancel_requests(endpoint)
            kernel_task.cancel()
            await asyncio.gather(kernel_task, return_exceptions=True)
        await service.stop_runtime(endpoint)
        await service.aclose()


async def test_three_gib_transfer_is_sent_in_bounded_chunks(monkeypatch):
    chunk_count = 768
    part = bytes(uploads.CHUNK_SIZE)
    size = chunk_count * len(part)
    chunks = []

    async def source():
        for _ in range(chunk_count):
            yield part

    async def remote(*args, **kwargs):
        pytest.fail("The test stubs writes and finalization directly")

    async def put(_http, _endpoint, _path, data, chunk):
        assert len(data) == uploads.CHUNK_SIZE
        chunks.append(chunk)
        return {"size": size}

    async def commit(_http, _endpoint, stage, path, _backup):
        assert stage.endswith(".part") and path == "content/large.bin"
        return {"size": size}

    manager = uploads.FileUploads(remote)
    monkeypatch.setattr(manager, "_put", put)
    monkeypatch.setattr(manager, "_commit", commit)
    assert (await manager.send("cpu-test", "content/large.bin", source(), size, "manual"))["size"] == size
    assert chunks == [*range(1, chunk_count), -1]
    assert manager.list()[0]["sent"] == size
