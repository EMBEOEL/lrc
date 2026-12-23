# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TARGET_RATE = 22050
FRAME_SIZE = 2048
HOP_SIZE = 512
MIN_VOICE_SECONDS = 0.30
MERGE_GAP_SECONDS = 0.40
SILENCE_DB = -60.0
VOCAL_BAND = (300.0, 3500.0)
VOCAL_EXCESS_DB = 6.0
FLOOR_SECONDS = 20.0


class AudioError(RuntimeError):
    pass


def load_mono(path: str | Path, rate: int = TARGET_RATE) -> tuple[np.ndarray, int]:
    try:
        import av
    except ImportError as exc:
        raise AudioError("PyAV nicht installiert: pip install av") from exc
    try:
        container = av.open(str(path))
    except Exception as exc:
        raise AudioError(f"Audiodatei konnte nicht geöffnet werden: {path}") from exc
    stream = container.streams.audio
    if not stream:
        container.close()
        raise AudioError("Keine Audiospur gefunden")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
    chunks: list[np.ndarray] = []
    try:
        for frame in container.decode(stream[0]):
            for resampled in resampler.resample(frame):
                data = resampled.to_ndarray().reshape(-1)
                if data.size:
                    chunks.append(data)
    except Exception as exc:
        container.close()
        raise AudioError(f"Audiodatei konnte nicht dekodiert werden: {exc}") from exc
    container.close()
    if not chunks:
        raise AudioError("Audiodatei enthält keine Audiodaten")
    pcm = np.concatenate(chunks)
    return pcm.astype(np.float32) / 32768.0, rate


@dataclass
class VoiceAnalysis:
    duration: float
    envelope: np.ndarray
    envelope_times: np.ndarray
    voice_segments: list[tuple[float, float]]


def to_db(rms: np.ndarray) -> np.ndarray:
    db = 20.0 * np.log10(np.maximum(rms, 1e-8))
    return np.maximum(db, SILENCE_DB)


def analyze_voice(path: str | Path, rate: int = TARGET_RATE) -> VoiceAnalysis:
    audio, sr = load_mono(path, rate)
    duration = len(audio) / sr
    if len(audio) < FRAME_SIZE:
        rms = np.sqrt(np.mean(audio ** 2)) if audio.size else 0.0
        envelope = np.array([max(rms, 1e-8)])
        envelope_times = np.array([duration / 2])
        segments = detect_voice_segments(to_db(envelope), envelope_times)
        return VoiceAnalysis(
            duration=duration,
            envelope=envelope,
            envelope_times=envelope_times,
            voice_segments=segments,
        )

    spectrum = _stft(audio)
    freqs = np.fft.rfftfreq(FRAME_SIZE, 1.0 / sr)
    mid = _band_energy(spectrum, freqs, *VOCAL_BAND)
    times = (np.arange(spectrum.shape[0]) * HOP_SIZE + FRAME_SIZE / 2) / sr
    db = 10.0 * np.log10(np.maximum(mid, 1e-12))
    floor_window = int(round(FLOOR_SECONDS * sr / HOP_SIZE))
    floor = _rolling_min(db, floor_window)
    rough_excess = np.maximum(db - floor, 0.0)

    rough = detect_voice_segments(rough_excess, times, threshold=VOCAL_EXCESS_DB)
    vocal_mask = np.zeros(times.shape, dtype=bool)
    for start, end in rough:
        vocal_mask[(times >= start) & (times <= end)] = True
    masked_db = np.where(vocal_mask, np.inf, db)
    bed = _rolling_min(masked_db, floor_window)
    fallback_bed = float(np.median(db[~vocal_mask])) if (~vocal_mask).any() else float(np.median(db))
    bed = np.where(np.isfinite(bed), bed, fallback_bed)
    excess = np.maximum(db - bed, 0.0)
    segments = detect_voice_segments(excess, times, threshold=VOCAL_EXCESS_DB)
    return VoiceAnalysis(
        duration=duration,
        envelope=excess,
        envelope_times=times,
        voice_segments=segments,
    )


def _stft(audio: np.ndarray) -> np.ndarray:
    window = np.hanning(FRAME_SIZE)
    frames = 1 + (len(audio) - FRAME_SIZE) // HOP_SIZE
    strided = np.lib.stride_tricks.as_strided(
        audio,
        shape=(frames, FRAME_SIZE),
        strides=(audio.strides[0] * HOP_SIZE, audio.strides[0]),
    )
    return np.fft.rfft(strided * window, axis=1)


def _band_energy(spectrum: np.ndarray, freqs: np.ndarray, lo: float, hi: float) -> np.ndarray:
    mask = (freqs >= lo) & (freqs <= hi)
    return (np.abs(spectrum[:, mask]) ** 2).sum(axis=1)


