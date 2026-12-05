"""
Centralized theme tokens and shared stylesheet helpers for AURA.

Theme: Aurora teal on graphite ("Orb studio").
- Root background        #0A0B10
- Cards                  #12141C, hairline #1C1F2B
- Accent (teal)          #5EEAD4, strong #2DD4BF, deep #0F766E, tint #17463C
- Thinking (soft violet) #A78BFA
- Text                   #ECEEF2 primary, #C7CBDA body, #A3A9B4 secondary, #8F96A3 muted

The older token names (COLOR_AURA_VIOLET, COLOR_AURA_LAVENDER, ...) are kept so every window
picks up the new palette; they now resolve to teal / graphite values.
"""

from PySide6.QtGui import QColor

# ---------------------------------------------------------------- surfaces
COLOR_BG_ROOT = "#0A0B10"
COLOR_BG_CANVAS = "#0C0D13"
COLOR_BG_CARD = "#12141C"
COLOR_BG_CARD_RGBA = "rgba(18, 20, 28, 0.96)"
COLOR_BG_CARD_HOVER = "rgba(26, 29, 40, 0.98)"
COLOR_BG_INPUT = "#11131A"
COLOR_BG_SIDEBAR = "#0A0B10"
COLOR_BG_ELEVATED = "#161922"      # menus, popovers, tooltips
COLOR_BG_SUBTLE = "#0E1016"        # wells inside cards

# ---------------------------------------------------------------- hairlines
COLOR_BORDER_SUBTLE = "#1C1F2B"
COLOR_BORDER_MEDIUM = "#2A2F3F"
COLOR_BORDER_ACTIVE = "rgba(94, 234, 212, 0.55)"
COLOR_BORDER_SOLID = "#1C1F2B"
COLOR_BORDER_RAIL = "#171922"
COLOR_BORDER_PILL = "#23263A"

# ---------------------------------------------------------------- accent (Aurora teal)
COLOR_ACCENT = "#5EEAD4"
COLOR_ACCENT_STRONG = "#2DD4BF"
COLOR_ACCENT_DEEP = "#0F766E"
COLOR_ACCENT_DEEPER = "#115E59"
COLOR_ACCENT_TINT = "#17463C"       # orb middle ring, selected backgrounds
COLOR_ACCENT_TINT_DIM = "#0F2420"   # orb outer ring
COLOR_ACCENT_SOFT_BG = "rgba(94, 234, 212, 0.10)"
COLOR_ACCENT_SOFT_BG_HOVER = "rgba(94, 234, 212, 0.16)"
COLOR_ON_ACCENT = "#05201B"         # text on a teal fill
COLOR_THINKING = "#A78BFA"
COLOR_WARM = "#FBBF77"

# Legacy names, now mapped onto the Aurora palette
COLOR_AURA_CYAN = COLOR_ACCENT
COLOR_AURA_BLUE = COLOR_ACCENT_STRONG
COLOR_AURA_VIOLET = COLOR_ACCENT_DEEP      # fills that carry white text (5.4:1)
COLOR_AURA_INDIGO = COLOR_ACCENT_DEEPER
COLOR_AURA_LAVENDER = COLOR_ACCENT         # accent text / icons
COLOR_AURA_GLOW = COLOR_ACCENT_STRONG
COLOR_AURA_MAGENTA = COLOR_THINKING
COLOR_AURA_PEACH = COLOR_WARM
COLOR_AURA_CORAL = "#F59E7B"

# ---------------------------------------------------------------- text
COLOR_TEXT_PRIMARY = "#ECEEF2"
COLOR_TEXT_BODY = "#C7CBDA"
COLOR_TEXT_SECONDARY = "#A3A9B4"
COLOR_TEXT_MUTED = "#8F96A3"   # 6:1 on the root background
COLOR_ICON = "#7C8296"         # resting icon colour on the rail and top bar

