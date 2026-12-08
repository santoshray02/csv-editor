"""Main FastMCP server for CSV Editor."""

import contextlib
import functools
import logging
from typing import Any

from fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP("CSV Editor")


async def _auto_save_after(session_id: str | None) -> None:
    """Run the session's after-operation auto-save, if it is enabled and data changed."""
    if not session_id:
        return
    session = get_session_manager().get_session(session_id)
    if session is None:
        return
    try:
        await session.trigger_auto_save_if_needed()
    except Exception as e:  # auto-save must never fail the user's operation
        logger.error(f"Auto-save after operation failed for {session_id}: {e!s}")


# Tools whose bodies are synchronous pandas work: run on a worker thread so the event
# loop stays responsive. Tools that touch auto-save or undo/redo (which use
# loop-bound asyncio objects) are deliberately absent and run on the main loop.
OFFLOADED_TOOLS = frozenset(
    {
        # I/O
        "load_csv", "load_file", "load_csv_from_url", "load_csv_from_content", "export_csv",
        "get_session_info",
        # transformations
        "filter_rows", "sort_data", "select_columns", "rename_columns", "add_column",
        "remove_columns", "change_column_type", "fill_missing_values",
        "remove_duplicates", "update_column",
        # analytics
        "get_statistics", "get_column_statistics", "get_correlation_matrix",
        "group_by_aggregate", "get_value_counts", "detect_outliers", "profile_data",
        # validation
        "validate_schema", "check_data_quality", "find_anomalies",
    }
)  # fmt: skip


# MCP tool annotations: hints that let clients decide when to ask the user first.
#   read_only   - never changes session data or files
#   destructive - may discard data (drops rows/columns, replaces the DataFrame,
#                 overwrites files, deletes history); undo may not cover file writes
#   idempotent  - repeating the call with the same arguments has no further effect
# Only load_csv_from_url reaches outside the machine (open world).
_READ_ONLY = {
    "health_check", "get_server_info", "get_session_info", "list_sessions",
    "get_statistics", "get_column_statistics", "get_correlation_matrix",
    "get_value_counts", "detect_outliers", "profile_data", "validate_schema",
    "check_data_quality", "find_anomalies", "get_auto_save_status", "get_history",
}  # fmt: skip
_DESTRUCTIVE = {
    "filter_rows", "select_columns", "remove_columns", "remove_duplicates",
    "fill_missing_values", "update_column", "change_column_type", "group_by_aggregate",
    "export_csv", "export_history", "trigger_manual_save", "close_session",
    "clear_history", "restore_to_operation",
}  # fmt: skip
_IDEMPOTENT = {
    "sort_data", "select_columns", "remove_duplicates", "fill_missing_values",
    "change_column_type", "export_csv", "export_history", "configure_auto_save",
    "disable_auto_save", "close_session", "clear_history", "restore_to_operation",
}  # fmt: skip
_OPEN_WORLD = {"load_csv_from_url"}


def tool_annotations(name: str) -> ToolAnnotations:
    if name in _READ_ONLY:
        return ToolAnnotations(read_only_hint=True, open_world_hint=name in _OPEN_WORLD)
    return ToolAnnotations(
        read_only_hint=False,
        destructive_hint=name in _DESTRUCTIVE,
        idempotent_hint=name in _IDEMPOTENT,
        open_world_hint=name in _OPEN_WORLD,
    )


def tool(fn):
    """Register ``fn`` as an MCP tool.

    Every call is serialised per session, heavy tools run off the event loop, the
    after-operation auto-save runs, and the result is made JSON-safe (NaN/Inf -> null).
    """
    offload = fn.__name__ in OFFLOADED_TOOLS

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        session_id = kwargs.get("session_id")
        lock = session_lock(session_id)
        async with lock if lock is not None else contextlib.nullcontext():
            if offload:
                result = await run_in_worker(fn, args, kwargs)
            else:
                result = await fn(*args, **kwargs)
            await _auto_save_after(session_id)
        return to_json_safe(result)

    return mcp.tool(wrapper, annotations=tool_annotations(fn.__name__))


# Import our models
from . import __version__
from .models import get_session_manager
from .settings import load_settings
from .utils.concurrency import run_in_worker, session_lock
from .utils.serialization import to_json_safe

