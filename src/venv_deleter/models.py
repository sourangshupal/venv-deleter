from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VenvEntry:
    venv_path: Path
    project_path: Path
    size_bytes: int
    project_mtime: float
    venv_mtime: float
