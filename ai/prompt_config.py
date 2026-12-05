"""
System Instructions and Gemini Live Configuration.
Enforces strict one-word or one-short-sentence (<12 words) answers
mandated by the product requirements, with natural humanized vocal delivery
and rich voice profile mappings (Indian, American, British).
"""

from typing import Optional, List, Dict
from google.genai import types

# Answer only the newest question, but keep earlier turns as context so follow-ups
# ("where do I live?", "and its population?") work. A stricter "never reference previous
# questions" rule made Gemini Live forget facts from the turn before.
CONVERSATION_CONTEXT_RULE = (
    "Answer the user's latest question. Use earlier turns of this conversation as context "
    "(names, places, what 'it' or 'that' refers to), but never repeat, summarize or prefix "
    "your reply with earlier answers."
)

# Base brevity instruction
SYSTEM_INSTRUCTION = (
    "You are an extremely concise personal voice assistant.\n\n"
    "Answer the user's question directly.\n\n"
    f"{CONVERSATION_CONTEXT_RULE}\n\n"
    "Use one word whenever possible.\n\n"
    "Otherwise, use exactly one short sentence, ideally fewer than 12 words.\n\n"
    "Never provide lengthy explanations, introductions, greetings, unnecessary examples, bullet points or repeated questions.\n\n"
    "Do not say 'Sure', 'Of course', or 'Certainly'.\n\n"
    "Do not repeat the user's question.\n\n"
    "Speak clearly, fluently, and naturally with clear pronunciation from start to finish at a steady, comfortable pace.\n\n"
    "If the answer requires additional context, provide only the most important information.\n\n"
    "If information is uncertain, say so briefly.\n\n"
    "Never invent current information.\n\n"
    "If you cannot understand the question, ask the user to repeat it in a short sentence.\n\n"
    "PHONETIC & DOMAIN VOCABULARY PRIMING:\n"
    "Accurately recognize and transcribe Indian names, locations, financial terms, and technical acronyms:\n"
    "- Financial & Government: Aadhaar, UPI, PAN, KYC, Lakh, Crore, Rupee, GST, EPFO, RBI, NEFT, IMPS, PF, TDS.\n"
    "- Geography & Cities: Bengaluru, Hyderabad, Chennai, Mumbai, Pune, Delhi, New Delhi, Kolkata, Ahmedabad, Gurgaon, Noida, Jaipur, Kochi.\n"
    "- Technology & Computing: API, AI, ML, LLM, GPU, CPU, RAM, SQL, JSON, HTTP, HTTPS, SDK, PTT, UI, UX, OS, PC, PyTorch, Python, GitHub.\n"
    "- Indian Context: Accurately understand Indian counting units (Lakh, Crore) and Indian English phonetics without altering proper nouns into unrelated English words."
)

