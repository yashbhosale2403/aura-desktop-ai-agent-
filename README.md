<div align="center">

<img src="app_icon.png" alt="AURA Logo" width="96" height="96" />

# AURA — Desktop AI Voice, Vision & Automation Agent

**A sleek, hardware-accelerated Windows AI assistant combining instant Push-to-Talk voice, translucent Spotlight search, live pixel screen vision, and 100% offline GPU execution.**

[![AURA CI](https://github.com/yashbhosale2403/aura-desktop-ai-agent-/actions/workflows/ci.yml/badge.svg)](https://github.com/yashbhosale2403/aura-desktop-ai-agent-/actions/workflows/ci.yml)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(x64)-0078D4?style=flat-square&logo=windows)](https://microsoft.com/windows)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![Cloud Engine](https://img.shields.io/badge/Cloud-Gemini%20Live%20API-6C38F7?style=flat-square)](https://ai.google.dev)
[![Offline Engine](https://img.shields.io/badge/Offline-Vulkan%20GPU%20%2B%20Piper-B87CF8?style=flat-square)](https://github.com/ggerganov/llama.cpp)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=flat-square)](LICENSE)

[Features](#-key-features) • [Screenshots](#-screenshots) • [Architecture](#-architecture) • [Quick Start](#-quick-start) • [Shortcuts & Prefixes](#-shortcuts--command-prefixes) • [Build](#-building-exe--installer) • [Security](#-security--privacy)

</div>

---

## ✨ Key Features

* **Instant Launch Splash & Native Windows Integration:** Opens an animated obsidian/violet [`SplashWindow`](ui/splash_window.py) tracking real subsystem initialization milestones before handing off smoothly into the dashboard. Styled with Windows 11 dark DWM caption chrome, rounded corners, and pure `QPainter` vector iconography.
* **Dual-Engine AI Architecture (`API Key` Cloud vs `Model` Offline):**
  * **Cloud Mode (Google Gemini Live):** Real-time duplex WebSocket audio & streaming text via `gemini-2.5-flash-native-audio-latest`, with full local-model VRAM/RAM eviction on switch.
  * **100% Offline Mode (Vulkan GPU):** Zero-API-key local inference powered by `llama-cpp-python` (Vulkan GPU auto-offload), `faster-whisper` speech recognition with Silero VAD, and **Piper ONNX** neural voices (`Amy`, `Lessac`, `Ryan`, `Alan`).
* **Multimodal Screen Vision & Offline OCR:** Inspects active application windows using **Qwen2.5-VL** paired with **Windows WinRT OCR** (`Windows.Media.Ocr`) and 1280px detail capture, complete with a 45-second follow-up screenshot cache.
* **Translucent Global Spotlight (`Ctrl+Shift+Space`):** Top-center quick command bar (`@screen`, `@note`, `@macro`, `@doc`) with Markdown/code highlighting, speak button, and one-click copy or expand to main view.
* **Walkie-Talkie Hardware Hooks & Zero-Listen Idle:** Direct Win32 low-level keyboard hook + hardware polling layer supporting **Copilot Key (F23)**, **F8**, **Num /**, or any custom shortcut—with **strict zero-listen idle** (microphone stream dormant until triggered) plus optional opt-in `'Hey AURA'` wake-word mode.
* **16 Desktop Tools & Persistent Memory:** Launch apps/folders/URLs, search files, extract text from `.pdf`/`.docx`/Markdown files, rewrite selected text in place (`replace_selection`), save timestamped notes, run custom multi-step voice macros, set reminders, control volume/brightness/media/window snapping, and query long-term SQLite FTS5 memory (`%APPDATA%\AURA\aura_memory.db`).

---

## 📸 Screenshots

| Main Dashboard | Spotlight Overlay | Instant Launch Splash |
| :---: | :---: | :---: |
| ![AURA Main](docs/screenshots/aura_main.png) | ![AURA Spotlight](docs/screenshots/aura_spotlight.png) | ![AURA Splash](docs/screenshots/aura_splash.png) |

| Dual-Engine Settings | Conversation History |
| :---: | :---: |
| ![AURA Settings](docs/screenshots/aura_settings.png) | ![AURA History](docs/screenshots/aura_history.png) |

---

## 🧠 Architecture

```mermaid
flowchart LR
    Input["Voice PTT (Num / · F8 · Copilot) / Spotlight / Silent Input"] --> Ctrl["PushToTalkController"]
    Ctrl -->|Cloud Mode| Cloud["Gemini Live WebSocket Session"]
    Ctrl -->|Offline Mode| Local["LocalEngine (Faster-Whisper + Qwen LLM/VL + Piper TTS)"]
    Cloud & Local -->|Tool Calls| Tools["16 OS & Desktop Actions + Macro Engine"]
    Cloud & Local -->|Context| Mem["SQLite FTS5 Memory + Topic History"]
    Ctrl --> UI["PySide6 Studio UI (Dashboard · Spotlight · Tray · Floating Pill)"]
```

### Offline Model Tiers

| Profile | Primary Brain | Best For |
| :--- | :--- | :--- |
| **Auto (Smart Router)** | `Qwen2.5-1.5B` + `Qwen2.5-VL-3B` | Automatic text + vision routing |
| **Balanced (4B)** | `Qwen3-4B` | Everyday local reasoning & tool use |
| **Pro (7B)** | `Qwen2.5-7B` | Deep coding, summaries & multi-step agents |
| **Vision 3B / 7B Pro** | `Qwen2.5-VL-3B` / `7B` | Pixel-accurate UI, charts & screenshots |
| **Lite (0.5B)** | `Qwen2.5-0.5B` | Instant responses on low-VRAM laptops |

---

## ⚡ Shortcuts & Command Prefixes

| Shortcut / Prefix | Action |
| :--- | :--- |
| **`F8` / `Copilot Key` / Custom** | Hold-to-speak (Push-to-Talk) or Toggle-to-Talk |
| **`Ctrl + Shift + Space`** | Summon or hide the floating **Spotlight** bar |
| **`Ctrl + T`** | Focus the main silent text input bar |
| **`Ctrl + H`** | Open searchable **Conversation History** |
| **`Esc`** | Emergency-stop playback / close active popup |
| **`@screen`** | Analyze the active application window or visible screen |
| **`@note`** | Save a persistent Markdown note & long-term memory entry |
| **`@macro`** | Run a multi-step custom voice routine |
| **`@doc`** | Search and read local `.pdf`, `.docx`, `.txt`, or `.md` files |

---

## 🚀 Quick Start

### Option A: Windows Installer (Recommended)
Download `AURA-Setup-v2.0.0.exe` from **Releases** and run it (per-user install, no Administrator privileges required).

### Option B: Run From Source (Windows 10 / 11, Python 3.11+)

```powershell
# 1. Clone the repository
git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-

# 2. Create & activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements-desktop.txt

# 4. Launch AURA
python main.py
```

* To use **Cloud Mode**, open **Settings → Intelligence** and paste your **Google Gemini API Key** (encrypted via Windows DPAPI Credential Manager) or copy `.env.example` to `.env` for local development.
* To run **100% Offline**, toggle **Model** in the top switch and download your preferred model tier in **Settings → Intelligence → Manage Offline Models**.

---

## 📦 Building EXE & Installer

```powershell
# 1. Build standalone PyInstaller bundle -> dist\AURA\AURA.exe
python installer/build_exe.py

# 2. Compile per-user Inno Setup installer -> installer\Output\AURA-Setup-v2.0.0.exe
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\installer.iss
```

---

## 🧪 Running Tests

Set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` before running the suite:

```powershell
$env:OPENBLAS_NUM_THREADS="1"; $env:OMP_NUM_THREADS="1"; pytest -v
```

---

## 🗂️ Project Structure

```text
├── ai/                  # Gemini Live session, Vulkan LocalEngine, 16 system actions, macros
├── app/                 # PTTApplication coordinator, single-instance IPC, power lifecycle
├── assets/              # Bundled voice preview WAV samples
├── audio/               # WASAPI playback, warm mic pre-roll, Silero/energy VAD, chimes, speed
├── controllers/         # PushToTalkController state machine & interruption handling
├── diagnostics/         # Rotating %LOCALAPPDATA%\AURA\logs\aura.log + API-key redaction
├── docs/screenshots/    # Rendered UI screenshots for documentation
├── history/             # Topic history manager + SQLite FTS5 long-term memory store
├── installer/           # PyInstaller builder (build_exe.py) & Inno Setup script (installer.iss)
├── keyboard/            # Low-level WH_KEYBOARD_LL + Win32 hardware key polling & watchdog
├── security/            # Windows Credential Manager (DPAPI) secret storage
├── settings/            # Atomic JSON settings & database layer
├── tests/               # Pytest unit, controller, engine & PySide6 UI suites
├── ui/                  # Dashboard, Splash, Spotlight, Settings, History, Tray & ui_kit
└── main.py              # Fast staged entrypoint with instant splash progress
```

---

## 🔒 Security & Privacy

* **Windows DPAPI Encryption:** API keys are stored encrypted inside Windows Credential Manager under `AURA`—never written in plaintext config files.
* **Strict Zero-Listen Idle:** Microphone capture stays completely closed when idle (wake-word detection is off by default).
* **Log Scrubbing:** `SensitiveDataFilter` automatically redacts API keys and tokens from `%LOCALAPPDATA%\AURA\logs\aura.log`.
* See [`SECURITY.md`](SECURITY.md) for reporting vulnerabilities and privacy guarantees.

---

## ☁️ AURA Cloud Workspace (Google Cloud Run Companion)

In addition to the Windows desktop application, AURA includes a stateless, Linux-containerized **FastAPI + Gemini Web Workspace** inside [`cloudrun/`](cloudrun/) (developed on branch `cloudrun-aura-web`) for browser-based productivity across desktop and mobile:

* **Gemini Multimodal & Context-to-Action:** Natural-language chat, `@debug` / `@code` / `@docs` / `@plan` / `@note` / `@screen` / `@doc` quick commands, `Ctrl+K` Command Palette, clipboard screenshot paste (`Ctrl+V`), PDF/DOCX/TXT/MD document extraction, and 5 reusable multi-step workflows.
* **Production Cloud Run Hardening:** Non-root Python 3.12 container bound to `0.0.0.0:$PORT`, `/healthz` readiness probe, Secret Manager credential resolution, magic-byte file upload validation, per-IP sliding-window rate limits, and optional `AURA_ACCESS_TOKEN` gate.
* **Documentation & Guides:**
  * [`cloudrun/docs/ARCHITECTURE.md`](cloudrun/docs/ARCHITECTURE.md) — Desktop-to-Cloud audit & system architecture
  * [`cloudrun/docs/DEPLOYMENT.md`](cloudrun/docs/DEPLOYMENT.md) — Cloud Build, Secret Manager & `asia-south1` deploy guide
  * [`cloudrun/docs/API.md`](cloudrun/docs/API.md) & [`cloudrun/docs/SECURITY.md`](cloudrun/docs/SECURITY.md) — HTTP endpoints, threat controls & known limitations
  * [`cloudrun/docs/EVALUATION.md`](cloudrun/docs/EVALUATION.md) — Live Gemini interaction-overhead benchmark

```powershell
# Run Cloud Run companion locally (port 8080)
$env:AURA_ENV="development"; $env:ALLOW_UNAUTHENTICATED_DEMO="true"; $env:GEMINI_API_KEY="your_key"
uvicorn cloudrun.app.main:app --host 0.0.0.0 --port 8080
```

---

## 📄 License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
