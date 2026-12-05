<div align="center">
  <img src="docs/assets/aura-github-banner.svg" alt="AURA — Voice, vision and desktop automation" width="100%" />
  <p><strong>A desktop-first AI assistant for voice, screen context, and everyday computer workflows.</strong></p>
  <p>
    <a href="docs/DEVELOPMENT.md">Developer guide</a> ·
    <a href="docs/ARCHITECTURE.md">Architecture</a> ·
    <a href="SECURITY.md">Security</a> ·
    <a href="CONTRIBUTING.md">Contributing</a>
  </p>
  <p>
    <a href="https://github.com/yashbhosale2403/aura-desktop-ai-agent-/actions/workflows/ci.yml"><img src="https://github.com/yashbhosale2403/aura-desktop-ai-agent-/actions/workflows/ci.yml/badge.svg" alt="AURA CI" /></a>
    <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB?logo=windows&logoColor=white" alt="Windows 10 and 11" />
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748B.svg" alt="MIT License" /></a>
  </p>
</div>

---

## What is AURA?

AURA is a Windows desktop assistant built around a simple interaction model: speak, type, or give it screen context, then let it help with the next step.

The desktop application combines a PySide6 interface, push-to-talk audio, Gemini-backed cloud intelligence, and optional local inference. Its companion Cloud Workspace provides a separate browser-based experience, while the website contains the product showcase.

| Surface | Purpose | Technology |
| --- | --- | --- |
| **Desktop app** | Voice interaction, screen context, local tools, settings, and history | Python · PySide6 · Windows APIs |
| **Cloud Workspace** | Browser-based AI workspace and document workflows | FastAPI · Gemini API |
| **Showcase website** | Product overview and interface previews | React · TypeScript · Vite |

## Product preview

The screenshots below are from the desktop application.

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/aura_dashboard_overview.png" alt="AURA dashboard overview" />
      <p align="center"><sub><strong>Workspace overview</strong></sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/aura_dashboard_tools.png" alt="AURA tools and macros" />
      <p align="center"><sub><strong>Tools and workflows</strong></sub></p>
    </td>
  </tr>
  <tr>
    <td>
      <img src="docs/screenshots/aura_dashboard_settings.png" alt="AURA quick settings" />
      <p align="center"><sub><strong>Quick settings</strong></sub></p>
    </td>
    <td>
      <img src="docs/screenshots/aura_spotlight.png" alt="AURA Spotlight command bar" />
      <p align="center"><sub><strong>Spotlight</strong></sub></p>
    </td>
  </tr>
</table>

## Capabilities

- **Voice-first interaction:** push-to-talk, configurable keyboard shortcuts, audio feedback, and speech output.
- **Cloud or local intelligence:** use Gemini services or switch to local models where the required models and hardware are available.
- **Screen and document context:** work with the active screen and supported local documents such as PDF, DOCX, TXT, and Markdown.
- **Desktop actions:** trigger supported app, file, window, media, and system workflows through AURA's intent-gated tools.
- **Personal workspace:** searchable conversation history, persistent notes, macros, and local memory.
- **Privacy controls:** microphone behavior, credential storage, and logging safeguards are documented in the security guide.
- **Optional web companion:** a separate FastAPI application for browser-based chat, uploads, and structured productivity workflows.

Capabilities depend on the selected engine, Windows permissions, installed models, and available hardware. See the [architecture guide](docs/ARCHITECTURE.md) for component boundaries.

## Get started

### Requirements

- Windows 10 or Windows 11, 64-bit
- Python 3.11 or newer
- A microphone and speakers/headphones for voice interaction
- A Gemini API key for Cloud Mode; local inference requires downloading a supported model and sufficient system resources

### Run the desktop app from source

~~~powershell
git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
~~~

If PowerShell blocks activation in the current session, run:

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
~~~

For Cloud Mode, add the Gemini API key in **Settings → Intelligence**. A local <code>.env</code> file is also supported for development; start from <code>.env.example</code> and never commit secrets. Stored desktop credentials use Windows Credential Manager.

For local inference, open **Settings → Intelligence → Manage Offline Models**, download a supported model, and select the local engine. Model downloads are not included in the Git repository.

