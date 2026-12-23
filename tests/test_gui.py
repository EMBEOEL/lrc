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
