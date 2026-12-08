# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .lyrics import parse_lyrics_text
from .model import LyricLine

SEARCH_URL = "https://lrclib.net/api/search"
GET_URL = "https://lrclib.net/api/get"
USER_AGENT = "lyricsync/0.2.0 (https://github.com/EMBEOEL/lrc)"
TIMEOUT = 15


class LyricsFetchError(RuntimeError):
    pass


@dataclass
class LyricsResult:
    title: str
    artist: str
    album: str
    duration: float
    synced: bool
    raw: str

    def to_lines(self) -> list[LyricLine]:
        return parse_lyrics_text(self.raw)


def _request(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LyricsFetchError("Keine Treffer gefunden") from exc
        raise LyricsFetchError(f"Serverfehler (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise LyricsFetchError(f"Keine Internetverbindung: {exc.reason}") from exc
    except TimeoutError as exc:
        raise LyricsFetchError("Zeitüberschreitung bei der Suche") from exc


def _duration_of(entry: dict) -> float:
    value = entry.get("duration")
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    return 0.0


def _entry_to_result(entry: dict) -> LyricsResult | None:
    synced = (entry.get("syncedLyrics") or "").strip()
    plain = (entry.get("plainLyrics") or "").strip()
    raw = synced or plain
    if not raw:
        return None
    return LyricsResult(
        title=entry.get("trackName") or "?",
        artist=entry.get("artistName") or "?",
        album=entry.get("albumName") or "",
        duration=_duration_of(entry),
        synced=bool(synced),
        raw=raw,
    )


def search_lyrics(query: str, limit: int = 12) -> list[LyricsResult]:
    query = query.strip()
    if not query:
        return []
    url = f"{SEARCH_URL}?{urllib.parse.urlencode({'q': query})}"
    body = _request(url)
    try:
        entries = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LyricsFetchError("Unerwartete Serverantwort") from exc
    results: list[LyricsResult] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        result = _entry_to_result(entry)
        if result is not None:
            results.append(result)
        if len(results) >= limit:
            break
    return results


def search_precise(title: str, artist: str, album: str = "", duration: float = 0.0) -> list[LyricsResult]:
    title, artist = title.strip(), artist.strip()
    if not title or not artist:
        return []
    params: dict[str, str | float] = {"track_name": title, "artist_name": artist}
    if album:
        params["album_name"] = album
    if duration > 0:
        params["duration"] = round(duration)
    url = f"{GET_URL}?{urllib.parse.urlencode(params)}"
    try:
        body = _request(url)
    except LyricsFetchError:
        return search_lyrics(f"{artist} {title}")
    try:
        entry = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LyricsFetchError("Unerwartete Serverantwort") from exc
    result = _entry_to_result(entry) if isinstance(entry, dict) else None
    return [result] if result else []
