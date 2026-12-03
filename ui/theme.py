"""
Centralized Theme Token & Styling System for AURA Voice Intelligence.
Theme: Luminous Violet / Fluid Glass (Inspired by 3D fluid 'A' artwork).
Palette:
- Deep Cosmic Obsidian: #0D0B14
- Frosted Obsidian Glass Cards: rgba(22, 17, 34, 0.75) / #161122
- Royal Violet Accent: #6C38F7
- Deep Indigo Accent: #5122E5
- Luminous Lavender: #B87CF8 / #A259FF
- Radiant Rose / Magenta: #E860AC
- Sunset Peach / Warm Amber: #FFAA8A / #FF9575
- Text Primary: #F5F3FA
- Text Secondary: #9D95B5
- Text Muted: #67607D
"""

from PySide6.QtGui import QColor, QFont

# Core Surface & Background Tokens
COLOR_BG_ROOT = "#080A14"
COLOR_BG_CANVAS = "#0A0E1B"
COLOR_BG_CARD = "#111629"
COLOR_BG_CARD_RGBA = "rgba(17, 22, 41, 0.82)"
COLOR_BG_CARD_HOVER = "rgba(25, 33, 60, 0.92)"
COLOR_BG_INPUT = "#0E1324"
COLOR_BG_SIDEBAR = "#0B0E1A"

# Hairline Borders & Glow Rings
COLOR_BORDER_SUBTLE = "rgba(148, 163, 184, 0.14)"
COLOR_BORDER_MEDIUM = "rgba(139, 92, 246, 0.34)"
COLOR_BORDER_ACTIVE = "rgba(34, 211, 238, 0.55)"
COLOR_BORDER_SOLID = "#1E2642"

# Vibrant Accent Palette (Neon Cyan -> Electric Blue -> Royal Violet -> Magenta)
COLOR_AURA_CYAN = "#22D3EE"
COLOR_AURA_BLUE = "#3B82F6"
COLOR_AURA_VIOLET = "#6C38F7"
COLOR_AURA_INDIGO = "#5122E5"
COLOR_AURA_LAVENDER = "#B87CF8"
COLOR_AURA_GLOW = "#A259FF"
COLOR_AURA_MAGENTA = "#E860AC"
COLOR_AURA_PEACH = "#FFAA8A"
COLOR_AURA_CORAL = "#FF9575"

# Text Colors
COLOR_TEXT_PRIMARY = "#F5F3FA"
COLOR_TEXT_SECONDARY = "#9D95B5"
COLOR_TEXT_MUTED = "#67607D"

# Status State Colors
COLOR_STATUS_IDLE = "#B87CF8"         # Luminous Lavender
COLOR_STATUS_LISTENING = "#FF9575"    # Radiant Sunset Coral/Peach
COLOR_STATUS_PROCESSING = "#E860AC"   # Rose/Magenta
COLOR_STATUS_SPEAKING = "#6C38F7"     # Royal Violet
COLOR_STATUS_RECONNECTING = "#FFAA8A" # Peach Amber
COLOR_STATUS_ERROR = "#FF5252"        # Vivid Red

# QColor equivalents for QPainter / High Performance Rendering
QCOLOR_BG_ROOT = QColor(8, 10, 20)
QCOLOR_CYAN = QColor(34, 211, 238)
QCOLOR_BLUE = QColor(59, 130, 246)
QCOLOR_VIOLET = QColor(108, 56, 247)
QCOLOR_INDIGO = QColor(81, 34, 229)
QCOLOR_LAVENDER = QColor(184, 124, 248)
QCOLOR_GLOW = QColor(162, 89, 255)
QCOLOR_MAGENTA = QColor(232, 96, 172)
QCOLOR_PEACH = QColor(255, 170, 138)
QCOLOR_CORAL = QColor(255, 149, 117)

# Standard Fonts
FONT_FAMILY_PRIMARY = "-apple-system, 'SF Pro Display', 'SF Pro Text', 'Segoe UI Variable Display', 'Segoe UI', system-ui, sans-serif"
FONT_FAMILY_MONO = "'SF Mono', 'Cascadia Code', 'Consolas', monospace"


def get_main_window_stylesheet() -> str:
    """Return unified QSS for the main application window."""
    return f"""
        QMainWindow {{
            background-color: {COLOR_BG_ROOT};
            color: {COLOR_TEXT_PRIMARY};
        }}
        QWidget {{
            font-family: {FONT_FAMILY_PRIMARY};
        }}
        QLabel {{
            color: {COLOR_TEXT_PRIMARY};
        }}
        QFrame#heroCard {{
            background-color: {COLOR_BG_CARD_RGBA};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 18px;
        }}
        QFrame#heroCard:hover {{
            background-color: {COLOR_BG_CARD_HOVER};
            border: 1px solid {COLOR_BORDER_MEDIUM};
        }}
        QFrame#transcriptionCard {{
            background-color: {COLOR_BG_CARD_RGBA};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 14px;
        }}
        QFrame#answerCard {{
            background-color: rgba(26, 19, 44, 0.85);
            border: 1px solid {COLOR_BORDER_MEDIUM};
            border-radius: 14px;
        }}
        QFrame#telemetryFrame {{
            background-color: rgba(17, 13, 26, 0.90);
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 12px;
        }}
        QPushButton {{
            font-family: {FONT_FAMILY_PRIMARY};
        }}
    """
