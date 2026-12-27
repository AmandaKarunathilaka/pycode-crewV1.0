import docker
import pytest

from pycode.tools.sandbox import Sandbox, SandboxError


def _docker_running() -> bool:
    try:
        docker.from_env().ping()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _docker_running(), reason="Docker Desktop is not running")


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    return tmp_path_factory.mktemp("sandbox_ws")


@pytest.fixture(scope="module")
def sandbox(workspace):
    box = Sandbox(workspace)
    box.start()
    yield box
    box.stop()


def test_runs_python(sandbox):
    result = sandbox.run_command(["python", "-c", "print('hello')"])
    assert result.ok
    assert result.output.strip() == "hello"


def test_sees_workspace_files(sandbox, workspace):
    (workspace / "hi.py").write_text("print('from host')\n", encoding="utf-8")
    assert sandbox.run_command(["python", "hi.py"]).output.strip() == "from host"


def test_reports_errors(sandbox):
    result = sandbox.run_command(["python", "-c", "1/0"])
    assert not result.ok
    assert "ZeroDivisionError" in result.output


def test_no_internet(sandbox):
    code = "import socket; socket.create_connection(('8.8.8.8', 53), timeout=3)"
    assert not sandbox.run_command(["python", "-c", code]).ok


def test_cannot_write_outside_workspace(sandbox):
    assert not sandbox.run_command(["python", "-c", "open('/etc/hacked', 'w')"]).ok


def test_infinite_loop_times_out(sandbox):
    result = sandbox.run_command(["python", "-c", "while True: pass"], timeout=2)
    assert result.timed_out


def test_stop_removes_container(workspace):
    box = Sandbox(workspace)
    box.start()
    name = box.name
    box.stop()
    with pytest.raises(docker.errors.NotFound):
        docker.from_env().containers.get(name)


def test_run_before_start_fails(workspace):
    with pytest.raises(SandboxError):
        Sandbox(workspace).run_command(["python", "-V"])