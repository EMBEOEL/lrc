from __future__ import annotations

import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

try:
    import tkinter as _tkinter
except ImportError as exc:
    pytest.skip(f"tkinter ist nicht verfügbar: {exc}", allow_module_level=True)

from lyricsync import align, cli, gui
from lyricsync.model import LyricLine, Word


class _Master:
    def winfo_toplevel(self):
        return self


def test_line_edit_dialog_builds_widgets_before_modal_grab(monkeypatch):
    events = []

    def init_toplevel(self, master):
        self.visible = False
        self.widgets_created = 0
        events.append("init")

    def wait_visibility(self):
        self.visible = True
        events.append("visibility")

    def grab_set(self):
        events.append("grab")
        assert self.visible
        assert self.widgets_created > 0

    class Widget:
        def __init__(self, master, *args, **kwargs):
            if isinstance(master, gui.LineEditDialog):
                master.widgets_created += 1
            events.append("widget")

        def grid(self, *args, **kwargs):
            pass

        def pack(self, *args, **kwargs):
            pass

        def insert(self, *args):
            pass

    class StringVar:
        def __init__(self, value=""):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    monkeypatch.setattr(gui.tk.Toplevel, "__init__", init_toplevel)
    monkeypatch.setattr(gui.LineEditDialog, "title", lambda self, value: None)
    monkeypatch.setattr(gui.LineEditDialog, "resizable", lambda self, *args: None)
    monkeypatch.setattr(gui.LineEditDialog, "transient", lambda self, master: None)
    monkeypatch.setattr(gui.LineEditDialog, "bind", lambda self, *args: None)
    monkeypatch.setattr(gui.LineEditDialog, "destroy", lambda self: None)
    monkeypatch.setattr(gui.LineEditDialog, "wait_visibility", wait_visibility)
    monkeypatch.setattr(gui.LineEditDialog, "grab_set", grab_set)
    monkeypatch.setattr(gui.LineEditDialog, "wait_window", lambda self: events.append("wait"))
    monkeypatch.setattr(gui.tk, "StringVar", StringVar)
    monkeypatch.setattr(gui.tk, "Text", Widget)
    for name in ("Label", "Entry", "Frame", "Button"):
        monkeypatch.setattr(gui.ttk, name, Widget)

    dialog = gui.LineEditDialog(_Master(), LyricLine(text="Test", start=1.0))

    assert dialog.result is None
    assert events[-3:] == ["visibility", "grab", "wait"]
    assert events.index("grab") > max(index for index, event in enumerate(events) if event == "widget")


def _make_tap_app(positions):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.lines = [LyricLine(text="first"), LyricLine(text="second")]
    app.player = SimpleNamespace(position=lambda: positions[0])
    app.root = SimpleNamespace(focus_set=lambda: None)
    app.tap_mode = True
    selected = [0]
    events = []

    def select(index):
        selected[0] = index
        events.append(("select", index))

    app._selected_index = lambda: selected[0]
    app._select_index = select
    app.refresh_table = lambda: events.append("refresh_table")
    app.refresh_row = lambda index: events.append(("refresh_row", index))
    app.draw_waveform = lambda: events.append("waveform")
    app.mark_dirty = lambda status: events.append(("dirty", status))
    app._set_status = lambda status: events.append(("status", status))
    return app, selected, events


def test_control_space_inserts_note_and_next_space_closes_it():
    positions = [10.0]
    app, selected, events = _make_tap_app(positions)

    assert app._on_control_space(object()) == "break"

    assert selected[0] == 1
    assert [(line.text, line.start, line.end) for line in app.lines] == [
        ("♪", 10.0, None),
        ("first", None, None),
        ("second", None, None),
    ]

    positions[0] = 15.0
    app.tap_advance()

    assert selected[0] == 2
    assert app.lines[0].end == 15.0
    assert app.lines[1].start == 15.0
    assert app.lines[1].text == "first"
    assert ("refresh_row", 0) in events


def test_control_space_inserts_after_synchronized_line():
    positions = [10.0]
    app, selected, _ = _make_tap_app(positions)
    app.lines[0].start = 5.0
    app.lines[0].end = 6.0

    app._on_control_space(object())

    assert selected[0] == 2
    assert [(line.text, line.start, line.end) for line in app.lines] == [
        ("first", 5.0, 6.0),
        ("♪", 10.0, None),
        ("second", None, None),
    ]

    positions[0] = 15.0
    app.tap_advance()

    assert app.lines[1].end == 15.0
    assert app.lines[2].start == 15.0


def test_control_space_closes_previous_note_when_adding_another():
    positions = [10.0]
    app, selected, _ = _make_tap_app(positions)
    app._on_control_space(object())

    positions[0] = 12.0
    app._on_control_space(object())

    assert selected[0] == 2
    assert [(line.text, line.start, line.end) for line in app.lines[:2]] == [
        ("♪", 10.0, 12.0),
        ("♪", 12.0, None),
    ]


def test_control_space_does_nothing_outside_tap_mode():
    app, _, _ = _make_tap_app([10.0])
    app.tap_mode = False
    called = []
    app.tap_instrumental = lambda: called.append(True)

    assert app._on_control_space(object()) is None
    assert called == []


