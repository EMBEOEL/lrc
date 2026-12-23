from __future__ import annotations

import argparse
from pathlib import Path

from lyricsync import cli
from lyricsync.model import LyricLine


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


def test_add_translation_skips_instrumental_lines(monkeypatch):
    lines = [LyricLine(text="Hello"), LyricLine(text="♪")]
    seen = []

    def fake_translate(texts, target, source, engine):
        seen.extend(texts)
        return ["Hallo"]

    monkeypatch.setattr(cli, "translate_lines", fake_translate)

    cli._add_translation(lines, _translate_args())

    assert seen == ["Hello"]
    assert lines[0].translation == "Hallo"
    assert lines[1].translation is None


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


def _clear_args(**overrides):
    defaults = dict(file="", lang="de", empty=False, dry_run=False)
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def test_cmd_clear_deletes_lrc_and_translation_files(tmp_path):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n", encoding="utf-8")
    translation = tmp_path / "song.de.txt"
    translation.write_text("Hallo Welt\n", encoding="utf-8")
    other = tmp_path / "other.lrc"
    other.write_text("[00:10.00] Keep me\n", encoding="utf-8")

    exit_code = cli.cmd_clear(_clear_args(file=str(lrc)))

    assert exit_code == 0
    assert not lrc.exists()
    assert not translation.exists()
    assert other.exists()


def test_cmd_clear_with_lang_lrc_deletes_base_translation(tmp_path):
    lrc = tmp_path / "song.de.lrc"
    lrc.write_text("[00:10.00] Hallo Welt\n", encoding="utf-8")
    translation = tmp_path / "song.de.txt"
    translation.write_text("Hallo Welt\n", encoding="utf-8")

    exit_code = cli.cmd_clear(_clear_args(file=str(lrc)))

    assert exit_code == 0
    assert not lrc.exists()
    assert not translation.exists()


def test_cmd_clear_empty_truncates_instead_of_deleting(tmp_path):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n", encoding="utf-8")
    translation = tmp_path / "song.de.txt"
    translation.write_text("Hallo Welt\n", encoding="utf-8")

    exit_code = cli.cmd_clear(_clear_args(file=str(lrc), empty=True))

    assert exit_code == 0
    assert lrc.exists() and lrc.read_text(encoding="utf-8") == ""
    assert translation.exists() and translation.read_text(encoding="utf-8") == ""


def test_cmd_clear_dry_run_keeps_files(tmp_path, capsys):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:10.00] Hello world\n", encoding="utf-8")
    translation = tmp_path / "song.de.txt"
    translation.write_text("Hallo Welt\n", encoding="utf-8")

    exit_code = cli.cmd_clear(_clear_args(file=str(lrc), dry_run=True))

    assert exit_code == 0
    assert lrc.exists()
    assert translation.exists()
    listed = capsys.readouterr().out
    assert str(lrc) in listed
    assert str(translation) in listed


def test_cmd_clear_missing_file_returns_error(tmp_path):
    exit_code = cli.cmd_clear(_clear_args(file=str(tmp_path / "missing.lrc")))
    assert exit_code == 1