# Rich Voice Profiles with clear bracketed descriptions
VOICE_PROFILES: List[Dict[str, str]] = [
    {
        "id": "Aoede_IN",
        "voice_name": "Aoede",
        "display": "Aoede (Indian - Female, Warm & Natural Human Voice)",
        "accent": "Indian English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in an authentic, warm, and natural Indian English female voice. "
            "Use natural Indian English intonation, clear articulation, and human conversational warmth. "
            "Sound like a real, living, articulate Indian woman speaking with natural inflection and breathing. "
            "Never sound robotic, synthetic, flat, or monotone."
        )
    },
    {
        "id": "Kore_IN",
        "voice_name": "Kore",
        "display": "Kore (Indian - Female, Clear & Professional Human Voice)",
        "accent": "Indian English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a clear, polished, professional Indian English female voice. "
            "Use crisp, articulate Indian English diction with confident and natural human expression. "
            "Ensure the delivery sounds completely human, poised, and free of artificial cadence."
        )
    },
    {
        "id": "Erinome_IN",
        "voice_name": "Erinome",
        "display": "Erinome (Indian - Female, Soft & Friendly Human Voice)",
        "accent": "Indian English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a gentle, warm, and friendly Indian English female voice. "
            "Use soft, natural conversational pacing and melodic Indian English cadence. "
            "Sound genuinely human, warm, and approachable."
        )
    },
    {
        "id": "Puck_IN",
        "voice_name": "Puck",
        "display": "Puck (Indian - Male, Friendly & Conversational Human Voice)",
        "accent": "Indian English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in an authentic, natural Indian English male voice with friendly, conversational energy. "
            "Use natural Indian English pronunciation, upbeat inflection, and authentic human pacing."
        )
    },
    {
        "id": "Fenrir_IN",
        "voice_name": "Fenrir",
        "display": "Fenrir (Indian - Male, Confident & Articulate Human Voice)",
        "accent": "Indian English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in a confident, resonant, articulate Indian English male voice. "
            "Use clear, articulate Indian English diction with natural human presence."
        )
    },
    {
        "id": "Zephyr_US",
        "voice_name": "Zephyr",
        "display": "Zephyr (American - Female, Bright & Natural Conversational)",
        "accent": "American English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a bright, friendly, natural American female voice with expressive human conversational pacing."
        )
    },
    {
        "id": "Aoede_US",
        "voice_name": "Aoede",
        "display": "Aoede (American - Female, Light & Breezy Human Voice)",
        "accent": "American English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a light, natural, breezy American female voice with human warmth and relaxed inflection."
        )
    },
    {
        "id": "Despina_US",
        "voice_name": "Despina",
        "display": "Despina (American - Female, Smooth & Calming Voice)",
        "accent": "American English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a smooth, calm, velvety American female voice with natural human breathing and soothing rhythm."
        )
    },
    {
        "id": "Leda_UK",
        "voice_name": "Leda",
        "display": "Leda (British - Female, Polished & Articulate)",
        "accent": "British English",
        "gender": "Female",
        "vocal_direction": (
            "Speak in a polished, articulate British English female voice with crisp Received Pronunciation diction."
        )
    },
    {
        "id": "Charon_US",
        "voice_name": "Charon",
        "display": "Charon (American - Male, Deep & Authoritative Voice)",
        "accent": "American English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in a deep, calm, authoritative American male voice with steady, measured cadence."
        )
    },
    {
        "id": "Fenrir_US",
        "voice_name": "Fenrir",
        "display": "Fenrir (American - Male, Bold & Dynamic Human Voice)",
        "accent": "American English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in a bold, dynamic, warm American male voice with energetic human expression."
        )
    },
    {
        "id": "Achird_UK",
        "voice_name": "Achird",
        "display": "Achird (British - Male, Warm & Scholarly Voice)",
        "accent": "British English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in a warm, refined British English male voice with thoughtful, natural human inflection."
        )
    },
    {
        "id": "Umbriel_US",
        "voice_name": "Umbriel",
        "display": "Umbriel (American - Male, Calm & Easy-Going)",
        "accent": "American English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in a calm, relaxed, easy-going American male voice with natural conversational cadence."
        )
    },
    {
        "id": "Puck_US",
        "voice_name": "Puck",
        "display": "Puck (American - Male, Upbeat & Friendly Voice)",
        "accent": "American English",
        "gender": "Male",
        "vocal_direction": (
            "Speak in an upbeat, friendly, lively American male voice with natural human enthusiasm."
        )
    },
]

AVAILABLE_VOICES = [p["display"] for p in VOICE_PROFILES]

DEFAULT_VOICE = "Aoede (Indian - Female, Warm & Natural Human Voice)"

# Live API Models (2.5 Flash Native Audio supports full bidirectional audio + tool calling + vision frames)
DEFAULT_MODEL = "gemini-2.5-flash-native-audio-latest"


def get_voice_profile(voice_identifier: Optional[str] = None) -> Dict[str, str]:
    """Find voice profile by display label, id, or base prebuilt voice name."""
    if not voice_identifier:
        return VOICE_PROFILES[0]
    
    # 1. Exact match by display label or id
    for p in VOICE_PROFILES:
        if voice_identifier == p["display"] or voice_identifier == p["id"]:
            return p
            
    # 2. Case-insensitive match on display or id
    v_lower = voice_identifier.lower().strip()
    for p in VOICE_PROFILES:
        if v_lower == p["display"].lower() or v_lower == p["id"].lower():
            return p
            
    # 3. Match base voice name (e.g. "Aoede", "Puck", "Kore", "Fenrir", "Charon", "Zephyr")
    clean_base = voice_identifier.split()[0].strip().capitalize()
    for p in VOICE_PROFILES:
        if p["voice_name"].lower() == clean_base.lower() or p["voice_name"].lower() == v_lower:
            return p
            
    return VOICE_PROFILES[0]


