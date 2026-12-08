"""Heavy tools run off the event loop; calls on one session are serialised."""

import asyncio
import threading
import time

import pytest
from fastmcp import Client

import csv_editor.server as server
from csv_editor.server import mcp

CSV = "a,b\n1,2\n3,4\n"


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    return result.data if result.data is not None else result.structured_content


@pytest.fixture
def slow_statistics(monkeypatch):
    """Make get_statistics block its thread for a while, recording overlap."""
    state = {"active": 0, "max_active": 0, "threads": set()}
    real = server._get_statistics

    async def slow(*args, **kwargs):
        state["active"] += 1
        state["max_active"] = max(state["max_active"], state["active"])
        state["threads"].add(threading.get_ident())
        time.sleep(1.0)  # blocking, like a large pandas computation
        state["active"] -= 1
        return await real(*args, **kwargs)

    monkeypatch.setattr(server, "_get_statistics", slow)
    return state


async def test_event_loop_stays_responsive_during_heavy_tool(slow_statistics):
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv_from_content", content=CSV))["session_id"]

        started = time.perf_counter()
        heavy = asyncio.create_task(_call(client, "get_statistics", session_id=sid))
        await asyncio.sleep(0.05)
        health = await _call(client, "health_check")
        health_latency = time.perf_counter() - started

        stats = await heavy

    assert health["success"] is True
    assert health_latency < 0.8, f"health_check waited {health_latency:.2f}s behind pandas"
    assert stats["success"] is True
    assert threading.get_ident() not in slow_statistics["threads"]


async def test_calls_on_same_session_are_serialised(slow_statistics):
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv_from_content", content=CSV))["session_id"]
        results = await asyncio.gather(
            *(_call(client, "get_statistics", session_id=sid) for _ in range(3))
        )
    assert all(r["success"] for r in results)
    assert slow_statistics["max_active"] == 1


async def test_different_sessions_run_in_parallel(slow_statistics):
    async with Client(mcp) as client:
        sids = [
            (await _call(client, "load_csv_from_content", content=CSV))["session_id"]
            for _ in range(3)
        ]
        started = time.perf_counter()
        await asyncio.gather(*(_call(client, "get_statistics", session_id=s) for s in sids))
        elapsed = time.perf_counter() - started
    assert slow_statistics["max_active"] > 1
    assert elapsed < 2.5, f"3 x 1.0s on separate sessions took {elapsed:.2f}s"


async def test_progress_reaches_client_from_worker_thread(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(tmp_path))
    source = tmp_path / "d.csv"
    source.write_text(CSV)
    seen = []

    async def on_progress(progress, total, message):
        seen.append((progress, message))

    async with Client(mcp, progress_handler=on_progress) as client:
        result = await _call(client, "load_csv", file_path=str(source))
    assert result["success"] is True
    assert (1.0, "Complete!") in seen
