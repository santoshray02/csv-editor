"""End-to-end tests that drive the server through a real FastMCP client (in-memory transport).

These catch FastMCP API breakage (tool registration, Context methods, result shapes)
that unit tests calling tool functions directly would miss.
"""

import pytest
from fastmcp import Client

from csv_editor.server import mcp

CSV = "name,age,salary\nAlice,30,60000\nBob,25,50000\nCarol,35,70000\n"


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    return result.data if result.data is not None else result.structured_content


@pytest.fixture
def allow_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(tmp_path))
    return tmp_path


async def test_list_tools_resources_prompts():
    async with Client(mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {"load_csv", "export_csv", "add_column", "undo"} <= tools
        templates = await client.list_resource_templates()
        assert any("csv://" in t.uri_template for t in templates)
        prompts = {p.name for p in await client.list_prompts()}
        assert "data_cleaning_prompt" in prompts


async def test_round_trip_load_transform_export(allow_tmp):
    async with Client(mcp) as client:
        health = await _call(client, "health_check")
        assert health["success"] is True

        loaded = await _call(client, "load_csv_from_content", content=CSV)
        assert loaded["success"] is True, loaded
        sid = loaded["session_id"]

        added = await _call(
            client, "add_column", session_id=sid, name="bonus", formula="salary * 0.1"
        )
        assert added["success"] is True, added

        stats = await _call(client, "get_statistics", session_id=sid)
        assert stats["success"] is True, stats

        out = allow_tmp / "out.csv"
        exported = await _call(client, "export_csv", session_id=sid, file_path=str(out))
        assert exported["success"] is True, exported
        assert "bonus" in out.read_text()

        reloaded = await _call(client, "load_csv", file_path=str(out))
        assert reloaded["success"] is True, reloaded
        assert reloaded["rows_affected"] == 3


async def test_export_outside_allowed_dirs_is_rejected(allow_tmp, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "evil.csv"
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv_from_content", content=CSV))["session_id"]
        exported = await _call(client, "export_csv", session_id=sid, file_path=str(outside))
        assert exported["success"] is False
        assert not outside.exists()
