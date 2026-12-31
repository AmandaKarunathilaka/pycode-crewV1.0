"""Phase 2 terminal loop: plain input and print.

Phase 3 replaces the look (rich, permissions, diffs); the logic stays the same.
"""
from __future__ import annotations

import asyncio
import json
import os
import traceback

from agents import Agent, MaxTurnsExceeded, Runner
from openai.types.responses import ResponseTextDeltaEvent

from pycode.core.context import SessionContext

MAX_TURNS = 30  # tool-call steps allowed per request
HELP = "Type a request in plain English.  Commands: /clear (forget the chat), /exit"
DEBUG = os.getenv("PYCODE_DEBUG") == "1"  # set to 1 to print full error tracebacks


def _short(text: object, limit: int = 120) -> str:
    """One-line preview of a tool result."""
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit] + "..."


def _describe_call(raw_item: object) -> str:
    """Show a tool call as name(main argument), never the whole file content."""
    name = getattr(raw_item, "name", "tool")
    try:
        args = json.loads(getattr(raw_item, "arguments", "") or "{}")
    except json.JSONDecodeError:
        args = {}
    key = next((k for k in ("path", "target", "pattern", "directory") if k in args), None)
    return f"{name}({args[key]})" if key else f"{name}()"


async def run_turn(agent: Agent, ctx: SessionContext, history: list, user_text: str) -> list:
    """Run one request through the agent loop, streaming output as it happens."""
    turn_input = history + [{"role": "user", "content": user_text}]
    result = Runner.run_streamed(agent, turn_input, context=ctx, max_turns=MAX_TURNS)

    async for event in result.stream_events():
        if event.type == "raw_response_event" and isinstance(event.data, ResponseTextDeltaEvent):
            print(event.data.delta, end="", flush=True)  # the model's words, as they arrive
        elif event.type == "run_item_stream_event":
            if event.item.type == "tool_call_item":
                print(f"\n  ⏺ {_describe_call(event.item.raw_item)}", flush=True)
            elif event.item.type == "tool_call_output_item":
                print(f"    ⎿ {_short(event.item.output)}", flush=True)
    print()

    usage = result.context_wrapper.usage
    cached = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0
    print(f"  [tokens: {usage.input_tokens:,} in ({cached:,} cached) · {usage.output_tokens:,} out]")
    return result.to_input_list()  # full history, including this turn's tool calls


def repl(agent: Agent, ctx: SessionContext) -> None:
    print(f"PyCode Crew · Phase 2.1 (one event loop) · project: {ctx.workspace}")
    print(HELP)
    history: list = []

    # One event loop for the whole session. asyncio.run() per turn would create and
    # close a new loop each time, but the OpenAI client keeps its connection on the
    # first loop, which causes "Event loop is closed" on the second request.
    with asyncio.Runner() as runner:
        while True:
            try:
                text = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text in ("/exit", "/quit"):
                break
            if text == "/clear":
                history = []
                print("Chat cleared.")
                continue

            try:
                history = runner.run(run_turn(agent, ctx, history, text))
            except KeyboardInterrupt:
                print("\n  Cancelled. This turn was not saved.")
            except MaxTurnsExceeded:
                print(f"\n  Stopped after {MAX_TURNS} steps. Try a smaller request.")
            except Exception as err:  # API, network or quota errors
                print(f"\n  Error: {err}")
                if DEBUG:
                    traceback.print_exc()