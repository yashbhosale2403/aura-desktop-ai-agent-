"""
Local On-Device AI Engine for AURA.
Provides 100% offline, zero-API-key voice intelligence:
1. Local Speech-to-Text (STT) via faster-whisper (base.en quantized with command priming).
2. Agentic OS Action Dispatch via SystemActionDispatcher (folders, files, apps, web, clock, clipboard).
3. Built-in Standalone Offline LLM (Qwen2.5-1.5B-Instruct GGUF via llama-cpp-python)
   with sentence-by-sentence streaming synthesis and clipboard-aware reasoning.
4. Human-Grade Neural ONNX Text-to-Speech (Piper en_US-amy-medium resampled cleanly to 24kHz PCM)
   with Windows SAPI5 safety fallback.
5. Background Pre-Warming on switching to Model mode + Strict Zero-RAM Eviction in Cloud mode.
"""

import os
import sys
import gc
import re
import json
import wave
import time
import math
import base64
import urllib.request
import logging
import tempfile
import threading
from pathlib import Path
from typing import Optional, Tuple, Callable, List, Dict, Any

import numpy as np
import scipy.signal as sps

logger = logging.getLogger("AURA.LocalEngine")

DEFAULT_WHISPER_MODEL = "base.en"
DEFAULT_LLM_REPO = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
DEFAULT_LLM_FILENAME = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
LITE_LLM_REPO = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
LITE_LLM_FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
BALANCED_LLM_REPO = "unsloth/Qwen3-4B-Instruct-2507-GGUF"
BALANCED_LLM_FILENAME = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
PRO_LLM_REPO = "bartowski/Qwen2.5-7B-Instruct-GGUF"
PRO_LLM_FILENAME = "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
VISION_LLM_REPO = "ggml-org/Qwen2.5-VL-3B-Instruct-GGUF"
VISION_LLM_FILENAME = "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
VISION_MMPROJ_FILENAME = "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf"
VISION_PRO_LLM_REPO = "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF"
VISION_PRO_LLM_FILENAME = "Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf"
VISION_PRO_MMPROJ_FILENAME = "mmproj-Qwen2.5-VL-7B-Instruct-Q8_0.gguf"

LLM_GPU_CTX = 2048
VISION_GPU_CTX = 2048

STATIC_SYSTEM_PROMPT = (
    "You are AURA, a helpful, concise Windows desktop voice assistant running locally offline. "
    "Output ONLY the final answer directly in 1-3 clear sentences — never output <think> tags, "
    "reasoning steps, tool JSON, or debug commentary. "
    "When LIVE SCREEN OCR TEXT is attached in the user message, answer directly from that attached "
    "screen text (including exact numbers, views, titles, or errors shown) and NEVER claim you "
    "do not have access to or cannot see the user's screen."
)

STATIC_VISION_SYSTEM_PROMPT = (
    "You are AURA, a Windows desktop voice assistant with live screen vision. "
    "Answer directly and concisely from the screenshot pixels and OCR text in clear natural prose. "
    "Never output <think> tags, internal reasoning, or raw unformatted toolbar dumps."
)

LOCAL_LLM_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "lite",
        "kind": "llm",
        "label": "Lite · Qwen2.5 0.5B (Low RAM)",
        "repo": LITE_LLM_REPO,
        "files": [LITE_LLM_FILENAME],
        "vram": "< 1 GB",
        "est_mb": 470,
    },
    {
        "id": "standard",
        "kind": "llm",
        "label": "Standard · Qwen2.5 1.5B (Fast Tools)",
        "repo": DEFAULT_LLM_REPO,
        "files": [DEFAULT_LLM_FILENAME],
        "vram": "~1.5 GB",
        "est_mb": 1065,
    },
    {
        "id": "balanced",
        "kind": "llm",
        "label": "Balanced · Qwen3 4B (Smart GPU)",
        "repo": BALANCED_LLM_REPO,
        "files": [BALANCED_LLM_FILENAME],
        "vram": "~3.2 GB",
        "est_mb": 2500,
    },
    {
        "id": "pro",
        "kind": "llm",
        "label": "Pro · Qwen2.5 7B (Max Offline Brain)",
        "repo": PRO_LLM_REPO,
        "files": [PRO_LLM_FILENAME],
        "vram": "~5.2 GB",
        "est_mb": 4680,
    },
    {
        "id": "vision",
        "kind": "llm",
        "label": "Vision · Qwen2.5-VL 3B (Sees Screen)",
        "repo": VISION_LLM_REPO,
        "files": [VISION_LLM_FILENAME, VISION_MMPROJ_FILENAME],
        "vram": "~3.4 GB",
        "est_mb": 2650,
    },
    {
        "id": "vision_pro",
        "kind": "llm",
        "label": "Vision Pro · Qwen2.5-VL 7B (Max Vision)",
        "repo": VISION_PRO_LLM_REPO,
        "files": [VISION_PRO_LLM_FILENAME, VISION_PRO_MMPROJ_FILENAME],
        "vram": "~6.4 GB",
        "est_mb": 5600,
    },
]

LOCAL_WHISPER_MODELS: Dict[str, Dict[str, str]] = {
    "base.en": {
        "id": "base.en",
        "label": "Fast · Whisper base.en (~145 MB)",
        "est_mb": "145",
    },
    "small.en": {
        "id": "small.en",
        "label": "Accurate · Whisper small.en (~466 MB)",
        "est_mb": "466",
    },
    "distil-small.en": {
        "id": "distil-small.en",
        "label": "Fast Technical · Distil-Whisper small.en (~336 MB)",
        "est_mb": "336",
    },
    "distil-medium.en": {
        "id": "distil-medium.en",
        "label": "High Accuracy · Distil-Whisper medium.en (~756 MB)",
        "est_mb": "756",
    },
}


def _hf_cache_dir_for_repo(repo_id: str) -> Path:
    hub_root = Path(os.getenv("HF_HOME") or (Path.home() / ".cache" / "huggingface")) / "hub"
    return hub_root / f"models--{repo_id.replace('/', '--')}"


def get_cached_llm_summary() -> Dict[str, Any]:
    """Return which offline GGUF tiers are already cached locally and total HF cache MB."""
    cached: Dict[str, bool] = {}
    total_bytes = 0
    try:
        from huggingface_hub import hf_hub_download
        for entry in LOCAL_LLM_CATALOG:
            ok = True
            for fn in entry["files"]:
                try:
                    path = hf_hub_download(repo_id=entry["repo"], filename=fn, local_files_only=True)
                    total_bytes += Path(path).stat().st_size
                except Exception:
                    ok = False
            cached[entry["id"]] = ok
    except Exception:
        for entry in LOCAL_LLM_CATALOG:
            cached[entry["id"]] = False
    return {
        "cached": cached,
        "total_mb": round(total_bytes / (1024.0 * 1024.0), 1),
    }


def get_detailed_model_inventory() -> List[Dict[str, Any]]:
    """Return detailed download/cache inventory across all offline LLM, Vision, and Whisper models."""
    rows: List[Dict[str, Any]] = []
    try:
        from huggingface_hub import hf_hub_download
    except Exception:
        hf_hub_download = None

    for entry in LOCAL_LLM_CATALOG:
        ok = bool(hf_hub_download)
        size_bytes = 0
        if hf_hub_download:
            for fn in entry["files"]:
                try:
                    p = hf_hub_download(repo_id=entry["repo"], filename=fn, local_files_only=True)
                    size_bytes += Path(p).stat().st_size
                except Exception:
                    ok = False
        rows.append({
            "id": entry["id"],
            "kind": "llm",
            "label": entry["label"],
            "vram": entry["vram"],
            "est_mb": entry["est_mb"],
            "cached": ok,
            "disk_mb": round(size_bytes / (1024.0 * 1024.0), 1) if ok else 0.0,
        })

    for wid, meta in LOCAL_WHISPER_MODELS.items():
        repo_hint = f"Systran/faster-whisper-{wid}" if "distil" not in wid else f"Systran/faster-{wid}"
        cdir = _hf_cache_dir_for_repo(repo_hint)
        w_bytes = 0
        w_ok = False
        if cdir.exists():
            try:
                w_bytes = sum(f.stat().st_size for f in cdir.rglob("*") if f.is_file())
                w_ok = w_bytes > 50_000_000
            except Exception:
                pass
        rows.append({
            "id": wid,
            "kind": "whisper",
            "label": meta["label"],
            "vram": "CPU (0 VRAM)",
            "est_mb": int(meta.get("est_mb", "200")),
            "cached": w_ok,
            "disk_mb": round(w_bytes / (1024.0 * 1024.0), 1) if w_ok else 0.0,
        })
    return rows


