"""Terminal look: colours, Markdown, spinner, tool lines and the to-do checklist.

repl.py decides WHAT happened; this file decides HOW it looks.
"""
from __future__ import annotations
from pycode import __version__
import json

from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.spinner import Spinner
from rich.text import Text

from pycode.core.context import TodoItem

console = Console(highlight=False)

# Short, Claude Code-style names for each tool.
TOOL_LABELS = {
    "read_file": "Read",
    "write_file": "Write",
    "edit_file": "Update",
    "list_files": "List",
    "search_code": "Search",
    "run_python": "Run",
    "run_tests": "Test",
    "run_lint": "Lint",
    "update_todos": "Todos",
}
MAIN_ARGS = ("path", "target", "pattern", "directory")


# ---------- pure helpers (tested) ----------

def describe_call(name: str, arguments: str) -> str:
    """'write_file' + {"path": "calc.py", ...}  ->  'Write(calc.py)'. Never shows file content."""
    try:
        args = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        args = {}
    label = TOOL_LABELS.get(name, name)
    key = next((k for k in MAIN_ARGS if args.get(k)), None)
    return f"{label}({args[key]})" if key else label


def summarize(output: str, limit: int = 100) -> str:
    """One-line summary of a tool result. For run tools: status + last line."""
    lines = [line for line in str(output).splitlines() if line.strip()]
    if not lines:
        return "(no output)"
    if lines[0].startswith("$ ") and len(lines) >= 2:  # output from run_tools
        status, last = lines[1], (lines[-1] if len(lines) > 2 else "")
        text = f"{status} · {last.strip()}" if last else status
    else:
        text = lines[0].strip() + (f"  (+{len(lines) - 1} lines)" if len(lines) > 1 else "")
    return text if len(text) <= limit else text[:limit] + "…"


def _is_problem(output: str) -> bool:
    text = str(output)
    if text.startswith("Error"):
        return True
    lines = text.splitlines()
    return bool(lines) and lines[0].startswith("$ ") and len(lines) > 1 and lines[1] != "exit code 0"


# ---------- logo: block letters, one colour per letter (like Lego bricks) ----------

LOGO_LETTERS = {
    "P": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔═══╝ ", "██║     ", "╚═╝     "],
    "Y": ["██╗   ██╗", "╚██╗ ██╔╝", " ╚████╔╝ ", "  ╚██╔╝  ", "   ██║   ", "   ╚═╝   "],
    "C": [" ██████╗", "██╔════╝", "██║     ", "██║     ", "╚██████╗", " ╚═════╝"],
    "O": [" ██████╗ ", "██╔═══██╗", "██║   ██║", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
    "E": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"],
}
LOGO_WORD = "PYCODE"
LOGO_COLORS = ["bright_red", "yellow", "dodger_blue1", "green3", "orange1", "magenta"]
LOGO_WIDTH = sum(len(LOGO_LETTERS[ch][0]) for ch in LOGO_WORD)


def logo() -> Text:
    """Six rows of block letters; each letter its own colour."""
    rows = []
    for r in range(6):
        row = Text()
        for ch, color in zip(LOGO_WORD, LOGO_COLORS):
            row.append(LOGO_LETTERS[ch][r], style=f"bold {color}")
        rows.append(row)
    return Text("\n").join(rows)


# ---------- printing ----------

def banner(workspace: object, model: str) -> None:
    console.print()
    if console.width > LOGO_WIDTH + 2:
        console.print(logo())
    else:  # narrow window: block letters would wrap into a mess
        console.print(Text("PYCODE", style="bold magenta"))
    console.print(
        f" [bold]PyCode Crew[/bold] [dim]v{__version__} · a Python engineering team in your terminal[/dim]"
    )
    console.print(f" [dim]{escape(model)} · {escape(str(workspace))}[/dim]")
    console.print()


def user_message(text: str) -> None:
    """Reprint the user's request as a grey block so it stands out from answers."""
    console.print()
    console.print(Text(f" ❯ {text} ", style="bold white on grey23"))
    console.print()


def tool_call(name: str, arguments: str) -> None:
    console.print(Text.assemble(("⏺ ", "cyan"), (describe_call(name, arguments), "bold")))


def tool_result(output: str) -> None:
    style = "red" if _is_problem(output) else "dim"
    console.print(Text("  ⎿  ", style="dim") + Text(summarize(output), style=style))


def todos(items: list[TodoItem]) -> None:
    if not items:
        console.print(Text("     (no to-dos)", style="dim"))
    for item in items:
        if item.status == "completed":
            console.print(Text(f"     ☒ {item.content}", style="green strike"))
        elif item.status == "in_progress":
            console.print(Text(f"     ☐ {item.content}", style="bold yellow"))
        else:
            console.print(Text(f"     ☐ {item.content}", style="dim"))


def usage_line(usage: object) -> None:
    cached = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0
    console.print(
        f"[dim]  tokens: {usage.input_tokens:,} in ({cached:,} cached) · {usage.output_tokens:,} out[/dim]"
    )


def info(message: str) -> None:
    console.print(Text(message, style="dim"))


def error(message: str) -> None:
    console.print(Text(f"  {message}", style="red"))


# ---------- live area: spinner while waiting, Markdown while the model writes ----------

class StreamView:
    """One live area at the bottom of the screen.

    Shows a spinner while waiting, then re-renders the model's text as Markdown
    as each piece arrives. stop() freezes what is on screen before a tool line prints.
    """

    def __init__(self) -> None:
        self._live: Live | None = None
        self._text = ""

    def _ensure(self) -> Live:
        if self._live is None:
            self._live = Live(console=console, refresh_per_second=12, vertical_overflow="visible")
            self._live.start()
        return self._live

    def thinking(self, label: str = "Thinking…") -> None:
        if self._text:  # never let a spinner replace text already shown
            self.stop()
        self._ensure().update(Spinner("dots", text=Text(label, style="dim")))

    def text(self, delta: str) -> None:
        self._text += delta
        self._ensure().update(Markdown(self._text))

    def stop(self) -> None:
        if self._live is None:
            return
        if not self._text:
            self._live.update(Text(""))  # remove the spinner
        self._live.stop()
        self._live = None
        self._text = ""