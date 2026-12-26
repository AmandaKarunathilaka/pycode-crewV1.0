import pytest

from pycode.core.context import SessionContext
from pycode.tools.file_tools import _edit_file, _list_files, _read_file, _search_code, _write_file


@pytest.fixture
def ctx(tmp_path):
    return SessionContext(workspace=tmp_path)


def test_write_then_read(ctx):
    assert _write_file(ctx, "app/calc.py", "def add(a, b):\n    return a + b\n").startswith("Created app/calc.py")
    assert "   1| def add(a, b):" in _read_file(ctx, "app/calc.py")


def test_write_rejects_non_python(ctx):
    assert "only Python files" in _write_file(ctx, "notes.txt", "hello")


def test_write_rejects_syntax_error(ctx):
    result = _write_file(ctx, "bad.py", "def broken(:\n")
    assert "SyntaxError" in result
    assert not (ctx.workspace / "bad.py").exists()


def test_write_blocks_outside_workspace(ctx):
    assert "outside the project folder" in _write_file(ctx, "../escape.py", "x = 1\n")


def test_edit_replaces_unique_text(ctx):
    _write_file(ctx, "m.py", "x = 1\ny = 2\n")
    assert _edit_file(ctx, "m.py", "y = 2", "y = 3").startswith("Edited m.py")
    assert (ctx.workspace / "m.py").read_text(encoding="utf-8") == "x = 1\ny = 3\n"


def test_edit_rejects_duplicate_text(ctx):
    _write_file(ctx, "m.py", "x = 1\nx = 1\n")
    assert "appears 2 times" in _edit_file(ctx, "m.py", "x = 1", "x = 2")


def test_edit_rejects_missing_text(ctx):
    _write_file(ctx, "m.py", "x = 1\n")
    assert "not found" in _edit_file(ctx, "m.py", "z = 9", "z = 0")


def test_read_slice_of_big_file(ctx):
    _write_file(ctx, "big.py", "".join(f"v{i} = {i}\n" for i in range(1, 101)))
    out = _read_file(ctx, "big.py", start_line=10, end_line=12)
    assert "  10| v10 = 10" in out
    assert "(lines 10-12 of 100)" in out
    assert "v13" not in out


def test_list_skips_venv(ctx):
    _write_file(ctx, "main.py", "x = 1\n")
    (ctx.workspace / ".venv").mkdir()
    (ctx.workspace / ".venv" / "hidden.py").write_text("x = 1\n")
    assert _list_files(ctx) == "main.py"


def test_search_finds_line(ctx):
    _write_file(ctx, "a.py", "def add(a, b):\n    return a + b\n")
    assert "a.py:1: def add(a, b):" in _search_code(ctx, "def add")