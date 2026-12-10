from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from venv_deleter.scanner import DEFAULT_TARGETS, ScanResult, find_venvs
from venv_deleter.trash import TrashResult, delete


class ScanWorker(QThread):
    progress = Signal(str)
    scan_finished = Signal(object)  # ScanResult

    def __init__(
        self,
        root: Path,
        cutoff: float | None = None,
        targets: frozenset[str] = DEFAULT_TARGETS,
        cancel_event: threading.Event | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._root = root
        self._cutoff = cutoff
        self._targets = targets
        self._cancel_event = cancel_event or threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        result: ScanResult = find_venvs(
            self._root,
            on_progress=lambda p: self.progress.emit(str(p)),
            cutoff=self._cutoff,
            targets=self._targets,
            should_cancel=self._cancel_event.is_set,
        )
        self.scan_finished.emit(result)


class TrashWorker(QThread):
    progressed = Signal(str)
    trash_finished = Signal(object)

    def __init__(self, paths: list[Path], parent=None):
        super().__init__(parent)
        self._paths = paths

    def run(self) -> None:
        result: TrashResult = delete(
            self._paths, on_each=lambda p: self.progressed.emit(str(p))
        )
        self.trash_finished.emit(result)
