# Contributing to AURA

Thanks for helping improve **AURA**!

## Development Setup (Windows 10 / 11)

```powershell
git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Running the Test Suite

Always constrain OpenBLAS/OMP thread pools on Windows before running pytest:

```powershell
$env:OPENBLAS_NUM_THREADS="1"; $env:OMP_NUM_THREADS="1"; pytest -v
```

For headless / CI UI runs:

```powershell
$env:QT_QPA_PLATFORM="offscreen"; $env:OPENBLAS_NUM_THREADS="1"; $env:OMP_NUM_THREADS="1"; pytest tests/test_ui_improvements.py -v
```

## UI & Packaging Notes

* **No `PySide6.QtSvg`:** `installer/build_exe.py` excludes `QtSvg` to keep the PyInstaller bundle slim. Draw all icons and controls via `QPainter` in [`ui/ui_kit.py`](ui/ui_kit.py).
* **No Secrets:** Never commit API keys, `.env`, `.gguf`/`.onnx` weights, or `%APPDATA%` databases.

## Pull Request Checklist

- [ ] Code stays focused, readable, and matches existing style
- [ ] New UI controls respect Windows dark DWM framing (`apply_dark_dwm_frame`)
- [ ] Relevant `pytest` suites pass locally after your final edit
- [ ] No generated artifacts (`dist/`, `build/`, logs, scratch files) are staged
