"""
Screen-reader names and keyboard focus outlines for the whole app.

Two app-wide helpers:

* Names: buttons that show only an icon or an emoji, and inputs with no visible label,
  are read out by Narrator as "button" with nothing else. Where a widget has no
  accessible name of its own, this gives it one from its tooltip (or placeholder),
  and keeps it in step when the tooltip changes. Names set in code always win.

* Focus outline: AURA's stylesheets remove the default focus rectangle, so Tab
  moved focus invisibly. A cyan outline now follows keyboard focus (Tab, Shift+Tab,
  shortcuts) and goes away when the mouse is used, like :focus-visible on the web.
"""
from __future__ import annotations

import logging
import re

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QLabel,
    QLayout,
    QLineEdit,
    QToolButton,
    QWidget,
)

try:
    from shiboken6 import isValid as _is_valid
except Exception:  # pragma: no cover - shiboken6 ships with PySide6
    def _is_valid(obj) -> bool:
        return obj is not None

logger = logging.getLogger(__name__)

FOCUS_RING_COLOR = "#5EEAD4"
_AUTO_NAME_PROP = "_aura_auto_name"
_KEYBOARD_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)
_TAG_RE = re.compile(r"<[^>]+>")
_PAREN_RE = re.compile(r"\s*\([^)]*\)")


def name_from_tooltip(tooltip: str) -> str:
    """A short spoken name from a tooltip: no markup, no "(Ctrl+K)" style extras."""
    text = _TAG_RE.sub(" ", tooltip or "")
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = text.splitlines()[0] if text.strip() else ""
    text = _PAREN_RE.sub("", text)
    text = " ".join(text.split()).strip(" .·:-—")
    return text[:80]


# Buttons drawn with a single symbol instead of a word
_SYMBOL_NAMES = {
    "✕": "Close", "✖": "Close", "×": "Close", "x": "Close",
    "—": "Minimize", "–": "Minimize", "_": "Minimize",
    "⚙": "Settings", "⚙️": "Settings", "🗑": "Delete", "🗑️": "Delete",
    "📋": "Copy", "🔊": "Read aloud", "⏹": "Stop", "■": "Stop", "▶": "Play",
    "＋": "Add", "+": "Add", "?": "Help", "ⓘ": "About", "ℹ": "About",
}


def _has_words(text: str) -> bool:
    return any(ch.isalpha() for ch in (text or ""))


def _label_text(label: QLabel) -> str:
    return name_from_tooltip(label.text()).rstrip(":").strip()


def _layout_holding(layout: QLayout, widget: QWidget):
    """(layout, index) of the layout under `layout` that directly holds `widget`."""
    idx = layout.indexOf(widget)
    if idx >= 0:
        return layout, idx
    for i in range(layout.count()):
        child = layout.itemAt(i).layout()
        if child is not None:
            found = _layout_holding(child, widget)
            if found:
                return found
    return None


def _label_before(widget: QWidget, layout: QLayout | None, idx: int) -> str:
    for j in range(idx - 1, -1, -1):
        item = layout.itemAt(j)
        w = item.widget() if item is not None else None
        if isinstance(w, QLabel) and not w.isHidden() and _has_words(w.text()):
            return _label_text(w)
        if w is not None:
            return ""  # another control sits in between
    return ""


def label_for(widget: QWidget) -> str:
    """The visible label written next to (or just above) a control, if any."""
    parent = widget.parentWidget()
    if parent is None or parent.layout() is None:
        return ""
    found = _layout_holding(parent.layout(), widget)
    if not found:
        return ""
    layout, idx = found
    text = _label_before(widget, layout, idx)
    if text:
        return text
    # A label on the line above: look before this row in the outer layout
    outer = _layout_holding(parent.layout(), layout) if layout is not parent.layout() else None
    if outer:
        return _label_before(widget, *outer)
    return ""


def _wanted_name(widget: QWidget) -> str:
    """The name to give a widget that has none, or "" when it needs none."""
    if isinstance(widget, QAbstractButton):
        text = widget.text().replace("&", "").strip()
        if _has_words(text) and text.lower() != "x":
            return ""  # Qt already reads the button's own text
        if isinstance(widget, QToolButton) and isinstance(widget.parentWidget(), QLineEdit) and not widget.toolTip():
            return "Clear text"  # the little x inside a search box
        return name_from_tooltip(widget.toolTip()) or _SYMBOL_NAMES.get(text, "")
    if isinstance(widget, (QComboBox, QAbstractSlider, QAbstractSpinBox)):
        return name_from_tooltip(widget.toolTip()) or label_for(widget)
    if isinstance(widget, QLineEdit):
        return (name_from_tooltip(widget.toolTip()) or label_for(widget)
                or name_from_tooltip(widget.placeholderText()))
    return ""


