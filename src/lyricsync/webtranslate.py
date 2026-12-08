# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

TIMEOUT = 10
GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
_REQUEST_GAP = 0.15

_cache: dict[tuple[str, str, str], str | None] = {}


class WebTranslationError(RuntimeError):
    pass


def looks_english(text: str) -> bool:
    markers = {
        "the", "and", "a", "an", "i", "you", "me", "my", "we", "us", "it", "is",
        "are", "was", "were", "be", "been", "am", "to", "of", "in", "on", "at",
        "for", "with", "that", "this", "these", "those", "not", "no", "don", "do",
        "did", "can", "will", "just", "all", "but", "so", "oh", "yeah", "like",
        "love", "know", "never", "now", "when", "your", "she", "he", "they", "them",
        "what", "how", "get", "got", "go", "going", "gonna", "baby", "time", "one",
        "up", "down", "if", "as", "our", "out", "about", "there", "here", "have",
        "has", "had", "let", "cause", "because", "wanna", "day", "night", "heart",
    }
    words = []
    for raw in text.split():
        word = raw.strip(".,!?\"'()[]:;—-").lower().split("'")[0]
        if word:
            words.append(word)
    if not words:
        return False
    hits = sum(1 for word in words if word in markers or word.rstrip("s") in markers)
    return hits / len(words) >= 0.25


def _get_json(url: str) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": "lyricsync/0.2.0"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def _translate_google_alt(text: str, target: str, source: str) -> str | None:
    params = urllib.parse.urlencode(
        {"client": "dict-chrome-ex", "sl": source, "tl": target, "q": text}
    )
    try:
        data = _get_json(f"https://clients5.google.com/translate_a/t?{params}")
    except Exception:
        return None
    return _parse_alt_response(data)


def _parse_alt_response(data: object) -> str | None:
    if not isinstance(data, list) or not data:
        return None
    parts: list[str] = []
    for item in data:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, list) and item and isinstance(item[0], str):
            parts.append(item[0])
    result = " ".join(parts).strip()
    return result or None


def _translate_google(text: str, target: str, source: str) -> str | None:
    params = urllib.parse.urlencode(
        {"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text}
    )
    for host in ("translate.googleapis.com", "translate.google.com"):
        try:
            data = _get_json(f"https://{host}/translate_a/single?{params}")
        except Exception:
            continue
        try:
            segments = data[0]
            result = "".join(part[0] for part in segments if part and part[0])
            if result:
                return result
        except (TypeError, IndexError, KeyError):
            continue
    return None


def _translate_mymemory(text: str, target: str, source: str) -> str | None:
    if len(text) > 480:
        text = text[:480]
    params = urllib.parse.urlencode(
        {"q": text, "langpair": f"{source}|{target}"}
    )
    try:
        data = _get_json(f"{MYMEMORY_URL}?{params}")
    except Exception:
        return None
    try:
        if isinstance(data, dict) and data.get("responseData"):
            translated = data["responseData"].get("translatedText")
            if translated and data.get("responseStatus") == 200:
                return translated
    except AttributeError:
        return None
    return None


def translate_one(text: str, target: str = "de", source: str = "en") -> str | None:
    text = text.strip()
    if not text:
        return None
    key = (text, target, source)
    if key in _cache:
        return _cache[key]
    result = _translate_google_alt(text, target, source)
    if not result:
        result = _translate_google(text, target, source)
    if not result:
        result = _translate_mymemory(text, target, source)
    if result:
        _cache[key] = result
    return result


def translate_web(
    texts: list[str],
    target: str = "de",
    source: str = "en",
    progress=None,
    stop_check=None,
) -> list[str | None]:
    results: list[str | None] = []
    for index, text in enumerate(texts):
        if stop_check is not None and stop_check():
            raise WebTranslationError("abgebrochen")
        results.append(translate_one(text, target, source))
        if progress is not None:
            progress(index + 1, len(texts))
        time.sleep(_REQUEST_GAP)
    return results
