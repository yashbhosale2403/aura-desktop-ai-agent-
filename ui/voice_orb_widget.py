"""
Glowing Cyan-to-Violet Voice Ring & Symmetric Waveform Widget for AURA Voice Intelligence.
Features:
- Luminous outer & inner ring halo in Cyan (#22D3EE) -> Electric Blue (#6366F1) -> Violet/Magenta (#D946EF).
- Crisp central microphone vector glyph inside the orb.
- Wide symmetric multi-bar frequency waveform extending left and right across the hero canvas.
- State-specific motion:
  * IDLE: Gentle harmonic cyan-violet wave ripple + breathing ring glow.
  * LISTENING: Real-time amplitude-reactive spectrum bars responding smoothly to mic dBFS.
  * PROCESSING: Neon traveling energy pulse + orbiting cyan/magenta spark nodes around the ring.
  * SPEAKING: Rhythmic high-energy equalizer bars synchronized with vocal cadence.
  * RECONNECTING: Orbiting amber-cyan status dots.
"""

import math
from PySide6.QtWidgets import QWidget, QSizePolicy
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QRadialGradient,
    QLinearGradient, QPainterPath
)
from controllers.push_to_talk import AssistantState
from ui.theme import (
    QCOLOR_CYAN, QCOLOR_BLUE, QCOLOR_VIOLET, QCOLOR_LAVENDER,
    QCOLOR_MAGENTA, QCOLOR_PEACH
)


