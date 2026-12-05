"""
Single Instance Protection for Windows with Local IPC Activation.
Uses Win32 Named Mutex and QLocalSocket/QLocalServer to ensure:
1. Only one instance runs at a time.
2. Clicking the app or shortcut when already running smoothly activates
   and brings the existing AURA window to the foreground without error dialogs.
3. Automatically recovers from any dead/orphaned background instances.
"""

import os
import sys
import ctypes
from ctypes import wintypes
import logging
from PySide6.QtNetwork import QLocalSocket, QLocalServer

logger = logging.getLogger("AURA.SingleInstance")

ERROR_ALREADY_EXISTS = 183
IPC_SERVER_NAME = "AURA_SingleInstance_IPC"


class SingleInstanceGuard:
    """Windows Named Mutex wrapper with IPC notification to activate existing window."""

    def __init__(self, mutex_name: str = "Local\\AURA_SingleInstanceMutex"):
        self.mutex_name = mutex_name
        self.mutex_handle = None
        self._already_running = False

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
        kernel32.ReleaseMutex.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

    def is_already_running(self) -> bool:
        """Attempt to acquire named mutex; return True if already owned by another instance."""
        kernel32 = ctypes.windll.kernel32
        if self.mutex_handle:
            try:
                kernel32.CloseHandle(self.mutex_handle)
            except Exception:
                pass
            self.mutex_handle = None

        self.mutex_handle = kernel32.CreateMutexW(None, True, self.mutex_name)
        last_error = kernel32.GetLastError()

        if last_error == ERROR_ALREADY_EXISTS:
            logger.warning("Another instance of AURA is already running.")
            self._already_running = True
            if self.mutex_handle:
                try:
                    kernel32.CloseHandle(self.mutex_handle)
                except Exception:
                    pass
                self.mutex_handle = None
            return True

        if not self.mutex_handle:
            logger.error("Failed to create named mutex; error code: %d", last_error)
            return False

        logger.info("Single instance mutex acquired successfully.")
        self._already_running = False
        return False

    @staticmethod
    def notify_existing_instance(server_name: str = IPC_SERVER_NAME) -> bool:
        """
        Attempt to connect to the running instance via local IPC socket.
        Sends a 'SHOW' activation signal so the running instance brings its window
        to the foreground, then returns True. If no response, returns False.
        """
        try:
            # Grant foreground activation permission to any existing AURA process
            try:
                ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY = -1
            except Exception:
                pass

            socket = QLocalSocket()
            socket.connectToServer(server_name)
            if socket.waitForConnected(600):
                socket.write(b"SHOW\n")
                socket.flush()
                socket.waitForBytesWritten(1000)
                # Wait for acknowledgment from running instance
                if socket.waitForReadyRead(800):
                    reply = bytes(socket.readAll()).strip()
                    if b"ACK" in reply:
                        logger.info("Received ACK from active AURA instance.")
                socket.close()
                logger.info("Successfully signaled running AURA instance to show window.")
                return True
        except Exception as e:
            logger.warning("Failed to signal existing instance: %s", e)
        return False

    # A first launch can take several seconds to load models before its IPC server listens.
    # Processes younger than this are still starting, not hung, and are never killed.
    GHOST_MIN_AGE_SEC = 45.0
    STARTUP_WAIT_SEC = 12.0

    @staticmethod
    def wait_for_existing_instance(timeout_sec: float = STARTUP_WAIT_SEC) -> bool:
        """Keep trying to reach an instance that holds the mutex but isn't listening yet
        (e.g. the user double-clicked the shortcut twice). True once it answers."""
        import time
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if SingleInstanceGuard.notify_existing_instance():
                return True
            time.sleep(0.5)
        return False

    @staticmethod
    def _is_aura_process(name: str, exe: str, cmdline: list) -> bool:
        """True only for AURA itself: the AURA.exe build, or Python running this checkout's main.py.
        Other Python programs, or anything that merely mentions "AURA", are left alone."""
        name = (name or "").lower()
        if name in ("aura.exe", "geminiptt.exe"):
            return True
        if "python" not in name:
            return False
        our_main = os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "main.py")))
        for arg in cmdline or []:
            try:
                if os.path.normcase(os.path.abspath(arg)) == our_main:
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    def cleanup_ghost_instances() -> bool:
        """If a mutex exists but no IPC responds, terminate hung duplicate background instances.
        Returns True when the existing instance turned out to be alive (it answered), so the
        caller should exit instead of starting a second copy."""
        try:
            import psutil
            import time
            if SingleInstanceGuard.wait_for_existing_instance():
                logger.info("Existing AURA instance finished starting and answered; not cleaning up.")
                return True
            current_pid = os.getpid()
            family = {current_pid, os.getppid()}
            now = time.time()
            killed_any = False
            for p in psutil.process_iter(['pid', 'ppid', 'name', 'exe', 'cmdline', 'create_time']):
                try:
                    pid = p.info['pid']
                    if pid in family or p.info.get('ppid') == current_pid:
                        continue
                    name = p.info.get('name') or ""
                    if not SingleInstanceGuard._is_aura_process(name, p.info.get('exe') or "", p.info.get('cmdline') or []):
                        continue
                    age = now - float(p.info.get('create_time') or now)
                    if age < SingleInstanceGuard.GHOST_MIN_AGE_SEC:
                        logger.info("AURA process PID %d is %.0fs old and may still be starting; leaving it.", pid, age)
                        continue
                    p.kill()
                    killed_any = True
                    logger.warning("Terminated unresponsive ghost AURA process PID %d (%s)", pid, name)
                except Exception:
                    pass

            if killed_any:
                time.sleep(0.5)

            # Clear any stale local IPC server socket file
            try:
                from PySide6.QtNetwork import QLocalServer
                QLocalServer.removeServer(IPC_SERVER_NAME)
            except Exception:
                pass
        except Exception as e:
            logger.error("Error during ghost instance cleanup: %s", e)
        return False

    def release(self):
        """Release the mutex handle on clean application exit."""
        if self.mutex_handle:
            try:
                ctypes.windll.kernel32.ReleaseMutex(self.mutex_handle)
                ctypes.windll.kernel32.CloseHandle(self.mutex_handle)
                logger.info("Single instance mutex released.")
            except Exception as e:
                logger.error("Error releasing mutex: %s", e)
            finally:
                self.mutex_handle = None

