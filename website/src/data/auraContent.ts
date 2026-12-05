export interface ProductScreen {
  id: string;
  index: string;
  shortLabel: string;
  tag: string;
  title: string;
  subtitle: string;
  description: string;
  environment: 'Windows Desktop App (PySide6 + Win32)';
  image: string;
  aspect: string;
  highlights: string[];
}

export interface WorkflowStage {
  step: string;
  title: string;
  eyebrow: string;
  summary: string;
  runtimeLabel: string;
  modules: string[];
  accentNote: string;
}

export interface CapabilityRow {
  id: string;
  title: string;
  meta: string;
  scope: 'Windows Desktop' | 'Hybrid Cloud + Local';
  summary: string;
  details: string[];
  previewImage: string;
  previewCaption: string;
}

export interface OfflineTier {
  id: string;
  profile: string;
  model: string;
  vram: string;
  bestFor: string;
  contextNote: string;
}

export interface CommandEntry {
  trigger: string;
  kind: 'Prefix' | 'Shortcut' | 'Tool';
  environment: string;
  description: string;
  targetSection: string;
}

export type FeatureCategoryId =
  | 'engines'
  | 'actions'
  | 'voice'
  | 'hotkeys'
  | 'desktop'
  | 'cloudrun';

export type FeatureScope =
  | 'Cloud'
  | 'Offline'
  | 'Hybrid'
  | 'Desktop'
  | 'Web Companion';

export interface FeatureItem {
  id: string;
  title: string;
  badge: string;
  description: string;
  scope: FeatureScope;
  highlight?: boolean;
}

export interface FeatureCategory {
  id: FeatureCategoryId;
  index: string;
  label: string;
  shortLabel: string;
  eyebrow: string;
  headline: string;
  countLabel: string;
  items: FeatureItem[];
}

export interface VoiceRoster {
  gemini: {
    countLabel: string;
    detail: string;
    voices: string[];
  };
  piper: {
    countLabel: string;
    detail: string;
    voices: Array<{ name: string; style: string }>;
  };
  whisper: {
    countLabel: string;
    detail: string;
    tiers: string[];
  };
  earcons: {
    countLabel: string;
    detail: string;
    chimes: string[];
  };
}

export interface SecurityBadge {
  id: string;
  title: string;
  mechanism: string;
  summary: string;
}

export interface DemoScenario {
  id: string;
  trigger: string;
  kind: 'Prefix' | 'Hotkey' | 'OS Tool';
  engine: string;
  prompt: string;
  actionSummary: string;
  outputPreview: string;
}

export const GITHUB_REPO_URL = 'https://github.com/yashbhosale2403/aura-desktop-ai-agent-';
export const GITHUB_RELEASES_URL = 'https://github.com/yashbhosale2403/aura-desktop-ai-agent-/releases';

export const SHOWCASE_METRICS = [
  { value: '16', label: 'Native OS Tools' },
  { value: '18', label: 'System Controls' },
  { value: '15', label: 'Cloud & Neural Voices' },
  { value: '6', label: 'Qwen Vulkan Tiers' },
  { value: '0 ms', label: 'Idle Mic Capture' },
];

export const MENU_SECTIONS = [
  { id: 'hero', label: 'Introduction', count: '01' },
  { id: 'experience', label: 'Desktop Screens', count: '06' },
  { id: 'features', label: 'Feature Catalog', count: '67' },
  { id: 'how-it-works', label: 'Voice Pipeline', count: '04' },
  { id: 'technology', label: 'Dual-Engine & Cloud Run', count: '06' },
  { id: 'vision', label: 'Get AURA', count: '02' },
];

export const MENU_PREVIEWS = [
  {
    id: 'experience',
    eyebrow: 'STUDIO COCKPIT',
    title: '3-Column Dashboard',
    count: '01',
    image: './assets/aura-dashboard-overview.webp',
    caption: 'Waveform orb, 5 pages, telemetry sparklines, and Zen mode.',
  },
  {
    id: 'experience',
    eyebrow: 'CTRL + SHIFT + SPACE',
    title: 'Spotlight Bar',
    count: '02',
    image: './assets/aura-spotlight.webp',
    caption: 'Translucent global overlay for @screen, @note, @macro, and @doc.',
  },
  {
    id: 'features',
    eyebrow: 'SYSTEM CONTROL',
    title: '16 OS Tools & Macros',
    count: '16',
    image: './assets/aura-dashboard-tools.webp',
    caption: 'Direct app launches, selection rewrites, and multi-step routines.',
  },
];

export const PRODUCT_SCREENS: ProductScreen[] = [
  {
    id: 'dashboard',
    index: '01',
    shortLabel: 'Dashboard',
    tag: 'STUDIO COCKPIT',
    title: 'Widescreen Voice & Context Dashboard',
    subtitle: 'Interactive waveform orb, 5 navigation pages, and live telemetry',
    description:
      'Three-column PySide6 workspace with 1-click engine switching, telemetry sparklines, and compact Zen mode.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-dashboard-overview.webp',
    aspect: '1475 / 905',
    highlights: ['Push-to-Talk & Tap to Speak', '1-Click Cloud / Offline Switch', 'CPU, RAM & Latency Sparklines'],
  },
  {
    id: 'spotlight',
    index: '02',
    shortLabel: 'Spotlight',
    tag: 'CTRL + SHIFT + SPACE',
    title: 'Translucent Global Spotlight Bar',
    subtitle: 'Floating command overlay summoned cleanly over any active window',
    description:
      'Run @screen, @note, @macro, or @doc with syntax-highlighted Markdown and instant speak-aloud.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-spotlight.webp',
    aspect: '800 / 451',
    highlights: ['@screen · @note · @macro · @doc', 'Formatted Code Blocks & Copy', 'Expand to Full Dashboard'],
  },
  {
    id: 'tools',
    index: '03',
    shortLabel: 'Tools & Macros',
    tag: '16 OS TOOLS & 18 CONTROLS',
    title: 'All AURA Tools & Instant Macros',
    subtitle: 'Screen vision, document extraction, system controls, and custom routines',
    description:
      'Launch apps, rewrite highlighted text in place, control media/brightness, or run JSON voice macros.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-dashboard-tools.webp',
    aspect: '1475 / 905',
    highlights: ['16 Native OS Actions', '18 Audio, Display & Window Controls', 'Editable Multi-Step Voice Macros'],
  },
  {
    id: 'history',
    index: '04',
    shortLabel: 'History',
    tag: 'SQLITE FTS5 MEMORY',
    title: 'Searchable Topic History & Export',
    subtitle: 'Full-text recall grouped cleanly by topic and date window',
    description:
      'Search turns and @note entries locally with date filters and MD, JSON, or TXT export.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-history.webp',
    aspect: '1075 / 875',
    highlights: ['FTS5 Instant Keyword Search', 'Today / Yesterday / Week Filters', 'MD, JSON & TXT Export'],
  },
  {
    id: 'settings',
    index: '05',
    shortLabel: 'Settings',
    tag: 'DPAPI & ZERO-LISTEN',
    title: 'Hardware Audio, Voices & DPAPI Security',
    subtitle: 'Encrypted API vault, 2-second voice previews, and VU mic calibration',
    description:
      'Preview 15 cloud and offline voices, calibrate mic gain, and lock secrets in Windows DPAPI.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-settings.webp',
    aspect: '1050 / 775',
    highlights: ['Windows DPAPI Secret Vault', '20-Segment LED Mic Calibration', 'Dynamic Island Status Pill'],
  },
  {
    id: 'splash',
    index: '06',
    shortLabel: 'Splash',
    tag: '<50MS STAGED STARTUP',
    title: 'Instant Obsidian Launch Splash',
    subtitle: 'Immediate Win32 GDI feedback while local and audio subsystems warm',
    description:
      'Sub-50ms Win32 pre-splash hands off to Qt milestone loading before revealing Dashboard or Tray.',
    environment: 'Windows Desktop App (PySide6 + Win32)',
    image: './assets/aura-splash.webp',
    aspect: '515 / 280',
    highlights: ['Sub-50ms Win32 Pre-Splash', 'Live Subsystem Milestones', 'Single-Instance Tray Handoff'],
  },
];