# ---------------------------------------------------------------- status
COLOR_STATUS_IDLE = "#5EEAD4"
COLOR_STATUS_LISTENING = "#99F6E4"
COLOR_STATUS_PROCESSING = "#A78BFA"
COLOR_STATUS_SPEAKING = "#2DD4BF"
COLOR_STATUS_RECONNECTING = "#FBBF77"
COLOR_STATUS_ERROR = "#F87171"
COLOR_STATUS_SUCCESS = "#4ADE80"

# ---------------------------------------------------------------- QColor equivalents
QCOLOR_BG_ROOT = QColor(10, 11, 16)
QCOLOR_ACCENT = QColor(94, 234, 212)
QCOLOR_ACCENT_STRONG = QColor(45, 212, 191)
QCOLOR_ACCENT_LIGHT = QColor(153, 246, 228)
QCOLOR_ACCENT_MID = QColor(42, 140, 122)
QCOLOR_ACCENT_TINT = QColor(23, 70, 60)
QCOLOR_ACCENT_TINT_DIM = QColor(15, 36, 32)
QCOLOR_THINKING = QColor(167, 139, 250)
QCOLOR_THINKING_TINT = QColor(46, 34, 87)
QCOLOR_WARM = QColor(251, 191, 119)
QCOLOR_ERROR = QColor(248, 113, 113)
# legacy names
QCOLOR_CYAN = QCOLOR_ACCENT
QCOLOR_BLUE = QCOLOR_ACCENT_STRONG
QCOLOR_VIOLET = QColor(15, 118, 110)
QCOLOR_INDIGO = QColor(17, 94, 89)
QCOLOR_LAVENDER = QCOLOR_ACCENT
QCOLOR_GLOW = QCOLOR_ACCENT_STRONG
QCOLOR_MAGENTA = QCOLOR_THINKING
QCOLOR_PEACH = QCOLOR_WARM
QCOLOR_CORAL = QColor(245, 158, 123)

# ---------------------------------------------------------------- fonts
FONT_FAMILY_PRIMARY = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
FONT_FAMILY_DISPLAY = "'Segoe UI Variable Display', 'Segoe UI Variable Text', 'Segoe UI', sans-serif"
FONT_FAMILY_MONO = "'Cascadia Mono', 'Cascadia Code', Consolas, monospace"


# ---------------------------------------------------------------- shared QSS helpers
def scrollbar_qss() -> str:
    """Thin graphite scrollbars that brighten on hover."""
    return """
        QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
        QScrollBar::handle:vertical { background: #262A38; border-radius: 3px; min-height: 28px; }
        QScrollBar::handle:vertical:hover { background: #3A4052; }
        QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
        QScrollBar::handle:horizontal { background: #262A38; border-radius: 3px; min-width: 28px; }
        QScrollBar::handle:horizontal:hover { background: #3A4052; }
        QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: none; }
        QScrollBar::add-page, QScrollBar::sub-page { background: none; }
    """


def card_qss(selector: str = "QFrame", radius: int = 14, bg: str = COLOR_BG_CARD,
             border: str = COLOR_BORDER_SUBTLE) -> str:
    return f"{selector} {{ background-color: {bg}; border: 1px solid {border}; border-radius: {radius}px; }}"


def pill_button_qss(selector: str = "QPushButton", font_px: int = 12, pad: str = "5px 12px", radius: int = 12) -> str:
    """Outlined pill used for suggestions, filters and secondary actions.

    Qt draws square corners when the radius is more than half the height, so keep it at or under that."""
    return f"""
        {selector} {{
            background-color: transparent; color: {COLOR_TEXT_BODY};
            border: 1px solid {COLOR_BORDER_PILL}; border-radius: {radius}px;
            padding: {pad}; font-family: {FONT_FAMILY_PRIMARY}; font-size: {font_px}px; font-weight: 500;
        }}
        {selector}:hover {{ background-color: {COLOR_ACCENT_SOFT_BG}; border-color: rgba(94, 234, 212, 0.42);
                           color: {COLOR_TEXT_PRIMARY}; }}
        {selector}:pressed {{ background-color: {COLOR_ACCENT_SOFT_BG_HOVER}; }}
        {selector}:checked {{ background-color: {COLOR_ACCENT_TINT}; border-color: rgba(94, 234, 212, 0.55);
                             color: {COLOR_ACCENT}; }}
        {selector}:focus {{ border-color: {COLOR_ACCENT}; }}
        {selector}:disabled {{ color: #5A6072; border-color: #1C1F2B; }}
    """


