"""
AURA Voice Intelligence — Windows Desktop Application.
Entry point for the application.
"""

import sys
import os
from pathlib import Path

# Keep OpenBLAS / OMP virtual commit overhead minimal on Windows systems
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Ensure unittest standard library is bundled and available for numpy.testing / scipy.signal
try:
    import unittest
except ImportError:
    import types
    sys.modules["unittest"] = types.ModuleType("unittest")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from diagnostics.logging_config import setup_logging
from app.application import PTTApplication


def main():
    # Set explicit AppUserModelID so Windows taskbar groups and displays the custom AURA icon
    try:
        import ctypes
        myappid = "AURA.VoiceIntelligence.Desktop.2.0"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

    # Setup structured rotating logging
    logger = setup_logging()
    logger.info("Initializing AURA...")

    # Enable High DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    qapp = QApplication(sys.argv)
    qapp.setApplicationName("AURA")
    qapp.setOrganizationName("AURA")
    qapp.setQuitOnLastWindowClosed(False)  # Allow background tray execution!

    # Set application icon for Windows taskbar and top-level windows
    from ui.app_icon import get_app_icon
    qapp.setWindowIcon(get_app_icon())

    # Quick check: if an existing instance is already running, tell it to show and exit cleanly
    from app.single_instance import SingleInstanceGuard
    if SingleInstanceGuard.notify_existing_instance():
        logger.info("Signaled active AURA instance to focus window. Exiting duplicate process.")
        sys.exit(0)

    # If mutex is held by an unresponsive/ghost background process, terminate it before starting
    guard = SingleInstanceGuard()
    if guard.is_already_running():
        logger.warning("Single-instance mutex held by unresponsive instance. Cleaning up ghost processes...")
        SingleInstanceGuard.cleanup_ghost_instances()
        guard.release()
        if guard.is_already_running():
            logger.error("Could not acquire mutex after ghost cleanup.")
            sys.exit(1)

    app_instance = PTTApplication(qapp, guard=guard)
    app_instance.start()

    exit_code = qapp.exec()
    try:
        app_instance.shutdown()
    except Exception as e:
        logger.error("Error during app shutdown: %s", e)

    # Forcefully terminate any lingering PortAudio / asyncio worker threads on exit
    import os
    os._exit(exit_code)


if __name__ == "__main__":
    main()

