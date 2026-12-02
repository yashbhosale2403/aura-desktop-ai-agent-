# Security Architecture & Known Limitations

## 1. Security Review Controls Implemented

* **Server-Side Secrets Only:** `GEMINI_API_KEY` and `AURA_ACCESS_TOKEN` are resolved exclusively from environment variables or Google Secret Manager (`cloudrun/app/config.py`). They are never served in `/api/config`, HTML, JS, source maps, or Git history.
* **Log Redaction (`SensitiveDataFilter`):** Masks `AIzaSy...`, `Bearer ...`, and `api_key`/`token`/`password` patterns before emitting logs to Cloud Logging.
* **Fail-Closed Access Control:** In `AURA_ENV=production`, if neither `AURA_ACCESS_TOKEN` nor `ALLOW_UNAUTHENTICATED_DEMO=true` is set, AI routes return `503`. When `AURA_ACCESS_TOKEN` is configured, constant-time `hmac.compare_digest` verification protects all Gemini endpoints.
* **Abuse & Credit Protection:** Sliding-window per-IP rate limiting (`RATE_LIMIT_PER_MINUTE=20`), global instance daily cap (`DAILY_AI_REQUEST_CAP=400`), and `GEMINI_MAX_OUTPUT_TOKENS` limit runaway usage.
* **Strict File Upload Validation:**
  * Extension allowlists (`.png/.jpg/.jpeg/.webp` images, `.pdf/.docx/.txt/.md` docs).
  * Hard byte-size limits read cleanly (`5 MB` images / `10 MB` documents).
  * Magic-byte inspection rejects spoofed `.exe`/scripts renamed to `.png`, `.pdf`, or `.docx`.
  * Uploads stay strictly in memory—never saved to shared public storage or returned unescaped.
* **No Arbitrary Code or OS Execution:** `SafeWebToolDispatcher` supports only 4 curated structured productivity tools (`create_markdown_note`, `build_debugging_checklist`, `create_action_plan`, `schedule_web_reminder`). Zero `subprocess`, `eval`, or Windows COM hooks exist in `cloudrun/`.
* **Hardened HTTP Headers & XSS Protection:** `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and strict `Content-Security-Policy`; frontend escapes all HTML before rendering Markdown.

---

## 2. Known Limitations

1. **No Remote Control of Local PC:** Unlike the Windows Desktop app (`ai/system_actions.py`), Cloud Run runs in Google's cloud sandbox and cannot launch local Windows apps, capture desktop screenshots automatically, or modify PC volume/brightness/registry. Users upload/paste screenshots and files explicitly.
2. **In-Memory Rate Limiter Scope:** `RateLimiter` enforces limits per Cloud Run container instance (`--max-instances=3`). Multi-instance global strict limits require Memorystore/Redis or Cloud Armor WAF.
3. **Stateless Browser History:** Conversations, checklists, and exported notes live in the user's browser session (privacy-friendly, zero PII stored server-side).
4. **Local CLI / Docker Missing on Current Workstation:** At build time, `gcloud` CLI and `docker` were not installed locally on this Windows machine, so live Cloud Run deployment awaits installing `gcloud` and selecting a billing-enabled GCP project (`cloudrun/deploy.ps1`).
