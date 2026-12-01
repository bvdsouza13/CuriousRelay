"""Supervisor ownership checks prevent stopping unrelated reused PIDs."""

from scripts.dev import process_owned, service_commands


def test_supervisor_ownership_requires_exact_marker_and_script():
    marker = "relay-dev-synthetic-marker"
    assert process_owned(
        17, marker, query=lambda pid: f"python /tmp/project/scripts/dev.py _supervise {marker}"
    )
    assert not process_owned(17, marker, query=lambda pid: "python unrelated.py")
    assert not process_owned(
        17, marker, query=lambda pid: "python /tmp/project/scripts/dev.py _supervise other"
    )
    assert not process_owned(17, marker, query=lambda pid: "")
    assert not process_owned(0, marker, query=lambda pid: f"python scripts/dev.py _supervise {marker}")


def test_launcher_starts_all_durable_services_without_inline_secrets():
    commands = service_commands()
    assert set(commands) == {"api", "web", "worker", "scheduler"}
    assert "services.worker.main" in commands["worker"]
    assert "services.scheduler.main" in commands["scheduler"]
    assert "--env-file" in commands["api"]
    assert "--no-proxy-headers" in commands["api"]
    assert not any("PASSWORD=" in part or "SECRET=" in part for parts in commands.values() for part in parts)


def test_port_check_allows_restart_after_listener_closes():
    import socket

    from scripts.dev import port_available

    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.listen(1)
        with socket.create_connection(("127.0.0.1", port)) as client:
            connection, _ = listener.accept()
            connection.close()
            assert client.recv(1) == b""
    assert port_available(port)
