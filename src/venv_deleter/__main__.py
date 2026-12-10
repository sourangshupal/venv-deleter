from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from venv_deleter.models import VenvEntry
from venv_deleter.scanner import ScanResult
from venv_deleter.trash import TrashResult
from venv_deleter.ui.workers import ScanWorker, TrashWorker

COL_CHECK, COL_PROJECT, COL_VENV, COL_SIZE, COL_PROJMT, COL_VENVMT, COL_AGE = range(7)
HEADERS = ["", "Project", "Path", "Size", "Project modified", "Folder modified", "Age"]


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def fmt_date(mtime: float) -> str:
    return datetime.fromtimestamp(mtime).strftime("%Y-%m-%d") if mtime else "?"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("venv-deleter")
        self.resize(1050, 620)
        self._scan_worker: ScanWorker | None = None
        self._trash_worker: TrashWorker | None = None
        self._populating = False
        self._scanned_count = 0
        self._scanned_total = 0
        self._skipped_count = 0
        self._freed_total = 0
        self._cutoff_days = 180
        self._cancel_event = threading.Event()
        self._settings = QSettings("SourangshuPal", "venv-deleter")

        central = QWidget()
        layout = QVBoxLayout(central)

        top = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("Choose the parent folder containing your projects…")
        self.dir_edit.setReadOnly(True)
        browse = QPushButton("Choose Folder…")
        browse.clicked.connect(self._choose_folder)
        top.addWidget(self.dir_edit, stretch=1)
        top.addWidget(browse)
        layout.addLayout(top)

        controls = QHBoxLayout()
        self.scan_button = QPushButton("1. Scan")
        self.scan_button.clicked.connect(self._on_scan_button)
        controls.addWidget(self.scan_button)
        controls.addWidget(QLabel("older than"))
        self.cutoff_spin = QSpinBox()
        self.cutoff_spin.setRange(1, 3650)
        self.cutoff_spin.setValue(180)
        self.cutoff_spin.setSuffix(" days")
        controls.addWidget(self.cutoff_spin)
        controls.addWidget(QLabel("also:"))
        self.node_modules_check = QCheckBox("node_modules")
        controls.addWidget(self.node_modules_check)
        self.tox_check = QCheckBox(".tox")
        controls.addWidget(self.tox_check)
        controls.addSpacing(12)
        controls.addWidget(QLabel("2. Select:"))
        self.select_all_button = QPushButton("All")
        self.select_all_button.clicked.connect(self._select_all)
        controls.addWidget(self.select_all_button)
        clear_button = QPushButton("None")
        clear_button.clicked.connect(self._clear_selection)
        controls.addWidget(clear_button)
        controls.addStretch(1)
        controls.addWidget(QLabel("3."))
        self.trash_button = QPushButton("Move Selected to Trash…")
        self.trash_button.clicked.connect(self._start_trash)
        controls.addWidget(self.trash_button)
        layout.addLayout(controls)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_context_menu)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_VENV, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_PROJECT, QHeaderView.ResizeToContents)
        layout.addWidget(self.table, stretch=1)

        bottom = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        bottom.addWidget(self.progress, stretch=1)
        self.summary = QLabel("No scan yet.")
        bottom.addWidget(self.summary)
        layout.addLayout(bottom)

        self.setCentralWidget(central)
        self._restore_settings()
        self._update_trash_button()

    def _restore_settings(self) -> None:
        last_dir = self._settings.value("last_dir", "", type=str)
        if last_dir and Path(last_dir).is_dir():
            self.dir_edit.setText(last_dir)
        self.cutoff_spin.setValue(self._settings.value("cutoff_days", 180, type=int))
        self.node_modules_check.setChecked(
            self._settings.value("clean_node_modules", False, type=bool)
        )
        self.tox_check.setChecked(self._settings.value("clean_tox", False, type=bool))

    def _save_settings(self) -> None:
        self._settings.setValue("last_dir", self.dir_edit.text())
        self._settings.setValue("cutoff_days", self.cutoff_spin.value())
        self._settings.setValue("clean_node_modules", self.node_modules_check.isChecked())
        self._settings.setValue("clean_tox", self.tox_check.isChecked())

    # --- folder picking & scanning ---

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose parent folder")
        if folder:
            self.dir_edit.setText(folder)

    def _on_scan_button(self) -> None:
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self.statusBar().showMessage("Stopping scan…")
        else:
            self._start_scan()

    def _start_scan(self) -> None:
        text = self.dir_edit.text().strip()
        if not text:
            QMessageBox.information(self, "No folder", "Choose a parent folder first.")
            return
        root = Path(text)
        if not root.is_dir():
            QMessageBox.warning(self, "Not a folder", f"'{root}' is not a directory.")
            return
        self._save_settings()
        self._set_busy(True, scanning=True)
        self._cutoff_days = self.cutoff_spin.value()
        cutoff = time.time() - self._cutoff_days * 86400
        targets = frozenset({".venv"})
        if self.node_modules_check.isChecked():
            targets = targets | {"node_modules"}
        if self.tox_check.isChecked():
            targets = targets | {".tox"}
        self._cancel_event = threading.Event()
        self._scan_worker = ScanWorker(root, cutoff, targets, self._cancel_event)
        self._scan_worker.progress.connect(
            lambda p: self.statusBar().showMessage(f"Scanning {p} …")
        )
        self._scan_worker.scan_finished.connect(self._on_scan_finished)
        self._scan_worker.start()

    def _on_scan_finished(self, result: ScanResult) -> None:
        self._set_busy(False, scanning=True)
        self._load_results(result.entries)
        self._scanned_count = len(result.entries)
        self._scanned_total = sum(e.size_bytes for e in result.entries)
        self._skipped_count = result.skipped_count
        self._refresh_totals()
        if result.cancelled:
            self.statusBar().showMessage("Scan stopped — showing partial results.", 5000)
        else:
            self.statusBar().showMessage("Scan complete.", 5000)

    def _load_results(self, entries: list[VenvEntry]) -> None:
        self._populating = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        now = time.time()
        for e in entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            age_days = int((now - e.project_mtime) // 86400) if e.project_mtime else 0

            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Unchecked)
            check.setData(Qt.UserRole, e)
            self.table.setItem(row, COL_CHECK, check)

            proj = QTableWidgetItem(str(e.project_path))
            proj.setData(Qt.UserRole, str(e.project_path))
            self.table.setItem(row, COL_PROJECT, proj)

            venv = QTableWidgetItem(str(e.venv_path))
            self.table.setItem(row, COL_VENV, venv)

            size = QTableWidgetItem(human_size(e.size_bytes))
            size.setData(Qt.UserRole, e.size_bytes)
            self.table.setItem(row, COL_SIZE, size)

            pm = QTableWidgetItem(fmt_date(e.project_mtime))
            pm.setData(Qt.UserRole, e.project_mtime)
            self.table.setItem(row, COL_PROJMT, pm)

            vm = QTableWidgetItem(fmt_date(e.venv_mtime))
            vm.setData(Qt.UserRole, e.venv_mtime)
            self.table.setItem(row, COL_VENVMT, vm)

            age = QTableWidgetItem(f"{age_days} d")
            age.setData(Qt.UserRole, age_days)
            self.table.setItem(row, COL_AGE, age)
        self.table.setSortingEnabled(True)
        self._populating = False
        self._refresh_totals()

    # --- selection helpers ---

    def _entries_for_rows(self) -> list[tuple[int, VenvEntry]]:
        out = []
        for row in range(self.table.rowCount()):
            check = self.table.item(row, COL_CHECK)
            entry = check.data(Qt.UserRole)
            if entry is not None:
                out.append((row, entry))
        return out

    def _selected(self) -> list[tuple[int, VenvEntry]]:
        return [
            (row, e)
            for row, e in self._entries_for_rows()
            if self.table.item(row, COL_CHECK).checkState() == Qt.Checked
        ]

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if not self._populating and item.column() == COL_CHECK:
            self._refresh_totals()

    def _refresh_totals(self) -> None:
        selected = self._selected()
        sel_total = sum(e.size_bytes for _, e in selected)
        if self._scanned_count or self._skipped_count:
            parts = [
                f"{self.table.rowCount()} folders older than {self._cutoff_days} days",
                f"{human_size(self._scanned_total)} on disk",
            ]
            if self._skipped_count:
                parts.append(f"{self._skipped_count} skipped (younger)")
        else:
            parts = ["No scan yet"]
        parts.append(f"{len(selected)} selected · {human_size(sel_total)}")
        if self._freed_total:
            parts.append(f"{human_size(self._freed_total)} moved to Trash")
        self.summary.setText(" · ".join(parts))
        self._update_trash_button()

    def _update_trash_button(self) -> None:
        busy = any(
            worker is not None and worker.isRunning()
            for worker in (self._scan_worker, self._trash_worker)
        )
        self.trash_button.setEnabled(not busy and self.table.rowCount() > 0)

    def _select_all(self) -> None:
        self._populating = True
        for row in range(self.table.rowCount()):
            self.table.item(row, COL_CHECK).setCheckState(Qt.Checked)
        self._populating = False
        self._refresh_totals()

    def _clear_selection(self) -> None:
        self._populating = True
        for row in range(self.table.rowCount()):
            self.table.item(row, COL_CHECK).setCheckState(Qt.Unchecked)
        self._populating = False
        self._refresh_totals()

    # --- trash flow ---

    def _start_trash(self) -> None:
        selected = self._selected()
        if not selected:
            QMessageBox.information(self, "Nothing selected", "Select at least one folder first.")
            return
        total = sum(e.size_bytes for _, e in selected)
        msg = QMessageBox(self)
        msg.setWindowTitle("Move to Trash?")
        msg.setText(
            f"Move {len(selected)} folders ({human_size(total)}) to the Trash?\n\n"
            "They stay recoverable in the Trash until you empty it."
        )
        msg.setDetailedText(
            "Folders that will be moved:\n\n"
            + "\n".join(str(e.venv_path) for _, e in selected)
        )
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        msg.setDefaultButton(QMessageBox.Cancel)
        if msg.exec() != QMessageBox.Yes:
            return
        paths = [e.venv_path for _, e in selected]
        self._set_busy(True)
        self._trash_worker = TrashWorker(paths)
        self._trash_worker.progressed.connect(
            lambda p: self.statusBar().showMessage(f"Moving {p} to Trash …")
        )
        self._trash_worker.trash_finished.connect(self._on_trash_finished)
        self._trash_worker.start()

    def _on_trash_finished(self, result: TrashResult) -> None:
        self._set_busy(False)
        succeeded = set(result.succeeded)
        freed = 0
        self._populating = True
        for row in range(self.table.rowCount() - 1, -1, -1):
            entry = self.table.item(row, COL_CHECK).data(Qt.UserRole)
            if entry.venv_path in succeeded:
                freed += entry.size_bytes
                self.table.removeRow(row)
        self._populating = False
        self._freed_total += freed
        self._refresh_totals()
        self.statusBar().showMessage("Done.", 5000)

        if result.failed:
            details = "\n".join(f"{p}: {msg}" for p, msg in result.failed)
            QMessageBox.warning(
                self,
                "Moved with failures",
                f"Moved {len(result.succeeded)} to the Trash.\n"
                f"{len(result.failed)} failed:\n\n{details}",
            )
        else:
            QMessageBox.information(
                self,
                "Done",
                f"Moved {len(result.succeeded)} folders to the Trash.",
            )

    # --- misc ---

    def _set_busy(self, busy: bool, scanning: bool = False) -> None:
        if scanning:
            # While scanning, the scan button becomes the Stop button.
            self.scan_button.setEnabled(True)
            self.scan_button.setText("Stop" if busy else "1. Scan")
            if not busy:
                self._scan_worker = None
        else:
            self.scan_button.setEnabled(not busy)
            self.scan_button.setText("1. Scan")
        self.progress.setVisible(busy)
        self._update_trash_button()

    def _table_context_menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
        entry = self.table.item(row, COL_CHECK).data(Qt.UserRole)
        if entry is None:
            return
        menu = QMenu(self)
        action_reveal = menu.addAction("Show Project in Finder")
        action_terminal = menu.addAction("Open Project in Terminal")
        chosen = menu.exec(QCursor.pos())
        if chosen == action_reveal:
            subprocess.Popen(["open", "-R", str(entry.project_path)])
        elif chosen == action_terminal:
            subprocess.Popen(["open", "-a", "Terminal", str(entry.project_path)])


def main() -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("venv-deleter")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
