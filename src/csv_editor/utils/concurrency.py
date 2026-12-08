"""Keep the MCP event loop responsive while pandas does heavy, synchronous work.

Data tools are ``async`` functions, but their bodies are blocking pandas calls. Run
on the server's event loop, one slow ``profile_data`` would stall every other
request, health checks included. :func:`run_in_worker` runs such a tool on a worker
thread with its own event loop instead.

Two things make that safe:

* :func:`session_lock` serialises calls per session, so concurrent requests can't
  mutate the same DataFrame at once (the loop used to serialise them implicitly).
* :class:`ThreadSafeContext` forwards ``ctx.report_progress`` to the main loop, which
  owns the client connection.

Tools that use objects bound to the main loop (auto-save's ``asyncio.Lock`` and
periodic task, history undo/redo that triggers saves) must not be offloaded.
"""

import asyncio
import weakref
from collections.abc import Awaitable, Callable
from typing import Any

import anyio.to_thread

_session_locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = weakref.WeakValueDictionary()


def session_lock(session_id: str | None) -> asyncio.Lock | None:
    """The lock serialising operations on ``session_id`` (``None`` for no session)."""
    if not session_id:
        return None
    lock = _session_locks.get(session_id)
    if lock is None:
        lock = asyncio.Lock()
        _session_locks[session_id] = lock
    return lock


class ThreadSafeContext:
    """Proxy for a FastMCP ``Context`` that is usable from a worker thread's loop."""

    def __init__(self, ctx: Any, loop: asyncio.AbstractEventLoop):
        self._ctx = ctx
        self._loop = loop

    async def report_progress(self, *args: Any, **kwargs: Any) -> None:
        future = asyncio.run_coroutine_threadsafe(
            self._ctx.report_progress(*args, **kwargs), self._loop
        )
        await asyncio.wrap_future(future)

    def __getattr__(self, name: str) -> Any:
        # Plain attributes (request ids, etc.) are fine to read from any thread.
        return getattr(self._ctx, name)

    def __bool__(self) -> bool:
        return bool(self._ctx)


async def run_in_worker(
    fn: Callable[..., Awaitable[Any]], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> Any:
    """Run the coroutine function ``fn`` to completion on a worker thread."""
    ctx = kwargs.get("ctx")
    if ctx is not None:
        kwargs = {**kwargs, "ctx": ThreadSafeContext(ctx, asyncio.get_running_loop())}
    return await anyio.to_thread.run_sync(lambda: asyncio.run(fn(*args, **kwargs)))
