"""
Unit tests for Conversation History Manager.
"""

import os
import pytest
from pathlib import Path
from history.history_manager import HistoryManager


@pytest.fixture
def temp_history_file(tmp_path):
    return tmp_path / "test_history.json"


def test_add_and_retrieve_entries(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    assert len(hm.get_entries()) == 0

    entry1 = hm.add_entry("What is capital of India?", "New Delhi.")
    assert entry1 is not None
    assert entry1["question"] == "What is capital of India?"
    assert entry1["answer"] == "New Delhi."
    assert "timestamp" in entry1
    assert "formatted_time" in entry1

    entry2 = hm.add_entry("Who is Prime Minister of India?", "Narendra Modi.")
    assert entry2 is not None

    entries = hm.get_entries()
    assert len(entries) == 2
    # Newest first
    assert entries[0]["question"] == "Who is Prime Minister of India?"
    assert entries[1]["question"] == "What is capital of India?"


def test_persistence_across_instances(temp_history_file):
    hm1 = HistoryManager(file_path=temp_history_file)
    hm1.add_entry("Question 1", "Answer 1")

    # Second instance reads from the same file
    hm2 = HistoryManager(file_path=temp_history_file)
    entries = hm2.get_entries()
    assert len(entries) == 1
    assert entries[0]["question"] == "Question 1"
    assert entries[0]["answer"] == "Answer 1"


def test_duplicate_consecutive_prevented(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    e1 = hm.add_entry("Question A", "Answer A")
    e2 = hm.add_entry("Question A", "Answer A")
    assert e1 is not None
    assert e2 is None  # Duplicate rejected
    assert len(hm.get_entries()) == 1


def test_search_filtering(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    hm.add_entry("What is Python?", "A versatile programming language.")
    hm.add_entry("Who is Minister of Maharashtra?", "The Chief Minister is...")

    res_py = hm.get_entries(search_query="python")
    assert len(res_py) == 1
    assert "Python" in res_py[0]["question"]

    res_cm = hm.get_entries(search_query="Minister")
    assert len(res_cm) == 1

    res_none = hm.get_entries(search_query="JavaScript")
    assert len(res_none) == 0


def test_delete_and_clear_history(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    e1 = hm.add_entry("Q1", "A1")
    e2 = hm.add_entry("Q2", "A2")
    assert len(hm.get_entries()) == 2

    # Delete e1
    assert hm.delete_entry(e1["id"]) is True
    remaining = hm.get_entries()
    assert len(remaining) == 1
    assert remaining[0]["id"] == e2["id"]

    # Clear all
    assert hm.clear_history() is True
    assert len(hm.get_entries()) == 0


def test_max_entries_cap(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file, max_entries=5)
    for i in range(10):
        hm.add_entry(f"Q{i}", f"A{i}")

    entries = hm.get_entries()
    assert len(entries) == 5
    assert entries[0]["question"] == "Q9"
    assert entries[-1]["question"] == "Q5"


def test_export_as_text(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    hm.add_entry("Test Q", "Test A")
    text = hm.export_as_text()
    assert "AURA - Conversation History" in text
    assert "YOU ASKED:\nTest Q" in text
    assert "GEMINI ANSWER:\nTest A" in text
    assert "Date:" in text
    assert "Time:" in text
    assert "NAME: User" in text
    assert "NAME: AURA" in text


def test_export_as_markdown_notion_obsidian(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    hm.add_entry("What is capital of India?", "New Delhi.")
    hm.start_new_conversation("Programming Topic")
    hm.add_entry("What is Python?", "A programming language.")

    md = hm.export_as_markdown()
    # YAML Frontmatter
    assert md.startswith("---")
    assert "title: AURA Voice Intelligence" in md
    assert "tags:" in md
    assert "total_topics: 2" in md
    assert "total_turns: 2" in md

    # Table of contents
    assert "## Table of Contents" in md

    # Topic headings and Blockquotes
    assert "**You Asked:**" in md
    assert "> What is capital of India?" in md
    assert "**AURA Answer:**" in md
    assert "> New Delhi." in md
    assert "> What is Python?" in md
    assert "> A programming language." in md
    assert "**Date:**" in md
    assert "**Time:**" in md
    assert "Speaker Names:" in md


def test_export_as_json(temp_history_file):
    import json
    hm = HistoryManager(file_path=temp_history_file)
    hm.add_entry("Question JSON", "Answer JSON")

    json_str = hm.export_as_json()
    data = json.loads(json_str)
    assert "metadata" in data
    assert data["metadata"]["application"] == "AURA Voice Intelligence"
    assert data["metadata"]["total_turns"] == 1
    assert "export_date" in data["metadata"]
    assert "export_time" in data["metadata"]
    assert "conversations" in data
    assert len(data["conversations"]) == 1
    first_turn = data["conversations"][0]["turns"][0]
    assert first_turn["question"] == "Question JSON"
    assert first_turn["answer"] == "Answer JSON"
    assert first_turn["user_name"] == "User"
    assert first_turn["assistant_name"] == "AURA"
    assert "date" in first_turn
    assert "time" in first_turn


def test_export_topic_as_markdown(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    conv_id = hm.current_conversation_id
    hm.add_entry("Single Topic Q", "Single Topic A")

    topic_md = hm.export_topic_as_markdown(conv_id)
    assert topic_md.startswith("---")
    assert "Single Topic Q" in topic_md
    assert "Single Topic A" in topic_md
    assert "**Date:**" in topic_md
    assert "**Time:**" in topic_md
    assert "Speaker Names:" in topic_md


def test_rename_conversation(temp_history_file):
    hm = HistoryManager(file_path=temp_history_file)
    conv_id = hm.current_conversation_id
    hm.add_entry("Initial Question", "Initial Answer")

    # Verify initial title
    convs = hm.get_conversations()
    assert len(convs) == 1
    assert convs[0]["title"] == "Initial Question"

    # Rename conversation
    res = hm.rename_conversation(conv_id, "Renamed Machine Learning Topic")
    assert res is True

    # Check persistence and memory
    convs_after = hm.get_conversations()
    assert len(convs_after) == 1
    assert convs_after[0]["title"] == "Renamed Machine Learning Topic"

    # Verify second instance loads the renamed title
    hm2 = HistoryManager(file_path=temp_history_file)
    convs_reloaded = hm2.get_conversations()
    assert convs_reloaded[0]["title"] == "Renamed Machine Learning Topic"


def test_date_filtering_today_yesterday_week(temp_history_file):
    from datetime import datetime, timedelta
    hm = HistoryManager(file_path=temp_history_file)

    now = datetime.now()
    yesterday = now - timedelta(days=1)
    two_weeks_ago = now - timedelta(days=14)

    # 1. Entry today
    hm.add_entry("Today Q", "Today A")
    # 2. Entry yesterday
    hm.start_new_conversation("Yesterday Session")
    e2 = hm.add_entry("Yesterday Q", "Yesterday A")
    # Manually tweak timestamp for testing
    with hm._lock:
        for entry in hm._entries:
            if entry["id"] == e2["id"]:
                entry["timestamp"] = yesterday.isoformat()
                entry["formatted_time"] = yesterday.strftime("%b %d, %Y, %I:%M %p")

    # 3. Entry 2 weeks ago
    hm.start_new_conversation("Old Session")
    e3 = hm.add_entry("Old Q", "Old A")
    with hm._lock:
        for entry in hm._entries:
            if entry["id"] == e3["id"]:
                entry["timestamp"] = two_weeks_ago.isoformat()
                entry["formatted_time"] = two_weeks_ago.strftime("%b %d, %Y, %I:%M %p")

    # Test "all"
    assert len(hm.get_conversations(date_filter="all")) == 3

    # Test "today"
    today_convs = hm.get_conversations(date_filter="today")
    assert len(today_convs) == 1
    assert "Today Q" in today_convs[0]["turns"][0]["question"]

    # Test "yesterday"
    yesterday_convs = hm.get_conversations(date_filter="yesterday")
    assert len(yesterday_convs) == 1
    assert "Yesterday Q" in yesterday_convs[0]["turns"][0]["question"]

    # Test "this_week"
    week_convs = hm.get_conversations(date_filter="this_week")
    assert len(week_convs) == 2  # today and yesterday, not 2 weeks ago


def test_export_topic_as_json_and_text(temp_history_file):
    import json
    hm = HistoryManager(file_path=temp_history_file)
    conv_id = hm.current_conversation_id
    hm.add_entry("What is Quantum Computing?", "A field of computing using quantum mechanics.")

    # Export Topic as JSON
    json_out = hm.export_topic_as_json(conv_id)
    data = json.loads(json_out)
    assert data["metadata"]["topic_id"] == conv_id
    assert data["metadata"]["turns_count"] == 1
    assert data["conversation"]["turns"][0]["question"] == "What is Quantum Computing?"

    # Export Topic as Plain Text
    txt_out = hm.export_topic_as_text(conv_id)
    assert "AURA Voice Intelligence" in txt_out
    assert "YOU ASKED:\nWhat is Quantum Computing?" in txt_out
    assert "AURA ANSWER:\nA field of computing using quantum mechanics." in txt_out


def test_keyword_highlighting():
    from ui.history_dialog import highlight_keywords
    # Basic highlighting
    res = highlight_keywords("The quick brown fox jumps over the lazy dog", "brown dog")
    assert '<span style="background-color: rgba(108, 56, 247, 0.35);' in res
    assert "184, 124, 248" in res
    assert "brown" in res
    assert "dog" in res

    # Empty query returns raw text
    res_empty = highlight_keywords("Plain text query", "")
    assert res_empty == "Plain text query"

    # HTML escaping protection
    res_xss = highlight_keywords("<b>bold text</b> & test", "bold")
    assert "&lt;b&gt;" in res_xss
    assert "&amp;" in res_xss


def test_history_dialog_chips_and_inline_renaming(temp_history_file):
    from PySide6.QtWidgets import QApplication
    from ui.history_dialog import HistoryDialog

    app = QApplication.instance() or QApplication([])

    hm = HistoryManager(file_path=temp_history_file)
    conv_id = hm.current_conversation_id
    hm.add_entry("How many kilometers in 3 miles?", "Approximately 4.828 km.")

    dialog = HistoryDialog(hm=hm)
    try:
        # Check date filter chips exist
        assert hasattr(dialog, "chip_all")
        assert hasattr(dialog, "chip_today")
        assert hasattr(dialog, "chip_yesterday")
        assert hasattr(dialog, "chip_this_week")

        # Test switching date filter chip
        dialog._set_date_filter("today")
        assert dialog.active_date_filter == "today"

        # Check badge count updated
        assert "today" in dialog.badge_count.text().lower()

        # Test inline renaming
        dialog._on_topic_renamed(conv_id, "Miles to Kilometers Conversion")
        assert hm.get_conversations()[0]["title"] == "Miles to Kilometers Conversion"

    finally:
        dialog.close()


