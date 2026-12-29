from __future__ import annotations

import io
import sys
import zipfile

import pytest

from lyricsync import updater


def _make_zip(version: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repo-main/pyproject.toml", 'dynamic = ["version"]\n')
        archive.writestr("repo-main/src/lyricsync/__init__.py", "__version__ = '" + version + "'\n")
    return buffer.getvalue()


def test_is_newer_compares_versions():
    assert updater.is_newer("0.2.0", "0.1.0")
    assert updater.is_newer("v0.10.0", "0.9.0")
    assert not updater.is_newer("0.1.0", "0.2.0")
    assert not updater.is_newer("0.2.0", "0.2.0")
    assert not updater.is_newer(None, "0.2.0")
    assert not updater.is_newer("garbage", "0.2.0")


def test_extract_version_from_pyproject():
    text = '[project]\nname = "lyricsync"\nversion = "0.2.0"\n'
    assert updater._extract_version(text) == "0.2.0"
    assert updater._extract_version("no version here") is None


def test_extract_version_from_init():
    text = '"""lyricsync"""\n\n__version__ = "0.2.0"\n'
    assert updater._extract_version(text) == "0.2.0"
    assert updater._extract_version("__version__ = '1.2.3'") == "1.2.3"
    assert updater._extract_version("something = '0.1.0'") is None


def test_apply_update_rejects_downgrade(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "_download_zipball", lambda: _make_zip("0.1.0"))
    monkeypatch.setattr(updater, "get_remote_sha", lambda: "deadbeef")
    with pytest.raises(updater.UpdateError, match="abgelehnt"):
        updater.apply_update(tmp_path)
    assert not (tmp_path / "src").exists()
    assert not (tmp_path / updater.SHA_FILE).exists()


def test_apply_update_installs_newer_version(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "_download_zipball", lambda: _make_zip("99.0.0"))
    monkeypatch.setattr(updater, "get_remote_sha", lambda: "feedface")
    result = updater.apply_update(tmp_path)
    assert result == "feedface"
    assert (tmp_path / "src" / "lyricsync" / "__init__.py").exists()
    assert (tmp_path / updater.SHA_FILE).read_text(encoding="utf-8") == "feedface"


def test_check_for_update_refuses_downgrade(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "get_remote_sha", lambda: "deadbeef")
    monkeypatch.setattr(updater, "get_latest_release_tag", lambda: None)
    monkeypatch.setattr(updater, "fetch_remote_version", lambda: "0.1.0")
    info = updater.check_for_update(tmp_path)
    assert not info.available
    assert "aktuelle Version" in info.detail


def test_check_for_update_uses_release_when_main_version_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "get_remote_sha", lambda: "deadbeef")
    monkeypatch.setattr(updater, "get_latest_release_tag", lambda: "v99.0.0")
    monkeypatch.setattr(updater, "fetch_remote_version", lambda: None)

    info = updater.check_for_update(tmp_path)

    assert info.available
    assert "v99.0.0" in info.detail
    assert info.remote_sha == "deadbeef"


def test_pyproject_compat_version_matches_init():
    import re
    from pathlib import Path

    from lyricsync import __version__

    pyproject = Path(updater.__file__).resolve().parents[2] / "pyproject.toml"
    if not pyproject.exists():
        pytest.skip("pyproject.toml nicht gefunden (Installation ohne Quellbaum)")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None, "Kompatibilitäts-Version in pyproject.toml fehlt"
    assert match.group(1) == __version__


def test_relaunch_command_uses_start_script(tmp_path):
    start_script = tmp_path / "start.sh"
    start_script.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    assert updater.relaunch_command(app_root=tmp_path) == ["bash", str(start_script)]


def test_relaunch_command_prefers_original_cmdline(tmp_path):
    cmdline = tmp_path / "cmdline"
    cmdline.write_bytes(b"/usr/bin/python3\x00-m\x00lyricsync\x00gui\x00")
    assert updater.relaunch_command(app_root=tmp_path, cmdline_path=cmdline) == [
        "/usr/bin/python3",
        "-m",
        "lyricsync",
        "gui",
    ]


def test_relaunch_command_fallback_without_start_script(tmp_path):
    missing = tmp_path / "missing"
    command = updater.relaunch_command(app_root=tmp_path, cmdline_path=missing)
    assert command == [sys.executable, "-m", "lyricsync", "gui"]
