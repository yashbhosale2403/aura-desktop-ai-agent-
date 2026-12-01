# AURA — Voice Intelligence

### Dual-Engine Windows AI Voice, Vision & Desktop Assistant

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(x64)-blue.svg)](https://microsoft.com/windows)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20%7C%203.14-blue.svg)](https://python.org)
[![Cloud Engine](https://img.shields.io/badge/Cloud-Google%20Gemini%20Live%20API-orange.svg)](https://ai.google.dev)
[![Offline Engine](https://img.shields.io/badge/Offline-Vulkan%20GPU%20Qwen2.5%20%2B%20VL-purple.svg)]()

**AURA** is a fast, modern Windows desktop AI assistant combining push-to-talk voice control, silent text input, live screen vision, and OS desktop automation. Hold one shortcut key (such as the Windows **Copilot Key** or **F8**) or type into the mini command bar to get instant spoken and written answers—online with **Gemini Live** or **100% offline** on your GPU.

---

## 🌟 Key Features

- **Dual Engine Switch (`Model` Offline vs `API Key` Cloud):**
  - **API Key (Cloud):** Real-time duplex audio streaming over WebSockets powered by **Google Gemini Live** (`gemini-2.5-flash-native-audio-latest`) with strict zero-RAM eviction of local models.
  - **Model (100% Offline):** Runs locally on-device with **Vulkan GPU acceleration** (auto-selecting discrete GPUs like NVIDIA RTX), zero API key required, and zero external internet dependency.

- **Offline GPU Intelligence, Pixel Vision & Tool Calling:**
  - **Selectable Offline Brains:** `Auto (1.5B + 3B Vision)`, `Balanced 4B (Qwen3-4B)`, `Pro 7B (Qwen2.5-7B)`, `Vision 3B / 7B Pro (Qwen2.5-VL)`, `Standard (1.5B)`, and `Lite (0.5B)`.
  - **True Screen Vision:** Combines **Qwen2.5-VL** multimodal pixel inspection with **Windows WinRT OCR** so AURA sees paused video frames, UI icons, errors, spreadsheets, and charts—plus a 45-second follow-up screenshot cache and automatic 1280px detail mode for small text.
  - **Speech Recognition & Neural Voices:** Local `faster-whisper` (`base.en`, `small.en`, `distil-small.en`, `distil-medium.en`) with **Silero VAD** noise filtering and dynamic foreground-window priming, paired with local **Piper ONNX** neural voices (`Amy`, `Lessac`, `Ryan`, `Alan`).
  - **Multi-Step Desktop Automation (`13` Tools):** Open folders/apps/URLs, search files, read `.pdf`/`.docx`/text documents (`read_document`), copy results to clipboard (`copy_to_clipboard`), read highlighted selection or clipboard, capture screenshots, set timers, adjust display brightness/theme/lock, and optional live web search (`web_search`).
  - **Persistent Long-Term Memory:** SQLite FTS5 memory store (`%APPDATA%\AURA\aura_memory.db`) plus conversation topic history (`%APPDATA%\AURA\history.json`).

- **Walkie-Talkie & Silent Input UX:**
  - Hold-to-speak or toggle-to-talk with native **Copilot Key** / **F8** hardware hooks (`WH_KEYBOARD_LL`), instant speech interruption, and `Esc` emergency cancel.
  - **Strict Zero-Listen Idle Guarantee:** Microphone buffers stay empty and dormant until push-to-talk is pressed.
  - Floating non-activating overlay pill (`WS_EX_NOACTIVATE`), taskbar tray quick panel, and silent command input bar (`Ctrl+T`).

- **Enterprise Security:**
  - API keys are stored encrypted per user inside **Windows Credential Manager (DPAPI / WinVault)** under `AURA`.
  - Automated log scrubbing masks credentials cleanly in `%LOCALAPPDATA%\AURA\logs\aura.log`.

---

## 🛠️ Building Standalone Executable & Installer

### 1. Build Standalone PyInstaller Executable
```powershell
python installer/build_exe.py
```
Outputs the standalone bundle at:
```text
dist\AURA\AURA.exe
```

### 2. Compile Inno Setup Windows Installer
Requires [Inno Setup 6](https://jrsoftware.org/isdl.php):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\installer.iss
```
Outputs the per-user Windows installer at:
```text
installer\Output\AURA-Setup-v2.0.0.exe
```

---

## 🧪 Running Tests
```powershell
$env:OPENBLAS_NUM_THREADS="1"; $env:OMP_NUM_THREADS="1"; pytest
```
