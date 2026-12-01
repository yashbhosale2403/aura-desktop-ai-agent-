"""
Fluid 3D Animated Voice Orb Widget for AURA Voice Intelligence.
Inspired by the 3D Fluid 'A' brand artwork:
- Volumetric rounded arch ('A') glyph rendered with 3D gradient shading and specular highlight.
- Layered organic translucent fluid wave lobes in Royal Violet, Radiant Magenta, and Sunset Peach.
- State-specific animations:
  * IDLE: Harmonic breathing ambient glow with undulating fluid lobes.
  * LISTENING: Real-time multi-frequency soundwave ribbons reacting smoothly to microphone decibels.
  * PROCESSING: Cosmic rotating orbital ribbons and glowing starburst in Magenta and Lavender.
  * SPEAKING: Dancing fluid audio visualizer waves synced to speech rhythm in Royal Violet and Lavender.
  * RECONNECTING: Orbiting amber and peach fluid pearls.
- Pass-through mouse events so clicking/holding anywhere triggers Push-to-Talk.
"""

import math
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QRadialGradient,
    QLinearGradient, QPainterPath
)
from controllers.push_to_talk import AssistantState
from ui.theme import (
    QCOLOR_VIOLET, QCOLOR_INDIGO, QCOLOR_LAVENDER, QCOLOR_GLOW,
    QCOLOR_MAGENTA, QCOLOR_PEACH, QCOLOR_CORAL
)


