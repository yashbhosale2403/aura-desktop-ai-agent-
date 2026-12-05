"""Hybrid mode: which questions stay on this PC, the cloud with an offline fallback,
the three-way switch and its "i" chart, the answer badge, and Settings."""
import threading
import time
from unittest.mock import MagicMock

import pytest

import controllers.push_to_talk as ptt
from ai.hybrid_router import CLOUD, MODE_CHART, OFFLINE, chart_html, route_question
from controllers.push_to_talk import AssistantState, PushToTalkController
from settings.settings_manager import settings_manager


@pytest.fixture
def saved_settings():
    original = {}

    def change(key, value):
        if key not in original:
            original[key] = settings_manager.get(key, None)
        settings_manager.set(key, value, auto_save=False)

    yield change
    for key, value in original.items():
        settings_manager.set(key, value, auto_save=False)


# ---------------------------------------------------------------- routing

@pytest.mark.parametrize("question, kind", [
    ("mute the volume", "pc_command"),
    ("set a timer for 5 minutes", "pc_command"),
    ("open chrome", "pc_command"),
    ("what time is it", "pc_command"),
    ("how much battery is left", "pc_command"),
    ("search youtube for lofi music", "pc_command"),
    ("read my screen", "screen"),
    ("what's on my screen", "screen"),
    ("explain this error", "screen"),
    ("summarize what I copied", "selection"),
    ("translate the selected text", "selection"),
    ("summarize this pdf", "documents"),
    ("25 * 4", "math"),
    ("what is 12 plus 30", "math"),
    ("@offline write a haiku about rain", "explicit"),
])
def test_private_and_pc_work_stays_on_this_pc(question, kind):
    route = route_question(question)
    assert (route.where, route.kind) == (OFFLINE, kind)


@pytest.mark.parametrize("question, kind", [
    ("what's the weather in Pune", "web"),
    ("latest news about India", "web"),
    ("bitcoin price", "web"),
    ("search the web for the best budget laptops", "web"),
    ("write a python function to reverse a list", "general"),
    ("how do I lock my computer", "general"),
    ("explain quantum entanglement simply", "general"),
    ("@cloud what's on my screen", "explicit"),  # asking for the cloud on purpose wins
    ("ask gemini to summarize my notes", "explicit"),
])
def test_web_and_big_questions_go_to_the_cloud(question, kind):
    route = route_question(question)
    assert (route.where, route.kind) == (CLOUD, kind)


def test_empty_question_never_goes_anywhere():
    assert route_question("   ").where == OFFLINE


def test_chart_lists_every_task_and_marks_the_current_mode():
    html = chart_html("hybrid")
    assert "Where each task runs" in html
    for what, *_ in MODE_CHART:
        assert what in html
    assert "Hybrid ✓" in html and "Offline ✓" not in html and "Cloud ✓" not in html
    assert "Offline ✓" in chart_html("local")
    assert "Cloud ✓" in chart_html("cloud")
    # History never leaves the PC, in any mode
    assert ("History", "PC", "PC", "PC") in MODE_CHART


# ---------------------------------------------------------------- the controller

