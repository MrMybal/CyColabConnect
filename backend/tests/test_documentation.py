"""The help export is reachable independently of authentication and the SPA."""

import httpx
import pytest

from colabconnect import api


@pytest.mark.asyncio
async def test_help_serves_reader_resources_and_rejects_traversal(tmp_path, monkeypatch):
    docs = tmp_path / "Documentation"
    data = docs / "DocData"
    data.mkdir(parents=True)
    (docs / "Documentation.html").write_text("<title>Offline help</title>")
    (data / "data.js").write_text("globalThis.CYDOC_DATA={};")
    (tmp_path / "private.txt").write_text("private application file")
    monkeypatch.setattr(api, "installation_root", lambda: tmp_path)
    app = api.create_app()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://127.0.0.1:8420") as client:
            entry = await client.get("/Documentation/Documentation.html")
            assert entry.status_code == 200
            assert "Offline help" in entry.text
            script = await client.get("/Documentation/DocData/data.js")
            assert script.status_code == 200
            assert script.text == "globalThis.CYDOC_DATA={};"
            assert (await client.get("/Documentation/missing.js")).status_code == 404
            assert (await client.get("/Documentation/%2e%2e/private.txt")).status_code == 404
            assert (await client.get("/Documentation/Documentation.html", headers={"Origin": "https://external.invalid"})).status_code == 403
    finally:
        app.api.state.telemetry.close()
