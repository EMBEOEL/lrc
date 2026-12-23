from __future__ import annotations

import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

try:
    import tkinter as _tkinter
except ImportError as exc:
    pytest.skip(f"tkinter ist nicht verfügbar: {exc}", allow_module_level=True)

from lyricsync import cli, gui
from lyricsync.model import LyricLine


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


def test_sync_worker_adds_instrumental_lines_when_enabled(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.settings = {"instrumental_lines": True, "whisper_model": "small"}
    app.analysis = SimpleNamespace(
        duration=30.0,
        voice_segments=[(5.0, 10.0), (20.0, 25.0)],
    )
    app.queue = queue.Queue()
    lines = [
        LyricLine(text="first"),
        LyricLine(text="second"),
        LyricLine(text="♪", start=0.0, end=5.0),
    ]

    def no_whisper(*args):
        raise ImportError

    def align_lines(lyric_lines, segments, duration):
        for line, start in zip(lyric_lines, (5.0, 20.0)):
            line.start = start
            line.end = start + 5.0

    monkeypatch.setattr(cli, "transcribe", no_whisper)
    monkeypatch.setattr(gui, "align_by_voice", align_lines)

    app._sync_worker(Path("song.wav"), lines)

    messages = []
    while not app.queue.empty():
        messages.append(app.queue.get_nowait())
    result = next(message[1] for message in messages if message[0] == "lines_ready")
    assert [(line.text, line.start, line.end) for line in result] == [
        ("♪", 0.0, 5.0),
        ("first", 5.0, 10.0),
        ("♪", 10.0, 20.0),
        ("second", 20.0, 25.0),
        ("♪", 25.0, 30.0),
    ]


def test_sync_worker_without_instrumental_setting_preserves_existing_notes(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.settings = {"whisper_model": "small"}
    app.analysis = SimpleNamespace(duration=30.0, voice_segments=[(5.0, 10.0)])
    app.queue = queue.Queue()
    lines = [
        LyricLine(text="♪", start=0.0, end=5.0),
        LyricLine(text="first"),
    ]

    def no_whisper(*args):
        raise ImportError

    def align_lines(lyric_lines, segments, duration):
        lyric_lines[0].start = 5.0
        lyric_lines[0].end = 10.0

    monkeypatch.setattr(cli, "transcribe", no_whisper)
    monkeypatch.setattr(gui, "align_by_voice", align_lines)

    app._sync_worker(Path("song.wav"), lines)

    messages = []
    while not app.queue.empty():
        messages.append(app.queue.get_nowait())
    result = next(message[1] for message in messages if message[0] == "lines_ready")
    assert [(line.text, line.start, line.end) for line in result] == [
        ("♪", 0.0, 5.0),
        ("first", 5.0, 10.0),
    ]


def test_instrumental_dialog_validates_time_range(monkeypatch):
    dialog = gui.InstrumentalDialog.__new__(gui.InstrumentalDialog)
    dialog.result = None
    dialog.start_var = SimpleNamespace(get=lambda: "00:10.00")
    dialog.end_var = SimpleNamespace(get=lambda: "00:05.00")
    warnings = []
    monkeypatch.setattr(
        gui.messagebox,
        "showwarning",
        lambda *args, **kwargs: warnings.append(args),
    )

    dialog._ok()

    assert dialog.result is None
    assert len(warnings) == 1

    dialog.end_var = SimpleNamespace(get=lambda: "00:15.00")
    destroyed = []
    dialog.destroy = lambda: destroyed.append(True)

    dialog._ok()

    assert dialog.result == (10.0, 15.0)
    assert destroyed == [True]


def test_insert_instrumental_adds_sorted_note_from_dialog(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.root = object()
    app.player = SimpleNamespace(loaded=True, position=lambda: 10.0, duration=30.0)
    app.analysis = SimpleNamespace(duration=30.0)
    app.lines = [
        LyricLine(text="before", start=5.0, end=6.0),
        LyricLine(text="after", start=20.0, end=21.0),
    ]
    events = []
    app.refresh_table = lambda: events.append("refresh")
    app.draw_waveform = lambda: events.append("waveform")
    app._select_index = lambda index: events.append(("select", index))
    app.mark_dirty = lambda status: events.append(("dirty", status))

    class Dialog:
        def __init__(self, master, start, end):
            events.append(("dialog", start, end))
            self.result = (12.0, 18.0)

    monkeypatch.setattr(gui, "InstrumentalDialog", Dialog)

    app.insert_instrumental()

    assert events[0] == ("dialog", 10.0, 14.0)
    assert [(line.text, line.start, line.end) for line in app.lines] == [
        ("before", 5.0, 6.0),
        ("♪", 12.0, 18.0),
        ("after", 20.0, 21.0),
    ]
    assert ("select", 1) in events
    assert ("dirty", "Instrumentalpassage mit ♪ eingefügt.") in events


def test_detect_instrumental_preserves_lyric_times():
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.root = object()
    app.analysis = SimpleNamespace(
        duration=30.0,
        voice_segments=[(5.0, 10.0), (20.0, 25.0)],
    )
    app.lines = [
        LyricLine(text="first", start=5.0, end=10.0),
        LyricLine(text="second", start=20.0, end=25.0),
    ]
    events = []
    app._set_status = lambda status: events.append(("status", status))
    app.refresh_table = lambda: events.append("refresh")
    app.draw_waveform = lambda: events.append("waveform")
    app.mark_dirty = lambda status: events.append(("dirty", status))

    app.detect_instrumental()

    assert [(line.text, line.start, line.end) for line in app.lines] == [
        ("♪", 0.0, 5.0),
        ("first", 5.0, 10.0),
        ("♪", 10.0, 20.0),
        ("second", 20.0, 25.0),
        ("♪", 25.0, 30.0),
    ]
    assert ("dirty", "3 ♪-Zeilen für Instrumentalpassagen gesetzt.") in events


def test_detect_instrumental_keeps_existing_notes_when_cancelled(monkeypatch):
    app = gui.LyricsSyncApp.__new__(gui.LyricsSyncApp)
    app.root = object()
    app.analysis = SimpleNamespace(duration=30.0, voice_segments=[(5.0, 10.0)])
    app.lines = [
        LyricLine(text="♪", start=1.0, end=4.0),
        LyricLine(text="first", start=5.0, end=10.0),
    ]
    before = [(line.text, line.start, line.end) for line in app.lines]
    calls = []
    monkeypatch.setattr(
        gui.messagebox,
        "askyesno",
        lambda *args, **kwargs: calls.append(args) or False,
        raising=False,
    )

    app.detect_instrumental()

    assert len(calls) == 1
    assert [(line.text, line.start, line.end) for line in app.lines] == before
