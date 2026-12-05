# Development guide

This guide covers local setup for each AURA component and the checks expected before a pull request.

## 1. Windows desktop application

### Prerequisites

- Windows 10 or Windows 11, 64-bit
- Python 3.11 or newer (CI currently validates with Python 3.12)
- Microphone and speakers/headphones for voice interaction
- A Gemini API key for Cloud Mode
- Supported local model files and appropriate hardware for offline inference

### Setup

From PowerShell:

~~~powershell
git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
~~~

If script activation is blocked in the current PowerShell session:

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
~~~

### Credentials and local models

For Cloud Mode, add the Gemini API key through **Settings → Intelligence**. During local development only, you may copy .env.example to .env and set GEMINI_API_KEY. The .env file is ignored by Git and must remain untracked.

For local inference, use **Settings → Intelligence → Manage Offline Models** to download a supported model. Model weights are intentionally not versioned in Git.

## 2. Cloud Workspace

The Cloud Workspace has its own dependency set. Use an isolated virtual environment so desktop and cloud dependencies do not interfere.

From the repository root:

~~~powershell
py -3.12 -m venv .venv-cloud
.\.venv-cloud\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r cloudrun/requirements.txt

$env:AURA_ENV="development"
$env:ALLOW_UNAUTHENTICATED_DEMO="true"
$env:GEMINI_API_KEY="your_gemini_api_key"

python -m uvicorn cloudrun.app.main:app --host 127.0.0.1 --port 8080
~~~

Open <http://127.0.0.1:8080>. The health endpoint is <http://127.0.0.1:8080/healthz>.

The unauthenticated demo flag is for local development only. Do not use it as the access-control configuration for an internet-facing deployment. Follow [cloudrun/docs/DEPLOYMENT.md](../cloudrun/docs/DEPLOYMENT.md) and [cloudrun/docs/SECURITY.md](../cloudrun/docs/SECURITY.md) before deploying.

## 3. Showcase website

The website is a Vite application in website/.

~~~powershell
cd website
npm ci
npm run dev
~~~

Validate a production build with:

~~~powershell
npm run build
npm run preview
~~~

The production output is generated in website/dist/ and should not be committed.

## 4. Tests

### Desktop tests (Windows recommended)

~~~powershell
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -v
~~~

The desktop application relies on Windows APIs and audio integrations. Run the full desktop test suite on Windows when validating desktop changes.

### Cloud Workspace tests

Install cloudrun/requirements.txt, then run:

~~~powershell
python -m pytest cloudrun/tests -v
~~~

The automated tests use fake Gemini clients and do not require a live API key. A live connectivity test is skipped unless GEMINI_API_KEY is present.

### CI coverage

GitHub Actions runs independent jobs for the desktop test selection on Windows, Cloud Workspace tests on Ubuntu, and the website type-check/build on Ubuntu. The exact command list is maintained in .github/workflows/ci.yml.

## 5. Build the Windows installer

The build scripts are in installer/.

~~~powershell
python installer/build_exe.py
~~~

To compile the per-user installer, install Inno Setup 6 and run:

~~~powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\installer.iss
~~~

Review installer/installer.iss and installer/build_exe.py before changing packaging behavior. Build output is generated under ignored output directories.

## 6. Repository hygiene

Before opening a pull request:

- Run the tests relevant to the changed component.
- Keep .env, API keys, tokens, user data, model weights, recordings, logs, and build output out of commits.
- Update docs when setup steps, environment variables, or runtime boundaries change.
- Include screenshots for material UI changes.
- State exactly which tests were run and identify any validation you could not perform.