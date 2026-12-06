from __future__ import annotations

import argparse
from pathlib import Path

from lyricsync import cli


def _translate_args(**overrides):
    defaults = dict(
        lyrics="",
        output=None,
        lang="de",
        source="en",
        engine="api",
        offset=0.0,
        title=None,
        translation_output=None,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def test_cmd_translate_writes_translation_file_by_default(tmp_path, monkeypatch):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n[00:15.00] Goodbye\n", encoding="utf-8")
    monkeypatch.setattr(
        cli, "translate_lines", lambda texts, target, source, engine: ["Hallo Welt", "Auf Wiedersehen"]
    )
    out = tmp_path / "song.de.lrc"

    exit_code = cli.cmd_translate(_translate_args(lyrics=str(lrc), output=str(out)))

    assert exit_code == 0
    rendered = out.read_text(encoding="utf-8")
    assert "Hallo Welt" in rendered
    assert "Auf Wiedersehen" in rendered
    assert (tmp_path / "song.de.txt").read_text(encoding="utf-8") == "Hallo Welt\nAuf Wiedersehen\n"


def test_cmd_translate_writes_translation_file_to_custom_path(tmp_path, monkeypatch):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n", encoding="utf-8")
    monkeypatch.setattr(cli, "translate_lines", lambda texts, target, source, engine: ["Hallo Welt"])
    out = tmp_path / "song.de.lrc"
    translation_out = tmp_path / "custom" / "text.txt"
    translation_out.parent.mkdir()

    exit_code = cli.cmd_translate(
        _translate_args(lyrics=str(lrc), output=str(out), translation_output=str(translation_out))
    )

    assert exit_code == 0
    assert translation_out.read_text(encoding="utf-8") == "Hallo Welt\n"


def test_cmd_translate_without_translations_writes_no_file(tmp_path, monkeypatch):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n", encoding="utf-8")
    monkeypatch.setattr(cli, "translate_lines", lambda texts, target, source, engine: [""])
    out = tmp_path / "song.de.lrc"

    exit_code = cli.cmd_translate(_translate_args(lyrics=str(lrc), output=str(out)))

    assert exit_code == 0
    assert out.exists()
    assert not (tmp_path / "song.de.txt").exists()
