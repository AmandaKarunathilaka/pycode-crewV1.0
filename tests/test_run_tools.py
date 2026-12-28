import docker
import pytest

from pycode.core.context import SessionContext
from pycode.tools.run_tools import _run_lint, _run_python, _run_tests, trim_output


def _docker_running() -> bool:
    try:
        docker.from_env().ping()
        return True
    except Exception:
        return False


needs_docker = pytest.mark.skipif(not _docker_running(), reason="Docker Desktop is not running")


# ---------- trimming (no Docker needed) ----------

def test_trim_keeps_the_end():
    text = "\n".join(f"line {i}" for i in range(1, 101))
    out = trim_output(text, max_lines=40, max_chars=3000)
    assert out.startswith("[... 60 earlier lines hidden]")
    assert out.endswith("line 100")
    assert "line 60\n" not in out


def test_trim_respects_char_limit():
    out = trim_output("x" * 10_000, max_lines=40, max_chars=3000)
    assert len(out) <= 3000


def test_trim_empty_output():
    assert trim_output("   \n") == "(no output)"


# ---------- running in Docker ----------

@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    context = SessionContext(workspace=tmp_path_factory.mktemp("run_ws"))
    yield context
    if context.sandbox:
        context.sandbox.stop()


def _write(ctx, name, code):
    path = ctx.workspace / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")


@needs_docker
def test_run_python_ok_and_lazy_start(ctx):
    assert ctx.sandbox is None  # nothing started yet
    _write(ctx, "hello.py", "print('hello')\n")
    out = _run_python(ctx, "hello.py")
    assert "exit code 0" in out and "hello" in out
    assert ctx.sandbox is not None and ctx.sandbox.is_running


@needs_docker
def test_run_python_passes_args(ctx):
    _write(ctx, "echo_args.py", "import sys\nprint(sys.argv[1:])\n")
    assert "['5', 'Amanda']" in _run_python(ctx, "echo_args.py", "5 Amanda")


@needs_docker
def test_run_python_rejects_non_python(ctx):
    _write(ctx, "notes.txt", "hello")
    assert "only Python files" in _run_python(ctx, "notes.txt")


@needs_docker
def test_run_python_missing_file(ctx):
    assert "does not exist" in _run_python(ctx, "nope.py")


@needs_docker
def test_run_tests_reports_pass_and_fail(ctx):
    _write(ctx, "calc.py", "def add(a, b):\n    return a + b\n")
    _write(
        ctx,
        "test_calc.py",
        "from calc import add\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n\n"
        "def test_add_wrong():\n    assert add(2, 2) == 5\n",
    )
    out = _run_tests(ctx, "test_calc.py")
    assert "exit code 1" in out
    assert "1 failed, 1 passed" in out


@needs_docker
def test_run_one_test_only(ctx):
    out = _run_tests(ctx, "test_calc.py::test_add")
    assert "exit code 0" in out and "1 passed" in out


@needs_docker
def test_run_lint_finds_unused_import(ctx):
    _write(ctx, "lint_me.py", "import os\n")
    out = _run_lint(ctx, "lint_me.py")
    assert "F401" in out  # ruff's code for "imported but unused"