import os
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from google import genai
from google.genai import types

app = FastAPI(title="AURA Web Workspace", version="0.1.0")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    "image/png", "image/jpeg", "image/webp",
    "application/pdf", "text/plain", "text/markdown"
}

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AURA — Context to Action</title>
<style>
:root{color-scheme:dark;--bg:#0b0b12;--panel:#151521;--line:#29293b;--text:#f4f2ff;--muted:#aaa6bd;--accent:#a78bfa}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 80% 0,#282044 0,transparent 38%),var(--bg);color:var(--text);font:16px/1.55 Inter,system-ui,sans-serif}
main{max-width:900px;margin:7vh auto;padding:24px}.brand{color:var(--accent);letter-spacing:.18em;font-size:12px;font-weight:700}
h1{font-size:clamp(36px,7vw,64px);line-height:1.02;margin:14px 0}p{color:var(--muted)}
.panel{background:#151521eF;border:1px solid var(--line);border-radius:20px;padding:22px;margin-top:28px}
label{display:block;font-weight:600;margin:14px 0 8px}textarea,input{width:100%;background:#0d0d16;border:1px solid var(--line);border-radius:12px;color:var(--text);padding:14px;font:inherit}
textarea{min-height:130px;resize:vertical}input[type=file]{padding:12px}
button{margin-top:18px;background:var(--accent);color:#171224;border:0;border-radius:12px;padding:13px 20px;font-weight:800;cursor:pointer}
button:disabled{opacity:.55;cursor:wait}.result{white-space:pre-wrap;background:#0d0d16;border:1px solid var(--line);border-radius:12px;padding:18px;margin-top:20px;min-height:70px}
small{color:var(--muted)}.footer{font-size:12px;margin-top:24px}
</style>
</head>
<body><main>
<div class="brand">A U R A / WEB WORKSPACE</div>
<h1>Your context.<br>Your AI. Your action.</h1>
<p>Give AURA a task and optional screenshot or document. Gemini analyses the context and returns a practical next-step plan.</p>
<section class="panel">
<form id="task-form">
<label for="task">What do you want AURA to help with?</label>
<textarea id="task" name="task" required placeholder="Example: Review this error screenshot, explain the likely cause, and give me a debugging checklist."></textarea>
<label for="context">Add a screenshot or supported document (optional)</label>
<input id="context" name="file" type="file" accept="image/png,image/jpeg,image/webp,application/pdf,text/plain,text/markdown">
<small>PNG, JPG, WEBP, PDF, TXT or Markdown. Maximum 10 MB.</small><br>
<button id="submit" type="submit">Analyse with Gemini</button>
</form>
<div id="result" class="result" aria-live="polite">Your analysis will appear here.</div>
</section>
<p class="footer">AURA prototype · Gemini-powered context analysis. Review suggestions before taking action.</p>
</main>
<script>
const form=document.getElementById('task-form'),button=document.getElementById('submit'),result=document.getElementById('result');
form.addEventListener('submit',async e=>{
 e.preventDefault();button.disabled=true;button.textContent='Analysing…';result.textContent='AURA is analysing your request and context…';
 try{const data=new FormData(form);const response=await fetch('/api/analyze',{method:'POST',body:data});const body=await response.json();if(!response.ok)throw new Error(body.detail||'Request failed');result.textContent=body.analysis;}
 catch(err){result.textContent='Error: '+err.message;}
 finally{button.disabled=false;button.textContent='Analyse with Gemini';}
});
</script>
</body></html>"""


@app.get("/", response_class=HTMLResponse)
async def home():
    return PAGE


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "aura-web-workspace"}


@app.post("/api/analyze")
async def analyze(task: str = Form(...), file: UploadFile | None = File(default=None)):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="Gemini is not configured. Set GEMINI_API_KEY as a Cloud Run secret.")

    task = task.strip()
    if not task:
        raise HTTPException(status_code=400, detail="Please enter a task.")

    contents: list = [
        "You are AURA, a context-aware productivity and developer assistant. "
        "Analyse the user's request and supplied context. Be precise, distinguish "
        "observations from assumptions, and return actionable steps. Do not claim "
        "to have executed desktop actions. If the user asks for code debugging, "
        "explain the likely cause and provide a concise verification checklist.\n\n"
        f"User request:\n{task}"
    ]

    if file is not None and file.filename:
        mime_type = file.content_type or "application/octet-stream"
        if mime_type not in ALLOWED_TYPES:
            raise HTTPException(status_code=415, detail="Unsupported file type. Upload an image, PDF, TXT, or Markdown file.")
        raw = await file.read()
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds the 10 MB limit.")
        if mime_type.startswith("text/"):
            try:
                contents.append(raw.decode("utf-8"))
            except UnicodeDecodeError:
                raise HTTPException(status_code=400, detail="Text file must be UTF-8 encoded.")
        else:
            contents.append(types.Part.from_bytes(data=raw, mime_type=mime_type))

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=contents,
        )
        return {"analysis": response.text or "Gemini returned an empty response."}
    except Exception as exc:
        # Avoid returning provider details or credentials to the browser.
        raise HTTPException(status_code=502, detail="Gemini request failed. Check the server logs and API configuration.") from exc
