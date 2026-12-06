from __future__ import annotations

from lyricsync.webtranslate import looks_english


def test_looks_english_true():
    assert looks_english("I walk a lonely road and I know that")
    assert looks_english("The only one that I have ever known")
    assert looks_english("I'm walking down the lonely road tonight")
    assert looks_english("Here comes the sun")


def test_looks_english_false():
    assert not looks_english("Ich gehe eine einsame Straße entlang")
    assert not looks_english("...?!?")
    assert not looks_english("Je marche seul dans la nuit")


def test_looks_english_empty():
    assert not looks_english("")