export const FEATURE_CATEGORIES: FeatureCategory[] = [
  {
    id: 'engines',
    index: '01',
    label: 'Dual-Engine AI & Qwen Tiers',
    shortLabel: 'AI Engines',
    eyebrow: 'CLOUD GEMINI LIVE + OFFLINE VULKAN QWEN',
    headline: 'Switch between zero-VRAM cloud streaming and private Vulkan GPU models.',
    countLabel: '13 Engine Capabilities',
    items: [
      {
        id: 'gemini-live-duplex',
        title: 'Cloud Gemini Live Duplex',
        badge: 'API Key · WebSocket',
        description: 'Real-time duplex audio, vision, and tool calls via gemini-2.5-flash-native-audio-latest.',
        scope: 'Cloud',
        highlight: true,
      },
      {
        id: 'gemini-rest-fallback',
        title: 'Cloud REST Tool Fallback',
        badge: 'gemini-3.5-flash-lite',
        description: 'Automatic multimodal REST fallback when the Live WebSocket is unavailable.',
        scope: 'Cloud',
      },
      {
        id: 'zero-vram-eviction',
        title: 'Zero-VRAM Cloud Eviction',
        badge: '0 MB Local RAM',
        description: 'Completely unloads Whisper, Qwen, and Piper weights when switching to Cloud.',
        scope: 'Cloud',
        highlight: true,
      },
      {
        id: 'offline-gpu-pipeline',
        title: '100% Offline GPU Pipeline',
        badge: 'Vulkan · CUDA',
        description: 'Private local inference via llama-cpp-python with Flash Attention and Q8 KV cache.',
        scope: 'Offline',
        highlight: true,
      },
      {
        id: 'auto-smart-router',
        title: 'Auto Smart Router',
        badge: 'Qwen2.5-1.5B + VL-3B',
        description: 'Routes text, tools, and screen queries automatically with low-RAM 0.5B fallback.',
        scope: 'Offline',
      },
      {
        id: 'hybrid-router',
        title: 'Hybrid Per-Question Routing',
        badge: '@cloud · @offline',
        description: 'PC-bound work stays local; fresh facts and big questions go to Gemini, with a 6s fallback to your PC.',
        scope: 'Hybrid',
        highlight: true,
      },
      {
        id: 'lite-tier',
        title: 'Lite Low-RAM Tier',
        badge: 'Qwen2.5-0.5B · <1 GB',
        description: 'Ultra-fast 470 MB quantized model tuned for low-memory Windows laptops.',
        scope: 'Offline',
      },
      {
        id: 'standard-tier',
        title: 'Standard Fast Tools Tier',
        badge: 'Qwen2.5-1.5B · ~1.5 GB',
        description: 'Everyday offline assistant balancing speed with intent-gated desktop tool calling.',
        scope: 'Offline',
      },
      {
        id: 'balanced-tier',
        title: 'Balanced Smart GPU Tier',
        badge: 'Qwen3-4B · ~3.2 GB',
        description: 'Stronger local reasoning and multi-step tool accuracy on mid-range GPUs.',
        scope: 'Offline',
      },
      {
        id: 'pro-tier',
        title: 'Pro Max Brain Tier',
        badge: 'Qwen2.5-7B · ~5.2 GB',
        description: 'Deep offline coding and summaries paired with 0.5B speculative draft decoding.',
        scope: 'Offline',
      },
      {
        id: 'vision-tiers',
        title: 'Vision Pixel Tiers',
        badge: 'Qwen2.5-VL 3B / 7B',
        description: 'Multimodal screenshot inspection with adaptive 560px or 896px pixel detail.',
        scope: 'Offline',
      },
      {
        id: 'ollama-fallback',
        title: 'Local Ollama Fallback',
        badge: 'localhost:11434',
        description: 'Optional local Ollama server fallback when GGUF weights are unavailable.',
        scope: 'Offline',
      },
      {
        id: 'model-manager',
        title: 'Offline Model Manager',
        badge: 'HuggingFace Cache',
        description: 'One-click download and disk cleanup for all Qwen and Whisper tiers.',
        scope: 'Offline',
      },
    ],
  },
  {
    id: 'actions',
    index: '02',
    label: '16 Desktop OS Tools & Math',
    shortLabel: '16 OS Tools',
    eyebrow: 'NATIVE WINDOWS AUTOMATION & IN-PLACE EDITING',
    headline: 'Every desktop action executes natively on Windows without browser sandboxes.',
    countLabel: '16 Tools + Built-In Math',
    items: [
      {
        id: 'tool-open-folder',
        title: 'Open System Folders',
        badge: 'open_folder',
        description: 'Opens Downloads, Documents, Desktop, Pictures, Music, and Videos with fuzzy STT matching.',
        scope: 'Desktop',
      },
      {
        id: 'tool-search-open-file',
        title: 'Fuzzy File Launcher',
        badge: 'search_and_open_file',
        description: 'Searches Downloads, Documents, and Desktop by keyword or extension to launch files.',
        scope: 'Desktop',
      },
      {
        id: 'tool-open-app',
        title: 'Desktop App Launcher',
        badge: 'open_application',
        description: 'Launches Edge, Chrome, VS Code, Spotify, Discord, Notepad, Calculator, Terminal, Settings.',
        scope: 'Desktop',
      },
      {
        id: 'tool-open-url',
        title: 'Browser & Media Search',
        badge: 'open_url_or_search',
        description: 'Opens websites or runs targeted YouTube and Google searches in your browser.',
        scope: 'Desktop',
      },
      {
        id: 'tool-system-info',
        title: 'Live PC Telemetry',
        badge: 'get_system_info',
        description: 'Reports current clock time, date, battery percentage, and CPU or RAM usage.',
        scope: 'Desktop',
      },
      {
        id: 'tool-read-clipboard',
        title: 'Clipboard Reader',
        badge: 'read_clipboard',
        description: 'Reads Windows clipboard text to summarize, translate, or debug copied snippets.',
        scope: 'Desktop',
      },
      {
        id: 'tool-copy-clipboard',
        title: 'Clipboard Writer',
        badge: 'copy_to_clipboard',
        description: 'Copies summaries, rewritten text, or extracted values directly to your clipboard.',
        scope: 'Desktop',
      },
      {
        id: 'tool-read-selection',
        title: 'Active Selection Capture',
        badge: 'read_selection',
        description: 'Grabs highlighted text from the active application via Win32 Ctrl+C.',
        scope: 'Desktop',
      },
      {
        id: 'tool-replace-selection',
        title: 'In-Place Text Rewrite',
        badge: 'replace_selection',
        description: 'Rewrites and pastes improved text directly over highlighted selection via Ctrl+V.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'tool-screen-vision',
        title: 'Active Screen Vision',
        badge: 'capture_screen_for_vision',
        description: 'Captures active window behind AURA via PrintWindow plus Windows WinRT OCR.',
        scope: 'Hybrid',
        highlight: true,
      },
      {
        id: 'tool-read-document',
        title: 'Local Document Reader',
        badge: 'read_document',
        description: 'Extracts text from PDF, DOCX, TXT, MD, CSV, JSON, and LOG files.',
        scope: 'Hybrid',
      },
      {
        id: 'tool-set-timer',
        title: 'Voice Countdown Timers',
        badge: 'set_timer',
        description: 'Schedules desktop reminders with answer chime, tray alert, and live capsule badge.',
        scope: 'Desktop',
      },
      {
        id: 'tool-system-control',
        title: '18 System Controls',
        badge: 'system_control',
        description: 'Controls lock, minimize all, PNG screenshots, dark/light theme, brightness, volume, windows.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'tool-save-note',
        title: 'Quick Markdown Notes',
        badge: 'save_note',
        description: 'Saves timestamped Markdown notes cleanly inside Documents\\AURA_Notes.',
        scope: 'Desktop',
      },
      {
        id: 'tool-run-macro',
        title: 'Multi-Step Voice Macros',
        badge: 'run_macro',
        description: 'Runs editable JSON routines including work mode, focus mode, and end work.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'tool-web-search',
        title: 'Opt-In Offline Web Search',
        badge: 'web_search',
        description: 'Optional DuckDuckGo Instant API and HTML snippet lookup in offline mode.',
        scope: 'Offline',
      },
      {
        id: 'tool-ast-math',
        title: 'Deterministic AST Math',
        badge: 'Built-In Solver',
        description: 'Instant exact evaluation for arithmetic, percentages, and square roots offline.',
        scope: 'Offline',
      },
    ],
  },
  {
    id: 'voice',
    index: '03',
    label: 'Voice, Audio & Speech Pipeline',
    shortLabel: 'Voice & Audio',
    eyebrow: 'WASAPI COM + SILERO VAD + 15 NEURAL & CLOUD VOICES',
    headline: 'Zero-listen privacy at rest paired with broadcast-grade audio engineering.',
    countLabel: '13 Audio Capabilities',
    items: [
      {
        id: 'voice-gemini-11',
        title: '11 Gemini Prebuilt Voices',
        badge: '14 Accent Profiles',
        description: 'Aoede, Kore, Erinome, Puck, Fenrir, Zephyr, Despina, Leda, Charon, Achird, Umbriel.',
        scope: 'Cloud',
        highlight: true,
      },
      {
        id: 'voice-piper-4',
        title: '4 Piper Neural Voices',
        badge: 'ONNX · 24 kHz',
        description: 'Offline Amy, Lessac, Ryan, and Alan neural voices with SAPI5 fallback.',
        scope: 'Offline',
        highlight: true,
      },
      {
        id: 'voice-preview-clips',
        title: '2-Second Persona Previews',
        badge: 'Settings Preview',
        description: 'Play instant sample clips before choosing any cloud voice persona.',
        scope: 'Cloud',
      },
      {
        id: 'voice-whisper-stt',
        title: '4 Offline Whisper STT Tiers',
        badge: 'base · small · distil',
        description: 'Local faster-whisper transcription primed with active window titles and commands.',
        scope: 'Offline',
      },
      {
        id: 'voice-silero-vad',
        title: 'Silero VAD Filtering',
        badge: 'Auto Silence Trim',
        description: 'Strips non-speech gaps before local Whisper transcription for cleaner accuracy.',
        scope: 'Offline',
      },
      {
        id: 'voice-wasapi-ducking',
        title: 'WASAPI 80% Audio Ducking',
        badge: 'Core Audio COM',
        description: 'Lowers background media by 80% during speech, then restores on release.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'voice-wasapi-keepalive',
        title: 'WASAPI Playback & Keep-Alive',
        badge: '48 kHz · -90 dBFS',
        description: 'Upsamples audio for DACs and emits sub-audible dither preventing Bluetooth sleep.',
        scope: 'Desktop',
      },
      {
        id: 'voice-sola-speed',
        title: 'SOLA Speed Control',
        badge: '0.8x – 1.5x',
        description: 'Pitch-preserving playback speed pills without chipmunk distortion.',
        scope: 'Desktop',
      },
      {
        id: 'voice-earcons',
        title: '5 Acoustic Earcon Chimes',
        badge: 'Subtle · Pulse · Bell',
        description: 'Zero-latency synthesized activation chimes, startup triad, and answer-ready bell.',
        scope: 'Desktop',
      },
      {
        id: 'voice-agc-noise',
        title: 'Noise Suppression & AGC',
        badge: '-15 dBFS Target',
        description: '85Hz Butterworth high-pass filter, hysteresis noise gate, and soft-knee limiter.',
        scope: 'Desktop',
      },
      {
        id: 'voice-vu-calibration',
        title: '20-Segment LED Calibration',
        badge: '3s Audio Test',
        description: 'Live VU meter targeting -16 to -14 dBFS with 3-second playback check.',
        scope: 'Desktop',
      },
      {
        id: 'voice-zero-listen',
        title: 'Zero-Listen Idle & Pre-Roll',
        badge: '180 ms RAM Buffer',
        description: 'Mic stays silent at rest; volatile pre-roll prevents clipped first syllables.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'voice-wake-word',
        title: 'Opt-In Hey AURA Wake Word',
        badge: 'Off by Default',
        description: 'Optional local energy-gated wake detection preserving zero-listen privacy by default.',
        scope: 'Offline',
      },
    ],
  },
  {
    id: 'hotkeys',
    index: '04',
    label: 'Hotkeys, Hooks & Prefixes',
    shortLabel: 'Hotkeys & Prefixes',
    eyebrow: 'WIN32 LOW-LEVEL HOOKS + SPOTLIGHT PREFIXES',
    headline: 'Hardware-level responsiveness over fullscreen apps, terminals, and IDEs.',
    countLabel: '12 Instant Triggers',
    items: [
      {
        id: 'hk-win32-hook',
        title: 'Dual-Layer Win32 Key Hook',
        badge: 'WH_KEYBOARD_LL + 12ms',
        description: 'Combines low-level hook, GetAsyncKeyState polling, 45ms debounce, and stuck-key watchdog.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'hk-ptt',
        title: 'Push or Toggle-to-Talk',
        badge: 'F8 · Copilot F23 · Num /',
        description: 'Supports F8, Copilot Key F23, Num /, Right Ctrl, Right Alt, or custom combos.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'hk-spotlight',
        title: 'Global Spotlight Bar',
        badge: 'Ctrl+Shift+Space',
        description: 'Summons translucent top-center overlay anywhere with Markdown code blocks and copy.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'prefix-screen',
        title: 'Screen Vision Prefix',
        badge: '@screen',
        description: 'Analyzes active window or full monitor via WinRT OCR and vision.',
        scope: 'Hybrid',
      },
      {
        id: 'prefix-note',
        title: 'Quick Note Prefix',
        badge: '@note',
        description: 'Saves persistent Markdown note and indexes it into long-term memory.',
        scope: 'Desktop',
      },
      {
        id: 'prefix-macro',
        title: 'Macro Trigger Prefix',
        badge: '@macro',
        description: 'Runs saved multi-step desktop automation routines from Spotlight or chat.',
        scope: 'Desktop',
      },
      {
        id: 'prefix-doc',
        title: 'Document Search Prefix',
        badge: '@doc',
        description: 'Searches local folders and extracts text from PDF, DOCX, TXT, or MD.',
        scope: 'Hybrid',
      },
      {
        id: 'hk-new-topic',
        title: 'New Topic Flush',
        badge: 'F9 · Ctrl+N',
        description: 'Clears Gemini Live and local conversation history for a fresh topic.',
        scope: 'Hybrid',
      },
      {
        id: 'hk-silent-input',
        title: 'Focus Silent Input',
        badge: 'Ctrl+T',
        description: 'Jumps cursor to silent text bar with Up/Down prompt history recall.',
        scope: 'Desktop',
      },
      {
        id: 'hk-history',
        title: 'Conversation History',
        badge: 'Ctrl+H',
        description: 'Opens topic-grouped searchable history with date filters and MD/JSON/TXT export.',
        scope: 'Desktop',
      },
      {
        id: 'hk-replay-selection',
        title: 'Replay & Selection Hotkeys',
        badge: 'Ctrl+R · Ctrl+Shift+S',
        description: 'Replays last spoken answer or explains currently highlighted text instantly.',
        scope: 'Desktop',
      },
      {
        id: 'hk-settings-esc',
        title: 'Settings & Emergency Stop',
        badge: 'Ctrl+, · Esc',
        description: 'Opens two-pane settings or immediately halts recording, generation, and audio.',
        scope: 'Desktop',
      },
    ],
  },
  {
    id: 'desktop',
    index: '05',
    label: 'Desktop UX, Memory & Security',
    shortLabel: 'UX & Security',
    eyebrow: 'PYSIDE6 COCKPIT + FTS5 + WINDOWS DPAPI',
    headline: 'Sub-50ms startup, unobtrusive tray presence, and hardware-encrypted secrets.',
    countLabel: '9 Core Foundations',
    items: [
      {
        id: 'ux-staged-startup',
        title: 'Staged Instant Startup',
        badge: '<50ms Win32 Splash',
        description: 'Instant GDI pre-splash hands off seamlessly to Qt milestone splash window.',
        scope: 'Desktop',
      },
      {
        id: 'ux-studio-dashboard',
        title: '3-Column Studio Dashboard',
        badge: 'PySide6 · Zen Mode',
        description: 'Interactive waveform orb, 5 navigation pages, telemetry sparklines, and compact Zen mode.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'ux-dynamic-island',
        title: 'Dynamic Island Status Pill',
        badge: 'WS_EX_NOACTIVATE',
        description: 'Draggable floating capsule displaying live state, timer, and mic VU without focus loss.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'ux-tray-daemon',
        title: 'Tray Daemon & Power Recovery',
        badge: 'Single-Instance IPC',
        description: 'Minimizes to color-coded waveform tray icon with sleep/wake hook and audio recovery.',
        scope: 'Desktop',
      },
      {
        id: 'ux-welcome',
        title: 'First-Run Welcome & Mic Check',
        badge: 'Offline or Gemini',
        description: 'Pick offline (no key) or paste a Gemini key, then a live mic check confirms AURA can hear you.',
        scope: 'Desktop',
      },
      {
        id: 'ux-a11y',
        title: 'Narrator, Focus & Text Size',
        badge: 'Accessibility',
        description: 'Screen-reader names, visible keyboard focus, and Windows "Make text bigger" up to 225%.',
        scope: 'Desktop',
      },
      {
        id: 'mem-sqlite-fts5',
        title: 'SQLite FTS5 Long-Term Memory',
        badge: 'aura_memory.db',
        description: 'Indexes past turns and remembered facts locally for offline or hybrid recall.',
        scope: 'Desktop',
      },
      {
        id: 'sec-dpapi-vault',
        title: 'Windows DPAPI Secret Vault',
        badge: 'WinVaultKeyring',
        description: 'Encrypts Gemini API keys per Windows user; never stored in plaintext config.',
        scope: 'Desktop',
        highlight: true,
      },
      {
        id: 'sec-log-redaction',
        title: 'Automatic Log Redaction',
        badge: 'SensitiveDataFilter',
        description: 'Scrubs API keys, secrets, and passwords from rotating %LOCALAPPDATA% logs.',
        scope: 'Desktop',
      },
    ],
  },
  {
    id: 'cloudrun',
    index: '06',
    label: 'Cloud Run Web Companion',
    shortLabel: 'Cloud Run Web',
    eyebrow: 'STATELESS FASTAPI COMPANION IN CLOUDRUN/',
    headline: 'Portable Gemini workspace included in the repo with honest sandbox boundaries.',
    countLabel: '6 Web Companion Features',
    items: [
      {
        id: 'cr-fastapi-container',
        title: 'Stateless FastAPI Container',
        badge: 'Python 3.12 · Non-Root',
        description: 'Runs on port 8080 with /healthz, /api/chat, /api/screenshot, /api/document, /api/workflow.',
        scope: 'Web Companion',
        highlight: true,
      },
      {
        id: 'cr-browser-ux',
        title: 'Browser Command UX',
        badge: 'Ctrl+K · Ctrl+V',
        description: 'Obsidian workspace with Command Palette, clipboard screenshot paste, and .md export.',
        scope: 'Web Companion',
      },
      {
        id: 'cr-quick-commands',
        title: '7 Web Quick Commands',
        badge: '@debug · @code · @docs',
        description: 'Instant @debug, @code, @docs, @plan, @note, @screen, and @doc modes.',
        scope: 'Web Companion',
      },
      {
        id: 'cr-workflows',
        title: '5 Reusable Web Workflows',
        badge: 'SafeWebToolDispatcher',
        description: 'One-click Error Triage, Task Breakdown, Doc Brief, Tech Docs, and Focus Sprint.',
        scope: 'Web Companion',
      },
      {
        id: 'cr-security',
        title: 'Cloud Security Hardening',
        badge: 'Secret Manager · Limits',
        description: 'Optional AURA_ACCESS_TOKEN gate, per-IP rate limits, magic-byte checks, log redaction.',
        scope: 'Web Companion',
      },
      {
        id: 'cr-boundary',
        title: 'Honest Sandbox Boundary',
        badge: 'Browser-Safe Only',
        description: 'No Windows OS hooks, mic drivers, or local Vulkan weights inside the browser.',
        scope: 'Web Companion',
      },
    ],
  },
];

