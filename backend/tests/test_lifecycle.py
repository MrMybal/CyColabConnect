import asyncio

from colabconnect.lifecycle import EditorShutdown
from colabconnect.events import bus


async def test_shutdown_waits_for_all_editors_and_rejects_wrong_request():
    lifecycle = EditorShutdown()
    lifecycle.clients.update({"first", "second"})
    with bus.subscribe() as events:
        request = asyncio.create_task(lifecycle.prepare())
        event = await events.get()
        lifecycle.acknowledge("first", "wrong", True)
        assert not lifecycle.pending["first"].done()
        lifecycle.acknowledge("first", event["request_id"], True)
        assert not request.done()
        lifecycle.acknowledge("second", event["request_id"], True)
        assert await request is True


async def test_failed_editor_save_cancels_close():
    lifecycle = EditorShutdown()
    lifecycle.clients.add("editor")
    with bus.subscribe() as events:
        request = asyncio.create_task(lifecycle.prepare())
        event = await events.get()
        lifecycle.acknowledge("editor", event["request_id"], False)
        assert await request is False
        assert (await events.get())["type"] == "close_cancelled"