class VoiceOrbWidget(QWidget):
    """Wide glowing neon ring + symmetric spectrum waveform canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumSize(360, 118)
        self.setFixedHeight(118)

        self._state: AssistantState = AssistantState.IDLE
        self._phase: float = 0.0
        self._target_amp: float = 0.0
        self._smoothed_amp: float = 0.0

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_animation_tick)
        self._timer.start(30)

    def set_state(self, state: AssistantState):
        """Update active visual animation mode."""
        self._state = state
        if state != AssistantState.LISTENING:
            self._target_amp = 0.0
            self._smoothed_amp = 0.0
        self.update()

    def set_mic_level(self, dbfs: float):
        """Update real-time microphone decibels for dynamic wave reactivity."""
        if self._state == AssistantState.LISTENING:
            normalized = max(0.0, min(1.0, (dbfs + 55.0) / 45.0))
            self._target_amp = normalized
        else:
            self._target_amp = 0.0

    def _on_animation_tick(self):
        self._phase += 0.075
        if self._phase > 2 * math.pi * 100:
            self._phase = 0.0

        if self._target_amp > self._smoothed_amp:
            self._smoothed_amp += (self._target_amp - self._smoothed_amp) * 0.45
        else:
            self._smoothed_amp += (self._target_amp - self._smoothed_amp) * 0.15

        self.update()

    @staticmethod
    def _lerp_color(c1: QColor, c2: QColor, t: float, alpha: int = 230) -> QColor:
        t = max(0.0, min(1.0, t))
        return QColor(
            int(c1.red() + (c2.red() - c1.red()) * t),
            int(c1.green() + (c2.green() - c1.green()) * t),
            int(c1.blue() + (c2.blue() - c1.blue()) * t),
            alpha,
        )

    def _draw_side_waveforms(
        self,
        painter: QPainter,
        w: float,
        cy: float,
        ring_r: float,
        energy: float,
        left_start: QColor,
        left_end: QColor,
        right_start: QColor,
        right_end: QColor,
        speed_mul: float = 1.0,
    ):
        """Draw symmetric neon vertical spectrum bars flanking both sides of the central ring."""
        gap_from_ring = 14.0
        margin_x = 12.0
        half_span = max(24.0, (w / 2.0) - ring_r - gap_from_ring - margin_x)
        bar_w = 2.6
        step = 6.2
        num_bars = max(6, int(half_span / step))
        max_h = 44.0 * max(0.22, energy)

        cx = w / 2.0
        painter.setPen(Qt.NoPen)

        # Subtle center baseline glow
        line_grad = QLinearGradient(cx - ring_r - half_span, cy, cx + ring_r + half_span, cy)
        line_grad.setColorAt(0.0, QColor(34, 211, 238, 0))
        line_grad.setColorAt(0.28, QColor(34, 211, 238, 85))
        line_grad.setColorAt(0.50, QColor(139, 92, 246, 130))
        line_grad.setColorAt(0.72, QColor(232, 96, 172, 85))
        line_grad.setColorAt(1.0, QColor(232, 96, 172, 0))
        painter.setBrush(QBrush(line_grad))
        painter.drawRect(QRectF(cx - ring_r - half_span, cy - 0.6, (ring_r + half_span) * 2.0, 1.2))

        for i in range(num_bars):
            frac = i / max(1, num_bars - 1)  # 0.0 near orb -> 1.0 outer edge
            # Bell-like taper so mid-bars near orb flare tallest just like Voxis spectrum
            envelope = math.sin(math.pi * (0.14 + 0.78 * (1.0 - frac))) ** 1.15
            wave_a = abs(math.sin(self._phase * 2.1 * speed_mul - i * 0.42))
            wave_b = abs(math.cos(self._phase * 3.3 * speed_mul + i * 0.78))
            amp = 0.18 + 0.82 * (0.58 * wave_a + 0.42 * wave_b)
            bar_h = max(4.0, 5.0 + max_h * envelope * amp)
            alpha = int(105 + 140 * (1.0 - frac * 0.65))

            offset = ring_r + gap_from_ring + i * step
            # Left wing (Cyan -> Electric Blue -> Indigo toward ring)
            lx = (cx - offset) - (bar_w / 2.0)
            lcol = self._lerp_color(left_end, left_start, frac, alpha)
            painter.setBrush(QBrush(lcol))
            painter.drawRoundedRect(QRectF(lx, cy - bar_h / 2.0, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0)

            # Right wing (Violet -> Magenta -> Pink outward)
            rx = (cx + offset) - (bar_w / 2.0)
            rcol = self._lerp_color(right_start, right_end, frac, alpha)
            painter.setBrush(QBrush(rcol))
            painter.drawRoundedRect(QRectF(rx, cy - bar_h / 2.0, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0)

    def _draw_neon_mic_orb(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        ring_r: float,
        c_top_left: QColor,
        c_mid: QColor,
        c_bottom_right: QColor,
        glow_strength: float = 1.0,
        inner_mode: str = "mic",
    ):
        """Draw the glowing gradient circular orb ring with white microphone glyph inside."""
        # 1. Outer ambient radial halo
        halo_r = ring_r * (1.85 + 0.15 * glow_strength)
        halo = QRadialGradient(cx, cy, halo_r)
        halo.setColorAt(0.0, QColor(c_mid.red(), c_mid.green(), c_mid.blue(), int(95 * glow_strength)))
        halo.setColorAt(0.48, QColor(c_top_left.red(), c_top_left.green(), c_top_left.blue(), int(55 * glow_strength)))
        halo.setColorAt(0.75, QColor(c_bottom_right.red(), c_bottom_right.green(), c_bottom_right.blue(), int(32 * glow_strength)))
        halo.setColorAt(1.0, QColor(10, 12, 26, 0))
        painter.setBrush(QBrush(halo))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # 2. Inner dark glass disc
        disc_grad = QRadialGradient(cx, cy - ring_r * 0.25, ring_r * 1.1)
        disc_grad.setColorAt(0.0, QColor(24, 30, 58, 245))
        disc_grad.setColorAt(0.75, QColor(12, 16, 34, 250))
        disc_grad.setColorAt(1.0, QColor(8, 11, 24, 255))
        painter.setBrush(QBrush(disc_grad))
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # 3. Gradient neon outer ring stroke (Cyan -> Indigo -> Violet/Magenta)
        ring_grad = QLinearGradient(cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r)
        ring_grad.setColorAt(0.0, c_top_left)
        ring_grad.setColorAt(0.5, c_mid)
        ring_grad.setColorAt(1.0, c_bottom_right)

        # Soft outer bloom stroke
        bloom_pen = QPen(QBrush(ring_grad), 7.5, Qt.SolidLine, Qt.RoundCap)
        painter.setOpacity(0.28 * min(1.3, glow_strength))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(bloom_pen)
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # Crisp core ring
        painter.setOpacity(1.0)
        core_pen = QPen(QBrush(ring_grad), 3.4, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(core_pen)
        painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # Subtle inner specular rim
        painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        painter.drawEllipse(QPointF(cx, cy), ring_r - 2.6, ring_r - 2.6)

        # 4. Crisp white center glyph
        if inner_mode == "speaking":
            # 5 mini equalizer bars inside the orb during speech
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(245, 247, 255, 240))
            for k in range(5):
                bh = 8.0 + abs(math.sin(self._phase * 4.2 + k * 1.1)) * 18.0
                bx = cx - 12.0 + k * 6.0 - 1.5
                painter.drawRoundedRect(QRectF(bx, cy - bh / 2.0, 3.0, bh), 1.5, 1.5)
            return

        mic_pen = QPen(QColor(245, 248, 255, 245), 2.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(mic_pen)
        painter.setBrush(Qt.NoBrush)
        # Capsule body
        painter.drawRoundedRect(QRectF(cx - 5.2, cy - 13.5, 10.4, 17.0), 5.2, 5.2)
        # Pickup cradle arc
        painter.drawArc(QRectF(cx - 10.0, cy - 5.5, 20.0, 15.0), 180 * 16, 180 * 16)
        # Stem & base
        painter.drawLine(QPointF(cx, cy + 9.5), QPointF(cx, cy + 14.5))
        painter.drawLine(QPointF(cx - 5.5, cy + 14.5), QPointF(cx + 5.5, cy + 14.5))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h / 2.0
        ring_r = 35.0

        if self._state == AssistantState.IDLE:
            breath = math.sin(self._phase * 0.9)
            self._draw_side_waveforms(
                painter, w, cy, ring_r,
                energy=0.45 + 0.08 * breath,
                left_start=QCOLOR_CYAN,
                left_end=QCOLOR_BLUE,
                right_start=QCOLOR_VIOLET,
                right_end=QCOLOR_MAGENTA,
                speed_mul=0.65,
            )
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r + 0.8 * breath,
                QCOLOR_CYAN, QCOLOR_BLUE, QCOLOR_MAGENTA,
                glow_strength=0.9 + 0.15 * breath,
            )

        elif self._state == AssistantState.LISTENING:
            amp = max(0.28, self._smoothed_amp)
            self._draw_side_waveforms(
                painter, w, cy, ring_r,
                energy=0.65 + 0.65 * amp,
                left_start=QCOLOR_CYAN,
                left_end=QCOLOR_PEACH,
                right_start=QCOLOR_MAGENTA,
                right_end=QCOLOR_PEACH,
                speed_mul=1.65,
            )
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r + 2.5 * amp,
                QCOLOR_CYAN, QCOLOR_PEACH, QCOLOR_MAGENTA,
                glow_strength=1.15 + 0.45 * amp,
            )

        elif self._state == AssistantState.PROCESSING:
            pulse = math.sin(self._phase * 2.2)
            self._draw_side_waveforms(
                painter, w, cy, ring_r,
                energy=0.55 + 0.18 * pulse,
                left_start=QCOLOR_CYAN,
                left_end=QCOLOR_VIOLET,
                right_start=QCOLOR_MAGENTA,
                right_end=QCOLOR_CYAN,
                speed_mul=1.35,
            )
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r,
                QCOLOR_MAGENTA, QCOLOR_VIOLET, QCOLOR_CYAN,
                glow_strength=1.1 + 0.2 * pulse,
            )
            # Orbiting processing spark beads
            painter.setPen(Qt.NoPen)
            for idx in range(4):
                ang = (self._phase * 2.6) + idx * (math.pi / 2.0)
                px = cx + (ring_r + 6.0) * math.cos(ang)
                py = cy + (ring_r + 6.0) * math.sin(ang)
                painter.setBrush(QCOLOR_CYAN if idx % 2 == 0 else QCOLOR_MAGENTA)
                painter.drawEllipse(QPointF(px, py), 3.0, 3.0)

        elif self._state == AssistantState.SPEAKING:
            pulse = math.sin(self._phase * 3.0)
            self._draw_side_waveforms(
                painter, w, cy, ring_r,
                energy=0.88 + 0.18 * pulse,
                left_start=QCOLOR_CYAN,
                left_end=QCOLOR_LAVENDER,
                right_start=QCOLOR_VIOLET,
                right_end=QCOLOR_MAGENTA,
                speed_mul=1.8,
            )
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r,
                QCOLOR_CYAN, QCOLOR_LAVENDER, QCOLOR_VIOLET,
                glow_strength=1.2,
                inner_mode="speaking",
            )

        elif self._state == AssistantState.RECONNECTING:
            self._draw_side_waveforms(
                painter, w, cy, ring_r,
                energy=0.30,
                left_start=QCOLOR_CYAN,
                left_end=QCOLOR_PEACH,
                right_start=QCOLOR_PEACH,
                right_end=QCOLOR_VIOLET,
                speed_mul=0.5,
            )
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r,
                QCOLOR_PEACH, QCOLOR_CYAN, QCOLOR_VIOLET,
                glow_strength=0.8,
            )
        else:
            self._draw_neon_mic_orb(
                painter, cx, cy, ring_r,
                QCOLOR_CYAN, QCOLOR_BLUE, QCOLOR_MAGENTA,
                glow_strength=0.75,
            )

        painter.end()

    def hideEvent(self, event):
        """Pause 33 FPS animation timer when widget/window is hidden to eliminate CPU cycles (80/20 Optimization #2)."""
        super().hideEvent(event)
        if hasattr(self, "_timer") and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event):
        """Resume animation timer when widget/window is displayed."""
        super().showEvent(event)
        if hasattr(self, "_timer") and not self._timer.isActive():
            self._timer.start(30)
