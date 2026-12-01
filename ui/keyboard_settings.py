"""
Keyboard Shortcut Configuration Widget with 3D Keycap Visualizer.
Allows interactive detection of physical keys (including the Windows Copilot key),
displaying Virtual Key Code, Scan Code, and modifiers.
Features:
- Authentic 3D mechanical keycap that physically depresses on-screen.
- Instant 1-click preset chips ([ F8 ], [ Right Ctrl ], [ Copilot Key ], [ Right Alt ], [ F23 ]).
- Dual-Layer Win32 Hardware Polling toggle.
"""

import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QFrame, QGroupBox, QMessageBox, QComboBox
)
from PySide6.QtCore import Qt, QTimer, Signal, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QLinearGradient,
    QPainterPath, QFont
)
from keyboard.shortcut_manager import ShortcutManager
from keyboard.shortcut_capture import CapturedShortcut
from settings.settings_manager import settings_manager
from ui.theme import (
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA,
    COLOR_AURA_PEACH, COLOR_BG_CARD_RGBA, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED
)

logger = logging.getLogger("AURA.KeyboardSettings")


class Keycap3DWidget(QWidget):
    """
    Renders an authentic, tactile 3D mechanical keyboard keycap
    that physically depresses on-screen when pressed or active.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(150, 96)
        self._key_text = "F8"
        self._sub_text = "0x77"
        self._is_pressed = False

    def set_key(self, key_text: str, sub_text: str = ""):
        self._key_text = key_text
        self._sub_text = sub_text
        self.update()

    def set_pressed(self, pressed: bool):
        self._is_pressed = pressed
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        w = self.width()
        h = self.height()

        # Keycap dimensions
        cap_w = 132.0
        cap_h = 74.0
        x = (w - cap_w) / 2.0

        # Physical depression offset
        y_offset = 6.0 if self._is_pressed else 0.0
        base_y = 12.0
        cap_y = base_y + y_offset

        # 1. Drop Shadow & Base Switch Well
        shadow_rect = QRectF(x + 2.0, base_y + 12.0, cap_w - 4.0, cap_h - 4.0)
        painter.setBrush(QBrush(QColor(0, 0, 0, 160)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(shadow_rect, 14.0, 14.0)

        # 2. Keycap 3D Beveled Base Extrusion
        extrusion_h = 8.0 if not self._is_pressed else 3.0
        ext_rect = QRectF(x, cap_y + 4.0, cap_w, cap_h - 4.0 + extrusion_h)
        grad_ext = QLinearGradient(x, cap_y, x, cap_y + cap_h + extrusion_h)
        grad_ext.setColorAt(0.0, QColor(32, 22, 50))
        grad_ext.setColorAt(1.0, QColor(14, 10, 22))
        painter.setBrush(QBrush(grad_ext))
        painter.setPen(QPen(QColor(48, 34, 72), 1.2))
        painter.drawRoundedRect(ext_rect, 12.0, 12.0)

        # 3. Keycap Top Sculpted Surface (Dish)
        top_rect = QRectF(x + 2.0, cap_y, cap_w - 4.0, cap_h - 4.0)
        grad_top = QLinearGradient(x, cap_y, x, cap_y + cap_h)

        if self._is_pressed:
            grad_top.setColorAt(0.0, QColor(58, 34, 92))
            grad_top.setColorAt(1.0, QColor(40, 22, 68))
            border_pen = QPen(QColor(184, 124, 248, 230), 1.8)
        else:
            grad_top.setColorAt(0.0, QColor(42, 30, 62))
            grad_top.setColorAt(0.15, QColor(32, 24, 50))
            grad_top.setColorAt(1.0, QColor(20, 14, 32))
            border_pen = QPen(QColor(68, 50, 96), 1.2)

        painter.setBrush(QBrush(grad_top))
        painter.setPen(border_pen)
        painter.drawRoundedRect(top_rect, 10.0, 10.0)

        # 4. Subtle Concave Keytop Dish Highlight
        dish_rect = QRectF(x + 7.0, cap_y + 4.0, cap_w - 14.0, cap_h - 14.0)
        grad_dish = QLinearGradient(x, cap_y + 4.0, x, cap_y + cap_h - 10.0)
        grad_dish.setColorAt(0.0, QColor(255, 255, 255, 22 if not self._is_pressed else 10))
        grad_dish.setColorAt(1.0, QColor(0, 0, 0, 50))
        painter.setBrush(QBrush(grad_dish))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(dish_rect, 8.0, 8.0)

        # 5. Primary Key Label
        font_primary = QFont("-apple-system, 'SF Pro Display', 'Segoe UI', system-ui", 14, QFont.Bold)
        painter.setFont(font_primary)
        text_color = QColor(184, 124, 248) if self._is_pressed else QColor(245, 243, 250)
        painter.setPen(text_color)

        label_rect = QRectF(x, cap_y + 12.0, cap_w, 24.0)
        painter.drawText(label_rect, Qt.AlignCenter, self._key_text)

        # 6. Secondary Hex / Detail Subtext
        if self._sub_text:
            font_sub = QFont("'SF Mono', Consolas, monospace", 9, QFont.DemiBold)
            painter.setFont(font_sub)
            painter.setPen(QColor(157, 149, 181))
            sub_rect = QRectF(x, cap_y + 38.0, cap_w, 16.0)
            painter.drawText(sub_rect, Qt.AlignCenter, self._sub_text)

        painter.end()


class KeyboardSettingsWidget(QWidget):
    """Widget for configuring Push-to-Talk activation shortcut."""

    shortcut_updated = Signal()
    _shortcut_captured_signal = Signal(object)
    _shortcut_cancelled_signal = Signal()

    def __init__(self, shortcut_manager: ShortcutManager, parent=None):
        super().__init__(parent)
        self.manager = shortcut_manager
        self._current_shortcut: CapturedShortcut = self.manager._shortcut
        self._pending_shortcut: CapturedShortcut = None
        self._is_capturing = False

        # Thread-safe cross-thread signal connection
        self._shortcut_captured_signal.connect(self._on_shortcut_captured, Qt.QueuedConnection)
        self._shortcut_cancelled_signal.connect(self._on_shortcut_capture_cancelled, Qt.QueuedConnection)

        self._init_ui()
        self.load_settings()

    def hideEvent(self, event):
        """Cancel capture if user switches tabs or window hides."""
        if self._is_capturing:
            self._cancel_capture()
        super().hideEvent(event)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(12, 12, 12, 12)

        # Header Info
        header_lbl = QLabel("AURA Push-to-Talk Shortcut")
        header_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #FFFFFF;")
        layout.addWidget(header_lbl)

        desc_lbl = QLabel(
            "Hold your designated physical key to speak, then release to receive AURA's answer.\n"
            "Supports standard keys (e.g. F8, Right Control), key combinations, and Windows Copilot hardware keys."
        )
        desc_lbl.setStyleSheet("color: #86868B; font-size: 11px; line-height: 1.4;")
        desc_lbl.setWordWrap(True)
        layout.addWidget(desc_lbl)

        # Dual-Layer Hardware Polling Card (Top of Settings with Yellow Warning Badge)
        dual_card = QFrame()
        dual_card.setStyleSheet("""
            QFrame {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
            }
        """)
        dual_layout = QVBoxLayout(dual_card)
        dual_layout.setSpacing(8)
        dual_layout.setContentsMargins(14, 12, 14, 12)

        dual_hdr = QHBoxLayout()
        warning_badge = QLabel("⚠ Recommended")
        warning_badge.setStyleSheet("""
            background-color: rgba(255, 214, 10, 0.15);
            color: #FFD60A;
            border: 1px solid rgba(255, 214, 10, 0.4);
            border-radius: 9999px;
            padding: 3px 10px;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.5px;
        """)
        dual_title = QLabel("Dual-Layer Win32 Hardware Polling")
        dual_title.setStyleSheet("font-size: 12px; font-weight: 700; color: #FFFFFF;")
        dual_hdr.addWidget(warning_badge)
        dual_hdr.addWidget(dual_title)
        dual_hdr.addStretch()
        dual_layout.addLayout(dual_hdr)

        dual_desc = QLabel(
            "Combines the Windows Low-Level Keyboard Hook with continuous direct hardware GetAsyncKeyState polling. "
            "Guarantees 100% key-press detection and prevents stuck keys even under intense gaming or high CPU load."
        )
        dual_desc.setStyleSheet("color: #86868B; font-size: 11px; line-height: 1.35;")
        dual_desc.setWordWrap(True)
        dual_layout.addWidget(dual_desc)

        self.cb_dual_layer = QCheckBox("Enable Dual-Layer Hardware Polling (Low-Level Hook + Direct Win32 Polling)")
        self.cb_dual_layer.setStyleSheet("""
            QCheckBox {
                color: #F5F5F7;
                font-size: 12px;
                font-weight: 600;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 5px;
                border: 1px solid #3A3A3C;
                background-color: #1C1C1E;
            }
            QCheckBox::indicator:checked {
                background-color: #FFD60A;
                border-color: #FFD60A;
                image: none;
            }
        """)
        self.cb_dual_layer.toggled.connect(self._on_dual_layer_toggled)
        dual_layout.addWidget(self.cb_dual_layer)

        layout.addWidget(dual_card)

        # Active Shortcut Card
        box = QGroupBox("ACTIVE SHORTCUT")
        box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 16px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        box_layout = QVBoxLayout(box)
        box_layout.setSpacing(10)

        # 3D Keycap Visualizer Inset Card
        self.key_display_frame = QFrame()
        self.key_display_frame.setStyleSheet("""
            QFrame {
                background-color: #0A0A0C;
                border: 1px solid #242426;
                border-radius: 14px;
                padding: 12px;
            }
        """)
        card_layout = QVBoxLayout(self.key_display_frame)
        card_layout.setAlignment(Qt.AlignCenter)
        card_layout.setSpacing(6)

        # Authentic 3D Keycap
        self.keycap_3d = Keycap3DWidget(self.key_display_frame)
        card_layout.addWidget(self.keycap_3d, 0, Qt.AlignCenter)

        # Compatibility labels (also visible for accessibility & tests)
        self.key_label = QLabel("F8")
        self.key_label.setAlignment(Qt.AlignCenter)
        self.key_label.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLOR_AURA_LAVENDER}; font-family: -apple-system, 'SF Pro Display', sans-serif;")
        card_layout.addWidget(self.key_label)

        self.details_label = QLabel("Virtual Key: 0x77 | Scan Code: 0x42")
        self.details_label.setAlignment(Qt.AlignCenter)
        self.details_label.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; font-family: 'SF Mono', Consolas, monospace;")
        card_layout.addWidget(self.details_label)

        box_layout.addWidget(self.key_display_frame)

        # Quick-Preset Chips Row
        preset_chips_box = QVBoxLayout()
        preset_chips_box.setSpacing(6)

        chips_hdr = QLabel("QUICK KEY PRESETS:")
        chips_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {COLOR_TEXT_SECONDARY}; letter-spacing: 1px;")
        preset_chips_box.addWidget(chips_hdr)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)

        presets = [
            ("F8 (Default)", "F8", 0x77, 0x42, []),
            ("Right Ctrl", "Right Control", 0xA3, 0x1D, []),
            ("Copilot Key", "Copilot", 0x6F, 0x00, []),
            ("Right Alt", "Right Menu", 0xA5, 0x38, []),
            ("F23", "F23", 0x86, 0x00, []),
        ]

        for chip_label, key_name, vk, scan, mods in presets:
            btn_chip = QPushButton(chip_label)
            btn_chip.setCursor(Qt.PointingHandCursor)
            btn_chip.setStyleSheet(f"""
                QPushButton {{
                    background-color: #161122;
                    color: {COLOR_TEXT_PRIMARY};
                    font-size: 11px;
                    font-weight: 600;
                    padding: 5px 12px;
                    border-radius: 9999px;
                    border: 1px solid rgba(184, 124, 248, 0.22);
                }}
                QPushButton:hover {{
                    background-color: #241C38;
                    color: {COLOR_AURA_LAVENDER};
                    border: 1px solid rgba(184, 124, 248, 0.55);
                }}
                QPushButton:pressed {{
                    background-color: rgba(108, 56, 247, 0.25);
                }}
            """)
            btn_chip.clicked.connect(lambda _, n=key_name, v=vk, s=scan, m=mods: self._apply_preset_chip(n, v, s, m))
            chips_row.addWidget(btn_chip)

        chips_row.addStretch()
        preset_chips_box.addLayout(chips_row)
        box_layout.addLayout(preset_chips_box)

        # Detection Status Banner
        self.status_banner = QLabel("Ready")
        self.status_banner.setAlignment(Qt.AlignCenter)
        self.status_banner.setStyleSheet(f"color: {COLOR_AURA_LAVENDER}; font-weight: 600; font-size: 12px;")
        box_layout.addWidget(self.status_banner)

        # Action Buttons (Apple Capsule Pills)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self.btn_detect = QPushButton("Start Detection")
        self.btn_detect.setCursor(Qt.PointingHandCursor)
        self.btn_detect.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {COLOR_AURA_VIOLET}, stop:1 {COLOR_AURA_INDIGO});
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 18px;
                border-radius: 9999px;
                border: 1px solid rgba(184, 124, 248, 0.40);
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7F4DF8, stop:1 #5F2DEB);
                border: 1px solid rgba(184, 124, 248, 0.70);
            }}
            QPushButton:pressed {{
                background-color: #5122E5;
            }}
        """)
        self.btn_detect.clicked.connect(self._toggle_capture)
        btn_layout.addWidget(self.btn_detect)

        self.btn_save = QPushButton("Save")
        self.btn_save.setEnabled(False)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #30D158;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 18px;
                border-radius: 9999px;
                border: none;
            }
            QPushButton:hover { background-color: #28C840; }
            QPushButton:disabled { background-color: #1C1C1E; color: #636366; border: 1px solid #242426; }
        """)
        self.btn_save.clicked.connect(self._save_shortcut)
        btn_layout.addWidget(self.btn_save)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #1C1C1E;
                color: #A1A1A6;
                font-size: 12px;
                padding: 8px 16px;
                border-radius: 9999px;
                border: 1px solid #2C2C2E;
            }
            QPushButton:hover { background-color: #2C2C2E; color: #FFFFFF; }
        """)
        self.btn_cancel.clicked.connect(self._cancel_capture)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_reset = QPushButton("Reset to F8")
        self.btn_reset.setCursor(Qt.PointingHandCursor)
        self.btn_reset.setStyleSheet("""
            QPushButton {
                background-color: #1C1C1E;
                color: #86868B;
                font-size: 12px;
                padding: 8px 16px;
                border-radius: 9999px;
                border: 1px solid #242426;
            }
            QPushButton:hover { background-color: #2C2C2E; color: #FFFFFF; }
        """)
        self.btn_reset.clicked.connect(self._reset_to_default)
        btn_layout.addWidget(self.btn_reset)

        box_layout.addLayout(btn_layout)

        # Options
        self.chk_enabled = QCheckBox("Enable Hardware Shortcut Listener")
        self.chk_enabled.setStyleSheet("color: #F5F5F7; font-weight: 600; margin-top: 4px;")
        self.chk_enabled.toggled.connect(self._on_enabled_toggled)
        box_layout.addWidget(self.chk_enabled)

        # Interaction Mode
        mode_row = QHBoxLayout()
        mode_row.setContentsMargins(0, 8, 0, 0)
        lbl_mode = QLabel("Interaction Trigger Mode:")
        lbl_mode.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        mode_row.addWidget(lbl_mode)

        self.combo_interaction_mode = QComboBox()
        self.combo_interaction_mode.addItem("Push-to-Talk (Hold key to speak, release to send)", "push_to_talk")
        self.combo_interaction_mode.addItem("Toggle-to-Talk (Tap once to speak, tap again to finish)", "toggle_to_talk")
        self.combo_interaction_mode.setStyleSheet(f"""
            QComboBox {{
                background-color: #1A1429;
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.25);
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 11px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1A1429;
                color: #FFFFFF;
                selection-background-color: {COLOR_AURA_VIOLET};
            }}
        """)
        cur_mode = settings_manager.get("interaction_mode", "push_to_talk")
        self.combo_interaction_mode.setCurrentIndex(0 if cur_mode == "push_to_talk" else 1)
        mode_row.addWidget(self.combo_interaction_mode, 1)
        box_layout.addLayout(mode_row)

        layout.addWidget(box)

        # Copilot Info Box
        copilot_info = QLabel(
            "💡 Copilot Key Note: On Windows Copilot+ devices, the dedicated key emits "
            "VK_F23 (0x86) or Win+Shift+F23. You can use the quick preset chip above or click 'Start Detection'."
        )
        copilot_info.setStyleSheet("color: #636366; font-size: 11px; margin-top: 4px; line-height: 1.3;")
        copilot_info.setWordWrap(True)
        layout.addWidget(copilot_info)

        layout.addStretch()

    def _apply_preset_chip(self, key_name: str, vk: int, scan: int, mods: list):
        """Bind a key instantly using a quick preset chip."""
        is_copilot = "copilot" in key_name.lower() or vk == 0x86
        sc = CapturedShortcut(
            key_name=key_name,
            vk_code=vk,
            scan_code=scan,
            modifiers=mods,
            is_copilot=is_copilot
        )
        self._pending_shortcut = sc

        # Tactile depress animation
        self.keycap_3d.set_pressed(True)
        QTimer.singleShot(160, lambda: self.keycap_3d.set_pressed(False))

        self._update_display(sc)
        self.status_banner.setText(f"Preset '{key_name}' Selected: Click Save to Apply")
        self.status_banner.setStyleSheet("color: #30D158; font-weight: 600; font-size: 12px;")
        self.btn_save.setEnabled(True)

    def load_settings(self):
        """Populate UI from active settings."""
        self._current_shortcut = self.manager._shortcut
        self.chk_enabled.setChecked(settings_manager.get("shortcut.enabled", True))
        self.cb_dual_layer.setChecked(settings_manager.get("shortcut.dual_layer_polling_enabled", True))
        cur_mode = settings_manager.get("interaction_mode", "push_to_talk")
        self.combo_interaction_mode.setCurrentIndex(0 if cur_mode == "push_to_talk" else 1)
        self._update_display(self._current_shortcut)

    def _update_display(self, shortcut: CapturedShortcut):
        if not shortcut:
            return
        self.key_label.setText(shortcut.display_text)
        self.keycap_3d.set_key(shortcut.display_text, f"0x{shortcut.vk_code:02X}")
        details = f"Virtual Key: 0x{shortcut.vk_code:02X} | Scan Code: 0x{shortcut.scan_code:02X}"
        if shortcut.modifiers:
            details += f" | Modifiers: {', '.join(shortcut.modifiers)}"
        if shortcut.is_copilot:
            details += " (Hardware Copilot Key)"
        self.details_label.setText(details)

    def _toggle_capture(self):
        if self._is_capturing:
            self._cancel_capture()
        else:
            self._start_capture()

    def _start_capture(self):
        self._is_capturing = True
        self.btn_detect.setText("Listening...")
        self.btn_detect.setStyleSheet("""
            QPushButton {
                background-color: #FF453A;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 18px;
                border-radius: 9999px;
                border: none;
            }
        """)
        self.status_banner.setText("Press your desired key or combination now... (Escape to cancel)")
        self.status_banner.setStyleSheet("color: #FF9F0A; font-weight: 600; font-size: 12px;")
        self.keycap_3d.set_pressed(True)
        self.keycap_3d.set_key("...", "Listening")

        # Thread-safe cross-thread dispatch via Qt Signals (QueuedConnection)
        self.manager.start_capture(
            on_captured=self._shortcut_captured_signal.emit,
            on_cancelled=self._shortcut_cancelled_signal.emit
        )

    def _on_shortcut_captured(self, shortcut: CapturedShortcut):
        self._pending_shortcut = shortcut
        self._is_capturing = False
        self.keycap_3d.set_pressed(False)
        self.btn_detect.setText("Start Detection")
        self.btn_detect.setStyleSheet("""
            QPushButton {
                background-color: #0071E3;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 18px;
                border-radius: 9999px;
                border: none;
            }
            QPushButton:hover { background-color: #0077ED; }
        """)
        self.status_banner.setText("Key Detected! Click 'Save' to apply.")
        self.status_banner.setStyleSheet("color: #30D158; font-weight: 600; font-size: 12px;")
        self._update_display(shortcut)
        self.btn_save.setEnabled(True)

    def _on_shortcut_capture_cancelled(self):
        self._is_capturing = False
        self.keycap_3d.set_pressed(False)
        self.btn_detect.setText("Start Detection")
        self.btn_detect.setStyleSheet("""
            QPushButton {
                background-color: #0071E3;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 18px;
                border-radius: 9999px;
                border: none;
            }
            QPushButton:hover { background-color: #0077ED; }
        """)
        self.status_banner.setText("Detection cancelled.")
        self.status_banner.setStyleSheet("color: #86868B; font-weight: 600; font-size: 12px;")
        self._update_display(self._current_shortcut)

    def _cancel_capture(self):
        if self._is_capturing:
            self.manager.cancel_capture()
            self._on_shortcut_capture_cancelled()

    def _save_shortcut(self):
        if not self._pending_shortcut:
            return

        success = self.manager.save_shortcut(self._pending_shortcut)
        if success:
            self._current_shortcut = self._pending_shortcut
            self._pending_shortcut = None
            self.btn_save.setEnabled(False)
            self.status_banner.setText("Shortcut saved and active!")
            self.status_banner.setStyleSheet("color: #30D158; font-weight: 600; font-size: 12px;")
            self.shortcut_updated.emit()
            logger.info("New shortcut applied: %s", self._current_shortcut)
        else:
            QMessageBox.critical(self, "Save Error", "Failed to register the new shortcut.")

    def _reset_to_default(self):
        self._cancel_capture()
        default_sc = CapturedShortcut("F8", 0x77, 0x42, [])
        self._pending_shortcut = default_sc
        self._update_display(default_sc)
        self._save_shortcut()
        self.status_banner.setText("Reset to default (F8).")
        self.status_banner.setStyleSheet("color: #30D158; font-weight: 600; font-size: 12px;")

    def _on_enabled_toggled(self, checked: bool):
        settings_manager.set("shortcut.enabled", checked)
        settings_manager.save()
        self.manager.set_enabled(checked)
        logger.info("Shortcut enabled set to: %s", checked)

    def _on_dual_layer_toggled(self, checked: bool):
        settings_manager.set("shortcut.dual_layer_polling_enabled", checked)
        settings_manager.save()
        self.manager.set_dual_layer_enabled(checked)
        logger.info("Dual-layer polling setting changed: %s", checked)

    def save(self):
        """Save and apply all shortcut and keyboard settings."""
        if self._pending_shortcut:
            self._save_shortcut()
        settings_manager.set("shortcut.enabled", self.chk_enabled.isChecked())
        settings_manager.set("shortcut.dual_layer_polling_enabled", self.cb_dual_layer.isChecked())
        mode_val = self.combo_interaction_mode.currentData() or "push_to_talk"
        settings_manager.set("interaction_mode", mode_val)
        settings_manager.save()
        self.manager.set_enabled(self.chk_enabled.isChecked())
        self.manager.set_dual_layer_enabled(self.cb_dual_layer.isChecked())
        self.manager._mode = mode_val
        logger.info("KeyboardSettingsWidget: Saved all keyboard settings (Mode: %s, Enabled: %s)", mode_val, self.chk_enabled.isChecked())
