# AURA architecture

This document describes the main runtime boundaries in the repository. It is intended to help contributors make changes without coupling Windows-specific desktop features to the optional cloud service.

## Product surfaces

| Surface | Source directory | Runtime | Responsibility |
| --- | --- | --- | --- |
| Windows desktop | Repository root and ui/, app/, audio/, keyboard/, ai/, etc. | Windows 10/11 | Local desktop interaction, voice, screen context, system tools, and local history |
| Cloud Workspace | cloudrun/ | Python service on Linux or locally | Browser-based chat, document processing, and structured productivity workflows |
| Showcase website | website/ | Static web build | Product presentation and UI previews |

## Desktop application

The desktop entry point is main.py. It configures process-level settings and logging, creates the Qt application, and starts the application coordinator.

~~~mermaid
flowchart TD
    Entry["main.py"] --> Lifecycle["app/application.py"]
    Lifecycle --> Controller["controllers/push_to_talk.py"]
    Controller --> Audio["audio/"]
    Controller --> Router["ai/hybrid_router.py"]
    Router --> Gemini["ai/gemini_live.py"]
    Router --> Local["ai/local_engine.py"]
    Controller --> Actions["ai/system_actions.py"]
    Actions --> Productivity["productivity/"]
    Lifecycle --> UI["ui/"]
    Lifecycle --> Settings["settings/"]
    Controller --> History["history/"]
    History --> Store["Local JSON / SQLite"]
    Security["security/credential_manager.py"] --> Gemini
~~~

Important boundaries:

- ui/ owns the PySide6 interface. Keep reusable visual components in the UI layer.
- app/ owns lifecycle and application coordination.
- controllers/ coordinates push-to-talk state and interactions between subsystems.
- audio/ and keyboard/ contain Windows desktop integrations and should not be imported by the cloud service.
- ai/ routes requests to cloud or local intelligence and exposes the desktop tool layer.
- security/, settings/, and history/ own credentials, configuration, and local state.

## Cloud Workspace

The optional Cloud Workspace is implemented independently in cloudrun/. It uses FastAPI routes, a Gemini service adapter, document parsing, configuration, and a constrained web-tool dispatcher.

~~~mermaid
flowchart LR
    Browser["Browser UI"] --> API["FastAPI routes"]
    API --> Guard["Authentication · limits · validation"]
    Guard --> Docs["Document processor"]
    Guard --> Flow["Safe workflow dispatcher"]
    Docs --> Gemini["Gemini service"]
    Flow --> Gemini
    Gemini --> Provider["Gemini API"]
    Secrets["Environment / Secret Manager"] -.-> API
~~~

The Cloud Workspace is not a remote-control tunnel into the desktop application. It cannot invoke local Windows APIs, capture the desktop automatically, or launch applications on the user's PC. Browser uploads and prompts are explicitly sent to the configured Gemini service.

## Change guidance

- Keep platform-specific modules isolated. Do not import PySide6, Win32 APIs, microphone drivers, or the local inference engine from cloudrun/.
- Keep cloud request handlers stateless. Do not rely on a container's local filesystem for persistent user state.
- Validate uploaded files by size, extension, and content before processing.
- Keep secrets server-side and redact sensitive values from logs.
- Add tests for new route behavior, validation rules, and security-sensitive changes.
- Update this document when a change materially alters module ownership or runtime boundaries.