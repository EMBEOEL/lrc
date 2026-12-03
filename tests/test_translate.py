from __future__ import annotations

import pytest

from lyricsync import translate
from lyricsync.translate import _parse_numbered, resolve_engine, translate_lines


def test_resolve_engine_api_without_keys(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert resolve_engine("auto") == "offline"


def test_resolve_engine_api_with_key(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    assert resolve_engine("auto") == "mistral"
    monkeypatch.delenv("MISTRAL_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    assert resolve_engine("auto") == "openai"


def test_resolve_engine_online_alias(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert resolve_engine("online") == "web"
    assert resolve_engine("web") == "web"


def test_resolve_engine_api_required_but_missing(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(translate.TranslationError):
        resolve_engine("api")


def test_parse_numbered():
    raw = "1. Hallo Welt\n2. Gute Nacht\n3. Bis bald"
    assert _parse_numbered(raw, 3) == ["Hallo Welt", "Gute Nacht", "Bis bald"]


def test_parse_numbered_missing_line_raises():
    raw = "1. Hallo Welt\n3. Bis bald"
    with pytest.raises(translate.TranslationError):
        _parse_numbered(raw, 3)


def test_empty_input():
    assert translate_lines([], target="de") == []
