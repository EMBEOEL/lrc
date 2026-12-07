from __future__ import annotations

import pytest

from lyricsync import translate
from lyricsync.translate import (
    DEEPL_FREE_URL,
    DEEPL_PRO_URL,
    _parse_numbered,
    _translate_deepl,
    resolve_engine,
    translate_lines,
)


def test_resolve_engine_api_without_keys(monkeypatch):
    for key in ("DEEPL_API_KEY", "MISTRAL_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    assert resolve_engine("auto") == "offline"


def test_resolve_engine_deepl_with_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("DEEPL_API_KEY", "test-key")
    assert resolve_engine("auto") == "deepl"
    assert resolve_engine("deepl") == "deepl"


def test_resolve_engine_deepl_without_key(monkeypatch):
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    with pytest.raises(translate.TranslationError):
        resolve_engine("deepl")


def test_deepl_uses_free_url_for_fx_key(monkeypatch):
    monkeypatch.setenv("DEEPL_API_KEY", "key:fx")
    captured = {}

    def fake_post(url, key, payload):
        captured["url"] = url
        captured["payload"] = payload
        return {"translations": [{"text": "Hallo Welt"}]}

    monkeypatch.setattr(translate, "_post_deepl", fake_post)
    assert _translate_deepl(["Hello world"], "de", "en") == ["Hallo Welt"]
    assert captured["url"] == DEEPL_FREE_URL
    assert captured["payload"]["target_lang"] == "DE"
    assert captured["payload"]["source_lang"] == "EN"


def test_deepl_uses_pro_url_for_regular_key(monkeypatch):
    monkeypatch.setenv("DEEPL_API_KEY", "secret-key")
    captured = {}

    def fake_post(url, key, payload):
        captured["url"] = url
        return {"translations": [{"text": "Hallo Welt"}]}

    monkeypatch.setattr(translate, "_post_deepl", fake_post)
    assert _translate_deepl(["Hello world"], "de", "en") == ["Hallo Welt"]
    assert captured["url"] == DEEPL_PRO_URL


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


def test_deepl_context_batch_translates_whole_song():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DEEPL_API_KEY", "key:fx")
    captured = {}

    def fake_post(url, key, payload):
        captured["payload"] = payload
        return {"translations": [{"text": "<p>Hallo Welt</p><p>Gute Nacht</p>"}]}

    monkeypatch.setattr(translate, "_post_deepl", fake_post)
    result = translate._translate_deepl(["Hello world", "Good night"], "de", "en")
    monkeypatch.undo()
    assert result == ["Hallo Welt", "Gute Nacht"]
    payload = captured["payload"]
    assert payload["text"][0] == "<p>Hello world</p><p>Good night</p>"
    assert payload["tag_handling"] == "html"
    assert payload["split_sentences"] == "0"
    assert payload["target_lang"] == "DE"


def test_deepl_context_empty_lines_kept():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DEEPL_API_KEY", "key:fx")

    def fake_post(url, key, payload):
        assert "<p>Hello world</p>" in payload["text"][0]
        return {"translations": [{"text": "<p>Hallo Welt</p>"}]}

    monkeypatch.setattr(translate, "_post_deepl", fake_post)
    result = translate._translate_deepl(["", "Hello world", "  "], "de", "en")
    monkeypatch.undo()
    assert result == ["", "Hallo Welt", "  "]
