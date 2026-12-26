"""One-time check that the API key, the Agents SDK and the Docker sandbox all work."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv

load_dotenv(override=True)


def check_python():
    assert sys.version_info[:2] == (3, 12), f"Expected Python 3.12, got {sys.version}"
    print(f"[OK] Python {sys.version.split()[0]}")


def check_env():
    key = os.getenv("OPENAI_API_KEY", "")
    assert key.startswith("sk-"), "OPENAI_API_KEY missing or wrong in .env"
    print("[OK] OPENAI_API_KEY loaded")


def check_agents_sdk():
    from agents import Agent, Runner

    agent = Agent(
        name="Ping",
        instructions="Reply with exactly one word: pong",
        model=os.getenv("SPECIALIST_MODEL", "gpt-5.4-nano"),
    )
    result = Runner.run_sync(agent, "ping")
    usage = result.context_wrapper.usage
    print(f"[OK] Agents SDK replied {result.final_output!r} using {usage.total_tokens} tokens")


def check_docker():
    import docker

    client = docker.from_env()
    client.ping()
    # Run detached, then wait and read logs ourselves: containers.run(remove=True)
    # returns None when Docker Desktop's logging driver is not json-file.
    container = client.containers.run(
        os.getenv("SANDBOX_IMAGE", "pycode-sandbox:latest"),
        ["python", "-c", "print('sandbox OK')"],
        detach=True,
        network_disabled=True,
        mem_limit="512m",
    )
    try:
        result = container.wait(timeout=30)
        output = container.logs(stdout=True, stderr=True).decode().strip()
        assert result["StatusCode"] == 0, f"exit code {result['StatusCode']}: {output}"
    finally:
        container.remove(force=True)
    print(f"[OK] Docker sandbox printed {output!r}")

if __name__ == "__main__":
    failed = 0
    for check in (check_python, check_env, check_agents_sdk, check_docker):
        try:
            check()
        except Exception as error:  # show every failure, not just the first
            failed += 1
            print(f"[FAIL] {check.__name__}: {error}")
    print("\nSetup complete." if failed == 0 else f"\n{failed} check(s) failed.")