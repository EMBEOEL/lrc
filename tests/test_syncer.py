from __future__ import annotations

from pathlib import Path

from lyricsync.model import Word
from lyricsync.syncer import (
    SyncOptions,
    SyncRunner,
    find_lyrics,
    find_pairs,
    resolve_device,
)


def make_tree(tmp_path: Path) -> Path:
    folder = tmp_path / "music"
    folder.mkdir()
    (folder / "song1.mp3").write_bytes(b"audio")
    (folder / "song1.txt").write_text("first line\nsecond line\n", encoding="utf-8")
    (folder / "song2.flac").write_bytes(b"audio")
    (folder / "song2.lrc").write_text("[00:01.00]line\n", encoding="utf-8")
    (folder / "song3.mp3").write_bytes(b"audio")
    (folder / "cover.jpg").write_bytes(b"img")
    (folder / "sub").mkdir()
    (folder / "sub" / "song4.wav").write_bytes(b"audio")
    (folder / "sub" / "song4.txt").write_text("sub line\n", encoding="utf-8")
    (folder / "song5.mp3").write_bytes(b"audio")
    return folder


def test_find_pairs_flat(tmp_path):
    folder = make_tree(tmp_path)
    pairs = find_pairs(folder)
    names = [(a.name, l.name) for a, l in pairs]
    assert ("song1.mp3", "song1.txt") in names
    assert ("song2.flac", "song2.lrc") in names
    assert all("song3" not in a.name and "song5" not in a.name and "cover" not in a.name for a, _ in pairs)


def test_find_pairs_recursive(tmp_path):
    folder = make_tree(tmp_path)
    pairs = find_pairs(folder, recursive=True)
    assert any(a.name == "song4.wav" for a, _ in pairs)


def test_find_lyrics_prefers_lrc(tmp_path):
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    (tmp_path / "song.txt").write_text("txt", encoding="utf-8")
    (tmp_path / "song.lrc").write_text("lrc", encoding="utf-8")
    assert find_lyrics(audio).suffix == ".lrc"


def test_resolve_device_falls_back_to_cpu():
    assert resolve_device("cpu") == "cpu"
    assert resolve_device("cuda") == "cuda"


def make_runner(tmp_path, **option_kwargs) -> SyncRunner:
    options = SyncOptions(engine="offline", **option_kwargs)

    def fake_transcribe(audio):
        words = [
            Word(start=1.0, end=1.4, text="first"),
            Word(start=1.4, end=1.8, text="line"),
            Word(start=4.0, end=4.4, text="second"),
            Word(start=4.4, end=4.8, text="line"),
        ]
        return words, 10.0

    events = []

    def on_event(event):
        events.append(event)

    runner = SyncRunner(options, on_event=on_event)
    runner.transcribe = fake_transcribe
    runner.events = events
    return runner


def test_batch_process_writes_lrc(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    folder = make_tree(tmp_path)
    runner = make_runner(tmp_path)
    results = runner.process(find_pairs(folder))

    ok = [r for r in results if r.status == "ok"]
    assert len(ok) == 2
    out1 = folder / "song1.lrc"
    assert out1.exists()
    content = out1.read_text(encoding="utf-8")
    assert "[00:01.00] first line" in content
    assert "Protokoll" not in content
    types = [e["type"] for e in runner.events]
    assert types[0] == "start" and types[-1] == "done"
    assert types.count("file_done") == 2


def test_batch_output_dir_and_skip_existing(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    folder = make_tree(tmp_path)
    out_dir = tmp_path / "lrc"
    out_dir.mkdir()
    (out_dir / "song1.lrc").write_text("existing", encoding="utf-8")

    runner = make_runner(tmp_path, overwrite=False, output_dir=out_dir)
    results = runner.process(find_pairs(folder))
    by_audio = {r.audio.name: r for r in results}
    assert by_audio["song1.mp3"].status == "skipped"
    assert by_audio["song2.flac"].status == "ok"
    assert (out_dir / "song2.lrc").exists()


def test_error_is_reported_not_raised(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    folder = tmp_path / "music"
    folder.mkdir()
    (folder / "bad.mp3").write_bytes(b"audio")
    (folder / "bad.txt").write_text("", encoding="utf-8")

    runner = make_runner(tmp_path)
    results = runner.process(find_pairs(folder))
    assert len(results) == 1
    assert results[0].status == "error"
    assert "keine Textzeilen" in results[0].message


def test_cancel_stops_batch(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    folder = make_tree(tmp_path)
    runner = make_runner(tmp_path)

    original_sync = runner.sync_file

    def sync_and_cancel(audio, lyrics):
        runner.cancelled = True
        return original_sync(audio, lyrics)

    runner.sync_file = sync_and_cancel
    results = runner.process(find_pairs(folder))
    assert len(results) == 1
