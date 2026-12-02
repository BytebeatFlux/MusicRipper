from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from core.model_paths import user_models_root

DAMP_REPOSITORY = "bogware/damp"
DAMP_RELEASE_API = "https://api.github.com/repos/bogware/damp/releases/latest"
DAMP_ASSET_NAME = "damp-windows-x64.zip"
DAMP_LICENSE = "AGPL-3.0"
USER_AGENT = "MusicRipper/0.55 (local optional mastering engine)"


def damp_root() -> Path:
    """Return the per-engine folder inside the configured central model library."""
    return user_models_root().expanduser() / "Mastering" / "DAMP"


def damp_paths() -> dict[str, Path]:
    root = damp_root()
    return {
        "root": root,
        "executable": root / "bin" / "damp.exe",
        "resource": root / "resource",
        "quality_cache": root / "resource" / "sound_quality2_cache",
        "install_info": root / "musicripper-install.json",
    }


def _is_file_or_dir(path: Path) -> bool:
    return path.is_file() or path.is_dir()


def _cache_has_payload(path: Path) -> bool:
    if path.is_file():
        return path.stat().st_size > 0
    if not path.is_dir():
        return False
    try:
        return any(child.is_file() and child.stat().st_size > 0 for child in path.rglob("*"))
    except OSError:
        return False


def damp_install_status() -> dict:
    paths = damp_paths()
    executable = paths["executable"]
    cache = paths["quality_cache"]
    installed = executable.is_file() and _cache_has_payload(cache)
    size = 0
    if installed:
        for path in paths["root"].rglob("*"):
            try:
                if path.is_file():
                    size += path.stat().st_size
            except OSError:
                continue
    version = ""
    try:
        info = json.loads(paths["install_info"].read_text(encoding="utf-8"))
        version = str(info.get("version", ""))
    except (OSError, ValueError, TypeError):
        pass
    missing = []
    if not executable.is_file():
        missing.append("DAMP-Windows-Programmdatei")
    if not _cache_has_payload(cache):
        missing.append("Sound-Quality-Modellcache")
    return {
        "installed": installed,
        "status": "Installiert" if installed else "Nicht installiert",
        "root": paths["root"],
        "executable": executable,
        "quality_cache": cache,
        "version": version,
        "size_bytes": size,
        "missing": missing,
        "license": DAMP_LICENSE,
    }


def _notify(callback: Callable[[str], None] | None, message: str) -> None:
    if callback:
        callback(message)


def _safe_extract(zip_path: Path, destination: Path) -> None:
    """Extract an official archive while rejecting absolute/path-traversal entries."""
    destination_resolved = destination.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            member = PurePosixPath(name)
            if member.is_absolute() or any(part in {"..", ""} for part in member.parts):
                raise RuntimeError(f"Unsicherer Pfad im DAMP-Archiv: {info.filename}")
            target = (destination / Path(*member.parts)).resolve()
            if target != destination_resolved and destination_resolved not in target.parents:
                raise RuntimeError(f"DAMP-Archiv enthält einen Pfad außerhalb des Zielordners: {info.filename}")
        archive.extractall(destination)


