from __future__ import annotations

from lyricsync.audio import align_by_voice, estimate_line_duration
from lyricsync.model import LyricLine


def make_lines(*texts: str) -> list[LyricLine]:
    return [LyricLine(text=text) for text in texts]


def test_estimate_line_duration_scales_with_length():
    short = estimate_line_duration("La la la")
    long = estimate_line_duration("I walk a lonely road the only one that I have ever known")
    assert long > short
    assert short >= 0.9


def test_align_by_voice_inserts_pauses_between_lines():
    lines = make_lines(*[f"Line number {i} with some words" for i in range(6)])
    segments = [(10.0, 60.0), (70.0, 100.0)]
    align_by_voice(lines, segments, 120.0)

    starts = [line.start for line in lines]
    assert starts == sorted(starts)
    for line in lines:
        assert line.start is not None and line.end is not None
        assert line.end > line.start
    for a, b in zip(lines, lines[1:]):
        gap = b.start - a.end
        assert gap >= 0.2, f"keine Pause zwischen {a.start} und {b.start}"


def test_align_by_voice_respects_segment_boundaries():
    lines = make_lines(*[f"Text {i}" for i in range(8)])
    segments = [(10.0, 20.0), (40.0, 60.0)]
    align_by_voice(lines, segments, 90.0)
    for line in lines:
        inside = any(
            start - 0.5 <= line.start and line.end <= end + 1.0
            for start, end in segments
        )
        assert inside, f"Zeile {line.start}-{line.end} liegt in keinem Gesangsabschnitt"


def test_align_by_voice_long_text_is_scaled_not_overlapping():
    lines = make_lines(*["A very long line with many many words that takes time to sing " * 2 for _ in range(4)])
    segments = [(5.0, 15.0)]
    align_by_voice(lines, segments, 30.0)
    for line in lines:
        assert line.start >= 5.0 - 0.01
        assert line.end <= 15.0 + 0.01
    starts = [line.start for line in lines]
    assert starts == sorted(starts)


def test_align_by_voice_without_segments_spreads_evenly():
    lines = make_lines("a", "b", "c", "d")
    align_by_voice(lines, [], 40.0)
    assert [line.start for line in lines] == [0.0, 10.0, 20.0, 30.0]


def test_align_by_voice_with_more_segments_than_lines():
    lines = make_lines("first", "second")
    segments = [(1.0, 2.0), (5.0, 6.0), (10.0, 11.0), (15.0, 16.0), (20.0, 21.0)]

    result = align_by_voice(lines, segments, 30.0)

    assert len(result) == 2
    assert all(line.start is not None and line.end is not None for line in result)
    assert [line.start for line in result] == sorted(line.start for line in result)
    assert all(
        any(start <= line.start and line.end <= end for start, end in segments)
        for line in result
    )