# ============================================================================
# HEALTH AND INFO TOOLS
# ============================================================================


@tool
async def health_check(ctx: Context) -> dict[str, Any]:
    """Check the health status of the CSV Editor."""
    session_manager = get_session_manager()

    try:
        active_sessions = len(session_manager.sessions)

        logger.info("Health check performed successfully")

        return {
            "success": True,
            "status": "healthy",
            "version": __version__,
            "active_sessions": active_sessions,
            "max_sessions": session_manager.max_sessions,
            "session_ttl_minutes": session_manager.ttl_minutes,
        }
    except Exception as e:
        logger.error(f"Health check failed: {e!s}")
        return {"success": False, "status": "error", "error": str(e)}


@tool
async def get_server_info(ctx: Context) -> dict[str, Any]:
    """Get information about the CSV Editor capabilities."""
    logger.info("Server information requested")

    return {
        "name": "CSV Editor",
        "version": __version__,
        "description": "A comprehensive MCP server for CSV file operations and data analysis",
        "capabilities": {
            "data_io": [
                "load_csv",
                "load_file",
                "load_csv_from_url",
                "load_csv_from_content",
                "export_csv",
                "multiple_export_formats",
            ],
            "data_manipulation": [
                "filter_rows",
                "sort_data",
                "select_columns",
                "rename_columns",
                "add_column",
                "remove_columns",
                "change_column_type",
                "fill_missing_values",
                "remove_duplicates",
            ],
            "data_analysis": [
                "get_statistics",
                "correlation_matrix",
                "group_by_aggregate",
                "value_counts",
                "detect_outliers",
                "profile_data",
            ],
            "data_validation": ["validate_schema", "check_data_quality", "find_anomalies"],
            "session_management": ["multi_session_support", "session_isolation", "auto_cleanup"],
        },
        "supported_formats": ["csv", "tsv", "json", "excel", "parquet", "html", "markdown"],
        "loadable_formats": ["csv", "tsv", "excel", "parquet", "json", "jsonl"],
        "max_file_size_mb": load_settings().max_file_size_mb,
        "session_timeout_minutes": load_settings().session_timeout_minutes,
    }


# ============================================================================
# DATA I/O TOOLS
# ============================================================================

from .tools.io_operations import close_session as _close_session
from .tools.io_operations import export_csv as _export_csv
from .tools.io_operations import get_session_info as _get_session_info
from .tools.io_operations import list_sessions as _list_sessions
from .tools.io_operations import load_csv as _load_csv
from .tools.io_operations import load_csv_from_content as _load_csv_from_content
from .tools.io_operations import load_csv_from_url as _load_csv_from_url
from .tools.io_operations import load_file as _load_file


