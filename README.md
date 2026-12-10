# venv-deleter

Reclaim disk space from stale project dependencies — safely.

`venv-deleter` is a small desktop app that scans a folder full of projects
(e.g. `~/Downloads`), finds the dependency folders you haven't touched in
months — `.venv`, and optionally `node_modules` and `.tox` — and moves the
ones you approve to the system **Trash**. Nothing is permanently deleted:
everything stays recoverable until you empty the Trash.

Built with Python + PySide6 (Qt), packaged with [`uv`](https://docs.astral.sh/uv/).

## Features

- **Age-based scan** — set "older than N days" and only stale projects are
  found and sized; the summary shows total size on disk and how many were
  skipped for being too recent.
- **Multi-target** — clean `.venv`, `node_modules`, and `.tox` in one pass.
- **Sortable results table** — size, project modified date, folder modified
  date, age; select individually or with All / None.
- **Inspect before you delete** — right-click a row to reveal the project in
  Finder or open it in Terminal.
- **Safe by design** — a confirmation dialog lists every folder before
  anything moves; deletion goes through the OS Trash (`send2trash`), so it
  is always undoable; a running scan can be stopped at any time.
- **Remembers your settings** — last folder, cutoff, and targets persist
  between launches.

## Requirements

- macOS (the Finder/Terminal integrations are macOS-specific; the rest is
  cross-platform)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) — the only
  thing you need to install; it handles the Python version and all
  dependencies

## Quick start

```bash
git clone https://github.com/sourangshupal/venv-deleter.git
cd venv-deleter
uv run venv-deleter
```

`uv run` automatically creates the virtual environment, installs
dependencies (PySide6, send2trash), and launches the app.

## Using the app

1. **Scan.** Set *older than N days* (default 180), optionally tick
   `node_modules` / `.tox` under "also:", click **Choose Folder…**, then
   **1. Scan**. The scan button turns into **Stop** while scanning — click
   it to cancel and keep partial results.
2. **Inspect.** Right-click any row → *Show Project in Finder* or
   *Open Project in Terminal*.
3. **Select.** Step 2 buttons: **All**, **None**, or individual checkboxes.
   The status line shows how many folders and how much space is selected.
4. **Delete.** **3. Move Selected to Trash…** shows a confirmation with the
   count, size, and the full list of folders (click *Show Details*). Approve,
   and the folders land in your Trash.
5. **Free the space.** Empty your system Trash when you're confident. The
   status line keeps a running total of what you've moved there.

## License

The project is licensed under the [MIT License](LICENSE).

## Development

```bash
uv sync                 # install dependencies (including dev tools)
uv run pytest           # run the test suite
uv build                # build sdist/wheel into dist/
```

Project layout:

```
src/venv_deleter/
├── scanner.py    # directory walk: targets, pruning, cutoff, cancellation
├── sizing.py     # recursive directory sizing
├── filters.py    # age-filter helpers
├── trash.py      # send2trash wrapper (per-path error capture)
└── ui/           # PySide6 main window + QThread workers
tests/            # unit tests for the GUI-free core
```

## How it stays safe

- No deletion happens without an explicit confirmation listing the folders.
- Deleted folders go to the OS Trash, not `rm -rf` — restoring is always
  possible until the Trash is emptied.
- The scanner never descends into a folder it has already recorded, never
  follows symlinks, tolerates unreadable directories, and skips `.git` and
  other non-project trees.
