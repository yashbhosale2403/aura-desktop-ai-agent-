# AURA Web Companion

A lightweight browser-based companion for the AURA Windows desktop project. It uses Google Gemini for prompt-based productivity assistance and supports image/screenshot uploads plus PDF, DOCX, TXT, Markdown, CSV and LOG context.

## Run locally

```bash
cd cloudrun
python -m venv .venv
# activate the environment, then:
pip install -r requirements.txt
export GEMINI_API_KEY="your-key"  # PowerShell: $env:GEMINI_API_KEY="your-key"
uvicorn app:app --reload
```

Open http://localhost:8000. Health check: `/healthz`.

## Deploy on Render

Use the repository branch `aura-live-web`, root directory `.`, build command `pip install -r cloudrun/requirements.txt`, start command `cd cloudrun && uvicorn app:app --host 0.0.0.0 --port $PORT`, and set `GEMINI_API_KEY` as a secret environment variable. Do not commit API keys.

This web companion does not control the user's Windows desktop. Device-level automation remains in the native Windows application.
