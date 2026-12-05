"""
Aurora voice orb for AURA's "Orb studio" home screen.

Three concentric discs (dim ring, tinted ring, bright core) with a soft glow. The orb shows what AURA
is doing, so the window rarely needs status text:

  * IDLE          slow breathing, teal
  * LISTENING     rings ripple outwards and the core grows with your voice (mic dBFS)
  * PROCESSING    soft violet, a segmented ring turns slowly around the core
  * SPEAKING      the core pulses with a voice-like rhythm, light teal
  * RECONNECTING  amber, three dots circle the orb
  * ERROR         red, slow pulse

Colours glide between states instead of jumping. The animation timer stops while the widget is hidden.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from controllers.push_to_talk import AssistantState
from ui.theme import (
    QCOLOR_ACCENT, QCOLOR_ACCENT_LIGHT, QCOLOR_ACCENT_MID, QCOLOR_ACCENT_TINT, QCOLOR_ACCENT_TINT_DIM,
    QCOLOR_ERROR, QCOLOR_THINKING, QCOLOR_THINKING_TINT, QCOLOR_WARM,
)

TICK_MS = 30
_TICK_S = TICK_MS / 1000.0

# (outer ring, middle ring, core, accent stroke) per state
_PALETTES = {
    "IDLE": (QCOLOR_ACCENT_TINT_DIM, QCOLOR_ACCENT_TINT, QCOLOR_ACCENT, QCOLOR_ACCENT),
    "LISTENING": (QCOLOR_ACCENT_TINT_DIM, QCOLOR_ACCENT_TINT, QCOLOR_ACCENT, QCOLOR_ACCENT),
    "PROCESSING": (QColor(20, 17, 38), QCOLOR_THINKING_TINT, QCOLOR_THINKING, QCOLOR_THINKING),
    "SPEAKING": (QCOLOR_ACCENT_TINT_DIM, QCOLOR_ACCENT_TINT, QCOLOR_ACCENT_LIGHT, QCOLOR_ACCENT_MID),
    "RECONNECTING": (QColor(38, 27, 13), QColor(74, 46, 18), QCOLOR_WARM, QCOLOR_WARM),
    "ERROR": (QColor(40, 15, 18), QColor(82, 27, 31), QCOLOR_ERROR, QCOLOR_ERROR),
}


def _mix(a: QColor, b: QColor, t: float, alpha: int | None = None) -> QColor:
    t = max(0.0, min(1.0, t))
    c = QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )
    c.setAlpha(a.alpha() if alpha is None else alpha)
    return c


def _alpha(c: QColor, a: float) -> QColor:
    out = QColor(c)
    out.setAlpha(max(0, min(255, int(a))))
    return out


class VoiceOrbWidget(QWidget):
    """Centred animated orb; the hosting card handles clicks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(96, 96)

        self._state: AssistantState = AssistantState.IDLE
        self._phase: float = 0.0          # seconds since start, wraps
        self._target_amp: float = 0.0
        self._smoothed_amp: float = 0.0
        self._hover: float = 0.0
        self._hover_target: float = 0.0
        self._state_mix: float = 1.0      # 0 -> 1 after a state change, drives the colour glide
        self._from_colors = _PALETTES["IDLE"]
        self._colors = list(_PALETTES["IDLE"])

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_animation_tick)
        self._timer.start(TICK_MS)

    # ------------------------------------------------------------------ public API
    def set_state(self, state: AssistantState):
        """Switch the animation to a new assistant state."""
        if state != self._state:
            self._from_colors = tuple(QColor(c) for c in self._colors)
            self._state_mix = 0.0
        self._state = state
        if state != AssistantState.LISTENING:
            self._target_amp = 0.0
            self._smoothed_amp = 0.0
        self.update()

    def set_mic_level(self, dbfs: float):
        """Feed the live microphone level (dBFS) while listening."""
        if self._state == AssistantState.LISTENING:
            self._target_amp = max(0.0, min(1.0, (dbfs + 55.0) / 45.0))
        else:
            self._target_amp = 0.0

    def set_hover(self, hovered: bool):
        """Brighten the orb a little while the pointer is over its card."""
        self._hover_target = 1.0 if hovered else 0.0

    # ------------------------------------------------------------------ animation
    def _state_key(self) -> str:
        name = getattr(self._state, "name", str(self._state))
        return name if name in _PALETTES else "ERROR"

    def _on_animation_tick(self):
        self._phase += _TICK_S
        if self._phase > 3600.0:
            self._phase = 0.0

        rate = 0.45 if self._target_amp > self._smoothed_amp else 0.15
        self._smoothed_amp += (self._target_amp - self._smoothed_amp) * rate
        self._hover += (self._hover_target - self._hover) * 0.2

        if self._state_mix < 1.0:
            self._state_mix = min(1.0, self._state_mix + 0.09)
        target = _PALETTES[self._state_key()]
        ease = 1.0 - (1.0 - self._state_mix) ** 2
        self._colors = [_mix(a, b, ease, 255) for a, b in zip(self._from_colors, target)]
        self.update()

    def _voice(self) -> float:
        """A speech-like 0..1 envelope for the speaking pulse."""
        t = self._phase
        v = 0.55 * abs(math.sin(t * 5.3)) + 0.3 * abs(math.sin(t * 8.9 + 1.2)) + 0.15 * abs(math.sin(t * 2.1))
        return max(0.0, min(1.0, v))

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        base = min(w, h) / 2.0
        R = base * 0.70                      # outer disc
        outer_c, mid_c, core_c, stroke_c = self._colors
        key = self._state_key()
        t = self._phase
        amp = self._smoothed_amp
        hov = self._hover

        breath = 0.5 + 0.5 * math.sin(t * (2 * math.pi / 3.2))
        scale = 1.0
        core_f = 0.40
        glow = 0.55 + 0.25 * hov
        if key == "IDLE":
            scale = 1.0 + 0.035 * breath
            glow += 0.15 * breath
        elif key == "LISTENING":
            lvl = max(0.12, amp)
            scale = 1.0 + 0.05 * lvl
            core_f = 0.42 + 0.10 * lvl
            glow = 0.8 + 0.5 * lvl
        elif key == "PROCESSING":
            core_f = 0.38 + 0.02 * math.sin(t * 3.0)
            glow = 0.6
        elif key == "SPEAKING":
            v = self._voice()
            scale = 1.0 + 0.04 * v
            core_f = 0.46 + 0.08 * v
            glow = 0.75 + 0.35 * v
        elif key == "RECONNECTING":
            glow = 0.45
        else:  # error
            glow = 0.4 + 0.2 * breath

        R *= scale

        # 1. soft ambient glow
        halo_r = base * 0.98
        halo = QRadialGradient(cx, cy, halo_r)
        halo.setColorAt(0.0, _alpha(core_c, 70 * glow))
        halo.setColorAt(0.55, _alpha(core_c, 34 * glow))
        halo.setColorAt(1.0, _alpha(core_c, 0))
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # 2. listening ripples (behind the discs)
        if key == "LISTENING":
            p.setBrush(Qt.NoBrush)
            for k in range(3):
                frac = (t * 0.75 + k / 3.0) % 1.0
                r = R * (1.0 + 0.36 * frac)
                a = (1.0 - frac) * (90 + 150 * amp)
                p.setPen(QPen(_alpha(stroke_c, a), 1.6))
                p.drawEllipse(QPointF(cx, cy), r, r)
            p.setPen(Qt.NoPen)

        # 3. outer and middle discs
        p.setBrush(outer_c)
        p.drawEllipse(QPointF(cx, cy), R, R)
        p.setBrush(mid_c)
        mid_r = R * 0.71
        p.drawEllipse(QPointF(cx, cy), mid_r, mid_r)

        # 4. state ring around the outer disc
        ring_r = R + max(2.5, base * 0.035)
        if key == "LISTENING":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_alpha(stroke_c, 200 + 55 * amp), 2.0 + 1.5 * amp))
            p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)
        elif key == "SPEAKING":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_alpha(stroke_c, 230), 2.0))
            p.drawEllipse(QPointF(cx, cy), R - 1.0, R - 1.0)
        elif key == "PROCESSING":
            p.setBrush(Qt.NoBrush)
            rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
            pen = QPen(_alpha(stroke_c, 230), 2.2, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            start = -int((t * 110.0) % 360.0 * 16)
            for k in range(6):
                p.drawArc(rect, start + k * 60 * 16, 34 * 16)
        elif key == "RECONNECTING":
            p.setBrush(stroke_c)
            for k in range(3):
                ang = t * 1.6 + k * (2 * math.pi / 3)
                px, py = cx + ring_r * math.cos(ang), cy + ring_r * math.sin(ang)
                p.drawEllipse(QPointF(px, py), 2.6, 2.6)
        p.setPen(Qt.NoPen)

        # 5. bright core with a subtle highlight
        core_r = R * core_f  # 0.40 of the outer disc at rest, like the mock-up (104 / 74 / 42)
        hi = QRadialGradient(cx - core_r * 0.30, cy - core_r * 0.35, core_r * 1.35)
        hi.setColorAt(0.0, _mix(core_c, QColor(255, 255, 255), 0.30 + 0.15 * hov, 255))
        hi.setColorAt(0.65, core_c)
        hi.setColorAt(1.0, _mix(core_c, mid_c, 0.25, 255))
        p.setBrush(QBrush(hi))
        p.drawEllipse(QPointF(cx, cy), core_r, core_r)
        p.end()

    # ------------------------------------------------------------------ lifecycle
    def hideEvent(self, event):
        """Pause the animation while hidden so the idle window costs no CPU."""
        super().hideEvent(event)
        if hasattr(self, "_timer") and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event):
        """Resume the animation when shown."""
        super().showEvent(event)
        if hasattr(self, "_timer") and not self._timer.isActive():
            self._timer.start(TICK_MS)