export const VOICE_ROSTER: VoiceRoster = {
  gemini: {
    countLabel: '11 Gemini Prebuilt Voices · 14 Accent Profiles',
    detail: 'With 2-second instant preview clips inside Settings.',
    voices: [
      'Aoede',
      'Kore',
      'Erinome',
      'Puck',
      'Fenrir',
      'Zephyr',
      'Despina',
      'Leda',
      'Charon',
      'Achird',
      'Umbriel',
    ],
  },
  piper: {
    countLabel: '4 Offline Piper Neural Voices · 24 kHz ONNX',
    detail: 'Local clause-streamed synthesis with SAPI5 fallback.',
    voices: [
      { name: 'Amy', style: 'Crisp US Neutral' },
      { name: 'Lessac', style: 'Studio Expressive' },
      { name: 'Ryan', style: 'Warm Male Baritone' },
      { name: 'Alan', style: 'Articulate UK' },
    ],
  },
  whisper: {
    countLabel: '4 Offline Whisper STT Tiers',
    detail: 'Silero VAD trimmed & window-title primed.',
    tiers: ['base', 'small', 'distil-small', 'distil-medium'],
  },
  earcons: {
    countLabel: '5 Synthesized Earcon Chimes',
    detail: 'Zero-latency audio cues for listen, wake, and completion.',
    chimes: ['Subtle', 'Pulse', 'Bell', 'Startup Triad', 'Answer Ready'],
  },
};

