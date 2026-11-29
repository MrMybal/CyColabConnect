import asyncio

from colabconnect.kernel import KernelSession


async def test_cancellation_waits_for_its_busy_acknowledgement():
    session = KernelSession(lambda: None)
    session._active_request = "request"
    session._reader = asyncio.create_task(asyncio.sleep(30))
    session._ws = object()
    interrupts = []

    async def interrupt():
        interrupts.append("interrupt")
        await session._dispatch({"msg_type": "status", "parent_header": {"msg_id": "request"},
                                 "content": {"execution_state": "idle"}})

    session.interrupt = interrupt
    try:
        stopping = asyncio.create_task(session._stop_execution())
        await asyncio.sleep(.01)
        assert not stopping.done() and not interrupts
        await session._dispatch({"msg_type": "status", "parent_header": {"msg_id": "other"},
                                 "content": {"execution_state": "busy"}})
        assert not interrupts
        await session._dispatch({"msg_type": "status", "parent_header": {"msg_id": "request"},
                                 "content": {"execution_state": "busy"}})
        await asyncio.wait_for(stopping, 1)
        assert interrupts == ["interrupt"]
    finally:
        session._reader.cancel()
        await asyncio.gather(session._reader, return_exceptions=True)
