import pytest

from pycode.core.context import SessionContext


def test_resolve_path_inside_workspace(tmp_path):
    ctx = SessionContext(workspace=tmp_path)
    assert ctx.resolve_path("app/main.py") == tmp_path.resolve() / "app" / "main.py"


def test_resolve_path_blocks_parent_escape(tmp_path):
    ctx = SessionContext(workspace=tmp_path)
    with pytest.raises(PermissionError):
        ctx.resolve_path("../secret.py")


def test_resolve_path_blocks_absolute_path(tmp_path):
    ctx = SessionContext(workspace=tmp_path)
    with pytest.raises(PermissionError):
        ctx.resolve_path("C:/Windows/evil.py")


def test_workspace_must_exist(tmp_path):
    with pytest.raises(ValueError):
        SessionContext(workspace=tmp_path / "missing")


def test_relative_path_is_short(tmp_path):
    ctx = SessionContext(workspace=tmp_path)
    assert ctx.relative(tmp_path.resolve() / "app" / "main.py") == "app/main.py"