"""Runtime configuration for CSV Editor.

Every filesystem location and access policy the server uses is configurable through
environment variables with the ``CSV_EDITOR_`` prefix (case-insensitive). Relative
paths are resolved against the server's working directory at the moment of use.

=====================================  ======================  =====================================
Variable                               Default                 Purpose
=====================================  ======================  =====================================
``CSV_EDITOR_ALLOWED_DIRS``            working directory       Dirs the server may read/write
                                                               (``os.pathsep``-separated)
``CSV_EDITOR_ALLOW_PRIVATE_URLS``      ``false``               Allow URL loads from internal hosts
``CSV_EDITOR_CSV_HISTORY_DIR``         ``.csv_history``        Persisted operation history
``CSV_EDITOR_BACKUP_DIR``              ``.csv_backups``        Auto-save backups and fallback saves
``CSV_EDITOR_EXPORT_DIR``              system temp directory   Exports with no explicit ``file_path``
``CSV_EDITOR_PREVIEW_ROWS``            ``5``                   Rows of sample data in load results
``CSV_EDITOR_MAX_RESULT_ROWS``         ``1000``                Max rows any tool returns inline
``CSV_EDITOR_AUTO_SAVE``               ``false``               Auto-save new sessions after each edit
``CSV_EDITOR_AUTO_SAVE_STRATEGY``      ``backup``              backup | versioned | overwrite | custom
``CSV_EDITOR_MAX_FILE_SIZE_MB``        ``1024``                Max size of a loaded file or download
                                                               (legacy alias: ``CSV_MAX_FILE_SIZE``)
``CSV_EDITOR_SESSION_TIMEOUT_MINUTES`` ``60``                  Idle time before a session expires
                                                               (legacy alias: ``CSV_SESSION_TIMEOUT``)
``CSV_EDITOR_MAX_SESSIONS``            ``100``                 Concurrent sessions (oldest evicted)
``CSV_EDITOR_MAX_HISTORY``             ``100``                 Undo steps kept per session
``CSV_EDITOR_HISTORY_MEMORY_MB``       ``512``                 Snapshot memory per session; oldest
                                                               undo steps are dropped beyond it
=====================================  ======================  =====================================
"""

import tempfile
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CSVSettings(BaseSettings):
    """Configuration settings for CSV Editor (read from ``CSV_EDITOR_*`` env vars)."""

    allowed_dirs: str = ""
    allow_private_urls: bool = False
    csv_history_dir: str = ".csv_history"
    backup_dir: str = ".csv_backups"
    export_dir: str = ""
    preview_rows: int = Field(default=5, ge=0)
    max_result_rows: int = Field(default=1000, ge=1)
    auto_save: bool = False
    auto_save_strategy: Literal["backup", "versioned", "overwrite", "custom"] = "backup"
    max_file_size_mb: int = Field(
        default=1024,
        ge=1,
        validation_alias=AliasChoices("CSV_EDITOR_MAX_FILE_SIZE_MB", "CSV_MAX_FILE_SIZE"),
    )
    session_timeout_minutes: int = Field(
        default=60,
        ge=1,
        validation_alias=AliasChoices("CSV_EDITOR_SESSION_TIMEOUT_MINUTES", "CSV_SESSION_TIMEOUT"),
    )
    max_sessions: int = Field(default=100, ge=1)
    max_history: int = Field(default=100, ge=1)
    history_memory_mb: int = Field(default=512, ge=1)

    model_config = SettingsConfigDict(
        env_prefix="CSV_EDITOR_", case_sensitive=False, populate_by_name=True
    )

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    def resolved_export_dir(self) -> Path:
        return (
            Path(self.export_dir).expanduser() if self.export_dir else Path(tempfile.gettempdir())
        )


def load_settings() -> CSVSettings:
    """Read settings fresh from the environment (cheap; changes apply immediately)."""
    return CSVSettings()
