"""I/O operations tools for CSV Editor MCP Server."""

import logging
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from fastmcp import Context

from ..models import ExportFormat, OperationResult, OperationType, get_session_manager
from ..settings import load_settings
from ..utils.serialization import preview_records
from ..utils.security import AccessDeniedError, resolve_allowed_path
from ..utils.validators import validate_file_path, validate_url

logger = logging.getLogger(__name__)


async def load_csv(
    file_path: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    session_id: str | None = None,
    header: int | None = 0,
    na_values: list[str] | None = None,
    parse_dates: list[str] | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV file into a session.

    Args:
        file_path: Path to the CSV file
        encoding: File encoding (default: utf-8)
        delimiter: Column delimiter (default: comma)
        session_id: Optional existing session ID to use
        header: Row number to use as header (default: 0)
        na_values: Additional strings to recognize as NA/NaN
        parse_dates: Columns to parse as dates
        ctx: FastMCP context

    Returns:
        Operation result with session ID and data info
    """
    try:
        # Validate file path
        is_valid, validated_path = validate_file_path(file_path)
        if not is_valid:
            return OperationResult(
                success=False, message=f"Invalid file path: {validated_path}", error=validated_path
            ).model_dump()

        logger.info(f"Loading CSV file: {validated_path}")
        if ctx:
            await ctx.report_progress(0.1, 1.0, "Validating file...")

        # Get or create session
        session_manager = get_session_manager()
        session = session_manager.get_or_create_session(session_id)

        if ctx:
            await ctx.report_progress(0.3, 1.0, "Reading file...")

        # Read CSV with pandas
        read_params = {
            "filepath_or_buffer": validated_path,
            "encoding": encoding,
            "delimiter": delimiter,
            "header": header,
        }

        if na_values:
            read_params["na_values"] = na_values
        if parse_dates:
            read_params["parse_dates"] = parse_dates

        df = pd.read_csv(**read_params)

        if ctx:
            await ctx.report_progress(0.8, 1.0, "Processing data...")

        # Load into session
        session.load_data(df, validated_path)

        logger.info(f"Loaded {len(df)} rows and {len(df.columns)} columns")
        if ctx:
            await ctx.report_progress(1.0, 1.0, "Complete!")

        return OperationResult(
            success=True,
            message="Successfully loaded CSV file",
            session_id=session.session_id,
            rows_affected=len(df),
            columns_affected=df.columns.tolist(),
            data={
                "shape": df.shape,
                "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
                "memory_usage_mb": df.memory_usage(deep=True).sum() / (1024 * 1024),
                "preview": preview_records(df, load_settings().preview_rows),
                "preview_rows": min(len(df), load_settings().preview_rows),
            },
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to load CSV: {e!s}")
        return OperationResult(
            success=False, message="Failed to load CSV file", error=str(e)
        ).model_dump()


MAX_REDIRECTS = 5


async def _fetch_url_bytes(url: str) -> bytes:
    """GET ``url``, validating the target of every redirect, with a size cap."""
    max_bytes = load_settings().max_file_size_bytes  # same cap as local files
    async with httpx.AsyncClient(follow_redirects=False, timeout=60.0) as client:
        for _ in range(MAX_REDIRECTS + 1):
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = str(response.url.join(response.headers["location"]))
                    is_valid, message = validate_url(url)
                    if not is_valid:
                        raise ValueError(f"Redirect blocked: {message}")
                    continue
                response.raise_for_status()
                chunks, total = [], 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError(
                            f"Download too large. Maximum size: {max_bytes // (1024 * 1024)} MB"
                        )
                    chunks.append(chunk)
                return b"".join(chunks)
    raise ValueError(f"Too many redirects (>{MAX_REDIRECTS})")


# load_file: extension -> format. `format=` overrides detection.
FILE_FORMATS = {
    ".csv": "csv", ".txt": "csv", ".dat": "csv", ".tsv": "tsv",
    ".xlsx": "excel", ".xlsm": "excel",
    ".parquet": "parquet", ".pq": "parquet",
    ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl",
}  # fmt: skip


def _read_file(path: str, fmt: str, sheet_name: str | int | None, encoding: str) -> pd.DataFrame:
    if fmt == "csv":
        return pd.read_csv(path, encoding=encoding)
    if fmt == "tsv":
        return pd.read_csv(path, sep="	", encoding=encoding)
    if fmt == "excel":
        # openpyxl parses the workbook XML with defusedxml (a dependency) when present
        return pd.read_excel(
            path, sheet_name=0 if sheet_name is None else sheet_name, engine="openpyxl"
        )
    if fmt == "parquet":
        return pd.read_parquet(path)
    if fmt == "json":
        return pd.read_json(path, encoding=encoding)
    if fmt == "jsonl":
        return pd.read_json(path, lines=True, encoding=encoding)
    raise ValueError(f"Unsupported format {fmt!r}. Supported: {sorted(set(FILE_FORMATS.values()))}")


async def load_file(
    file_path: str,
    format: str | None = None,
    sheet_name: str | int | None = None,
    encoding: str = "utf-8",
    session_id: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV, TSV, Excel (.xlsx), Parquet, JSON or JSON Lines file into a session.

    Args:
        file_path: Path to the file (must be inside CSV_EDITOR_ALLOWED_DIRS)
        format: Override detection: csv, tsv, excel, parquet, json, jsonl
        sheet_name: Excel sheet name or 0-based index (default: first sheet)
        encoding: Text encoding for csv/tsv/json
        session_id: Optional existing session ID to use
        ctx: FastMCP context
    """
    try:
        is_valid, validated_path = validate_file_path(file_path, extensions=tuple(FILE_FORMATS))
        if not is_valid:
            return OperationResult(
                success=False, message=f"Invalid file path: {validated_path}", error=validated_path
            ).model_dump()

        fmt = (format or FILE_FORMATS[Path(validated_path).suffix.lower()]).lower()
        if ctx:
            await ctx.report_progress(0.3, 1.0, f"Reading {fmt} file...")
        df = _read_file(validated_path, fmt, sheet_name, encoding)
        if isinstance(df, dict):  # sheet_name=None-like selections return all sheets
            return OperationResult(
                success=False, message="Select a single sheet", error="Pass one sheet_name"
            ).model_dump()

        session = get_session_manager().get_or_create_session(session_id)
        session.load_data(df, validated_path)
        logger.info(f"Loaded {fmt} file {validated_path}: {df.shape}")
        if ctx:
            await ctx.report_progress(1.0, 1.0, "Complete!")

        preview_rows = load_settings().preview_rows
        return OperationResult(
            success=True,
            message=f"Successfully loaded {fmt} file",
            session_id=session.session_id,
            rows_affected=len(df),
            columns_affected=[str(c) for c in df.columns],
            data={
                "format": fmt,
                "shape": df.shape,
                "dtypes": {str(col): str(dtype) for col, dtype in df.dtypes.items()},
                "preview": preview_records(df, preview_rows),
                "preview_rows": min(len(df), preview_rows),
            },
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to load file: {e!s}")
        return OperationResult(
            success=False, message="Failed to load file", error=str(e)
        ).model_dump()


async def load_csv_from_url(
    url: str,
    encoding: str = "utf-8",
    delimiter: str = ",",
    session_id: str | None = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load a CSV file from a URL.

    Args:
        url: URL of the CSV file
        encoding: File encoding
        delimiter: Column delimiter
        session_id: Optional existing session ID
        ctx: FastMCP context

    Returns:
        Operation result with session ID and data info
    """
    try:
        # Validate URL
        is_valid, validated_url = validate_url(url)
        if not is_valid:
            return OperationResult(
                success=False, message=f"Invalid URL: {validated_url}", error=validated_url
            ).model_dump()

        logger.info(f"Loading CSV from URL: {url}")
        if ctx:
            await ctx.report_progress(0.1, 1.0, "Downloading file...")

        # Download ourselves so every redirect hop is re-checked against the URL policy
        # (pandas/urllib would follow redirects to internal hosts unchecked).
        content = await _fetch_url_bytes(url)
        df = pd.read_csv(BytesIO(content), encoding=encoding, delimiter=delimiter)

        if ctx:
            await ctx.report_progress(0.8, 1.0, "Processing data...")

        # Get or create session
        session_manager = get_session_manager()
        session = session_manager.get_or_create_session(session_id)
        session.load_data(df, url)

        logger.info(f"Loaded {len(df)} rows and {len(df.columns)} columns")
        if ctx:
            await ctx.report_progress(1.0, 1.0, "Complete!")

        return OperationResult(
            success=True,
            message="Successfully loaded CSV from URL",
            session_id=session.session_id,
            rows_affected=len(df),
            columns_affected=df.columns.tolist(),
            data={
                "shape": df.shape,
                "source_url": url,
                "preview": preview_records(df, load_settings().preview_rows),
            },
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to load CSV from URL: {e!s}")
        return OperationResult(
            success=False, message="Failed to load CSV from URL", error=str(e)
        ).model_dump()


async def load_csv_from_content(
    content: str,
    delimiter: str = ",",
    session_id: str | None = None,
    has_header: bool = True,
    ctx: Context = None,
) -> dict[str, Any]:
    """Load CSV data from a string content.

    Args:
        content: CSV content as string
        delimiter: Column delimiter
        session_id: Optional existing session ID
        has_header: Whether first row is header
        ctx: FastMCP context

    Returns:
        Operation result with session ID and data info
    """
    try:
        logger.info("Loading CSV from content string")

        # Parse CSV from string
        from io import StringIO

        df = pd.read_csv(StringIO(content), delimiter=delimiter, header=0 if has_header else None)

        # Get or create session
        session_manager = get_session_manager()
        session = session_manager.get_or_create_session(session_id)
        session.load_data(df, None)

        logger.info(f"Loaded {len(df)} rows and {len(df.columns)} columns")

        return OperationResult(
            success=True,
            message="Successfully loaded CSV from content",
            session_id=session.session_id,
            rows_affected=len(df),
            columns_affected=df.columns.tolist(),
            data={"shape": df.shape, "preview": preview_records(df, load_settings().preview_rows)},
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to parse CSV content: {e!s}")
        return OperationResult(
            success=False, message="Failed to parse CSV content", error=str(e)
        ).model_dump()


async def export_csv(
    session_id: str,
    file_path: str | None = None,
    format: ExportFormat = ExportFormat.CSV,
    encoding: str = "utf-8",
    index: bool = False,
    ctx: Context = None,
) -> dict[str, Any]:
    """Export session data to various formats.

    Args:
        session_id: Session ID to export
        file_path: Optional output file path (auto-generated if not provided)
        format: Export format (csv, tsv, json, excel, parquet, html, markdown)
        encoding: Output encoding
        index: Whether to include index in output
        ctx: FastMCP context

    Returns:
        Operation result with file path
    """
    try:
        # Get session
        session_manager = get_session_manager()
        session = session_manager.get_session(session_id)

        if not session or session.df is None:
            return OperationResult(
                success=False,
                message="Session not found or no data loaded",
                error="Invalid session ID",
            ).model_dump()

        logger.info(f"Exporting data in {format.value} format")
        if ctx:
            await ctx.report_progress(0.1, 1.0, "Preparing export...")

        # Generate file path if not provided
        if not file_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"export_{session_id[:8]}_{timestamp}"

            # Determine extension based on format
            extensions = {
                ExportFormat.CSV: ".csv",
                ExportFormat.TSV: ".tsv",
                ExportFormat.JSON: ".json",
                ExportFormat.EXCEL: ".xlsx",
                ExportFormat.PARQUET: ".parquet",
                ExportFormat.HTML: ".html",
                ExportFormat.MARKDOWN: ".md",
            }

            # Operator-configured location (CSV_EDITOR_EXPORT_DIR), default: system temp dir
            export_dir = load_settings().resolved_export_dir()
            export_dir.mkdir(parents=True, exist_ok=True)
            file_path = export_dir / (filename + extensions[format])
        else:
            # Security: caller-supplied destinations must be inside an allowed directory
            try:
                file_path = resolve_allowed_path(file_path)
            except AccessDeniedError as e:
                return OperationResult(
                    success=False, message="Export path not allowed", error=str(e)
                ).model_dump()

        file_path = Path(file_path)
        df = session.df

        if ctx:
            await ctx.report_progress(0.5, 1.0, f"Writing {format.value} file...")

        # Export based on format
        if format == ExportFormat.CSV:
            df.to_csv(file_path, encoding=encoding, index=index)
        elif format == ExportFormat.TSV:
            df.to_csv(file_path, sep="\t", encoding=encoding, index=index)
        elif format == ExportFormat.JSON:
            df.to_json(file_path, orient="records", indent=2)
        elif format == ExportFormat.EXCEL:
            df.to_excel(file_path, index=index, engine="openpyxl")
        elif format == ExportFormat.PARQUET:
            df.to_parquet(file_path, index=index)
        elif format == ExportFormat.HTML:
            df.to_html(file_path, index=index)
        elif format == ExportFormat.MARKDOWN:
            df.to_markdown(file_path, index=index)
        else:
            return OperationResult(
                success=False,
                message=f"Unsupported format: {format}",
                error="Invalid export format",
            ).model_dump()

        # Record operation
        session.record_operation(
            OperationType.EXPORT, {"format": format.value, "file_path": str(file_path)}
        )

        logger.info(f"Exported to {file_path}")
        if ctx:
            await ctx.report_progress(1.0, 1.0, "Export complete!")

        return OperationResult(
            success=True,
            message=f"Successfully exported data to {format.value}",
            session_id=session_id,
            data={
                "file_path": str(file_path),
                "format": format.value,
                "rows_exported": len(df),
                "file_size_bytes": file_path.stat().st_size,
            },
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to export data: {e!s}")
        return OperationResult(
            success=False, message="Failed to export data", error=str(e)
        ).model_dump()


async def get_session_info(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Get information about a specific session.

    Args:
        session_id: Session ID
        ctx: FastMCP context

    Returns:
        Session information
    """
    try:
        session_manager = get_session_manager()
        session = session_manager.get_session(session_id)

        if not session:
            return OperationResult(
                success=False, message="Session not found", error="Invalid session ID"
            ).model_dump()

        logger.info(f"Retrieved info for session {session_id}")

        info = session.get_info()
        return OperationResult(
            success=True,
            message="Session info retrieved",
            session_id=session_id,
            data=info.model_dump(),
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to get session info: {e!s}")
        return OperationResult(
            success=False, message="Failed to get session info", error=str(e)
        ).model_dump()


async def list_sessions(ctx: Context = None) -> dict[str, Any]:
    """List all active sessions.

    Args:
        ctx: FastMCP context

    Returns:
        List of active sessions
    """
    try:
        session_manager = get_session_manager()
        sessions = session_manager.list_sessions()

        logger.info(f"Found {len(sessions)} active sessions")

        return {
            "success": True,
            "message": f"Found {len(sessions)} active sessions",
            "sessions": [s.model_dump() for s in sessions],
        }

    except Exception as e:
        logger.error(f"Failed to list sessions: {e!s}")
        return {"success": False, "message": "Failed to list sessions", "error": str(e)}


async def close_session(session_id: str, ctx: Context = None) -> dict[str, Any]:
    """Close and clean up a session.

    Args:
        session_id: Session ID to close
        ctx: FastMCP context

    Returns:
        Operation result
    """
    try:
        session_manager = get_session_manager()
        removed = await session_manager.remove_session(session_id)

        if not removed:
            return OperationResult(
                success=False, message="Session not found", error="Invalid session ID"
            ).model_dump()

        logger.info(f"Closed session {session_id}")

        return OperationResult(
            success=True, message=f"Session {session_id} closed successfully", session_id=session_id
        ).model_dump()

    except Exception as e:
        logger.error(f"Failed to close session: {e!s}")
        return OperationResult(
            success=False, message="Failed to close session", error=str(e)
        ).model_dump()
