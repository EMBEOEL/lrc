from __future__ import annotations

from lyricsync.lrc import format_timestamp, render
from lyricsync.lyrics import parse_lyrics_text
from lyricsync.model import LyricLine


def test_format_timestamp():
    assert format_timestamp(0) == "[00:00.00]"
    assert format_timestamp(12.345) == "[00:12.35]"
    assert format_timestamp(75.1) == "[01:15.10]"
    assert format_timestamp(-3) == "[00:00.00]"
    assert format_timestamp(3599.999) == "[01:00:00]" or format_timestamp(3599.999) == "[60:00.00]"


def test_format_timestamp_rounding():
    assert format_timestamp(59.999) == "[01:00.00]"


def test_render_stacks_translation_under_original():
    lines = [LyricLine(text="Hello world", start=12.345, end=14.0, translation="Hallo Welt")]
    out = render(lines, title="Test")
    assert "[ti:Test]" in out
    assert "[00:12.35] Hello world" in out
    assert "[00:12.35] Hallo Welt" in out
    original_pos = out.index("Hello world")
    translation_pos = out.index("Hallo Welt")
    assert translation_pos > original_pos


def test_render_without_translation():
    lines = [LyricLine(text="Line", start=1.0, end=2.0)]
    out = render(lines)
    assert "[00:01.00] Line" in out
    assert out.count("[00:01.00]") == 1


def test_same_timestamp_lines_without_metadata_stay_separate():
    lines = parse_lyrics_text("[00:10.00] First\n[00:10.00] Second\n")

    assert len(lines) == 2
    assert [line.text for line in lines] == ["First", "Second"]
    assert all(line.translation is None for line in lines)


def test_translation_roundtrip_preserves_identical_timestamps():
    lines = [
        LyricLine(text="First", start=10.0, translation="Erste"),
        LyricLine(text="Second", start=10.0),
        LyricLine(text="Third", start=20.0, translation="Dritte"),
    ]

    result = parse_lyrics_text(render(lines))

    assert len(result) == 3
    assert [line.text for line in result] == ["First", "Second", "Third"]
    assert [line.translation for line in result] == ["Erste", None, "Dritte"]
    assert [line.start for line in result] == [10.0, 10.0, 20.0]
