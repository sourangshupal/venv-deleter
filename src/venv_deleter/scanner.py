from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from venv_deleter.models import VenvEntry
from venv_deleter.sizing import dir_size

VENV_NAME = ".venv"

PRUNE_NAMES = frozenset(
    {
        "node_modules",
        ".git",
        ".hg",
        ".svn",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".idea",
        ".vscode",
        "__pycache__",
    }
)

DEFAULT_TARGETS = frozenset({VENV_NAME})


@dataclass(frozen=True)
class ScanResult:
    entries: list[VenvEntry] = field(default_factory=list)
    skipped_count: int = 0
    cancelled: bool = False


def _is_pruned(name: str) -> bool:
    return name in PRUNE_NAMES or name.startswith(".")


def find_venvs(
    root: Path,
    on_progress: Callable[[Path], None] | None = None,
    cutoff: float | None = None,
    targets: frozenset[str] = DEFAULT_TARGETS,
    should_cancel: Callable[[], bool] | None = None,
) -> ScanResult:
    """Recursively find cleanable directories under root.

    Records any directory whose name is in targets (default: just `.venv`).
    Does not descend into a recorded directory, never follows symlinks, and
    tolerates unreadable directories. on_progress is called with each
    directory visited (for UI progress reporting). If cutoff (epoch seconds)
    is given, only environments whose project folder was last modified before
    the cutoff are returned and sized; younger ones are counted in
    skipped_count. If should_cancel returns True, the walk stops early and
    the result is flagged cancelled.
    """
    root = Path(root)
    found: list[VenvEntry] = []
    skipped = 0
    stack = [root]
    while stack:
        if should_cancel is not None and should_cancel():
            return ScanResult(
                entries=sorted(found, key=lambda e: e.venv_path),
                skipped_count=skipped,
                cancelled=True,
            )
        current = stack.pop()
        if on_progress is not None:
            on_progress(current)
        try:
            with os.scandir(current) as it:
                children = sorted(it, key=lambda e: e.name)
        except OSError:
            continue
        for child in children:
            try:
                if not child.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            name = child.name
            if name in targets:
                entry = _make_entry(Path(child.path), cutoff)
                if entry is None:
                    skipped += 1
                else:
                    found.append(entry)
            elif not _is_pruned(name):
                stack.append(Path(child.path))
    return ScanResult(
        entries=sorted(found, key=lambda e: e.venv_path), skipped_count=skipped
    )


def _make_entry(venv_path: Path, cutoff: float | None) -> VenvEntry | None:
    project_path = venv_path.parent
    try:
        project_mtime = project_path.stat().st_mtime
    except OSError:
        project_mtime = 0.0
    if cutoff is not None and project_mtime >= cutoff:
        return None
    try:
        venv_mtime = venv_path.stat().st_mtime
    except OSError:
        venv_mtime = 0.0
    return VenvEntry(
        venv_path=venv_path,
        project_path=project_path,
        size_bytes=dir_size(venv_path),
        project_mtime=project_mtime,
        venv_mtime=venv_mtime,
    )
