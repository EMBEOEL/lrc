# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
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
DEEPL_FREE_URL = "https://api-free.deepl.com/v2/translate"
DEEPL_PRO_URL = "https://api.deepl.com/v2/translate"


class TranslationError(RuntimeError):
    pass


def available_api_engine() -> str | None:
    if os.environ.get("DEEPL_API_KEY"):
        return "deepl"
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
                "engine 'api' requested but none of DEEPL_API_KEY, MISTRAL_API_KEY "
                "or OPENAI_API_KEY is set"
            )
        return found
    if engine == "deepl":
        if not os.environ.get("DEEPL_API_KEY"):
            raise TranslationError("engine 'deepl' requested but DEEPL_API_KEY is not set")
        return "deepl"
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
    if resolved == "deepl":
        return _translate_deepl(texts, target, source)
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
        f"You are a professional literary translator specializing in song lyrics. "
        f"Translate each numbered {source_name} line into natural, idiomatic {target_name} "
        "as a skilled human translator would. Convey the meaning, mood and imagery freely; "
        "use idioms and word order a native speaker would use. Never produce a literal, "
        "word-for-word rendering. Keep each line short enough to stay singable. "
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


def _post_deepl(url: str, key: str, payload: dict, timeout: int = 120) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"DeepL-Auth-Key {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise TranslationError(f"DeepL API returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise TranslationError(f"DeepL API unreachable: {exc.reason}") from exc


def _translate_deepl(texts: list[str], target: str, source: str) -> list[str]:
    key = os.environ.get("DEEPL_API_KEY", "")
    if not key:
        raise TranslationError("engine 'deepl' requested but DEEPL_API_KEY is not set")
    url = DEEPL_FREE_URL if key.endswith(":fx") else DEEPL_PRO_URL
    try:
        return _deepl_context_batch(texts, target, source, key, url)
    except TranslationError as context_error:
        try:
            return _deepl_per_line(texts, target, source, key, url)
        except TranslationError:
            raise context_error
    except Exception as exc:
        raise TranslationError(f"DeepL context translation failed: {exc}") from exc


def _deepl_per_line(texts: list[str], target: str, source: str, key: str, url: str) -> list[str]:
    payload: dict = {"text": texts, "target_lang": target.upper()}
    if source:
        payload["source_lang"] = source.upper()
    body = _post_deepl(url, key, payload)
    try:
        results = [item["text"] for item in body["translations"]]
    except (KeyError, TypeError) as exc:
        raise TranslationError("unexpected DeepL API response") from exc
    if len(results) != len(texts):
        raise TranslationError(
            f"DeepL returned {len(results)} lines instead of {len(texts)}"
        )
    return results


def _deepl_context_batch(texts: list[str], target: str, source: str, key: str, url: str) -> list[str]:
    import html as html_lib
    import re as re_lib

    non_empty = [index for index, text in enumerate(texts) if text.strip()]
    if not non_empty:
        return list(texts)
    wrapped = "".join(f"<p>{html_lib.escape(texts[index])}</p>" for index in non_empty)
    payload: dict = {
        "text": [wrapped],
        "target_lang": target.upper(),
        "tag_handling": "html",
        "split_sentences": "0",
    }
    if source:
        payload["source_lang"] = source.upper()
    body = _post_deepl(url, key, payload)
    try:
        translated = body["translations"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslationError("unexpected DeepL API response") from exc
    parts = [part.strip() for part in re_lib.split(r"(?i)</?p>", translated)]
    parts = [html_lib.unescape(part) for part in parts if part]
    if len(parts) != len(non_empty):
        raise TranslationError(
            f"DeepL context translation mismatch: {len(parts)} Zeilen statt {len(non_empty)}"
        )
    results = list(texts)
    for index, part in zip(non_empty, parts):
        results[index] = part
    return results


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
