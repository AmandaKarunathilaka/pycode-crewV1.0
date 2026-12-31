"""PyCode Crew entry point:  python main.py [project folder]"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402

from pycode.cli.repl import repl  # noqa: E402
from pycode.config import PROJECT_ROOT  # noqa: E402
from pycode.core.context import SessionContext  # noqa: E402
from pycode.team.developer import build_developer  # noqa: E402
from pycode.tools.sandbox import Sandbox, SandboxError  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(prog="pycode", description="Claude Code-like Python agent team")
    parser.add_argument(
        "project",
        nargs="?",
        default=str(PROJECT_ROOT / "workspace"),
        help="project folder to work in (default: ./workspace)",
    )
    args = parser.parse_args()
    project = Path(args.project)
    project.mkdir(parents=True, exist_ok=True)

    try:
        removed = Sandbox.cleanup_orphans()
        if removed:
            print(f"Removed {removed} leftover sandbox(es).")
    except SandboxError as err:
        print(f"Warning: {err} Code cannot run until Docker is started.")

    ctx = SessionContext(workspace=project)
    try:
        repl(build_developer(), ctx)
    finally:
        if ctx.sandbox:
            ctx.sandbox.stop()  # always remove the container, even after a crash
        print("Bye!")


if __name__ == "__main__":
    main()