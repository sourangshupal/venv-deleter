from __future__ import annotations

from collections.abc import Iterable

from venv_deleter.models import VenvEntry


def older_than(entries: Iterable[VenvEntry], cutoff: float) -> list[VenvEntry]:
    """Entries whose project folder was last modified before cutoff (epoch seconds)."""
    return [e for e in entries if e.project_mtime < cutoff]
