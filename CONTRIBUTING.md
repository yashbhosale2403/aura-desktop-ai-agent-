# Contributing to AURA

Thanks for taking the time to improve AURA. Contributions are welcome across the Windows desktop application, Cloud Workspace, documentation, and showcase website.

## Before you start

1. Read the [README](README.md) to understand the product surfaces.
2. Review [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) before changing boundaries between desktop and cloud code.
3. Check open issues and pull requests to avoid duplicating active work.
4. For security vulnerabilities, follow [SECURITY.md](SECURITY.md). Do not publish exploit details in an issue.

## Development setup

The desktop application is developed and tested on Windows 10/11.

~~~powershell
git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
~~~

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for desktop, Cloud Workspace, website, and test commands.

## Working conventions

- Create a focused branch from main; use prefixes such as feat/, fix/, docs/, or chore/.
- Keep pull requests small enough to review and explain the reason for the change.
- Preserve the separation between Windows-only desktop integrations and the Linux-compatible cloudrun/ service.
- Do not commit API keys, .env files, model weights, user databases, logs, recordings, or generated build output.
- Prefer explicit error handling and user-visible feedback over silent failures.
- Add or update tests when behavior changes. Keep tests deterministic and avoid live API calls in automated tests.
- For UI changes, include before/after screenshots where practical and check keyboard navigation and accessible labels.

## Validation

Run the relevant test suite before opening a pull request.

~~~powershell
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -v
~~~

For the Cloud Workspace, install cloudrun/requirements.txt and run python -m pytest cloudrun/tests -v. For the showcase website, run npm ci and npm run build from website/.

The desktop app has Windows-specific integrations. A full desktop test run should be performed on Windows; do not treat a Linux-only run as complete validation for desktop behavior.

## Pull request expectations

A pull request should include:

- A clear summary of the user-visible or engineering impact.
- The issue it addresses, when applicable.
- Tests run and any checks that could not be run.
- Screenshots or a short recording for significant UI changes.
- Security, privacy, migration, or compatibility implications.

Please do not mark a change as fully tested when only a subset of checks has been run.