# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Docs
- **The docs site builds again.** The Docusaurus build failed on about 40 broken links to API pages and tutorials that were never written. `scripts/gen_api_docs.py` now generates the API reference (one page per category, with each tool's description, behaviour hints and parameters) from the live tool definitions, and `tests/test_api_docs.py` fails if it goes stale. Added an Examples page.
- Removed `examples/test_default_autosave.py`, which asserted the pre-2.2.0 default that auto-save is on.

## [2.6.0] - 2026-12-08

### Fixed
- **Undo, redo and restore are exact.** A data snapshot was only taken every 5 operations, and undo restored the nearest earlier snapshot. Undo therefore silently reverted several changes at once, and redo could land on the wrong state. Every data change is now snapshotted. Undo, redo and `restore_to_operation` either return the exact state or refuse and change nothing.
- **Undo reverts the last data change.** Read-only calls (statistics, profiling, validation) no longer create undo entries, so undoing after a `get_statistics` call no longer does nothing.
- **`find_anomalies` crashed on any column with missing values** ("Boolean index has wrong length"): z-scores computed on non-null values were used to index every row.
- Removed the deprecated custom `event_loop` fixture from the tests, which broke pytest-asyncio before 1.0.

### Added
- `CSV_EDITOR_MAX_HISTORY` (default 100) and `CSV_EDITOR_HISTORY_MEMORY_MB` (default 512): undo depth and per-session snapshot memory. When a limit is reached, the oldest steps are dropped.
- `tests/test_all_tools.py` calls all 40 tools end to end and fails if a new tool has no coverage. It found the two bugs above.
- CI job `pytest-lowest-deps` runs the suite on the lowest allowed versions (pandas 2.2.3, numpy 2.1.3, FastMCP 4.2.7); the main matrix runs the newest (pandas 3.x). Both are supported.

### Changed
- Test extra requires `pytest-asyncio>=1.0`.

## [2.5.0] - 2026-12-08

### Added
- **`load_file` tool:** loads CSV, TSV, Excel (`.xlsx`/`.xlsm`, choose the sheet with `sheet_name`), Parquet, JSON and JSON Lines into a session. The format is detected from the extension, with a `format=` override. It uses the same sandbox and size limits as `load_csv`.
- **MCP tool annotations on all 40 tools:** `readOnlyHint` on analysis, validation and status tools; `destructiveHint` on tools that drop data, replace the DataFrame, overwrite files or clear history; `idempotentHint` where repeated calls change nothing more; `openWorldHint` only on `load_csv_from_url`.
- `defusedxml` dependency, so openpyxl refuses XML entity-expansion ("billion laughs") payloads in workbooks. A regression test confirms it.

## [2.4.0] - 2026-12-08

### Changed
- **Heavy tools no longer block the server.** The 25 data tools (load, export, transformations, analytics, validation) run on worker threads. A slow `profile_data` on a large file no longer stalls every other request; `health_check` stays instant. Tools that use auto-save or undo/redo stay on the event loop.
- **Calls are serialised per session.** Concurrent requests on the same session take turns, so they can't change one DataFrame at the same time. Different sessions run in parallel.
- **Logging moved server-side.** Status and error messages go to the server log instead of the MCP client-logging channel, which the 2026-07-28 MCP spec deprecated (SEP-2577). Progress notifications are kept and forwarded from the worker threads. Tool results still carry success and error details.

### Fixed
- Creating sessions is now thread-safe.
- Removed two unused variables flagged by ruff.

## [2.3.0] - 2026-12-08

### Fixed
- **`CSV_MAX_FILE_SIZE` and `CSV_SESSION_TIMEOUT` now take effect.** They were documented and shown by `get_server_info`, but the code always used 1 GB and 60 minutes. Their canonical names are now `CSV_EDITOR_MAX_FILE_SIZE_MB` and `CSV_EDITOR_SESSION_TIMEOUT_MINUTES`; the old names still work. The size limit applies to local files and URL downloads.
- Replaced the deprecated `datetime.utcnow()` with timezone-aware UTC timestamps. Naive timestamps in history files from older versions are read as UTC.
- Test suite: every `remove_session` call is awaited, and the suite runs clean under `-W error::DeprecationWarning`.

### Added
- `CSV_EDITOR_MAX_SESSIONS` (default 100).

### Docs
- Replaced the environment-variable tables in `MCP_CONFIG.md` and the docs site. They listed variables that never existed (`CSV_CHUNK_SIZE`, `CSV_AUTO_SAVE`, `CSV_MAX_SESSIONS`, `CSV_LOG_LEVEL`, `CSV_TEMP_DIR`, `CSV_ENABLE_PROFILING`, `CSV_CACHE_SIZE`) and inconsistent units.

## [2.2.0] - 2026-12-08

### Changed (behaviour)
- **Auto-save is off by default** (it was on, using the overwrite strategy). When enabled, the default strategy is `backup`, so the source file is never overwritten unless `strategy="overwrite"` is chosen. Previously, `trigger_manual_save` on a new session replaced the loaded file. The old behaviour can be restored with `CSV_EDITOR_AUTO_SAVE=true` and `CSV_EDITOR_AUTO_SAVE_STRATEGY=overwrite`.
- **`load_csv` returns a bounded preview** (`CSV_EDITOR_PREVIEW_ROWS`, default 5) instead of every row, which could exhaust the client's context on large files. The other loaders use the same setting.
- **`group_by_aggregate` caps inline rows** at `CSV_EDITOR_MAX_RESULT_ROWS` (default 1000), with a `truncated` flag. The full result stays in the session.

### Fixed
- The `after_operation` and `hybrid` auto-save modes never ran, because no tool called the trigger. The server now runs it after every tool call, and only operations that change data mark the session as needing a save.

## [2.1.1] - 2026-12-08

### Changed
- **The PyPI distribution is now named `csv-editor-mcp`.** PyPI won't accept `csv-editor` because it is too similar to the existing `csveditor` project. Install with `pip install csv-editor-mcp` or `uvx csv-editor-mcp`. The `csv-editor` command and the `csv_editor` import are unchanged, and a `csv-editor-mcp` command alias was added.
- Release pipeline (#7): `publish.yml` now has a build job plus separate `publish-testpypi` and `publish-pypi` jobs that run in named environments (`testpypi` and `pypi`), so trusted publishing has an explicit environment claim.
- Replaced the misnamed "Publish to GitHub Packages" workflow, which actually uploaded to PyPI, with `release-assets.yml`. It attaches the built wheel and sdist to each GitHub Release.

## [2.1.0] - 2026-12-08

Security release. All users should upgrade.

### Security
- **Arbitrary file write closed.** `export_csv`, `export_history` and auto-save (`custom_path`, `backup_dir`, and the save itself) now only write inside the allowed directories. Before, a caller (for example, a prompt-injected agent) could write anywhere the user could.
- **Read sandbox.** `load_csv` only reads inside the allowed directories. Paths are resolved, symlinks included, before the check, which replaces the old `..` substring test.
- **SSRF.** `load_csv_from_url` blocks hosts that resolve to loopback, private, link-local (including `169.254.169.254`), multicast or otherwise non-public addresses. Downloads use httpx with every redirect re-validated, and are capped at 1 GB.
- **Unsafe deserialization removed (#8).** History snapshots are written as Parquet and the history index as JSON. `pickle` is no longer used anywhere. Legacy `.pkl` files are ignored with a warning, and `HistoryStorage.PICKLE` falls back to JSON.
- **Formula sandbox.** `add_column(formula=...)` is checked against an AST whitelist before `DataFrame.eval`: column names, literals, arithmetic, comparison and boolean operators, plus a fixed set of math functions.
- **HTTP transport binds `127.0.0.1` by default** (was `0.0.0.0`). The server has no authentication.
- A session loaded from a URL can no longer become an auto-save overwrite target.

### Added
- `CSV_EDITOR_ALLOWED_DIRS` and `CSV_EDITOR_ALLOW_PRIVATE_URLS` settings.
- `CSV_EDITOR_BACKUP_DIR` and `CSV_EDITOR_EXPORT_DIR` settings. All file locations are now configurable and collected in `csv_editor/settings.py`. Auto-save fallback files go to the backup directory instead of the working directory.
- `tests/test_security.py` (path, SSRF, formula and pickle regression tests) and `tests/test_mcp_client.py` (end-to-end tests through a real FastMCP client).

### Changed
- `fastmcp`: `>=3.2,<4` → `>=4.2.7,<5`.
- Tool results are passed through a JSON-safety step that turns NaN, Infinity, NA and NaT into `null`, because FastMCP 4 rejects non-finite floats.
- `requirements.txt` now matches the `pyproject.toml` dependency floors.
- `health_check` and `get_server_info` report the package `__version__`.

### Fixed
- `ctx.report_progress` was called with the message as the `total` argument. Under FastMCP 4 this made `load_csv`, `export_csv` and other tools fail.
- `CSVSession.record_operation` crashed when given a plain string operation type.
- Fixed the pre-existing test failures: `remove_session` is now awaited, the auto-save default is asserted correctly, and `tests/test_integration.py` now runs under pytest.

### Upgrade notes
- **Set `CSV_EDITOR_ALLOWED_DIRS`** if your MCP client starts the server from a directory other than your data folder. Without it, loads and exports outside the working directory are refused.
- History saved by earlier versions in pickle format is not loaded.

## [2.0.0] - 2026-04-20

### BREAKING CHANGES
- **Python floor raised to 3.11.** Users on Python 3.8, 3.9, or 3.10 must upgrade. Users who pinned `csv-editor>=1,<2` are unaffected.
- **`--transport sse` CLI option removed.** Use `--transport http` (Streamable HTTP) for remote deployments. This aligns with the MCP 2025-11-25 spec and FastMCP 3 guidance that SSE is "backward compatibility only, shouldn't be used in new projects."
- **FastMCP dependency bumped to `>=3.2,<4`.** Any code importing FastMCP APIs transitively may require updates per the [FastMCP 3 upgrade guide](https://gofastmcp.com/getting-started/upgrading/from-fastmcp-2).

### Added
- GitHub Actions `test.yml` workflow: pytest matrix on Python 3.11–3.14.
- `tests/test_server_boot.py` regression tests for server import, tool registry size, and CLI argument handling.
- Python 3.14 classifier and test coverage.
- Contributing guide: local virtualenv rebuild instructions.
- Design spec and implementation plan for the v2.0.0 migration under `specs/` and `plans/`.

### Changed
- Python floor: `>=3.10` → `>=3.11`.
- `fastmcp`: `>=2.11.3` → `>=3.2,<4` (resolved to 3.2.4).
- `pydantic`: `>=2.10.4` → `>=2.13`.
- `pydantic-settings`: `>=2.10.1` → `>=2.13`.
- `pyarrow`: `>=17.0.0` → `>=23`.
- `httpx`: `>=0.27.0` → `>=0.28`.
- `aiofiles`: `>=24.1.0` → `>=25`.
- `tabulate`: `>=0.9.0` → `>=0.10`.
- `black` target-version: `["py38", "py39", "py310", "py311", "py312", "py313"]` → `["py311", "py312", "py313"]` (black stable does not yet support `py314` as a target).
- `ruff` target-version: `py38` → `py311`.
- `mypy` python_version: `3.8` → `3.11`.
- Applied ruff `--fix` and `black` formatting across `src/` and `tests/` now that Python 3.11+ is the floor (large diff, no behavior change).
- Dockerfile base image pinned to `python:3.11-slim-bookworm`.
- `main()` signature: now accepts optional `argv: list[str] | None` for testability.
- README Python badge updated from `3.8+` to `3.11+`.

### Removed
- `--transport sse` CLI option.
- Python 3.8, 3.9, 3.10 classifier entries.

### Unchanged (deferred to follow-up release)
- `pandas>=2.2.3` and `numpy>=2.1.3`. Upgrading to pandas 3.0 (Copy-on-Write mandatory, Arrow-backed default string dtype) is deferred to a focused sub-project because the behavioral changes deserve dedicated test coverage.

## [1.0.1] - 2025-08-13

### Changed
- **Publishing strategy**: Switched to GitHub-based distribution due to PyPI naming conflicts
- **Installation method**: Primary installation now via `pip install git+https://github.com/santoshray02/csv-editor.git`
- **Package name**: Kept original `csv-editor` name

### Added
- Alternative publishing guide (ALTERNATIVE_PUBLISHING.md)
- GitHub Packages publishing workflow
- GitHub Releases automation
- Multiple installation methods for users

## [1.0.0] - 2025-08-13

### Added
- Initial release of CSV Editor MCP Server
- Core CSV operations: read, write, filter, transform
- Data validation and quality checks
- Statistical analysis and profiling capabilities
- Outlier detection and handling
- Support for multiple file formats (CSV, Excel, Parquet)
- Async operations for high performance
- Comprehensive error handling and logging
- FastMCP integration for seamless AI assistant integration
- Pandas-powered data manipulation
- Full test coverage with pytest
- Documentation with examples
- Type hints and mypy compatibility

### Features
- **File Operations**: Read/write CSV, Excel, Parquet files
- **Data Filtering**: Advanced filtering with multiple conditions
- **Data Transformation**: Column operations, data type conversions
- **Data Validation**: Schema validation, data quality checks
- **Statistical Analysis**: Descriptive statistics, correlation analysis
- **Outlier Detection**: Multiple algorithms (IQR, Z-score, Isolation Forest)
- **Data Profiling**: Comprehensive data profiling reports
- **Performance**: Optimized for large datasets with chunking support
- **AI Integration**: Seamless integration with Claude, ChatGPT, and other AI assistants

### Technical Details
- Python 3.10+ support
- Built with FastMCP framework
- Pandas and NumPy for data operations
- Pydantic for data validation
- Async/await support for non-blocking operations
- Comprehensive error handling
- Type-safe with mypy
- 100% test coverage

[2.0.0]: https://github.com/santoshray02/csv-editor/releases/tag/v2.0.0
[1.0.1]: https://github.com/santoshray02/csv-editor/releases/tag/v1.0.1
[1.0.0]: https://github.com/santoshray02/csv-editor/releases/tag/v1.0.0
