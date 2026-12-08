"""History management for CSV operations with persistence and undo/redo capabilities."""

import json
import logging
import os
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

import pandas as pd

from ..settings import load_settings

logger = logging.getLogger(__name__)


class HistoryStorage(str, Enum):
    """History storage strategies."""

    MEMORY = "memory"  # In-memory only (lost on session end)
    JSON = "json"  # Save as JSON file
    PICKLE = "pickle"  # Deprecated in 2.0.1: treated as JSON (pickle is unsafe to load)
    SQLITE = "sqlite"  # Save in SQLite database (future)


def _as_utc(ts: datetime) -> datetime:
    """History written before 2.3.0 stored naive UTC timestamps; make them aware."""
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts


class OperationHistory:
    """Represents a single operation in history."""

    def __init__(
        self,
        operation_id: str,
        operation_type: str,
        timestamp: datetime,
        details: dict[str, Any],
        data_snapshot: pd.DataFrame | None = None,
        metadata: dict[str, Any] | None = None,
    ):
        """Initialize operation history entry."""
        self.operation_id = operation_id
        self.operation_type = operation_type
        self.timestamp = timestamp
        self.details = details
        self.data_snapshot = data_snapshot
        self.metadata = metadata or {}

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "operation_id": self.operation_id,
            "operation_type": self.operation_type,
            "timestamp": self.timestamp.isoformat(),
            "details": self.details,
            "metadata": self.metadata,
            "has_snapshot": self.data_snapshot is not None,
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], data_snapshot: pd.DataFrame | None = None
    ) -> "OperationHistory":
        """Create from dictionary."""
        return cls(
            operation_id=data["operation_id"],
            operation_type=data["operation_type"],
            timestamp=_as_utc(datetime.fromisoformat(data["timestamp"])),
            details=data["details"],
            data_snapshot=data_snapshot,
            metadata=data.get("metadata", {}),
        )


