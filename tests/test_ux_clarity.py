"""
Tests for the UI/UX clarity pass:
- privacy wording follows the real switches (tray panel and Settings > Privacy)
- Insights charts only show real data
- the header greeting hides instead of overlapping at small widths
- compact mode keeps the answer and offers Stop while AURA is busy
- plain labels (Offline | Cloud, the real shortcut in hints)
- Settings pages fit their width; switch labels wrap
- History counts read naturally; the Conversations page has a proper empty state
- '&' typed by the user is shown on buttons
"""

import time
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from controllers.push_to_talk import AssistantState, PushToTalkController
from settings.settings_manager import settings_manager


@pytest.fixture
def saved_settings():
    """Restore any setting a test changes."""
    original = {}

    def change(key, value):
        if key not in original:
            original[key] = settings_manager.get(key, None)
        settings_manager.set(key, value, auto_save=False)

    yield change
    for key, value in original.items():
        settings_manager.set(key, value, auto_save=False)


def _pump(app, seconds=0.2):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def _main_window(state=AssistantState.IDLE):
    from ui.main_window import MainWindow
    controller = MagicMock(spec=PushToTalkController)
    controller.current_state = state
    controller.status_message = "Ready"
    return MainWindow(controller)


# ---------------------------------------------------------------- privacy wording

def test_mic_status_follows_switches():
    from ui.privacy_status import mic_status

    head, detail = mic_status(strict=True, wake_word=False, engine_mode="cloud")
    assert head == "Mic closed between questions"
    assert "Google Gemini" in detail

    head, detail = mic_status(strict=False, wake_word=True, engine_mode="local")
    assert "Hey AURA" in head
    assert "answered on this PC" in detail

    head, detail = mic_status(strict=False, wake_word=False, engine_mode="cloud", pre_roll_ms=250)
    assert head == "Mic ready between questions"
    assert "250 ms" in detail and "in memory" in detail


def test_privacy_points_follow_switches():
    from ui.privacy_status import privacy_points

    cloud = privacy_points(strict=False, wake_word=False, engine_mode="cloud", retain_transcripts=True)
    assert any(p.startswith("Cloud mode") for p in cloud)
    assert any("saved on this PC" in p for p in cloud)
    assert any("never saved to disk" in p for p in cloud)

    offline = privacy_points(strict=True, wake_word=False, engine_mode="local", retain_transcripts=False)
    assert offline[0].startswith("Microphone: mic closed")
    assert any(p.startswith("Offline mode") for p in offline)
    assert any("not saved" in p for p in offline)
    # "AURA" keeps its capitals when the headline is folded into a sentence
    wake = privacy_points(strict=False, wake_word=True, engine_mode="cloud", retain_transcripts=True)
    assert "Hey AURA" in wake[0]


def test_tray_privacy_text_matches_settings(qapp, saved_settings):
    from ui.tray_quick_panel import TrayQuickPanel

    cred = MagicMock()
    cred.is_api_key_configured.return_value = False
    cred.get_api_key.return_value = None
    controller = MagicMock()
    controller.current_state = AssistantState.IDLE

    saved_settings("privacy.strict_zero_listen_idle", True)
    panel = TrayQuickPanel(controller, cred)
    try:
        panel._refresh_privacy_text()
        assert "Mic closed between questions" in panel.privacy_text.text()
        assert "Strict Privacy Active" not in panel.privacy_text.text()

        saved_settings("privacy.strict_zero_listen_idle", False)
        saved_settings("ai.wake_word_enabled", False)
        panel._refresh_privacy_text()
        assert "Mic ready between questions" in panel.privacy_text.text()
    finally:
        panel.close()


def _settings_dialog():
    from ui.settings_window import SettingsDialog
    from keyboard.shortcut_manager import ShortcutManager
    cred = MagicMock()
    cred.get_api_key.return_value = None
    cred.is_api_key_configured.return_value = False
    return SettingsDialog(shortcut_manager=ShortcutManager(), microphone=MagicMock(),
                          audio_player=MagicMock(), credential_manager=cred)


def test_settings_privacy_text_updates_with_switches(qapp):
    dialog = _settings_dialog()
    try:
        dialog.chk_strict_idle.setChecked(True)
        assert "mic closed between questions" in dialog.privacy_info.text()
        dialog.chk_strict_idle.setChecked(False)
        assert "mic closed between questions" not in dialog.privacy_info.text()

        dialog.chk_retain_transcripts.setChecked(False)
        assert "not saved" in dialog.privacy_info.text()
        dialog.chk_retain_transcripts.setChecked(True)
        assert "saved on this PC" in dialog.privacy_info.text()

        # No key saved: the sidebar badge must not claim one is stored
        assert "No key saved yet" in dialog.vault_badge.text()
    finally:
        dialog.close()