def ensure_accessible_name(widget: QWidget) -> None:
    """Fill in a missing name. A name set in code is never replaced."""
    try:
        current = widget.accessibleName()
        auto = widget.property(_AUTO_NAME_PROP)
        if current and current != auto:
            return  # set on purpose
        wanted = _wanted_name(widget)
        if wanted and wanted != current:
            widget.setProperty(_AUTO_NAME_PROP, wanted)
            widget.setAccessibleName(wanted)
        elif not wanted and auto and current == auto:
            widget.setProperty(_AUTO_NAME_PROP, None)
            widget.setAccessibleName("")
    except RuntimeError:
        pass  # widget being destroyed


class FocusRing(QWidget):
    """A cyan outline drawn just outside the widget that has keyboard focus."""

    MARGIN = 3

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("AuraFocusRing")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.target: QWidget | None = None
        self.hide()

    def follow(self, target: QWidget) -> None:
        self.target = target
        self.reposition()

    def reposition(self) -> None:
        target = self.target
        parent = self.parentWidget()
        if target is None or parent is None or not _is_valid(target) or not target.isVisible():
            self.hide()
            return
        top_left = target.mapTo(parent, target.rect().topLeft())
        m = self.MARGIN
        inner = QRect(top_left, target.size())
        rect = inner.adjusted(-m, -m, m, m)
        if not parent.rect().contains(rect):
            rect = inner.intersected(parent.rect())  # no room outside: draw on the edge instead
        if rect.width() < 6 or rect.height() < 6:
            self.hide()
            return
        self.setGeometry(rect)
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(FOCUS_RING_COLOR), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)


class _AccessibilityFilter(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ring: FocusRing | None = None

    # ------------------------------------------------------------------ focus outline
    def _ring_for(self, target: QWidget) -> FocusRing | None:
        parent = target.parentWidget()
        if parent is None:
            return None  # a window itself: Windows draws its own frame
        ring = self.ring
        if ring is None or not _is_valid(ring):
            ring = self.ring = FocusRing(parent)
        elif ring.parentWidget() is not parent:
            ring.setParent(parent)
        return ring

    def show_ring(self, target: QWidget) -> None:
        ring = self._ring_for(target)
        if ring is not None:
            ring.follow(target)

    def hide_ring(self) -> None:
        ring = self.ring
        if ring is not None and _is_valid(ring):
            ring.target = None
            ring.hide()

    def _ring_target(self):
        ring = self.ring
        if ring is None or not _is_valid(ring):
            return None
        return ring.target

    # ------------------------------------------------------------------ events
    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.Type.Polish, QEvent.Type.ToolTipChange):
            if isinstance(obj, (QAbstractButton, QComboBox, QLineEdit, QAbstractSlider, QAbstractSpinBox)):
                ensure_accessible_name(obj)
        elif et == QEvent.Type.FocusIn:
            if isinstance(obj, QWidget) and not isinstance(obj, FocusRing):
                if event.reason() in _KEYBOARD_REASONS:
                    try:
                        self.show_ring(obj)
                    except RuntimeError:
                        pass
                else:
                    self.hide_ring()
        elif et == QEvent.Type.FocusOut:
            if obj is self._ring_target():
                self.hide_ring()
        elif et in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show):
            if obj is self._ring_target():
                self.ring.reposition()
        elif et == QEvent.Type.Hide:
            if obj is self._ring_target():
                self.ring.hide()
        elif et == QEvent.Type.MouseButtonPress:
            self.hide_ring()  # back to the mouse: outline only for the keyboard
        return False


def install_accessibility(app) -> _AccessibilityFilter:
    """Name unnamed controls and show a keyboard focus outline across the app."""
    existing = getattr(app, "_aura_a11y_filter", None)
    if existing is not None:
        return existing
    a11y = _AccessibilityFilter(app)
    app.installEventFilter(a11y)
    app._aura_a11y_filter = a11y  # keep it alive
    for widget in app.allWidgets():  # anything built before this ran
        if isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QAbstractSlider, QAbstractSpinBox)):
            ensure_accessible_name(widget)
    logger.debug("Accessibility helpers installed")
    return a11y