def test_worker_idle_reenables_translate_button():
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    events = []
    app._set_progress = lambda value: events.append(("progress", value))
    app.translate_button = SimpleNamespace(state=lambda state: events.append(("translate", state)))

    app._worker_idle()

    assert events == [
        ("progress", None),
        ("translate", ["!disabled"]),
    ]


def test_auto_sync_shortcut_is_not_bound():
    class Recorder:
        def __init__(self):
            self.bindings = []

        def bind(self, sequence, handler):
            self.bindings.append(sequence)

    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.root = Recorder()
    app.tree = Recorder()

    app._bind_keys()

    bindings = app.root.bindings + app.tree.bindings
    assert "<F9>" not in bindings
    assert "<F6>" in app.root.bindings
    assert "<space>" in bindings


def _worker_messages(app):
    messages = []
    while not app.queue.empty():
        messages.append(app.queue.get_nowait())
    return messages


def test_sync_worker_adds_word_based_instrumental_lines(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.settings = {"instrumental_lines": True, "whisper_model": "small"}
    app.analysis = SimpleNamespace(duration=30.0, voice_segments=[])
    app.queue = queue.Queue()
    lines = [LyricLine(text="first"), LyricLine(text="second")]
    words = [
        Word(start=5.0, end=6.0, text="first"),
        Word(start=20.0, end=21.0, text="second"),
    ]
    monkeypatch.setattr(cli, "transcribe", lambda *args: (words, 30.0))

    def fake_align(lyric_lines, transcribed_words, duration):
        for line, start, end in zip(lyric_lines, (5.0, 20.0), (6.0, 21.0)):
            line.start = start
            line.end = end

    monkeypatch.setattr(align, "align_lines", fake_align)

    app._sync_worker(Path("song.wav"), lines)

    ready = next(message for message in _worker_messages(app) if message[0] == "lines_ready")
    assert "3 ♪-Zeilen für Instrumentalpassagen eingefügt" in ready[2]
    assert [(line.text, line.start, line.end) for line in ready[1]] == [
        ("♪", 0.0, 5.0),
        ("first", 5.0, 6.0),
        ("♪", 6.0, 20.0),
        ("second", 20.0, 21.0),
        ("♪", 21.0, 30.0),
    ]


def test_sync_worker_reports_missing_whisper_for_instrumental_detection(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.settings = {"instrumental_lines": True, "whisper_model": "small"}
    app.analysis = SimpleNamespace(duration=30.0, voice_segments=[])
    app.queue = queue.Queue()
    lines = [LyricLine(text="first")]

    def no_whisper(*args):
        raise ImportError

    monkeypatch.setattr(cli, "transcribe", no_whisper)
    monkeypatch.setattr(gui, "align_by_voice", lambda lines, segments, duration: lines)

    app._sync_worker(Path("song.wav"), lines)

    ready = next(message for message in _worker_messages(app) if message[0] == "lines_ready")
    assert "♪-Erkennung benötigt Whisper-Wortzeiten" in ready[2]


def test_note_key_inserts_only_in_tap_mode():
    app, _, _ = _make_tap_app([10.0])

    assert app._on_note_key(object()) == "break"
    assert app.lines[0].text == "♪"

    outside, _, _ = _make_tap_app([10.0])
    outside.tap_mode = False
    assert outside._on_note_key(object()) is None
    assert all(line.text != "♪" for line in outside.lines)


def test_space_does_not_toggle_playback_outside_tap_mode():
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.tap_mode = False
    called = []
    app.toggle_play = lambda: called.append(True)

    assert app._on_space(SimpleNamespace(state=0)) is None
    assert called == []


def test_control_space_is_not_handled_as_plain_space():
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.tap_mode = True
    called = []
    app.tap_advance = lambda: called.append(True)

    assert app._on_space(SimpleNamespace(state=gui.CONTROL_MASK)) == "break"
    assert called == []


def test_play_key_toggles_playback():
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.root = SimpleNamespace(focus_get=lambda: object())
    called = []
    app.toggle_play = lambda: called.append(True)

    assert app._on_play_key(object()) == "break"
    assert called == [True]


def test_insert_instrumental_line_adds_untimed_note_after_selection():
    app, selected, _ = _make_tap_app([10.0])
    app.lines[0].start = 5.0
    app.lines[0].end = 6.0
    app.lines[1].start = 20.0
    app.lines[1].end = 21.0

    app.insert_instrumental_line()

    assert selected[0] == 1
    assert [(line.text, line.start, line.end) for line in app.lines] == [
        ("first", 5.0, 6.0),
        ("♪", None, None),
        ("second", 20.0, 21.0),
    ]


def test_insert_line_keeps_default_text_and_automatic_start():
    app, selected, _ = _make_tap_app([10.0])
    app.lines[0].start = 5.0
    app.lines[0].end = 6.0

    app.insert_line(after=True)

    assert selected[0] == 1
    assert app.lines[1].text == "Neue Zeile"
    assert app.lines[1].start == 7.0
    assert app.lines[1].end is None