# ---------------------------------------------------------------- Insights use real data

def test_turns_per_day_counts_real_entries():
    from ui.main_window import _turns_per_day

    now = datetime.now()
    entries = [
        {"timestamp": now.isoformat()},
        {"timestamp": now.isoformat()},
        {"timestamp": (now - timedelta(days=2)).isoformat()},
        {"timestamp": (now - timedelta(days=30)).isoformat()},  # outside the window
        {"timestamp": "not a date"},
        {},
    ]
    counts = _turns_per_day(entries, days=7)
    assert len(counts) == 7
    assert counts[-1] == 2      # today
    assert counts[-3] == 1      # two days ago
    assert sum(counts) == 3


def test_sparklines_start_empty_and_take_real_values(qapp):
    from ui.main_window import SparklineWidget
    from diagnostics.performance_monitor import PerformanceMonitor

    spark = SparklineWidget()
    assert spark.values() == []
    spark.set_values([1, 2, 3])
    assert spark.values() == [1.0, 2.0, 3.0]

    monitor = PerformanceMonitor()
    assert monitor.get_recent_latencies() == []
    for keyup, audible in ((1.0, 1.4), (2.0, 2.25)):
        turn = monitor.start_turn()
        turn.t_keyup, turn.t_first_audible = keyup, audible
        monitor.end_turn()
    assert [round(v) for v in monitor.get_recent_latencies()] == [400, 250]

    window = _main_window()
    try:
        # Either still empty or one real count per day for the last week: never made-up numbers
        values = window.spark_turns.values()
        assert len(values) in (0, 7) and all(v == int(v) and v >= 0 for v in values)
    finally:
        window.close()


# ---------------------------------------------------------------- header and compact mode

def test_greeting_hides_instead_of_overlapping(qapp):
    from ui.main_window import ElidedLabel

    lbl = ElidedLabel("Good morning, there", min_visible_chars=8)
    lbl.resize(400, 30)
    assert lbl.shown_text() == "Good morning, there"
    lbl.resize(40, 30)
    assert lbl.shown_text() == ""
    assert lbl.minimumSizeHint().width() == 0


def test_compact_mode_keeps_answer_and_shows_stop_when_busy(qapp):
    window = _main_window()
    try:
        window.toggle_zen_mode()
        assert window._zen_mode is True
        assert window.a_card.isHidden() is False
        assert window.btn_stop_compact.isHidden() is True   # nothing to stop yet

        window.update_state(AssistantState.SPEAKING, "Speaking...")
        assert window.btn_stop_compact.isHidden() is False

        stops = []
        window.emergency_stop_requested.connect(lambda: stops.append(True))
        window.btn_stop_compact.click()
        assert stops

        window.update_state(AssistantState.IDLE, "Ready")
        assert window.btn_stop_compact.isHidden() is True

        window.toggle_zen_mode()
        window.update_state(AssistantState.SPEAKING, "Speaking...")
        # One Stop, by the mic, in both layouts; the side panel no longer has its own
        assert window.btn_stop is window.btn_stop_compact
        assert window.btn_stop.isHidden() is False
        window.update_state(AssistantState.LISTENING, "Listening...")
        assert window.btn_stop.isHidden() is True  # only while thinking or speaking
    finally:
        window.close()


def test_single_status_pill(qapp):
    window = _main_window()
    try:
        assert not hasattr(window, "mic_status_lbl")
        assert not hasattr(window, "telemetry_pill")
        window.update_state(AssistantState.IDLE, "Ready")
        assert window.conn_pill.text().startswith("●")
        assert "(Local)" not in window.conn_pill.text()
    finally:
        window.close()


# ---------------------------------------------------------------- plain labels

def test_engine_switch_says_offline_and_cloud(qapp):
    from ui.segmented_switch import SegmentedEngineSwitch

    switch = SegmentedEngineSwitch(current_mode="cloud")
    assert switch.btn_model.text() == "Offline"
    assert switch.btn_apikey.text() == "Cloud"
    switch.close()


def test_hints_show_the_real_shortcut(qapp, saved_settings):
    from ui.shortcut_label import talk_hint, shortcut_display_name

    saved_settings("shortcut.key_name", "Right Ctrl")
    saved_settings("interaction_mode", "push_to_talk")
    assert shortcut_display_name() == "Right Ctrl"
    assert talk_hint() == "Hold Right Ctrl or click the mic"
    saved_settings("interaction_mode", "toggle")
    assert talk_hint("the button above") == "Press Right Ctrl or click the button above"


