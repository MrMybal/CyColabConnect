"""The Google consent page and final propagation must share one challenge."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from colabconnect.colab_client import ColabClient, ColabApiError, XSSI_PREFIX
from colabconnect.events import bus
from colabconnect.runtimes import RuntimeManager


@pytest.mark.parametrize("failure", [False, True])
async def test_drive_consent_keeps_the_google_challenge_until_confirmation(failure):
    calls = []

    def handle(request):
        calls.append((request.method, request.url.params["dryrun"]))
        if request.method == "GET":
            assert len(calls) == 1, "Regenerating a challenge loses the approved consent"
            data = {"token": "original-challenge"}
        else:
            assert request.headers["x-goog-colab-token"] == "original-challenge"
            assert b'empty.ipynb' in request.content
            if request.url.params["dryrun"] == "true":
                data = {"success": False, "unauthorized_redirect_uri": "https://accounts.google.com/consent?state=original"}
            elif failure:
                return httpx.Response(403, text="<html>private server details</html>")
            else:
                data = {"success": True}
        return httpx.Response(200, text=XSSI_PREFIX + json.dumps(data))

    client = ColabClient(SimpleNamespace(access_token=AsyncMock(return_value="test-access-token")))
    await client.http.aclose()
    client.http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    manager = RuntimeManager(client)
    manager._records["cpu"] = {"endpoint": "cpu", "notebook_id": "drive-book", "accelerator": "NONE",
                               "variant": "DEFAULT", "high_mem": False}
    task = None
    try:
        with bus.subscribe() as events:
            task = asyncio.create_task(manager._colab_request("cpu", {"content": {"request": {"authType": "dfs_ephemeral"}}}))
            prompt = await asyncio.wait_for(events.get(), 2)
            assert prompt["status"] == "waiting"
            assert "token" not in prompt
            assert calls == [("GET", "true"), ("POST", "true")]
            assert not task.done()
            manager.drive_action(prompt["id"], "retry")
            result = await asyncio.wait_for(task, 2)
            assert calls == [("GET", "true"), ("POST", "true"), ("POST", "false")]
            if failure:
                assert "HTTP 403" in result["error"]
                assert "private server" not in result["error"]
                assert manager.drive_prompts()[-1]["status"] == "error"
            else:
                assert result == {"data": {"success": True}}
                assert manager.drive_prompts()[-1]["status"] == "done"
    finally:
        if task:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await manager.close()
        await client.aclose()


async def test_drive_rejects_missing_challenge_without_submitting_consent():
    client = ColabClient(SimpleNamespace())
    client.request = AsyncMock(return_value={})
    try:
        with pytest.raises(ColabApiError, match="demande d’autorisation"):
            await client.drive_authorization_token("cpu")
        assert client.request.await_count == 1
    finally:
        await client.aclose()


async def test_final_drive_propagation_accepts_empty_success_acknowledgement():
    client = ColabClient(SimpleNamespace())
    client.request = AsyncMock(return_value=None)
    try:
        assert await client.propagate_drive_credentials("cpu", False, token="existing-challenge") == {"success": True}
    finally:
        await client.aclose()
