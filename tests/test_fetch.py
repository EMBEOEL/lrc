from __future__ import annotations

import pytest

from lyricsync import fetch
from lyricsync.lyrics import parse_lyrics_text, parse_time_string


def test_parse_time_string():
    assert parse_time_string("01:23.45") == 83.45
    assert parse_time_string("02:05") == 125.0
    assert parse_time_string("1:10.5") == 70.5
    assert parse_time_string("12.5") == 12.5
    assert parse_time_string("abc") is None
    assert parse_time_string("") is None


def test_parse_lyrics_text_plain():
    lines = parse_lyrics_text("[Verse 1]\nFirst line\n\nSecond line\n")
    assert [line.text for line in lines] == ["First line", "Second line"]


def test_parse_lyrics_text_roundtrip_translation():
    raw = (
        "[x-lyricsync-translations:1]\n"
        "[00:12.35] Hello world\n"
        "[00:12.35] Hallo Welt\n"
        "[00:15.20] Next line\n"
    )
    lines = parse_lyrics_text(raw)
    assert len(lines) == 2
    assert lines[0].text == "Hello world"
    assert lines[0].translation == "Hallo Welt"
    assert lines[1].translation is None


def _entry(synced: str | None, plain: str | None) -> dict:
    return {
        "trackName": "Song",
        "artistName": "Artist",
        "albumName": "Album",
        "duration": 200,
        "instrumental": False,
        "plainLyrics": plain,
        "syncedLyrics": synced,
    }


def test_entry_to_result_prefers_synced():
    result = fetch._entry_to_result(_entry("[00:10.00] Line", "Line"))
    assert result is not None
    assert result.synced
    lines = result.to_lines()
    assert len(lines) == 1
    assert lines[0].start == 10.0


def test_entry_to_result_plain_fallback():
    result = fetch._entry_to_result(_entry(None, "just plain text"))
    assert result is not None
    assert not result.synced


def test_entry_to_result_empty_is_none():
    assert fetch._entry_to_result(_entry(None, None)) is None


def test_search_requires_query():
    assert fetch.search_lyrics("  ") == []


def test_precise_requires_fields():
    assert fetch.search_precise("", "artist") == []