export const SECURITY_BADGES: SecurityBadge[] = [
  {
    id: 'dpapi',
    title: 'Windows DPAPI Secret Vault',
    mechanism: 'WinVaultKeyring',
    summary: 'Gemini API keys encrypted per Windows user; zero plaintext storage.',
  },
  {
    id: 'zero-listen',
    title: 'Strict Zero-Listen Idle',
    mechanism: '180 ms RAM Pre-Roll',
    summary: 'Microphone closed at rest until hardware hotkey triggers capture.',
  },
  {
    id: 'log-redaction',
    title: 'Automatic Log Redaction',
    mechanism: 'SensitiveDataFilter',
    summary: 'Strips API keys and tokens from rotating %LOCALAPPDATA% logs.',
  },
  {
    id: 'local-fts5',
    title: 'Local SQLite FTS5 Memory',
    mechanism: 'aura_memory.db',
    summary: 'Searchable topic recall and notes stored strictly under %APPDATA%.',
  },
  {
    id: 'cloudrun-hardening',
    title: 'Cloud Run Companion Guard',
    mechanism: 'Magic-Byte + Rate Limits',
    summary: 'Optional access token gate, per-IP throttling, and non-root container.',
  },
];

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: 'screen',
    trigger: '@screen',
    kind: 'Prefix',
    engine: 'WinRT OCR + Qwen2.5-VL / Gemini Live',
    prompt: '@screen explain why this PowerShell build failed',
    actionSummary: 'PrintWindow capture + Windows.Media.Ocr text extraction',
    outputPreview: 'Detected missing module path in line 14; copy fixed command or apply directly.',
  },
  {
    id: 'replace',
    trigger: 'replace_selection',
    kind: 'OS Tool',
    engine: 'Win32 Ctrl+C / Ctrl+V',
    prompt: 'Make the highlighted email concise and executive',
    actionSummary: 'Reads selection in active editor and pastes rewrite in place',
    outputPreview: 'Highlighted draft replaced cleanly in place without switching windows.',
  },
  {
    id: 'macro',
    trigger: '@macro',
    kind: 'Prefix',
    engine: 'system_actions.py + macros.py',
    prompt: '@macro focus mode',
    actionSummary: 'Opens VS Code, sets 25m timer, lowers brightness, mutes distractions',
    outputPreview: 'Focus Mode active: 25:00 timer running on Dynamic Island capsule.',
  },
  {
    id: 'doc',
    trigger: '@doc',
    kind: 'Prefix',
    engine: 'pypdf + DOCX XML Parser',
    prompt: '@doc Q3_architecture_review.pdf summarize risks',
    actionSummary: 'Extracts local PDF sections without external binaries',
    outputPreview: '3 key risks extracted into bullet points; ready to save via @note.',
  },
  {
    id: 'ptt',
    trigger: 'F8 / Copilot F23',
    kind: 'Hotkey',
    engine: 'WH_KEYBOARD_LL + WASAPI 80% Ducking',
    prompt: 'Hold F8: "Set volume to 35 and open Terminal"',
    actionSummary: 'Ducks Spotify by 80%, executes system_control + open_application, restores audio',
    outputPreview: 'Volume set to 35% and Windows Terminal launched.',
  },
];

