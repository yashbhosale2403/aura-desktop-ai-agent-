"""
AURA Cloud Web — Rapid Command Prefixes, Reusable Productivity Workflows,
and Safe Cloud Context-to-Action Tool Dispatcher.

Replaces Windows OS hooks with genuine web-compatible productivity actions:
- Structured Markdown note generation (client downloadable .md)
- Debugging & error-triage checklists
- Sprint / development task breakdowns
- Web countdown timer / reminder payloads (triggers browser Notifications API)
- Multi-step reusable workflows
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


QUICK_COMMANDS: List[Dict[str, str]] = [
    {
        "prefix": "@debug",
        "label": "Debug Error",
        "description": "Explain traceback/terminal error and generate a step-by-step fix checklist.",
        "template": "@debug Analyze this error, explain the root cause, and create a verification checklist:",
    },
    {
        "prefix": "@code",
        "label": "Explain Code",
        "description": "Walk through architecture, edge cases, complexity, and refactor suggestions.",
        "template": "@code Explain how this code works, highlight subtle bugs, and suggest improvements:",
    },
    {
        "prefix": "@docs",
        "label": "Generate Docs",
        "description": "Turn code or specs into clean technical Markdown documentation.",
        "template": "@docs Write clear technical Markdown documentation (overview, API, examples) for:",
    },
    {
        "prefix": "@plan",
        "label": "Task Breakdown",
        "description": "Convert a goal or feature spec into prioritized actionable tasks & milestones.",
        "template": "@plan Break this goal into ordered engineering tasks, risks, and acceptance criteria:",
    },
    {
        "prefix": "@note",
        "label": "Markdown Note",
        "description": "Format ideas, meeting snippets, or summaries into an exportable Markdown note.",
        "template": "@note Structure this cleanly as a timestamped Markdown note with action items:",
    },
    {
        "prefix": "@screen",
        "label": "Inspect Screenshot",
        "description": "Analyze an uploaded/pasted screenshot (IDE, terminal errors, UI, or diagrams).",
        "template": "@screen Inspect this screenshot cleanly: identify key context, issues, and next steps.",
    },
    {
        "prefix": "@doc",
        "label": "Document Brief",
        "description": "Summarize uploaded PDF, DOCX, TXT, or Markdown and answer questions.",
        "template": "@doc Summarize key findings, decisions, and action items from the uploaded document.",
    },
]

WORKFLOW_CATALOG: Dict[str, Dict[str, Any]] = {
    "debug_triage": {
        "id": "debug_triage",
        "name": "Error & Traceback Triage",
        "category": "Developer",
        "steps": [
            "Classify error signature & likely root cause",
            "Build verification debugging checklist via tool",
            "Draft concrete fix patch & regression test steps",
        ],
        "instruction": (
            "Analyze the supplied terminal output, stack trace, screenshot, or error snippet. "
            "Call `build_debugging_checklist` with concrete verification steps, optionally call "
            "`create_markdown_note` if summarizing a postmortem, and present a clear root cause + fix."
        ),
    },
    "feature_breakdown": {
        "id": "feature_breakdown",
        "name": "Engineering Task Breakdown",
        "category": "Developer",
        "steps": [
            "Decompose specification into milestones",
            "Generate prioritized action plan & test matrix",
            "Structure exportable sprint note",
        ],
        "instruction": (
            "Break down the user's goal into crisp engineering tasks. Call `create_action_plan` "
            "with ordered tasks, priority, and owners/roles, then return a concise sprint summary."
        ),
    },
    "doc_action_brief": {
        "id": "doc_action_brief",
        "name": "Document Executive Brief",
        "category": "Productivity",
        "steps": [
            "Extract core thesis & technical constraints",
            "Structure key decisions & Markdown takeaways",
            "Generate actionable follow-up to-dos",
        ],
        "instruction": (
            "Summarize the uploaded document or meeting notes concisely. Call `create_markdown_note` "
            "with structured highlights and `create_action_plan` with clear next steps."
        ),
    },
    "tech_docs_generator": {
        "id": "tech_docs_generator",
        "name": "Technical Docs Generator",
        "category": "Developer",
        "steps": [
            "Inspect API surface, data flow & configuration",
            "Generate structured README/API documentation note",
            "Produce developer verification checklist",
        ],
        "instruction": (
            "Create clean, accurate technical Markdown documentation for the supplied code or design. "
            "Call `create_markdown_note` containing copy-ready Markdown sections."
        ),
    },
    "daily_focus_sprint": {
        "id": "daily_focus_sprint",
        "name": "Focus Sprint & Reminder",
        "category": "Productivity",
        "steps": [
            "Prioritize top 3 concrete deliverables",
            "Schedule browser focus timer reminder",
            "Prepare wrap-up note template",
        ],
        "instruction": (
            "Organize the user's tasks into a focused work sprint. Call `create_action_plan` "
            "with prioritized deliverables and `schedule_web_reminder` (e.g. 25 minutes unless specified)."
        ),
    },
}


def resolve_quick_command(raw_prompt: str) -> Tuple[Optional[str], str]:
    """Detect `@prefix` command tokens and augment instructions cleanly."""
    text = (raw_prompt or "").strip()
    lower = text.lower()
    prefix_instructions = {
        "@debug": (
            "Context Mode: DEVELOPER DEBUGGING. Explain root cause concisely, call "
            "`build_debugging_checklist` with concrete verification steps, and show fixed code."
        ),
        "@code": (
            "Context Mode: CODE EXPLANATION. Explain control flow cleanly, highlight edge cases, "
            "and recommend concrete refactors."
        ),
        "@docs": (
            "Context Mode: TECHNICAL DOCUMENTATION. Produce crisp, accurate Markdown documentation "
            "and save an exportable artifact via `create_markdown_note`."
        ),
        "@plan": (
            "Context Mode: PROJECT & TASK PLANNING. Call `create_action_plan` with ordered tasks "
            "and priorities, plus risk checks."
        ),
        "@note": (
            "Context Mode: MARKDOWN NOTE. Call `create_markdown_note` with well-organized headings, "
            "bullets, and action items."
        ),
        "@screen": (
            "Context Mode: SCREENSHOT INTELLIGENCE. Inspect visible UI, code, terminal text, or charts "
            "and provide structured findings plus actionable next steps."
        ),
        "@doc": (
            "Context Mode: DOCUMENT INTELLIGENCE. Synthesize uploaded document facts faithfully without "
            "hallucinating unsupported claims."
        ),
    }
    for prefix, guidance in prefix_instructions.items():
        if lower == prefix or lower.startswith(prefix + " ") or lower.startswith(prefix + "\n"):
            cleaned = text[len(prefix):].strip()
            return prefix, f"[{guidance}]\n\nUser request: {cleaned or 'Analyze provided context.'}"
    return None, text


class SafeWebToolDispatcher:
    """
    Stateless, sandbox-safe tool dispatcher for AURA Cloud Run.
    Only executes verifiable productivity/artifact operations—zero OS/shell execution.
    """

    @staticmethod
    def execute(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        clean_name = (tool_name or "").strip()
        payload = args if isinstance(args, dict) else {}

        if clean_name == "create_markdown_note":
            title = str(payload.get("title") or "AURA Workspace Note").strip()[:120]
            body = str(payload.get("markdown_body") or "").strip()[:12000]
            tags = [str(t).strip() for t in (payload.get("tags") or []) if str(t).strip()][:8]
            if not body:
                return {"ok": False, "error": "markdown_body cannot be empty."}
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            tag_line = f"\n> Tags: {', '.join('`' + t + '`' for t in tags)}\n" if tags else "\n"
            formatted = f"# {title}\n*Generated by AURA Cloud • {ts}*{tag_line}\n{body}"
            return {
                "ok": True,
                "artifact_type": "markdown_note",
                "title": title,
                "markdown": formatted,
                "summary": f"Prepared exportable Markdown note '{title}' ({len(formatted)} chars).",
            }

        if clean_name == "build_debugging_checklist":
            issue = str(payload.get("issue_summary") or "Debugging Triage").strip()[:180]
            raw_steps = payload.get("steps") or []
            steps = [str(s).strip() for s in raw_steps if str(s).strip()][:12]
            if not steps:
                return {"ok": False, "error": "Provide at least one concrete verification step."}
            return {
                "ok": True,
                "artifact_type": "checklist",
                "title": issue,
                "steps": [{"step": idx, "text": s, "done": False} for idx, s in enumerate(steps, start=1)],
                "summary": f"Built {len(steps)}-step debugging checklist for '{issue}'.",
            }

        if clean_name == "create_action_plan":
            goal = str(payload.get("goal") or "Action Plan").strip()[:160]
            raw_tasks = payload.get("tasks") or []
            tasks = []
            for idx, item in enumerate(raw_tasks[:15], start=1):
                if isinstance(item, dict):
                    tasks.append({
                        "order": idx,
                        "task": str(item.get("title") or item.get("task") or f"Task {idx}").strip()[:180],
                        "priority": str(item.get("priority") or "P1").strip()[:20],
                        "estimate": str(item.get("estimate") or "15m").strip()[:30],
                    })
                elif isinstance(item, str) and item.strip():
                    tasks.append({"order": idx, "task": item.strip()[:180], "priority": "P1", "estimate": "15m"})
            if not tasks:
                return {"ok": False, "error": "At least one task is required."}
            return {
                "ok": True,
                "artifact_type": "action_plan",
                "goal": goal,
                "tasks": tasks,
                "summary": f"Structured {len(tasks)}-task execution plan for '{goal}'.",
            }

        if clean_name == "schedule_web_reminder":
            try:
                seconds = max(5, min(86400, int(float(payload.get("duration_seconds") or 300))))
            except (TypeError, ValueError):
                return {"ok": False, "error": "duration_seconds must be a number between 5 and 86400."}
            label = str(payload.get("label") or "AURA Focus Reminder").strip()[:120]
            return {
                "ok": True,
                "artifact_type": "web_timer",
                "duration_seconds": seconds,
                "label": label,
                "summary": f"Prepared browser countdown reminder '{label}' ({seconds}s).",
            }

        return {"ok": False, "error": f"Tool '{clean_name}' is not supported in Cloud Run sandbox."}
