import os
import time

import pytest


def make_venv(path, files=("bin/python", "lib/site-packages/pkg.py")) -> None:
    path.mkdir(parents=True)
    for rel in files:
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("# fake\n")
    # A venv needs some size; write ~2KB so sizes are non-trivially > 0.
    (path / "lib" / "site-packages" / "big.py").write_text("x" * 2048)


@pytest.fixture
def project_tree(tmp_path):
    """~/Downloads-like tree:
    proj-old/            (mtime 400 days ago)  .venv/
    proj-new/            (mtime 10 days ago)   .venv/
    proj-nested/subpkg/  .venv/                (nested project at depth 2)
    proj-none/                                 (no venv)
    """
    old = tmp_path / "proj-old"
    make_venv(old / ".venv")
    new = tmp_path / "proj-new"
    make_venv(new / ".venv")
    nested = tmp_path / "proj-nested" / "subpkg"
    make_venv(nested / ".venv")
    plain = tmp_path / "proj-none"
    plain.mkdir()
    (plain / "main.py").write_text("print('hi')\n")

    now = time.time()
    old_mtime = now - 400 * 86400
    os.utime(old, (old_mtime, old_mtime))
    return tmp_path
