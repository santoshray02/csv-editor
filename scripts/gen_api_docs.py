"""Generate the docs-site API reference from the live MCP tool definitions.

    python scripts/gen_api_docs.py          # (re)write docs/docs/api/<category>.md
    python scripts/gen_api_docs.py --check  # exit 1 if the pages are out of date

Descriptions, parameters and annotations come from the server itself, so the
reference cannot drift from the code. tests/test_api_docs.py runs --check.
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from csv_editor.server import mcp  # noqa: E402

API_DIR = ROOT / "docs" / "docs" / "api"

CATEGORIES = {
    "io": ("I/O and sessions", [
        "load_csv", "load_file", "load_csv_from_url", "load_csv_from_content", "export_csv",
        "get_session_info", "list_sessions", "close_session",
    ]),
    "manipulation": ("Data manipulation", [
        "filter_rows", "sort_data", "select_columns", "rename_columns", "add_column",
        "remove_columns", "update_column", "change_column_type", "fill_missing_values",
        "remove_duplicates",
    ]),
    "analysis": ("Analysis", [
        "get_statistics", "get_column_statistics", "get_correlation_matrix",
        "group_by_aggregate", "get_value_counts", "detect_outliers", "profile_data",
    ]),
    "validation": ("Validation", ["validate_schema", "check_data_quality", "find_anomalies"]),
    "persistence": ("Auto-save and history", [
        "configure_auto_save", "disable_auto_save", "get_auto_save_status",
        "trigger_manual_save", "undo", "redo", "get_history", "restore_to_operation",
        "clear_history", "export_history",
    ]),
    "server": ("Server", ["health_check", "get_server_info"]),
}  # fmt: skip


def _type(schema: dict) -> str:
    if "anyOf" in schema:
        return " \\| ".join(_type(s) for s in schema["anyOf"])
    t = schema.get("type")
    if t == "array":
        return f"array of {_type(schema.get('items', {}))}" if schema.get("items") else "array"
    return t or "any"


def _hints(tool) -> str:
    a = tool.annotations
    tags = []
    if a.read_only_hint:
        tags.append("read-only")
    if a.destructive_hint:
        tags.append("**destructive**")
    if a.idempotent_hint:
        tags.append("idempotent")
    if a.open_world_hint:
        tags.append("network access")
    return ", ".join(tags) or "modifies session data"


def _tool_section(tool) -> str:
    params = tool.parameters.get("properties", {})
    required = set(tool.parameters.get("required", []))
    lines = [f"## {tool.name}", "", (tool.description or "").strip(), "", f"*{_hints(tool)}*", ""]
    if params:
        lines += ["| Parameter | Type | Required | Default |", "|---|---|---|---|"]
        for name, schema in params.items():
            default = "" if name in required else f"`{json.dumps(schema.get('default'))}`"
            lines.append(
                f"| `{name}` | {_type(schema)} | {'yes' if name in required else 'no'} | {default} |"
            )
        lines.append("")
    else:
        lines += ["No parameters.", ""]
    return "\n".join(lines)


def render() -> dict[Path, str]:
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    listed = {name for _, names in CATEGORIES.values() for name in names}
    unlisted = sorted(set(tools) - listed)
    if unlisted:
        raise SystemExit(f"Add these tools to CATEGORIES in {__file__}: {unlisted}")

    pages = {}
    for position, (slug, (title, names)) in enumerate(CATEGORIES.items(), start=2):
        body = [
            "---",
            f"sidebar_position: {position}",
            f"title: {title}",
            "---",
            "",
            "_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. "
            "Do not edit by hand._",
            "",
            f"# {title}",
            "",
        ]
        body += [_tool_section(tools[name]) for name in names]
        pages[API_DIR / f"{slug}.md"] = "\n".join(body).rstrip() + "\n"
    return pages


def main() -> int:
    pages = render()
    if "--check" in sys.argv:
        stale = [str(p.relative_to(ROOT)) for p, text in pages.items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]  # fmt: skip
        if stale:
            print("API docs are out of date; run: python scripts/gen_api_docs.py")
            print("\n".join(stale))
            return 1
        return 0
    for path, text in pages.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
