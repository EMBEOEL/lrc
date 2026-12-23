from __future__ import annotations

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