### Run the Cloud Workspace

The Cloud Workspace is a separate service from the Windows desktop app.

~~~powershell
python -m pip install -r cloudrun/requirements.txt

$env:AURA_ENV="development"
$env:ALLOW_UNAUTHENTICATED_DEMO="true"
$env:GEMINI_API_KEY="your_gemini_api_key"

python -m uvicorn cloudrun.app.main:app --host 127.0.0.1 --port 8080
~~~

Open <http://127.0.0.1:8080>. For deployment, secrets, and production configuration, follow the [Cloud Run deployment guide](cloudrun/docs/DEPLOYMENT.md). Do not enable unauthenticated demo access for a public deployment.

### Run the showcase website

~~~powershell
cd website
npm ci
npm run dev
~~~

Create a production build with <code>npm run build</code>. The output is written to <code>website/dist/</code>.

## Architecture at a glance

~~~mermaid
flowchart LR
    User["Voice · Text · Screen"] --> Desktop["Windows desktop app"]
    Desktop --> Cloud["Gemini cloud engine"]
    Desktop --> Local["Local inference engine"]
    Desktop --> Tools["Intent-gated desktop tools"]
    Desktop --> Memory["Local history and memory"]
    Browser["Browser"] --> Workspace["FastAPI Cloud Workspace"]
    Workspace --> Gemini["Gemini API"]
    Website["React showcase"] -.-> Product["AURA product"]
~~~

The desktop app and Cloud Workspace are deliberately separate. The desktop app can use Windows-specific audio, keyboard, and system integrations; the Cloud Workspace runs in a Linux-friendly service boundary and does not remotely control the user's PC.

## Tests and checks

GitHub Actions validates the main product surfaces independently:

| Check | Runner | What it verifies |
| --- | --- | --- |
| Desktop tests | Windows | Selected desktop, controller, audio, settings, and UI test suites |
| Cloud Workspace tests | Ubuntu | FastAPI behavior, document validation, and security controls |
| Website build | Ubuntu | TypeScript checks and Vite production build |

For local commands and test setup, see the [developer guide](docs/DEVELOPMENT.md).

## Repository layout

~~~text
ai/              Cloud and local inference, prompts, tool routing
app/             Desktop application lifecycle and coordination
audio/           Microphone, playback, VAD, and voice utilities
cloudrun/        Optional FastAPI Cloud Workspace
controllers/     Push-to-talk interaction controller
diagnostics/     Logging and performance diagnostics
docs/            Architecture, development guides, and screenshots
history/         Conversation history and local memory
installer/       PyInstaller and Inno Setup build scripts
keyboard/        Windows keyboard hooks and shortcuts
productivity/    Notes, tasks, routines, and text utilities
security/        Desktop credential storage
settings/        Settings and database layer
tests/           Desktop and application tests
ui/              PySide6 dashboard, Spotlight, settings, and tray UI
website/         React and TypeScript showcase website
~~~

## Security and privacy

AURA handles microphone input, screen context, local files, and API credentials. Review the [Security Policy](SECURITY.md) before using it with sensitive information.

- Desktop credentials are stored using Windows Credential Manager.
- The desktop microphone is designed to remain inactive while idle unless the user explicitly enables an opt-in wake-word mode.
- Local history, notes, and downloaded models are stored on the user's machine.
- Prompts, screenshots, and documents submitted through Cloud Mode or the Cloud Workspace are sent to the configured Gemini service for processing.
- Logs include credential-redaction safeguards, but users should still review and redact diagnostic output before sharing it.

Report security issues privately using the process in [SECURITY.md](SECURITY.md), not in a public issue.

## Releases

Installer builds will be attached to [GitHub Releases](https://github.com/yashbhosale2403/aura-desktop-ai-agent-/releases) when they are published. If no release is available, use the source installation steps above. Packaging instructions are in the [installer directory](installer/).

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), review the [developer guide](docs/DEVELOPMENT.md), and open a pull request with the relevant tests and screenshots for UI changes.

## License

AURA is distributed under the [MIT License](LICENSE).
