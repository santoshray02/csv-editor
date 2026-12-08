"""v2.5.0: load_file for Excel/Parquet/JSON, and MCP tool annotations."""

import pandas as pd
import pytest
from fastmcp import Client

from csv_editor.server import mcp

DF = pd.DataFrame({"name": ["a", "b", "c"], "qty": [1, 2, 3]})


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    return result.data if result.data is not None else result.structured_content


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setenv("CSV_EDITOR_ALLOWED_DIRS", str(tmp_path))
    out = {
        "csv": tmp_path / "d.csv",
        "tsv": tmp_path / "d.tsv",
        "excel": tmp_path / "d.xlsx",
        "parquet": tmp_path / "d.parquet",
        "json": tmp_path / "d.json",
        "jsonl": tmp_path / "d.jsonl",
    }
    DF.to_csv(out["csv"], index=False)
    DF.to_csv(out["tsv"], sep="\t", index=False)
    with pd.ExcelWriter(out["excel"]) as writer:
        DF.to_excel(writer, sheet_name="first", index=False)
        DF.assign(qty=DF.qty * 10).to_excel(writer, sheet_name="second", index=False)
    DF.to_parquet(out["parquet"], index=False)
    DF.to_json(out["json"], orient="records")
    DF.to_json(out["jsonl"], orient="records", lines=True)
    return out


@pytest.mark.parametrize("fmt", ["csv", "tsv", "excel", "parquet", "json", "jsonl"])
async def test_load_file_detects_format(files, fmt):
    async with Client(mcp) as client:
        result = await _call(client, "load_file", file_path=str(files[fmt]))
        assert result["success"] is True, result
        assert result["data"]["format"] == fmt
        assert result["rows_affected"] == 3
        assert result["columns_affected"] == ["name", "qty"]
        stats = await _call(client, "get_statistics", session_id=result["session_id"])
        assert stats["statistics"]["qty"]["sum"] == 6


async def test_load_file_excel_sheet_selection(files):
    async with Client(mcp) as client:
        by_name = await _call(
            client, "load_file", file_path=str(files["excel"]), sheet_name="second"
        )
        by_index = await _call(client, "load_file", file_path=str(files["excel"]), sheet_name=1)
    for result in (by_name, by_index):
        assert result["success"] is True, result
        assert [r["qty"] for r in result["data"]["preview"]] == [10, 20, 30]


async def test_load_file_format_override(files, tmp_path):
    odd = tmp_path / "export.txt"
    DF.to_csv(odd, sep="\t", index=False)
    async with Client(mcp) as client:
        result = await _call(client, "load_file", file_path=str(odd), format="tsv")
    assert result["success"] is True
    assert result["columns_affected"] == ["name", "qty"]


async def test_load_file_respects_sandbox_and_extensions(files, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "d.parquet"
    DF.to_parquet(outside)
    async with Client(mcp) as client:
        blocked = await _call(client, "load_file", file_path=str(outside))
        assert blocked["success"] is False
        assert "outside the allowed" in blocked["error"]

        exe = files["csv"].with_suffix(".exe")
        exe.write_text("x")
        wrong = await _call(client, "load_file", file_path=str(exe))
        assert wrong["success"] is False
        assert "extension" in wrong["error"]


# ---------------------------------------------------------------- annotations


async def test_every_tool_is_annotated():
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    assert len(tools) >= 40
    missing = [
        n for n, t in tools.items() if t.annotations is None or t.annotations.read_only_hint is None
    ]
    assert not missing, missing


@pytest.mark.parametrize(
    ("name", "read_only", "destructive", "open_world"),
    [
        ("get_statistics", True, None, False),
        ("health_check", True, None, False),
        ("remove_columns", False, True, False),
        ("group_by_aggregate", False, True, False),
        ("export_csv", False, True, False),
        ("add_column", False, False, False),
        ("load_file", False, False, False),
        ("load_csv_from_url", False, False, True),
        ("undo", False, False, False),
    ],
)
async def test_annotation_values(name, read_only, destructive, open_world):
    async with Client(mcp) as client:
        tool = {t.name: t for t in await client.list_tools()}[name]
    ann = tool.annotations
    assert ann.read_only_hint is read_only
    assert ann.destructive_hint is destructive
    assert ann.open_world_hint is open_world


async def test_excel_xml_entity_bomb_is_rejected(files, tmp_path):
    """A workbook whose XML declares entities ("billion laughs") must not be expanded."""
    import zipfile

    bomb = tmp_path / "bomb.xlsx"
    entities = '<!ENTITY a "aaaaaaaaaa">' + "".join(
        f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(8)
    )
    doctype = f"<!DOCTYPE worksheet [{entities}]>".encode()
    with zipfile.ZipFile(files["excel"]) as src, zipfile.ZipFile(bomb, "w") as dst:
        assert "xl/worksheets/sheet1.xml" in src.namelist()
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                decl_end = data.index(b"?>") + 2 if data.startswith(b"<?xml") else 0
                data = data[:decl_end] + doctype + data[decl_end:]
            dst.writestr(item, data)

    async with Client(mcp) as client:
        result = await _call(client, "load_file", file_path=str(bomb))
    assert result["success"] is False

    # ...and it is defusedxml that refuses it (not some unrelated parse error)
    import openpyxl
    from defusedxml.common import EntitiesForbidden

    with pytest.raises(Exception) as excinfo:
        openpyxl.load_workbook(bomb)
    chain, err = [], excinfo.value
    while err is not None:
        chain.append(err)
        err = err.__cause__ or err.__context__
    assert any(isinstance(e, EntitiesForbidden) for e in chain), chain
