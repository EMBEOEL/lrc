from __future__ import annotations

import numpy as np

from lyricsync.audio import detect_voice_segments, distribute_lines_over_segments, to_db


def make_db(times: np.ndarray, segments: list[tuple[float, float]], loud_db: float = -12.0, quiet_db: float = -50.0) -> np.ndarray:
    db = np.full(times.shape, quiet_db, dtype=float)
    for start, end in segments:
        db[(times >= start) & (times <= end)] = loud_db
    return db


def test_detect_voice_segments_finds_singing():
    rate = 100
    times = np.arange(0, 1000) / rate
    db = make_db(times, [(1.0, 3.0), (5.0, 7.0)])
    segments = detect_voice_segments(db, times)
    assert len(segments) == 2
    assert segments[0][0] < 1.2 and segments[0][1] > 2.8
    assert segments[1][0] < 5.2 and segments[1][1] > 6.8


def test_detect_voice_segments_merges_close_gaps():
    rate = 100
    times = np.arange(0, 1000) / rate
    db = make_db(times, [(1.0, 2.0), (2.2, 3.0)])
    segments = detect_voice_segments(db, times)
    assert len(segments) == 1


def test_detect_voice_segments_drops_short_bursts():
    rate = 100
    times = np.arange(0, 1000) / rate
    db = make_db(times, [(1.0, 3.0), (5.0, 5.05)])
    segments = detect_voice_segments(db, times)
    assert len(segments) == 1


def test_distribute_lines_over_segments():
    result = distribute_lines_over_segments(4, [(0.0, 10.0)], 12.0)
    assert len(result) == 4
    assert result[0][0] == 0.0
    assert result[-1][1] == 10.0


def test_distribute_lines_without_segments_uses_duration():
    result = distribute_lines_over_segments(3, [], 9.0)
    assert [start for start, _ in result] == [0.0, 3.0, 6.0]


def test_distribute_lines_multiple_segments():
    result = distribute_lines_over_segments(2, [(0.0, 5.0), (10.0, 15.0)], 20.0)
    assert len(result) == 2
    assert result[0][0] == 0.0
    assert result[1][0] == 10.0


def test_to_db_floor():
    rms = np.array([1e-12, 0.5, 1.0])
    db = to_db(rms)
    assert db.min() >= -60.0
