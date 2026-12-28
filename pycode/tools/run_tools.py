"""Run tools: run Python, pytest and ruff inside the Docker sandbox.

Outputs are trimmed to the LAST lines (errors and test summaries are at the end)
so a long log never floods the model's context.
"""
from __future__ import annotations

import shlex

from agents import RunContextWrapper, function_tool

from pycode.config import settings
from pycode.core.context import SessionContext
from pycode.tools.sandbox import ExecResult, Sandbox, SandboxError

KILLED_EXIT_CODE = 137      # SIGKILL: memory limit hit, or ignored the timeout
NO_TESTS_EXIT_CODE = 5      # pytest: no tests were collected


# ---------- helpers ----------

def trim_output(text: str, max_lines: int | None = None, max_chars: int | None = None) -> str:
    """Keep the end of the output, where errors and summaries are."""
    max_lines = max_lines or settings.max_output_lines
    max_chars = max_chars or settings.max_output_chars
    lines = text.rstrip().splitlines()
    if not lines:
        return "(no output)"
    kept = lines[-max_lines:]
    while len(kept) > 1 and len("\n".join(kept)) > max_chars:
        kept = kept[1:]
    body = "\n".join(kept)[-max_chars:]
    hidden = len(lines) - len(kept)
    return f"[... {hidden} earlier lines hidden]\n{body}" if hidden else body


def _sandbox(ctx: SessionContext) -> Sandbox:
    """Start the sandbox the first time it is needed (lazy start)."""
    if ctx.sandbox is None:
        ctx.sandbox = Sandbox(ctx.workspace)
    ctx.sandbox.start()  # does nothing if already running
    return ctx.sandbox


def _container_path(ctx: SessionContext, target: str, must_be_py: bool) -> str:
    """Check a path the agent gave and convert it to a /workspace-relative path."""
    file_part, sep, test_name = target.partition("::")  # allow tests/test_x.py::test_add
    path = ctx.resolve_path(file_part)
    if not path.exists():
        raise FileNotFoundError(f"{file_part} does not exist")
    if must_be_py and path.suffix not in settings.allowed_extensions:
        raise ValueError(f"only Python files can be run, got '{path.name}'")
    rel = "." if path == ctx.workspace else ctx.relative(path)
    return rel + sep + test_name


def _report(command: list[str], result: ExecResult) -> str:
    """Turn a raw result into a short message the model understands."""
    if result.timed_out:
        status = f"TIMED OUT after {settings.run_timeout_seconds}s (infinite loop or waiting for input?)"
    elif result.exit_code == KILLED_EXIT_CODE:
        status = f"KILLED (used more than {settings.sandbox_mem_limit} of memory)"
    elif command[:3] == ["python", "-m", "pytest"] and result.exit_code == NO_TESTS_EXIT_CODE:
        status = "NO TESTS FOUND (test files must be named test_*.py)"
    else:
        status = f"exit code {result.exit_code}"
    return f"$ {shlex.join(command)}\n{status}\n{trim_output(result.output)}"


def _run(ctx: SessionContext, command: list[str]) -> str:
    try:
        return _report(command, _sandbox(ctx).run_command(command))
    except SandboxError as err:
        return f"Error: {err}"


# ---------- plain functions (tested directly) ----------

def _run_python(ctx: SessionContext, path: str, args: str = "") -> str:
    try:
        script = _container_path(ctx, path, must_be_py=True)
        extra = shlex.split(args)
    except (OSError, ValueError) as err:
        return f"Error: {err}"
    return _run(ctx, ["python", script, *extra])


def _run_tests(ctx: SessionContext, target: str = "") -> str:
    command = ["python", "-m", "pytest", "-q", "--tb=short", "--color=no", "-p", "no:cacheprovider"]
    if target:
        try:
            command.append(_container_path(ctx, target, must_be_py=False))
        except (OSError, ValueError) as err:
            return f"Error: {err}"
    return _run(ctx, command)


def _run_lint(ctx: SessionContext, target: str = ".") -> str:
    try:
        rel = _container_path(ctx, target, must_be_py=False)
    except (OSError, ValueError) as err:
        return f"Error: {err}"
    return _run(ctx, ["ruff", "check", "--no-cache", "--output-format=concise", rel])


# ---------- tools the agents call ----------

@function_tool
def run_python(ctx: RunContextWrapper[SessionContext], path: str, args: str = "") -> str:
    """Run a .py file in the sandbox. No internet and no keyboard input: pass values in args."""
    return _run_python(ctx.context, path, args)


@function_tool
def run_tests(ctx: RunContextWrapper[SessionContext], target: str = "") -> str:
    """Run pytest in the sandbox. target: a test file, folder or file::test_name; empty runs all."""
    return _run_tests(ctx.context, target)


@function_tool
def run_lint(ctx: RunContextWrapper[SessionContext], target: str = ".") -> str:
    """Check style and common bugs with ruff. target: a file or folder."""
    return _run_lint(ctx.context, target)


RUN_TOOLS = [run_python, run_tests, run_lint]