def primary_button_qss(selector: str = "QPushButton", font_px: int = 13, pad: str = "7px 16px",
                       radius: int = 10) -> str:
    """Solid teal call-to-action with dark text."""
    return f"""
        {selector} {{
            background-color: {COLOR_ACCENT}; color: {COLOR_ON_ACCENT}; border: none; border-radius: {radius}px;
            padding: {pad}; font-family: {FONT_FAMILY_PRIMARY}; font-size: {font_px}px; font-weight: 600;
        }}
        {selector}:hover {{ background-color: #7FF0DE; }}
        {selector}:pressed {{ background-color: {COLOR_ACCENT_STRONG}; }}
        {selector}:focus {{ border: 2px solid #ECFEFA; }}
        {selector}:disabled {{ background-color: #1E2A2A; color: #5A6072; }}
    """


def ghost_button_qss(selector: str = "QPushButton", font_px: int = 13, pad: str = "7px 14px",
                     radius: int = 10) -> str:
    """Quiet secondary button on cards."""
    return f"""
        {selector} {{
            background-color: #161922; color: {COLOR_TEXT_PRIMARY}; border: 1px solid {COLOR_BORDER_MEDIUM};
            border-radius: {radius}px; padding: {pad}; font-family: {FONT_FAMILY_PRIMARY};
            font-size: {font_px}px; font-weight: 500;
        }}
        {selector}:hover {{ background-color: #1C202B; border-color: rgba(94, 234, 212, 0.40); }}
        {selector}:pressed {{ background-color: #12151D; }}
        {selector}:focus {{ border-color: {COLOR_ACCENT}; }}
        {selector}:disabled {{ color: #5A6072; border-color: #1C1F2B; }}
    """


def danger_button_qss(selector: str = "QPushButton", font_px: int = 13, pad: str = "7px 14px",
                      radius: int = 10) -> str:
    return f"""
        {selector} {{
            background-color: rgba(248, 113, 113, 0.12); color: #FCA5A5; border: 1px solid rgba(248, 113, 113, 0.40);
            border-radius: {radius}px; padding: {pad}; font-family: {FONT_FAMILY_PRIMARY};
            font-size: {font_px}px; font-weight: 600;
        }}
        {selector}:hover {{ background-color: rgba(248, 113, 113, 0.22); color: #FECACA; }}
        {selector}:focus {{ border-color: #FCA5A5; }}
    """


def icon_button_qss(selector: str = "QPushButton", size: int = 32, radius: int | None = None) -> str:
    """Borderless square icon button that lights up teal on hover."""
    r = size // 2 if radius is None else radius
    return f"""
        {selector} {{
            background-color: transparent; border: 1px solid transparent; border-radius: {r}px;
            min-width: {size}px; max-width: {size}px; min-height: {size}px; max-height: {size}px; padding: 0;
        }}
        {selector}:hover {{ background-color: #161922; border-color: {COLOR_BORDER_PILL}; }}
        {selector}:pressed {{ background-color: {COLOR_ACCENT_SOFT_BG}; }}
        {selector}:checked {{ background-color: {COLOR_ACCENT_TINT}; border-color: rgba(94, 234, 212, 0.45); }}
        {selector}:focus {{ border-color: {COLOR_ACCENT}; }}
    """


