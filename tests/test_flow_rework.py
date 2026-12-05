"""Flow rework: History undo, the side panel, suggestions in the empty answer, one Stop,
dashboard and Settings in step, and the talk-mode value."""
from unittest.mock import MagicMock

import pytest

from controllers.push_to_talk import AssistantState, PushToTalkController
from history.history_manager import HistoryManager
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


def _main_window(state=AssistantState.IDLE):
    from ui.main_window import MainWindow
    controller = MagicMock(spec=PushToTalkController)
    controller.current_state = state
    controller.status_message = "Ready"
    return MainWindow(controller)


# ---------------------------------------------------------------- History: delete, then Undo

def _history(tmp_path):
    hm = HistoryManager(file_path=tmp_path / "undo_history.json")
    hm.add_entry("What is gravity?", "A force.")
    hm.add_entry("Who found it?", "Newton.")
    hm.start_new_conversation()
    hm.add_entry("What is DNA?", "Genetic code.")
    return hm


def test_remove_and_restore_entries_keep_order(tmp_path):
    hm = _history(tmp_path)
    before = [e["id"] for e in hm.get_entries()]
    target = hm.get_entries()[1]["id"]

    removed = hm.remove_entries(entry_id=target)
    assert len(removed) == 1
    assert target not in [e["id"] for e in hm.get_entries()]

    assert hm.restore_entries(removed) is True
    assert [e["id"] for e in hm.get_entries()] == before
    assert hm.restore_entries(removed) is False  # already back: nothing doubles up

    # Saved to disk too
    reloaded = HistoryManager(file_path=tmp_path / "undo_history.json")
    assert [e["id"] for e in reloaded.get_entries()] == before


def test_delete_entry_and_conversation_still_return_bool(tmp_path):
    hm = _history(tmp_path)
    assert hm.delete_entry("missing") is False
    conv = hm.get_entries()[-1]["conversation_id"]
    assert hm.delete_conversation(conv) is True


def test_history_dialog_offers_undo_after_a_delete(qapp, tmp_path):
    from ui.history_dialog import HistoryDialog

    hm = _history(tmp_path)
    dialog = HistoryDialog(hm=hm)
    try:
        count = len(hm.get_entries())
        target = hm.get_entries()[0]["id"]
        dialog._on_entry_deleted(target)
        assert len(hm.get_entries()) == count - 1
        assert dialog.undo_bar.isHidden() is False
        assert dialog.undo_lbl.text() == "Question deleted"

        dialog.btn_undo.click()
        assert len(hm.get_entries()) == count
        assert dialog.undo_bar.isHidden() is True

        # A whole topic, then the offer runs out
        conv_id = hm.get_entries()[-1]["conversation_id"]
        dialog._on_conversation_deleted(conv_id)
        assert "Topic deleted" in dialog.undo_lbl.text()
        dialog._expire_undo()
        assert dialog.undo_bar.isHidden() is True
        dialog.btn_undo.click()  # nothing left to undo
        assert all(e["conversation_id"] != conv_id for e in hm.get_entries())
    finally:
        dialog.close()


# ---------------------------------------------------------------- Side panel, suggestions, Stop

def test_side_panel_only_on_overview_and_can_be_hidden(qapp, saved_settings):
    saved_settings("ui.right_rail_collapsed", False)
    window = _main_window()
    try:
        assert window.right_rail_panel.isHidden() is False
        window._switch_dashboard_page(1)  # Conversations: the panel would repeat it
        assert window.right_rail_panel.isHidden() is True
        assert window.btn_rail.isHidden() is True
        window._switch_dashboard_page(0)
        assert window.right_rail_panel.isHidden() is False

        window.btn_rail.click()
        assert window.right_rail_panel.isHidden() is True
        assert settings_manager.get("ui.right_rail_collapsed") is True
        assert window.btn_rail.accessibleName() == "Show side panel"
        window.btn_rail.click()
        assert window.right_rail_panel.isHidden() is False
    finally:
        window.close()


def test_side_panel_no_longer_repeats_tools_or_controls(qapp):
    from PySide6.QtWidgets import QPushButton

    window = _main_window()
    try:
        rail_buttons = {b.text().strip() for b in window.right_rail_panel.findChildren(QPushButton)}
        assert not any("Screenshot" in t or "Dark mode" in t for t in rail_buttons)
        assert not any("Stop" in t for t in rail_buttons)
        # Voice and speed moved to the Voices & Models page
        assert window.page_models.isAncestorOf(window.combo_voice)
        assert all(window.page_models.isAncestorOf(b) for b in window._speed_btns.values())
    finally:
        window.close()


def test_suggestions_sit_in_the_empty_answer_and_step_aside(qapp):
    window = _main_window()
    try:
        assert window.a_card.isAncestorOf(window.quick_chips_row)
        assert window.quick_chips_row.isHidden() is False
        assert window.q_card.isHidden() is True          # nothing asked yet
        assert window.btn_copy_answer.isHidden() is True  # nothing to copy yet

        window.set_question_text("What is DNA?")
        window.set_answer_text("Genetic code.")
        assert window.quick_chips_row.isHidden() is True
        assert window.q_card.isHidden() is False
        assert window.btn_copy_answer.isHidden() is False

        window.reset_for_new_topic()
        assert window.quick_chips_row.isHidden() is False
        assert window.q_card.isHidden() is True
    finally:
        window.close()


def test_listening_with_nothing_said_goes_back_to_suggestions(qapp):
    window = _main_window()
    try:
        window.update_state(AssistantState.LISTENING, "Listening...")
        assert window.quick_chips_row.isHidden() is True
        window.update_state(AssistantState.IDLE, "Ready")
        assert window.quick_chips_row.isHidden() is False
        assert window.q_card.isHidden() is True
    finally:
        window.close()


def test_stop_shows_only_while_thinking_or_speaking(qapp):
    window = _main_window()
    try:
        for state, shown in (
            (AssistantState.IDLE, False),
            (AssistantState.LISTENING, False),
            (AssistantState.PROCESSING, True),
            (AssistantState.SPEAKING, True),
            (AssistantState.ERROR, False),
        ):
            window.update_state(state, "")
            assert window.btn_stop.isHidden() is (not shown), state
        assert window.meter_row_widget.isAncestorOf(window.btn_stop)  # by the mic
    finally:
        window.close()


# ---------------------------------------------------------------- Dashboard follows Settings

def test_dashboard_follows_changes_made_elsewhere(qapp, saved_settings):
    saved_settings("audio.chimes_enabled", True)
    saved_settings("interaction_mode", "push_to_talk")
    saved_settings("ai.local_llm_size", "auto")
    window = _main_window()
    try:
        saved_settings("audio.chimes_enabled", False)
        assert window.chk_dash_chimes.isChecked() is False
        saved_settings("interaction_mode", "toggle_to_talk")
        assert window.dash_interaction_combo.currentData() == "toggle_to_talk"
        assert window.shortcut_hint_lbl.text().startswith("Press")
        saved_settings("ai.local_llm_size", "pro")
        assert window.dash_llm_combo.currentData() == "pro"
    finally:
        window.close()


def test_dashboard_talk_mode_uses_the_real_value(qapp, saved_settings):
    saved_settings("interaction_mode", "push_to_talk")
    window = _main_window()
    try:
        idx = window.dash_interaction_combo.findData("toggle_to_talk")
        assert idx >= 0
        assert window.dash_interaction_combo.findData("toggle") == -1
        window.dash_interaction_combo.setCurrentIndex(idx)
        assert settings_manager.get("interaction_mode") == "toggle_to_talk"
    finally:
        window.close()