def _rolling_min(values: np.ndarray, window: int) -> np.ndarray:
    if values.size == 0:
        return values
    window = max(window, 1)
    if window <= 1 or values.size <= window:
        return np.full_like(values, values.min())
    padded = np.concatenate([np.full(window - 1, values[0]), values])
    windows = np.lib.stride_tricks.sliding_window_view(padded, window)
    return windows.min(axis=1)


def detect_voice_segments(
    db: np.ndarray, times: np.ndarray, threshold: float | None = None
) -> list[tuple[float, float]]:
    if db.size == 0:
        return []
    if threshold is None:
        low = float(np.percentile(db, 25))
        high = float(np.percentile(db, 95))
        threshold = low + 0.30 * (high - low)
    active = db > threshold
    segments: list[tuple[float, float]] = []
    start_index: int | None = None
    for index, flag in enumerate(active):
        if flag and start_index is None:
            start_index = index
        elif not flag and start_index is not None:
            segments.append((times[start_index], times[index]))
            start_index = None
    if start_index is not None:
        segments.append((times[start_index], float(times[-1])))

    merged: list[list[float]] = []
    for start, end in segments:
        if merged and start - merged[-1][1] <= MERGE_GAP_SECONDS:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    return [
        (start, end)
        for start, end in merged
        if end - start >= MIN_VOICE_SECONDS
    ]


def _allocate_line_counts(count: int, spans: list[float]) -> list[int]:
    if count <= 0 or not spans:
        return [0] * len(spans)
    if count <= len(spans):
        counts = [0] * len(spans)
        order = sorted(range(len(spans)), key=lambda index: spans[index], reverse=True)
        for index in order[:count]:
            counts[index] = 1
        return counts

    counts = [1] * len(spans)
    remaining = count - len(spans)
    total = sum(spans)
    if total > 0:
        exact = [remaining * max(span, 0.0) / total for span in spans]
    else:
        exact = [remaining / len(spans)] * len(spans)
    extra = [int(value) for value in exact]
    counts = [base + additional for base, additional in zip(counts, extra)]
    left = count - sum(counts)
    order = sorted(
        range(len(spans)),
        key=lambda index: exact[index] - extra[index],
        reverse=True,
    )
    for index in order[:left]:
        counts[index] += 1
    return counts


def distribute_lines_over_segments(
    count: int, segments: list[tuple[float, float]], duration: float
) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    if not segments:
        slot = duration / count if duration > 0 else 1.0
        return [(i * slot, (i + 1) * slot) for i in range(count)]

    spans = [end - start for start, end in segments]
    allocations = _allocate_line_counts(count, spans)

    result: list[tuple[float, float]] = []
    for (start, end), slots in zip(segments, allocations):
        if slots <= 0:
            continue
        slot = (end - start) / slots
        for i in range(slots):
            result.append((start + i * slot, start + (i + 1) * slot))
    return result[:count]


BREATH_SECONDS = 0.35
MAX_EXTRA_PAUSE = 1.5

_VOWELS = re.compile(r"[aeiouyäöüáéíóúàèìòùâêîôûæœåø]+")


def estimate_line_duration(text: str) -> float:
    stripped = text.strip()
    syllables = len(_VOWELS.findall(stripped.lower()))
    if syllables == 0:
        words = [word for word in re.split(r"\s+", stripped) if word]
        syllables = max(len(words), 1)
    return max(0.9, 0.30 * syllables + 0.4)


def align_by_voice(
    lines: list,
    segments: list[tuple[float, float]],
    duration: float,
) -> list:
    if not lines:
        return lines
    if not segments:
        slots = distribute_lines_over_segments(len(lines), [], duration)
        for line, (start, end) in zip(lines, slots):
            line.start = start
            line.end = end
        return lines

    estimates = [estimate_line_duration(line.text) for line in lines]
    spans = [end - start for start, end in segments]
    allocations = _allocate_line_counts(len(lines), spans)

    index = 0
    for (start, end), group_size in zip(segments, allocations):
        if index >= len(lines):
            break
        if group_size <= 0:
            continue
        group = lines[index:index + group_size]
        durations = estimates[index:index + len(group)]
        index += len(group)
        segment_length = end - start
        count = len(group)
        breath = BREATH_SECONDS if count > 1 else 0.0
        needed = sum(durations) + breath * (count - 1)
        if needed > segment_length:
            scale = segment_length / needed
            durations = [d * scale for d in durations]
            breath *= scale
            spare = 0.0
        else:
            spare = min((segment_length - needed) / count, MAX_EXTRA_PAUSE)
        cursor = start
        for line, line_duration in zip(group, durations):
            line.start = round(cursor, 2)
            line.end = round(cursor + line_duration, 2)
            cursor += line_duration + breath + spare

    last_end = segments[-1][1]
    for offset, line in enumerate(lines[index:]):
        fallback = min(last_end + offset * 3.0, max(duration - 1.0, 0.0))
        line.start = fallback
        line.end = fallback + 3.0
    return lines
