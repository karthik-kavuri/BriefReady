"""In-process server-sent event hub for automatic session synchronization.

No data is sent over the stream: clients only receive a lightweight refresh
signal and then reload the resources they are already authorized to read.
The database remains the source of truth and every read is permission-checked.
"""
from __future__ import annotations

import asyncio
import threading

from fastapi import Request
from fastapi.responses import StreamingResponse

_lock = threading.Lock()
_subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()


def publish() -> None:
    """Notify connected sessions that workspace state changed."""
    with _lock:
        subscribers = list(_subscribers)
    for loop, queue in subscribers:
        if loop.is_closed():
            continue
        try:
            loop.call_soon_threadsafe(queue.put_nowait, "refresh")
        except RuntimeError:
            continue


async def _stream(request: Request):
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    entry = (loop, queue)
    with _lock:
        _subscribers.add(entry)
    try:
        yield "event: ready\ndata: {}\n\n"
        last_keepalive = loop.time()
        # Wait briefly for refresh signals so disconnected clients are cleaned
        # up promptly without holding server reloads open. The browser receives
        # a comment keep-alive only every ~20 seconds, never project data.
        while not await request.is_disconnected():
            try:
                await asyncio.wait_for(queue.get(), timeout=1)
                yield "event: refresh\ndata: {}\n\n"
                last_keepalive = loop.time()
            except asyncio.TimeoutError:
                if loop.time() - last_keepalive >= 20:
                    yield ": keep-alive\n\n"
                    last_keepalive = loop.time()
    finally:
        with _lock:
            _subscribers.discard(entry)


def stream(request: Request) -> StreamingResponse:
    return StreamingResponse(
        _stream(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
