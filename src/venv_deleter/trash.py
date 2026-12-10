from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import send2trash


@dataclass(frozen=True)
class TrashResult:
    succeeded: list[Path] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)


def delete(paths: list[Path], on_each: Callable[[Path], None] | None = None) -> TrashResult:
    """Move each path to the OS Trash, continuing past failures."""
    succeeded: list[Path] = []
    failed: list[tuple[Path, str]] = []
    for path in paths:
        if on_each is not None:
            on_each(path)
        try:
            send2trash.send2trash(str(path))
        except Exception as exc:  # noqa: BLE001 - report any failure, keep going
            failed.append((path, str(exc)))
        else:
            succeeded.append(path)
    return TrashResult(succeeded=succeeded, failed=failed)
