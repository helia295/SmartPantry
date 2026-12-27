from __future__ import annotations

from pathlib import Path
from typing import Any


def resolve_backend_path(path: Path) -> Path:
    project_root = Path(__file__).resolve().parents[1]
    return path if path.is_absolute() else project_root / path


def round_metric(value: Any, digits: int = 4) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None
