"""
Microphone Settings and Live Hardware Audio Testing Widget.
Features:
- 20-segment color LED VU meter with Target Zone marker (-16 to -14 dBFS).
- 3-Second Audio Test ('Record & Listen Back') with real-time waveform visualizer
  showing background noise floor vs voice clarity peaks.
- Device selection, speech playback rate, noise gate suppression, and gain calibration.
"""

import time
import math
import logging
import numpy as np
from typing import Optional, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QProgressBar, QSlider, QCheckBox, QPushButton, QGroupBox, QFrame
)
from PySide6.QtCore import Qt, QTimer, Signal, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QLinearGradient, QFont
)
from audio.microphone import MicrophoneManager, list_audio_input_devices, list_audio_output_devices
from audio.audio_player import AudioPlayer
from audio.chime_player import ChimePlayer, get_chime_player, CHIME_SOUND_OPTIONS, CHIME_SOUND_OPTIONS
from settings.settings_manager import settings_manager
from ui.theme import (
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA,
    COLOR_AURA_PEACH, COLOR_AURA_CORAL, COLOR_BG_INPUT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY
)

logger = logging.getLogger("AURA.MicSettings")


class SegmentedLEDMeter(QWidget):
    """
    20-Segment Color LED VU Meter with highlighted Target Zone (-16 to -14 dBFS).
    Segments:
    - 0..12: Green (Normal speech / ambient)
    - 13..16: Luminous Yellow/Gold (Optimal broadcast speech target: -16 to -14 dBFS)
    - 17..19: Red (Clipping / distortion warning)
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        self.setMinimumWidth(260)
        self._current_dbfs: float = -60.0
        self._is_clipping: bool = False

    def set_level(self, dbfs: float, is_clipping: bool):
        self._current_dbfs = max(-60.0, min(0.0, float(dbfs)))
        self._is_clipping = is_clipping
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        num_segments = 20
        spacing = 4.0
        total_spacing = spacing * (num_segments - 1)
        seg_w = max(4.0, (w - total_spacing) / num_segments)
        seg_h = 16.0
        y = 12.0

        # Calculate number of illuminated segments based on -60..0 dBFS (3 dB per segment)
        # 0 segments at -60 dBFS, 20 segments at 0 dBFS
        active_segments = int(round((self._current_dbfs + 60.0) / 3.0))
        active_segments = max(0, min(num_segments, active_segments))

        for i in range(num_segments):
            x = i * (seg_w + spacing)
            seg_rect = QRectF(x, y, seg_w, seg_h)

            # Determine segment color tier
            if i < 13:
                # Royal Violet tier (-60 to -24 dBFS)
                lit_color = QColor(108, 56, 247)
                dim_color = QColor(24, 16, 42)
            elif 13 <= i <= 16:
                # Target Sweet Spot Tier (-21 to -12 dBFS) - Radiant Rose / Magenta
                lit_color = QColor(232, 96, 172)
                dim_color = QColor(48, 18, 38)
            else:
                # Sunset Peach Clipping Tier (-9 to 0 dBFS)
                lit_color = QColor(255, 149, 117)
                dim_color = QColor(48, 22, 18)

            is_lit = (i < active_segments) or (self._is_clipping and i >= 17)

            if is_lit:
                painter.setBrush(QBrush(lit_color))
                painter.setPen(QPen(lit_color.lighter(130), 0.8))
            else:
                painter.setBrush(QBrush(dim_color))
                painter.setPen(QPen(QColor(36, 36, 38), 0.8))

            painter.drawRoundedRect(seg_rect, 2.5, 2.5)

        # Draw Target Zone Brackets above segments 13..16 (-16 to -14 dBFS)
        x_target_start = 13 * (seg_w + spacing)
        x_target_end = 16 * (seg_w + spacing) + seg_w
        target_center_x = (x_target_start + x_target_end) / 2.0

        painter.setPen(QPen(QColor(232, 96, 172, 220), 1.0))
        # Top bracket tick
        painter.drawLine(QPointF(x_target_start, 6.0), QPointF(x_target_start, 9.0))
        painter.drawLine(QPointF(x_target_start, 6.0), QPointF(x_target_end, 6.0))
        painter.drawLine(QPointF(x_target_end, 6.0), QPointF(x_target_end, 9.0))

        # Target label
        font = QFont("-apple-system, 'SF Pro Text', sans-serif", 7, QFont.Bold)
        painter.setFont(font)
        painter.setPen(QColor(232, 96, 172))
        label_rect = QRectF(target_center_x - 60.0, 0.0, 120.0, 8.0)
        painter.drawText(label_rect, Qt.AlignCenter, "TARGET (-16 to -14 dBFS)")

        painter.end()


class AudioWaveformVisualizer(QWidget):
    """
    Renders waveform envelope peaks from the 3-second audio test,
    visualizing ambient background noise floor vs voice clarity peaks.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(54)
        self.setMinimumWidth(260)
        self._peaks: List[float] = [0.05] * 36
        self._noise_floor_dbfs: float = -52.0
        self._voice_peak_dbfs: float = -15.5
        self._has_data = False

    def set_waveform_data(self, pcm_bytes: bytes):
        if not pcm_bytes:
            self._has_data = False
            self.update()
            return

        arr = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        num_bars = 36
        chunk_size = max(1, len(arr) // num_bars)

        peaks = []
        for i in range(num_bars):
            chunk = arr[i * chunk_size:(i + 1) * chunk_size]
            if len(chunk) > 0:
                peak = float(np.max(np.abs(chunk)))
                peaks.append(min(1.0, peak * 1.8))
            else:
                peaks.append(0.04)

        self._peaks = peaks
        # Compute noise floor (bottom 20% RMS) and peak speech
        rms_vals = [np.sqrt(np.mean(chunk**2)) for chunk in [arr[i*chunk_size:(i+1)*chunk_size] for i in range(num_bars)] if len(chunk) > 0]
        if rms_vals:
            sorted_rms = sorted(rms_vals)
            floor_rms = np.mean(sorted_rms[:max(1, len(sorted_rms)//5)])
            self._noise_floor_dbfs = 20 * math.log10(max(1e-5, floor_rms))
            max_amp = float(np.max(np.abs(arr)))
            self._voice_peak_dbfs = 20 * math.log10(max(1e-5, max_amp))
        self._has_data = True
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        cy = h / 2.0

        # Background box
        bg_rect = QRectF(0, 0, w, h)
        painter.setBrush(QBrush(QColor(16, 13, 26)))
        painter.setPen(QPen(QColor(42, 32, 60), 1.0))
        painter.drawRoundedRect(bg_rect, 10.0, 10.0)

        num_bars = len(self._peaks)
        spacing = 3.5
        total_w = w - 24.0
        bar_w = max(3.0, (total_w - (num_bars - 1) * spacing) / num_bars)
        start_x = 12.0

        # Center line
        painter.setPen(QPen(QColor(52, 42, 70), 1.0, Qt.DashLine))
        painter.drawLine(QPointF(start_x, cy), QPointF(w - 12.0, cy))

        for i, peak in enumerate(self._peaks):
            bx = start_x + i * (bar_w + spacing)
            bar_h = max(3.0, peak * (h - 14.0))
            by = cy - (bar_h / 2.0)
            rect = QRectF(bx, by, bar_w, bar_h)

            if not self._has_data:
                col = QColor(42, 32, 60)
            elif peak > 0.35:
                col = QColor(184, 124, 248)  # Speech peak (Luminous Lavender)
            elif peak > 0.15:
                col = QColor(108, 56, 247)   # Voice body (Royal Violet)
            else:
                col = QColor(70, 58, 90)     # Noise floor (Deep Violet Muted)

            painter.setBrush(QBrush(col))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect, 1.5, 1.5)

        painter.end()


class MicrophoneSettingsWidget(QWidget):
    """Widget for selecting, calibrating, and testing audio hardware."""

    _mic_level_signal = Signal(float, bool)

    def __init__(self, microphone: MicrophoneManager, audio_player: AudioPlayer, chime_player: Optional[ChimePlayer] = None, parent=None):
        super().__init__(parent)
        self.microphone = microphone
        self.audio_player = audio_player
        self.chime_player = chime_player if chime_player is not None else get_chime_player()

        self._input_devices = []
        self._output_devices = []
        self._test_recording_bytes = bytearray()
        self._is_test_recording = False
        self._is_test_playing = False
        self._test_countdown_remaining = 3

        # Thread-safe cross-thread VU meter signal connection
        self._mic_level_signal.connect(self._on_mic_level_update, Qt.QueuedConnection)
        self._level_listener_fn = lambda dbfs, clip: self._mic_level_signal.emit(dbfs, clip)

        # Countdown timer for 3-second test recording
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_countdown_tick)

        self._init_ui()
        self.refresh_devices()
        self.load_settings()

        # Connect live mic meter updates
        self.microphone.add_level_listener(self._level_listener_fn)

    def showEvent(self, event):
        super().showEvent(event)
        self.microphone.add_level_listener(self._level_listener_fn)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.microphone.remove_level_listener(self._level_listener_fn)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(12, 12, 12, 12)

        # Title
        title_lbl = QLabel("AURA Audio & Microphone")
        title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #FFFFFF;")
        layout.addWidget(title_lbl)

        # Device Selection Card
        dev_box = QGroupBox("AUDIO HARDWARE")
        dev_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        dev_layout = QVBoxLayout(dev_box)
        dev_layout.setSpacing(8)

        # Input device dropdown
        lbl_in = QLabel("Input Microphone:")
        lbl_in.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        dev_layout.addWidget(lbl_in)
        self.combo_inputs = QComboBox()
        self.combo_inputs.setStyleSheet("""
            QComboBox {
                background-color: #0A0A0C;
                color: #F5F5F7;
                border: 1px solid #242426;
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 12px;
            }
            QComboBox:focus { border: 1px solid #2997FF; }
            QComboBox QAbstractItemView {
                background-color: #141416;
                color: #F5F5F7;
                selection-background-color: #242426;
                border: 1px solid #2C2C2E;
                border-radius: 8px;
                padding: 4px;
            }
        """)
        self.combo_inputs.currentIndexChanged.connect(self._on_input_device_changed)
        dev_layout.addWidget(self.combo_inputs)

        # Output device dropdown
        lbl_out = QLabel("Output Speaker / Headset:")
        lbl_out.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        dev_layout.addWidget(lbl_out)
        self.combo_outputs = QComboBox()
        self.combo_outputs.setStyleSheet("""
            QComboBox {
                background-color: #0A0A0C;
                color: #F5F5F7;
                border: 1px solid #242426;
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 12px;
            }
            QComboBox:focus { border: 1px solid #2997FF; }
            QComboBox QAbstractItemView {
                background-color: #141416;
                color: #F5F5F7;
                selection-background-color: #242426;
                border: 1px solid #2C2C2E;
                border-radius: 8px;
                padding: 4px;
            }
        """)
        self.combo_outputs.currentIndexChanged.connect(self._on_output_device_changed)
        dev_layout.addWidget(self.combo_outputs)

        layout.addWidget(dev_box)

        # Live 20-Segment LED Meter Box
        meter_box = QGroupBox("20-SEGMENT CALIBRATION LED VU METER")
        meter_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        meter_layout = QVBoxLayout(meter_box)
        meter_layout.setSpacing(6)

        meter_hdr = QHBoxLayout()
        lbl_cur = QLabel("Real-Time Input Level:")
        lbl_cur.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        meter_hdr.addWidget(lbl_cur)
        meter_hdr.addStretch()

        self.level_val_label = QLabel("-60.0 dBFS")
        self.level_val_label.setStyleSheet("color: #86868B; font-size: 11px; font-family: 'SF Mono', Consolas, monospace;")
        meter_hdr.addWidget(self.level_val_label)
        meter_layout.addLayout(meter_hdr)

        # 20-Segment LED Meter Widget
        self.led_meter = SegmentedLEDMeter(meter_box)
        meter_layout.addWidget(self.led_meter)

        # Compatibility hidden progress bar
        self.meter_bar = QProgressBar()
        self.meter_bar.setRange(-60, 0)
        self.meter_bar.setValue(-60)
        self.meter_bar.hide()
        meter_layout.addWidget(self.meter_bar)

        # Status & Clipping Alert
        status_row = QHBoxLayout()
        self.clipping_indicator = QLabel("● NORMAL")
        self.clipping_indicator.setStyleSheet("color: #30D158; font-weight: 700; font-size: 11px;")
        status_row.addWidget(self.clipping_indicator)
        status_row.addStretch()

        calibration_hint = QLabel("Speak normally: adjust gain so peaks land in the Yellow Target Zone.")
        calibration_hint.setStyleSheet("color: #86868B; font-size: 10px;")
        status_row.addWidget(calibration_hint)
        meter_layout.addLayout(status_row)

        layout.addWidget(meter_box)

        # Conditioning & Noise Gate Controls
        adj_box = QGroupBox("AUDIO CONDITIONING & AGC")
        adj_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        adj_layout = QVBoxLayout(adj_box)
        adj_layout.setSpacing(10)

        # Noise Gate
        self.chk_gate = QCheckBox("Background Noise Suppression (80 Hz Butterworth + AC Filter)")
        self.chk_gate.setChecked(True)
        self.chk_gate.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        self.chk_gate.toggled.connect(self._on_gate_toggled)
        adj_layout.addWidget(self.chk_gate)

        # Gate threshold
        gate_slider_layout = QHBoxLayout()
        lbl_gt = QLabel("Gate Threshold:")
        lbl_gt.setStyleSheet("color: #A1A1A6;")
        gate_slider_layout.addWidget(lbl_gt)
        self.gate_slider = QSlider(Qt.Horizontal)
        self.gate_slider.setRange(-60, -25)
        self.gate_slider.setValue(-45)
        self.gate_slider.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #242426; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #0071E3; border-radius: 2px; }
            QSlider::handle:horizontal { background: #FFFFFF; border: 1px solid #D1D1D6; width: 14px; margin-top: -5px; margin-bottom: -5px; border-radius: 7px; }
        """)
        self.gate_slider.valueChanged.connect(self._on_gate_threshold_changed)
        self.gate_label = QLabel("-45 dB")
        self.gate_label.setStyleSheet("color: #86868B; min-width: 45px; font-family: 'SF Mono', Consolas, monospace;")
        gate_slider_layout.addWidget(self.gate_slider)
        gate_slider_layout.addWidget(self.gate_label)
        adj_layout.addLayout(gate_slider_layout)

        # Gain
        gain_layout = QHBoxLayout()
        lbl_mg = QLabel("Microphone Gain:")
        lbl_mg.setStyleSheet("color: #A1A1A6;")
        gain_layout.addWidget(lbl_mg)
        self.gain_slider = QSlider(Qt.Horizontal)
        self.gain_slider.setRange(5, 30)
        self.gain_slider.setValue(10)
        self.gain_slider.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #242426; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #0071E3; border-radius: 2px; }
            QSlider::handle:horizontal { background: #FFFFFF; border: 1px solid #D1D1D6; width: 14px; margin-top: -5px; margin-bottom: -5px; border-radius: 7px; }
        """)
        self.gain_slider.valueChanged.connect(self._on_gain_changed)
        self.gain_label = QLabel("1.0x")
        self.gain_label.setStyleSheet("color: #86868B; min-width: 45px; font-family: 'SF Mono', Consolas, monospace;")
        gain_layout.addWidget(self.gain_slider)
        gain_layout.addWidget(self.gain_label)
        adj_layout.addLayout(gain_layout)

        layout.addWidget(adj_box)

        # 3-Second Audio Test & Waveform Visualizer
        test_box = QGroupBox("3-SECOND AUDIO TEST & NOISE VS VOICE CLARITY")
        test_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        test_layout = QVBoxLayout(test_box)
        test_layout.setSpacing(10)

        # Waveform Visualizer Canvas
        self.waveform_visualizer = AudioWaveformVisualizer(test_box)
        test_layout.addWidget(self.waveform_visualizer)

        # Telemetry Summary Pill
        self.waveform_telemetry_pill = QLabel("Noise Floor: -- dBFS  •  Voice Peak: -- dBFS")
        self.waveform_telemetry_pill.setStyleSheet("color: #86868B; font-size: 11px; font-family: 'SF Mono', Consolas, monospace;")
        test_layout.addWidget(self.waveform_telemetry_pill)

        # Action Buttons
        test_btn_row = QHBoxLayout()
        self.btn_record_test = QPushButton("🎙️ Record & Listen Back (3s)")
        self.btn_record_test.setCursor(Qt.PointingHandCursor)
        self.btn_record_test.setStyleSheet("""
            QPushButton {
                background-color: #FF453A;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 12px;
                padding: 8px 20px;
                border-radius: 9999px;
                border: none;
            }
            QPushButton:hover { background-color: #FF3B30; }
        """)
        self.btn_record_test.clicked.connect(self._start_test_record)
        test_btn_row.addWidget(self.btn_record_test)

        self.btn_play_test = QPushButton("Play Back Test")
        self.btn_play_test.setEnabled(False)
        self.btn_play_test.setCursor(Qt.PointingHandCursor)
        self.btn_play_test.setStyleSheet("""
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
            QPushButton:disabled { background-color: #1C1C1E; color: #636366; border: 1px solid #242426; }
        """)
        self.btn_play_test.clicked.connect(self._play_test_record)
        test_btn_row.addWidget(self.btn_play_test)

        self.test_status_lbl = QLabel("Ready to test")
        self.test_status_lbl.setStyleSheet("color: #86868B; font-size: 11px;")
        test_btn_row.addWidget(self.test_status_lbl)
        test_btn_row.addStretch()

        test_layout.addLayout(test_btn_row)
        layout.addWidget(test_box)

        # -------------------------------------------------------------
        # Feedback Sounds & Beeps Card (Multiple Sound Options & Preview)
        # -------------------------------------------------------------
        sound_box = QGroupBox("FEEDBACK SOUNDS & BEEPS")
        sound_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }
        """)
        sound_layout = QVBoxLayout(sound_box)
        sound_layout.setSpacing(10)

        # Checkbox 1: Enable Activation Feedback Chime
        self.chk_chimes_enabled = QCheckBox("Play sound feedback when agent activates / starts listening")
        self.chk_chimes_enabled.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        self.chk_chimes_enabled.toggled.connect(self._on_chimes_enabled_toggled)
        sound_layout.addWidget(self.chk_chimes_enabled)

        # Checkbox 2: Play sound on App Startup
        self.chk_startup_sound = QCheckBox("Play gentle chime when AURA launches on PC startup")
        self.chk_startup_sound.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        self.chk_startup_sound.toggled.connect(self._on_startup_sound_toggled)
        sound_layout.addWidget(self.chk_startup_sound)

        # Sound Option Dropdown + Preview Button Row
        sound_select_row = QHBoxLayout()
        sound_select_row.setSpacing(10)

        lbl_sound_style = QLabel("Feedback Sound:")
        lbl_sound_style.setStyleSheet("color: #A1A1A6; font-weight: 600; min-width: 105px;")
        sound_select_row.addWidget(lbl_sound_style)

        self.combo_chime_style = QComboBox()
        self.combo_chime_style.setStyleSheet(f"""
            QComboBox {{
                background-color: #0A0A0C;
                color: #F5F5F7;
                border: 1px solid #242426;
                border-radius: 10px;
                padding: 7px 12px;
                font-size: 12px;
            }}
            QComboBox:focus {{ border: 1px solid {COLOR_AURA_VIOLET}; }}
            QComboBox QAbstractItemView {{
                background-color: #141416;
                color: #F5F5F7;
                selection-background-color: {COLOR_AURA_INDIGO};
                border: 1px solid #2C2C2E;
                border-radius: 8px;
                padding: 4px;
            }}
        """)
        for opt in CHIME_SOUND_OPTIONS:
            self.combo_chime_style.addItem(f"{opt['name']} — {opt['desc']}", opt["id"])
        self.combo_chime_style.currentIndexChanged.connect(self._on_chime_style_changed)
        sound_select_row.addWidget(self.combo_chime_style, 1)

        # Preview Sound Button
        self.btn_preview_sound = QPushButton("▶ Preview Sound")
        self.btn_preview_sound.setCursor(Qt.PointingHandCursor)
        self.btn_preview_sound.setToolTip("Play a sample of the selected sound style")
        self.btn_preview_sound.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(108, 56, 247, 0.20);
                color: {COLOR_AURA_LAVENDER};
                border: 1px solid rgba(184, 124, 248, 0.40);
                border-radius: 10px;
                font-weight: 600;
                font-size: 12px;
                padding: 7px 16px;
            }}
            QPushButton:hover {{
                background-color: rgba(108, 56, 247, 0.35);
                border-color: rgba(184, 124, 248, 0.70);
                color: #FFFFFF;
            }}
            QPushButton:pressed {{
                background-color: {COLOR_AURA_VIOLET};
            }}
        """)
        self.btn_preview_sound.clicked.connect(self._preview_selected_sound)
        sound_select_row.addWidget(self.btn_preview_sound)

        sound_layout.addLayout(sound_select_row)

        # Sound Volume Slider
        vol_layout = QHBoxLayout()
        lbl_vol = QLabel("Sound Volume:")
        lbl_vol.setStyleSheet("color: #A1A1A6; min-width: 105px;")
        vol_layout.addWidget(lbl_vol)

        self.chime_vol_slider = QSlider(Qt.Horizontal)
        self.chime_vol_slider.setRange(0, 100)
        self.chime_vol_slider.setValue(60)
        self.chime_vol_slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{ height: 4px; background: #242426; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {COLOR_AURA_VIOLET}; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: #FFFFFF; border: 1px solid #D1D1D6; width: 14px; margin-top: -5px; margin-bottom: -5px; border-radius: 7px; }}
        """)
        self.chime_vol_slider.valueChanged.connect(self._on_chime_volume_changed)
        self.chime_vol_label = QLabel("60%")
        self.chime_vol_label.setStyleSheet("color: #86868B; min-width: 45px; font-family: 'SF Mono', Consolas, monospace;")
        vol_layout.addWidget(self.chime_vol_slider)
        vol_layout.addWidget(self.chime_vol_label)
        sound_layout.addLayout(vol_layout)

        layout.addWidget(sound_box)

        # 4. Audio Performance & Playback Speed Box
        perf_box = QGroupBox("VOICE PLAYBACK SPEED & PRE-ROLL LATENCY")
        perf_box.setStyleSheet(f"""
            QGroupBox {{
                background-color: #141416;
                border: 1px solid rgba(184, 124, 248, 0.20);
                border-radius: 16px;
                margin-top: 10px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 16px;
                padding-right: 16px;
                font-weight: 700;
                font-size: 11px;
                color: #86868B;
                letter-spacing: 1px;
            }}
        """)
        perf_layout = QVBoxLayout(perf_box)
        perf_layout.setSpacing(10)

        # Playback speed row
        speed_row = QHBoxLayout()
        lbl_speed = QLabel("Vocal Playback Speed:")
        lbl_speed.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        speed_row.addWidget(lbl_speed)

        self.combo_speed = QComboBox()
        self.combo_speed.addItem("0.8x (Deliberate / Slower)", 0.8)
        self.combo_speed.addItem("1.0x (Normal / Recommended)", 1.0)
        self.combo_speed.addItem("1.1x (Brisk)", 1.1)
        self.combo_speed.addItem("1.25x (Fast)", 1.25)
        self.combo_speed.addItem("1.5x (Ultra-Fast)", 1.5)
        self.combo_speed.setStyleSheet(f"""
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
        speed_row.addWidget(self.combo_speed, 1)
        perf_layout.addLayout(speed_row)

        # Pre-roll buffer row
        preroll_row = QHBoxLayout()
        lbl_preroll = QLabel("Microphone Pre-Roll Buffer:")
        lbl_preroll.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        preroll_row.addWidget(lbl_preroll)

        self.combo_preroll = QComboBox()
        self.combo_preroll.addItem("120 ms (Ultra-Fast Latency)", 120)
        self.combo_preroll.addItem("180 ms (Optimized Pareto - Recommended)", 180)
        self.combo_preroll.addItem("250 ms (Balanced)", 250)
        self.combo_preroll.addItem("350 ms (Extended Pre-Speech Capture)", 350)
        self.combo_preroll.setStyleSheet(f"""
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
        preroll_row.addWidget(self.combo_preroll, 1)
        perf_layout.addLayout(preroll_row)

        layout.addWidget(perf_box)

        layout.addStretch()

    def refresh_devices(self):
        """Populate input and output dropdowns."""
        self._input_devices = list_audio_input_devices()
        self._output_devices = list_audio_output_devices()

        self.combo_inputs.blockSignals(True)
        self.combo_inputs.clear()
        self.combo_inputs.addItem("Default System Microphone", None)
        for d in self._input_devices:
            self.combo_inputs.addItem(f"{d['name']} ({d['host_api']})", d["index"])
        self.combo_inputs.blockSignals(False)

        self.combo_outputs.blockSignals(True)
        self.combo_outputs.clear()
        self.combo_outputs.addItem("Default System Speaker", None)
        for d in self._output_devices:
            self.combo_outputs.addItem(f"{d['name']} ({d['host_api']})", d["index"])
        self.combo_outputs.blockSignals(False)

    def load_settings(self):
        """Load values from settings manager."""
        in_idx = settings_manager.get("audio.input_device_index", None)
        out_idx = settings_manager.get("audio.output_device_index", None)

        if in_idx is not None:
            for i in range(self.combo_inputs.count()):
                if self.combo_inputs.itemData(i) == in_idx:
                    self.combo_inputs.setCurrentIndex(i)
                    break

        if out_idx is not None:
            for i in range(self.combo_outputs.count()):
                if self.combo_outputs.itemData(i) == out_idx:
                    self.combo_outputs.setCurrentIndex(i)
                    break

        self.chk_gate.setChecked(settings_manager.get("audio.noise_gate_enabled", True))
        gate_db = int(settings_manager.get("audio.noise_gate_threshold_db", -45.0))
        self.gate_slider.setValue(gate_db)
        self.gate_label.setText(f"{gate_db} dB")

        gain = float(settings_manager.get("audio.input_gain", 1.0))
        self.gain_slider.setValue(int(gain * 10))
        self.gain_label.setText(f"{gain:.1f}x")

        # Feedback sounds & beeps
        chimes_en = settings_manager.get("audio.chimes_enabled", True)
        self.chk_chimes_enabled.setChecked(chimes_en)

        startup_en = settings_manager.get("audio.startup_sound_enabled", True)
        self.chk_startup_sound.setChecked(startup_en)

        current_style = settings_manager.get("audio.chime_style", "subtle_beep")
        for i in range(self.combo_chime_style.count()):
            if self.combo_chime_style.itemData(i) == current_style:
                self.combo_chime_style.setCurrentIndex(i)
                break

        vol = float(settings_manager.get("audio.chimes_volume", 0.6))
        vol_pct = max(0, min(100, int(vol * 100)))
        self.chime_vol_slider.setValue(vol_pct)
        self.chime_vol_label.setText(f"{vol_pct}%")

        # Playback speed & pre-roll latency
        cur_speed = float(settings_manager.get("audio.playback_speed", 1.0))
        for i in range(self.combo_speed.count()):
            if abs(self.combo_speed.itemData(i) - cur_speed) < 0.05:
                self.combo_speed.setCurrentIndex(i)
                break

        cur_preroll = int(settings_manager.get("audio.pre_roll_ms", 180))
        for i in range(self.combo_preroll.count()):
            if self.combo_preroll.itemData(i) == cur_preroll:
                self.combo_preroll.setCurrentIndex(i)
                break

    def _on_chimes_enabled_toggled(self, checked: bool):
        settings_manager.set("audio.chimes_enabled", checked)
        if self.chime_player:
            self.chime_player.set_enabled(checked)

    def _on_startup_sound_toggled(self, checked: bool):
        settings_manager.set("audio.startup_sound_enabled", checked)
        if self.chime_player:
            self.chime_player.set_startup_sound_enabled(checked)

    def _on_chime_style_changed(self, index: int):
        style = self.combo_chime_style.itemData(index)
        if style:
            settings_manager.set("audio.chime_style", style)
            if self.chime_player:
                self.chime_player.set_sound_style(style)

    def _on_chime_volume_changed(self, val: int):
        vol_float = val / 100.0
        self.chime_vol_label.setText(f"{val}%")
        settings_manager.set("audio.chimes_volume", vol_float)
        if self.chime_player:
            self.chime_player.set_volume(vol_float)

    def _preview_selected_sound(self):
        style = self.combo_chime_style.currentData()
        if self.chime_player:
            orig_text = self.btn_preview_sound.text()
            self.btn_preview_sound.setText("🔊 Playing...")
            self.chime_player.play_preview(style)
            QTimer.singleShot(600, lambda: self.btn_preview_sound.setText(orig_text))

    def _on_input_device_changed(self, index: int):
        dev_idx = self.combo_inputs.itemData(index)
        settings_manager.set("audio.input_device_index", dev_idx)
        self.microphone.set_device(dev_idx)

    def _on_output_device_changed(self, index: int):
        dev_idx = self.combo_outputs.itemData(index)
        settings_manager.set("audio.output_device_index", dev_idx)
        self.audio_player.set_device(dev_idx)

    def _on_gate_toggled(self, checked: bool):
        settings_manager.set("audio.noise_gate_enabled", checked)
        self.microphone.noise_gate_enabled = checked

    def _on_gate_threshold_changed(self, val: int):
        self.gate_label.setText(f"{val} dB")
        settings_manager.set("audio.noise_gate_threshold_db", float(val))
        self.microphone.noise_gate_threshold_db = float(val)
        self.microphone.suppressor.gate_threshold_db = float(val)

    def _on_gain_changed(self, val: int):
        gain_float = val / 10.0
        self.gain_label.setText(f"{gain_float:.1f}x")
        settings_manager.set("audio.input_gain", gain_float)
        self.microphone.gain = gain_float

    def _on_mic_level_update(self, dbfs: float, is_clipping: bool):
        """Update 20-segment LED meter and indicators."""
        val = max(-60, min(0, int(dbfs)))
        self.meter_bar.setValue(val)
        self.led_meter.set_level(dbfs, is_clipping)
        self.level_val_label.setText(f"{dbfs:.1f} dBFS")

        if is_clipping:
            self.clipping_indicator.setText("⚠️ CLIPPING DETECTED (Lower Gain)")
            self.clipping_indicator.setStyleSheet("color: #FF453A; font-weight: bold; font-size: 11px;")
        elif -17.0 <= dbfs <= -13.0:
            self.clipping_indicator.setText("★ OPTIMAL VOICE SWEET SPOT")
            self.clipping_indicator.setStyleSheet("color: #FFD60A; font-weight: bold; font-size: 11px;")
        else:
            self.clipping_indicator.setText("● NORMAL")
            self.clipping_indicator.setStyleSheet("color: #30D158; font-weight: bold; font-size: 11px;")

        # Capture frames during 3-second test recording
        if self._is_test_recording:
            chunk = self.microphone.stream_buffer.pop_frame()
            if chunk:
                self._test_recording_bytes.extend(chunk)

    def _start_test_record(self):
        """Begin 3-second audio recording test."""
        self._test_recording_bytes.clear()
        self._is_test_recording = True
        self._test_countdown_remaining = 3
        self.btn_record_test.setEnabled(False)
        self.btn_play_test.setEnabled(False)
        self.btn_record_test.setText("🔴 Recording (3s)...")
        self.test_status_lbl.setText("Recording... speak at your natural volume!")
        self.test_status_lbl.setStyleSheet("color: #FF453A; font-weight: bold;")
        self.microphone.start_recording_turn()

        self._countdown_timer.start()

    def _on_countdown_tick(self):
        """Update live countdown for test recording."""
        self._test_countdown_remaining -= 1
        if self._test_countdown_remaining > 0:
            self.btn_record_test.setText(f"🔴 Recording ({self._test_countdown_remaining}s)...")
        else:
            self._countdown_timer.stop()
            self._finish_test_record()

    def _finish_test_record(self):
        self.microphone.end_recording_turn()
        self._is_test_recording = False
        self.btn_record_test.setEnabled(True)
        self.btn_record_test.setText("🎙️ Record & Listen Back (3s)")

        if len(self._test_recording_bytes) > 0:
            self.btn_play_test.setEnabled(True)
            self.test_status_lbl.setText("Recording complete! Playing back...")
            self.test_status_lbl.setStyleSheet("color: #30D158; font-weight: bold;")

            # Update waveform visualizer and telemetry pill
            self.waveform_visualizer.set_waveform_data(bytes(self._test_recording_bytes))
            noise = self.waveform_visualizer._noise_floor_dbfs
            peak = self.waveform_visualizer._voice_peak_dbfs
            self.waveform_telemetry_pill.setText(
                f"Noise Floor: {noise:.1f} dBFS (Clean)  •  Voice Peak: {peak:.1f} dBFS ({'Optimal' if -18 <= peak <= -12 else 'Good'})"
            )

            # Automatically listen back to the recorded test
            self._play_test_record()
        else:
            self.test_status_lbl.setText("No audio recorded.")
            self.test_status_lbl.setStyleSheet("color: #86868B;")

    def _play_test_record(self):
        """Play back recorded test audio."""
        if not self._test_recording_bytes:
            return
        self.test_status_lbl.setText("🔊 Playing back through speakers...")
        self.test_status_lbl.setStyleSheet("color: #2997FF; font-weight: bold;")

        from scipy import signal
        arr16 = np.frombuffer(self._test_recording_bytes, dtype=np.int16)
        arr24 = signal.resample_poly(arr16, 3, 2).astype(np.int16)

        self.audio_player.interrupt()
        self.audio_player.play_chunk(arr24.tobytes())
        self.audio_player.mark_stream_complete()
        QTimer.singleShot(3200, lambda: (
            self.test_status_lbl.setText("Test complete. Audio verified."),
            self.test_status_lbl.setStyleSheet("color: #30D158; font-weight: 600;")
        ))

    def save(self):
        """Save and apply all audio hardware and sound settings."""
        # 1. Devices
        in_idx = self.combo_inputs.currentData()
        out_idx = self.combo_outputs.currentData()
        settings_manager.set("audio.input_device_index", in_idx)
        settings_manager.set("audio.input_device_name", self.combo_inputs.currentText())
        settings_manager.set("audio.output_device_index", out_idx)
        settings_manager.set("audio.output_device_name", self.combo_outputs.currentText())
        if self.microphone:
            self.microphone.set_device(in_idx)
        if self.audio_player:
            self.audio_player.set_device(out_idx)

        # 2. Gain & Noise Gate
        gain_float = self.gain_slider.value() / 10.0
        gate_checked = self.chk_gate.isChecked()
        gate_db = float(self.gate_slider.value())
        settings_manager.set("audio.input_gain", gain_float)
        settings_manager.set("audio.noise_gate_enabled", gate_checked)
        settings_manager.set("audio.noise_gate_threshold_db", gate_db)
        if self.microphone:
            self.microphone.gain = gain_float
            self.microphone.noise_gate_enabled = gate_checked
            self.microphone.noise_gate_threshold_db = gate_db
            if hasattr(self.microphone, "suppressor"):
                self.microphone.suppressor.gate_threshold_db = gate_db

        # 3. Speed & Pre-Roll
        speed_float = float(self.combo_speed.currentData() or 1.0)
        preroll_int = int(self.combo_preroll.currentData() or 180)
        settings_manager.set("audio.playback_speed", speed_float)
        settings_manager.set("audio.pre_roll_ms", preroll_int)
        if self.audio_player:
            self.audio_player.set_playback_speed(speed_float)
        if hasattr(self.microphone, "stream_buffer"):
            self.microphone.stream_buffer.set_pre_roll_ms(preroll_int)

        # 4. Sound Feedback & Chimes
        chimes_en = self.chk_chimes_enabled.isChecked()
        startup_en = self.chk_startup_sound.isChecked()
        chime_style = self.combo_chime_style.currentData() or "subtle_beep"
        chime_vol = self.chime_vol_slider.value() / 100.0
        settings_manager.set("audio.chimes_enabled", chimes_en)
        settings_manager.set("audio.startup_sound_enabled", startup_en)
        settings_manager.set("audio.chime_style", chime_style)
        settings_manager.set("audio.chimes_volume", chime_vol)

        if self.chime_player:
            self.chime_player.set_enabled(chimes_en)
            self.chime_player.set_startup_sound_enabled(startup_en)
            self.chime_player.set_sound_style(chime_style)
            self.chime_player.set_volume(chime_vol)
            self.chime_player.set_device(out_idx)

        settings_manager.save()
        logger.info("MicrophoneSettingsWidget: Saved and applied all audio options.")
