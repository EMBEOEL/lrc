# LyricSync – Copyright © by eMBeOeL 2026. Alle Rechte vorbehalten.
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

LANGUAGE_NAMES = {
    "de": "German",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "ru": "Russian",
    "tr": "Turkish",
    "ja": "Japanese",
    "zh": "Chinese",
}

MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
MISTRAL_MODEL = "mistral-small-latest"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODEL = "gpt-4o-mini"


class TranslationError(RuntimeError):
    pass


def available_api_engine() -> str | None:
    if os.environ.get("MISTRAL_API_KEY"):
        return "mistral"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return None


def resolve_engine(engine: str) -> str:
    if engine == "api":
        found = available_api_engine()
        if found is None:
            raise TranslationError(
                "engine 'api' requested but neither MISTRAL_API_KEY nor OPENAI_API_KEY is set"
            )
        return found
    if engine == "offline":
        return "offline"
    if engine in ("web", "online"):
        return "web"
    found = available_api_engine()
    if found is not None:
        return found
    return "offline"


def translate_lines(texts: list[str], target: str = "de", source: str = "en", engine: str = "auto") -> list[str]:
    if not texts:
        return []
    resolved = resolve_engine(engine)
    if resolved == "mistral":
        return _translate_api(texts, target, source, provider="mistral")
    if resolved == "openai":
        return _translate_api(texts, target, source, provider="openai")
    if resolved == "web":
        return _translate_web(texts, target, source)
    return _translate_offline(texts, target, source)


def _translate_web(texts: list[str], target: str, source: str) -> list[str]:
    from .webtranslate import translate_web

    results = translate_web(list(texts), target=target, source=source)
    return [result if result else "" for result in results]


def _build_prompt(texts: list[str], target: str, source: str) -> list[dict]:
    target_name = LANGUAGE_NAMES.get(target, target)
    source_name = LANGUAGE_NAMES.get(source, source)
    numbered = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(texts))
    system = (
        f"You are a professional lyric translator. Translate each numbered {source_name} "
        f"line into {target_name}. Keep the meaning natural and singable where possible. "
        "Respond with exactly one numbered line per input line, same order, same numbering, "
        "and nothing else. Do not merge or split lines."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": numbered},
    ]


def _post_chat(url: str, key: str, model: str, messages: list[dict], timeout: int = 120) -> str:
    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": 0.2}
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise TranslationError(f"translation API returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise TranslationError(f"translation API unreachable: {exc.reason}") from exc
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslationError("unexpected translation API response") from exc


def _parse_numbered(raw: str, expected: int) -> list[str]:
    results: dict[int, str] = {}
    for raw_line in raw.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        marker, _, text = stripped.partition(".")
        if marker.strip().isdigit():
            results[int(marker.strip())] = text.strip()
            continue
        parts = stripped.split(" ", 1)
        if len(parts) == 2 and parts[0].isdigit() and not results:
            results[int(parts[0])] = parts[1].strip()
    missing = [i for i in range(1, expected + 1) if i not in results]
    if missing:
        raise TranslationError(
            f"translation response is missing lines: {missing}"
        )
    return [results[i] for i in range(1, expected + 1)]


def _translate_api(texts: list[str], target: str, source: str, provider: str) -> list[str]:
    if provider == "mistral":
        key = os.environ.get("MISTRAL_API_KEY", "")
        url, model = MISTRAL_URL, MISTRAL_MODEL
    else:
        key = os.environ.get("OPENAI_API_KEY", "")
        url, model = OPENAI_URL, OPENAI_MODEL
    raw = _post_chat(url, key, model, _build_prompt(texts, target, source))
    return _parse_numbered(raw, len(texts))


def _translate_offline(texts: list[str], target: str, source: str) -> list[str]:
    try:
        from argostranslate import translate as argos_translate
    except ImportError as exc:
        raise TranslationError(
            "offline translation requires the 'offline' extra: pip install lyricsync[offline]"
        ) from exc
    installed = argos_translate.get_installed_languages()
    from_lang = next((lang for lang in installed if lang.code == source), None)
    to_lang = next((lang for lang in installed if lang.code == target), None)
    if from_lang is None or to_lang is None:
        raise TranslationError(
            f"no offline language package for {source} -> {target}; "
            "install one, e.g.: argospm install translate-en_de"
        )
    translation = from_lang.get_translation(to_lang)
    if translation is None:
        raise TranslationError(f"offline translation {source} -> {target} is not installed")
    return [translation.translate(text) for text in texts]
