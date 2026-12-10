from __future__ import annotations

import os
from pathlib import Path


def dir_size(path: Path) -> int:
    """Total size of all files under path, in bytes. Symlinks counted at
    link size; unreadable entries skipped. Missing path → 0."""
    total = 0
    try:
        with os.scandir(path) as it:
            entries = list(it)
    except OSError:
        return 0
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                total += dir_size(Path(entry.path))
            else:
                total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total