def test_quick_tool_buttons_are_spelled_out(qapp):
    from PySide6.QtWidgets import QPushButton

    window = _main_window()
    try:
        texts = {b.text().strip() for b in window.findChildren(QPushButton)}
        # The tools live once, on the Tools page (the side panel no longer repeats them)
        for wanted in ("📸 Save Screenshot", "🌙 Dark Mode", "🔊 Volume Up", "📄 Read Document / PDF"):
            assert wanted in texts, wanted
        assert "Hold" in window.shortcut_hint_lbl.text() and "click the mic" in window.shortcut_hint_lbl.text()
    finally:
        window.close()


# ---------------------------------------------------------------- Settings fit, switches wrap

def test_toggle_switch_label_wraps(qapp):
    from ui.ui_kit import ToggleSwitch

    sw = ToggleSwitch("A rather long switch label that would otherwise force the whole page to be much wider")
    assert sw.minimumSizeHint().width() < sw.sizeHint().width()
    assert sw.hasHeightForWidth()
    assert sw.heightForWidth(200) > sw.heightForWidth(2000)
    assert ToggleSwitch().minimumSizeHint().width() < 60
    sw.close()


def _too_wide(page, width):
    """The innermost widgets whose minimum width is close to or over `width`."""
    from PySide6.QtWidgets import QWidget

    def min_w(w):
        return max(w.minimumSizeHint().width(), w.minimumWidth())

    found = []
    for w in page.findChildren(QWidget):
        if min_w(w) > width - 60 and not any(min_w(c) > width - 60 for c in w.findChildren(QWidget)):
            text = ""
            for attr in ("text", "title", "currentText"):
                try:
                    text = text or str(getattr(w, attr)())
                except Exception:
                    pass
            found.append((min_w(w), type(w).__name__, text[:60]))
    return sorted(found, reverse=True)[:5]


def test_settings_pages_fit_their_width(qapp):
    dialog = _settings_dialog()
    try:
        dialog.show()
        dialog.resize(dialog.minimumWidth(), dialog.height())
        # The longest text the level indicator can show (you're speaking too loudly)
        dialog.tab_audio._on_mic_level_update(-1.0, True)
        _pump(qapp, 0.3)
        for i in range(dialog.tabs.count()):
            dialog.tabs.setCurrentIndex(i)
            _pump(qapp, 0.15)
            scroll = dialog.tabs.widget(i)
            content_min = scroll.widget().minimumSizeHint().width()
            assert content_min <= scroll.viewport().width(), (
                f"page {i} is cut off on the right: {_too_wide(scroll.widget(), scroll.viewport().width())}")
    finally:
        dialog.close()


def test_settings_keeps_the_size_you_give_it(qapp):
    dialog = _settings_dialog()
    try:
        dialog.show()
        _pump(qapp, 0.2)
        dialog.hide()
        dialog.resize(dialog.minimumWidth() + 20, 560)
        dialog.show()
        _pump(qapp, 0.2)
        assert dialog.width() == dialog.minimumWidth() + 20
    finally:
        dialog.close()


# ---------------------------------------------------------------- History and Conversations text

def test_history_counts_are_singular_for_one(qapp):
    from history.history_manager import history_manager
    from ui.history_dialog import HistoryDialog

    history_manager.clear_history()
    history_manager.add_entry("What is the capital of France?", "Paris.")
    dialog = HistoryDialog()
    try:
        dialog.refresh_entries()
        badge = dialog.badge_count.text()
        assert badge.startswith("1 topic") and "1 topics" not in badge, badge
        assert "1 turn" in badge and "1 turns" not in badge
    finally:
        dialog.close()
        history_manager.clear_history()


def _conversation_texts(window):
    from PySide6.QtWidgets import QLabel, QPushButton
    texts = []
    layout = window._conv_list_layout
    for i in range(layout.count()):
        w = layout.itemAt(i).widget()
        if isinstance(w, (QLabel, QPushButton)):
            texts.append(w.text())
    return texts


def test_conversations_empty_state_and_ampersands(qapp):
    from history.history_manager import history_manager

    history_manager.clear_history()
    window = _main_window()
    try:
        window.conv_search_input.setText("")
        window._populate_embedded_conversations()
        texts = _conversation_texts(window)
        assert any(t.startswith("No conversations yet") for t in texts), texts
        assert not any("No matching" in t for t in texts)

        history_manager.add_entry("Rock & roll history?", "It began in the 1950s.")
        window._populate_embedded_conversations()
        texts = _conversation_texts(window)
        # The button shows "Rock & roll": Qt needs '&&' to draw a single '&'
        assert any("Rock && roll" in t for t in texts), texts

        window.conv_search_input.setText("zzz-no-such-thing")
        window._populate_embedded_conversations()
        texts = _conversation_texts(window)
        assert "No conversations match your search." in texts
    finally:
        window.close()
        history_manager.clear_history()
