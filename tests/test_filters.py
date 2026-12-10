import time

from conftest import make_venv

from venv_deleter.filters import older_than
from venv_deleter.scanner import find_venvs


def test_cutoff_selects_only_old_projects(project_tree):
    entries = find_venvs(project_tree).entries
    cutoff = time.time() - 180 * 86400
    old = older_than(entries, cutoff)
    assert {e.project_path.name for e in old} == {"proj-old"}


def test_cutoff_zero_selects_everything(project_tree):
    entries = find_venvs(project_tree).entries
    assert len(older_than(entries, time.time())) == len(entries)
