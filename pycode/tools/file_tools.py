"""File tools: the agents' hands for reading and changing .py files.

Each tool has two layers:
  _name(...)  plain function, easy to unit-test
  name(...)   @function_tool wrapper that the agents call
Docstrings and parameter names are sent to the model with every request,
so they are kept short on purpose.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from agents import RunContextWrapper, function_tool

from pycode.config import settings
from pycode.core.context import SessionContext

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
MAX_LIST_ENTRIES = 200
MAX_SEARCH_MATCHES = 50


# ---------- helpers ----------

def _check_python(path: Path) -> None:
    """Python-only rule: refuse any file that is not .py."""
    if path.suffix not in settings.allowed_extensions:
        raise ValueError(f"only Python files are allowed, got '{path.name}'")


def _check_syntax(content: str, name: str) -> None:
    """Catch broken code before it is saved (free, no Docker run needed)."""
    try:
        ast.parse(content, filename=name)
    except SyntaxError as err:
        raise ValueError(f"SyntaxError at line {err.lineno}: {err.msg}. File not saved.") from None


def _visible(path: Path, root: Path) -> bool:
    """Hide virtual environments, caches and .git from listings and searches."""
    return not any(part in SKIP_DIRS for part in path.relative_to(root).parts)


# ---------- plain functions (tested directly) ----------

def _read_file(ctx: SessionContext, path: str, start_line: int = 1, end_line: int | None = None) -> str:
    try:
        file = ctx.resolve_path(path)
        _check_python(file)
        if not file.is_file():
            return f"Error: {path} does not exist."
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as err:
        return f"Error: {err}"

    total = len(lines)
    if total == 0:
        return f"{path} is empty."
    start = max(start_line, 1)
    if start > total:
        return f"Error: {path} has only {total} lines."
    end = min(end_line or total, total, start + settings.max_read_lines - 1)

    body = "\n".join(f"{n:>4}| {lines[n - 1]}" for n in range(start, end + 1))
    note = "" if (start == 1 and end == total) else f"\n(lines {start}-{end} of {total})"
    return body + note


def _write_file(ctx: SessionContext, path: str, content: str) -> str:
    try:
        file = ctx.resolve_path(path)
        _check_python(file)
        _check_syntax(content, path)
    except (OSError, ValueError) as err:
        return f"Error: {err}"

    if not content.endswith("\n"):
        content += "\n"
    existed = file.exists()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8", newline="\n")
    action = "Overwrote" if existed else "Created"
    return f"{action} {ctx.relative(file)} ({len(content.splitlines())} lines)"


def _edit_file(ctx: SessionContext, path: str, old_text: str, new_text: str) -> str:
    try:
        file = ctx.resolve_path(path)
        _check_python(file)
        if not file.is_file():
            return f"Error: {path} does not exist. Use write_file to create it."
        if not old_text:
            return "Error: old_text is empty."
        original = file.read_text(encoding="utf-8")
        count = original.count(old_text)
        if count == 0:
            return f"Error: old_text not found in {path}. Read the file and copy the text exactly."
        if count > 1:
            return f"Error: old_text appears {count} times in {path}. Include more surrounding lines so it is unique."
        updated = original.replace(old_text, new_text, 1)
        _check_syntax(updated, path)
    except (OSError, ValueError) as err:
        return f"Error: {err}"

    file.write_text(updated, encoding="utf-8", newline="\n")
    old_n, new_n = len(old_text.splitlines()), len(new_text.splitlines())
    return f"Edited {ctx.relative(file)}: {old_n} line(s) replaced with {new_n}"


def _list_files(ctx: SessionContext, directory: str = ".") -> str:
    try:
        root = ctx.resolve_path(directory)
    except PermissionError as err:
        return f"Error: {err}"
    if not root.is_dir():
        return f"Error: {directory} is not a folder."

    files = sorted(p for p in root.rglob("*.py") if _visible(p, ctx.workspace))
    if not files:
        return "No Python files yet."
    shown = [ctx.relative(p) for p in files[:MAX_LIST_ENTRIES]]
    extra = len(files) - len(shown)
    return "\n".join(shown) + (f"\n... and {extra} more" if extra else "")


def _search_code(ctx: SessionContext, pattern: str, directory: str = ".") -> str:
    try:
        root = ctx.resolve_path(directory)
    except PermissionError as err:
        return f"Error: {err}"
    if not root.is_dir():
        return f"Error: {directory} is not a folder."

    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:  # not a valid regex: search for the plain text instead
        regex = re.compile(re.escape(pattern), re.IGNORECASE)

    matches: list[str] = []
    for file in sorted(root.rglob("*.py")):
        if not _visible(file, ctx.workspace):
            continue
        text = file.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                matches.append(f"{ctx.relative(file)}:{n}: {line.strip()[:200]}")
                if len(matches) >= MAX_SEARCH_MATCHES:
                    return "\n".join(matches) + f"\n(stopped at {MAX_SEARCH_MATCHES} matches; narrow the pattern)"
    return "\n".join(matches) if matches else f"No matches for '{pattern}'."


# ---------- tools the agents call ----------

@function_tool
def read_file(ctx: RunContextWrapper[SessionContext], path: str, start_line: int = 1, end_line: int | None = None) -> str:
    """Read a .py file with line numbers. Use start_line/end_line for large files."""
    return _read_file(ctx.context, path, start_line, end_line)


@function_tool
def write_file(ctx: RunContextWrapper[SessionContext], path: str, content: str) -> str:
    """Create or overwrite a .py file. Prefer edit_file for changes to existing files."""
    return _write_file(ctx.context, path, content)


@function_tool
def edit_file(ctx: RunContextWrapper[SessionContext], path: str, old_text: str, new_text: str) -> str:
    """Replace one exact, unique piece of text in a .py file."""
    return _edit_file(ctx.context, path, old_text, new_text)


@function_tool
def list_files(ctx: RunContextWrapper[SessionContext], directory: str = ".") -> str:
    """List .py files in the project."""
    return _list_files(ctx.context, directory)


@function_tool
def search_code(ctx: RunContextWrapper[SessionContext], pattern: str, directory: str = ".") -> str:
    """Find lines matching a text or regex pattern in .py files."""
    return _search_code(ctx.context, pattern, directory)


FILE_TOOLS = [read_file, write_file, edit_file, list_files, search_code]
READ_ONLY_TOOLS = [read_file, list_files, search_code]