from __future__ import annotations

from lyricsync.align import align_lines, insert_instrumental_lines
from lyricsync.model import LyricLine, Word


def make_words(*items: tuple[float, float, str]) -> list[Word]:
    return [Word(start=s, end=e, text=t) for s, e, t in items]


def test_exact_match():
    lines = [LyricLine(text="I walk a lonely road"), LyricLine(text="The only one that I have ever known")]
    words = make_words(
        (10.0, 10.5, "I"), (10.5, 11.0, "walk"), (11.0, 11.5, "a"), (11.5, 12.0, "lonely"),
        (12.0, 12.6, "road"), (13.0, 13.4, "The"), (13.4, 13.9, "only"), (13.9, 14.4, "one"),
    )
    align_lines(lines, words, 120.0)
    assert lines[0].start == 10.0
    assert lines[0].end == 12.6
    assert lines[1].start == 13.0
    assert lines[1].end == 14.4


def test_fuzzy_match_handles_transcription_noise():
    lines = [LyricLine(text="I'm walking down the lonely road tonight")]
    words = make_words(
        (5.0, 5.4, "I'm"), (5.4, 5.9, "walkin'"), (5.9, 6.3, "down"), (6.3, 6.6, "the"),
        (6.6, 7.1, "lonely"), (7.1, 7.6, "road"), (7.6, 8.2, "tonight"),
    )
    align_lines(lines, words, 120.0)
    assert lines[0].start == 5.0
    assert lines[0].end == 8.2


def test_unmatched_line_is_interpolated():
    lines = [
        LyricLine(text="first line here"),
        LyricLine(text="totally different words xyz"),
        LyricLine(text="third line appears"),
    ]
    words = make_words(
        (10.0, 10.4, "first"), (10.4, 10.8, "line"), (10.8, 11.2, "here"),
        (20.0, 20.5, "third"), (20.5, 20.9, "line"), (20.9, 21.4, "appears"),
    )
    align_lines(lines, words, 120.0)
    assert lines[0].start == 10.0
    assert lines[1].start is not None
    assert lines[1].start > lines[0].end
    assert lines[1].end <= lines[2].start
    assert lines[2].start == 20.0


def test_monotonic_output_with_repeated_chorus():
    chorus = "here comes the sun"
    lines = [LyricLine(text=chorus), LyricLine(text="and I say something else now"), LyricLine(text=chorus)]
    words = make_words(
        (10.0, 10.4, "here"), (10.4, 10.8, "comes"), (10.8, 11.2, "the"), (11.2, 11.6, "sun"),
        (12.0, 12.4, "and"), (12.4, 12.8, "I"), (12.8, 13.2, "say"), (13.2, 13.6, "something"),
        (13.6, 14.0, "else"), (14.0, 14.4, "now"),
        (20.0, 20.4, "here"), (20.4, 20.8, "comes"), (20.8, 21.2, "the"), (21.2, 21.6, "sun"),
    )
    align_lines(lines, words, 120.0)
    starts = [line.start for line in lines]
    assert starts == sorted(starts)
    assert lines[0].start == 10.0


def test_no_words_distributes_evenly():
    lines = [LyricLine(text="a"), LyricLine(text="b"), LyricLine(text="c"), LyricLine(text="d")]
    align_lines(lines, [], 100.0)
    assert lines[0].start == 0.0
    assert lines[3].start == 75.0


def test_pre_timed_lines_are_untouched():
    lines = [LyricLine(text="already timed", start=30.0, end=32.0)]
    words = make_words((1.0, 1.5, "already"), (1.5, 2.0, "timed"))
    align_lines(lines, words, 120.0)
    assert lines[0].start == 30.0


def test_instrumental_lines_use_word_gaps():
    lines = [
        LyricLine(text="first", start=5.0, end=6.0),
        LyricLine(text="second", start=20.0, end=21.0),
    ]
    words = make_words((5.0, 6.0, "first"), (20.0, 21.0, "second"))

    result = insert_instrumental_lines(lines, words, 30.0)

    assert [(line.text, line.start, line.end) for line in result] == [
        ("♪", 0.0, 5.0),
        ("first", 5.0, 6.0),
        ("♪", 6.0, 20.0),
        ("second", 20.0, 21.0),
        ("♪", 21.0, 30.0),
    ]


def test_instrumental_lines_avoid_overlap_and_duplicates():
    lines = [
        LyricLine(text="♪", start=0.0, end=5.0),
        LyricLine(text="lyric", start=8.0, end=12.0),
    ]
    words = make_words((5.0, 6.0, "first"), (20.0, 21.0, "second"))

    insert_instrumental_lines(lines, words, 25.0)
    insert_instrumental_lines(lines, words, 25.0)

    assert [(line.text, line.start, line.end) for line in lines] == [
        ("♪", 0.0, 5.0),
        ("♪", 6.0, 8.0),
        ("lyric", 8.0, 12.0),
        ("♪", 12.0, 20.0),
        ("♪", 21.0, 25.0),
    ]


def test_instrumental_lines_without_words_leave_lines_unchanged():
    lines = [LyricLine(text="first", start=5.0, end=6.0)]

    result = insert_instrumental_lines(lines, [], 30.0)

    assert result is lines
    assert [line.text for line in result] == ["first"]
