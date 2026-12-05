import sys
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtNetwork import QLocalServer
from app.single_instance import SingleInstanceGuard

TEST_IPC_SERVER_NAME = "AURA_Test_IPC_Socket"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)
    yield app


def test_notify_existing_instance_no_server(qapp):
    # Ensure no server is listening
    QLocalServer.removeServer(TEST_IPC_SERVER_NAME)
    res = SingleInstanceGuard.notify_existing_instance(TEST_IPC_SERVER_NAME)
    assert res is False


def test_notify_existing_instance_with_server(qapp):
    QLocalServer.removeServer(TEST_IPC_SERVER_NAME)
    server = QLocalServer()
    assert server.listen(TEST_IPC_SERVER_NAME) is True

    # Process events and notify
    res = SingleInstanceGuard.notify_existing_instance(TEST_IPC_SERVER_NAME)
    assert res is True

    # Check that server got the connection
    if not server.hasPendingConnections():
        server.waitForNewConnection(200)
    assert server.hasPendingConnections() is True
    sock = server.nextPendingConnection()
    assert sock is not None

    server.close()
    QLocalServer.removeServer(TEST_IPC_SERVER_NAME)


def test_notify_existing_instance_with_ack(qapp):
    QLocalServer.removeServer(TEST_IPC_SERVER_NAME)
    server = QLocalServer()
    assert server.listen(TEST_IPC_SERVER_NAME) is True

    def _on_conn():
        if server.hasPendingConnections():
            s = server.nextPendingConnection()
            s.write(b"ACK\n")
            s.flush()

    server.newConnection.connect(_on_conn)

    res = SingleInstanceGuard.notify_existing_instance(TEST_IPC_SERVER_NAME)
    assert res is True

    server.close()
    QLocalServer.removeServer(TEST_IPC_SERVER_NAME)


def test_guard_mutex_lifecycle():
    guard = SingleInstanceGuard("Local\\AURA_Test_Mutex_Lifecycle")
    assert guard.is_already_running() is False
    # Second check from same process without release should see it acquired by us
    # Release cleanly
    guard.release()
    assert guard.mutex_handle is None


class _FakeProc:
    def __init__(self, pid, name, cmdline, age, ppid=1):
        import time
        self.info = {"pid": pid, "ppid": ppid, "name": name, "exe": "", "cmdline": cmdline,
                     "create_time": time.time() - age}
        self.killed = False

    def kill(self):
        self.killed = True


def test_ghost_instance_cleanup_only_kills_old_aura_processes(monkeypatch):
    import os
    import psutil
    main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    procs = {
        "hung_exe": _FakeProc(101, "AURA.exe", ["AURA.exe"], age=600),
        "hung_script": _FakeProc(102, "python.exe", ["python.exe", main_py], age=600),
        "starting_exe": _FakeProc(103, "AURA.exe", ["AURA.exe"], age=3),
        "other_main_py": _FakeProc(104, "python.exe", ["python.exe", r"C:\other\main.py"], age=600),
        "mentions_aura": _FakeProc(105, "python.exe", ["python.exe", r"C:\AURA_tools\x.py"], age=600),
        "asus_aura": _FakeProc(106, "asus_aura.exe", ["asus_aura.exe"], age=600),
    }
    monkeypatch.setattr(psutil, "process_iter", lambda *_a, **_k: list(procs.values()))
    monkeypatch.setattr(SingleInstanceGuard, "wait_for_existing_instance", staticmethod(lambda *a, **k: False))
    monkeypatch.setattr("time.sleep", lambda *_a: None)

    assert SingleInstanceGuard.cleanup_ghost_instances() is False
    assert {k for k, p in procs.items() if p.killed} == {"hung_exe", "hung_script"}


def test_ghost_cleanup_skips_when_instance_answers(monkeypatch):
    import psutil
    proc = _FakeProc(101, "AURA.exe", ["AURA.exe"], age=600)
    monkeypatch.setattr(psutil, "process_iter", lambda *_a, **_k: [proc])
    monkeypatch.setattr(SingleInstanceGuard, "wait_for_existing_instance", staticmethod(lambda *a, **k: True))
    assert SingleInstanceGuard.cleanup_ghost_instances() is True
    assert proc.killed is False

