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
=====================================  ======================  =====================================
"""

import tempfile
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class CSVSettings(BaseSettings):
    """Configuration settings for CSV Editor (read from ``CSV_EDITOR_*`` env vars)."""

    allowed_dirs: str = ""
    allow_private_urls: bool = False
    csv_history_dir: str = ".csv_history"
    backup_dir: str = ".csv_backups"
    export_dir: str = ""

    model_config = SettingsConfigDict(env_prefix="CSV_EDITOR_", case_sensitive=False)

    def resolved_export_dir(self) -> Path:
        return (
            Path(self.export_dir).expanduser() if self.export_dir else Path(tempfile.gettempdir())
        )


def load_settings() -> CSVSettings:
    """Read settings fresh from the environment (cheap; changes apply immediately)."""
    return CSVSettings()
