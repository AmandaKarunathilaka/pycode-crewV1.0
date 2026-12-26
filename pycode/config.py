"""Central settings for PyCode Crew, loaded once from .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load .env before anything reads os.environ (prevents "api_key must be set" errors).
load_dotenv(override=True)

# The pycode-crew folder (two levels up from this file).
PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    # Models
    pm_model: str
    developer_model: str
    specialist_model: str
    # Docker sandbox
    sandbox_image: str
    sandbox_mem_limit: str
    sandbox_cpus: float
    run_timeout_seconds: int
    # Token-saving limits
    max_output_chars: int
    max_output_lines: int
    max_read_lines: int
    max_fix_rounds: int
    # Rules
    allowed_extensions: tuple[str, ...] = (".py",)
    memory_file: str = "PYCODE.md"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            pm_model=os.getenv("PM_MODEL", "gpt-5.4-mini"),
            developer_model=os.getenv("DEVELOPER_MODEL", "gpt-5.4-mini"),
            specialist_model=os.getenv("SPECIALIST_MODEL", "gpt-5.4-nano"),
            sandbox_image=os.getenv("SANDBOX_IMAGE", "pycode-sandbox:latest"),
            sandbox_mem_limit=os.getenv("SANDBOX_MEM_LIMIT", "512m"),
            sandbox_cpus=float(os.getenv("SANDBOX_CPUS", "1")),
            run_timeout_seconds=int(os.getenv("RUN_TIMEOUT_SECONDS", "30")),
            max_output_chars=int(os.getenv("MAX_OUTPUT_CHARS", "3000")),
            max_output_lines=int(os.getenv("MAX_OUTPUT_LINES", "40")),
            max_read_lines=int(os.getenv("MAX_READ_LINES", "400")),
            max_fix_rounds=int(os.getenv("MAX_FIX_ROUNDS", "3")),
        )


settings = Settings.from_env()