def download_model_tier(
    model_id: str,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> Tuple[bool, str]:
    """Download a specific offline LLM/Vision or Whisper tier into the local cache cleanly."""
    llm_entry = next((e for e in LOCAL_LLM_CATALOG if e["id"] == model_id), None)
    if llm_entry is not None:
        try:
            from huggingface_hub import hf_hub_download
            files = llm_entry["files"]
            for idx, fn in enumerate(files):
                if on_progress:
                    pct = int((idx / max(1, len(files))) * 100)
                    on_progress(f"Downloading {fn}...", pct)
                hf_hub_download(repo_id=llm_entry["repo"], filename=fn)
            if on_progress:
                on_progress(f"Ready: {llm_entry['label']}", 100)
            return True, f"Downloaded {llm_entry['label']} cleanly."
        except Exception as e:
            return False, f"Failed downloading {llm_entry['label']}: {e}"

    if model_id in LOCAL_WHISPER_MODELS:
        try:
            from faster_whisper import download_model
            if on_progress:
                on_progress(f"Downloading Whisper {model_id}...", 15)
            download_model(model_id)
            if on_progress:
                on_progress(f"Ready: Whisper {model_id}", 100)
            return True, f"Downloaded Whisper {model_id} cleanly."
        except Exception as e:
            return False, f"Failed downloading Whisper {model_id}: {e}"

    return False, f"Unknown model tier '{model_id}'."


def delete_cached_model_tier(model_id: str) -> Tuple[bool, str]:
    """Delete a cached model repo folder from local disk safely (evicting active RAM/VRAM first)."""
    import shutil
    try:
        local_engine.unload_model()
    except Exception:
        pass

    llm_entry = next((e for e in LOCAL_LLM_CATALOG if e["id"] == model_id), None)
    if llm_entry is not None:
        cdir = _hf_cache_dir_for_repo(llm_entry["repo"])
        if not cdir.exists():
            return False, f"{llm_entry['label']} is not cached on disk."
        try:
            shutil.rmtree(cdir, ignore_errors=False)
            return True, f"Removed cached files for {llm_entry['label']}."
        except Exception as e:
            return False, f"Could not delete cache: {e}"

    if model_id in LOCAL_WHISPER_MODELS:
        removed = False
        for repo_hint in (f"Systran/faster-whisper-{model_id}", f"Systran/faster-{model_id}"):
            cdir = _hf_cache_dir_for_repo(repo_hint)
            if cdir.exists():
                shutil.rmtree(cdir, ignore_errors=True)
                removed = True
        return (True, f"Removed cached Whisper {model_id}.") if removed else (False, f"Whisper {model_id} cache not found.")

    return False, f"Unknown model tier '{model_id}'."


def detect_vulkan_devices() -> List[Tuple[int, int, str]]:
    """Enumerate Vulkan physical devices as (index, device_type, name) tuples."""
    if sys.platform != "win32":
        return []
    try:
        import ctypes
        vk = ctypes.WinDLL("vulkan-1.dll")

        class _VkAppInfo(ctypes.Structure):
            _fields_ = [
                ("sType", ctypes.c_int),
                ("pNext", ctypes.c_void_p),
                ("pApplicationName", ctypes.c_char_p),
                ("applicationVersion", ctypes.c_uint32),
                ("pEngineName", ctypes.c_char_p),
                ("engineVersion", ctypes.c_uint32),
                ("apiVersion", ctypes.c_uint32),
            ]

        class _VkInstInfo(ctypes.Structure):
            _fields_ = [
                ("sType", ctypes.c_int),
                ("pNext", ctypes.c_void_p),
                ("flags", ctypes.c_uint32),
                ("pApplicationInfo", ctypes.POINTER(_VkAppInfo)),
                ("enabledLayerCount", ctypes.c_uint32),
                ("ppEnabledLayerNames", ctypes.c_void_p),
                ("enabledExtensionCount", ctypes.c_uint32),
                ("ppEnabledExtensionNames", ctypes.c_void_p),
            ]

        app = _VkAppInfo(0, None, b"aura", 1, b"aura", 1, (1 << 22))
        ci = _VkInstInfo(1, None, 0, ctypes.pointer(app), 0, None, 0, None)
        inst = ctypes.c_void_p()
        if vk.vkCreateInstance(ctypes.byref(ci), None, ctypes.byref(inst)) != 0:
            return []
        try:
            cnt = ctypes.c_uint32(0)
            vk.vkEnumeratePhysicalDevices(inst, ctypes.byref(cnt), None)
            if cnt.value <= 0:
                return []
            devs = (ctypes.c_void_p * cnt.value)()
            vk.vkEnumeratePhysicalDevices(inst, ctypes.byref(cnt), devs)
            buf = (ctypes.c_ubyte * 1024)()
            found: List[Tuple[int, int, str]] = []
            for idx, d in enumerate(devs):
                vk.vkGetPhysicalDeviceProperties(ctypes.c_void_p(d), buf)
                dev_type = ctypes.c_uint32.from_buffer(buf, 16).value
                name = bytes(buf[20:276]).split(b"\x00", 1)[0].decode("utf-8", "ignore")
                found.append((idx, dev_type, name))
            return found
        finally:
            vk.vkDestroyInstance(inst, None)
    except Exception:
        return []


def _has_llama_cuda_backend() -> bool:
    """Return True if the installed llama_cpp wheel bundles native ggml-cuda binaries."""
    try:
        import llama_cpp
        lib_dir = Path(llama_cpp.__file__).resolve().parent / "lib"
        if lib_dir.is_dir():
            return any(p.name.lower().startswith("ggml-cuda") for p in lib_dir.iterdir())
    except Exception:
        pass
    return False


def _configure_vulkan_gpu() -> Tuple[int, str]:
    """Select the discrete GPU BEFORE importing llama_cpp so CUDA or ggml-vulkan initializes cleanly.

    Returns (n_gpu_layers, device_label).
    """
    devices = detect_vulkan_devices()
    chosen_label = "Vulkan GPU"
    if devices:
        # Prefer discrete GPU (device_type == 2), then integrated GPU (device_type == 1)
        chosen = max(devices, key=lambda item: (1 if item[1] == 2 else (0 if item[1] == 1 else -1)))
        idx, _dtype, name = chosen
        os.environ.setdefault("GGML_VK_VISIBLE_DEVICES", str(idx))
        chosen_label = name or f"Vulkan GPU #{idx}"

    try:
        import llama_cpp
        supports_gpu = getattr(llama_cpp, "llama_supports_gpu_offload", None)
        if not callable(supports_gpu) or not supports_gpu():
            return 0, "CPU"
    except Exception:
        return 0, "CPU"

    if _has_llama_cuda_backend() and not chosen_label.startswith("CUDA"):
        chosen_label = f"CUDA ({chosen_label})"
    return -1, chosen_label

PIPER_VOICE_NAME = "en_US-amy-medium"
PIPER_ONNX_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx"
PIPER_CFG_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx.json"

LOCAL_PIPER_VOICES: Dict[str, Dict[str, str]] = {
    "en_US-amy-medium": {
        "id": "en_US-amy-medium",
        "label": "🇺🇸 Amy (US Female · Warm)",
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "cfg_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
    },
    "en_US-lessac-medium": {
        "id": "en_US-lessac-medium",
        "label": "🇺🇸 Lessac (US Female · Crisp)",
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "cfg_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
    },
    "en_US-ryan-medium": {
        "id": "en_US-ryan-medium",
        "label": "🇺🇸 Ryan (US Male · Natural)",
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/medium/en_US-ryan-medium.onnx",
        "cfg_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ryan/medium/en_US-ryan-medium.onnx.json",
    },
    "en_GB-alan-medium": {
        "id": "en_GB-alan-medium",
        "label": "🇬🇧 Alan (UK Male · Clear)",
        "onnx_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx",
        "cfg_url": "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json",
    },
}


def get_local_piper_voice_info(voice_id: Optional[str] = None) -> Dict[str, str]:
    vid = (voice_id or PIPER_VOICE_NAME).strip()
    return LOCAL_PIPER_VOICES.get(vid, LOCAL_PIPER_VOICES[PIPER_VOICE_NAME])

STT_INITIAL_PROMPT = (
    "AURA Windows voice assistant commands: open downloads folder, "
    "open documents folder, open desktop folder, open result pdf file, "
    "open Microsoft Edge, open Chrome, open YouTube, search YouTube, "
    "what time is it right now, summarize what I copied, read clipboard, "
    "what is on my screen, who is Prime Minister of India."
)


def _get_piper_model_dir() -> Path:
    local_app = os.getenv("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    pdir = Path(local_app) / "AURA" / "models" / "piper"
    legacy_pdir = Path(local_app) / "GeminiPushToTalk" / "models" / "piper"
    pdir.mkdir(parents=True, exist_ok=True)
    if legacy_pdir.exists():
        import shutil
        for src in legacy_pdir.glob("*.onnx*"):
            dst = pdir / src.name
            if not dst.exists():
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass
    return pdir


class _QwenSpeculativeDraft:
    """Lightweight incremental LlamaDraftModel adapter wrapping a small Qwen2.5-0.5B GGUF model."""

    def __init__(self, draft_llm: Any, num_pred_tokens: int = 4):
        self.draft_llm = draft_llm
        self.num_pred_tokens = max(1, int(num_pred_tokens))
        self._evaluated_tokens: List[int] = []

    def __call__(self, input_ids: Any, /, **kwargs: Any) -> Any:
        tokens = [int(t) for t in input_ids.tolist()]
        if not tokens:
            return np.array([], dtype=np.intc)

        # Find shared prefix length so incremental tokens avoid re-evaluating prompt KV cache
        lcp = 0
        limit = min(len(self._evaluated_tokens), len(tokens))
        while lcp < limit and self._evaluated_tokens[lcp] == tokens[lcp]:
            lcp += 1

        if lcp < len(self._evaluated_tokens):
            try:
                self.draft_llm.reset()
            except Exception:
                pass
            lcp = 0

        new_tokens = tokens[lcp:]
        if new_tokens:
            self.draft_llm.eval(new_tokens)

        drafted: List[int] = []
        for _ in range(self.num_pred_tokens):
            nxt = int(self.draft_llm.sample(temp=0.0))
            drafted.append(nxt)
            self.draft_llm.eval([nxt])

        self._evaluated_tokens = tokens + drafted
        return np.array(drafted, dtype=np.intc)


class LocalAIEngine:
    """
    Manages local speech recognition, offline LLM streaming, and neural voice synthesis.
    Adheres strictly to zero-RAM idle policy when Cloud Mode is selected.
    """

    _instance: Optional["LocalAIEngine"] = None

    @classmethod
    def get_instance(cls) -> "LocalAIEngine":
        if cls._instance is None:
            cls._instance = LocalAIEngine()
        return cls._instance

    def __init__(self):
        self._whisper_model = None
        self._llm_model = None
        self._draft_llm = None
        self._vision_model = None
        self._vision_handler = None
        self._piper_voice = None
        self._loaded_piper_voice_id: Optional[str] = None
        self._loaded_llm_tier: str = ""
        self._active_gpu_name: str = "CPU"
        self._vision_lock = threading.RLock()
        self._is_loaded = False
        self._lock = threading.Lock()
        self._llm_lock = threading.RLock()
        self._tts_lock = threading.Lock()
        self._prewarm_thread: Optional[threading.Thread] = None
        self._model_name = DEFAULT_WHISPER_MODEL
        self._device = "cpu"
        self._compute_type = "int8"
        self._ollama_available: Optional[bool] = None
        self._ollama_checked_time: float = 0.0
        self._chat_history: List[Dict[str, Any]] = []
        self._last_vision_frame: Optional[Tuple[float, str, bytes, str]] = None

    def is_loaded(self) -> bool:
        """Return True if any local AI model (STT, LLM, Vision, or TTS) is currently resident in RAM/VRAM."""
        with self._lock:
            return self._is_loaded and (
                self._whisper_model is not None
                or self._llm_model is not None
                or self._vision_model is not None
                or self._piper_voice is not None
            )

    def reset_context(self):
        """Clear offline conversational memory and cached screen frame on New Topic."""
        self._chat_history.clear()
        self._last_vision_frame = None
        logger.info("Local AI Engine conversation history cleared.")

    @staticmethod
    def _has_cuda_cublas() -> bool:
        """Return True only when CTranslate2 sees CUDA AND cublas64_12.dll can load cleanly."""
        try:
            import ctypes
            import ctranslate2
            if ctranslate2.get_cuda_device_count() < 1:
                return False
            ctypes.WinDLL("cublas64_12.dll")
            return True
        except Exception:
            return False

    def load_model(self) -> bool:
        """
        Lazy-load local Whisper STT model (configurable tier, CUDA when runtime exists else CPU int8).
        Only called when user is in 'local' engine mode.
        """
        try:
            from settings.settings_manager import settings_manager
            pref_whisper = str(settings_manager.get("ai.local_whisper_model", DEFAULT_WHISPER_MODEL) or DEFAULT_WHISPER_MODEL).strip()
            if pref_whisper in LOCAL_WHISPER_MODELS:
                self._model_name = pref_whisper
        except Exception:
            pass

        dev = "cuda" if self._has_cuda_cublas() else self._device
        ctype = "float16" if dev == "cuda" else self._compute_type

        with self._lock:
            if (
                self._is_loaded
                and self._whisper_model is not None
                and getattr(self, "_loaded_whisper_name", None) == self._model_name
            ):
                return True

            self._whisper_model = None
            logger.info("Initializing Local Whisper STT (%s on %s)...", self._model_name, dev)
            try:
                from faster_whisper import WhisperModel
                try:
                    self._whisper_model = WhisperModel(
                        self._model_name,
                        device=dev,
                        compute_type=ctype,
                        cpu_threads=min(4, os.cpu_count() or 2),
                        local_files_only=True,
                    )
                except Exception:
                    self._whisper_model = WhisperModel(
                        self._model_name,
                        device=dev,
                        compute_type=ctype,
                        cpu_threads=min(4, os.cpu_count() or 2),
                    )
                self._loaded_whisper_name = self._model_name
                self._is_loaded = True
                logger.info("Local Whisper STT (%s) loaded successfully into memory.", self._model_name)
                return True
            except Exception as e:
                logger.error("Failed to load local Whisper model (%s): %s", self._model_name, e)
                if self._model_name != "tiny.en":
                    try:
                        from faster_whisper import WhisperModel
                        self._whisper_model = WhisperModel(
                            "tiny.en",
                            device="cpu",
                            compute_type="int8",
                            cpu_threads=2,
                        )
                        self._loaded_whisper_name = "tiny.en"
                        self._is_loaded = True
                        logger.info("Fell back to tiny.en Whisper STT.")
                        return True
                    except Exception as e2:
                        logger.error("Fallback tiny.en Whisper also failed: %s", e2)
                self._whisper_model = None
                self._is_loaded = False
                return False

    @staticmethod
    def _get_available_commit_mb() -> float:
        """Return free Windows virtual commit MB (or high sentinel on non-Windows)."""
        try:
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullAvailPageFile / (1024.0 * 1024.0)
        except Exception:
            pass
        return 4096.0

    def _evict_llm_only(self) -> None:
        """Close and release only the text GGUF LLM (and any speculative draft model) to free VRAM/commit."""
        with self._llm_lock:
            if getattr(self, "_draft_llm", None) is not None:
                try:
                    if hasattr(self._draft_llm, "close"):
                        self._draft_llm.close()
                except Exception:
                    pass
                self._draft_llm = None
            if self._llm_model is not None:
                try:
                    if hasattr(self._llm_model, "close"):
                        self._llm_model.close()
                except Exception:
                    pass
                self._llm_model = None

    @staticmethod
    def _build_llama_init_kwargs(
        llama_mod: Any,
        model_path: str,
        n_ctx: int,
        threads: int,
        n_gpu_layers: int,
        chat_handler: Any = None,
        draft_model: Any = None,
    ) -> Dict[str, Any]:
        """Build optimized Llama(...) kwargs enabling flash_attn + Q8 KV cache on GPU."""
        kwargs: Dict[str, Any] = {
            "model_path": model_path,
            "n_ctx": n_ctx,
            "n_batch": 512,
            "n_threads": threads,
            "n_gpu_layers": n_gpu_layers,
            "verbose": False,
        }
        if chat_handler is not None:
            kwargs["chat_handler"] = chat_handler
        if n_gpu_layers != 0:
            q8_type = getattr(llama_mod, "GGML_TYPE_Q8_0", 8)
            if isinstance(q8_type, int) and not isinstance(q8_type, bool):
                kwargs["type_k"] = q8_type
                kwargs["type_v"] = q8_type
            kwargs["flash_attn"] = True
            if draft_model is not None:
                kwargs["draft_model"] = draft_model
        return kwargs

    @staticmethod
    def _instantiate_llama_with_fallback(llama_cls: Any, kwargs: Dict[str, Any]) -> Any:
        """Instantiate Llama with flash_attn/Q8 KV/draft tuning, stripping optional flags if unsupported."""
        try:
            return llama_cls(**kwargs)
        except TypeError:
            # Mock or older llama-cpp wheel without newer tuning kwargs
            minimal = {
                k: v for k, v in kwargs.items()
                if k not in ("flash_attn", "type_k", "type_v", "draft_model")
            }
            return llama_cls(**minimal)
        except Exception as err:
            if kwargs.get("n_gpu_layers", 0) != 0 and any(
                k in kwargs for k in ("flash_attn", "type_k", "type_v", "draft_model")
            ):
                logger.warning("Retrying GPU model load without flash_attn/Q8 KV/draft (%s).", err)
                plain_gpu = {
                    k: v for k, v in kwargs.items()
                    if k not in ("flash_attn", "type_k", "type_v", "draft_model")
                }
                return llama_cls(**plain_gpu)
            raise

    def _evict_vision_only(self) -> None:
        """Close and release only the multimodal Vision LLM + projector."""
        with self._vision_lock:
            if self._vision_model is not None:
                try:
                    if hasattr(self._vision_model, "close"):
                        self._vision_model.close()
                except Exception:
                    pass
                self._vision_model = None
            self._vision_handler = None

    def _try_load_gguf(self, repo_id: str, filename: str, threads: int, tier_label: str) -> bool:
        n_gpu_layers, gpu_label = _configure_vulkan_gpu()
        # Single-slot GPU optimization: evict idle Vision model before loading heavy 4B/7B or when commit is low
        if self._vision_model is not None and (
            any(heavy in tier_label for heavy in ("4B", "7B"))
            or self._get_available_commit_mb() < 2400.0
        ):
            logger.info("Swapping out Vision model before loading %s GPU brain...", tier_label)
            self._evict_vision_only()

        from huggingface_hub import hf_hub_download
        from llama_cpp import Llama

        try:
            model_path = hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                local_files_only=True,
            )
        except Exception:
            logger.info("Downloading offline %s LLM weights (%s)...", tier_label, filename)
            model_path = hf_hub_download(
                repo_id=repo_id,
                filename=filename,
            )

        import llama_cpp
        draft_adapter = None
        if n_gpu_layers != 0 and tier_label == "7B-Pro" and self._get_available_commit_mb() >= 2800.0:
            try:
                draft_path = hf_hub_download(
                    repo_id=LITE_LLM_REPO,
                    filename=LITE_LLM_FILENAME,
                    local_files_only=True,
                )
                draft_kwargs = self._build_llama_init_kwargs(
                    llama_cpp,
                    draft_path,
                    n_ctx=LLM_GPU_CTX,
                    threads=threads,
                    n_gpu_layers=n_gpu_layers,
                )
                draft_llm = self._instantiate_llama_with_fallback(Llama, draft_kwargs)
                self._draft_llm = draft_llm
                draft_adapter = _QwenSpeculativeDraft(draft_llm, num_pred_tokens=4)
                logger.info("Paired Qwen2.5-0.5B speculative draft model with 7B-Pro.")
            except Exception as draft_err:
                logger.debug("Skipping 0.5B speculative draft model (%s).", draft_err)
                self._draft_llm = None
                draft_adapter = None

        used_gpu = False
        try:
            gpu_kwargs = self._build_llama_init_kwargs(
                llama_cpp,
                model_path,
                n_ctx=LLM_GPU_CTX,
                threads=threads,
                n_gpu_layers=n_gpu_layers,
                draft_model=draft_adapter,
            )
            self._llm_model = self._instantiate_llama_with_fallback(Llama, gpu_kwargs)
            used_gpu = n_gpu_layers != 0
        except Exception as gpu_err:
            if getattr(self, "_draft_llm", None) is not None:
                try:
                    self._draft_llm.close()
                except Exception:
                    pass
                self._draft_llm = None
            if n_gpu_layers == 0:
                raise
            logger.warning("GPU offload failed for %s (%s); falling back to CPU.", tier_label, gpu_err)
            self._llm_model = Llama(
                model_path=model_path,
                n_ctx=1024,
                n_threads=threads,
                n_gpu_layers=0,
                verbose=False,
            )
            gpu_label = "CPU"

        self._active_gpu_name = gpu_label if used_gpu else "CPU"
        self._loaded_llm_tier = tier_label
        with self._lock:
            self._is_loaded = True
        logger.info(
            "Built-in offline %s LLM loaded successfully (backend=%s, threads=%d).",
            tier_label,
            self._active_gpu_name,
            threads,
        )
        return True

    def _has_cached_vision_model(self) -> bool:
        """Return True if Qwen2.5-VL (3B or 7B) GGUF and mmproj weights are already in the local HF cache."""
        try:
            from huggingface_hub import hf_hub_download
            for repo, mf, pf in (
                (VISION_LLM_REPO, VISION_LLM_FILENAME, VISION_MMPROJ_FILENAME),
                (VISION_PRO_LLM_REPO, VISION_PRO_LLM_FILENAME, VISION_PRO_MMPROJ_FILENAME),
            ):
                try:
                    hf_hub_download(repo_id=repo, filename=mf, local_files_only=True)
                    hf_hub_download(repo_id=repo, filename=pf, local_files_only=True)
                    return True
                except Exception:
                    continue
            return False
        except Exception:
            return False

    def load_vision_llm(self, download_if_missing: bool = False, pro_vision: bool = False) -> bool:
        """Lazy-load Qwen2.5-VL (3B or 7B Pro) multimodal model + mmproj projector with Vulkan GPU offload."""
        with self._vision_lock:
            target_tag = "7B-Vision" if pro_vision else "3B-Vision"
            if self._vision_model is not None and (not pro_vision or self._loaded_llm_tier == "7B-Vision"):
                return True

            if pro_vision and self._vision_model is not None:
                self._evict_vision_only()

            n_gpu_layers, gpu_label = _configure_vulkan_gpu()
            try:
                from huggingface_hub import hf_hub_download
                from llama_cpp import Llama
                from llama_cpp.llama_chat_format import Qwen25VLChatHandler
            except Exception as imp_err:
                logger.warning("Vision dependencies unavailable: %s", imp_err)
                return False

            repo = VISION_PRO_LLM_REPO if pro_vision else VISION_LLM_REPO
            mfile = VISION_PRO_LLM_FILENAME if pro_vision else VISION_LLM_FILENAME
            pfile = VISION_PRO_MMPROJ_FILENAME if pro_vision else VISION_MMPROJ_FILENAME

            try:
                model_path = hf_hub_download(repo_id=repo, filename=mfile, local_files_only=True)
                mmproj_path = hf_hub_download(repo_id=repo, filename=pfile, local_files_only=True)
            except Exception:
                if not download_if_missing:
                    if pro_vision:
                        return self.load_vision_llm(download_if_missing=False, pro_vision=False)
                    logger.info("Offline Vision weights not cached yet; staying on OCR+Text fallback.")
                    return False
                try:
                    logger.info("Downloading %s Vision weights (%s)...", target_tag, mfile)
                    model_path = hf_hub_download(repo_id=repo, filename=mfile)
                    mmproj_path = hf_hub_download(repo_id=repo, filename=pfile)
                except Exception as dl_err:
                    logger.warning("Failed to download %s weights: %s", target_tag, dl_err)
                    if pro_vision:
                        return self.load_vision_llm(download_if_missing=download_if_missing, pro_vision=False)
                    return False

            threads = max(2, min(8, (os.cpu_count() or 4) // 2))

            # Single-slot GPU optimization: evict text LLM if loading 7B-Vision, heavy 4B/7B text is active, or commit RAM is tight
            if self._llm_model is not None and (
                pro_vision
                or any(heavy in self._loaded_llm_tier for heavy in ("4B", "7B"))
                or self._get_available_commit_mb() < 2200.0
            ):
                logger.info("Evicting %s text model before loading %s GPU model...", self._loaded_llm_tier or "text", target_tag)
                self._evict_llm_only()

            try:
                import llama_cpp
                handler = Qwen25VLChatHandler(clip_model_path=mmproj_path, verbose=False)
                used_gpu = False
                try:
                    vis_kwargs = self._build_llama_init_kwargs(
                        llama_cpp,
                        model_path,
                        n_ctx=VISION_GPU_CTX,
                        threads=threads,
                        n_gpu_layers=n_gpu_layers,
                        chat_handler=handler,
                    )
                    self._vision_model = self._instantiate_llama_with_fallback(Llama, vis_kwargs)
                    used_gpu = n_gpu_layers != 0
                except Exception as gpu_err:
                    if n_gpu_layers == 0:
                        raise
                    logger.warning("GPU offload failed for %s (%s); retrying on CPU.", target_tag, gpu_err)
                    self._vision_model = Llama(
                        model_path=model_path,
                        chat_handler=handler,
                        n_ctx=VISION_GPU_CTX,
                        n_threads=threads,
                        n_gpu_layers=0,
                        verbose=False,
                    )
                    gpu_label = "CPU"

                self._vision_handler = handler
                self._active_gpu_name = gpu_label if used_gpu else "CPU"
                if not self._loaded_llm_tier or pro_vision:
                    self._loaded_llm_tier = target_tag
                with self._lock:
                    self._is_loaded = True
                logger.info(
                    "Qwen2.5-VL (%s) Vision LLM loaded successfully (backend=%s, threads=%d).",
                    target_tag,
                    self._active_gpu_name,
                    threads,
                )
                return True
            except Exception as vis_err:
                logger.warning("Failed to load %s Vision LLM: %s", target_tag, vis_err)
                self._vision_model = None
                self._vision_handler = None
                if pro_vision:
                    return self.load_vision_llm(download_if_missing=download_if_missing, pro_vision=False)
                return False

    def load_llm(self) -> bool:
        """
        Lazy-load quantized offline LLM with Vulkan GPU offload and single-slot VRAM swapping.
        Supports tiers: auto, balanced (4B), pro (7B), vision (VL-3B), vision_pro (VL-7B), standard (1.5B), lite (0.5B).
        """
        with self._llm_lock:
            try:
                from settings.settings_manager import settings_manager
                size_pref = str(settings_manager.get("ai.local_llm_size", "auto") or "auto").lower()
            except Exception:
                size_pref = "auto"

            tier_expected = {
                "lite": "0.5B-Lite",
                "standard": "1.5B",
                "balanced": "4B-Balanced",
                "pro": "7B-Pro",
                "vision": "3B-Vision",
                "vision_pro": "7B-Vision",
            }.get(size_pref)

            if self._llm_model is not None:
                if not tier_expected or self._loaded_llm_tier == tier_expected:
                    return True
                logger.info("Switching offline LLM tier from %s -> %s...", self._loaded_llm_tier, tier_expected)
                self._evict_llm_only()

            if size_pref in ("vision", "vision_pro"):
                want_pro_vis = (size_pref == "vision_pro")
                if self.load_vision_llm(download_if_missing=True, pro_vision=want_pro_vis):
                    return True
                logger.warning("Vision tier failed to load; falling back to Standard 1.5B.")

            threads = max(2, min(8, (os.cpu_count() or 4) // 2))
            avail_mb = self._get_available_commit_mb()

            if size_pref == "pro":
                try:
                    return self._try_load_gguf(PRO_LLM_REPO, PRO_LLM_FILENAME, threads, "7B-Pro")
                except Exception as e_pro:
                    logger.warning("Pro 7B offline LLM failed (%s); falling back to Balanced 4B.", e_pro)
                    self._evict_llm_only()
                    size_pref = "balanced"

            if size_pref == "balanced":
                try:
                    return self._try_load_gguf(BALANCED_LLM_REPO, BALANCED_LLM_FILENAME, threads, "4B-Balanced")
                except Exception as e_bal:
                    logger.warning("Balanced 4B offline LLM failed (%s); falling back to Standard 1.5B.", e_bal)
                    self._evict_llm_only()

            # Explicit Lite mode OR low-memory Auto mode (< 1300 MB commit free)
            if size_pref == "lite" or (size_pref == "auto" and avail_mb < 1300.0):
                reason = "user selected Lite" if size_pref == "lite" else f"low Windows free commit ({avail_mb:.0f} MB)"
                logger.info("Loading Lite Qwen2.5-0.5B offline LLM (%s).", reason)
                try:
                    return self._try_load_gguf(LITE_LLM_REPO, LITE_LLM_FILENAME, threads, "0.5B-Lite")
                except Exception as e_lite:
                    logger.error("Failed to load Lite offline LLM: %s", e_lite)
                    self._llm_model = None
                    return False

            # Standard 1.5B primary attempt, with automatic Lite 0.5B safety net in Auto mode
            logger.info("Lazy-loading built-in offline LLM (%s)...", DEFAULT_LLM_FILENAME)
            try:
                return self._try_load_gguf(DEFAULT_LLM_REPO, DEFAULT_LLM_FILENAME, threads, "1.5B")
            except Exception as e:
                logger.warning("Failed to load Standard 1.5B offline LLM (%s).", e)
                self._llm_model = None
                if size_pref == "auto":
                    logger.info("Auto-falling back to Lite Qwen2.5-0.5B offline LLM...")
                    try:
                        return self._try_load_gguf(LITE_LLM_REPO, LITE_LLM_FILENAME, threads, "0.5B-Lite")
                    except Exception as e2:
                        logger.error("Fallback Lite 0.5B offline LLM also failed: %s", e2)
                return False

    def load_tts(self) -> bool:
        """Lazy-load human-grade Piper ONNX neural voice model selected in Settings."""
        with self._tts_lock:
            try:
                from settings.settings_manager import settings_manager
                target_id = str(settings_manager.get("ai.local_voice", PIPER_VOICE_NAME) or PIPER_VOICE_NAME)
            except Exception:
                target_id = PIPER_VOICE_NAME

            vinfo = get_local_piper_voice_info(target_id)
            vid = vinfo["id"]

            if self._piper_voice is not None and self._loaded_piper_voice_id == vid:
                return True

            try:
                from piper import PiperVoice
                pdir = _get_piper_model_dir()
                onnx_p = pdir / f"{vid}.onnx"
                cfg_p = pdir / f"{vid}.onnx.json"

                if not onnx_p.exists():
                    logger.info("Downloading Piper neural voice model (%s)...", vid)
                    urllib.request.urlretrieve(vinfo["onnx_url"], str(onnx_p))
                if not cfg_p.exists():
                    urllib.request.urlretrieve(vinfo["cfg_url"], str(cfg_p))

                self._piper_voice = PiperVoice.load(str(onnx_p), config_path=str(cfg_p))
                self._loaded_piper_voice_id = vid
                with self._lock:
                    self._is_loaded = True
                logger.info("Piper neural ONNX TTS loaded (%s, %d Hz).", vid, self._piper_voice.config.sample_rate)
                return True
            except Exception as e:
                logger.warning("Could not load Piper neural TTS '%s' (will use SAPI5 fallback): %s", vid, e)
                self._piper_voice = None
                self._loaded_piper_voice_id = None
                return False

    def prewarm_async(
        self,
        is_still_local_fn: Optional[Callable[[], bool]] = None,
        on_ready: Optional[Callable[[], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
    ):
        """
        Pre-warm Whisper STT, Qwen2.5 LLM, and Piper Neural TTS in a background thread
        when the user selects 'Model' mode, eliminating first-turn cold delay.
        Aborts and evicts immediately if user switches back to Cloud ('API Key') mid-load.
        """
        if self._prewarm_thread and self._prewarm_thread.is_alive():
            return

        def _emit_prog(pct: int, msg: str):
            if on_progress:
                try:
                    on_progress(pct, msg)
                except Exception:
                    pass

        def _worker():
            logger.info("Pre-warming local AI pipeline in background...")
            steps = (
                (15, "Loading Whisper speech model...", self.load_model),
                (48, "Loading Piper neural voice...", self.load_tts),
                (75, "Warming local LLM on Vulkan GPU...", self.load_llm),
            )
            for pct, msg, step_fn in steps:
                if is_still_local_fn and not is_still_local_fn():
                    logger.info("Engine switched away from local mode during pre-warm; evicting.")
                    self.unload_model()
                    return
                _emit_prog(pct, msg)
                step_fn()

            if is_still_local_fn and not is_still_local_fn():
                self.unload_model()
                return

            logger.info("Local AI pipeline pre-warmed and ready for instant response.")
            _emit_prog(100, "Offline GPU Engine Ready")
            if on_ready:
                try:
                    on_ready()
                except Exception:
                    pass

        self._prewarm_thread = threading.Thread(target=_worker, name="AURA_LocalPrewarm", daemon=True)
        self._prewarm_thread.start()

    def unload_model(self):
        """
        Evict all local models (Whisper + LLM + Vision + Piper TTS) from RAM/VRAM completely.
        Ensures 0 MB memory overhead when switched to Cloud / API Key mode.
        """
        with self._lock:
            has_whisper = self._whisper_model is not None
            has_llm = self._llm_model is not None
            has_vision = self._vision_model is not None or self._vision_handler is not None
            has_tts = self._piper_voice is not None
            if not self._is_loaded and not has_whisper and not has_llm and not has_vision and not has_tts:
                return

            logger.info("Evicting Local AI Engine models from memory (Cloud Mode active)...")
            self._whisper_model = None
            self._is_loaded = False

        self._evict_llm_only()
        self._evict_vision_only()

        with self._tts_lock:
            self._piper_voice = None
            self._loaded_piper_voice_id = None
        self._loaded_llm_tier = ""
        self._active_gpu_name = "CPU"
        self._last_vision_frame = None

        self._chat_history.clear()
        # Only run cyclic GC on the main GUI thread so PySide6 QObjects are never finalized from worker threads
        if threading.current_thread() is threading.main_thread():
            gc.collect()
        logger.info("Local AI Engine memory eviction complete. Local RAM: 0 MB.")

    def _build_dynamic_stt_prompt(self) -> str:
        """Condition Whisper with core commands + the user's current foreground window title."""
        try:
            from ai.system_actions import action_dispatcher
            win = action_dispatcher.get_active_window_title()
            if win and win != "Desktop Screen":
                return f"{STT_INITIAL_PROMPT} Current window: {win[:80]}."
        except Exception:
            pass
        return STT_INITIAL_PROMPT

    def transcribe(self, pcm_bytes: bytes, sample_rate: int = 16000) -> str:
        """
        Transcribe raw 16-bit mono PCM microphone bytes to text offline.
        Uses Silero VAD filtering + dynamic active-window priming for higher accuracy.
        """
        if not pcm_bytes or len(pcm_bytes) < 3200:  # < 100ms
            return ""

        if self._whisper_model is None:
            self.load_model()

        if self._whisper_model is None:
            logger.warning("Whisper model is not available for local transcription.")
            return ""

        try:
            audio_int16 = np.frombuffer(pcm_bytes, dtype=np.int16)
            audio_float32 = audio_int16.astype(np.float32) / 32768.0
            dyn_prompt = self._build_dynamic_stt_prompt()

            try:
                segments, info = self._whisper_model.transcribe(
                    audio_float32,
                    beam_size=2,
                    language="en",
                    temperature=0.0,
                    condition_on_previous_text=False,
                    initial_prompt=dyn_prompt,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 250, "speech_pad_ms": 180},
                )
            except TypeError:
                segments, info = self._whisper_model.transcribe(
                    audio_float32,
                    beam_size=2,
                    language="en",
                    temperature=0.0,
                    condition_on_previous_text=False,
                    initial_prompt=dyn_prompt,
                )

            parts = [seg.text.strip() for seg in segments if seg.text.strip()]
            transcript = " ".join(parts).strip()
            logger.info("Local STT transcribed (%d bytes): '%s'", len(pcm_bytes), transcript)
            return transcript
        except Exception as e:
            logger.error("Error in local transcription: %s", e)
            return ""

    def _is_screen_query(self, text: str) -> bool:
        """Detect questions or commands that refer to what is currently on the user's screen."""
        lower_q = (text or "").lower()
        # Display setting tweaks ("my screen brightness", "screen resolution") are desktop controls, not visual queries
        if any(ctrl in lower_q for ctrl in ("brightness", "resolution", "refresh rate", "screensaver")):
            return False
        if "@screen" in lower_q:
            return True
        return bool(
            re.search(
                r"\b("
                r"my\s+screen|the\s+screen|on\s+screen|this\s+screen|"
                r"(?:read|see|view|check|watch|describe|analyze|inspect|look\s+at)\s+(?:the\s+|my\s+)?screen|"
                r"screen\s+(?:error|text|shot|content|contents|view|views|image)|"
                r"(?:active|current|this)\s+(?:window|page|tab|video|channel|error|image|photo|picture|chart|graph)|"
                r"what(?:'s|\s+is)\s+(?:on\s+)?(?:the\s+|my\s+)?(?:screen|monitor|display|showing)"
                r")\b",
                lower_q,
            )
        )

    @staticmethod
    def _sanitize_model_output(text: str, partial: bool = False) -> str:
        """
        Strip internal reasoning (<think>...</think>), <tool_call> blocks,
        raw tool JSON, and scratchpad prefixes so only crisp final prose reaches the user.
        """
        if not text:
            return ""
        cleaned = text
        # Strip complete reasoning and tool blocks
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r"<tool_call>.*?</tool_call>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)

        if partial:
            # While streaming, hide any unclosed <think> or <tool_call> block until closed
            cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
            cleaned = re.sub(r"<tool_call>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
            # Suppress unclosed leading JSON tool payload
            if cleaned.lstrip().startswith("{") and '"name"' in cleaned:
                return ""
            # Hold back bare tag prefix being typed token-by-token (e.g. "<th", "<tool")
            tail_tag = re.search(r"<(?:t(?:h(?:i(?:n(?:k)?)?)?|o(?:o(?:l(?:_(?:c(?:a(?:l(?:l)?)?)?)?)?)?)?)?)?$", cleaned, re.IGNORECASE)
            if tail_tag:
                cleaned = cleaned[:tail_tag.start()]

        cleaned = re.sub(r"</?(?:think|tool_call)>", "", cleaned, flags=re.IGNORECASE)
        # Strip leading ReAct-style monologue lines when real answer prose follows
        cleaned = re.sub(
            r"^(?:(?:Thought|Reasoning|Analysis|Action|Observation)\s*:\s*[^\n]*\n+)+",
            "",
            cleaned.lstrip(),
            flags=re.IGNORECASE,
        )
        # Strip standalone JSON tool invocation if no prose wrapped it
        stripped = cleaned.strip()
        if stripped.startswith("{") and stripped.endswith("}") and '"name"' in stripped and '"arguments"' in stripped:
            return ""
        if stripped.startswith(":"):
            stripped = stripped.lstrip(": ").strip()
        return stripped

    @classmethod
    def _emit_buffered_sentences(
        cls,
        text: str,
        on_sentence: Optional[Callable[[str], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Push completed text to optional UI token and TTS sentence callbacks."""
        clean = cls._sanitize_model_output(text or "", partial=False)
        if not clean:
            return
        if on_text_token is not None:
            try:
                on_text_token(clean)
            except Exception:
                pass
        if on_sentence is not None:
            parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", clean) if p.strip()]
            for sent in parts:
                try:
                    on_sentence(sent)
                except Exception:
                    pass

    @classmethod
    def _stream_completion_chunks(
        cls,
        model: Any,
        messages: List[Dict[str, Any]],
        max_tokens: int = 80,
        temperature: float = 0.2,
        on_sentence: Optional[Callable[[str], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Stream a chat completion with sanitized incremental sentence and UI token callbacks."""
        stream = model.create_chat_completion(
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            stream=True,
        )
        raw_parts: List[str] = []
        emitted_tts_len = 0
        last_ui_clean = ""
        tok_counter = 0

        for event in stream:
            delta = event.get("choices", [{}])[0].get("delta", {})
            tok = delta.get("content") or ""
            if not tok:
                continue
            raw_parts.append(tok)
            tok_counter += 1

            clean_so_far = cls._sanitize_model_output("".join(raw_parts), partial=True)
            if not clean_so_far:
                continue

            if on_text_token is not None and clean_so_far != last_ui_clean and (
                tok_counter % 3 == 0 or tok.endswith((".", "!", "?", "\n"))
            ):
                last_ui_clean = clean_so_far
                try:
                    on_text_token(clean_so_far)
                except Exception:
                    pass

            if on_sentence is not None and len(clean_so_far) > emitted_tts_len:
                pending = clean_so_far[emitted_tts_len:]
                if (
                    any(p in pending for p in (". ", "! ", "? ", ".\n", "!\n", "?\n"))
                    or (len(pending) >= 24 and pending.rstrip().endswith((".", "!", "?")))
                ):
                    split_match = re.match(r"^(.*?[.!?])(?:\s+(.*))?$", pending, re.DOTALL)
                    if split_match:
                        ready_sentence = split_match.group(1).strip()
                        if ready_sentence:
                            on_sentence(ready_sentence)
                        consumed = len(split_match.group(1))
                        # Skip whitespace after sentence end
                        while consumed < len(pending) and pending[consumed].isspace():
                            consumed += 1
                        emitted_tts_len += consumed
                elif emitted_tts_len == 0 and len(pending) >= 25 and (
                    any(p in pending for p in (", ", "; ", ",\n", ";\n"))
                    or (pending.rstrip().endswith((",", ";")) and not re.search(r"\d[,;]$", pending.rstrip()))
                ):
                    # First-clause TTS kickoff speeds up time-to-first-audio without chopping later sentences
                    clause_match = re.match(r"^(.{25,}?[,;])(?:\s+(.*))?$", pending, re.DOTALL)
                    if clause_match:
                        ready_clause = clause_match.group(1).strip()
                        if ready_clause:
                            on_sentence(ready_clause)
                        consumed = len(clause_match.group(1))
                        while consumed < len(pending) and pending[consumed].isspace():
                            consumed += 1
                        emitted_tts_len += consumed

        answer = cls._sanitize_model_output("".join(raw_parts), partial=False)
        if on_sentence is not None and answer and len(answer) > emitted_tts_len:
            tail_sentence = answer[emitted_tts_len:].strip()
            if tail_sentence:
                on_sentence(tail_sentence)

        if on_text_token is not None and answer and answer != last_ui_clean:
            try:
                on_text_token(answer)
            except Exception:
                pass
        return answer

    @staticmethod
    def _extract_tool_calls(message_dict: Dict[str, Any]) -> Tuple[List[Tuple[str, Dict[str, Any], str]], str]:
        """Extract OpenAI structured tool_calls or Qwen <tool_call> JSON blocks from a message dict.

        Returns (list of (tool_name, args_dict, call_id), stripped_content).
        """
        parsed: List[Tuple[str, Dict[str, Any], str]] = []
        raw_content = (message_dict.get("content") or "").strip()

        raw_calls = message_dict.get("tool_calls") or []
        for idx, tc in enumerate(raw_calls):
            fn = tc.get("function") or {}
            name = (fn.get("name") or "").strip()
            if not name:
                continue
            raw_args = fn.get("arguments")
            args: Dict[str, Any] = {}
            if isinstance(raw_args, dict):
                args = raw_args
            elif isinstance(raw_args, str) and raw_args.strip():
                try:
                    loaded = json.loads(raw_args)
                    if isinstance(loaded, dict):
                        args = loaded
                except Exception:
                    args = {}
            call_id = str(tc.get("id") or f"call_{idx}")
            parsed.append((name, args, call_id))

        if parsed:
            clean_text = re.sub(r"<tool_call>.*?</tool_call>", "", raw_content, flags=re.DOTALL).strip()
            return parsed, clean_text

        xml_blocks = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", raw_content, flags=re.DOTALL)
        for idx, block in enumerate(xml_blocks):
            try:
                payload = json.loads(block)
                name = str(payload.get("name") or "").strip()
                args = payload.get("arguments")
                if name and isinstance(args, dict):
                    parsed.append((name, args, f"xml_call_{idx}"))
            except Exception:
                continue

        if parsed:
            clean_text = re.sub(r"<tool_call>.*?</tool_call>", "", raw_content, flags=re.DOTALL).strip()
            return parsed, clean_text

        # Rare standalone JSON tool call emitted without <tool_call> tags
        if raw_content.startswith("{") and raw_content.endswith("}") and '"name"' in raw_content:
            try:
                payload = json.loads(raw_content)
                name = str(payload.get("name") or "").strip()
                args = payload.get("arguments")
                if name and isinstance(args, dict):
                    return [(name, args, "json_call_0")], ""
            except Exception:
                pass

        return [], raw_content

    def _should_use_vision(self) -> bool:
        """Return True if pixel Vision inference can run without bypassing injected unit-test LLM mocks."""
        if self._vision_model is not None:
            return True
        # Respect externally injected test mocks on _llm_model when tier label wasn't set by load_llm
        if self._llm_model is not None and not self._loaded_llm_tier:
            return False
        return self._has_cached_vision_model()

    def _is_visual_followup(self, user_text: str) -> bool:
        """Detect follow-up questions about a recently captured screenshot."""
        lower_q = (user_text or "").lower()
        return bool(re.search(
            r"\b(what\s+else|anything\s+else|bottom\s+(?:left|right)|top\s+(?:left|right)|"
            r"on\s+the\s+(?:left|right)|that\s+screenshot|same\s+screen|zoom\s+in|read\s+more)\b",
            lower_q,
        ))

    @staticmethod
    def _is_explicit_visual_query(user_text: str) -> bool:
        """Return True when the screen question specifically concerns pixels/graphics/layout rather than plain text."""
        lower_q = (user_text or "").lower()
        return bool(re.search(
            r"\b("
            r"see\s+(?:the\s+|my\s+)?screen|look\s+at\s+(?:the\s+|my\s+)?screen|"
            r"game|video|image|photo|picture|pic|thumbnail|chart|graph|diagram|plot|"
            r"colou?r|icon|logo|layout|design|looks?\s+like|playing|scene|wallpaper|"
            r"bottom\s+(?:left|right)|top\s+(?:left|right)|(?:left|right)\s+side"
            r")\b",
            lower_q,
        ))

    @staticmethod
    def _select_relevant_tool_names(user_text: str, include_web: bool = False) -> List[str]:
        """Intent-gate offline function calling to 2-5 matching tools (or [] for normal Q&A)."""
        lower_q = (user_text or "").lower()
        selected: List[str] = []

        def _add(*names: str) -> None:
            for name in names:
                if name not in selected:
                    selected.append(name)

        # Files, folders, local documents, and desktop apps
        if re.search(
            r"\b(open|launch|start|find|locate|folder|downloads|documents|desktop|"
            r"pictures|music|videos|file|pdf|docx|txt|csv|log|resume|report|app|"
            r"chrome|edge|vscode|notepad|calculator|explorer|powershell)\b",
            lower_q,
        ):
            _add("open_folder", "search_and_open_file", "open_application", "read_document")

        # Web search / browser lookup
        if re.search(
            r"\b(youtube|google|browser|website|url|look\s+up|search|web|latest|"
            r"news|weather|price|score|stock|live)\b",
            lower_q,
        ):
            _add("open_url_or_search")
            if include_web:
                _add("web_search")

        # System telemetry, timers, audio/media, display & window layout controls
        if re.search(
            r"\b(time|date|battery|cpu|ram|memory|timer|alarm|remind|countdown|"
            r"lock|minimize|maximize|snap|close\s+window|screenshot|brightness|"
            r"dark\s+mode|light\s+mode|volume|mute|play|pause|next|previous|track|song)\b",
            lower_q,
        ):
            _add("get_system_info", "set_timer", "system_control")

        # Clipboard, highlighted selection, notes, and macros
        if re.search(
            r"\b(clipboard|copied|copy|paste|selection|selected|highlighted|"
            r"replace|rewrite|note|notes|save|remember|macro|work\s+mode|focus\s+mode)\b",
            lower_q,
        ):
            _add("read_clipboard", "copy_to_clipboard", "read_selection", "replace_selection", "save_note", "run_macro")

        # Productivity: reminders, to-dos, layouts, notes, calendar, file contents, meetings, undo
        if re.search(r"\b(remind|reminder|to-?do|todo|task|tasks)\b", lower_q):
            _add("add_reminder", "add_todo", "list_tasks", "complete_todo")
        if re.search(r"\b(layout|arrange|windows)\b", lower_q):
            _add("window_layout")
        if re.search(r"\b(calendar|meeting|meetings|schedule|agenda|email|emails|inbox|mail)\b", lower_q):
            _add("calendar", "meeting_notes")
        if re.search(r"\b(mentions?|containing|contains|inside\s+files?|talks\s+about)\b", lower_q):
            _add("search_file_contents")
        if re.search(r"\b(undo|revert|take\s+that\s+back)\b", lower_q):
            _add("undo_last_action")
        if re.search(r"\b(digest|my\s+day|obsidian|notion)\b", lower_q):
            _add("daily_digest", "save_answer_to_notes")

        # Screen capture fallback tool (when user explicitly asks to look/check screen mid-task)
        if re.search(r"\b(screen|window|monitor|display|screenshot|showing)\b", lower_q) and re.search(
            r"\b(check|see|look|capture|snap|watch)\b", lower_q
        ):
            _add("capture_screen_for_vision", "system_control")

        # Cap tool list concisely so prompt prefill stays small even on compound requests
        if "read" in lower_q and any(ext in lower_q for ext in (".txt", ".pdf", ".docx", ".md", ".csv", "document", "file", "notes")):
            _add("read_document", "search_and_open_file")

        return selected[:6]

    def _answer_screen_with_vision(
        self,
        user_text: str,
        pre_captured_context: Optional[Any] = None,
        focus: str = "active",
        voice_mode: bool = False,
        on_sentence: Optional[Callable[[str], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
    ) -> Optional[str]:
        """Inspect the active window pixels via Qwen2.5-VL (3B or 7B) alongside WinRT OCR grounding."""
        if not self._should_use_vision():
            return None

        try:
            from settings.settings_manager import settings_manager
            want_pro_vision = str(settings_manager.get("ai.local_llm_size", "auto") or "").lower() == "vision_pro"
        except Exception:
            want_pro_vision = False

        if self._vision_model is None and not self.load_vision_llm(download_if_missing=False, pro_vision=want_pro_vision):
            return None

        try:
            from ai.system_actions import action_dispatcher
            ok = False
            win_title = "Active Window"
            raw_img_bytes = b""
            ocr_txt = ""
            is_followup = False
            lower_q = (user_text or "").lower()

            if isinstance(pre_captured_context, dict):
                ok = bool(pre_captured_context.get("ok") or pre_captured_context.get("success"))
                win_title = pre_captured_context.get("window_title") or "Active Window"
                raw_img_bytes = pre_captured_context.get("image_bytes") or pre_captured_context.get("_image_bytes") or b""
                ocr_txt = (pre_captured_context.get("ocr_text") or "").strip()
            elif isinstance(pre_captured_context, (tuple, list)) and len(pre_captured_context) >= 3:
                ok = bool(pre_captured_context[0])
                win_title = pre_captured_context[1] or "Active Window"
                raw_img_bytes = pre_captured_context[2] or b""
            else:
                # 45s frame TTL cache reuse for explicit follow-up questions about the current screenshot
                if (
                    self._last_vision_frame is not None
                    and self._is_visual_followup(user_text)
                    and not any(w in lower_q for w in ("refresh", "recapture", "new screenshot", "capture again"))
                ):
                    ts, c_win, c_bytes, c_ocr = self._last_vision_frame
                    if (time.time() - ts) <= 45.0 and c_bytes:
                        ok, win_title, raw_img_bytes, ocr_txt = True, c_win, c_bytes, c_ocr
                        is_followup = True

                if not ok:
                    cap_focus = "full" if any(w in lower_q for w in ("full screen", "entire screen", "desktop")) else focus
                    ok, win_title, raw_img_bytes = action_dispatcher.capture_screen_context(focus=cap_focus)
                    if ok and raw_img_bytes:
                        try:
                            ocr_txt = (action_dispatcher._run_winrt_ocr_bytes(raw_img_bytes, max_chars=1600) or "").strip()
                        except Exception:
                            ocr_txt = ""

            if not ok or not raw_img_bytes:
                return None

            # Update 45s TTL frame cache cleanly (only store raw frame before resizing if fresh capture)
            if not is_followup:
                self._last_vision_frame = (time.time(), win_title or "Active Window", raw_img_bytes, ocr_txt)

            # Adaptive resolution: 896px for fine code/errors/small text, 560px for fast general scenes
            needs_high_detail = any(
                kw in lower_q
                for kw in ("small", "tiny", "error", "traceback", "code", "numbers", "detail", "pixel", "zoom", "text")
            )
            max_dim = 896 if needs_high_detail else 560
            jpeg_qual = 82 if needs_high_detail else 78

            try:
                from PIL import Image
                import io
                with Image.open(io.BytesIO(raw_img_bytes)) as im:
                    if im.width > max_dim or im.height > max_dim or im.format != "JPEG":
                        im = im.convert("RGB")
                        im.thumbnail((max_dim, max_dim))
                        out_buf = io.BytesIO()
                        im.save(out_buf, format="JPEG", quality=jpeg_qual)
                        raw_img_bytes = out_buf.getvalue()
            except Exception:
                pass

            img_b64 = base64.b64encode(raw_img_bytes).decode("ascii")
            win_title = win_title or "Active Window"
            if len(ocr_txt) > 1600:
                ocr_txt = ocr_txt[:1600]

            text_prompt = f"[Active Window: '{win_title}']\n"
            if ocr_txt:
                text_prompt += f"[Supplemental Screen OCR Text]:\n{ocr_txt}\n\n"
            text_prompt += (
                f"User question: {user_text}\n"
                "Summarize cleanly what is visible on the screen in 1-3 clear natural sentences. "
                "Focus on the main app, content, errors, video, or settings rather than reciting toolbar menu lists."
            )

            max_vis_tokens = max(96, min(220, self._compute_token_budget(user_text, voice_mode=voice_mode)))
            vision_messages: List[Dict[str, Any]] = [
                {
                    "role": "system",
                    "content": STATIC_VISION_SYSTEM_PROMPT,
                },
            ]
            if is_followup and self._chat_history:
                vision_messages.extend(self._chat_history[-4:])
            vision_messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                        {"type": "text", "text": text_prompt},
                    ],
                }
            )

            with self._vision_lock:
                if self._vision_model is None:
                    return None
                if on_sentence is not None or on_text_token is not None:
                    try:
                        answer = self._stream_completion_chunks(
                            self._vision_model,
                            vision_messages,
                            max_tokens=max_vis_tokens,
                            temperature=0.2,
                            on_sentence=on_sentence,
                            on_text_token=on_text_token,
                        )
                    except TypeError:
                        res = self._vision_model.create_chat_completion(
                            messages=vision_messages,
                            max_tokens=max_vis_tokens,
                            temperature=0.2,
                        )
                        answer = res["choices"][0]["message"]["content"].strip()
                        self._emit_buffered_sentences(answer, on_sentence, on_text_token)
                else:
                    res = self._vision_model.create_chat_completion(
                        messages=vision_messages,
                        max_tokens=max_vis_tokens,
                        temperature=0.2,
                    )
                    answer = res["choices"][0]["message"]["content"].strip()

            if answer:
                answer = self._sanitize_model_output(answer)
            if answer:
                self._chat_history.append({"role": "user", "content": user_text})
                self._chat_history.append({"role": "assistant", "content": answer})
                if len(self._chat_history) > 8:
                    self._chat_history = self._chat_history[-8:]
                logger.info("Offline Vision LLM response: %s", answer)
                return answer
        except Exception as e:
            logger.warning("Offline Vision inference fell back to OCR+Text (%s).", e)
        return None

    @staticmethod
    def _compute_token_budget(user_text: str, voice_mode: bool = False) -> int:
        """Choose crisp short output budget for commands/voice, or expanded budget for summaries/coding."""
        lower_q = (user_text or "").lower()
        if voice_mode:
            long_voice_triggers = (
                "explain", "summarize", "summary", "compare", "steps", "debug",
                "fix", "code", "draft", "write", "analyze", "describe",
            )
            base = 220 if (any(tok in lower_q for tok in long_voice_triggers) or len(lower_q) > 120) else 72
            try:
                from productivity.answer_style import token_budget
                return token_budget(base)
            except Exception:
                return base

        long_triggers = (
            "explain", "summarize", "summary", "compare", "list", "write", "draft",
            "fix", "debug", "analyze", "how to", "steps", "why ", "email", "code", "describe",
        )
        base = 260 if (any(tok in lower_q for tok in long_triggers) or len(lower_q) > 120) else 88
        try:
            from productivity.answer_style import token_budget
            return token_budget(base)
        except Exception:
            return base

    def _prepare_llm_messages(
        self,
        user_text: str,
        pre_captured_ocr: Optional[Tuple[str, str]] = None,
    ) -> List[Dict[str, Any]]:
        """Build 100% static-system KV-cache friendly messages with runtime context inside the user turn."""
        from datetime import datetime
        prompt_text = user_text
        lower_q = user_text.lower()
        has_screen_context = False
        self._last_screen_ocr = None
        active_win = ""

        # Explicit persistent fact saving ("remember that ...")
        rem_match = re.match(r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", user_text.strip(), re.IGNORECASE)
        if rem_match and len(rem_match.group(1).strip()) >= 4:
            try:
                from history.memory_store import memory_store
                memory_store.save_fact(rem_match.group(1).strip())
            except Exception:
                pass

        # Skip runtime context / FTS recall noise on pure social greetings
        is_pure_greeting = bool(re.match(
            r"^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening)|nice\s+to\s+meet\s+you|"
            r"pleasure\s+to\s+meet\s+you|how\s+are\s+you|thank(?:s|\s+you)(?:\s+very\s+much)?)[.!?\s]*$",
            user_text.strip(),
            re.IGNORECASE,
        ))

        if not is_pure_greeting:
            try:
                from ai.system_actions import action_dispatcher
                active_win = action_dispatcher.get_active_window_title()
            except Exception:
                active_win = ""

        if any(kw in lower_q for kw in ("selection", "selected text", "i selected", "highlighted")):
            try:
                from ai.system_actions import action_dispatcher
                sel = action_dispatcher.capture_selected_text(max_chars=1400)
                if sel:
                    prompt_text = f"{prompt_text}\n\n[User Highlighted Selection]:\n{sel}"
                    if any(w in lower_q for w in ("replace", "paste", "inline", "in place")):
                        prompt_text += (
                            "\n[Instruction: Transform the highlighted text above and call the "
                            "replace_selection tool with the improved text so it pastes back cleanly.]"
                        )
                else:
                    prompt_text += ("\n\n[Nothing is selected in the window behind AURA. Say so in one "
                                    "sentence and ask the user to highlight the text first.]")
            except Exception:
                pass

        if any(kw in lower_q for kw in ("clipboard", "what i copied", "i copied", "copied text", "copied error")):
            try:
                from ai.system_actions import action_dispatcher
                clip = action_dispatcher.get_clipboard_text_raw(max_chars=1200)
                if clip:
                    prompt_text = f"{prompt_text}\n\n[User Clipboard Content]:\n{clip}"
            except Exception:
                pass

        if pre_captured_ocr is not None:
            win_title, ocr_txt = pre_captured_ocr
            if ocr_txt:
                has_screen_context = True
                self._last_screen_ocr = (win_title, ocr_txt)
                prompt_text = (
                    f"[Active Window: '{win_title}']\n"
                    f"[LIVE SCREEN OCR TEXT]:\n{ocr_txt}\n\n"
                    f"User question: {user_text}\n"
                    "Summarize clearly in 1-3 natural sentences what the user is looking at using facts from the screen text above. "
                    "Do NOT copy raw IDE/browser top menu bar word lists verbatim."
                )
        elif self._is_screen_query(user_text):
            try:
                from ai.system_actions import action_dispatcher
                ok, win_title, ocr_txt = action_dispatcher.ocr_screen_text(max_chars=2600)
                if ok and ocr_txt:
                    has_screen_context = True
                    self._last_screen_ocr = (win_title, ocr_txt)
                    prompt_text = (
                        f"[Active Window: '{win_title}']\n"
                        f"[LIVE SCREEN OCR TEXT]:\n{ocr_txt}\n\n"
                        f"User question: {user_text}\n"
                        "Summarize clearly in 1-3 natural sentences what the user is looking at using facts from the screen text above. "
                        "Do NOT copy raw IDE/browser top menu bar word lists verbatim."
                    )
                elif win_title:
                    has_screen_context = True
                    self._last_screen_ocr = (win_title, "")
                    prompt_text = f"[Active Window: '{win_title}' (no readable text extracted)]\n\nQuestion: {user_text}"
            except Exception:
                pass

        # Dynamic context (clock, foreground window, recalled FTS5 memory) goes inside the user turn
        # so messages[0]["content"] remains 100% static for llama.cpp KV-prefix reuse across turns.
        user_header_parts: List[str] = []
        if not is_pure_greeting:
            now = datetime.now()
            runtime_ctx = f"[Current Local Date/Time: {now.strftime('%A, %B %d, %Y at %I:%M %p')}"
            if active_win:
                runtime_ctx += f" | Active Window: {active_win[:70]}"
            runtime_ctx += "]"
            user_header_parts.append(runtime_ctx)

        # Persistent SQLite FTS5 long-term memory recall for non-trivial queries
        if len(lower_q) >= 12 and not has_screen_context and not is_pure_greeting:
            try:
                from history.memory_store import memory_store
                recalled = memory_store.recall(user_text, limit=2)
                if recalled:
                    lines = []
                    for item in recalled:
                        if item["kind"] == "fact":
                            lines.append(f"- Saved note: {item['answer'][:160]}")
                        else:
                            lines.append(f"- Past Q: {item['question'][:90]} -> A: {item['answer'][:140]}")
                    user_header_parts.append("[Recalled Memory]:\n" + "\n".join(lines))
            except Exception:
                pass

        if user_header_parts:
            prompt_text = "\n".join(user_header_parts) + "\n\n" + prompt_text

        # Answer length (Brief / Normal / Detailed) rides in the user turn; the system prompt stays fixed
        if not is_pure_greeting and not has_screen_context:
            try:
                from productivity.answer_style import offline_instruction
                length_note = offline_instruction()
                if length_note:
                    prompt_text += f"\n\n[Answer length: {length_note}]"
            except Exception:
                pass

        messages: List[Dict[str, Any]] = [
            {
                "role": "system",
                "content": STATIC_SYSTEM_PROMPT,
            }
        ]
        if self._chat_history and not has_screen_context:
            messages.extend(self._chat_history[-6:])
        messages.append({"role": "user", "content": prompt_text})
        return messages

    def _generate_llm_response(
        self,
        user_text: str,
        on_sentence: Optional[Callable[[str], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
        voice_mode: bool = False,
    ) -> Optional[str]:
        """Generate a direct, accurate offline answer using OCR-first hybrid routing, trimmed tools, or Vision."""
        pre_captured_ocr: Optional[Tuple[str, str]] = None
        is_screen = self._is_screen_query(user_text)

        if is_screen:
            if self._is_explicit_visual_query(user_text) or self._is_visual_followup(user_text):
                vision_answer = self._answer_screen_with_vision(
                    user_text,
                    voice_mode=voice_mode,
                    on_sentence=on_sentence,
                    on_text_token=on_text_token,
                )
                if vision_answer:
                    return vision_answer
            elif self._should_use_vision():
                # OCR-first hybrid screen routing: skip expensive Vision patch encoding when WinRT OCR
                # already extracted rich readable text (code, terminals, settings, chats, errors).
                try:
                    from ai.system_actions import action_dispatcher
                    lower_q = (user_text or "").lower()
                    cap_focus = "full" if any(w in lower_q for w in ("full screen", "entire screen", "desktop")) else "active"
                    ok, win_title, raw_img_bytes = action_dispatcher.capture_screen_context(focus=cap_focus)
                    ocr_txt = ""
                    if ok and raw_img_bytes:
                        ocr_txt = (action_dispatcher._run_winrt_ocr_bytes(raw_img_bytes, max_chars=2600) or "").strip()
                    cleaned_ocr = action_dispatcher._clean_ocr_preview(ocr_txt, max_len=2600) if ocr_txt else ""
                    if len(cleaned_ocr) >= 40 and len(cleaned_ocr.split()) >= 5:
                        pre_captured_ocr = (win_title or "Active Window", ocr_txt)
                    elif ok and raw_img_bytes:
                        vision_answer = self._answer_screen_with_vision(
                            user_text,
                            pre_captured_context={"ok": True, "window_title": win_title, "image_bytes": raw_img_bytes, "ocr_text": ocr_txt},
                            voice_mode=voice_mode,
                            on_sentence=on_sentence,
                            on_text_token=on_text_token,
                        )
                        if vision_answer:
                            return vision_answer
                except Exception:
                    pass

        if self._llm_model is None and self._vision_model is None:
            if not self.load_llm():
                return None

        active_model = self._llm_model if self._llm_model is not None else self._vision_model
        active_lock = self._llm_lock if self._llm_model is not None else self._vision_lock
        if active_model is None:
            return None

        token_budget = self._compute_token_budget(user_text, voice_mode=voice_mode)

        try:
            with active_lock:
                active_model = self._llm_model if self._llm_model is not None else self._vision_model
                if active_model is None:
                    return None

                messages: List[Dict[str, Any]] = self._prepare_llm_messages(
                    user_text,
                    pre_captured_ocr=pre_captured_ocr,
                )

                # Intent-gate tool schemas so normal factual Q&A skips tool prefill & blocking pass completely
                is_greeting = bool(re.match(
                    r"^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening)|nice\s+to\s+meet\s+you|"
                    r"pleasure\s+to\s+meet\s+you|how\s+are\s+you|thank(?:s|\s+you)(?:\s+very\s+much)?)[.!?\s]*$",
                    user_text.strip(),
                    re.IGNORECASE,
                ))
                try:
                    from settings.settings_manager import settings_manager
                    allow_web = bool(settings_manager.get("ai.offline_web_search", False))
                except Exception:
                    allow_web = False

                relevant_names: List[str] = []
                if not is_greeting and not getattr(self, "_last_screen_ocr", None) and not is_screen:
                    relevant_names = self._select_relevant_tool_names(user_text, include_web=allow_web)

                answer = ""

                if relevant_names:
                    try:
                        from ai.system_actions import action_dispatcher
                        tool_schemas = action_dispatcher.get_openai_tool_schemas(
                            include_web=allow_web,
                            tool_names=relevant_names,
                        )

                        # Up to 3 chained tool rounds preserving structured tool_calls history
                        for _round in range(3):
                            tool_res = active_model.create_chat_completion(
                                messages=messages,
                                tools=tool_schemas,
                                tool_choice="auto",
                                max_tokens=max(120, token_budget),
                                temperature=0.1,
                            )
                            msg = tool_res["choices"][0]["message"]
                            tool_calls, stripped = self._extract_tool_calls(msg)
                            if not tool_calls:
                                clean_final = self._sanitize_model_output(stripped)
                                if clean_final:
                                    answer = clean_final
                                    self._emit_buffered_sentences(answer, on_sentence, on_text_token)
                                break

                            tool_outputs: List[Tuple[str, Dict[str, Any], str]] = []
                            for t_name, t_args, t_id in tool_calls[:2]:
                                logger.info("Offline LLM invoked tool '%s' (round %d) with %s", t_name, _round + 1, t_args)
                                exec_out = action_dispatcher.execute_tool_call(t_name, t_args)
                                if t_name == "capture_screen_for_vision" and isinstance(exec_out, dict) and (exec_out.get("ok") or exec_out.get("success")):
                                    vis_reply = self._answer_screen_with_vision(
                                        user_text,
                                        pre_captured_context=exec_out,
                                        voice_mode=voice_mode,
                                        on_sentence=on_sentence,
                                        on_text_token=on_text_token,
                                    )
                                    if vis_reply:
                                        return vis_reply
                                    ocr_hint = (exec_out.get("ocr_text") or "")[:1400]
                                    exec_out = {
                                        "ok": True,
                                        "window_title": exec_out.get("window_title", ""),
                                        "ocr_text": ocr_hint,
                                    }
                                tool_outputs.append((t_name, exec_out, t_id))

                            assistant_msg: Dict[str, Any] = {"role": "assistant", "content": stripped or ""}
                            if isinstance(msg.get("tool_calls"), list) and msg.get("tool_calls"):
                                assistant_msg["tool_calls"] = msg["tool_calls"]
                            messages.append(assistant_msg)

                            for t_name, exec_out, t_id in tool_outputs:
                                safe_payload = {
                                    k: v for k, v in exec_out.items()
                                    if k not in ("image_bytes", "_image_bytes")
                                }
                                messages.append({
                                    "role": "tool",
                                    "tool_call_id": t_id,
                                    "name": t_name,
                                    "content": json.dumps(safe_payload, ensure_ascii=False),
                                })

                        # If loop completed 3 tool rounds without producing final text, generate final summary
                        if not answer and messages and messages[-1].get("role") == "tool":
                            if on_sentence is not None or on_text_token is not None:
                                answer = self._stream_completion_chunks(
                                    active_model,
                                    messages,
                                    max_tokens=token_budget,
                                    temperature=0.2,
                                    on_sentence=on_sentence,
                                    on_text_token=on_text_token,
                                )
                            else:
                                follow = active_model.create_chat_completion(
                                    messages=messages,
                                    max_tokens=token_budget,
                                    temperature=0.2,
                                )
                                answer = self._sanitize_model_output(follow["choices"][0]["message"]["content"].strip())
                    except TypeError:
                        # Mock / older handler that does not accept tools= kwarg -> fall through to classic call
                        answer = ""
                    except Exception as tool_err:
                        logger.warning("Offline tool-calling pass fell back (%s).", tool_err)
                        answer = ""

                if not answer:
                    if on_sentence is not None or on_text_token is not None:
                        answer = self._stream_completion_chunks(
                            active_model,
                            messages,
                            max_tokens=token_budget,
                            temperature=0.2,
                            on_sentence=on_sentence,
                            on_text_token=on_text_token,
                        )
                    else:
                        result = active_model.create_chat_completion(
                            messages=messages,
                            max_tokens=token_budget,
                            temperature=0.2,
                        )
                        answer = result["choices"][0]["message"]["content"].strip()

                if answer:
                    answer = self._sanitize_model_output(answer, partial=False)
                if answer:
                    screen_info = getattr(self, "_last_screen_ocr", None)
                    self._last_screen_ocr = None
                    if screen_info:
                        win_title, ocr_txt = screen_info
                        ans_low = answer.lower()
                        if any(bad in ans_low for bad in ("cannot access", "can't access", "do not have access", "don't have access", "currently offline", "cannot see your screen")):
                            if ocr_txt:
                                preview = action_dispatcher._clean_ocr_preview(ocr_txt, max_len=200)
                                answer = f"On '{win_title}', I see: {preview}"
                            else:
                                answer = f"Your active window is '{win_title}', but no readable text was detected."
                    self._chat_history.append({"role": "user", "content": user_text})
                    self._chat_history.append({"role": "assistant", "content": answer})
                    if len(self._chat_history) > 8:
                        self._chat_history = self._chat_history[-8:]
                    logger.info("Built-in offline LLM response: %s", answer)
                    return answer
        except Exception as e:
            logger.error("Error in built-in offline LLM inference: %s", e)
        return None

    def generate_response(self, user_text: str) -> str:
        """
        Generate an accurate, natural response offline:
        1. Agentic Desktop Actions (open folders, files, Edge/Chrome, YouTube, time/date/telemetry, clipboard).
        2. Exact AST Math Solver (instant deterministic arithmetic).
        3. Built-in Standalone Offline LLM (Qwen2.5-1.5B-Instruct GGUF) for general knowledge & conversation.
        4. Optional local Ollama server.
        5. Lightweight rule-based fallback.
        """
        if not user_text or not user_text.strip():
            return "I am listening. How can I help you?"

        clean_text = user_text.strip().lower()

        if not self._is_screen_query(user_text):
            try:
                from ai.system_actions import action_dispatcher
                action_result = action_dispatcher.parse_and_execute(user_text)
                if action_result:
                    return action_result
            except Exception as ae:
                logger.error("Error checking system actions: %s", ae)

        math_result = self._solve_math(clean_text)
        if math_result is not None:
            return math_result

        llm_resp = self._generate_llm_response(user_text)
        if llm_resp:
            return llm_resp

        ollama_resp = self._try_ollama_response(user_text)
        if ollama_resp:
            return ollama_resp

        return self._builtin_offline_reasoning(clean_text, user_text)

    def complete(self, instruction: str, text: str, max_tokens: int = 400,
                 image_bytes: Optional[bytes] = None) -> Optional[str]:
        """One self-contained text job (rewrite, translate, summarise) on the offline model.

        Unlike generate_response this never runs PC commands, adds no chat history, memory or
        screen context, and leaves the conversation untouched: the text is data, not a request.
        With image_bytes and a vision model loaded, the picture is looked at too.
        """
        if not (text or "").strip() and not image_bytes:
            return None
        if image_bytes:
            try:
                answer = self._answer_screen_with_vision(
                    f"{instruction}\n\n{text}".strip(),
                    pre_captured_context={"ok": True, "window_title": "Selected area",
                                          "image_bytes": image_bytes, "ocr_text": text or ""},
                )
                if answer:
                    return answer
            except Exception as e:
                logger.debug("Vision pass skipped: %s", e)
            if not (text or "").strip():
                return None
        if self._llm_model is None and self._vision_model is None:
            if not self.load_llm():
                return None
        model = self._llm_model if self._llm_model is not None else self._vision_model
        lock = self._llm_lock if self._llm_model is not None else self._vision_lock
        if model is None:
            return None
        messages = [
            {"role": "system", "content": (
                "You are a precise writing assistant. Follow the instruction exactly and output only "
                "the result, with no preamble, quotes or explanation of what you changed.")},
            {"role": "user", "content": f"{instruction}\n\n<<<\n{text.strip()}\n>>>"},
        ]
        try:
            with lock:
                res = model.create_chat_completion(
                    messages=messages, max_tokens=max(64, int(max_tokens)), temperature=0.2)
            out = res["choices"][0]["message"].get("content") or ""
        except Exception as e:
            logger.warning("Offline text job failed: %s", e)
            return None
        out = self._sanitize_model_output(out).strip()
        out = re.sub(r"^(?:<<<|>>>)\s*|\s*(?:<<<|>>>)$", "", out).strip()
        return out or None

    def _try_ollama_response(self, prompt: str) -> Optional[str]:
        """Query local Ollama server if running on localhost:11434."""
        now = time.time()
        if self._ollama_available is False and (now - self._ollama_checked_time) < 30.0:
            return None

        try:
            import json
            req = urllib.request.Request("http://127.0.0.1:11434/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=0.2) as resp:
                data = json.loads(resp.read().decode())
                models = data.get("models", [])
                if not models:
                    self._ollama_available = False
                    self._ollama_checked_time = now
                    return None

                model_name = models[0].get("name", "llama3.2")
                self._ollama_available = True
                self._ollama_checked_time = now

                post_data = json.dumps({
                    "model": model_name,
                    "prompt": f"Respond directly in under 15 words: {prompt}",
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 40}
                }).encode("utf-8")

                gen_req = urllib.request.Request(
                    "http://127.0.0.1:11434/api/generate",
                    data=post_data,
                    headers={"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(gen_req, timeout=3.0) as gen_resp:
                    gen_data = json.loads(gen_resp.read().decode())
                    answer = gen_data.get("response", "").strip()
                    if answer:
                        logger.info("Ollama local response: %s", answer)
                        return answer
        except Exception:
            self._ollama_available = False
            self._ollama_checked_time = now
            return None

    def _builtin_offline_reasoning(self, clean_text: str, original_text: str) -> str:
        """Lightweight offline fallback when GGUF LLM weights are unavailable."""
        math_result = self._solve_math(clean_text)
        if math_result is not None:
            return math_result

        if any(w in clean_text for w in ["nice to meet you", "pleasure to meet you", "glad to meet you", "great to meet you"]):
            return "It's a pleasure to meet you too! How can I help you today?"

        if any(w in clean_text for w in ["good morning"]):
            return "Good morning! Hope you're having a wonderful day. How can I help?"

        if any(w in clean_text for w in ["good afternoon"]):
            return "Good afternoon! What can I assist you with?"

        if any(w in clean_text for w in ["good evening"]):
            return "Good evening! Ready to assist you."

        if any(w in clean_text for w in ["good night", "sweet dreams"]):
            return "Good night! Have a restful sleep."

        if any(clean_text.startswith(w) for w in ["hello", "hi", "hey"]):
            return "Hello! I am ready to assist you."

        if any(w in clean_text for w in ["how are you", "how are you doing", "how's it going", "how do you do"]):
            return "I am doing great, thank you! Ready to help you with anything."

        if any(w in clean_text for w in ["thank you", "thanks", "appreciate it"]):
            return "You are very welcome! Always here to assist."

        if any(w in clean_text for w in ["who are you", "what is your name"]):
            return "I am AURA, your voice assistant running locally on your device."

        if any(w in clean_text for w in ["what can you do", "features", "help me", "commands"]):
            return "I can answer general questions, open folders, launch Edge or YouTube, search files, and solve math."

        if "prime minister of india" in clean_text:
            return "The Prime Minister of India is Narendra Modi."
        if "capital of france" in clean_text:
            return "The capital of France is Paris."
        if "capital of india" in clean_text:
            return "The capital of India is New Delhi."

        if self._is_screen_query(original_text):
            try:
                from ai.system_actions import action_dispatcher
                ok, win_title, ocr_txt = action_dispatcher.ocr_screen_text(max_chars=400)
                if ok and ocr_txt:
                    preview = action_dispatcher._clean_ocr_preview(ocr_txt, max_len=200)
                    return f"On '{win_title}', I see: {preview}"
            except Exception:
                pass

        return "Please make sure the local model weights are downloaded or switch to API Key mode to answer this question."

    def _solve_math(self, text: str) -> Optional[str]:
        """Safely parse and evaluate simple mathematical queries."""
        try:
            pct_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:percent|%)\s+of\s+(\d+(?:\.\d+)?)", text)
            if pct_match:
                pct = float(pct_match.group(1))
                val = float(pct_match.group(2))
                ans = (pct / 100.0) * val
                return f"{pct:g} percent of {val:g} is {ans:g}."

            sqrt_match = re.search(r"square root of\s+(\d+(?:\.\d+)?)", text)
            if sqrt_match:
                val = float(sqrt_match.group(1))
                ans = math.sqrt(val)
                return f"The square root of {val:g} is {ans:g}."

            expr = text
            expr = re.sub(r"\bplus\b", "+", expr)
            expr = re.sub(r"\bminus\b", "-", expr)
            expr = re.sub(r"\btimes\b|\bmultiplied by\b", "*", expr)
            expr = re.sub(r"\bdivided by\b", "/", expr)
            expr = re.sub(r"\bto the power of\b", "**", expr)
            expr = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " * ", expr)
            expr = expr.replace("÷", "/")

            # The whole chain ("7 * 8 / 4", "10 - 3 + 2"), not just the first pair of numbers
            calc_match = re.search(
                r"(\d+(?:\.\d+)?(?:\s*(?:\*\*|[\+\-\*\/\%])\s*\d+(?:\.\d+)?)+)", expr)
            if calc_match:
                candidate = calc_match.group(1)
                import ast
                import operator as op

                operators = {
                    ast.Add: op.add,
                    ast.Sub: op.sub,
                    ast.Mult: op.mul,
                    ast.Div: op.truediv,
                    ast.Mod: op.mod,
                    ast.Pow: op.pow,
                    ast.USub: op.neg
                }

                def eval_expr(node):
                    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                        return node.value
                    elif isinstance(node, ast.BinOp):
                        left = eval_expr(node.left)
                        right = eval_expr(node.right)
                        if isinstance(node.op, ast.Pow) and abs(right) > 100:
                            raise ValueError("exponent too large")
                        return operators[type(node.op)](left, right)
                    elif isinstance(node, ast.UnaryOp):
                        operand = eval_expr(node.operand)
                        return operators[type(node.op)](operand)
                    else:
                        raise TypeError(node)

                parsed = ast.parse(candidate, mode="eval")
                result = eval_expr(parsed.body)
                if isinstance(result, float) and result.is_integer() and abs(result) < 1e15:
                    result = int(result)
                if isinstance(result, int):
                    shown = str(result)
                else:
                    shown = f"{round(result, 6):.10g}"
                return f"The answer is {shown}."
        except Exception:
            return None
        return None

    def _synthesize_piper(self, text: str, target_sample_rate: int = 24000) -> Optional[bytes]:
        """Synthesize natural neural speech via Piper ONNX and resample cleanly to target_sample_rate."""
        # load_tts() returns at once when the selected voice is already loaded, and swaps
        # it in when the user picked another voice since the last reply.
        if not self.load_tts():
            return None

        try:
            with self._tts_lock:
                if self._piper_voice is None:
                    return None
                sr = int(self._piper_voice.config.sample_rate)
                chunks = list(self._piper_voice.synthesize(text))
                raw_pcm = b"".join(c.audio_int16_bytes for c in chunks)

            if not raw_pcm:
                return b""

            data = np.frombuffer(raw_pcm, dtype=np.int16)
            if sr != target_sample_rate and len(data) > 0:
                g = math.gcd(target_sample_rate, sr)
                resampled = sps.resample_poly(data.astype(np.float32), target_sample_rate // g, sr // g)
                pcm_out = np.clip(resampled, -32768, 32767).astype(np.int16).tobytes()
            else:
                pcm_out = data.tobytes()

            logger.info("Piper neural TTS synthesized '%s' -> %d bytes at %dHz", text[:30], len(pcm_out), target_sample_rate)
            return pcm_out
        except Exception as e:
            logger.warning("Piper synthesis failed (%s), falling back to SAPI5.", e)
            return None

    def _synthesize_sapi5(self, text: str, target_sample_rate: int = 24000) -> bytes:
        """Fallback offline speech synthesis via Windows native SAPI5."""
        temp_wav = os.path.join(tempfile.gettempdir(), f"aura_tts_{os.getpid()}_{time.time_ns()}.wav")
        try:
            import win32com.client
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            fs = win32com.client.Dispatch("SAPI.SpFileStream")
            fs.Open(temp_wav, 3, False)
            voice.AudioOutputStream = fs
            voice.Rate = 1
            voice.Volume = 100
            voice.Speak(text)
            fs.Close()

            with wave.open(temp_wav, "rb") as wf:
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                framerate = wf.getframerate()
                frames = wf.readframes(wf.getnframes())

            if sample_width == 2:
                data = np.frombuffer(frames, dtype=np.int16)
            elif sample_width == 1:
                data = (np.frombuffer(frames, dtype=np.uint8).astype(np.int16) - 128) * 256
            else:
                data = np.frombuffer(frames, dtype=np.int16)

            if channels > 1:
                data = data.reshape(-1, channels).mean(axis=1).astype(np.int16)

            if framerate != target_sample_rate and len(data) > 0:
                g = math.gcd(target_sample_rate, framerate)
                resampled = sps.resample_poly(data.astype(np.float32), target_sample_rate // g, framerate // g)
                pcm_out = np.clip(resampled, -32768, 32767).astype(np.int16).tobytes()
            else:
                pcm_out = data.tobytes()

            logger.info("SAPI5 fallback TTS synthesized '%s' -> %d bytes at %dHz", text[:30], len(pcm_out), target_sample_rate)
            return pcm_out
        except Exception as e:
            logger.error("Error in SAPI5 speech synthesis: %s", e)
            return b""
        finally:
            if os.path.exists(temp_wav):
                try:
                    os.remove(temp_wav)
                except Exception:
                    pass

    def synthesize(self, text: str, target_sample_rate: int = 24000) -> bytes:
        """
        Synthesize natural speech offline using Piper Neural ONNX TTS,
        with automatic Windows SAPI5 fallback if unavailable.
        """
        if not text or not text.strip():
            return b""

        piper_pcm = self._synthesize_piper(text, target_sample_rate=target_sample_rate)
        if piper_pcm:
            return piper_pcm
        return self._synthesize_sapi5(text, target_sample_rate=target_sample_rate)

    # Convenience alias
    speak_to_pcm = synthesize

    def process_turn(
        self,
        audio_bytes: bytes,
        on_chunk: Optional[Callable[[bytes], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
        on_question_transcribed: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, str, bytes]:
        """
        Execute a complete end-to-end offline turn with progressive sentence & text streaming:
        1. Local STT (Whisper base.en) -> user query text (emitted early to UI before LLM runs)
        2. Agentic Actions / Math -> immediate reply, OR Qwen2.5 LLM streaming tokens & sentences
        3. Piper Neural ONNX TTS synthesizes each sentence cleanly to 24kHz PCM as it finishes
        Returns (user_text, assistant_text, full_pcm_audio).
        """
        user_text = self.transcribe(audio_bytes)
        if not user_text:
            return "", "", b""
        if on_question_transcribed is not None:
            try:
                on_question_transcribed(user_text)
            except Exception:
                pass
        _, assistant_text, full_pcm = self.process_text_query(
            user_text,
            speak=True,
            on_chunk=on_chunk,
            on_text_token=on_text_token,
        )
        return user_text, assistant_text, full_pcm

    def process_text_query(
        self,
        user_text: str,
        speak: bool = False,
        on_chunk: Optional[Callable[[bytes], None]] = None,
        on_text_token: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, str, bytes]:
        """
        Process a direct text query (e.g. from Silent Input Bar or post-STT)
        with optional live text token streaming and optional neural audio synthesis.
        """
        if not user_text or not user_text.strip():
            return "", "", b""

        clean_text = user_text.strip().lower()

        fast_reply: Optional[str] = None
        if not self._is_screen_query(user_text):
            try:
                from ai.system_actions import action_dispatcher
                fast_reply = action_dispatcher.parse_and_execute(user_text)
            except Exception as ae:
                logger.error("Error checking system actions: %s", ae)

        if fast_reply is None:
            fast_reply = self._solve_math(clean_text)

        if fast_reply is not None:
            if on_text_token:
                try:
                    on_text_token(fast_reply)
                except Exception:
                    pass
            pcm_audio = self.synthesize(fast_reply, target_sample_rate=24000) if speak else b""
            if speak and on_chunk and pcm_audio:
                chunk_size = 4800
                for i in range(0, len(pcm_audio), chunk_size):
                    on_chunk(pcm_audio[i:i + chunk_size])
            return user_text, fast_reply, pcm_audio

        accumulated_audio = bytearray()

        def _on_sentence(sentence: str):
            if not speak:
                return
            sent_pcm = self.synthesize(sentence, target_sample_rate=24000)
            if sent_pcm:
                accumulated_audio.extend(sent_pcm)
                if on_chunk:
                    chunk_size = 4800
                    for i in range(0, len(sent_pcm), chunk_size):
                        on_chunk(sent_pcm[i:i + chunk_size])

        assistant_text = self._generate_llm_response(
            user_text,
            on_sentence=_on_sentence if (speak and on_chunk) else None,
            on_text_token=on_text_token,
            voice_mode=speak,
        )

        if assistant_text:
            if speak and not on_chunk:
                pcm_audio = self.synthesize(assistant_text, target_sample_rate=24000)
                return user_text, assistant_text, pcm_audio
            return user_text, assistant_text, bytes(accumulated_audio)

        assistant_text = self._try_ollama_response(user_text) or self._builtin_offline_reasoning(clean_text, user_text)
        if on_text_token:
            try:
                on_text_token(assistant_text)
            except Exception:
                pass
        pcm_audio = self.synthesize(assistant_text, target_sample_rate=24000) if speak else b""
        if speak and on_chunk and pcm_audio:
            chunk_size = 4800
            for i in range(0, len(pcm_audio), chunk_size):
                on_chunk(pcm_audio[i:i + chunk_size])

        return user_text, assistant_text, pcm_audio


local_engine = LocalAIEngine.get_instance()
