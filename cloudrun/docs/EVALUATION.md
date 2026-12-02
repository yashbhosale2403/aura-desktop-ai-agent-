# Interaction Overhead Evaluation — AURA Cloud Workspace

Evaluates whether AURA's **Quick Commands**, **Context-Aware Reasoning**, and **Multi-Step Workflows** genuinely reduce interaction overhead compared to traditional multi-prompt AI chat on equivalent tasks.

Harness: [`cloudrun/eval/evaluate_overhead.py`](../eval/evaluate_overhead.py)

---

## 1. Benchmark Tasks Evaluated

1. **Error Triage & Verification Checklist:** Diagnose a `ModuleNotFoundError` traceback and produce an interactive verification checklist.
2. **Feature Spec → Action Plan & Markdown Brief:** Convert a Cloud Run feature brief into a prioritized sprint plan and exportable Markdown note.

---

## 2. Live Measured Results (`gemini-3.5-flash-lite`, `mode: live-gemini`)

Recorded directly from `python cloudrun/eval/evaluate_overhead.py --live` executing against FastAPI + live Google Gemini API:

| Mode | Avg Interaction Steps | Avg Prompts | Avg Tool Calls | Avg Wall Time (ms) | Success Rate | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Traditional Multi-Prompt** | `4.0` | `2.0` | `0.0` | `5104.96 ms` | `100%` | `0` |
| **AURA Quick Command (`@debug`, `@plan`)** | `2.0` | `1.0` | `2.0` | `11236.74 ms` | `100%` | `0` |
| **AURA Context-Aware Single Turn** | `2.0` | `1.0` | `1.5` | `2813.09 ms` | `100%` | `0` |
| **AURA Multi-Step Workflow (`/api/workflow`)** | `1.0` | `1.0` | `1.0` | `2505.84 ms` | `100%` | `0` |

### Key Empirical Observations
* **75% Reduction in User Steps:** Multi-step workflows (`1.0` click/step, `1.0` prompt) cut manual interaction steps from `4.0` down to `1.0` and also halved total server round-trip wall time (`2505.84 ms` vs `5104.96 ms`) while automatically generating verified checklist/plan artifacts (`1.0`–`1.5` tool calls vs `0.0`).
* **Real Tradeoff Found in Live Run:** In Task 1 under `aura_quick_command`, Gemini took `17772.71 ms` on that live turn while Task 2 with 3 tool calls completed in `4700.78 ms`, pulling up the quick-command mean latency even though prompt count dropped from `2` to `1`. Tighter `max_output_tokens` and single-round tool prompting are effective ways to stabilize `@debug` tail latency.

---

## 3. Reproducing Locally

```powershell
# Deterministic offline FastAPI harness
python cloudrun/eval/evaluate_overhead.py

# Live Gemini benchmark (requires GEMINI_API_KEY env var)
$env:GEMINI_API_KEY="your_key"
python cloudrun/eval/evaluate_overhead.py --live
```