class VoiceOrbWidget(QWidget):
    """Sleek 3D fluid animated voice intelligence orb canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedSize(160, 84)

        self._state: AssistantState = AssistantState.IDLE
        self._phase: float = 0.0
        self._target_amp: float = 0.0
        self._smoothed_amp: float = 0.0

        # Animation timer ~33 FPS for butter-smooth 30ms updates with negligible CPU usage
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
            # Normalize -60..0 dBFS to 0.0..1.0 with noise threshold
            normalized = max(0.0, min(1.0, (dbfs + 55.0) / 45.0))
            self._target_amp = normalized
        else:
            self._target_amp = 0.0

    def _on_animation_tick(self):
        """Advance time phase and smoothly interpolate audio level."""
        self._phase += 0.075
        if self._phase > 2 * math.pi * 100:
            self._phase = 0.0

        # Smooth audio amplitude tracking (fast attack, gentle release)
        if self._target_amp > self._smoothed_amp:
            self._smoothed_amp += (self._target_amp - self._smoothed_amp) * 0.45
        else:
            self._smoothed_amp += (self._target_amp - self._smoothed_amp) * 0.15

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h / 2.0

        if self._state == AssistantState.IDLE:
            self._draw_idle(painter, cx, cy)
        elif self._state == AssistantState.LISTENING:
            self._draw_listening(painter, w, h, cx, cy)
        elif self._state == AssistantState.PROCESSING:
            self._draw_processing(painter, cx, cy)
        elif self._state == AssistantState.SPEAKING:
            self._draw_speaking(painter, cx, cy)
        elif self._state == AssistantState.RECONNECTING:
            self._draw_reconnecting(painter, cx, cy)
        else:
            self._draw_idle(painter, cx, cy)

        painter.end()

    def _draw_fluid_a_glyph(self, painter: QPainter, cx: float, cy: float, scale: float = 1.0, glow_intensity: float = 1.0):
        """
        Draw the iconic 3D rounded arch ('A') glyph with multi-layered
        violet-indigo gradient, 3D ambient shadow, and specular crest sheen.
        """
        painter.save()
        painter.translate(cx, cy)
        # Subtle organic tilt (~-8 deg) matching the artwork
        painter.rotate(-8.0)
        painter.scale(scale, scale)

        # 1. Soft Ambient Drop Shadow underneath the arch
        shadow_path = QPainterPath()
        shadow_path.moveTo(-20.0, 16.0)
        shadow_path.cubicTo(-11.0, -3.0, -7.0, -17.0, 0.0, -17.0)
        shadow_path.cubicTo(7.0, -17.0, 11.0, -3.0, 20.0, 16.0)
        shadow_pen = QPen(QColor(10, 6, 20, int(130 * glow_intensity)), 13.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.save()
        painter.translate(1.5, 3.5)
        painter.setPen(shadow_pen)
        painter.drawPath(shadow_path)
        painter.restore()

        # 2. Outer Luminous Violet Glow
        glow_pen = QPen(QColor(162, 89, 255, int(90 * glow_intensity)), 15.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(glow_pen)
        painter.drawPath(shadow_path)

        # 3. Main 3D Volumetric Arch Body
        arch_path = QPainterPath()
        arch_path.moveTo(-20.0, 15.0)
        arch_path.cubicTo(-11.0, -4.0, -7.0, -17.0, 0.0, -17.0)
        arch_path.cubicTo(7.0, -17.0, 11.0, -4.0, 20.0, 15.0)

        # Gradient from top-crest royal violet to deep indigo legs
        arch_grad = QLinearGradient(-15.0, -20.0, 15.0, 20.0)
        arch_grad.setColorAt(0.0, QColor(140, 85, 255))   # Bright Violet Crest
        arch_grad.setColorAt(0.4, QColor(108, 56, 247))   # Royal Violet Body
        arch_grad.setColorAt(1.0, QColor(75, 28, 215))    # Deep Indigo Feet

        arch_pen = QPen(QBrush(arch_grad), 11.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(arch_pen)
        painter.drawPath(arch_path)

        # 4. Specular 3D Light Highlight along the upper crest
        spec_path = QPainterPath()
        spec_path.moveTo(-10.0, -3.0)
        spec_path.cubicTo(-5.0, -14.0, 0.0, -16.5, 5.0, -14.0)
        spec_pen = QPen(QColor(255, 255, 255, int(150 * glow_intensity)), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(spec_pen)
        painter.drawPath(spec_path)

        painter.restore()

    def _draw_idle(self, painter: QPainter, cx: float, cy: float):
        """Gentle breathing ambient glow with organic fluid petals."""
        breath = math.sin(self._phase * 0.9)
        breath_scale = 1.0 + 0.06 * breath

        # 1. Diffuse Peach/Amber ambient background bloom
        r_bloom = 38.0 + 4.0 * breath
        grad_bloom = QRadialGradient(cx + 8.0, cy - 2.0, r_bloom)
        grad_bloom.setColorAt(0.0, QColor(255, 170, 138, int(65 + 20 * breath)))
        grad_bloom.setColorAt(0.5, QColor(232, 96, 172, int(45 + 15 * breath)))
        grad_bloom.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setBrush(QBrush(grad_bloom))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), r_bloom * 1.3, r_bloom * 0.9)

        # 2. Translucent Fluid Wave Lobes behind the glyph (matching the artwork)
        painter.save()
        painter.translate(cx, cy)
        # Organic slow undulation
        wave_angle = math.sin(self._phase * 0.6) * 4.0
        painter.rotate(wave_angle)

        # Peach lobe (bottom-left)
        path_peach = QPainterPath()
        path_peach.addEllipse(QPointF(-24.0 + 2.0 * breath, 4.0), 22.0 * breath_scale, 16.0 * breath_scale)
        grad_peach = QRadialGradient(-24.0, 4.0, 22.0)
        grad_peach.setColorAt(0.0, QColor(255, 170, 138, int(120 + 30 * breath)))
        grad_peach.setColorAt(0.7, QColor(255, 149, 117, int(60 + 20 * breath)))
        grad_peach.setColorAt(1.0, QColor(255, 149, 117, 0))
        painter.setBrush(QBrush(grad_peach))
        painter.drawPath(path_peach)

        # Magenta/Rose petal (top-right)
        path_rose = QPainterPath()
        path_rose.addEllipse(QPointF(20.0 - 2.0 * breath, -10.0), 26.0 * breath_scale, 20.0 * breath_scale)
        grad_rose = QRadialGradient(20.0, -10.0, 26.0)
        grad_rose.setColorAt(0.0, QColor(232, 96, 172, int(130 + 35 * breath)))
        grad_rose.setColorAt(0.65, QColor(184, 124, 248, int(70 + 20 * breath)))
        grad_rose.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setBrush(QBrush(grad_rose))
        painter.drawPath(path_rose)

        # Lavender top shroud
        path_lav = QPainterPath()
        path_lav.addEllipse(QPointF(2.0, -16.0), 22.0 * breath_scale, 14.0 * breath_scale)
        grad_lav = QRadialGradient(2.0, -16.0, 22.0)
        grad_lav.setColorAt(0.0, QColor(184, 124, 248, int(100 + 30 * breath)))
        grad_lav.setColorAt(1.0, QColor(184, 124, 248, 0))
        painter.setBrush(QBrush(grad_lav))
        painter.drawPath(path_lav)

        painter.restore()

        # 3. Central 3D Fluid 'A' Glyph
        self._draw_fluid_a_glyph(painter, cx, cy, scale=1.0 + 0.03 * breath, glow_intensity=0.85 + 0.15 * breath)

    def _draw_listening(self, painter: QPainter, w: float, h: float, cx: float, cy: float):
        """Dynamic voice-reactive flame bloom with multi-frequency soundwave ribbons."""
        amp = max(0.12, self._smoothed_amp)
        max_y = 24.0 * amp

        # 1. Dynamic Peach-Coral & Magenta energy bloom
        core_r = 22.0 + 16.0 * amp
        grad_glow = QRadialGradient(cx, cy, core_r * 1.8)
        grad_glow.setColorAt(0.0, QColor(255, 149, 117, int(150 + 90 * amp)))
        grad_glow.setColorAt(0.4, QColor(232, 96, 172, int(110 + 70 * amp)))
        grad_glow.setColorAt(0.8, QColor(108, 56, 247, int(50 + 40 * amp)))
        grad_glow.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setBrush(QBrush(grad_glow))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), core_r * 2.0, core_r * 1.3)

        # 2. Multi-frequency harmonic soundwave ribbons
        waves = [
            (QColor(255, 149, 117, 240), 2.8, 0.046, self._phase * 1.9, 1.0),
            (QColor(232, 96, 172, 210), 2.2, 0.058, -self._phase * 1.6 + 1.2, 0.82),
            (QColor(184, 124, 248, 190), 1.8, 0.036, self._phase * 2.3 + 2.5, 0.65),
        ]

        steps = 52
        dx = w / steps
        for col, width, freq, phase_shift, scale in waves:
            painter.setPen(QPen(col, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            path = QPainterPath()
            first = True

            for i in range(steps + 1):
                x = i * dx
                env = math.sin(math.pi * (x / w))
                y = cy + math.sin(x * freq + phase_shift) * (max_y * scale) * env

                if first:
                    path.moveTo(x, y)
                    first = False
                else:
                    path.lineTo(x, y)

            painter.drawPath(path)

        # 3. Scaled 'A' glyph reacting with voice decibels
        glyph_scale = 0.95 + 0.22 * amp
        self._draw_fluid_a_glyph(painter, cx, cy, scale=glyph_scale, glow_intensity=1.0 + 0.5 * amp)

    def _draw_processing(self, painter: QPainter, cx: float, cy: float):
        """Radiant rotating harmonic fluid ribbons in Magenta, Rose, and Lavender."""
        pulse = math.sin(self._phase * 2.2)
        base_r = 24.0 + 4.0 * pulse

        # Central cosmic aura
        grad_halo = QRadialGradient(cx, cy, base_r * 2.0)
        grad_halo.setColorAt(0.0, QColor(232, 96, 172, 160))
        grad_halo.setColorAt(0.45, QColor(162, 89, 255, int(90 + 35 * pulse)))
        grad_halo.setColorAt(0.8, QColor(108, 56, 247, 40))
        grad_halo.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setBrush(QBrush(grad_halo))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), base_r * 2.0, base_r * 1.5)

        # 6 Rotating orbital fluid nodes
        num_points = 6
        rot = self._phase * 1.8
        for i in range(num_points):
            angle = rot + (i * 2.0 * math.pi / num_points)
            dist = 26.0 + 5.0 * math.sin(self._phase * 3.0 + i)
            px = cx + dist * math.cos(angle)
            py = cy + (dist * 0.68) * math.sin(angle)

            pt_r = 3.2 + 1.2 * math.cos(self._phase * 2.5 + i)
            pt_col = QColor(255, 170, 138, 235) if i % 2 == 0 else QColor(232, 96, 172, 240)
            painter.setBrush(QBrush(pt_col))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(px, py), pt_r, pt_r)

        # Fluid 'A' glyph pulsing at center
        self._draw_fluid_a_glyph(painter, cx, cy, scale=1.0 + 0.08 * pulse, glow_intensity=1.1)

    def _draw_speaking(self, painter: QPainter, cx: float, cy: float):
        """Dancing audio visualizer waves synced to speech rhythm in Royal Violet and Lavender."""
        # 1. Violet & Lavender speech aura
        grad_speech = QRadialGradient(cx, cy, 42.0)
        grad_speech.setColorAt(0.0, QColor(108, 56, 247, 120))
        grad_speech.setColorAt(0.6, QColor(184, 124, 248, 50))
        grad_speech.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setBrush(QBrush(grad_speech))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 56.0, 36.0)

        # 2. 7 Dancing fluid soundwave columns
        num_bars = 7
        bar_w = 4.5
        bar_spacing = 9.5
        total_w = (num_bars * bar_w) + ((num_bars - 1) * (bar_spacing - bar_w))
        start_x = cx - (total_w / 2.0)

        for i in range(num_bars):
            harmonic = math.sin(self._phase * 3.4 + i * 0.95)
            harmonic_fast = math.cos(self._phase * 5.0 + i * 1.4)
            norm_h = abs(0.35 * harmonic + 0.65 * harmonic_fast)
            bar_h = 8.0 + norm_h * 26.0

            bx = start_x + (i * bar_spacing)
            by = cy - (bar_h / 2.0)

            grad_bar = QLinearGradient(bx, by, bx, by + bar_h)
            grad_bar.setColorAt(0.0, QColor(255, 170, 138, 230))  # Sunset Peach tip
            grad_bar.setColorAt(0.4, QColor(232, 96, 172, 230))  # Rose Magenta mid
            grad_bar.setColorAt(1.0, QColor(108, 56, 247, 240))  # Royal Violet base

            painter.setBrush(QBrush(grad_bar))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(bx, by, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0)

        # Central 'A' pulsing subtly in background
        speak_pulse = math.sin(self._phase * 4.0)
        self._draw_fluid_a_glyph(painter, cx, cy, scale=0.88 + 0.05 * speak_pulse, glow_intensity=0.8)

    def _draw_reconnecting(self, painter: QPainter, cx: float, cy: float):
        """Orbiting amber and peach fluid pearls."""
        r = 20.0
        num_dots = 5
        painter.setPen(Qt.NoPen)
        for i in range(num_dots):
            angle = (self._phase * 2.5) + (i * 2.0 * math.pi / num_dots)
            dot_x = cx + r * math.cos(angle)
            dot_y = cy + (r * 0.7) * math.sin(angle)
            alpha = int(120 + 130 * ((i + 1) / num_dots))
            painter.setBrush(QBrush(QColor(255, 170, 138, alpha)))
            painter.drawEllipse(QPointF(dot_x, dot_y), 3.2, 3.2)

        self._draw_fluid_a_glyph(painter, cx, cy, scale=0.9, glow_intensity=0.6)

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
