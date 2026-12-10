from venv_deleter.sizing import dir_size


def test_dir_size_sums_file_contents(tmp_path):
    d = tmp_path / "data"
    (d / "sub").mkdir(parents=True)
    (d / "a.bin").write_bytes(b"x" * 100)
    (d / "sub" / "b.bin").write_bytes(b"y" * 250)
    assert dir_size(d) == 350


def test_dir_size_missing_path_returns_zero(tmp_path):
    assert dir_size(tmp_path / "nope") == 0
