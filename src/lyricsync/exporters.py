# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

from .model import LyricLine


def _stamp(seconds: float | None) -> float:
    return seconds if seconds is not None else 0.0


def render_srt(lines: list[LyricLine]) -> str:
    blocks: list[str] = []
    index = 0
    for line in lines:
        if line.start is None:
            continue
        index += 1
        start = line.start
        end = line.end if line.end is not None and line.end > start else start + 3.0
        text = line.text
        if line.translation:
            text = f"{text}\\n{line.translation}"
        blocks.append(
            f"{index}\\n{_srt_time(start)} --> {_srt_time(end)}\\n{text}\\n"
        )
    return "\\n".join(blocks)


def _srt_time(seconds: float) -> str:
    total = max(int(round(seconds * 1000)), 0)
    hours = total // 3_600_000
    minutes = (total // 60_000) % 60
    secs = (total // 1000) % 60
    millis = total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def render_plain(lines: list[LyricLine]) -> str:
    out: list[str] = []
    for line in lines:
        out.append(line.text)
        if line.translation:
            out.append(line.translation)
    return "\\n".join(out) + "\\n"
