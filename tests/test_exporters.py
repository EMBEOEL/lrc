from __future__ import annotations

from lyricsync.exporters import render_plain, render_srt
from lyricsync.lrc import render
from lyricsync.model import LyricLine


def test_render_srt_basic():
    lines = [LyricLine(text="Hello", start=1.0, end=2.5, translation="Hallo")]
    out = render_srt(lines)
    assert "1" in out
    assert "00:00:01,000 --> 00:00:02,500" in out
    assert "Hello" in out and "Hallo" in out


def test_render_srt_skips_untimed():
    lines = [LyricLine(text="Hello"), LyricLine(text="Timed", start=5.0, end=6.0)]
    out = render_srt(lines)
    assert "Hello" not in out
    assert "Timed" in out


def test_render_plain_includes_translations():
    lines = [LyricLine(text="Hello", start=1.0, end=2.0, translation="Hallo")]
    out = render_plain(lines)
    assert "Hello" in out and "Hallo" in out


def test_instrumental_note_exports_with_timestamp_and_duration():
    lines = [LyricLine(text="♪", start=10.0, end=20.0)]

    assert "[00:10.00] ♪" in render(lines)
    srt = render_srt(lines)
    assert "00:00:10,000 --> 00:00:20,000" in srt
    assert "♪" in srt
