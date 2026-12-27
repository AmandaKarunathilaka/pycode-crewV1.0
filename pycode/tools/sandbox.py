"""Docker sandbox: one locked-down container per session.

All AI-written code runs here, never directly on your laptop.
The project folder is mounted at /workspace; everything else is read-only.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

import docker
from docker.errors import DockerException, ImageNotFound, NotFound
from docker.types import Mount

from pycode.config import settings

LABEL = "pycode-crew"     # tag on every sandbox, so leftovers can be found and removed
WORKDIR = "/workspace"
TIMEOUT_EXIT_CODE = 124   # what the Linux `timeout` command returns when time runs out


class SandboxError(RuntimeError):
    """Docker is not running, the image is missing, or the container stopped."""


@dataclass
class ExecResult:
    exit_code: int
    output: str            # stdout and stderr together, in the order they were printed
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


class Sandbox:
    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).resolve()
        self._client: docker.DockerClient | None = None
        self._container = None

    # ---------- lifecycle ----------

    def start(self) -> None:
        """Start the session's container (does nothing if already running)."""
        if self._container is not None:
            return
        self._client = _connect()
        try:
            self._container = self._client.containers.run(
                settings.sandbox_image,
                name=f"pycode-{uuid.uuid4().hex[:8]}",
                detach=True,
                labels={LABEL: "sandbox"},
                mounts=[Mount(target=WORKDIR, source=str(self.workspace), type="bind")],
                working_dir=WORKDIR,
                network_disabled=True,
                mem_limit=settings.sandbox_mem_limit,
                memswap_limit=settings.sandbox_mem_limit,  # same as mem_limit = no swap
                nano_cpus=int(settings.sandbox_cpus * 1_000_000_000),
                pids_limit=128,
                read_only=True,
                tmpfs={"/tmp": "size=64m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
            )
        except ImageNotFound as err:
            raise SandboxError(
                f"Image '{settings.sandbox_image}' not found. "
                f"Build it with: docker build -t {settings.sandbox_image} .\\sandbox"
            ) from err
        except DockerException as err:
            raise SandboxError(f"Could not start the sandbox: {err}") from err

    def stop(self) -> None:
        """Remove the container. Safe to call more than once."""
        if self._container is None:
            return
        try:
            self._container.remove(force=True)
        except NotFound:
            pass  # already gone
        finally:
            self._container = None

    @property
    def is_running(self) -> bool:
        return self._container is not None

    @property
    def name(self) -> str | None:
        return self._container.name if self._container else None

    # ---------- running commands ----------

    def run_command(self, command: list[str], timeout: int | None = None) -> ExecResult:
        """Run a command inside /workspace, stopped after `timeout` seconds."""
        if self._container is None:
            raise SandboxError("Sandbox is not started.")
        seconds = timeout or settings.run_timeout_seconds
        # `timeout` sends SIGTERM after N seconds and SIGKILL 2 seconds later if still running.
        wrapped = ["timeout", "--kill-after=2", str(seconds), *command]
        try:
            exit_code, raw = self._container.exec_run(wrapped, workdir=WORKDIR)
        except NotFound as err:
            self._container = None
            raise SandboxError("The sandbox container stopped unexpectedly.") from err
        output = (raw or b"").decode("utf-8", errors="replace")
        return ExecResult(exit_code=exit_code, output=output, timed_out=exit_code == TIMEOUT_EXIT_CODE)

    # ---------- with-statement support ----------

    def __enter__(self) -> "Sandbox":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # ---------- housekeeping ----------

    @staticmethod
    def cleanup_orphans() -> int:
        """Remove sandboxes left behind by a crashed session. Call once at app start."""
        client = _connect()
        leftovers = client.containers.list(all=True, filters={"label": LABEL})
        for container in leftovers:
            container.remove(force=True)
        return len(leftovers)


def _connect() -> docker.DockerClient:
    """Connect to Docker Desktop with a clear message if it is not running."""
    try:
        client = docker.from_env()
        client.ping()
        return client
    except DockerException as err:
        raise SandboxError("Docker Desktop is not running. Start it and try again.") from err