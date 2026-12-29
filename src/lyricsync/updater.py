# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import io
import json
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import __version__

REPO = "EMBEOEL/lrc"
BRANCH = "main"
API_BASE = "https://api.github.com"
USER_AGENT = f"lyricsync/{__version__} (update-check)"
TIMEOUT = 20
SHA_FILE = ".lyricsync-installed-sha"


class UpdateError(RuntimeError):
    pass


@dataclass
class UpdateInfo:
    available: bool
    detail: str
    remote_sha: str | None = None


def _get_json(url: str) -> object:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"GitHub HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise UpdateError(f"GitHub nicht erreichbar: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("Unerwartete GitHub-Antwort") from exc


def _version_tuple(tag: str) -> tuple[int, ...] | None:
    digits = "".join(char if char.isdigit() or char == "." else " " for char in tag).split()
    if not digits:
        return None
    try:
        return tuple(int(part) for part in digits[0].split("."))
    except ValueError:
        return None


def get_remote_sha() -> str | None:
    data = _get_json(
        f"{API_BASE}/repos/{REPO}/commits?path=src/lyricsync&per_page=1"
    )
    try:
        return data[0]["sha"]
    except (TypeError, IndexError, KeyError) as exc:
        raise UpdateError("Unerwartete GitHub-Antwort") from exc


def get_latest_release_tag() -> str | None:
    try:
        data = _get_json(f"{API_BASE}/repos/{REPO}/releases/latest")
    except UpdateError:
        return None
    if isinstance(data, dict):
        tag = data.get("tag_name")
        if isinstance(tag, str):
            return tag
    return None


def _local_sha(app_root: Path) -> str | None:
    git_dir = app_root / ".git"
    if git_dir.exists():
        import subprocess

        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=app_root,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
    sha_file = app_root / SHA_FILE
    if sha_file.exists():
        return sha_file.read_text(encoding="utf-8").strip() or None
    return None


def _extract_version(text: str) -> str | None:
    match = re.search(r'^(__)?version(__)?\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    return match.group(3) if match else None


def _read_version(path: Path) -> str | None:
    try:
        return _extract_version(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None


def fetch_remote_version() -> str | None:
    url = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/src/lyricsync/__init__.py"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return _extract_version(response.read().decode("utf-8", "replace"))
    except Exception:
        return None


def is_newer(remote_version: str | None, local_version: str) -> bool:
    remote = _version_tuple(remote_version or "")
    local = _version_tuple(local_version)
    if remote is None or local is None:
        return False
    return remote > local


def check_for_update(app_root: Path | None = None) -> UpdateInfo:
    app_root = Path(app_root) if app_root else _guess_app_root()
    remote_sha = get_remote_sha()
    release_tag = get_latest_release_tag()
    local_version = _version_tuple(__version__)
    remote_version_text = fetch_remote_version()
    if _version_tuple(remote_version_text or "") is None:
        remote_version_text = release_tag
    if not is_newer(remote_version_text, __version__):
        return UpdateInfo(
            available=False,
            detail=(
                f"Du verwendest bereits die aktuelle Version (v{__version__}). "
                "Ein Downgrade wird nicht installiert."
            ),
            remote_sha=remote_sha,
        )
    if release_tag and local_version is not None:
        release_version = _version_tuple(release_tag)
        if release_version is not None and release_version > local_version:
            return UpdateInfo(
                available=True,
                detail=f"Neue Version {release_tag} verfügbar (aktuell: v{__version__}).",
                remote_sha=remote_sha,
            )
    local_sha = _local_sha(app_root)
    if local_sha and remote_sha and local_sha != remote_sha:
        return UpdateInfo(
            available=True,
            detail="Updates aus dem Repository verfügbar.",
            remote_sha=remote_sha,
        )
    if not local_sha:
        return UpdateInfo(
            available=False,
            detail="Installationsstand unbekannt – vergleiche manuell mit dem Repository.",
            remote_sha=remote_sha,
        )
    return UpdateInfo(available=False, detail="Du verwendest bereits die aktuelle Version.")


def _download_zipball() -> bytes:
    url = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except Exception as exc:
        raise UpdateError(f"Download fehlgeschlagen: {exc}") from exc


def apply_update(app_root: Path | None = None, log=None) -> str:
    app_root = Path(app_root) if app_root else _guess_app_root()
    remote_sha = get_remote_sha()
    payload = _download_zipball()

    def say(message: str) -> None:
        if log is not None:
            log(message)

    say("Entpacke Update ...")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                archive.extractall(tmp)
        except zipfile.BadZipFile as exc:
            raise UpdateError("Heruntergeladenes Archiv ist beschädigt") from exc
        extracted = [entry for entry in Path(tmp).iterdir() if entry.is_dir()]
        if not extracted:
            raise UpdateError("Archiv enthält keine Dateien")
        source_root = extracted[0]
        remote_version = _read_version(source_root / "src" / "lyricsync" / "__init__.py")
        if not is_newer(remote_version, __version__):
            raise UpdateError(
                "Update abgelehnt: Die Quelle ist nicht neuer als die "
                f"Installation (Quelle: v{remote_version or 'unbekannt'}, "
                f"installiert: v{__version__}). Es wurde nichts verändert."
            )
        for relative in ("src/lyricsync", "pyproject.toml", "README.md", "tests"):
            origin = source_root / relative
            if not origin.exists():
                continue
            target = app_root / relative
            if target.exists() and target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            if origin.is_dir():
                shutil.copytree(origin, target)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, target)
    (app_root / SHA_FILE).write_text(remote_sha or "", encoding="utf-8")
    say("Update installiert.")
    return remote_sha or ""


def _guess_app_root() -> Path:
    return Path(__file__).resolve().parents[2]


def app_root() -> Path:
    return _guess_app_root()


def relaunch_command(
    app_root: Path | None = None, cmdline_path: Path | None = None
) -> list[str]:
    app_root = Path(app_root) if app_root else _guess_app_root()
    start_script = app_root / "start.sh"
    if start_script.exists():
        return ["bash", str(start_script)]
    cmdline_file = Path(cmdline_path) if cmdline_path else Path("/proc/self/cmdline")
    if cmdline_file.exists():
        parts = cmdline_file.read_bytes().split(b"\0")
        argv = [part.decode("utf-8", "replace") for part in parts if part]
        if argv:
            return argv
    return [sys.executable, "-m", "lyricsync", "gui"]