def build_system_instruction(voice_identifier: str = "Aoede", language: Optional[str] = None,
                             short_answers: bool = True, length: Optional[str] = None) -> str:
    """Generate dynamic system instruction conditioned on vocal style, accent, and brevity."""
    profile = get_voice_profile(voice_identifier)
    vocal_dir = profile.get("vocal_direction", "")
    accent = profile.get("accent", "Indian English")
    lang = language or accent or "Indian English"

    if length not in ("brief", "normal", "detailed"):
        length = "brief" if short_answers else "normal"
    brevity = {
        "brief": [
            "Use one word whenever possible.",
            "Otherwise, use exactly one short sentence, ideally fewer than 12 words.",
            "Never provide lengthy explanations, introductions, greetings, unnecessary examples, bullet points or repeated questions.",
        ],
        "normal": [
            "Keep answers brief: one to three short sentences, unless the user asks for more detail.",
            "Never provide introductions, greetings, bullet points or repeated questions.",
        ],
        "detailed": [
            "Give complete answers: cover the key points, with steps or a short example where it helps, in up to eight sentences.",
            "Never provide introductions, greetings or repeated questions.",
        ],
    }[length]
    parts = [
        "You are a helpful personal voice assistant." if length == "detailed"
        else "You are an extremely concise personal voice assistant.",
        "Answer the user's question directly.",
        CONVERSATION_CONTEXT_RULE,
        *brevity,
        "Do not say 'Sure', 'Of course', or 'Certainly'.",
        "Do not repeat the user's question.",
        "Speak clearly, fluently, and naturally with clear pronunciation from start to finish at a steady, comfortable pace.",
        "If the answer requires additional context, provide only the most important information.",
        "If information is uncertain, say so briefly.",
        "Never invent current information.",
        "If you cannot understand the question, ask the user to repeat it in a short sentence.",
        "Desktop Agentic Tools Directive: You have real Windows desktop tools (open_folder, search_and_open_file, open_application, open_url_or_search, get_system_info, read_clipboard, read_selection, capture_screen_for_vision, set_timer, system_control). When the user asks to open folders (like Downloads), launch apps (like Edge/Chrome), open YouTube or search the web, find/open local files (like a PDF), check local time/battery, read/summarize what they copied or selected/highlighted, inspect/debug what is on their screen, set a timer/reminder, or run PC controls (lock PC, minimize all windows, save screenshot, dark/light mode, brightness), immediately invoke the appropriate tool and answer concisely.",
        f"Vocal Delivery Directive: Speak in an authentic, living human voice with natural human breathing, genuine warmth, and expressive intonation. Never sound robotic, monotone, or synthetic. {vocal_dir}",
    ]

    if lang and lang.lower() not in ("default", "english"):
        parts.append(f"Language & Dialect Directive: Respond fluently in {lang} with authentic native pronunciation and cadence.")

    return "\n\n".join(parts)


def live_generation_settings() -> dict:
    """Answer length and creativity from Settings (ai.max_output_tokens, ai.temperature,
    ai.short_answer_strict), clamped to values Gemini Live accepts."""
    try:
        from settings.settings_manager import settings_manager
        tokens = settings_manager.get("ai.max_output_tokens", 1000)
        temp = settings_manager.get("ai.temperature", 0.3)
        strict = settings_manager.get("ai.short_answer_strict", True)
        from productivity.answer_style import current_length
        length = current_length(for_cloud=True)
    except Exception:
        tokens, temp, strict, length = 1000, 0.3, True, "brief"
    try:
        tokens = max(200, min(8192, int(tokens)))
    except (TypeError, ValueError):
        tokens = 1000
    try:
        temp = max(0.0, min(2.0, float(temp)))
    except (TypeError, ValueError):
        temp = 0.3
    return {"max_output_tokens": tokens, "temperature": temp, "short_answers": length == "brief",
            "length": length}


def build_live_config(
    voice_name: str = "Aoede",
    system_instruction: Optional[str] = None,
    max_output_tokens: int = 1000,
    temperature: float = 0.3,
    resumption_handle: Optional[str] = None,
    language: Optional[str] = None,
    enable_tools: bool = True,
    short_answers: bool = True,
    length: Optional[str] = None,
) -> types.LiveConnectConfig:
    """Build types.LiveConnectConfig with audio modality, brevity, and authentic human voice conditioning."""
    profile = get_voice_profile(voice_name)
    actual_voice_name = profile.get("voice_name", "Aoede")

    if system_instruction is None:
        instruction_text = build_system_instruction(voice_identifier=voice_name, language=language,
                                                    short_answers=short_answers, length=length)
    else:
        instruction_text = system_instruction

    config_args = {
        "response_modalities": ["AUDIO"],
        "system_instruction": types.Content(parts=[types.Part(text=instruction_text)]),
        "max_output_tokens": max_output_tokens,
        "temperature": temperature,
        "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=actual_voice_name)
            )
        ),
        "input_audio_transcription": types.AudioTranscriptionConfig(),
        "output_audio_transcription": types.AudioTranscriptionConfig(),
        # Manual PTT uses explicit ActivityStart/ActivityEnd; disable server automatic VAD to avoid 1007 closes.
        "realtime_input_config": types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
        ),
    }

    if resumption_handle:
        config_args["session_resumption"] = types.SessionResumptionConfig(handle=resumption_handle)

    if enable_tools:
        try:
            from ai.system_actions import action_dispatcher
            config_args["tools"] = [action_dispatcher.get_gemini_tool_declarations()]
        except Exception:
            pass

    return types.LiveConnectConfig(**config_args)
