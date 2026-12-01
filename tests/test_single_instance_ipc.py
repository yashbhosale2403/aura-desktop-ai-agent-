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


def test_ghost_instance_cleanup_does_not_raise():
    SingleInstanceGuard.cleanup_ghost_instances()

