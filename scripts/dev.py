"""Start, supervise and stop this checkout's local development services."""

import argparse
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local" / "dev-runtime"


def command_for_pid(pid):
    return subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, check=False
    ).stdout.strip()


def process_owned(pid, marker, query=command_for_pid):
    if not isinstance(pid, int) or pid <= 1 or not marker:
        return False
    command = query(pid)
    return "scripts/dev.py _supervise " + marker in command


def service_commands():
    base = ["uv", "run", "--env-file", ".env"]
    return {
        "api": base
        + [
            "uvicorn",
            "services.api.main:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--no-proxy-headers",
        ],
        "web": ["npm", "run", "dev"],
        "worker": base + ["python", "-m", "services.worker.main"],
        "scheduler": base + ["python", "-m", "services.scheduler.main"],
    }


def read_state():
    try:
        return json.loads((STATE / "state.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write_state(value):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = STATE / "state.tmp"
    target.write_text(json.dumps(value))
    target.chmod(0o600)
    target.replace(STATE / "state.json")


def active(state):
    return process_owned(state.get("pid"), state.get("marker"))


def port_available(port):
    with socket.socket() as candidate:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            candidate.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def supervise(marker):
    stopping = False

    def stop_requested(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop_requested)
    signal.signal(signal.SIGINT, stop_requested)
    env = dict(os.environ)
    env["PATH"] = str(ROOT / ".tools/node/bin") + os.pathsep + env.get("PATH", "")
    env["NEXT_TELEMETRY_DISABLED"] = "1"
    env.setdefault(
        "RELAY_REGISTRATION_MODE",
        dotenv_values(ROOT / ".env").get("RELAY_REGISTRATION_MODE") or "local_first_run",
    )
    children, logs = {}, []
    try:
        for name, command in service_commands().items():
            log = open(STATE / f"{name}.log", "ab", buffering=0)
            os.chmod(log.name, 0o600)
            logs.append(log)
            children[name] = subprocess.Popen(
                command, cwd=ROOT, env=env, stdout=log, stderr=log, start_new_session=True
            )
        write_state(
            {
                "pid": os.getpid(),
                "marker": marker,
                "services": {name: child.pid for name, child in children.items()},
            }
        )
        while not stopping:
            failed = [name for name, child in children.items() if child.poll() is not None]
            if failed:
                print("Service exited: " + ", ".join(failed), flush=True)
                break
            time.sleep(0.5)
    finally:
        for child in children.values():
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        deadline = time.monotonic() + 10
        for child in children.values():
            try:
                child.wait(max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
        for log in logs:
            log.close()
        state = read_state()
        if state.get("marker") == marker:
            write_state({"stopped": True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status", "_supervise"])
    parser.add_argument("marker", nargs="?")
    args = parser.parse_args()
    os.chdir(ROOT)
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == "_supervise":
        if not args.marker:
            parser.error("Internal supervisor marker is required")
        supervise(args.marker)
        return
    state = read_state()
    running = active(state)
    if args.action == "status":
        print(
            "Curious Relay is running at http://localhost:3000"
            if running
            else "Curious Relay launcher is stopped."
        )
        print(f"Logs: {STATE}")
        return
    if args.action == "stop":
        if not running:
            print("No launcher-owned services are running. Other processes were left alone.")
            return
        os.kill(state["pid"], signal.SIGTERM)
        for _ in range(60):
            if not active(state):
                print("Curious Relay services stopped. Saved data and local PostgreSQL remain available.")
                return
            time.sleep(0.25)
        raise SystemExit("Services are still stopping; check launcher.log.")
    if running:
        print("Already running at http://localhost:3000")
        return
    if any(not port_available(port) for port in (8000, 3000)):
        raise SystemExit(
            "Port 8000 or 3000 is in use by another process. "
            "Stop that development session before using this launcher."
        )
    subprocess.run(["uv", "run", "python", "-m", "scripts.local_setup"], cwd=ROOT, check=True)
    subprocess.run(["uv", "run", "--env-file", ".env", "alembic", "upgrade", "head"], cwd=ROOT, check=True)
    marker = "relay-dev-" + secrets.token_hex(12)
    with open(STATE / "launcher.log", "ab", buffering=0) as log:
        os.chmod(log.name, 0o600)
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "_supervise", marker],
            cwd=ROOT,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    write_state({"pid": process.pid, "marker": marker, "services": {}})
    time.sleep(2)
    if not active(read_state()):
        raise SystemExit(f"Startup failed. See private logs in {STATE}.")
    print(
        "Starting Curious Relay at http://localhost:3000. "
        "Sign in or create a parent account when signup is enabled."
    )
    print("Run ./scripts/relay status or ./scripts/relay stop to manage this development session.")


if __name__ == "__main__":
    main()
