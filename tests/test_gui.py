from __future__ import annotations

from types import SimpleNamespace

import pytest

try:
    import tkinter as _tkinter
except ImportError as exc:
    pytest.skip(f"tkinter ist nicht verfügbar: {exc}", allow_module_level=True)

from lyricsync import gui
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
