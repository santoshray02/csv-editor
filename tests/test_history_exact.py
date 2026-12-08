"""Undo/redo/restore must return the exact state, or refuse without changing anything."""

import pandas as pd
import pytest
from fastmcp import Client

from csv_editor.models.history_manager import HistoryManager
from csv_editor.server import mcp

CSV = "a,b,c,d,e\n1,2,3,4,5\n6,7,8,9,10\n"


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    return result.data if result.data is not None else result.structured_content


async def _columns(client: Client, sid: str) -> list[str]:
    return (await _call(client, "get_session_info", session_id=sid))["data"]["columns"]


async def test_each_undo_reverts_exactly_one_change():
    async with Client(mcp) as c:
        sid = (await _call(c, "load_csv_from_content", content=CSV))["session_id"]
        for col in ["a", "b", "c", "d"]:  # crosses the old every-5th-op snapshot interval
            await _call(c, "remove_columns", session_id=sid, columns=[col])
        assert await _columns(c, sid) == ["e"]

        expected = [["d", "e"], ["c", "d", "e"], ["b", "c", "d", "e"], ["a", "b", "c", "d", "e"]]
        for cols in expected:
            assert (await _call(c, "undo", session_id=sid))["success"] is True
            assert await _columns(c, sid) == cols

        # back at the loaded state: nothing further to undo, and nothing changes
        assert (await _call(c, "undo", session_id=sid))["success"] is False
        assert await _columns(c, sid) == ["a", "b", "c", "d", "e"]

        for cols in reversed(expected[:-1]):
            assert (await _call(c, "redo", session_id=sid))["success"] is True
            assert await _columns(c, sid) == cols
        await _call(c, "redo", session_id=sid)
        assert await _columns(c, sid) == ["e"]
        assert (await _call(c, "redo", session_id=sid))["success"] is False


async def test_read_only_calls_do_not_consume_undo():
    async with Client(mcp) as c:
        sid = (await _call(c, "load_csv_from_content", content=CSV))["session_id"]
        await _call(c, "remove_columns", session_id=sid, columns=["a"])
        await _call(c, "get_statistics", session_id=sid)
        await _call(c, "profile_data", session_id=sid)
        await _call(c, "undo", session_id=sid)  # must revert the removal, not a statistics call
        assert await _columns(c, sid) == ["a", "b", "c", "d", "e"]


async def test_new_change_after_undo_discards_redo():
    async with Client(mcp) as c:
        sid = (await _call(c, "load_csv_from_content", content=CSV))["session_id"]
        await _call(c, "remove_columns", session_id=sid, columns=["a"])
        await _call(c, "undo", session_id=sid)
        await _call(c, "remove_columns", session_id=sid, columns=["e"])
        assert (await _call(c, "redo", session_id=sid))["success"] is False
        assert await _columns(c, sid) == ["a", "b", "c", "d"]


def test_snapshot_memory_budget_drops_oldest_steps():
    df = pd.DataFrame({"x": range(50_000)})  # ~0.4 MB per snapshot
    manager = HistoryManager("budget", max_snapshot_mb=1)
    for i in range(10):
        manager.add_operation("update_column", {"i": i}, current_data=df)
    assert 1 <= len(manager.history) <= 3
    assert manager._snapshot_bytes() <= 1024 * 1024
    assert manager.current_index == len(manager.history) - 1
    assert manager.history[-1].details == {"i": 9}


def test_max_history_setting(monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_MAX_HISTORY", "3")
    manager = HistoryManager("limit")
    for i in range(6):
        manager.add_operation("update_column", {"i": i}, current_data=pd.DataFrame({"x": [i]}))
    assert [h.details["i"] for h in manager.history] == [3, 4, 5]


@pytest.mark.parametrize("interval", [2, 5])
def test_sparse_snapshots_refuse_instead_of_overshooting(interval):
    manager = HistoryManager("sparse", snapshot_interval=interval)
    for i in range(6):
        manager.add_operation("update_column", {"i": i}, current_data=pd.DataFrame({"x": [i]}))
    while manager.can_undo():
        _, state = manager.undo()
        # whatever we land on is exactly the state recorded for that step
        assert state["x"].iloc[0] == manager.history[manager.current_index].details["i"]
    before = manager.current_index
    assert manager.undo() == (None, None)
    assert manager.current_index == before