def input_qss(selector: str = "QLineEdit", radius: int = 10, font_px: int = 13) -> str:
    return f"""
        {selector} {{
            background-color: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY}; border: 1px solid {COLOR_BORDER_MEDIUM};
            border-radius: {radius}px; padding: 6px 10px; font-family: {FONT_FAMILY_PRIMARY}; font-size: {font_px}px;
            selection-background-color: {COLOR_ACCENT_DEEP}; selection-color: #FFFFFF;
        }}
        {selector}:hover {{ border-color: #363C4E; }}
        {selector}:focus {{ border-color: {COLOR_ACCENT}; }}
        {selector}:disabled {{ color: #5A6072; }}
    """


def combo_qss(chevron_url: str = "", radius: int = 10, font_px: int = 13) -> str:
    arrow = f"image: url({chevron_url}); width: 10px; height: 10px;" if chevron_url else ""
    return f"""
        QComboBox {{
            background-color: {COLOR_BG_INPUT}; color: {COLOR_TEXT_PRIMARY}; border: 1px solid {COLOR_BORDER_MEDIUM};
            border-radius: {radius}px; padding: 6px 30px 6px 10px; font-family: {FONT_FAMILY_PRIMARY};
            font-size: {font_px}px;
        }}
        QComboBox:hover {{ border-color: #363C4E; }}
        QComboBox:focus, QComboBox:on {{ border-color: {COLOR_ACCENT}; }}
        QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 26px;
                                border: none; }}
        QComboBox::down-arrow {{ {arrow} }}
        QComboBox QAbstractItemView {{
            background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY}; border: 1px solid {COLOR_BORDER_MEDIUM};
            border-radius: 8px; padding: 4px; outline: none;
            selection-background-color: {COLOR_ACCENT_TINT}; selection-color: {COLOR_ACCENT};
        }}
    """


def checkbox_qss(selector: str = "QCheckBox", font_px: int = 13) -> str:
    return f"""
        {selector} {{ color: {COLOR_TEXT_BODY}; font-family: {FONT_FAMILY_PRIMARY}; font-size: {font_px}px;
                      spacing: 8px; background: transparent; }}
        {selector}::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1.5px solid #3A4052;
                                 background: {COLOR_BG_INPUT}; }}
        {selector}::indicator:hover {{ border-color: {COLOR_ACCENT}; }}
        {selector}::indicator:checked {{ background: {COLOR_ACCENT}; border-color: {COLOR_ACCENT}; }}
        {selector}:focus {{ color: {COLOR_TEXT_PRIMARY}; }}
    """


def menu_qss() -> str:
    return f"""
        QMenu {{ background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY};
                 border: 1px solid {COLOR_BORDER_MEDIUM}; border-radius: 10px; padding: 6px;
                 font-family: {FONT_FAMILY_PRIMARY}; font-size: 13px; }}
        QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 6px; }}
        QMenu::item:selected {{ background-color: {COLOR_ACCENT_TINT}; color: {COLOR_ACCENT}; }}
        QMenu::item:disabled {{ color: #5A6072; }}
        QMenu::separator {{ height: 1px; background: {COLOR_BORDER_SUBTLE}; margin: 5px 8px; }}
    """


def tooltip_qss() -> str:
    return f"""
        QToolTip {{ background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY};
                    border: 1px solid {COLOR_BORDER_MEDIUM}; border-radius: 6px; padding: 5px 8px;
                    font-family: {FONT_FAMILY_PRIMARY}; font-size: 12px; }}
    """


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
            background-color: {COLOR_BG_CARD};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 18px;
        }}
        QFrame#heroCard:hover {{
            background-color: {COLOR_BG_CARD_HOVER};
            border: 1px solid {COLOR_BORDER_MEDIUM};
        }}
        QFrame#transcriptionCard {{
            background-color: {COLOR_BG_CARD};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 14px;
        }}
        QFrame#answerCard {{
            background-color: {COLOR_BG_CARD};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 14px;
        }}
        QFrame#telemetryFrame {{
            background-color: {COLOR_BG_SUBTLE};
            border: 1px solid {COLOR_BORDER_SUBTLE};
            border-radius: 12px;
        }}
        QPushButton {{
            font-family: {FONT_FAMILY_PRIMARY};
        }}
        {tooltip_qss()}
    """
