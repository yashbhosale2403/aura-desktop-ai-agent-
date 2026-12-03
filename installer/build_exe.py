"""
Build script to package AURA into a standalone Windows executable
using PyInstaller.
"""

import os
import sys
import shutil
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
BUILD_DIR = ROOT_DIR / "build"
ICON_PATH = ROOT_DIR / "app_icon.ico"


def build():
    print("=== Building AURA Standalone Executable ===")

    # Clean previous builds
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR, ignore_errors=True)
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR, ignore_errors=True)

    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--name=AURA",
        "--onedir",
        "--windowed",
        f"--icon={ICON_PATH}",
        "--add-data", f"{ICON_PATH};.",
        "--add-data", f"{ROOT_DIR / 'app_icon.png'};.",
        "--add-data", f"{ROOT_DIR / 'test_q.wav'};.",
        "--add-data", f"{ROOT_DIR / 'assets'};assets",
        "--collect-all", "google.genai",
        "--collect-all", "keyring",
        "--collect-all", "sounddevice",
        "--collect-all", "jsonschema_specifications",
        "--collect-all", "jsonschema",
        "--collect-all", "referencing",
        "--collect-all", "mcp",
        "--collect-all", "faster_whisper",
        "--collect-all", "llama_cpp",
        "--collect-all", "huggingface_hub",
        "--collect-all", "piper",
        "--collect-all", "pypdf",
        "--collect-all", "unittest",
        "--hidden-import=llama_cpp",
        "--hidden-import=llama_cpp.llama_chat_format",
        "--hidden-import=piper",
        "--hidden-import=pypdf",
        "--hidden-import=history.memory_store",
        "--hidden-import=pathvalidate",
        "--hidden-import=unittest",
        "--hidden-import=unittest.mock",
        "--hidden-import=numpy.testing",
        "--hidden-import=keyring.backends.Windows",
        "--hidden-import=scipy.signal",
        "--hidden-import=numpy",
        "--hidden-import=win32com",
        "--hidden-import=win32com.client",
        "--hidden-import=win32gui",
        "--hidden-import=win32ui",
        "--hidden-import=ai.local_engine",
        "--hidden-import=ai.system_actions",
        "--hidden-import=ai.macros",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=history",
        "--hidden-import=history.history_manager",
        "--hidden-import=ui.theme",
        "--hidden-import=ui.history_dialog",
        "--hidden-import=ui.voice_orb_widget",
        "--hidden-import=ui.segmented_switch",
        "--hidden-import=ui.spotlight_window",
        "--hidden-import=ui.model_manager_dialog",
        "--hidden-import=ui.ui_kit",
        "--hidden-import=ui.splash_window",
        "--hidden-import=ui.win32_presplash",
        "--hidden-import=audio.voice_preview",
        "--hidden-import=audio.chime_player",
        "--hidden-import=audio.speed_modifier",
        "--hidden-import=audio.agc",
        "--hidden-import=audio.wasapi_ducker",
        "--hidden-import=audio.wake_word",
        # 80/20 Optimization #4: Exclude unused PySide6 and heavy modules to shrink bundle and accelerate cold launch
        "--exclude-module=PySide6.QtQml",
        "--exclude-module=PySide6.QtQuick",
        "--exclude-module=PySide6.QtQuickWidgets",
        "--exclude-module=PySide6.QtOpenGL",
        "--exclude-module=PySide6.QtOpenGLWidgets",
        "--exclude-module=PySide6.QtSvg",
        "--exclude-module=PySide6.QtSvgWidgets",
        "--exclude-module=PySide6.QtPdf",
        "--exclude-module=PySide6.QtPdfWidgets",
        "--exclude-module=PySide6.QtPrintSupport",
        "--exclude-module=PySide6.QtSql",
        "--exclude-module=PySide6.QtTest",
        "--exclude-module=PySide6.QtXml",
        "--exclude-module=PySide6.QtMultimedia",
        "--exclude-module=PySide6.QtMultimediaWidgets",
        "--exclude-module=PySide6.QtSpatialAudio",
        "--exclude-module=PySide6.QtSensors",
        "--exclude-module=PySide6.QtPositioning",
        "--exclude-module=PySide6.QtLocation",
        "--exclude-module=PySide6.QtBluetooth",
        "--exclude-module=PySide6.QtNfc",
        "--exclude-module=PySide6.QtWebChannel",
        "--exclude-module=PySide6.QtWebEngineCore",
        "--exclude-module=PySide6.QtWebEngineWidgets",
        "--exclude-module=PySide6.QtWebSockets",
        "--exclude-module=tkinter",
        "--exclude-module=matplotlib",
        "--noconfirm",
        str(ROOT_DIR / "main.py")
    ]

    print("Running PyInstaller command:")
    print(" ".join(cmd))

    ret = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if ret.returncode != 0:
        print("PyInstaller build FAILED with code:", ret.returncode)
        sys.exit(ret.returncode)

    exe_path = DIST_DIR / "AURA" / "AURA.exe"
    if exe_path.exists():
        # Also place top-level icon files alongside the EXE so Desktop/Start Menu .lnk shortcuts resolve reliably
        for icon_name in ("app_icon.ico", "icon.ico"):
            shutil.copy2(ICON_PATH, DIST_DIR / "AURA" / icon_name)
        print(f"SUCCESS: Executable created at: {exe_path}")
        print(f"Size: {exe_path.stat().st_size / (1024*1024):.2f} MB")
    else:
        print("ERROR: Executable not found after build.")
        sys.exit(1)


if __name__ == "__main__":
    build()

