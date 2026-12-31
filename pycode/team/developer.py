"""Developer agent: writes, runs and fixes Python code."""
from __future__ import annotations

from agents import Agent, ModelSettings
from openai.types.shared import Reasoning

from pycode.config import settings
from pycode.core.context import SessionContext
from pycode.team.common import load_prompt
from pycode.tools.file_tools import FILE_TOOLS
from pycode.tools.run_tools import RUN_TOOLS
from pycode.tools.todo_tools import TODO_TOOLS


def build_developer() -> Agent[SessionContext]:
    return Agent[SessionContext](
        name="Developer",
        instructions=load_prompt("developer"),
        model=settings.developer_model,
        model_settings=ModelSettings(reasoning=Reasoning(effort="low")),
        tools=[*FILE_TOOLS, *RUN_TOOLS, *TODO_TOOLS],
    )