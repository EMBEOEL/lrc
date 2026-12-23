from __future__ import annotations

from lyricsync.lyrics import has_timestamps, parse_lyrics, parse_lyrics_text


def test_parse_plain_text(tmp_path):
    f = tmp_path / "lyrics.txt"
    f.write_text(
        "[Verse 1]\n"
        "I walk a lonely road\n"
        "\n"
        "The only one that I have ever known\n",
        encoding="utf-8",
    )
    lines = parse_lyrics(f)
    assert [line.text for line in lines] == [
        "I walk a lonely road",
        "The only one that I have ever known",
    ]
    assert not has_timestamps(lines)


def test_parse_lrc_timestamps(tmp_path):
    f = tmp_path / "lyrics.lrc"
    f.write_text(
        "[ti:Song]\n"
        "[00:12.34]First line\n"
        "[00:15.20]Second line\n",
        encoding="utf-8",
    )
    lines = parse_lyrics(f)
    assert len(lines) == 2
    assert lines[0].start == 12.34
    assert lines[1].start == 15.20
    assert has_timestamps(lines)


def test_parse_lrc_section_markers_ignored(tmp_path):
    f = tmp_path / "lyrics.lrc"
    f.write_text(
        "[Verse 1]\n"
        "[00:10.00]Real line\n"
        "[Chorus]\n",
        encoding="utf-8",
    )
    lines = parse_lyrics(f)
    assert [line.text for line in lines] == ["Real line"]


def test_parse_instrumental_symbol_is_not_a_translation():
    lines = parse_lyrics_text("[00:05.00] Hello\n[00:05.00] ♪\n")

    assert len(lines) == 2
    assert lines[0].text == "Hello"
    assert lines[0].translation is None
    assert lines[1].text == "♪"
