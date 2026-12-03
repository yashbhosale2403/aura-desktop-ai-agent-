(() => {
  "use strict";

  const state = {
    quickCommands: [],
    workflows: [],
    history: [],
    screenshotFile: null,
    documentFile: null,
    lastAnswerMarkdown: "",
    authRequired: false,
    accessToken: sessionStorage.getItem("aura_access_token") || "",
    activeTimers: [],
  };

  const els = {
    statusPill: document.getElementById("statusPill"),
    btnCmdPalette: document.getElementById("btnCmdPalette"),
    btnAccessGate: document.getElementById("btnAccessGate"),
    btnClearSession: document.getElementById("btnClearSession"),
    quickChips: document.getElementById("quickChips"),
    workflowList: document.getElementById("workflowList"),
    promptInput: document.getElementById("promptInput"),
    contextInput: document.getElementById("contextInput"),
    contextAccordion: document.getElementById("contextAccordion"),
    chkTools: document.getElementById("chkTools"),
    btnSend: document.getElementById("btnSend"),
    answerView: document.getElementById("answerView"),
    traceBar: document.getElementById("traceBar"),
    metaStats: document.getElementById("metaStats"),
    loadingBanner: document.getElementById("loadingBanner"),
    loadingText: document.getElementById("loadingText"),
    errorBanner: document.getElementById("errorBanner"),
    btnCopyAnswer: document.getElementById("btnCopyAnswer"),
    btnDownloadAnswer: document.getElementById("btnDownloadAnswer"),
    screenshotDropzone: document.getElementById("screenshotDropzone"),
    screenshotInput: document.getElementById("screenshotInput"),
    screenshotEmpty: document.getElementById("screenshotEmpty"),
    screenshotPreviewWrap: document.getElementById("screenshotPreviewWrap"),
    screenshotThumb: document.getElementById("screenshotThumb"),
    screenshotName: document.getElementById("screenshotName"),
    btnRemoveScreenshot: document.getElementById("btnRemoveScreenshot"),
    documentDropzone: document.getElementById("documentDropzone"),
    documentInput: document.getElementById("documentInput"),
    documentEmpty: document.getElementById("documentEmpty"),
    documentPreviewWrap: document.getElementById("documentPreviewWrap"),
    documentName: document.getElementById("documentName"),
    btnRemoveDocument: document.getElementById("btnRemoveDocument"),
    artifactTray: document.getElementById("artifactTray"),
    artifactCount: document.getElementById("artifactCount"),
    timelineList: document.getElementById("timelineList"),
    maxImgMb: document.getElementById("maxImgMb"),
    maxDocMb: document.getElementById("maxDocMb"),
    paletteBackdrop: document.getElementById("paletteBackdrop"),
    paletteSearch: document.getElementById("paletteSearch"),
    paletteItems: document.getElementById("paletteItems"),
    btnClosePalette: document.getElementById("btnClosePalette"),
    tokenBackdrop: document.getElementById("tokenBackdrop"),
    tokenInput: document.getElementById("tokenInput"),
    btnSaveToken: document.getElementById("btnSaveToken"),
    btnCancelToken: document.getElementById("btnCancelToken"),
  };

  function escapeHtml(str) {
    return (str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderSafeMarkdown(md) {
    const blocks = [];
    const fenced = (md || "").replace(/```([a-zA-Z0-9_+-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
      const idx = blocks.length;
      const hdr = lang ? `<div style="color:#9d95b5;font-size:10px;margin-bottom:4px;">${escapeHtml(lang)}</div>` : "";
      blocks.push(`<pre>${hdr}<code>${escapeHtml(code.trim())}</code></pre>`);
      return `@@CODE_${idx}@@`;
    });

    let html = escapeHtml(fenced)
      .replace(/^### (.+)$/gm, "<h4>$1</h4>")
      .replace(/^## (.+)$/gm, "<h3>$1</h3>")
      .replace(/^# (.+)$/gm, "<h2>$1</h2>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/^- (.+)$/gm, "• $1")
      .replace(/\n/g, "<br/>");

    blocks.forEach((b, i) => {
      html = html.replace(`@@CODE_${i}@@`, b);
    });
    return html;
  }

  function authHeaders(extra = {}) {
    const h = { ...extra };
    if (state.accessToken) {
      h["X-AURA-Token"] = state.accessToken;
    }
    return h;
  }

  async function initWorkspace() {
    try {
      const res = await fetch("/api/config");
      const cfg = await res.json();
      state.quickCommands = cfg.quick_commands || [];
      state.workflows = cfg.workflows || [];
      state.authRequired = Boolean(cfg.auth_required);
      els.maxImgMb.textContent = cfg.max_image_mb || 5;
      els.maxDocMb.textContent = cfg.max_document_mb || 10;

      if (cfg.gemini_configured) {
        els.statusPill.textContent = `● Gemini Ready (${cfg.model})`;
        els.statusPill.className = "status-pill ok";
      } else {
        els.statusPill.textContent = "● Server Gemini Key Missing";
        els.statusPill.className = "status-pill warn";
      }

      if (state.authRequired) {
        els.btnAccessGate.classList.remove("hidden");
        if (!state.accessToken) {
          els.tokenBackdrop.classList.remove("hidden");
        }
      }

      renderQuickChips();
      renderWorkflows();
    } catch (_err) {
      els.statusPill.textContent = "● Server Unreachable";
      els.statusPill.className = "status-pill warn";
    }
  }

  function renderQuickChips() {
    els.quickChips.innerHTML = "";
    state.quickCommands.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip-btn";
      btn.textContent = `${item.prefix} · ${item.label}`;
      btn.title = item.description;
      btn.addEventListener("click", () => applyCommandTemplate(item.prefix));
      els.quickChips.appendChild(btn);
    });
  }

  function renderWorkflows() {
    els.workflowList.innerHTML = "";
    state.workflows.forEach((wf) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "workflow-item";
      btn.innerHTML = `<strong>${escapeHtml(wf.name)}</strong><span>${escapeHtml(wf.category)} · ${wf.steps.length} steps</span>`;
      btn.addEventListener("click", () => triggerWorkflow(wf));
      els.workflowList.appendChild(btn);
    });
  }

  function applyCommandTemplate(prefix) {
    const cur = els.promptInput.value.trim();
    if (!cur.toLowerCase().startsWith(prefix)) {
      els.promptInput.value = `${prefix} ${cur}`.trim() + " ";
    }
    els.promptInput.focus();
  }

  function setScreenshotFile(file) {
    if (!file) return;
    state.screenshotFile = file;
    els.screenshotName.textContent = file.name || "pasted-screenshot.png";
    const reader = new FileReader();
    reader.onload = (ev) => {
      els.screenshotThumb.src = ev.target.result;
      els.screenshotEmpty.classList.add("hidden");
      els.screenshotPreviewWrap.classList.remove("hidden");
    };
    reader.readAsDataURL(file);
  }

  function clearScreenshot() {
    state.screenshotFile = null;
    els.screenshotInput.value = "";
    els.screenshotPreviewWrap.classList.add("hidden");
    els.screenshotEmpty.classList.remove("hidden");
  }

  function setDocumentFile(file) {
    if (!file) return;
    state.documentFile = file;
    els.documentName.textContent = file.name;
    els.documentEmpty.classList.add("hidden");
    els.documentPreviewWrap.classList.remove("hidden");
  }

  function clearDocument() {
    state.documentFile = null;
    els.documentInput.value = "";
    els.documentPreviewWrap.classList.add("hidden");
    els.documentEmpty.classList.remove("hidden");
  }

  function setBusy(isBusy, message = "Reasoning with Gemini & verifying actions...") {
    els.btnSend.disabled = isBusy;
    els.loadingText.textContent = message;
    els.loadingBanner.classList.toggle("hidden", !isBusy);
    if (isBusy) {
      els.errorBanner.classList.add("hidden");
    }
  }

  function showError(msg) {
    els.errorBanner.textContent = msg;
    els.errorBanner.classList.remove("hidden");
  }

  function renderArtifacts(artifacts) {
    if (!artifacts || !artifacts.length) return;
    if (els.artifactTray.querySelector(".muted-note")) {
      els.artifactTray.innerHTML = "";
    }
    artifacts.forEach((art) => {
      const card = document.createElement("div");
      card.className = "artifact-card";

      if (art.artifact_type === "checklist") {
        card.innerHTML = `<h4>✔ ${escapeHtml(art.title)}</h4>`;
        (art.steps || []).forEach((st) => {
          const row = document.createElement("label");
          row.className = "check-row";
          row.innerHTML = `<input type="checkbox" /> <span>${escapeHtml(st.text)}</span>`;
          card.appendChild(row);
        });
      } else if (art.artifact_type === "action_plan") {
        card.innerHTML = `<h4>📋 ${escapeHtml(art.goal)}</h4>`;
        (art.tasks || []).forEach((t) => {
          const row = document.createElement("label");
          row.className = "check-row";
          row.innerHTML = `<input type="checkbox" /> <span>[${escapeHtml(t.priority)}] ${escapeHtml(t.task)}</span>`;
          card.appendChild(row);
        });
      } else if (art.artifact_type === "markdown_note") {
        const dlBtn = document.createElement("button");
        dlBtn.type = "button";
        dlBtn.className = "btn btn-small";
        dlBtn.textContent = "Download .md";
        dlBtn.addEventListener("click", () => downloadMarkdown(art.title, art.markdown));
        card.innerHTML = `<h4>📝 ${escapeHtml(art.title)}</h4>`;
        card.appendChild(dlBtn);
      } else if (art.artifact_type === "web_timer") {
        const secs = Number(art.duration_seconds || 300);
        const timerLbl = document.createElement("div");
        timerLbl.textContent = `⏱ ${art.label} (${secs}s remaining)`;
        card.appendChild(timerLbl);
        startBrowserTimer(secs, art.label, timerLbl);
      }
      els.artifactTray.prepend(card);
    });
    els.artifactCount.textContent = `${els.artifactTray.children.length} active`;
  }

  function startBrowserTimer(seconds, label, labelEl) {
    let remaining = seconds;
    const id = setInterval(() => {
      remaining -= 1;
      if (remaining <= 0) {
        clearInterval(id);
        labelEl.textContent = `🔔 ${label} — Complete!`;
        if ("Notification" in window && Notification.permission === "granted") {
          new Notification("AURA Reminder", { body: label });
        }
      } else {
        labelEl.textContent = `⏱ ${label} (${remaining}s remaining)`;
      }
    }, 1000);
    if ("Notification" in window && Notification.permission === "default") {
      Notification.requestPermission().catch(() => {});
    }
    state.activeTimers.push(id);
  }

  function renderResult(data, userQuestion) {
    state.lastAnswerMarkdown = data.answer || "";
    els.answerView.innerHTML = renderSafeMarkdown(state.lastAnswerMarkdown);
    els.btnCopyAnswer.disabled = !state.lastAnswerMarkdown;
    els.btnDownloadAnswer.disabled = !state.lastAnswerMarkdown;

    els.metaStats.textContent = `${data.model} • ${data.latency_ms}ms • ${data.tool_calls} tools`;
    els.metaStats.classList.remove("hidden");

    if (data.execution_trace && data.execution_trace.length) {
      els.traceBar.innerHTML = data.execution_trace
        .map((s) => `<span class="trace-step"><b>${escapeHtml(s.stage)}</b>${escapeHtml(s.detail)}</span>`)
        .join("");
      els.traceBar.classList.remove("hidden");
    }

    renderArtifacts(data.artifacts);

    state.history.push({ role: "user", content: userQuestion });
    state.history.push({ role: "model", content: state.lastAnswerMarkdown.slice(0, 1800) });

    if (els.timelineList.querySelector(".muted-note")) {
      els.timelineList.innerHTML = "";
    }
    const item = document.createElement("div");
    item.className = "timeline-item";
    item.innerHTML = `<strong>${escapeHtml(userQuestion.slice(0, 110))}</strong><span class="muted-note">${escapeHtml(state.lastAnswerMarkdown.slice(0, 140))}</span>`;
    els.timelineList.prepend(item);
  }

  async function executePrompt() {
    const prompt = els.promptInput.value.trim();
    const extraCtx = els.contextInput.value.trim();
    if (!prompt && !state.screenshotFile && !state.documentFile) {
      showError("Type a command, upload a screenshot, or upload a document first.");
      return;
    }

    const effectivePrompt = prompt || "Analyze the attached input and provide a structured summary & next steps.";
    setBusy(true);

    try {
      let res;
      if (state.screenshotFile) {
        const fd = new FormData();
        fd.append("file", state.screenshotFile);
        fd.append("prompt", extraCtx ? `${effectivePrompt}\n\n[Context]\n${extraCtx}` : effectivePrompt);
        res = await fetch("/api/screenshot", { method: "POST", headers: authHeaders(), body: fd });
      } else if (state.documentFile) {
        const fd = new FormData();
        fd.append("file", state.documentFile);
        fd.append("prompt", extraCtx ? `${effectivePrompt}\n\n[Notes]\n${extraCtx}` : effectivePrompt);
        res = await fetch("/api/document", { method: "POST", headers: authHeaders(), body: fd });
      } else {
        res = await fetch("/api/chat", {
          method: "POST",
          headers: authHeaders({ "Content-Type": "application/json" }),
          body: JSON.stringify({
            prompt: effectivePrompt,
            context: extraCtx,
            history: state.history.slice(-8),
            enable_tools: els.chkTools.checked,
          }),
        });
      }

      const data = await res.json();
      if (!res.ok) {
        if (res.status === 401) {
          els.tokenBackdrop.classList.remove("hidden");
        }
        showError(data.detail || `Request failed (${res.status})`);
        return;
      }
      renderResult(data, effectivePrompt);
    } catch (_err) {
      showError("Network error communicating with AURA Cloud server.");
    } finally {
      setBusy(false);
    }
  }

  async function triggerWorkflow(wf) {
    const input = (els.contextInput.value.trim() || els.promptInput.value.trim());
    if (!input) {
      els.promptInput.placeholder = `Paste details or goal for '${wf.name}', then press Ctrl+Enter...`;
      els.promptInput.focus();
      return;
    }
    setBusy(true, `Running workflow: ${wf.name}...`);
    try {
      const res = await fetch("/api/workflow", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ workflow_id: wf.id, input_text: input }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.detail || "Workflow failed.");
        return;
      }
      renderResult(data, `[Workflow: ${wf.name}] ${input}`);
    } catch (_err) {
      showError("Workflow request failed.");
    } finally {
      setBusy(false);
    }
  }

  function downloadMarkdown(title, body) {
    const slug = (title || "aura-note").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
    const blob = new Blob([body], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${slug || "aura-note"}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function openPalette() {
    els.paletteBackdrop.classList.remove("hidden");
    els.paletteSearch.value = "";
    renderPaletteItems("");
    els.paletteSearch.focus();
  }

  function closeModals() {
    els.paletteBackdrop.classList.add("hidden");
    els.tokenBackdrop.classList.add("hidden");
  }

  function renderPaletteItems(query) {
    const q = (query || "").toLowerCase();
    const items = [
      ...state.quickCommands.map((c) => ({
        title: `${c.prefix} — ${c.label}`,
        sub: c.description,
        run: () => applyCommandTemplate(c.prefix),
      })),
      ...state.workflows.map((w) => ({
        title: `⚡ Workflow: ${w.name}`,
        sub: w.steps.join(" → "),
        run: () => triggerWorkflow(w),
      })),
    ].filter((x) => !q || x.title.toLowerCase().includes(q) || x.sub.toLowerCase().includes(q));

    els.paletteItems.innerHTML = "";
    items.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "palette-item";
      btn.innerHTML = `<div><strong>${escapeHtml(item.title)}</strong><div class="muted-note">${escapeHtml(item.sub)}</div></div><span>↵</span>`;
      btn.addEventListener("click", () => {
        closeModals();
        item.run();
      });
      els.paletteItems.appendChild(btn);
    });
  }

  // Event wiring
  els.btnSend.addEventListener("click", executePrompt);
  els.btnCmdPalette.addEventListener("click", openPalette);
  els.btnClosePalette.addEventListener("click", closeModals);
  els.btnAccessGate.addEventListener("click", () => els.tokenBackdrop.classList.remove("hidden"));
  els.btnCancelToken.addEventListener("click", closeModals);
  els.btnSaveToken.addEventListener("click", () => {
    state.accessToken = els.tokenInput.value.trim();
    sessionStorage.setItem("aura_access_token", state.accessToken);
    closeModals();
  });

  els.btnClearSession.addEventListener("click", () => {
    state.history = [];
    els.promptInput.value = "";
    els.contextInput.value = "";
    clearScreenshot();
    clearDocument();
    els.traceBar.classList.add("hidden");
    els.metaStats.classList.add("hidden");
    els.answerView.innerHTML = `<div class="welcome-state"><h2>Ready for Rapid Action</h2><p>Session reset. Press <strong>Ctrl+K</strong> anytime.</p></div>`;
  });

  els.btnCopyAnswer.addEventListener("click", async () => {
    if (!state.lastAnswerMarkdown) return;
    await navigator.clipboard.writeText(state.lastAnswerMarkdown);
    els.btnCopyAnswer.textContent = "Copied!";
    setTimeout(() => { els.btnCopyAnswer.textContent = "Copy"; }, 1200);
  });

  els.btnDownloadAnswer.addEventListener("click", () => {
    if (state.lastAnswerMarkdown) downloadMarkdown("aura-response", state.lastAnswerMarkdown);
  });

  els.screenshotInput.addEventListener("change", (e) => setScreenshotFile(e.target.files[0]));
  els.btnRemoveScreenshot.addEventListener("click", (e) => { e.preventDefault(); clearScreenshot(); });
  els.documentInput.addEventListener("change", (e) => setDocumentFile(e.target.files[0]));
  els.btnRemoveDocument.addEventListener("click", (e) => { e.preventDefault(); clearDocument(); });

  // Drag & drop for screenshot and document zones
  [[els.screenshotDropzone, setScreenshotFile], [els.documentDropzone, setDocumentFile]].forEach(([zone, setter]) => {
    zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("drag-over"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("drag-over");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) setter(e.dataTransfer.files[0]);
    });
  });

  // Global keyboard shortcuts & clipboard image paste
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openPalette();
    } else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      executePrompt();
    } else if (e.key === "Escape") {
      closeModals();
    }
  });

  document.addEventListener("paste", (e) => {
    const items = (e.clipboardData && e.clipboardData.items) || [];
    for (const item of items) {
      if (item.type && item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) setScreenshotFile(new File([blob], "clipboard-screenshot.png", { type: item.type }));
        break;
      }
    }
  });

  els.paletteSearch.addEventListener("input", (e) => renderPaletteItems(e.target.value));

  initWorkspace();
})();
