"""JSON-safety helpers for tool results.

FastMCP 4 rejects tool results containing non-finite floats (NaN, Infinity) because
JSON cannot represent them. pandas produces these routinely (missing values,
kurtosis of tiny samples, correlations of constant columns), so every tool result
is passed through :func:`to_json_safe`, which maps them to ``None`` (JSON ``null``) —
the same thing FastMCP 3 did implicitly.
"""

import math
from typing import Any

import numpy as np
import pandas as pd


def preview_records(df: pd.DataFrame, rows: int) -> list[dict[str, Any]]:
    """First ``rows`` rows as records: a bounded sample for tool results."""
    return df.head(rows).to_dict("records")


def to_json_safe(value: Any) -> Any:
    """Recursively replace NaN/Infinity/NA/NaT with None and unwrap numpy scalars."""
    if isinstance(value, dict):
        return {k: to_json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [to_json_safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return [to_json_safe(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is pd.NA or value is pd.NaT:
        return None
    return value