export const WORKFLOW_STAGES: WorkflowStage[] = [
  {
    step: '01',
    title: 'Listen',
    eyebrow: 'ZERO-LISTEN IDLE CAPTURE',
    summary:
      'Mic stays closed until F8, Copilot F23, Num /, or Ctrl+Shift+Space opens 180 ms pre-roll.',
    runtimeLabel: 'WH_KEYBOARD_LL · Faster-Whisper · Silero VAD',
    modules: ['12ms Dual-Layer Hook + Polling', 'WASAPI 80% Media Ducking', 'Optional Opt-In Hey AURA'],
    accentNote: 'Zero background capture unless triggered',
  },
  {
    step: '02',
    title: 'See',
    eyebrow: 'SCREEN VISION + WINRT OCR',
    summary:
      'Captures the active window via PrintWindow and extracts crisp code through Windows WinRT OCR.',
    runtimeLabel: 'Windows.Media.Ocr · PrintWindow · Qwen2.5-VL',
    modules: ['OCR-First Text & Code Routing', 'Adaptive 560px–896px VL Detail', '45-Second Follow-Up Cache'],
    accentNote: 'Instant screen context without manual screenshots',
  },
  {
    step: '03',
    title: 'Think',
    eyebrow: 'DUAL-ENGINE REASONING',
    summary:
      'Streams over Gemini Live WebSocket or routes offline to Vulkan Qwen 0.5B–7B models.',
    runtimeLabel: 'gemini_live.py · local_engine.py · FTS5 Memory',
    modules: ['Zero-VRAM Cloud Weight Eviction', 'Vulkan Flash Attention + Q8 KV', 'Local Ollama Fallback'],
    accentNote: '1-click switch between Cloud and 100% Offline',
  },
  {
    step: '04',
    title: 'Act',
    eyebrow: '16 OS TOOLS, MACROS & VOICE',
    summary:
      'Runs 16 OS tools, 18 system controls, or multi-step macros and speaks via Piper or Gemini.',
    runtimeLabel: 'system_actions.py · macros.py · Piper ONNX',
    modules: ['In-Place Selection Rewrite', '11 Gemini + 4 Piper Voices', 'SOLA 0.8x–1.5x Speed Control'],
    accentNote: 'Results delivered by voice, Spotlight, or active cursor',
  },
];

