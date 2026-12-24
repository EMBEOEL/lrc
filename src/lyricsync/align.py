# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import re
from bisect import bisect_right
from difflib import SequenceMatcher

from .model import INSTRUMENTAL_SYMBOL, LyricLine, Word, is_instrumental_text

_TOKEN = re.compile(r"[a-z0-9äöüßáéíóúàèìòùâêîôûçñ']+")
MATCH_RATIO = 0.4
MIN_INSTRUMENTAL_GAP_SECONDS = 2.0


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def align_lines(
    lines: list[LyricLine], words: list[Word], duration: float | None = None
) -> list[LyricLine]:
    if not lines:
        return lines
    if not words:
        return _align_without_words(lines, duration)

    line_tokens = [tokenize(line.text) for line in lines]
    lyric_flat = [token for tokens in line_tokens for token in tokens]
    word_tokens = [token for word in words for token in tokenize(word.text)]

    lyric_owners: list[tuple[int, int]] = []
    for line_index, tokens in enumerate(line_tokens):
        for token_index in range(len(tokens)):
            lyric_owners.append((line_index, token_index))

    token_to_word: dict[int, int] = {}
    matcher = SequenceMatcher(None, lyric_flat, word_tokens, autojunk=False)
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            token_to_word[block.a + offset] = block.b + offset

    word_index = 0
    word_token_start: list[int] = []
    for word in words:
        word_token_start.append(word_index)
        word_index += len(tokenize(word.text))

    def word_for_token(word_pos: int) -> int:
        return max(bisect_right(word_token_start, word_pos) - 1, 0)

    matched_words: list[list[int]] = [[] for _ in lines]
    for lyric_pos, (line_index, _) in enumerate(lyric_owners):
        word_pos = token_to_word.get(lyric_pos)
        if word_pos is not None:
            matched_words[line_index].append(word_for_token(word_pos))

    for line_index, positions in enumerate(matched_words):
        line = lines[line_index]
        if line.start is not None:
            continue
        needed = max(1, int(len(line_tokens[line_index]) * MATCH_RATIO) or 1)
        if len(positions) >= needed:
            line.start = words[positions[0]].start
            line.end = words[positions[-1]].end
        else:
            line.start = None
            line.end = None

    _fill_missing(lines, duration)
    return lines


def _word_gaps(
    words: list[Word], duration: float, min_gap: float
) -> list[tuple[float, float]]:
    gaps: list[tuple[float, float]] = []
    cursor = 0.0
    for word in sorted(words, key=lambda item: item.start):
        start = max(0.0, min(word.start, duration))
        end = max(start, min(word.end, duration))
        if start > cursor and start - cursor >= min_gap:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    if duration > cursor and duration - cursor >= min_gap:
        gaps.append((cursor, duration))
    return gaps


def _subtract_line_intervals(
    start: float, end: float, lines: list[LyricLine]
) -> list[tuple[float, float]]:
    intervals = [(start, end)]
    for line in lines:
        if line.start is None:
            continue
        line_end = line.end if line.end is not None else line.start
        if line_end <= line.start:
            continue
        remaining: list[tuple[float, float]] = []
        for interval_start, interval_end in intervals:
            if line_end <= interval_start or line.start >= interval_end:
                remaining.append((interval_start, interval_end))
                continue
            if interval_start < line.start:
                remaining.append((interval_start, min(line.start, interval_end)))
            if line_end < interval_end:
                remaining.append((max(line_end, interval_start), interval_end))
        intervals = remaining
        if not intervals:
            break
    return intervals


def _overlaps_note(
    start: float,
    end: float,
    notes: list[LyricLine],
    min_gap: float,
) -> bool:
    for note in notes:
        if note.start is None:
            continue
        note_end = note.end if note.end is not None else note.start + min_gap
        if start < note_end and note.start < end:
            return True
    return False


def insert_instrumental_lines(
    lines: list[LyricLine],
    words: list[Word],
    duration: float,
    min_gap: float = MIN_INSTRUMENTAL_GAP_SECONDS,
) -> list[LyricLine]:
    if not words or duration <= 0:
        return lines
    lyric_lines = [line for line in lines if not is_instrumental_text(line.text)]
    if not lyric_lines:
        return lines

    minimum = max(0.01, min_gap)
    existing_notes = [line for line in lines if is_instrumental_text(line.text)]
    notes: list[LyricLine] = []
    for start, end in _word_gaps(words, duration, minimum):
        for gap_start, gap_end in _subtract_line_intervals(start, end, lyric_lines):
            if gap_end - gap_start < minimum:
                continue
            if _overlaps_note(gap_start, gap_end, existing_notes, minimum):
                continue
            note_start = round(gap_start, 2)
            note_end = round(gap_end, 2)
            if note_end > note_start:
                notes.append(
                    LyricLine(text=INSTRUMENTAL_SYMBOL, start=note_start, end=note_end)
                )

    if not notes:
        return lines
    lines[:] = sorted(
        [*lines, *notes],
        key=lambda line: (
            line.start is None,
            line.start if line.start is not None else 0.0,
        ),
    )
    return lines


def _align_without_words(lines: list[LyricLine], duration: float | None) -> list[LyricLine]:
    if duration is None or duration <= 0:
        return lines
    slot = duration / len(lines)
    for i, line in enumerate(lines):
        line.start = i * slot
        line.end = (i + 1) * slot
    return lines


def _fill_missing(lines: list[LyricLine], duration: float | None) -> None:
    timed = [i for i, line in enumerate(lines) if line.is_timed]
    if not timed:
        return _align_without_words(lines, duration)

    first, last = timed[0], timed[-1]
    if first > 0:
        slot = (lines[first].start or 0.0) / first
        for i in range(first):
            lines[i].start = i * slot
            lines[i].end = (i + 1) * slot
    if last < len(lines) - 1:
        prev_end = lines[last].end or lines[last].start or 0.0
        remaining = max(duration - prev_end, 1.0) if duration else 4.0 * (len(lines) - last - 1)
        slot = remaining / (len(lines) - last)
        for offset, i in enumerate(range(last + 1, len(lines)), start=1):
            lines[i].start = prev_end + offset * slot
            lines[i].end = prev_end + (offset + 1) * slot

    for a, b in zip(timed, timed[1:]):
        missing = list(range(a + 1, b))
        if not missing:
            continue
        gap_start = lines[a].end if lines[a].end is not None else lines[a].start or 0.0
        gap_end = lines[b].start if lines[b].start is not None else gap_start
        slot = (gap_end - gap_start) / (len(missing) + 1)
        for offset, i in enumerate(missing, start=1):
            lines[i].start = gap_start + offset * slot
            lines[i].end = gap_start + (offset + 0.5) * slot

    _clamp(lines)


def _clamp(lines: list[LyricLine]) -> None:
    previous_end = 0.0
    for line in lines:
        start = line.start if line.start is not None else previous_end
        end = line.end if line.end is not None else start + 1.0
        if start < previous_end:
            start = previous_end
            if end < start:
                end = start + 1.0
        line.start = start
        line.end = end
        previous_end = end
