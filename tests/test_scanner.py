import os
import stat
import time

from conftest import make_venv

from venv_deleter.scanner import find_venvs


def venv_paths(result):
    return {e.venv_path for e in result.entries}


def test_finds_venvs_at_any_depth(project_tree):
    result = find_venvs(project_tree)
    assert venv_paths(result) == {
        project_tree / "proj-old" / ".venv",
        project_tree / "proj-new" / ".venv",
        project_tree / "proj-nested" / "subpkg" / ".venv",
    }
    assert result.skipped_count == 0
    assert result.cancelled is False


def test_cutoff_excludes_young_projects_and_counts_them(project_tree):
    cutoff = time.time() - 180 * 86400
    result = find_venvs(project_tree, cutoff=cutoff)
    assert venv_paths(result) == {project_tree / "proj-old" / ".venv"}
    assert result.skipped_count == 2


def test_entry_carries_project_and_venv_paths(project_tree):
    result = find_venvs(project_tree)
    entry = next(e for e in result.entries if e.project_path.name == "proj-old")
    assert entry.venv_path == project_tree / "proj-old" / ".venv"
    assert entry.project_path == project_tree / "proj-old"


def test_venv_inside_venv_is_not_double_counted(tmp_path):
    outer = tmp_path / "proj" / ".venv"
    make_venv(outer)
    inner = outer / "lib" / ".venv"
    inner.mkdir()
    (inner / "x.py").write_text("x")
    result = find_venvs(tmp_path)
    assert venv_paths(result) == {outer}


def test_sizes_are_positive_and_nonzero(project_tree):
    result = find_venvs(project_tree)
    assert all(e.size_bytes > 0 for e in result.entries)


def test_project_mtime_reflects_folder_date(project_tree):
    result = find_venvs(project_tree)
    old = next(e for e in result.entries if e.project_path.name == "proj-old")
    assert old.project_mtime < time.time() - 399 * 86400
    new = next(e for e in result.entries if e.project_path.name == "proj-new")
    assert new.project_mtime > time.time() - 60


def test_progress_callback_reports_visits(project_tree):
    visited = []
    find_venvs(project_tree, on_progress=lambda d: visited.append(d))
    assert len(visited) > 0
    assert str(project_tree) in str(visited[0])


def test_unreadable_dir_does_not_crash(project_tree):
    locked = project_tree / "proj-locked"
    make_venv(locked / ".venv")
    locked.chmod(stat.S_IRUSR)  # no execute → cannot list contents
    try:
        result = find_venvs(project_tree)
    finally:
        locked.chmod(stat.S_IRWXU)
    assert project_tree / "proj-locked" / ".venv" in venv_paths(result)


def test_pruned_dirs_are_not_descended(tmp_path):
    node_modules = tmp_path / "proj" / "node_modules" / ".venv"
    node_modules.mkdir(parents=True)
    git_dir = tmp_path / "proj" / ".git" / ".venv"
    git_dir.mkdir(parents=True)
    real = tmp_path / "proj" / ".venv"
    make_venv(real)
    result = find_venvs(tmp_path)
    assert venv_paths(result) == {real}


def test_node_modules_recorded_when_it_is_a_target(tmp_path):
    nm = tmp_path / "proj" / "node_modules"
    nm.mkdir(parents=True)
    (nm / "pkg").mkdir()
    (nm / "pkg" / "index.js").write_text("x" * 500)
    result_default = find_venvs(tmp_path)
    assert venv_paths(result_default) == set()
    result_targeted = find_venvs(tmp_path, targets=frozenset({".venv", "node_modules"}))
    assert venv_paths(result_targeted) == {nm}


def test_cancel_stops_scan_early(tmp_path):
    for i in range(20):
        make_venv(tmp_path / f"proj{i}" / ".venv")
    calls = []

    def cancel_after_three() -> bool:
        calls.append(1)
        return len(calls) > 3

    result = find_venvs(tmp_path, should_cancel=cancel_after_three)
    assert result.cancelled is True
    assert len(result.entries) < 20
