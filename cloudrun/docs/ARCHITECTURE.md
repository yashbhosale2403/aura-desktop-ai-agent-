# AURA Cloud Run — Repository Audit & Target Architecture

## 1. Repository Audit Summary (Existing Windows Desktop Application)

Inspection of the `main` branch confirms AURA is a dual-engine Windows desktop application built around PySide6, Win32 native APIs, Google Gemini Live WebSockets, and optional local GPU inference (`llama-cpp-python` + Vulkan, `faster-whisper`, Piper ONNX).

| Existing Desktop Module | Current Mechanism | Cloud Run Compatibility | Cloud Run Adaptation Strategy |
| :--- | :--- | :--- | :--- |
| **`ui/` (`main_window.py`, `spotlight_window.py`, `splash_window.py`, `win32_presplash.py`, `status_indicator.py`)** | PySide6 desktop GUI + Win32 DWM/GDI + `WS_EX_NOACTIVATE` | ❌ Cannot run on headless Linux containers | Replaced by responsive FastAPI-served **AURA Web Workspace** (`cloudrun/static/`) preserving Cosmic Obsidian/Violet palette, `Ctrl+K` Command Palette, `@` quick commands, and paste-screenshot UX |
| **`ai/gemini_live.py` & `ai/prompt_config.py`** | Bidirectional audio WebSocket (`google-genai`) using Windows `LASTINPUTINFO` idle check | ⚠️ `ctypes` Windows structs incompatible; standard `google-genai` HTTP/async SDK is 100% compatible | Clean Linux-native `cloudrun/app/gemini_service.py` using `google-genai` multimodal (`generate_content` + `types.FunctionDeclaration` tool loop + retry/backoff) |
| **`ai/local_engine.py`** | Vulkan GPU `llama-cpp-python`, `faster-whisper`, Silero VAD, Piper TTS (2–6 GB weights) | ❌ Unsuitable for stateless Cloud Run containers & violates slim container constraint | Excluded from Cloud Run bundle; Gemini handles all reasoning, multimodal vision, and structured workflows |
| **`ai/system_actions.py`** | Windows UI automation (`PrintWindow`, `WinRT OCR`, `ctypes` volume/brightness, `os.startfile`, `SetCursorPos`) + `pypdf`/DOCX extraction | ⚠️ OS control is Windows-only; `pypdf` & `zipfile`/`xml` DOCX parsing & safe workflow tools are portable | Reuse safe pure-Python PDF/DOCX/TXT/MD extraction (`document_processor.py`); replace OS hooks with safe **Web Context-to-Action Tools** (checklists, plans, structured Markdown notes, web timer payloads) |
| **`ai/macros.py`** | `%APPDATA%\AURA\macros.json` triggers (`work mode`, `focus mode`) calling desktop apps | ⚠️ Windows `app_name` launches cannot run on Cloud Run | Reimagined as stateless **Web Productivity Workflows** (`debug_triage`, `doc_action_brief`, `sprint_plan`, `pr_docs`) executed via single click or command bar |
| **`keyboard/` & `audio/`** | `WH_KEYBOARD_LL`, hardware key polling, PortAudio/WASAPI mic streams | ❌ Desktop hardware drivers only | Browser-native keyboard shortcuts (`Ctrl+K`, `Ctrl+Enter`, `Esc`, clipboard image `Ctrl+V`) |
| **`history/` (`history.json`, `aura_memory.db`)** & **`settings/`** | Local disk JSON & SQLite FTS5 (`%APPDATA%\AURA`) | ❌ Cloud Run filesystem is ephemeral across instances | Stateless server per request; session context & notes live cleanly in client workspace + downloadable Markdown artifacts |
| **`security/credential_manager.py` & `diagnostics/logging_config.py`** | Windows DPAPI `WinVaultKeyring` + `SensitiveDataFilter` | ⚠️ `WinVaultKeyring` fails on Linux; log filter regex pattern is directly reusable | Use env vars backed by **Google Secret Manager** (`GEMINI_API_KEY`, optional `AURA_ACCESS_TOKEN`) + ported `SensitiveDataFilter` redaction on all backend logs |

---

## 2. Target Cloud Run Architecture (`cloudrun/`)

```mermaid
flowchart TB
    User["Browser Workspace (Desktop & Mobile)\nCtrl+K Palette · Screenshot Paste/Upload · PDF/DOCX/MD Upload · Workflows"] -->|HTTPS JSON / Multipart + Optional X-AURA-Token| CloudRun["Cloud Run Container (linux/amd64 · Non-Root · 0.0.0.0:$PORT)"]
    subgraph FastAPI["FastAPI Service (cloudrun/app/)"]
        Sec["Security Middleware\nRate Limiter · Auth Gate · CORS · Size & Magic-Byte Validation"]
        Docs["Document Processor\npypdf + stdlib DOCX XML + UTF-8 Extractor"]
        Flows["Context-to-Action Engine\nQuick Commands · Multi-Step Workflows · Safe Web Tool Dispatcher"]
        Gem["GeminiService (google-genai)\nMultimodal Vision · Function Calling Loop · Exponential Backoff"]
        Sec --> Docs & Flows --> Gem
    end
    CloudRun --> FastAPI
    GSM["Google Secret Manager\nGEMINI_API_KEY & AURA_ACCESS_TOKEN"] -.->|Injected as Env / Secret| FastAPI
    Gem -->|TLS API Call| GeminiAPI["Google Gemini API (gemini-2.5-flash)"]
```

### Key Architectural Guarantees
1. **Strict Desktop Isolation:** Zero edits to Windows runtime modules (`ui/`, `audio/`, `keyboard/`, `controllers/`). All Cloud Run code resides cleanly inside `cloudrun/` on branch `cloudrun-aura-web`.
2. **Stateless Container Execution:** Processes uploads in bounded memory/ephemeral temp files cleaned immediately; scales to zero cleanly without local SQLite or filesystem state assumptions.
3. **Server-Side Credentials Only:** Frontend receives only sanitized workspace metadata (`/api/config`) and structured markdown responses—never API keys or raw internal stack traces.
