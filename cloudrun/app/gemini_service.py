"""
Google Gemini Service Layer for AURA Cloud Run Workspace.
Uses the official Google Gen AI SDK (`google-genai`) exclusively on the server:
- Natural-language + Context-to-Action tool-calling loop
- Multimodal screenshot intelligence (error stacks, IDE views, terminals, diagrams)
- Document question answering & workflow orchestration
- Bounded retries with jittered exponential backoff & safe error sanitization
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from cloudrun.app.config import Settings
from cloudrun.app.workflows import SafeWebToolDispatcher

logger = logging.getLogger("AURA.Cloud.Gemini")

SYSTEM_PROMPT = (
    "You are AURA Cloud Workspace, a senior engineering and productivity AI agent running on Google Cloud Run.\n"
    "Operate strictly according to the Context-to-Action cycle:\n"
    "1. Understand the user's intent and any attached screenshot, document text, or code snippet.\n"
    "2. Reason accurately without fabricating unseen files, errors, or remote Windows actions.\n"
    "3. Note honestly that this web workspace cannot execute shell commands on or control the user's local Windows PC.\n"
    "4. When structured deliverables help (checklists, sprint plans, Markdown notes, browser timers), invoke the appropriate tool cleanly.\n"
    "5. Verify tool outputs and respond in clear, well-structured Markdown with actionable insights."
)


def build_web_tool_declarations() -> types.Tool:
    """Declare stateless, Cloud Run-safe function tools for Context-to-Action execution."""
    return types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="create_markdown_note",
                description="Generate a structured, exportable Markdown note or technical documentation artifact.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "title": types.Schema(type="STRING", description="Concise note heading."),
                        "markdown_body": types.Schema(type="STRING", description="Clean Markdown content."),
                        "tags": types.Schema(
                            type="ARRAY",
                            items=types.Schema(type="STRING"),
                            description="Up to 5 short topic tags.",
                        ),
                    },
                    required=["title", "markdown_body"],
                ),
            ),
            types.FunctionDeclaration(
                name="build_debugging_checklist",
                description="Create a structured debugging/verification checklist for an error or failure.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "issue_summary": types.Schema(type="STRING", description="Short summary of the bug/error."),
                        "steps": types.Schema(
                            type="ARRAY",
                            items=types.Schema(type="STRING"),
                            description="Ordered concrete debugging or fix verification steps.",
                        ),
                    },
                    required=["issue_summary", "steps"],
                ),
            ),
            types.FunctionDeclaration(
                name="create_action_plan",
                description="Break down a task, feature, or meeting summary into prioritized actionable tasks.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "goal": types.Schema(type="STRING", description="Overall objective."),
                        "tasks": types.Schema(
                            type="ARRAY",
                            items=types.Schema(
                                type="OBJECT",
                                properties={
                                    "title": types.Schema(type="STRING"),
                                    "priority": types.Schema(type="STRING"),
                                    "estimate": types.Schema(type="STRING"),
                                },
                                required=["title"],
                            ),
                            description="Prioritized list of tasks.",
                        ),
                    },
                    required=["goal", "tasks"],
                ),
            ),
            types.FunctionDeclaration(
                name="schedule_web_reminder",
                description="Return a validated browser countdown timer payload for the client UI Notification API.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "duration_seconds": types.Schema(type="NUMBER", description="Seconds until browser alert."),
                        "label": types.Schema(type="STRING", description="Short reminder message."),
                    },
                    required=["duration_seconds", "label"],
                ),
            ),
        ]
    )


@dataclass
class AgentResult:
    answer_markdown: str
    model: str
    latency_ms: int
    tool_calls_count: int = 0
    prompt_turns: int = 1
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    execution_trace: List[Dict[str, Any]] = field(default_factory=list)


class GeminiWorkspaceService:
    """Server-side orchestrator wrapping `google-genai` multimodal + function-calling flows."""

    def __init__(self, settings: Settings, client: Optional[Any] = None):
        self.settings = settings
        self._explicit_client = client
        self._cached_client: Optional[Any] = None

    def _get_client(self) -> Any:
        if self._explicit_client is not None:
            return self._explicit_client
        if self._cached_client is not None:
            return self._cached_client
        api_key = self.settings.resolve_gemini_api_key()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured on the server.")
        self._cached_client = genai.Client(api_key=api_key)
        return self._cached_client

    def is_configured(self) -> bool:
        if self._explicit_client is not None:
            return True
        return bool(self.settings.resolve_gemini_api_key())

    def _call_with_retry(self, client: Any, contents: Any, config: types.GenerateContentConfig) -> Any:
        """Execute Gemini generate_content with bounded retries and automatic model fallback on 404."""
        last_exc: Optional[Exception] = None
        backoff_schedule = (0.4, 1.0)
        active_model = self.settings.gemini_model
        fallback_models = [
            m for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash") if m != active_model
        ]
        for attempt in range(len(backoff_schedule) + 2):
            try:
                return client.models.generate_content(
                    model=active_model,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if ("404" in msg or "not_found" in msg or "no longer available" in msg) and fallback_models:
                    active_model = fallback_models.pop(0)
                    logger.warning("Primary Gemini model unavailable; falling back to '%s'.", active_model)
                    self.settings.gemini_model = active_model
                    continue
                is_transient = any(
                    tok in msg for tok in ("429", "503", "resource exhausted", "timeout", "temporarily unavailable")
                )
                if not is_transient or attempt >= len(backoff_schedule):
                    raise
                time.sleep(backoff_schedule[attempt])
        raise last_exc  # pragma: no cover

    def run_agent(
        self,
        user_prompt: str,
        context_text: str = "",
        history: Optional[List[Dict[str, str]]] = None,
        image_bytes: Optional[bytes] = None,
        image_mime: Optional[str] = None,
        enable_tools: bool = True,
        quick_prefix: Optional[str] = None,
    ) -> AgentResult:
        """
        Execute the full Context-to-Action loop using Gemini API + verified tool execution.
        """
        t0 = time.perf_counter()
        client = self._get_client()

        trace: List[Dict[str, Any]] = [
            {"stage": "intent", "detail": f"Received request ({quick_prefix or 'natural'})"},
        ]

        contents: List[types.Content] = []
        if history:
            for turn in history[-8:]:
                role = "user" if turn.get("role") == "user" else "model"
                txt = (turn.get("content") or "").strip()
                if txt:
                    contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt[:3000])]))

        user_parts: List[types.Part] = []
        if image_bytes and image_mime:
            user_parts.append(types.Part.from_bytes(data=image_bytes, mime_type=image_mime))
            trace.append({"stage": "context", "detail": f"Attached multimodal screenshot ({image_mime}, {len(image_bytes)} B)"})

        full_text_blocks: List[str] = []
        if context_text.strip():
            full_text_blocks.append(f"[Supplied Workspace Context]\n{context_text.strip()[:28000]}")
            trace.append({"stage": "context", "detail": f"Attached text/document context ({len(context_text.strip())} chars)"})
        full_text_blocks.append(user_prompt.strip())
        user_parts.append(types.Part.from_text(text="\n\n".join(full_text_blocks)))

        contents.append(types.Content(role="user", parts=user_parts))

        cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.25,
            max_output_tokens=self.settings.gemini_max_output_tokens,
            tools=[build_web_tool_declarations()] if enable_tools else None,
        )

        artifacts: List[Dict[str, Any]] = []
        tool_calls_count = 0
        final_text = ""

        for round_idx in range(3):
            response = self._call_with_retry(client, contents, cfg)
            fn_calls = getattr(response, "function_calls", None) or []

            if not fn_calls:
                final_text = (getattr(response, "text", None) or "").strip()
                if final_text:
                    trace.append({"stage": "report", "detail": f"Generated verified response (round {round_idx + 1})"})
                break

            # Append model turn cleanly if candidates are present
            candidates = getattr(response, "candidates", None) or []
            if candidates and getattr(candidates[0], "content", None):
                contents.append(candidates[0].content)

            fn_response_parts: List[types.Part] = []
            for fc in fn_calls[:4]:
                t_name = getattr(fc, "name", "") or ""
                t_args = dict(getattr(fc, "args", None) or {})
                tool_calls_count += 1
                trace.append({"stage": "reason", "detail": f"Gemini selected tool `{t_name}`"})
                exec_res = SafeWebToolDispatcher.execute(t_name, t_args)
                trace.append({
                    "stage": "verify",
                    "detail": f"Executed `{t_name}` -> {'ok' if exec_res.get('ok') else 'error'}",
                })
                if exec_res.get("ok"):
                    artifacts.append(exec_res)
                fn_response_parts.append(
                    types.Part.from_function_response(name=t_name, response=exec_res)
                )

            contents.append(types.Content(role="user", parts=fn_response_parts))

        if not final_text and artifacts:
            summaries = [a.get("summary") for a in artifacts if a.get("summary")]
            final_text = "\n".join(f"- {s}" for s in summaries) or "Completed workspace action."
            trace.append({"stage": "report", "detail": "Synthesized summary from executed tool artifacts"})

        if not final_text:
            final_text = "I completed the request, though Gemini returned no additional narrative."

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return AgentResult(
            answer_markdown=final_text,
            model=self.settings.gemini_model,
            latency_ms=elapsed_ms,
            tool_calls_count=tool_calls_count,
            prompt_turns=1,
            artifacts=artifacts,
            execution_trace=trace,
        )
