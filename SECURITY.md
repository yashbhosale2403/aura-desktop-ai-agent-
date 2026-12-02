# Security Policy

## Local Data & Privacy Architecture

AURA is engineered as a local-first Windows desktop assistant:

* **Credential Storage:** Gemini API keys are stored via Windows Credential Manager (`keyring` / DPAPI), isolated to the signed-in Windows user account.
* **Zero-Listen Hardware Default:** Microphone streams remain inactive while idle unless Push-to-Talk is pressed or the user explicitly enables the opt-in wake word inside Settings.
* **Log Redaction:** [`diagnostics/logging_config.py`](diagnostics/logging_config.py) masks API keys, bearer tokens, and secrets before writing rotating logs to `%LOCALAPPDATA%\AURA\logs\aura.log`.
* **Local Knowledge & History:** Notes, conversation transcripts, and downloaded GGUF/ONNX models remain strictly on local disk under `%APPDATA%\AURA` and HuggingFace cache directories.

## Reporting a Vulnerability

If you discover a security issue (such as credential leakage, unsafe command execution, or privilege issues):

1. **Do not** open a public issue with exploit details.
2. Open a private GitHub Security Advisory on the repository or contact the maintainer directly via GitHub (`@yashbhosale2403`).
3. Include reproduction steps, Windows version, and whether the issue occurred in Cloud or Offline mode.