# Register I/O tools with decorators
@tool
async def load_csv(
    file_path: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    session_id: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV file into a session."""
    return await _load_csv(file_path, encoding, delimiter, session_id, ctx=ctx)


@tool
async def load_file(
    file_path: str,
    format: str | None = None,
    sheet_name: str | int | None = None,
    encoding: str = "utf-8",
    session_id: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV, TSV, Excel (.xlsx), Parquet, JSON or JSON Lines file (auto-detected
    from the extension, or set `format`). For Excel, choose the sheet with `sheet_name`."""
    return await _load_file(file_path, format, sheet_name, encoding, session_id, ctx=ctx)


@tool
async def load_csv_from_url(
    url: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    session_id: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV file from a URL."""
    return await _load_csv_from_url(url, encoding, delimiter, session_id, ctx)


@tool
async def load_csv_from_content(
    content: str,
    delimiter: str = ",",
    session_id: str | None = None,
    has_header: bool = True,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load CSV data from string content."""
    return await _load_csv_from_content(content, delimiter, session_id, has_header, ctx)


@tool
async def export_csv(
    session_id: str,
    file_path: str | None = None,
    format: str = "csv",
    encoding: str = "utf-8",
    index: bool = False,
    ctx: Context = None,
) -> dict[str, Any]:
    """Export session data to various formats."""
    from .models import ExportFormat

    format_enum = ExportFormat(format)
    return await _export_csv(session_id, file_path, format_enum, encoding, index, ctx)


@tool
async def get_session_info(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Get information about a specific session."""
    return await _get_session_info(session_id, ctx)


@tool
async def list_sessions(ctx: Context = None) -> dict[str, Any]:
    """List all active sessions."""
    return await _list_sessions(ctx)


@tool
async def close_session(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Close and clean up a session."""
    return await _close_session(session_id, ctx)


# ============================================================================
# DATA TRANSFORMATION TOOLS
# ============================================================================

from .tools.transformations import add_column as _add_column
from .tools.transformations import change_column_type as _change_column_type
from .tools.transformations import fill_missing_values as _fill_missing_values
from .tools.transformations import filter_rows as _filter_rows
from .tools.transformations import remove_columns as _remove_columns
from .tools.transformations import remove_duplicates as _remove_duplicates
from .tools.transformations import rename_columns as _rename_columns
from .tools.transformations import select_columns as _select_columns
from .tools.transformations import sort_data as _sort_data
from .tools.transformations import update_column as _update_column


@tool
async def filter_rows(
    session_id: str, conditions: list[dict[str, Any]], mode: str = "and", ctx: Context = None
) -> dict[str, Any]:
    """Filter rows based on conditions."""
    return await _filter_rows(session_id, conditions, mode, ctx)


@tool
async def sort_data(session_id: str, columns: list[Any], ctx: Context = None) -> dict[str, Any]:
    """Sort data by columns."""
    return await _sort_data(session_id, columns, ctx)


@tool
async def select_columns(
    session_id: str, columns: list[str], ctx: Context = None
) -> dict[str, Any]:
    """Select specific columns from the dataframe."""
    return await _select_columns(session_id, columns, ctx)


@tool
async def rename_columns(
    session_id: str, mapping: dict[str, str], ctx: Context = None
) -> dict[str, Any]:
    """Rename columns in the dataframe."""
    return await _rename_columns(session_id, mapping, ctx)


@tool
async def add_column(
    session_id: str, name: str, value: Any = None, formula: str | None = None, ctx: Context = None
) -> dict[str, Any]:
    """Add a new column to the dataframe."""
    return await _add_column(session_id, name, value, formula, ctx)


@tool
async def remove_columns(
    session_id: str, columns: list[str], ctx: Context = None
) -> dict[str, Any]:
    """Remove columns from the dataframe."""
    return await _remove_columns(session_id, columns, ctx)


@tool
async def change_column_type(
    session_id: str, column: str, dtype: str, errors: str = "coerce", ctx: Context = None
) -> dict[str, Any]:
    """Change the data type of a column."""
    return await _change_column_type(session_id, column, dtype, errors, ctx)


@tool
async def fill_missing_values(
    session_id: str,
    strategy: str = "drop",
    value: Any = None,
    columns: list[str] | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Fill or remove missing values."""
    return await _fill_missing_values(session_id, strategy, value, columns, ctx)


@tool
async def remove_duplicates(
    session_id: str, subset: list[str] | None = None, keep: str = "first", ctx: Context = None
) -> dict[str, Any]:
    """Remove duplicate rows."""
    return await _remove_duplicates(session_id, subset, keep, ctx)


@tool
async def update_column(
    session_id: str,
    column: str,
    operation: str,
    value: Any | None = None,
    pattern: str | None = None,
    replacement: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Update values in a specific column with simple operations like replace, extract, split, etc."""
    return await _update_column(session_id, column, operation, value, pattern, replacement, ctx)


# ============================================================================
# DATA ANALYTICS TOOLS
# ============================================================================

from .tools.analytics import detect_outliers as _detect_outliers
from .tools.analytics import get_column_statistics as _get_column_statistics
from .tools.analytics import get_correlation_matrix as _get_correlation_matrix
from .tools.analytics import get_statistics as _get_statistics
from .tools.analytics import get_value_counts as _get_value_counts
from .tools.analytics import group_by_aggregate as _group_by_aggregate
from .tools.analytics import profile_data as _profile_data


@tool
async def get_statistics(
    session_id: str,
    columns: list[str] | None = None,
    include_percentiles: bool = True,
    ctx: Context = None,
) -> dict[str, Any]:
    """Get statistical summary of numerical columns."""
    return await _get_statistics(session_id, columns, include_percentiles, ctx)


@tool
async def get_column_statistics(
    session_id: str, column: str, ctx: Context = None
) -> dict[str, Any]:
    """Get detailed statistics for a specific column."""
    return await _get_column_statistics(session_id, column, ctx)


@tool
async def get_correlation_matrix(
    session_id: str,
    method: str = "pearson",
    columns: list[str] | None = None,
    min_correlation: float | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Calculate correlation matrix for numeric columns."""
    return await _get_correlation_matrix(session_id, method, columns, min_correlation, ctx)


@tool
async def group_by_aggregate(
    session_id: str, group_by: list[str], aggregations: dict[str, Any], ctx: Context = None
) -> dict[str, Any]:
    """Group data and apply aggregation functions."""
    return await _group_by_aggregate(session_id, group_by, aggregations, ctx)


@tool
async def get_value_counts(
    session_id: str,
    column: str,
    normalize: bool = False,
    sort: bool = True,
    ascending: bool = False,
    top_n: int | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Get value counts for a column."""
    return await _get_value_counts(session_id, column, normalize, sort, ascending, top_n, ctx)


@tool
async def detect_outliers(
    session_id: str,
    columns: list[str] | None = None,
    method: str = "iqr",
    threshold: float = 1.5,
    ctx: Context = None,
) -> dict[str, Any]:
    """Detect outliers in numeric columns."""
    return await _detect_outliers(session_id, columns, method, threshold, ctx)


@tool
async def profile_data(
    session_id: str,
    include_correlations: bool = True,
    include_outliers: bool = True,
    ctx: Context = None,
) -> dict[str, Any]:
    """Generate comprehensive data profile."""
    return await _profile_data(session_id, include_correlations, include_outliers, ctx)


# ============================================================================
# DATA VALIDATION TOOLS
# ============================================================================

from .tools.validation import check_data_quality as _check_data_quality
from .tools.validation import find_anomalies as _find_anomalies
from .tools.validation import validate_schema as _validate_schema


@tool
async def validate_schema(
    session_id: str, schema: dict[str, dict[str, Any]], ctx: Context = None
) -> dict[str, Any]:
    """Validate data against a schema definition."""
    return await _validate_schema(session_id, schema, ctx)


@tool
async def check_data_quality(
    session_id: str, rules: list[dict[str, Any]] | None = None, ctx: Context = None
) -> dict[str, Any]:
    """Check data quality based on predefined or custom rules."""
    return await _check_data_quality(session_id, rules, ctx)


@tool
async def find_anomalies(
    session_id: str,
    columns: list[str] | None = None,
    sensitivity: float = 0.95,
    methods: list[str] | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Find anomalies in the data using multiple detection methods."""
    return await _find_anomalies(session_id, columns, sensitivity, methods, ctx)


# ============================================================================
# AUTO-SAVE TOOLS
# ============================================================================

from .tools.auto_save_operations import configure_auto_save as _configure_auto_save
from .tools.auto_save_operations import disable_auto_save as _disable_auto_save
from .tools.auto_save_operations import get_auto_save_status as _get_auto_save_status
from .tools.auto_save_operations import trigger_manual_save as _trigger_manual_save


@tool
async def configure_auto_save(
    session_id: str,
    enabled: bool = True,
    mode: str = "after_operation",
    strategy: str = "backup",
    interval_seconds: int | None = None,
    max_backups: int | None = None,
    backup_dir: str | None = None,
    custom_path: str | None = None,
    format: str = "csv",
    encoding: str = "utf-8",
    ctx: Context = None,
) -> dict[str, Any]:
    """Configure auto-save settings for a session."""
    return await _configure_auto_save(
        session_id,
        enabled,
        mode,
        strategy,
        interval_seconds,
        max_backups,
        backup_dir,
        custom_path,
        format,
        encoding,
        ctx,
    )


@tool
async def disable_auto_save(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Disable auto-save for a session."""
    return await _disable_auto_save(session_id, ctx)


@tool
async def get_auto_save_status(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Get auto-save status for a session."""
    return await _get_auto_save_status(session_id, ctx)


@tool
async def trigger_manual_save(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Manually trigger a save for a session."""
    return await _trigger_manual_save(session_id, ctx)


# ============================================================================
# HISTORY OPERATIONS
# ============================================================================

from .tools.history_operations import clear_history as _clear_history
from .tools.history_operations import export_history as _export_history
from .tools.history_operations import get_operation_history as _get_operation_history
from .tools.history_operations import redo_operation as _redo_operation
from .tools.history_operations import restore_to_operation as _restore_to_operation
from .tools.history_operations import undo_operation as _undo_operation


@tool
async def undo(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Undo the last operation in a session."""
    return await _undo_operation(session_id, ctx)


@tool
async def redo(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Redo a previously undone operation."""
    return await _redo_operation(session_id, ctx)


@tool
async def get_history(
    session_id: str, limit: int | None = None, ctx: Context = None
) -> dict[str, Any]:
    """Get operation history for a session."""
    return await _get_operation_history(session_id, limit, ctx)


@tool
async def restore_to_operation(
    session_id: str, operation_id: str, ctx: Context = None
) -> dict[str, Any]:
    """Restore session data to a specific operation point."""
    return await _restore_to_operation(session_id, operation_id, ctx)


@tool
async def clear_history(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Clear all operation history for a session."""
    return await _clear_history(session_id, ctx)


@tool
async def export_history(
    session_id: str, file_path: str, format: str = "json", ctx: Context = None
) -> dict[str, Any]:
    """Export operation history to a file."""
    return await _export_history(session_id, file_path, format, ctx)


# ============================================================================
# RESOURCES
# ============================================================================


@mcp.resource("csv://{session_id}/data")
async def get_csv_data(session_id: str) -> dict[str, Any]:
    """Get current CSV data from a session."""
    session_manager = get_session_manager()
    session = session_manager.get_session(session_id)

    if not session or session.df is None:
        return {"error": "Session not found or no data loaded"}

    return {
        "session_id": session_id,
        "data": session.df.to_dict("records"),
        "shape": session.df.shape,
    }


@mcp.resource("csv://{session_id}/schema")
async def get_csv_schema(session_id: str) -> dict[str, Any]:
    """Get CSV schema information."""
    session_manager = get_session_manager()
    session = session_manager.get_session(session_id)

    if not session or session.df is None:
        return {"error": "Session not found or no data loaded"}

    return {
        "session_id": session_id,
        "columns": session.df.columns.tolist(),
        "dtypes": {col: str(dtype) for col, dtype in session.df.dtypes.items()},
        "shape": session.df.shape,
    }


@mcp.resource("sessions://active")
async def list_active_sessions() -> list[dict[str, Any]]:
    """List all active CSV sessions."""
    session_manager = get_session_manager()
    sessions = session_manager.list_sessions()
    return [s.dict() for s in sessions]


# ============================================================================
# PROMPTS
# ============================================================================


@mcp.prompt
def analyze_csv_prompt(session_id: str, analysis_type: str = "summary") -> str:
    """Generate a prompt to analyze CSV data."""
    return f"""Please analyze the CSV data in session {session_id}.
    
Analysis type: {analysis_type}

Provide insights about:
1. Data quality and completeness
2. Statistical patterns
3. Potential issues or anomalies
4. Recommended transformations or cleanups
"""


@mcp.prompt
def data_cleaning_prompt(session_id: str) -> str:
    """Generate a prompt for data cleaning suggestions."""
    return f"""Review the data in session {session_id} and suggest cleaning operations.

Consider:
- Missing values and how to handle them
- Duplicate rows
- Data type conversions needed
- Outliers that may need attention
- Column naming conventions
"""


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================


def main(argv: list[str] | None = None):
    """Main entry point for the server."""
    import argparse

    parser = argparse.ArgumentParser(description="CSV Editor")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="Transport method (stdio for local clients, http for Streamable HTTP remote)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host for HTTP transport (default 127.0.0.1; use 0.0.0.0 only behind auth)",
    )
    parser.add_argument("--port", type=int, default=8000, help="Port for HTTP transport")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )

    args = parser.parse_args(argv)

    # Set logging level
    logging.getLogger().setLevel(getattr(logging, args.log_level))

    logger.info(f"Starting CSV Editor with {args.transport} transport")

    # Run the server
    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
