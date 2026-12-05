"""
UI tests for Conversation History Dialog, Main Window history button, New Topic button, and Tray integration.
"""

import pytest
from unittest.mock import MagicMock
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from history.history_manager import HistoryManager
from ui.history_dialog import HistoryDialog, HistoryEntryCard, ConversationTopicCard
from ui.main_window import MainWindow
from ui.tray_manager import TrayManager
from ui.tray_quick_panel import TrayQuickPanel


@pytest.fixture
def temp_history_manager(tmp_path):
    file_path = tmp_path / "ui_test_history.json"
    hm = HistoryManager(file_path=file_path)
    hm.add_entry("What is the speed of light?", "Approximately 300,000 kilometers per second.")
    hm.start_new_conversation()
    hm.add_entry("Who painted the Mona Lisa?", "Leonardo da Vinci.")
    return hm


def test_history_dialog_display_and_search(qapp, temp_history_manager):
    dialog = HistoryDialog(hm=temp_history_manager)

    # Initial count should be 2 turns
    assert "2 turns" in dialog.badge_count.text()
    assert dialog.cards_layout.count() == 2

    # Test search filter for "Mona"
    dialog.search_input.setText("Mona")
    assert "1 matching" in dialog.badge_count.text()
    assert dialog.cards_layout.count() == 1

    # Search filter with 0 matches
    dialog.search_input.setText("NonExistentTerm12345")
    assert dialog.cards_layout.count() == 0
    assert not dialog.empty_widget.isHidden()

    # Clear search
    dialog.search_input.setText("")
    assert dialog.cards_layout.count() == 2
    assert dialog.empty_widget.isHidden()

    dialog.close()


def test_history_entry_card_copy(qapp, temp_history_manager):
    entries = temp_history_manager.get_entries()
    card = HistoryEntryCard(entries[0])

    assert "Mona Lisa" in card.question_text
    assert "Leonardo" in card.answer_text

    # Trigger copy
    card.btn_copy.click()
    qapp.processEvents()
    assert card.btn_copy.text() == "✓ Copied!"


def test_main_window_history_button(qapp):
    controller_mock = MagicMock()
    controller_mock.current_state = "IDLE"
    controller_mock.status_message = "Ready"

    window = MainWindow(controller_mock)
    assert hasattr(window, "btn_history")

    history_signal_fired = False
    def on_history():
        nonlocal history_signal_fired
        history_signal_fired = True

    window.open_history_requested.connect(on_history)
    window.btn_history.click()
    assert history_signal_fired is True
    window.close()


def test_tray_and_quick_panel_history_integration(qapp):
    tray = TrayManager()
    assert hasattr(tray, "history_requested")

    controller_mock = MagicMock()
    cred_mock = MagicMock()
    cred_mock.is_api_key_configured.return_value = True
    cred_mock.get_api_key.return_value = "AIzaSyTest"
    cred_mock.mask_key.return_value = "AIzaSy..."

    quick_panel = TrayQuickPanel(controller_mock, cred_mock)
    assert hasattr(quick_panel, "open_history_requested")

    signal_received = False
    def on_quick_history():
        nonlocal signal_received
        signal_received = True

    quick_panel.open_history_requested.connect(on_quick_history)
    quick_panel._on_open_history()
    assert signal_received is True


def test_main_window_question_expansion(qapp):
    controller_mock = MagicMock()
    controller_mock.current_state = "IDLE"
    controller_mock.status_message = "Ready"

    window = MainWindow(controller_mock)
    window.show()

    initial_height = window.q_card.height()

    long_question = "What is the age of that actor who played the main lead role in the movie Oppenheimer directed by Christopher Nolan and won an Oscar for Best Actor?"
    window.set_question_text(long_question)
    qapp.processEvents()

    assert window.q_text_lbl.text() == long_question
    # Must have expanded to show multi-line text cleanly
    assert window.q_card.height() >= initial_height
    assert window.q_text_lbl.height() >= 40
    window.close()


def test_main_window_hero_card_and_mic_vu(qapp):
    from controllers.push_to_talk import AssistantState
    controller_mock = MagicMock()
    controller_mock.current_state = AssistantState.IDLE
    controller_mock.status_message = "Ready"

    window = MainWindow(controller_mock)
    window.show()
    qapp.processEvents()

    # 1. While IDLE, mic VU bar must be clamped to -60
    window.update_mic_level(-12.0, False)
    assert window.mic_vu_bar.value() == -60

    # 2. Clicking hero card while IDLE invokes on_key_down
    window._on_hero_press()
    controller_mock.on_key_down.assert_called_once()

    # 3. When in LISTENING state, mic VU bar displays live level
    controller_mock.current_state = AssistantState.LISTENING
    window.update_state(AssistantState.LISTENING)
    window.update_mic_level(-18.0, False)
    assert window.mic_vu_bar.value() == -18

    # 4. Clicking hero card while LISTENING invokes on_key_up
    window._on_hero_press()
    controller_mock.on_key_up.assert_called_once()

    # 5. Transitioning to PROCESSING or IDLE forces VU back to -60
    window.update_state(AssistantState.PROCESSING)
    assert window.mic_vu_bar.value() == -60

    window.close()


