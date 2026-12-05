"""
System Tray Manager for AURA Voice Intelligence.
Keeps the application running silently in the Windows system tray.
Provides a modern Apple-grade taskbar audio waveform icon and quick access menu.
"""

import logging
from PySide6.QtWidgets import QSystemTrayIcon, QMenu
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QAction
from PySide6.QtCore import QObject, Signal, Qt, QRectF

logger = logging.getLogger("AURA.Tray")


def create_color_icon(color_hex: str) -> QIcon:
    """
    Generate an Apple-grade Voice Intelligence tray icon.
    Renders high-visibility dynamic audio waveform bars with transparent background.
    """
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))  # Transparent background
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    # Dynamic audio waveform bars in color_hex
    bar_color = QColor(color_hex)
    painter.setBrush(bar_color)
    painter.setPen(Qt.NoPen)

    # 5 bold vertical soundwave bars (centered around x=16, y=16)
    bars = [
        (3.0, 10.0, 3.5, 12.0),
        (9.0, 6.0, 3.5, 20.0),
        (15.0, 3.0, 4.0, 26.0),
        (21.0, 6.0, 3.5, 20.0),
        (27.0, 10.0, 3.5, 12.0)
    ]
    for x, y, w, h in bars:
        painter.drawRoundedRect(QRectF(x, y, w, h), 1.8, 1.8)

    painter.end()
    return QIcon(pixmap)


class TrayManager(QObject):
    """Manages the Windows taskbar notification area (System Tray) icon and menu."""

    show_window_requested = Signal()
    open_spotlight_requested = Signal()
    toggle_quick_panel_requested = Signal()
    history_requested = Signal()
    emergency_stop_requested = Signal()
    settings_requested = Signal()
    exit_requested = Signal()
    command_requested = Signal(str)  # Spotlight command ids: "page:tasks", "region", "meeting"...

    PRODUCTIVITY_ITEMS = (
        ("page:tasks", "Tasks && reminders"),
        ("page:notes", "Notes && meetings"),
        ("region", "Explain an area of the screen (Ctrl+Alt+E)"),
        ("meeting", "Start or stop meeting notes"),
        ("digest", "Daily digest"),
        ("page:workspace", "Clipboard, layouts && file search"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tray_icon = QSystemTrayIcon(parent)
        self._icons = {
            "IDLE": create_color_icon("#5EEAD4"),        # teal
            "LISTENING": create_color_icon("#99F6E4"),   # light teal
            "PROCESSING": create_color_icon("#A78BFA"),  # violet: thinking
            "SPEAKING": create_color_icon("#2DD4BF"),    # deep teal
            "RECONNECTING": create_color_icon("#FBBF77"),# amber
            "ERROR": create_color_icon("#F87171"),       # red
        }
        self._init_menu()
        self.tray_icon.setIcon(self._icons["IDLE"])
        self.tray_icon.setToolTip("AURA: Ready")
        self.tray_icon.activated.connect(self._on_tray_activated)

    def _init_menu(self):
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: #0E1016;
                color: #ECEEF2;
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 12px;
                padding: 6px;
                font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
                font-size: 12px;
            }
            QMenu::item {
                padding: 7px 22px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #1C1F2B;
                color: #5EEAD4;
            }
            QMenu::separator {
                height: 1px;
                background-color: rgba(94, 234, 212, 0.15);
                margin: 4px 6px;
            }
        """)

        action_open = QAction("✦ Open AURA Window", menu)
        action_open.triggered.connect(self.show_window_requested.emit)
        menu.addAction(action_open)

        action_spot = QAction("⚡ Spotlight Bar (Ctrl+Shift+Space)", menu)
        action_spot.triggered.connect(self.open_spotlight_requested.emit)
        menu.addAction(action_spot)

        work_menu = menu.addMenu("Productivity")
        work_menu.setStyleSheet(menu.styleSheet())
        for cmd_id, label in self.PRODUCTIVITY_ITEMS:
            act = QAction(label, work_menu)  # "&&" shows one "&" in a menu
            act.triggered.connect(lambda _checked=False, c=cmd_id: self.command_requested.emit(c))
            work_menu.addAction(act)
        self.productivity_menu = work_menu

        action_stop = QAction("Emergency Stop", menu)
        action_stop.triggered.connect(self.emergency_stop_requested.emit)
        menu.addAction(action_stop)

        action_settings = QAction("Settings...", menu)
        action_settings.triggered.connect(self.settings_requested.emit)
        menu.addAction(action_settings)

        action_history = QAction("History...", menu)
        action_history.triggered.connect(self.history_requested.emit)
        menu.addAction(action_history)

        menu.addSeparator()

        action_exit = QAction("Quit AURA", menu)
        action_exit.triggered.connect(self.exit_requested.emit)
        menu.addAction(action_exit)

        self.tray_icon.setContextMenu(menu)

    def show(self):
        self.tray_icon.show()
        self.tray_icon.setVisible(True)

    def hide(self):
        """Immediately hide and clean up tray icon on shutdown."""
        self.tray_icon.hide()
        self.tray_icon.setVisible(False)

    def update_state(self, state_name: str, message: str = ""):
        """Update icon color and tooltip based on active controller state."""
        icon = self._icons.get(state_name, self._icons["IDLE"])
        self.tray_icon.setIcon(icon)
        from settings.settings_manager import settings_manager
        engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        mode_tag = {"local": " [Offline]", "hybrid": " [Hybrid]"}.get(engine_mode, "")
        tooltip = f"AURA: {state_name}{mode_tag}"
        if message:
            tooltip += f" ({message})"
        self.tray_icon.setToolTip(tooltip)

    def show_message(self, title: str, message: str, icon=QSystemTrayIcon.Information, timeout_ms=3000,
                     essential: bool = False) -> bool:
        """Show a native Windows balloon. Non-essential balloons (tips, errors) follow
        Settings > System > desktop notifications; essential ones (a reminder the user set) always show."""
        if not essential:
            from settings.settings_manager import settings_manager
            if not settings_manager.get("system.notifications_enabled", True):
                return False
        self.tray_icon.showMessage(title, message, icon, timeout_ms)
        return True

    def get_geometry(self):
        """Return QRect of the tray icon if exposed by Windows."""
        return self.tray_icon.geometry()

    def _on_tray_activated(self, reason):
        # Single click or double click on tray icon ALWAYS opens the main middle interface
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window_requested.emit()
            # Also emit for test suite compatibility
            self.toggle_quick_panel_requested.emit()
