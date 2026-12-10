from pathlib import Path

from venv_deleter import trash


class FakeTrashError(Exception):
    pass


def test_delete_moves_each_path(monkeypatch, tmp_path):
    moved = []
    monkeypatch.setattr(trash.send2trash, "send2trash", moved.append)
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    result = trash.delete([a, b])
    assert result.succeeded == [a, b]
    assert result.failed == []
    assert moved == [str(a), str(b)]


def test_delete_captures_failures_and_continues(monkeypatch, tmp_path):
    def boom(path):
        raise FakeTrashError("locked")

    monkeypatch.setattr(trash.send2trash, "send2trash", boom)
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    result = trash.delete([a, b])
    assert result.succeeded == []
    assert [(p, msg) for p, msg in result.failed] == [
        (a, "locked"),
        (b, "locked"),
    ]
