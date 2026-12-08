"""v2.2.0 safe defaults: bounded tool payloads and opt-in, non-destructive auto-save."""

import pytest
from fastmcp import Client

from csv_editor.models.auto_save import AutoSaveConfig, AutoSaveMode, AutoSaveStrategy
from csv_editor.server import mcp

ROWS = 100
CSV = "id,group,value\n" + "".join(f"{i},g{i % 50},{i}\n" for i in range(ROWS))


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    return result.data if result.data is not None else result.structured_content


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(tmp_path))
    monkeypatch.setenv("CSV_EDITOR_BACKUP_DIR", str(tmp_path / "backups"))
    for var in ("CSV_EDITOR_PREVIEW_ROWS", "CSV_EDITOR_MAX_RESULT_ROWS", "CSV_EDITOR_AUTO_SAVE"):
        monkeypatch.delenv(var, raising=False)
    source = tmp_path / "data.csv"
    source.write_text(CSV)
    return tmp_path, source


# ---------------------------------------------------------------- bounded payloads


async def test_load_csv_returns_bounded_preview(workdir):
    _, source = workdir
    async with Client(mcp) as client:
        loaded = await _call(client, "load_csv", file_path=str(source))
    assert loaded["rows_affected"] == ROWS
    assert len(loaded["data"]["preview"]) == 5
    assert loaded["data"]["preview_rows"] == 5


async def test_preview_rows_configurable(workdir, monkeypatch):
    _, source = workdir
    monkeypatch.setenv("CSV_EDITOR_PREVIEW_ROWS", "2")
    async with Client(mcp) as client:
        loaded = await _call(client, "load_csv", file_path=str(source))
        from_content = await _call(client, "load_csv_from_content", content=CSV)
    assert len(loaded["data"]["preview"]) == 2
    assert len(from_content["data"]["preview"]) == 2


async def test_group_by_result_is_capped(workdir, monkeypatch):
    _, source = workdir
    monkeypatch.setenv("CSV_EDITOR_MAX_RESULT_ROWS", "3")
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv", file_path=str(source)))["session_id"]
        grouped = await _call(
            client, "group_by_aggregate", session_id=sid, group_by=["group"],
            aggregations={"value": "sum"},
        )  # fmt: skip
    assert grouped["success"] is True, grouped
    result = grouped["grouped_data"]
    assert len(result["data"]) == 3
    assert result["shape"]["rows"] == 50
    assert result["truncated"] is True


# ---------------------------------------------------------------- auto-save defaults


def test_auto_save_is_off_by_default(workdir):
    config = AutoSaveConfig()
    assert config.enabled is False
    assert config.mode == AutoSaveMode.DISABLED
    assert config.strategy == AutoSaveStrategy.BACKUP


def test_auto_save_defaults_configurable(workdir, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_AUTO_SAVE", "true")
    monkeypatch.setenv("CSV_EDITOR_AUTO_SAVE_STRATEGY", "versioned")
    config = AutoSaveConfig()
    assert config.enabled is True
    assert config.mode == AutoSaveMode.AFTER_OPERATION
    assert config.strategy == AutoSaveStrategy.VERSIONED


async def test_edits_never_touch_source_by_default(workdir):
    tmp_path, source = workdir
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv", file_path=str(source)))["session_id"]
        await _call(client, "remove_columns", session_id=sid, columns=["value"])
        saved = await _call(client, "trigger_manual_save", session_id=sid)
    assert source.read_text() == CSV
    # a manual save goes to a timestamped backup, not over the original
    assert saved["success"] is True, saved
    assert str(tmp_path / "backups") in saved["data"]["save_path"]


async def test_opt_in_auto_save_writes_backup_after_edit(workdir, monkeypatch):
    tmp_path, source = workdir
    monkeypatch.setenv("CSV_EDITOR_AUTO_SAVE", "true")
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv", file_path=str(source)))["session_id"]
        backups = tmp_path / "backups"
        await _call(client, "get_statistics", session_id=sid)  # read-only: no save
        assert not backups.exists() or not any(backups.iterdir())
        await _call(client, "remove_columns", session_id=sid, columns=["value"])
    assert source.read_text() == CSV
    files = list(backups.iterdir())
    assert len(files) == 1
    assert "value" not in files[0].read_text().splitlines()[0]


async def test_overwrite_still_available_explicitly(workdir):
    _, source = workdir
    async with Client(mcp) as client:
        sid = (await _call(client, "load_csv", file_path=str(source)))["session_id"]
        configured = await _call(
            client, "configure_auto_save", session_id=sid, strategy="overwrite"
        )
        assert configured["success"] is True, configured
        await _call(client, "remove_columns", session_id=sid, columns=["value"])
    assert source.read_text().splitlines()[0] == "id,group"


# ---------------------------------------------------------------- limits (v2.3.0)


def test_limits_from_settings_and_legacy_aliases(monkeypatch):
    from csv_editor.models.csv_session import CSVSession, SessionManager
    from csv_editor.settings import load_settings

    for var in ("CSV_EDITOR_MAX_FILE_SIZE_MB", "CSV_EDITOR_SESSION_TIMEOUT_MINUTES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CSV_MAX_FILE_SIZE", "7")  # legacy names still honoured
    monkeypatch.setenv("CSV_SESSION_TIMEOUT", "9")
    monkeypatch.setenv("CSV_EDITOR_MAX_SESSIONS", "3")
    settings = load_settings()
    assert settings.max_file_size_mb == 7
    assert settings.session_timeout_minutes == 9
    manager = SessionManager()
    assert (manager.max_sessions, manager.ttl_minutes) == (3, 9)
    assert CSVSession().ttl.total_seconds() == 9 * 60

    monkeypatch.setenv("CSV_EDITOR_MAX_FILE_SIZE_MB", "11")  # new name wins
    assert load_settings().max_file_size_mb == 11


async def test_file_size_limit_enforced(workdir, monkeypatch):
    tmp_path, _ = workdir
    big = tmp_path / "big.csv"
    big.write_text("a\n" + "1\n" * (1024 * 1024))  # ~2 MB
    monkeypatch.setenv("CSV_EDITOR_MAX_FILE_SIZE_MB", "1")
    async with Client(mcp) as client:
        result = await _call(client, "load_csv", file_path=str(big))
    assert result["success"] is False
    assert "1 MB" in result["error"]


def test_legacy_naive_history_timestamps_load(tmp_path):
    import json

    from csv_editor.models.history_manager import HistoryManager, HistoryStorage

    entry = {"operation_id": "op1", "operation_type": "load", "timestamp": "2025-01-01T00:00:00",
             "details": {}, "has_snapshot": False}  # fmt: skip
    (tmp_path / "history_s9.json").write_text(json.dumps({"history": [entry], "current_index": 0}))
    manager = HistoryManager("s9", storage_type=HistoryStorage.JSON, history_dir=str(tmp_path))
    assert manager.history[0].timestamp.tzinfo is not None
    manager.add_operation("filter", {}, current_data=None)  # mixing old and new must not raise
    assert len(manager.get_history()) == 2