class HistoryManager:
    """Manages operation history with persistence and undo/redo capabilities."""

    def __init__(
        self,
        session_id: str,
        storage_type: HistoryStorage = HistoryStorage.MEMORY,
        history_dir: str | None = None,
        max_history: int = 100,
        enable_snapshots: bool = True,
        snapshot_interval: int = 5,  # Take snapshot every N operations
    ):
        """Initialize history manager."""
        self.session_id = session_id
        if storage_type == HistoryStorage.PICKLE:
            logger.warning("HistoryStorage.PICKLE is deprecated and unsafe; using JSON instead")
            storage_type = HistoryStorage.JSON
        self.storage_type = storage_type
        self.history_dir = history_dir or load_settings().csv_history_dir
        self.max_history = max_history
        self.enable_snapshots = enable_snapshots
        self.snapshot_interval = snapshot_interval

        # History tracking
        self.history: list[OperationHistory] = []
        self.current_index = -1  # Points to current position in history
        self.redo_stack: list[OperationHistory] = []  # For redo functionality

        # Create history directory if needed
        if storage_type != HistoryStorage.MEMORY:
            Path(self.history_dir).mkdir(parents=True, exist_ok=True)
            self._load_history()

    def _get_history_file_path(self, extension: str = "json") -> str:
        """Get the path for history file."""
        return os.path.join(self.history_dir, f"history_{self.session_id}.{extension}")

    def _get_snapshot_file_path(self, operation_id: str) -> str:
        """Get the path for snapshot file."""
        snapshot_dir = os.path.join(self.history_dir, "snapshots", self.session_id)
        Path(snapshot_dir).mkdir(parents=True, exist_ok=True)
        return os.path.join(snapshot_dir, f"snapshot_{operation_id}.parquet")

    def _write_snapshot(self, entry: OperationHistory) -> None:
        """Persist a snapshot as Parquet (a data-only format; never pickle)."""
        snapshot_file = self._get_snapshot_file_path(entry.operation_id)
        if os.path.exists(snapshot_file):
            return  # snapshots are immutable once written
        try:
            entry.data_snapshot.to_parquet(snapshot_file, index=True)
        except Exception as e:
            # e.g. non-string column labels or mixed-type object columns. The snapshot
            # stays available in memory for this process; it just isn't persisted.
            logger.warning(f"Snapshot {entry.operation_id} not persisted: {e!s}")
            if os.path.exists(snapshot_file):
                os.remove(snapshot_file)

    def _read_snapshot(self, operation_id: str) -> pd.DataFrame | None:
        snapshot_file = self._get_snapshot_file_path(operation_id)
        if not os.path.exists(snapshot_file):
            return None
        try:
            return pd.read_parquet(snapshot_file)
        except Exception as e:
            logger.warning(f"Could not read snapshot {snapshot_file}: {e!s}")
            return None

    def _load_history(self):
        """Load history from persistent storage (JSON metadata + Parquet snapshots).

        Legacy pickle files from csv-editor < 2.0.1 are deliberately ignored: unpickling
        a file that anything else could have written is arbitrary code execution.
        """
        try:
            history_file = self._get_history_file_path("json")
            if os.path.exists(history_file):
                with open(history_file, encoding="utf-8") as f:
                    data = json.load(f)
                for entry in data.get("history", []):
                    snapshot = (
                        self._read_snapshot(entry["operation_id"])
                        if entry.get("has_snapshot")
                        else None
                    )
                    self.history.append(OperationHistory.from_dict(entry, snapshot))

                self.current_index = data.get("current_index", -1)
                logger.info(
                    f"Loaded {len(self.history)} history entries for session {self.session_id}"
                )

            if os.path.exists(self._get_history_file_path("pkl")):
                logger.warning(
                    "Ignoring legacy pickle history file for session %s (pickle loading "
                    "was removed in 2.0.1 for security).",
                    self.session_id,
                )

        except Exception as e:
            logger.error(f"Error loading history: {e!s}")

    def _save_history(self):
        """Save history to persistent storage."""
        try:
            history_file = self._get_history_file_path("json")
            data = {
                "session_id": self.session_id,
                "history": [h.to_dict() for h in self.history],
                "current_index": self.current_index,
                "timestamp": datetime.now(UTC).isoformat(),
            }

            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, default=str)

            for entry in self.history:
                if entry.data_snapshot is not None:
                    self._write_snapshot(entry)

            logger.debug(f"Saved {len(self.history)} history entries for session {self.session_id}")

        except Exception as e:
            logger.error(f"Error saving history: {e!s}")

    def add_operation(
        self,
        operation_type: str,
        details: dict[str, Any],
        current_data: pd.DataFrame | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Add a new operation to history."""
        # Clear redo stack when new operation is added
        self.redo_stack.clear()

        # Remove operations after current index (for undo/redo consistency)
        if self.current_index < len(self.history) - 1:
            self.history = self.history[: self.current_index + 1]

        # Generate operation ID
        operation_id = f"{self.session_id}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S_%f')}"

        # Determine if we should take a snapshot
        take_snapshot = (
            self.enable_snapshots
            and current_data is not None
            and (len(self.history) % self.snapshot_interval == 0 or len(self.history) == 0)
        )

        # Create operation entry
        operation = OperationHistory(
            operation_id=operation_id,
            operation_type=operation_type,
            timestamp=datetime.now(UTC),
            details=details,
            data_snapshot=current_data.copy() if take_snapshot else None,
            metadata=metadata,
        )

        # Add to history
        self.history.append(operation)
        self.current_index += 1

        # Trim history if exceeds max
        if len(self.history) > self.max_history:
            removed = self.history.pop(0)
            self.current_index -= 1

            # Clean up old snapshot file if exists
            if removed.data_snapshot is not None and self.storage_type != HistoryStorage.MEMORY:
                snapshot_file = self._get_snapshot_file_path(removed.operation_id)
                if os.path.exists(snapshot_file):
                    os.remove(snapshot_file)

        # Save to persistent storage
        if self.storage_type != HistoryStorage.MEMORY:
            self._save_history()

        logger.info(f"Added operation {operation_id}: {operation_type}")
        return operation_id

    def can_undo(self) -> bool:
        """Check if undo is possible."""
        return self.current_index >= 0

    def can_redo(self) -> bool:
        """Check if redo is possible."""
        return len(self.redo_stack) > 0

    def undo(self) -> tuple[OperationHistory | None, pd.DataFrame | None]:
        """Undo the last operation and return the previous state."""
        if not self.can_undo():
            return None, None

        # Move current operation to redo stack
        current_op = self.history[self.current_index]
        self.redo_stack.append(current_op)

        # Move index back
        self.current_index -= 1

        # Find the most recent snapshot before current position
        snapshot = None
        for i in range(self.current_index, -1, -1):
            if self.history[i].data_snapshot is not None:
                snapshot = self.history[i].data_snapshot.copy()
                break

        # Save state
        if self.storage_type != HistoryStorage.MEMORY:
            self._save_history()

        logger.info(f"Undid operation: {current_op.operation_type}")

        # Return the operation that was undone and the data to restore
        return current_op, snapshot

    def redo(self) -> tuple[OperationHistory | None, pd.DataFrame | None]:
        """Redo the previously undone operation."""
        if not self.can_redo():
            return None, None

        # Get operation from redo stack
        operation = self.redo_stack.pop()

        # Move index forward
        self.current_index += 1

        # Get the snapshot at this position if available
        snapshot = None
        if self.current_index < len(self.history):
            snapshot = self.history[self.current_index].data_snapshot
            if snapshot is not None:
                snapshot = snapshot.copy()

        # Save state
        if self.storage_type != HistoryStorage.MEMORY:
            self._save_history()

        logger.info(f"Redid operation: {operation.operation_type}")

        return operation, snapshot

    def get_history(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Get operation history."""
        history_list = []

        start = 0 if limit is None else max(0, len(self.history) - limit)

        for i, entry in enumerate(self.history[start:], start=start):
            history_dict = entry.to_dict()
            history_dict["index"] = i
            history_dict["is_current"] = i == self.current_index
            history_dict["can_restore"] = entry.data_snapshot is not None
            history_list.append(history_dict)

        return history_list

    def get_operation(self, operation_id: str) -> OperationHistory | None:
        """Get a specific operation by ID."""
        for entry in self.history:
            if entry.operation_id == operation_id:
                return entry
        return None

    def restore_to_operation(self, operation_id: str) -> pd.DataFrame | None:
        """Restore data to a specific operation point."""
        # Find the operation
        target_index = None
        for i, entry in enumerate(self.history):
            if entry.operation_id == operation_id:
                target_index = i
                break

        if target_index is None:
            logger.error(f"Operation {operation_id} not found")
            return None

        # Find the nearest snapshot at or before target
        snapshot = None
        for i in range(target_index, -1, -1):
            if self.history[i].data_snapshot is not None:
                snapshot = self.history[i].data_snapshot.copy()
                self.current_index = target_index

                # Clear redo stack since we're jumping to a specific point
                self.redo_stack.clear()

                # Save state
                if self.storage_type != HistoryStorage.MEMORY:
                    self._save_history()

                logger.info(f"Restored to operation {operation_id}")
                return snapshot

        logger.error(f"No snapshot available for operation {operation_id}")
        return None

    def clear_history(self):
        """Clear all history."""
        self.history.clear()
        self.redo_stack.clear()
        self.current_index = -1

        # Clean up files
        if self.storage_type != HistoryStorage.MEMORY:
            # Remove history file
            for ext in ["json", "pkl"]:
                history_file = self._get_history_file_path(ext)
                if os.path.exists(history_file):
                    os.remove(history_file)

            # Remove snapshot files
            snapshot_dir = os.path.join(self.history_dir, "snapshots", self.session_id)
            if os.path.exists(snapshot_dir):
                import shutil

                shutil.rmtree(snapshot_dir)

        logger.info(f"Cleared history for session {self.session_id}")

    def export_history(self, file_path: str, format: str = "json") -> bool:
        """Export history to a file."""
        try:
            if format == "json":
                data = {
                    "session_id": self.session_id,
                    "exported_at": datetime.now(UTC).isoformat(),
                    "total_operations": len(self.history),
                    "current_position": self.current_index,
                    "operations": self.get_history(),
                }

                with open(file_path, "w") as f:
                    json.dump(data, f, indent=2)

            elif format == "csv":
                # Export as CSV with operation details
                history_data = []
                for entry in self.history:
                    history_data.append(
                        {
                            "timestamp": entry.timestamp.isoformat(),
                            "operation_type": entry.operation_type,
                            "details": json.dumps(entry.details),
                            "has_snapshot": entry.data_snapshot is not None,
                        }
                    )

                df = pd.DataFrame(history_data)
                df.to_csv(file_path, index=False)

            logger.info(f"Exported history to {file_path}")
            return True

        except Exception as e:
            logger.error(f"Error exporting history: {e!s}")
            return False

    def get_statistics(self) -> dict[str, Any]:
        """Get history statistics."""
        if not self.history:
            return {
                "total_operations": 0,
                "operation_types": {},
                "first_operation": None,
                "last_operation": None,
                "snapshots_count": 0,
            }

        # Count operation types
        operation_types = {}
        snapshots_count = 0

        for entry in self.history:
            operation_types[entry.operation_type] = operation_types.get(entry.operation_type, 0) + 1
            if entry.data_snapshot is not None:
                snapshots_count += 1

        return {
            "total_operations": len(self.history),
            "current_position": self.current_index + 1,
            "can_undo": self.can_undo(),
            "can_redo": self.can_redo(),
            "redo_stack_size": len(self.redo_stack),
            "operation_types": operation_types,
            "first_operation": self.history[0].timestamp.isoformat() if self.history else None,
            "last_operation": self.history[-1].timestamp.isoformat() if self.history else None,
            "snapshots_count": snapshots_count,
            "storage_type": self.storage_type.value,
            "max_history": self.max_history,
        }