def test_main_window_new_topic_button_and_shortcut(qapp):
    controller_mock = MagicMock()
    controller_mock.current_state = "IDLE"
    controller_mock.status_message = "Ready"

    window = MainWindow(controller_mock)
    assert hasattr(window, "btn_new_topic")
    assert hasattr(window, "new_topic_requested")

    signal_fired = False
    def on_new_topic():
        nonlocal signal_fired
        signal_fired = True

    window.new_topic_requested.connect(on_new_topic)
    window.btn_new_topic.click()
    assert signal_fired is True

    # Test reset_for_new_topic updates labels cleanly
    window.reset_for_new_topic()
    assert "New topic started" in window.a_text_lbl.text()
    # A fresh topic has no question yet: the question card steps aside for suggestions
    assert window.q_card.isHidden() is True
    assert window.quick_chips_row.isHidden() is False
    window.close()


def test_tray_quick_panel_new_topic_button(qapp):
    controller_mock = MagicMock()
    cred_mock = MagicMock()
    cred_mock.is_api_key_configured.return_value = True

    panel = TrayQuickPanel(controller_mock, cred_mock)
    assert hasattr(panel, "btn_new_topic")
    assert hasattr(panel, "new_topic_requested")

    signal_fired = False
    def on_tray_new_topic():
        nonlocal signal_fired
        signal_fired = True

    panel.new_topic_requested.connect(on_tray_new_topic)
    panel.btn_new_topic.click()
    assert signal_fired is True

    # Test reset_for_new_topic
    panel.reset_for_new_topic()
    assert "New topic started" in panel.answer_text.text()


def test_multi_turn_conversation_topic_card(qapp, tmp_path):
    file_path = tmp_path / "conv_test_history.json"
    hm = HistoryManager(file_path=file_path)

    # Conversation 1: 2 turns on Physics
    hm.add_entry("What is gravity?", "A fundamental force attracting masses.")
    hm.add_entry("Who discovered it?", "Sir Isaac Newton.")

    # Conversation 2: 1 turn on Biology
    hm.start_new_conversation()
    hm.add_entry("What is DNA?", "Deoxyribonucleic acid carries genetic code.")

    dialog = HistoryDialog(hm=hm)
    assert dialog.cards_layout.count() == 2

    convs = hm.get_conversations()
    assert len(convs) == 2
    # Newest conversation first
    assert "DNA" in convs[0]["title"]
    assert convs[0]["turns_count"] == 1

    assert "gravity" in convs[1]["title"].lower()
    assert convs[1]["turns_count"] == 2

    # Check copy topic
    top_card = dialog.cards_layout.itemAt(0).widget()
    top_card.btn_copy_topic.click()
    qapp.processEvents()
    assert "Copied" in top_card.btn_copy_topic.text()

    # Check delete topic
    top_card.btn_del_topic.click()
    qapp.processEvents()
    assert dialog.cards_layout.count() == 1
    assert len(hm.get_conversations()) == 1
    dialog.close()


def test_history_dialog_export_markdown_and_json(qapp, tmp_path, monkeypatch):
    file_path = tmp_path / "conv_export_history.json"
    hm = HistoryManager(file_path=file_path)
    hm.add_entry("Explain Quantum Computing", "Quantum computers use qubits.")

    dialog = HistoryDialog(hm=hm)

    # 1. Test Markdown export
    target_md = tmp_path / "Exported.md"
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(target_md), "Markdown Files (*.md)")
    )
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.information", lambda *args, **kwargs: None)

    dialog._export_history()
    assert target_md.exists()
    content_md = target_md.read_text(encoding="utf-8")
    assert "Explain Quantum Computing" in content_md
    assert "Quantum computers use qubits." in content_md
    assert "---" in content_md

    # 2. Test JSON export
    target_json = tmp_path / "Exported.json"
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(target_json), "JSON Files (*.json)")
    )
    dialog._export_history()
    assert target_json.exists()
    import json
    data = json.loads(target_json.read_text(encoding="utf-8"))
    assert "metadata" in data
    assert len(data["conversations"]) == 1

    dialog.close()