class _Harness:
    def __init__(self, key=True, ready=True, sent=True, offline_answer="Done on this PC."):
        self.mic = MagicMock()
        self.player = MagicMock()
        self.player.is_playing.return_value = False
        self.session = MagicMock()
        self.session.credential_manager.is_api_key_configured.return_value = key
        self.session.is_ready.return_value = ready
        self.session.wait_until_ready.return_value = ready
        self.session.send_text_query.return_value = sent
        self.engine = MagicMock()
        self.engine.process_text_query.return_value = ("q", offline_answer, b"")
        self.engine.transcribe.return_value = ""
        self.states = []
        self.sources = []
        self.answers = []
        self.questions = []
        self.ctrl = PushToTalkController(
            microphone=self.mic,
            audio_player=self.player,
            session_manager=self.session,
            on_state_changed=lambda st, msg: self.states.append((st, msg)),
            chime_player=MagicMock(),
            local_engine_instance=self.engine,
            on_question_transcribed=self.questions.append,
            on_answer_transcribed=self.answers.append,
        )
        self.ctrl.on_answer_source = lambda src, detail: self.sources.append((src, detail))

    def wait(self, condition, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if condition():
                return True
            time.sleep(0.01)
        return condition()


@pytest.fixture
def hybrid(saved_settings, monkeypatch):
    saved_settings("ai.engine_mode", "hybrid")
    import sys
    import history.history_manager  # noqa: F401  (the package re-exports the object by the same name)
    hm_mod = sys.modules["history.history_manager"]
    monkeypatch.setattr(hm_mod.history_manager, "add_entry", MagicMock())
    return _Harness


def test_pc_question_is_answered_here_and_never_sent(hybrid):
    h = hybrid()
    h.ctrl._answer_hybrid("mute the volume", speak=False)
    h.engine.process_text_query.assert_called_once()
    h.session.send_text_query.assert_not_called()
    assert h.sources == [("offline", "pc_command")]
    assert h.answers == ["Done on this PC."]
    assert h.states[-1][0] == AssistantState.IDLE


def test_cloud_question_is_sent_as_text_and_the_reply_cancels_the_fallback(hybrid, monkeypatch):
    monkeypatch.setattr(ptt, "CLOUD_REPLY_TIMEOUT", 0.2)
    h = hybrid()
    h.ctrl._answer_hybrid("latest news about India", speak=False)
    h.session.send_text_query.assert_called_once_with("latest news about India", silent=True)
    assert h.ctrl._hybrid_pending is not None
    h.ctrl.note_cloud_answer_text("Here are today's headlines...")
    assert h.ctrl._hybrid_pending is None
    time.sleep(0.4)  # past the reply timeout: nothing falls back
    h.engine.process_text_query.assert_not_called()
    assert h.sources == [("cloud", "")]


def test_no_key_answers_offline_with_the_badge(hybrid):
    h = hybrid(key=False)
    h.ctrl._answer_hybrid("write a python function to reverse a list", speak=False)
    h.session.send_text_query.assert_not_called()
    h.engine.process_text_query.assert_called_once()
    assert h.sources == [("offline_fallback", "no_key")]
    assert (AssistantState.PROCESSING, "Answering offline...") in h.states


def test_unreachable_cloud_answers_offline(hybrid, monkeypatch):
    monkeypatch.setattr(ptt, "CLOUD_CONNECT_TIMEOUT", 0.01)
    h = hybrid(ready=False)
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    h.session.send_text_query.assert_not_called()
    assert h.sources == [("offline_fallback", "unreachable")]
    h.engine.process_text_query.assert_called_once()


def test_send_that_fails_answers_offline(hybrid):
    h = hybrid(sent=False)
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    assert h.sources == [("offline_fallback", "not_sent")]
    assert h.ctrl._hybrid_pending is None
    h.engine.process_text_query.assert_called_once()


def test_slow_cloud_is_dropped_and_this_pc_answers(hybrid, monkeypatch):
    monkeypatch.setattr(ptt, "CLOUD_REPLY_TIMEOUT", 0.05)
    h = hybrid()
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    assert h.wait(lambda: h.engine.process_text_query.called)
    h.session.cancel_turn.assert_called()
    assert h.sources == [("offline_fallback", "slow")]
    assert h.wait(lambda: h.answers == ["Done on this PC."])
    # A late reply from the cloud changes nothing now
    h.ctrl.note_cloud_answer_text("too late")
    assert h.sources == [("offline_fallback", "slow")]


def test_next_question_tries_the_cloud_again(hybrid, monkeypatch):
    monkeypatch.setattr(ptt, "CLOUD_REPLY_TIMEOUT", 0.05)
    h = hybrid()
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    assert h.wait(lambda: h.engine.process_text_query.called)
    h.ctrl._answer_hybrid("who won the match yesterday", speak=False)
    assert h.session.send_text_query.call_count == 2
    h.ctrl.note_cloud_answer_text("They did.")
    assert h.sources[-1] == ("cloud", "")


def test_connection_error_while_waiting_answers_offline(hybrid):
    h = hybrid()
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    h.ctrl._on_connection_state_changed("ERROR", "socket closed")
    assert h.wait(lambda: h.engine.process_text_query.called)
    assert h.sources == [("offline_fallback", "error")]
    # Hybrid hides the cloud error instead of showing a red state
    assert all(st != AssistantState.ERROR for st, _ in h.states)


def test_dropped_cloud_turn_does_not_end_the_offline_answer(hybrid):
    h = hybrid()
    gate = threading.Event()

    def slow_answer(*_a, **_k):
        gate.wait(2)
        return ("q", "Offline answer.", b"")

    h.engine.process_text_query.side_effect = slow_answer
    worker = threading.Thread(target=h.ctrl._run_offline_answer, args=("hello", False))
    worker.start()
    assert h.wait(lambda: h.ctrl._answering_offline == 1)
    h.ctrl._set_state(AssistantState.PROCESSING, "Answering offline...")
    h.ctrl.on_turn_completed()  # the cancelled cloud turn's echo
    assert h.ctrl.current_state == AssistantState.PROCESSING
    gate.set()
    worker.join(2)
    assert h.answers == ["Offline answer."]


def test_voice_is_turned_into_text_here_first(hybrid):
    h = hybrid()
    h.engine.transcribe.return_value = "set a timer for 5 minutes"
    h.ctrl._process_hybrid_voice_turn(b"\x00" * 3200)
    assert h.questions == ["set a timer for 5 minutes"]
    assert h.sources == [("offline", "pc_command")]
    h.session.send_text_query.assert_not_called()


def test_voice_goes_to_the_cloud_only_when_offline_speech_is_missing(hybrid, monkeypatch):
    h = hybrid()
    h.engine._whisper_model = None
    sent_audio = MagicMock()
    monkeypatch.setattr(h.ctrl, "_send_recorded_audio_to_cloud", sent_audio)
    h.ctrl._process_hybrid_voice_turn(b"\x00" * 3200)
    sent_audio.assert_called_once()
    assert h.sources == [("cloud", "speech")]

    h2 = hybrid(key=False)
    h2.engine._whisper_model = None
    h2.ctrl._process_hybrid_voice_turn(b"\x00" * 3200)
    assert h2.states[-1] == (AssistantState.IDLE, "No speech detected")


def test_stop_cancels_the_waiting_fallback(hybrid, monkeypatch):
    monkeypatch.setattr(ptt, "CLOUD_REPLY_TIMEOUT", 0.1)
    monkeypatch.setattr(ptt, "wasapi_ducker", MagicMock())
    h = hybrid()
    h.ctrl._answer_hybrid("explain quantum entanglement simply", speak=False)
    h.ctrl.emergency_stop()
    time.sleep(0.3)
    h.engine.process_text_query.assert_not_called()


def test_typed_hybrid_question_runs_off_the_ui_thread(hybrid):
    h = hybrid()
    h.ctrl.submit_text_query("open notepad")
    assert h.wait(lambda: h.engine.process_text_query.called)
    assert h.questions == ["open notepad"]
    assert h.states[0] == (AssistantState.PROCESSING, "Thinking...")


# ---------------------------------------------------------------- the switch and the "i"

def test_switch_has_offline_hybrid_cloud(qapp):
    from ui.segmented_switch import SegmentedEngineSwitch
    sw = SegmentedEngineSwitch("hybrid")
    labels = [b.text() for b in (sw.btn_model, sw.btn_hybrid, sw.btn_apikey)]
    assert labels == ["Offline", "Hybrid", "Cloud"]
    assert sw.get_mode() == "hybrid" and sw.btn_hybrid.isChecked()
    assert sw.btn_hybrid.accessibleName() == "Hybrid mode"
    seen = []
    sw.mode_changed.connect(seen.append)
    sw.btn_apikey.click()
    sw.btn_hybrid.click()
    assert seen == ["cloud", "hybrid"]
    sw.set_mode("bogus")
    assert sw.get_mode() == "hybrid"
    # Wide enough that no label is cut off
    assert all(b.width() >= b.fontMetrics().horizontalAdvance(b.text()) for b in (sw.btn_model, sw.btn_hybrid, sw.btn_apikey))


def test_info_button_shows_the_chart_for_the_current_mode(qapp):
    from ui.segmented_switch import ModeInfoButton
    info = ModeInfoButton("local")
    assert info.accessibleName() == "Where each task runs"
    assert "Offline ✓" in info.toolTip()
    info.set_mode("hybrid")
    assert "Hybrid ✓" in info.toolTip()
    assert "Web, news, prices" in info.toolTip()
    assert "Hybrid" in info.accessibleDescription()


def test_header_buttons_never_overlap(qapp, saved_settings):
    """The three-way switch and its "i" fit beside the header buttons at every width,
    with and without the side panel (it steps aside when the header needs the room)."""
    saved_settings("ai.engine_mode", "hybrid")
    from PySide6.QtWidgets import QWidget
    from ui.main_window import MainWindow
    controller = MagicMock(spec=PushToTalkController)
    controller.current_state = AssistantState.IDLE
    controller.status_message = "Ready"
    w = MainWindow(controller)
    try:
        w.resize(960, 620)  # sized before it is first shown, as the app does
        w.show()
        for width in (960, 1100, 1180, 1400):
            w.resize(width, 680)
            for _ in range(10):
                qapp.processEvents()
            bar = w.engine_switch.parentWidget()
            row = sorted((c for c in bar.findChildren(QWidget)
                          if c.parentWidget() is bar and c.isVisible() and c.width() > 0
                          and c.geometry().top() < 60), key=lambda c: c.x())
            assert w.engine_switch in row and w.engine_info_btn in row
            for left, right in zip(row, row[1:]):
                assert left.geometry().right() < right.geometry().left(), (width, left, right)
            assert w.right_rail_panel.isVisible() == (width >= w._rail_min_window_width())
        assert "Hybrid" in w.sidebar_mode_lbl.text()
    finally:
        w.hide()
        w.deleteLater()


def test_greeting_shortens_to_hi_before_cutting_words(qapp):
    from ui.main_window import ElidedLabel
    lbl = ElidedLabel("", min_visible_chars=8)
    lbl.set_options(["Good morning, Sam.", "Hi, Sam."])
    lbl.resize(400, 24)
    assert lbl.shown_text() == "Good morning, Sam."
    lbl.resize(lbl.fontMetrics().horizontalAdvance("Hi, Sam.") + 6, 24)
    assert lbl.shown_text() == "Hi, Sam."
    lbl.resize(10, 24)
    assert lbl.shown_text() == ""
    lbl.setText("Plain")  # a plain setText drops the options
    lbl.resize(400, 24)
    assert lbl.shown_text() == "Plain"


# ---------------------------------------------------------------- where the answer came from

def test_answer_badge_says_where_the_answer_came_from(qapp, saved_settings):
    saved_settings("ai.engine_mode", "hybrid")
    from ui.main_window import MainWindow
    controller = MagicMock(spec=PushToTalkController)
    controller.current_state = AssistantState.IDLE
    controller.status_message = "Ready"
    w = MainWindow(controller)
    try:
        w.show()
        qapp.processEvents()
        badge = w.answer_source_lbl
        w.set_answer_source("offline_fallback", "slow")
        assert badge.isVisible() and badge.text() == "Answered offline"
        assert "next question tries the cloud again" in badge.toolTip()
        w.set_answer_source("cloud", "")
        assert badge.text() == "☁ Gemini"
        w.set_answer_source("offline", "screen")
        assert badge.text() == "🔒 On this PC"
        w.update_state(AssistantState.LISTENING, "Listening...")
        assert not badge.isVisible()  # a new question clears it
        w.set_answer_source("cloud", "")
        w.set_engine_mode("cloud")
        assert not badge.isVisible()  # only Hybrid shows it
    finally:
        w.hide()
        w.deleteLater()


# ---------------------------------------------------------------- Settings, privacy text, tray

def test_settings_hybrid_needs_a_key(qapp, saved_settings):
    saved_settings("ai.engine_mode", "local")
    from ui.settings_window import SettingsDialog
    cred = MagicMock()
    cred.get_api_key.return_value = None
    cred.is_api_key_configured.return_value = False
    dlg = SettingsDialog(shortcut_manager=MagicMock(_shortcut=None), microphone=MagicMock(),
                         audio_player=MagicMock(), credential_manager=cred)
    try:
        dlg.btn_engine_hybrid.click()
        assert settings_manager.get("ai.engine_mode") == "local"
        assert "switch to Hybrid" in dlg.key_status_label.text()

        cred.is_api_key_configured.return_value = True
        dlg.btn_engine_hybrid.click()
        assert settings_manager.get("ai.engine_mode") == "hybrid"
        assert "Hybrid ✓" in dlg.lbl_engine_chart.text()
        assert "Hybrid" in dlg.lbl_engine_status.text()
    finally:
        dlg.deleteLater()


def test_privacy_text_and_tray_name_hybrid(qapp, saved_settings):
    from ui.privacy_status import mic_status, privacy_points
    points = " ".join(privacy_points(engine_mode="hybrid"))
    assert "Hybrid mode" in points and "on this PC" in points and "Google Gemini" in points
    _, detail = mic_status(engine_mode="hybrid")
    assert "Google Gemini" in detail and "this PC" in detail

    saved_settings("ai.engine_mode", "hybrid")
    from ui.tray_quick_panel import _engine_badge_text
    assert _engine_badge_text() == "🔀 Hybrid"
    saved_settings("ai.engine_mode", "local")
    assert _engine_badge_text() == "💻 Offline"
