"""Terminal loop: read a request, run the agent, show what happens live.

Logic only. How things look lives in render.py.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import traceback
from pathlib import Path

from agents import Agent, MaxTurnsExceeded, Runner
from openai.types.responses import ResponseTextDeltaEvent
from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.styles import Style

from pycode.cli import render
from pycode.core.context import SessionContext

MAX_TURNS = 30  # tool-call steps allowed per request
DEBUG = os.getenv("PYCODE_DEBUG") == "1"
HISTORY_FILE = Path.home() / ".pycode_history"


def _call_id(raw_item: object) -> str | None:
    """Tool calls and their outputs share a call_id; outputs may be dicts."""
    if isinstance(raw_item, dict):
        return raw_item.get("call_id")
    return getattr(raw_item, "call_id", None)


async def run_turn(agent: Agent, ctx: SessionContext, history: list, user_text: str) -> list:
    """Run one request through the agent loop, drawing each event as it arrives."""
    turn_input = history + [{"role": "user", "content": user_text}]
    result = Runner.run_streamed(agent, turn_input, context=ctx, max_turns=MAX_TURNS)
    view = render.StreamView()
    tool_names: dict[str | None, str] = {}  # call_id -> tool name

    view.thinking()
    try:
        async for event in result.stream_events():
            if event.type == "raw_response_event" and isinstance(event.data, ResponseTextDeltaEvent):
                view.text(event.data.delta)
            elif event.type == "run_item_stream_event":
                if event.item.type == "tool_call_item":
                    raw = event.item.raw_item
                    name = getattr(raw, "name", "tool")
                    tool_names[_call_id(raw)] = name
                    view.stop()
                    render.tool_call(name, getattr(raw, "arguments", ""))
                    view.thinking("Working…")
                elif event.item.type == "tool_call_output_item":
                    view.stop()
                    if tool_names.get(_call_id(event.item.raw_item)) == "update_todos":
                        render.todos(ctx.todos)
                    else:
                        render.tool_result(event.item.output)
                    view.thinking()
    finally:
        view.stop()  # always leave the screen clean, even after Ctrl+C

    render.usage_line(result.context_wrapper.usage)
    return result.to_input_list()


# ---------- the input box ----------

PROMPT_STYLE = Style.from_dict({
    "rule": "ansibrightblack",
    "prompt": "ansicyan bold",
    "placeholder": "ansibrightblack italic",
    "bottom-toolbar": "noreverse",  # plain toolbar, not the default inverted bar
    "mode": "ansiyellow bold",
    "hint": "ansibrightblack",
})
PLACEHOLDER = HTML('<placeholder>Try "create a calculator with tests"</placeholder>')


def _rule() -> str:
    """A line as wide as the terminal (minus 1, so it never wraps)."""
    return "─" * (shutil.get_terminal_size().columns - 1)


def _prompt_message() -> HTML:
    return HTML(f"<rule>{_rule()}</rule>\n<prompt>❯ </prompt>")


def _toolbar(ctx: SessionContext):
    def build() -> HTML:
        mode = ctx.permission_mode.value
        return HTML(
            f"<rule>{_rule()}</rule>\n"
            f" <mode>» {mode} mode</mode><hint> · /help for commands · Ctrl+C cancels a run</hint>"
        )
    return build


def repl(agent: Agent, ctx: SessionContext) -> None:
    render.banner(ctx.workspace, str(agent.model))
    session = PromptSession(
        history=FileHistory(str(HISTORY_FILE)),
        style=PROMPT_STYLE,
        erase_when_done=True,       # remove the input box after Enter
        reserve_space_for_menu=0,   # no blank gap between input and toolbar
    )
    history: list = []

    # One event loop for the whole session (see the Phase 2 fix).
    with asyncio.Runner() as runner:
        while True:
            try:
                text = session.prompt(
                    _prompt_message,                 # a function: redrawn if the window is resized
                    placeholder=PLACEHOLDER,
                    bottom_toolbar=_toolbar(ctx),
                    in_thread=True,
                ).strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not text:
                continue
            render.user_message(text)
            if text in ("/exit", "/quit"):
                break
            if text == "/clear":
                history = []
                render.info("Chat cleared.")
                continue

            try:
                history = runner.run(run_turn(agent, ctx, history, text))
            except KeyboardInterrupt:
                render.error("Cancelled. This turn was not saved.")
            except MaxTurnsExceeded:
                render.error(f"Stopped after {MAX_TURNS} steps. Try a smaller request.")
            except Exception as err:  # API, network or quota errors
                render.error(f"Error: {err}")
                if DEBUG:
                    traceback.print_exc()