export const CAPABILITY_ROWS: CapabilityRow[] = [
  {
    id: 'voice',
    title: 'Duplex Voice & WASAPI Audio',
    meta: 'F8 · Copilot F23 · 11 Gemini + 4 Piper',
    scope: 'Windows Desktop',
    summary:
      'Zero-listen push-to-talk with 80% WASAPI ducking, Silero VAD, SOLA speed, and 5 earcon chimes.',
    details: ['180 ms RAM pre-roll buffer', '20-segment LED mic calibration', '48 kHz Bluetooth keep-alive dither'],
    previewImage: './assets/aura-dashboard-overview.webp',
    previewCaption: 'Studio Dashboard — Live Waveform Orb & Engine Switch',
  },
  {
    id: 'vision',
    title: 'Active Screen Vision & WinRT OCR',
    meta: 'PrintWindow · WinRT OCR · Qwen2.5-VL',
    scope: 'Hybrid Cloud + Local',
    summary:
      'Reads active terminals, IDEs, and UIs using Windows WinRT OCR and adaptive VL vision.',
    details: ['OCR-first routing for code & logs', '560px / 896px adaptive VL detail', '45-second follow-up window cache'],
    previewImage: './assets/aura-spotlight.webp',
    previewCaption: '@screen Spotlight inspecting live terminal output',
  },
  {
    id: 'spotlight',
    title: 'Translucent Spotlight Command Bar',
    meta: 'Ctrl+Shift+Space · @screen · @note · @doc',
    scope: 'Windows Desktop',
    summary:
      'Floating global overlay with prefix commands, Markdown code blocks, audio playback, and instant copy.',
    details: ['Summoned over any fullscreen app', 'One-click Copy & Full View expand', 'Up/Down prompt history recall'],
    previewImage: './assets/aura-spotlight.webp',
    previewCaption: 'Floating Spotlight Command Overlay',
  },
  {
    id: 'tools-macros',
    title: '16 OS Actions & 18 System Controls',
    meta: 'App Launch · In-Place Rewrite · Macros',
    scope: 'Windows Desktop',
    summary:
      'Launch apps, rewrite selections in place, control brightness/volume/windows, and run JSON macros.',
    details: ['replace_selection via Win32 Ctrl+V', 'Work, Focus & End Work routines', 'Deterministic offline AST math'],
    previewImage: './assets/aura-dashboard-tools.webp',
    previewCaption: 'All 16 Desktop Actions & Custom Voice Macros',
  },
  {
    id: 'docs',
    title: 'Documents & SQLite FTS5 Memory',
    meta: '.pdf · .docx · .md · .csv · aura_memory.db',
    scope: 'Hybrid Cloud + Local',
    summary:
      'Extracts PDF, DOCX, CSV, and JSON files locally while indexing notes in SQLite FTS5.',
    details: ['Native pypdf & DOCX XML parser', '@note saved to Documents\\AURA_Notes', 'MD, JSON & TXT history export'],
    previewImage: './assets/aura-history.webp',
    previewCaption: 'Topic-Grouped History & Instant Keyword Recall',
  },
  {
    id: 'privacy',
    title: 'DPAPI Vault & Tray Recovery',
    meta: 'WinVaultKeyring · Dynamic Island · IPC',
    scope: 'Windows Desktop',
    summary:
      'Encrypts keys in Windows DPAPI, redacts rotating logs, and runs a focus-free Dynamic Island pill.',
    details: ['Zero plaintext credential storage', 'SensitiveDataFilter log scrubbing', 'Sleep/wake audio & hook recovery'],
    previewImage: './assets/aura-settings.webp',
    previewCaption: 'DPAPI Encrypted Vault & Audio Calibration',
  },
];

export const OFFLINE_TIERS: OfflineTier[] = [
  {
    id: 'auto',
    profile: 'Auto Smart Router',
    model: 'Qwen2.5-1.5B + VL-3B',
    vram: 'Adaptive',
    bestFor: 'Automatic text, tool & screen routing',
    contextNote: 'Falls back to 0.5B on low RAM',
  },
  {
    id: 'lite',
    profile: 'Lite (0.5B)',
    model: 'Qwen2.5-0.5B',
    vram: '<1 GB · 470 MB',
    bestFor: 'Instant responses on low-RAM laptops',
    contextNote: 'Fastest Vulkan / CPU footprint',
  },
  {
    id: 'standard',
    profile: 'Standard (1.5B)',
    model: 'Qwen2.5-1.5B',
    vram: '~1.5 GB',
    bestFor: 'Everyday offline chat & intent-gated tools',
    contextNote: 'Balanced speed and tool accuracy',
  },
  {
    id: 'balanced',
    profile: 'Balanced (4B)',
    model: 'Qwen3-4B',
    vram: '~3.2 GB',
    bestFor: 'Multi-step reasoning on mid-range GPUs',
    contextNote: 'Higher tool-calling precision',
  },
  {
    id: 'pro',
    profile: 'Pro Max (7B)',
    model: 'Qwen2.5-7B',
    vram: '~5.2 GB',
    bestFor: 'Deep coding & dense document synthesis',
    contextNote: '0.5B speculative draft decoding',
  },
  {
    id: 'vision',
    profile: 'Vision (3B / 7B)',
    model: 'Qwen2.5-VL-3B / 7B',
    vram: '560px – 896px',
    bestFor: 'Multimodal UI, charts & screen inspection',
    contextNote: 'Pairs with Windows WinRT OCR',
  },
];

