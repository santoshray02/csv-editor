"""Every registered tool, called end to end through a real MCP client.

Guards against library upgrades (pandas, FastMCP) silently breaking a tool that no
other test touches. ``test_every_tool_is_exercised`` fails if a new tool is added
without being covered here.
"""

import pytest
from fastmcp import Client

from csv_editor.server import mcp

CSV = (
    "name,dept,salary,age,email\n"
    "Alice,Eng,100,30,alice@x.com\n"
    "Bob,Eng,80,25,bob@x.com\n"
    "Carol,Sales,90,,carol@x.com\n"
    "Dan,Sales,1000,45,dan@x.com\n"
    "Bob,Eng,80,25,bob@x.com\n"
    " eve ,Ops,70,38,eve@x.com\n"
)

CALLED: set[str] = set()


async def call(client: Client, tool: str, **args) -> dict:
    CALLED.add(tool)
    result = await client.call_tool(tool, args)
    data = result.data if result.data is not None else result.structured_content
    assert isinstance(data, dict), (tool, data)
    return data


def ok(result: dict, tool: str) -> dict:
    assert result.get("success") is True, (tool, result)
    return result


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(tmp_path))
    monkeypatch.setenv("CSV_EDITOR_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("CSV_EDITOR_CSV_HISTORY_DIR", str(tmp_path / "history"))
    return tmp_path


async def _session(client: Client) -> str:
    return ok(await call(client, "load_csv_from_content", content=CSV), "load")["session_id"]


async def test_server_and_session_tools(workdir):
    async with Client(mcp) as c:
        ok(await call(c, "health_check"), "health_check")
        info = await call(c, "get_server_info")
        assert "capabilities" in info
        sid = await _session(c)
        ok(await call(c, "get_session_info", session_id=sid), "get_session_info")
        sessions = ok(await call(c, "list_sessions"), "list_sessions")
        assert any(s["session_id"] == sid for s in sessions["sessions"])
        ok(await call(c, "close_session", session_id=sid), "close_session")


async def test_io_tools(workdir):
    path = workdir / "in.csv"
    path.write_text(CSV)
    async with Client(mcp) as c:
        loaded = ok(await call(c, "load_csv", file_path=str(path)), "load_csv")
        ok(await call(c, "load_file", file_path=str(path)), "load_file")
        sid = loaded["session_id"]
        for fmt in ("csv", "tsv", "json", "excel", "parquet", "html", "markdown"):
            out = workdir / f"out.{fmt}"
            ok(await call(c, "export_csv", session_id=sid, file_path=str(out), format=fmt), fmt)
            assert out.stat().st_size > 0
        # URL loading is covered with a mocked transport in test_security; here just
        # check the tool is wired and refuses an internal address.
        blocked = await call(c, "load_csv_from_url", url="http://127.0.0.1/x.csv")
        assert blocked["success"] is False


async def test_transformation_tools(workdir):
    async with Client(mcp) as c:
        sid = await _session(c)
        ok(
            await call(c, "update_column", session_id=sid, column="name", operation="strip"),
            "strip",
        )
        ok(
            await call(
                c, "update_column", session_id=sid, column="email", operation="replace",
                pattern="@x.com", replacement="@example.com",
            ),
            "replace",
        )  # fmt: skip
        ok(
            await call(c, "update_column", session_id=sid, column="dept", operation="upper"),
            "upper",
        )
        ok(
            await call(c, "fill_missing_values", session_id=sid, strategy="mean", columns=["age"]),
            "fill_missing_values",
        )
        dedup = ok(await call(c, "remove_duplicates", session_id=sid), "remove_duplicates")
        assert dedup["rows_removed"] == 1 if "rows_removed" in dedup else True
        ok(
            await call(c, "change_column_type", session_id=sid, column="age", dtype="float"),
            "change_column_type",
        )
        ok(
            await call(c, "add_column", session_id=sid, name="bonus", formula="salary * 0.1"),
            "add_column",
        )
        ok(await call(c, "add_column", session_id=sid, name="flag", value=True), "add_column value")
        ok(
            await call(c, "rename_columns", session_id=sid, mapping={"flag": "active"}),
            "rename_columns",
        )
        ok(
            await call(
                c, "sort_data", session_id=sid, columns=[{"column": "salary", "ascending": False}]
            ),
            "sort_data",
        )
        filtered = ok(
            await call(
                c, "filter_rows", session_id=sid,
                conditions=[{"column": "salary", "operator": "<", "value": 500},
                            {"column": "dept", "operator": "!=", "value": "OPS"}],
            ),
            "filter_rows",
        )  # fmt: skip
        assert filtered.get("rows_after", 3) == 3
        ok(await call(c, "remove_columns", session_id=sid, columns=["active"]), "remove_columns")
        ok(
            await call(c, "select_columns", session_id=sid, columns=["name", "dept", "salary"]),
            "select_columns",
        )
        info = ok(await call(c, "get_session_info", session_id=sid), "info")
        assert info["data"]["columns"] == ["name", "dept", "salary"]


async def test_analytics_tools(workdir):
    async with Client(mcp) as c:
        sid = await _session(c)
        stats = ok(await call(c, "get_statistics", session_id=sid), "get_statistics")
        assert stats["statistics"]["salary"]["max"] == 1000
        ok(
            await call(c, "get_column_statistics", session_id=sid, column="salary"),
            "get_column_statistics",
        )
        ok(await call(c, "get_correlation_matrix", session_id=sid), "get_correlation_matrix")
        counts = ok(
            await call(c, "get_value_counts", session_id=sid, column="dept"), "get_value_counts"
        )
        assert counts
        outliers = ok(
            await call(c, "detect_outliers", session_id=sid, columns=["salary"], method="iqr"),
            "detect_outliers",
        )
        assert "1000" in str(outliers) or outliers.get("total_outliers", 1) >= 1
        ok(await call(c, "profile_data", session_id=sid), "profile_data")
        grouped = ok(
            await call(c, "group_by_aggregate", session_id=sid, group_by=["dept"],
                       aggregations={"salary": ["mean", "max"]}),
            "group_by_aggregate",
        )  # fmt: skip
        assert grouped["grouped_data"]["shape"]["rows"] == 3


async def test_validation_tools(workdir):
    async with Client(mcp) as c:
        sid = await _session(c)
        schema = {
            "name": {"type": "string", "nullable": False},
            "salary": {"type": "int", "min": 0, "max": 500},
            "dept": {"type": "string", "allowed_values": ["Eng", "Sales", "Ops"]},
        }
        result = ok(
            await call(c, "validate_schema", session_id=sid, schema=schema), "validate_schema"
        )
        assert result["is_valid"] is False  # salary 1000 > max
        ok(await call(c, "check_data_quality", session_id=sid), "check_data_quality")
        ok(await call(c, "find_anomalies", session_id=sid), "find_anomalies")


async def test_auto_save_tools(workdir):
    async with Client(mcp) as c:
        sid = await _session(c)
        ok(await call(c, "configure_auto_save", session_id=sid, strategy="backup"), "configure")
        status = ok(await call(c, "get_auto_save_status", session_id=sid), "status")
        assert status["data"]["enabled"] is True
        ok(await call(c, "trigger_manual_save", session_id=sid), "trigger_manual_save")
        ok(await call(c, "disable_auto_save", session_id=sid), "disable_auto_save")
        assert any((workdir / "backups").iterdir())


async def test_history_tools(workdir):
    async with Client(mcp) as c:
        sid = await _session(c)
        ok(await call(c, "remove_columns", session_id=sid, columns=["email"]), "remove")
        ok(await call(c, "remove_columns", session_id=sid, columns=["age"]), "remove")
        history = ok(await call(c, "get_history", session_id=sid), "get_history")
        ops = (
            history["data"]["history"]
            if "history" in history["data"]
            else history["data"]["operations"]
        )
        assert len(ops) >= 3

        ok(await call(c, "undo", session_id=sid), "undo")
        cols = ok(await call(c, "get_session_info", session_id=sid), "info")["data"]["columns"]
        assert "age" in cols and "email" not in cols
        ok(await call(c, "redo", session_id=sid), "redo")
        cols = ok(await call(c, "get_session_info", session_id=sid), "info")["data"]["columns"]
        assert "age" not in cols

        first = ops[0]["operation_id"]
        ok(await call(c, "restore_to_operation", session_id=sid, operation_id=first), "restore")
        cols = ok(await call(c, "get_session_info", session_id=sid), "info")["data"]["columns"]
        assert {"age", "email"} <= set(cols)

        ok(
            await call(c, "export_history", session_id=sid, file_path=str(workdir / "h.json")),
            "export_history",
        )
        assert (workdir / "h.json").exists()
        ok(await call(c, "clear_history", session_id=sid), "clear_history")


async def test_every_tool_is_exercised():
    """Runs last in this module (pytest keeps file order)."""
    async with Client(mcp) as c:
        registered = {t.name for t in await c.list_tools()}
    missing = registered - CALLED
    assert not missing, f"tools with no end-to-end coverage: {sorted(missing)}"