def install_damp(status_callback: Callable[[str], None] | None = None) -> Path:
    """Download and install the latest official Windows archive after UI consent.

    The caller is responsible for asking the user first. The release asset's
    SHA-256 digest from GitHub's release metadata is mandatory; no unverified
    archive is executed or extracted.
    """
    if os.name != "nt":
        raise RuntimeError("DAMP wird in MusicRipper derzeit nur auf Windows x64 unterstützt.")

    current = damp_install_status()
    if current["installed"]:
        _notify(status_callback, f"DAMP {current['version'] or ''} ist bereits lokal installiert.")
        return current["root"]

    root = current["root"]
    if root.exists() and any(root.iterdir()):
        raise RuntimeError(
            f"Der DAMP-Zielordner existiert bereits, ist aber unvollständig: {root}. "
            "Bitte den Inhalt erst prüfen; MusicRipper überschreibt nichts automatisch."
        )

    request = urllib.request.Request(
        DAMP_RELEASE_API,
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    _notify(status_callback, "Prüfe die aktuelle offizielle DAMP-Version auf GitHub ...")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            release = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Die DAMP-Versionsprüfung ist fehlgeschlagen: {type(exc).__name__}: {exc}") from exc

    version = str(release.get("tag_name", "")).strip()
    assets = release.get("assets") or []
    asset = next((item for item in assets if item.get("name") == DAMP_ASSET_NAME), None)
    if not version or asset is None:
        raise RuntimeError("Die neueste DAMP-Veröffentlichung enthält kein erwartetes Windows-x64-Archiv.")
    download_url = str(asset.get("browser_download_url", ""))
    if not download_url.startswith("https://github.com/bogware/damp/releases/download/"):
        raise RuntimeError("Die Downloadadresse des DAMP-Archivs stammt nicht aus dem offiziellen Release-Pfad.")
    digest = str(asset.get("digest") or "").lower()
    if digest.startswith("sha256:"):
        digest = digest.split(":", 1)[1]
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise RuntimeError(
            "GitHub stellt für das DAMP-Archiv keinen gültigen SHA-256-Prüfwert bereit. "
            "Der Download wurde aus Sicherheitsgründen nicht ausgeführt."
        )

    expected_size = int(asset.get("size") or 0)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="musicripper_damp_") as temp_name:
        temp_dir = Path(temp_name)
        archive_path = temp_dir / DAMP_ASSET_NAME
        download_request = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
        _notify(status_callback, f"Lade DAMP {version} herunter · offizielles Windows-x64-Paket ...")
        digest_state = hashlib.sha256()
        downloaded = 0
        try:
            with urllib.request.urlopen(download_request, timeout=60) as response, archive_path.open("wb") as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    output.write(block)
                    digest_state.update(block)
                    downloaded += len(block)
                    percent = int(downloaded * 100 / expected_size) if expected_size > 0 else 0
                    percent = max(0, min(100, percent))
                    if expected_size > 0:
                        _notify(status_callback,
                                f"DOWNLOAD_PROGRESS|{percent}|DAMP {version}: {downloaded / 1048576:.1f} / {expected_size / 1048576:.1f} MB geladen")
                    else:
                        _notify(status_callback,
                                f"DAMP {version}: {downloaded / 1048576:.1f} MB geladen ...")
        except Exception as exc:
            raise RuntimeError(f"DAMP-Download fehlgeschlagen: {type(exc).__name__}: {exc}") from exc

        actual_digest = digest_state.hexdigest().lower()
        if actual_digest != digest:
            raise RuntimeError(
                "Die SHA-256-Prüfung des DAMP-Archivs ist fehlgeschlagen. "
                "Das Archiv wurde verworfen und nicht entpackt."
            )
        if expected_size and downloaded != expected_size:
            raise RuntimeError(f"DAMP-Download unvollständig: {downloaded} von {expected_size} Bytes.")
        _notify(status_callback, "SHA-256-Prüfung bestanden · entpacke die lokale DAMP-Laufzeit ...")

        extract_dir = temp_dir / "extracted"
        extract_dir.mkdir()
        _safe_extract(archive_path, extract_dir)
        executable_candidates = list(extract_dir.rglob("damp.exe"))
        valid_roots = []
        for executable in executable_candidates:
            candidate_root = executable.parent.parent
            cache_candidates = (
                candidate_root / "resource" / "sound_quality2_cache",
                candidate_root / "sound_quality2_cache",
            )
            valid_cache = next((p for p in cache_candidates if _cache_has_payload(p)), None)
            if executable.parent.name.lower() == "bin" and valid_cache is not None:
                valid_roots.append((candidate_root, executable, valid_cache))
        if not valid_roots:
            raise RuntimeError("Das geprüfte DAMP-Archiv enthält nicht damp.exe und den ML-Sound-Quality-Cache.")
        source_root, source_executable, source_cache = valid_roots[0]

        staging = temp_dir / "validated_install"
        shutil.copytree(source_root, staging)
        executable_in_staging = staging / "bin" / "damp.exe"
        if not executable_in_staging.is_file():
            raise RuntimeError("Die DAMP-Programmdatei fehlt nach dem Entpacken.")
        cache_in_staging = staging / "resource" / "sound_quality2_cache"
        if not _cache_has_payload(cache_in_staging):
            alternate = staging / "sound_quality2_cache"
            if _cache_has_payload(alternate):
                (staging / "resource").mkdir(parents=True, exist_ok=True)
                shutil.move(str(alternate), str(cache_in_staging))
            else:
                raise RuntimeError("Der ML-Sound-Quality-Modellcache fehlt im DAMP-Paket.")

        _notify(status_callback, "Prüfe die DAMP-Programmdatei und den lokalen ML-Modellcache ...")
        probe = subprocess.run(
            [str(executable_in_staging), "--help"], cwd=str(staging),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
        output = (probe.stdout or "") + "\n" + (probe.stderr or "")
        if probe.returncode != 0 and "mastering_mode" not in output:
            raise RuntimeError("DAMP konnte nach dem Entpacken nicht gestartet werden: " + output[-1200:])

        shutil.move(str(staging), str(root))
        install_info = {
            "engine": "DAMP",
            "version": version,
            "repository": DAMP_REPOSITORY,
            "asset": DAMP_ASSET_NAME,
            "sha256": actual_digest,
            "license": DAMP_LICENSE,
            "installed_at_utc": datetime.now(timezone.utc).isoformat(),
            "mastering_mode": "mastering5",
        }
        paths = damp_paths()
        paths["install_info"].write_text(json.dumps(install_info, ensure_ascii=False, indent=2), encoding="utf-8")

    final_status = damp_install_status()
    if not final_status["installed"]:
        raise RuntimeError("DAMP wurde entpackt, besteht aber die abschließende Installationsprüfung nicht.")
    _notify(status_callback, f"DAMP {version} ist installiert und offline bereit: {root}")
    return root