export const STACK_COMPARISON = {
  desktop: {
    badge: 'PRIMARY PRODUCT · WINDOWS 10 / 11 X64',
    title: 'Native Windows Desktop App',
    subtitle: 'Full hardware voice, 16 OS tools, Vulkan Qwen, and DPAPI security',
    points: [
      { label: 'UI & Startup', value: 'Sub-50ms Win32 pre-splash, PySide6 cockpit & Dynamic Island pill' },
      { label: 'Cloud Mode', value: 'Gemini Live WebSocket + gemini-3.5-flash-lite fallback (0 MB VRAM)' },
      { label: 'Offline Mode', value: 'Vulkan/CUDA Qwen 0.5B–7B, Faster-Whisper STT & 4 Piper voices' },
      { label: 'Screen Vision', value: 'PrintWindow active capture + Windows.Media.Ocr + 45s cache' },
      { label: 'OS Automation', value: '16 OS tools, 18 system controls, JSON macros & WH_KEYBOARD_LL' },
      { label: 'Privacy & Vault', value: 'Windows DPAPI vault, log redaction & SQLite FTS5 memory' },
    ],
  },
  companion: {
    badge: 'WEB COMPANION · CLOUDRUN/ DIRECTORY',
    title: 'Stateless FastAPI Web Workspace',
    subtitle: 'Browser-safe Gemini workspace included in the repository',
    points: [
      { label: 'Container Stack', value: 'Python 3.12 non-root FastAPI service on Cloud Run port 8080' },
      { label: 'API Endpoints', value: '/healthz, /api/chat, /api/screenshot, /api/document, /api/workflow' },
      { label: 'Quick Commands', value: 'Ctrl+K palette, Ctrl+V screenshot paste & 7 @modes (@debug to @doc)' },
      { label: 'Web Workflows', value: '5 reusable SafeWebToolDispatcher workflows with .md export' },
      { label: 'Cloud Guard', value: 'Optional AURA_ACCESS_TOKEN, per-IP rate limits & magic-byte checks' },
      { label: 'Honest Scope', value: 'No Windows OS hooks, mic drivers, or local Vulkan weights in browser' },
    ],
  },
};

export const COMMAND_PALETTE_ITEMS: CommandEntry[] = [
  {
    trigger: '@screen',
    kind: 'Prefix',
    environment: 'Desktop + Web',
    description: 'Inspect active window via PrintWindow, WinRT OCR, and vision.',
    targetSection: '#demo',
  },
  {
    trigger: '@note',
    kind: 'Prefix',
    environment: 'Desktop + Web',
    description: 'Save timestamped Markdown note to Documents\\AURA_Notes & FTS5.',
    targetSection: '#features',
  },
  {
    trigger: '@doc',
    kind: 'Prefix',
    environment: 'Desktop + Web',
    description: 'Search and extract PDF, DOCX, CSV, JSON, MD, and TXT files.',
    targetSection: '#demo',
  },
  {
    trigger: '@macro',
    kind: 'Prefix',
    environment: 'Windows Desktop',
    description: 'Run multi-step routines like work mode, focus mode, or end work.',
    targetSection: '#demo',
  },
  {
    trigger: 'Ctrl + Shift + Space',
    kind: 'Shortcut',
    environment: 'Global Win32 Hook',
    description: 'Summon or dismiss the translucent floating Spotlight bar anywhere.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'F8 / Copilot F23 / Num /',
    kind: 'Shortcut',
    environment: 'Global Win32 Hook',
    description: 'Push or toggle-to-talk with strict zero-listen idle at rest.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'F9 / Ctrl + N',
    kind: 'Shortcut',
    environment: 'Windows Desktop',
    description: 'Flush Live and local context to start a clean conversation topic.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'Ctrl + T',
    kind: 'Shortcut',
    environment: 'Windows Desktop',
    description: 'Focus silent text input with Up/Down prompt history recall.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'Ctrl + H',
    kind: 'Shortcut',
    environment: 'Windows Desktop',
    description: 'Open searchable SQLite FTS5 history with MD, JSON, and TXT export.',
    targetSection: '#screens',
  },
  {
    trigger: 'Ctrl + R / Ctrl + Shift + S',
    kind: 'Shortcut',
    environment: 'Windows Desktop',
    description: 'Replay last spoken answer or explain currently highlighted text.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'Ctrl + , / Esc',
    kind: 'Shortcut',
    environment: 'Windows Desktop',
    description: 'Open two-pane settings or halt recording, generation, and audio.',
    targetSection: '#hotkeys',
  },
  {
    trigger: 'replace_selection',
    kind: 'Tool',
    environment: 'Windows OS Tool',
    description: 'Rewrite highlighted text cleanly in place via Win32 Ctrl+V.',
    targetSection: '#demo',
  },
];

/* ------------------------------------------------------------------ */
/* Redesign data: navigation, hero dialogue, engine modes, hotkeys    */
/* ------------------------------------------------------------------ */

export const TOTAL_FEATURES = FEATURE_CATEGORIES.reduce((sum, c) => sum + c.items.length, 0);

export const NAV_LINKS = [
  { id: 'cockpit', label: 'Product' },
  { id: 'pipeline', label: 'How it works' },
  { id: 'demo', label: 'Demo' },
  { id: 'engines', label: 'Engines' },
  { id: 'features', label: 'Features' },
  { id: 'voice', label: 'Voice' },
  { id: 'security', label: 'Privacy' },
];

export type IslandState = 'idle' | 'listening' | 'processing' | 'speaking';

/** Status colours used by the real app (ui/theme.py COLOR_STATUS_*). */
export const ISLAND_STATES: Record<IslandState, { label: string; color: string; hint: string }> = {
  idle: { label: 'Ready', color: '#b87cf8', hint: 'Hold F8 or press and hold here' },
  listening: { label: 'Listening', color: '#ff9575', hint: 'Release to send' },
  processing: { label: 'Thinking', color: '#e860ac', hint: 'Routing to the right engine' },
  speaking: { label: 'Speaking', color: '#22d3ee', hint: 'Answer ready' },
};

export const HERO_DIALOGUES = [
  {
    ask: 'What is on my screen right now?',
    tool: 'capture_screen_for_vision',
    answer: 'A PowerShell build failed on line 14: the module path is missing. Want the fixed command?',
  },
  {
    ask: 'Open VS Code and set a 25 minute focus timer',
    tool: 'run_macro · focus mode',
    answer: 'VS Code is open and a 25:00 timer is running on your Dynamic Island.',
  },
  {
    ask: 'Make the highlighted email shorter and more formal',
    tool: 'replace_selection',
    answer: 'Done. I rewrote your selection in place without switching windows.',
  },
  {
    ask: 'Summarize the Q3 review PDF in my Downloads',
    tool: 'read_document',
    answer: 'Three risks found: vendor lock-in, a late audit, and unowned on-call. Saved as a note.',
  },
];

export const MARQUEE_ROWS = [
  ['Push-to-Talk', 'Screen Vision', 'Spotlight Bar', '16 OS Tools', 'Offline Qwen', 'Gemini Live', 'Voice Macros'],
  ['DPAPI Vault', 'Zero-Listen Idle', 'WinRT OCR', 'Dynamic Island', 'FTS5 Memory', 'Piper Neural TTS', 'Hybrid Routing'],
];

