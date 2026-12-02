import io
import os
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from google import genai
from google.genai import types
from pypdf import PdfReader
from docx import Document

app = FastAPI(title="AURA Web", version="1.0.0")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MAX_UPLOAD = 8 * 1024 * 1024
_requests = defaultdict(deque)

def rate_limit(ip: str):
    now = time.time()
    q = _requests[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 12:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute.")
    q.append(now)

def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)[:30000]
    if name.endswith(".docx"):
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)[:30000]
    if name.endswith((".txt", ".md", ".csv", ".log")):
        return data.decode("utf-8", errors="replace")[:30000]
    raise HTTPException(status_code=415, detail="Supported files: PDF, DOCX, TXT, MD, CSV, LOG, PNG, JPG, JPEG, WEBP.")

@app.get("/healthz")
async def health():
    return {"status": "ok", "service": "AURA Web", "gemini_configured": bool(os.getenv("GEMINI_API_KEY"))}

@app.get("/", response_class=HTMLResponse)
async def home():
    return HTMLResponse(PAGE)

@app.post("/api/ask")
async def ask(request: Request, prompt: str = Form(...), file: Optional[UploadFile] = File(None)):
    rate_limit(request.client.host if request.client else "unknown")
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Please enter a task or question.")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="AURA is online, but the Gemini API key has not been configured yet.")
    contents = [ "You are AURA, a context-aware productivity assistant. Be practical, accurate, concise, and action-oriented. When useful, structure the answer as steps or a checklist. Never claim to have executed an action on the user's device; this web app can only generate guidance and content.\n\nUser request:\n" + prompt ]
    if file:
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(status_code=413, detail="File is too large. Maximum upload size is 8 MB.")
        filename = file.filename or "upload"
        lower = filename.lower()
        if lower.endswith((".png", ".jpg", ".jpeg", ".webp")):
            mime = file.content_type or "image/png"
            if not mime.startswith("image/"):
                raise HTTPException(status_code=415, detail="Please upload a valid image.")
            contents.append(types.Part.from_bytes(data=data, mime_type=mime))
            contents.append("Analyse this image/screenshot and relate it to the user's request.")
        else:
            extracted = extract_text(filename, data)
            contents.append("Document context (" + filename + "):\n" + extracted)
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=MODEL, contents=contents)
        return {"answer": response.text or "Gemini returned an empty response.", "model": MODEL}
    except Exception as exc:
        # Do not expose provider credentials or internal exception details.
        raise HTTPException(status_code=502, detail="Gemini request failed. Check the server's Gemini configuration and try again.")

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AURA — Context to Action</title>
<style>
:root{color-scheme:dark;--bg:#09090d;--panel:#12121a;--line:#292938;--muted:#a4a4b5;--accent:#a78bfa;--text:#f4f2fb}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 50% -20%,#292044 0,transparent 50%),var(--bg);color:var(--text);font:15px Inter,system-ui,Segoe UI,sans-serif;min-height:100vh}
main{max-width:940px;margin:auto;padding:48px 22px 64px}.brand{display:flex;align-items:center;gap:12px}.orb{width:42px;height:42px;border-radius:14px;background:linear-gradient(135deg,#c4b5fd,#6d28d9);box-shadow:0 0 34px #8b5cf655;display:grid;place-items:center;font-weight:900;color:#120c20}
h1{font-size:clamp(34px,6vw,58px);letter-spacing:-2px;margin:54px 0 12px}.grad{background:linear-gradient(90deg,#fff,#c4b5fd);background-clip:text;color:transparent}.sub{color:var(--muted);font-size:17px;max-width:650px;line-height:1.65}
.pill{display:inline-flex;border:1px solid #51416d;border-radius:99px;padding:7px 12px;color:#d8caff;font-size:12px;letter-spacing:.4px}
.panel{margin-top:34px;background:#111119eF;border:1px solid var(--line);border-radius:22px;padding:22px;box-shadow:0 24px 80px #0007}
label{display:block;font-size:13px;color:#d7d3e4;margin-bottom:10px}textarea{width:100%;min-height:145px;resize:vertical;background:#090910;border:1px solid #333346;border-radius:14px;padding:16px;color:var(--text);font:15px/1.6 inherit;outline:none}textarea:focus{border-color:var(--accent)}
.row{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-top:14px}.file{color:var(--muted);font-size:13px}input[type=file]{max-width:100%;font-size:13px;color:var(--muted)}
button{border:0;border-radius:12px;padding:12px 20px;background:linear-gradient(120deg,#c4b5fd,#8b5cf6);color:#160d29;font-weight:750;cursor:pointer}button:disabled{opacity:.55;cursor:wait}
.hint{color:var(--muted);font-size:12px;margin-top:12px}.result{display:none;margin-top:20px;border:1px solid #39334c;border-radius:16px;padding:20px;background:#0b0b12;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}.result h2{font-size:14px;color:#c4b5fd;margin:0 0 10px}.status{color:var(--muted);font-size:13px;margin-top:12px}.features{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:28px}.feature{border:1px solid var(--line);border-radius:15px;padding:16px;background:#101018}.feature b{display:block;margin-bottom:6px}.feature span{color:var(--muted);font-size:13px;line-height:1.5}footer{margin-top:34px;color:#777789;font-size:12px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}a{color:#c4b5fd;text-decoration:none}
@media(max-width:650px){main{padding-top:28px}.features{grid-template-columns:1fr}.panel{padding:16px}h1{margin-top:42px}}
</style></head><body><main>
<div class="brand"><div class="orb">A</div><div><b>AURA</b><div style="color:var(--muted);font-size:12px">CONTEXT-AWARE AI PRODUCTIVITY</div></div><span style="margin-left:auto" class="pill">GEMINI POWERED</span></div>
<h1>Your work has context.<br><span class="grad">Let AI act on it.</span></h1>
<p class="sub">AURA turns your instructions, screenshots, and documents into clear explanations, plans, notes, and next steps — powered by Google Gemini.</p>
<section class="panel"><form id="form"><label for="prompt">WHAT WOULD YOU LIKE AURA TO HELP WITH?</label><textarea id="prompt" name="prompt" placeholder="Example: Review this error screenshot, explain what went wrong, and give me a step-by-step debugging checklist..." required></textarea>
<div class="row"><div class="file"><input id="file" type="file" accept=".pdf,.docx,.txt,.md,.csv,.log,.png,.jpg,.jpeg,.webp"><div class="hint">Attach a screenshot or document · Maximum 8 MB</div></div><button id="submit" type="submit">Ask AURA ↗</button></div></form>
<div id="status" class="status" role="status"></div><div id="result" class="result"><h2>AURA RESPONSE</h2><div id="answer"></div><div style="margin-top:14px"><button type="button" id="copy" style="background:#29233b;color:#e9ddff;padding:9px 13px">Copy response</button></div></div>
</section>
<div class="features"><div class="feature"><b>◈ Context aware</b><span>Share screenshots and supported documents for grounded assistance.</span></div><div class="feature"><b>✧ Gemini reasoning</b><span>Turn natural-language requests into useful, structured guidance.</span></div><div class="feature"><b>▤ Ready to use</b><span>Create plans, checklists, study notes, and developer workflows.</span></div></div>
<footer><span>AURA · Your Desktop. Your Context. Your AI.</span><span>Built with Google Gemini</span></footer>
</main><script>
const form=document.getElementById('form'),btn=document.getElementById('submit'),statusEl=document.getElementById('status'),result=document.getElementById('result'),answer=document.getElementById('answer');
form.addEventListener('submit',async e=>{e.preventDefault();btn.disabled=true;btn.textContent='Thinking…';statusEl.textContent='AURA is analysing your request…';result.style.display='none';try{const data=new FormData();data.append('prompt',document.getElementById('prompt').value);const f=document.getElementById('file').files[0];if(f)data.append('file',f);const r=await fetch('/api/ask',{method:'POST',body:data});const j=await r.json();if(!r.ok)throw new Error(j.detail||'Request failed');answer.textContent=j.answer;result.style.display='block';statusEl.textContent='Completed with '+j.model;}catch(err){statusEl.textContent=err.message;}finally{btn.disabled=false;btn.textContent='Ask AURA ↗';}});
document.getElementById('copy').addEventListener('click',async()=>{await navigator.clipboard.writeText(answer.textContent);statusEl.textContent='Response copied.';});
</script></body></html>"""
