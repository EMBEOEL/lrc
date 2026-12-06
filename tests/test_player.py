from __future__ import annotations

from lyricsync.player import AudioPlayer


def test_speed_defaults_and_clamping():
    player = AudioPlayer()
    assert player._speed == 1.0
    player.set_speed(0.75)
    assert player._speed == 0.75
    player.set_speed(99.0)
    assert player._speed == 4.0
    player.set_speed(0.001)
    assert player._speed == 0.05


def test_speed_without_playback_does_not_touch_stream():
    player = AudioPlayer()
    player.set_speed(0.5)
    assert player._stream is None
    assert not player.playing