export const HERO_CHIPS = [
  { label: '@screen', sub: 'WinRT OCR', x: 34, y: 2, depth: 0.6 },
  { label: 'F8', sub: 'Push-to-Talk', x: 90, y: 12, depth: 1 },
  { label: 'Ctrl + Shift + Space', sub: 'Spotlight', x: 6, y: 56, depth: 0.8 },
  { label: 'Qwen 7B', sub: 'Vulkan offline', x: 95, y: 46, depth: 0.5 },
  { label: 'Gemini Live', sub: 'Duplex voice', x: 97, y: 74, depth: 0.7 },
  { label: 'DPAPI', sub: 'Encrypted keys', x: 8, y: 84, depth: 0.9 },
];

export const COCKPIT_HOTSPOTS = [
  { id: 'nav', x: 8.5, y: 25.4, title: '5 workspace pages', body: 'Overview, Conversations, Tools & Macros, Voice & Models, Quick Settings.' },
  { id: 'engine', x: 42.3, y: 5.9, title: '1-click engine switch', body: 'Flip between Cloud, Hybrid and 100% Offline without restarting.' },
  { id: 'orb', x: 46.6, y: 20.7, title: 'Live waveform orb', body: 'Tap to speak or hold your hotkey. Colours follow the live state.' },
  { id: 'recent', x: 87.8, y: 12, title: 'Recent conversations', body: 'SQLite FTS5 memory, grouped by topic and instantly searchable.' },
  { id: 'controls', x: 87.8, y: 38.5, title: 'Quick controls', body: 'Voice persona, SOLA speed, screenshot, theme, mute and documents.' },
  { id: 'insights', x: 94, y: 59, title: 'Telemetry sparklines', body: 'Saved turns, response latency, CPU and RAM, updated live.' },
  { id: 'suggest', x: 46.6, y: 94, title: 'One-tap suggestions', body: 'Read screen, explain selection, summarize clipboard, start a timer.' },
];

export const STATS = [
  { value: TOTAL_FEATURES, suffix: '', label: 'Shipped capabilities' },
  { value: 16, suffix: '', label: 'Native OS tools' },
  { value: 18, suffix: '', label: 'System controls' },
  { value: 15, suffix: '', label: 'Cloud & neural voices' },
  { value: 6, suffix: '', label: 'Offline model tiers' },
  { value: 50, prefix: '<', suffix: 'ms', label: 'Cold-start splash' },
];

export type EngineMode = 'offline' | 'hybrid' | 'cloud';
export type Where = 'PC' | 'Cloud' | '—';

/** Mirrors ai/hybrid_router.py MODE_CHART (what, Offline, Hybrid, Cloud). */
export const MODE_CHART: Array<{ what: string; offline: Where; hybrid: Where; cloud: Where }> = [
  { what: 'Voice to text', offline: 'PC', hybrid: 'PC', cloud: 'Cloud' },
  { what: 'PC commands, apps, timers', offline: 'PC', hybrid: 'PC', cloud: 'Cloud' },
  { what: 'Reading your screen', offline: 'PC', hybrid: 'PC', cloud: 'Cloud' },
  { what: 'Selection, clipboard, files', offline: 'PC', hybrid: 'PC', cloud: 'Cloud' },
  { what: 'Web, news, prices', offline: '—', hybrid: 'Cloud', cloud: 'Cloud' },
  { what: 'Questions, coding, writing', offline: 'PC', hybrid: 'Cloud', cloud: 'Cloud' },
  { what: 'History', offline: 'PC', hybrid: 'PC', cloud: 'PC' },
];

export const ENGINE_MODES: Record<
  EngineMode,
  { label: string; tagline: string; internet: string; key: string; vram: string; vramPct: number; notes: string[] }
> = {
  offline: {
    label: 'Offline',
    tagline: 'Everything stays on this PC. No key, no internet.',
    internet: 'Not needed',
    key: 'No API key',
    vram: '0.5 – 5.2 GB',
    vramPct: 62,
    notes: ['Faster-Whisper + Silero VAD speech', 'Qwen 0.5B – 7B on Vulkan or CUDA', '4 Piper neural voices at 24 kHz'],
  },
  hybrid: {
    label: 'Hybrid',
    tagline: 'Private work stays local. Big questions go to Gemini.',
    internet: 'For web & big questions',
    key: 'Gemini key',
    vram: '~1.5 GB',
    vramPct: 30,
    notes: ['Voice is turned into text on your PC first', 'Say @cloud or @offline to override', 'Falls back to your PC after 6 s'],
  },
  cloud: {
    label: 'Cloud',
    tagline: 'Gemini Live duplex voice with zero local weights.',
    internet: 'Required',
    key: 'Gemini key',
    vram: '0 MB',
    vramPct: 2,
    notes: ['Real-time duplex audio over WebSocket', 'Whisper, Qwen and Piper fully evicted', 'REST fallback with gemini-3.5-flash-lite'],
  },
};

export interface HotkeyCombo {
  id: string;
  keys: string[];
  title: string;
  description: string;
}

/** Keys reference ids used by the on-screen keyboard. */
export const HOTKEY_COMBOS: HotkeyCombo[] = [
  { id: 'ptt', keys: ['F8'], title: 'Push or toggle to talk', description: 'Hold to speak. Also Copilot key (F23), Num /, Right Ctrl or Right Alt.' },
  { id: 'spotlight', keys: ['CtrlL', 'ShiftL', 'Space'], title: 'Spotlight bar', description: 'Summon the translucent command overlay over any window, even fullscreen.' },
  { id: 'topic', keys: ['F9'], title: 'New topic', description: 'Flush Gemini Live and local context for a clean conversation.' },
  { id: 'silent', keys: ['CtrlL', 'T'], title: 'Silent input', description: 'Jump to the text bar with Up / Down prompt history.' },
  { id: 'history', keys: ['CtrlL', 'H'], title: 'History', description: 'Topic-grouped FTS5 search with MD, JSON and TXT export.' },
  { id: 'replay', keys: ['CtrlL', 'R'], title: 'Replay answer', description: 'Speak the last answer again at your chosen SOLA speed.' },
  { id: 'explain', keys: ['CtrlL', 'ShiftL', 'S'], title: 'Explain selection', description: 'Explain whatever text is highlighted in the active app.' },
  { id: 'settings', keys: ['CtrlL', 'Comma'], title: 'Settings', description: 'Open the two-pane settings window.' },
  { id: 'stop', keys: ['Esc'], title: 'Emergency stop', description: 'Instantly halt recording, generation and audio playback.' },
  { id: 'numslash', keys: ['NumSlash'], title: 'Num / talk key', description: 'Laptop-friendly alternative push-to-talk key.' },
];
