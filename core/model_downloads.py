from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Callable

from core.model_paths import user_models_root

StatusCallback = Callable[[str], None] | None

# Spotify Basic Pitch 0.4.0 ONNX model, pinned to an immutable upstream commit.
# The model is a separate, user-downloaded asset and is never part of MusicRipper.
BASIC_PITCH_MODEL_URL = (
    "https://raw.githubusercontent.com/spotify/basic-pitch/"
    "9991303bba609a3b93089d13ec80d1d495083596/"
    "basic_pitch/saved_models/icassp_2022/nmp.onnx"
)
BASIC_PITCH_MODEL_SHA256 = "2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec"
BASIC_PITCH_MODEL_SIZE = 230_444


class ModelDownloadCancelled(RuntimeError):
    """Raised when the user explicitly cancels a model download."""


def _check_cancel(cancel_event) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise ModelDownloadCancelled("Modelldownload vom Benutzer abgebrochen. Ein eventuell vorhandener Teil-Download bleibt für einen späteren Fortsetzungsversuch erhalten.")


def _report(callback: StatusCallback, text: str) -> None:
    if callback:
        callback(text)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _basic_pitch_path(root: Path) -> Path:
    return root / "BasicPitch" / "ONNX" / "nmp.onnx"


def _download_basic_pitch_model(root: Path, *, status_callback: StatusCallback = None, cancel_event=None) -> Path:
    """Download Spotify's pinned Basic Pitch ONNX weights into the user's model library."""
    import requests

    target = _basic_pitch_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        current_hash = _sha256_file(target)
        if current_hash == BASIC_PITCH_MODEL_SHA256:
            _report(status_callback, "Basic Pitch ONNX ist bereits vorhanden und SHA-256-geprüft.")
            return target

    temporary = target.with_name(target.name + ".download")
    if temporary.exists():
        temporary.unlink()
    _report(status_callback, "Lade Spotify Basic Pitch ONNX-Modell aus der festgelegten offiziellen Quellversion ...")
    digest = hashlib.sha256()
    downloaded = 0
    try:
        with requests.get(BASIC_PITCH_MODEL_URL, stream=True, timeout=(20, 120)) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length") or BASIC_PITCH_MODEL_SIZE)
            with temporary.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    _check_cancel(cancel_event)
                    if not chunk:
                        continue
                    handle.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    percent = int(min(100, downloaded * 100 / max(1, total)))
                    _report(status_callback, f"DOWNLOAD_PROGRESS|{percent}|Basic Pitch ONNX: {downloaded / 1024:.0f} KB / {total / 1024:.0f} KB")
        actual_hash = digest.hexdigest()
        if downloaded != BASIC_PITCH_MODEL_SIZE:
            raise RuntimeError(
                f"Basic-Pitch-Modell hat eine unerwartete Dateigröße ({downloaded} statt {BASIC_PITCH_MODEL_SIZE} Bytes)."
            )
        if actual_hash != BASIC_PITCH_MODEL_SHA256:
            raise RuntimeError(
                "SHA-256-Prüfung des Basic-Pitch-Modells fehlgeschlagen. "
                "Die Datei wurde verworfen; prüfe die offizielle Downloadquelle."
            )
        _check_cancel(cancel_event)
        os.replace(temporary, target)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    _report(status_callback, "DOWNLOAD_PROGRESS|100|Basic Pitch ONNX geprüft und gespeichert.")
    return target


def _catalog_entry(model_id: str, root: Path):
    entries = {
        "qwen3-asr:0.6b": ("Qwen/Qwen3-ASR-0.6B", root / "Transcription" / "Qwen3-ASR" / "qwen3-asr-0.6b", "model", "asr"),
        "qwen3-asr:1.7b": ("Qwen/Qwen3-ASR-1.7B", root / "Transcription" / "Qwen3-ASR" / "qwen3-asr-1.7b", "model", "asr"),
        "whisper:large-v3-turbo": ("Systran/faster-whisper-large-v3-turbo", root / "Whisper" / "Large-v3-Turbo", "model", "whisper"),
        "whisper:large-v3": ("Systran/faster-whisper-large-v3", root / "Whisper" / "Large-v3", "model", "whisper"),
        "whisper:medium": ("Systran/faster-whisper-medium", root / "Whisper" / "Medium", "model", "whisper"),
    }
    if model_id not in entries:
        raise ValueError(f"Für {model_id} ist kein Download hinterlegt.")
    return entries[model_id]


def model_local_path(model_id: str) -> Path:
    """The single canonical destination path used by UI, downloader and inference."""
    root = user_models_root()
    if model_id == "basic_pitch":
        return _basic_pitch_path(root)
    return _catalog_entry(model_id, root)[1]


def model_download_state(model_id: str) -> tuple[bool, int, str]:
    """Return (downloaded, total bytes, detail) using model-specific completeness rules."""
    try:
        target = model_local_path(model_id)
    except ValueError:
        return False, 0, "Unbekanntes Modell"
    if model_id == "basic_pitch":
        if not target.is_file():
            return False, 0, "Nicht heruntergeladen"
        size = target.stat().st_size
        if size != BASIC_PITCH_MODEL_SIZE:
            return False, size, "Dateigröße stimmt nicht – bitte Modell erneut herunterladen"
        if _sha256_file(target) != BASIC_PITCH_MODEL_SHA256:
            return False, size, "SHA-256 stimmt nicht – Modell wird nicht verwendet"
        return True, size, "Vollständig heruntergeladen · SHA-256 geprüft"
    files = [p for p in target.rglob("*") if p.is_file() and not p.name.startswith(".")] if target.is_dir() else []
    weight_exts = {".safetensors", ".bin", ".pt", ".pth", ".onnx"}
    weights = [p for p in files if p.suffix.lower() in weight_exts]
    total = sum(p.stat().st_size for p in files)
    names = {p.name for p in files}
    if model_id.startswith("qwen3-asr:"):
        config_ok = "config.json" in names
        tokenizer_ok = bool(names.intersection({"tokenizer.json", "vocab.json", "merges.txt"}))
        ready = bool(weights and config_ok and tokenizer_ok)
        detail = "Vollständig heruntergeladen" if ready else "Unvollständig – Download fortsetzen"
    elif model_id.startswith("whisper:"):
        ready = "model.bin" in names and "config.json" in names
        detail = "Vollständig heruntergeladen" if ready else "Unvollständig – Download fortsetzen"
    else:
        ready = bool(weights)
        detail = "Gewichte vorhanden" if ready else "Nicht heruntergeladen"
    return ready, total, detail


def download_catalog_model(model_id: str, *, status_callback: StatusCallback = None,
                          token: str | None = None, cancel_event=None) -> Path:
    """Download selected model files into the central folder, one file at a time.

    This is resumable: existing files with matching Hub metadata sizes are reused.
    It downloads model assets only, never executable code or whole demos.
    """
    _check_cancel(cancel_event)
    root = user_models_root()
    if model_id == "basic_pitch":
        return _download_basic_pitch_model(root, status_callback=status_callback, cancel_event=cancel_event)
    repo_id, target, repo_type, kind = _catalog_entry(model_id, root)
    target.mkdir(parents=True, exist_ok=True)
    _report(status_callback, f"Prüfe Downloadquelle: {repo_id} ...")
    try:
        from huggingface_hub import HfApi, hf_hub_download
    except Exception as exc:
        raise RuntimeError("huggingface_hub fehlt. Bitte MusicRipper-Abhängigkeiten aktualisieren.") from exc

    api = HfApi(token=token or None)
    try:
        info = api.repo_info(repo_id=repo_id, repo_type=repo_type, files_metadata=True, token=token or None)
    except Exception as exc:
        msg = str(exc)
        if "403" in msg or "gated" in msg.casefold() or "restricted" in msg.casefold():
            raise RuntimeError(f"HTTP 403: Zugang zu {repo_id} ist nicht freigegeben. Bitte Repository-Bedingungen bestätigen.") from exc
        if "404" in msg or "not found" in msg.casefold():
            raise RuntimeError(f"Repository nicht gefunden: {repo_id} ({repo_type}).") from exc
        raise RuntimeError(f"Downloadquelle nicht erreichbar: {msg}") from exc

    filenames: list[str] = []
    sizes: dict[str, int] = {}
    for sibling in getattr(info, "siblings", []) or []:
        name = str(getattr(sibling, "rfilename", "") or "")
        if not name or name.startswith((".git/", "examples/", "demo/", "assets/")):
            continue
        suffix = Path(name).suffix.lower()
        if kind == "asr" and suffix in {".safetensors", ".bin", ".json", ".model", ".txt", ".yaml", ".yml"}:
            if name.casefold().startswith(("readme", "license", "examples/", "demo/")):
                continue
            filenames.append(name)
        elif kind == "whisper" and name in {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt",
                                                  "vocabulary.json", "preprocessor_config.json"}:
            filenames.append(name)
        elif kind == "mastering" and suffix in {".pt", ".pth", ".bin", ".safetensors", ".onnx", ".json", ".npy"}:
            filenames.append(name)
        try:
            sizes[name] = int(getattr(sibling, "size", 0) or 0)
        except (ValueError, TypeError):
            sizes[name] = 0
    filenames = sorted(set(filenames))
    if not filenames:
        raise RuntimeError(f"Repository {repo_id} lieferte keine passenden Modell-Dateien.")

    total_size = sum(sizes.get(n, 0) for n in filenames)
    already = sum(sizes.get(n, (target / n).stat().st_size if (target / n).is_file() else 0)
                  for n in filenames if (target / n).is_file())
    _report(status_callback, f"{len(filenames)} Dateien · Gesamt {total_size / (1024**3):.2f} GB · bereits vorhanden {already / (1024**3):.2f} GB")
    cumulative_bytes = already
    from tqdm.auto import tqdm as _tqdm
    for index, name in enumerate(filenames, start=1):
        _check_cancel(cancel_event)
        local = target / name
        expected = sizes.get(name, 0)
        if local.is_file() and (expected == 0 or local.stat().st_size == expected):
            _report(status_callback, f"DOWNLOAD_PROGRESS|{int(100 * index / len(filenames))}|Bereits vorhanden: {name} ({index}/{len(filenames)})")
            continue
        file_base = cumulative_bytes
        file_size = max(0, expected)
        _report(status_callback, f"DOWNLOAD_PROGRESS|{int(100 * file_base / max(1, total_size))}|Lade Datei {index}/{len(filenames)}: {name}")
        class DownloadProgress(_tqdm):
            def update(self, n=1):
                _check_cancel(cancel_event)
                result = super().update(n)
                current = max(0, int(self.n))
                overall = file_base + current
                percent = int(min(100, 100 * overall / max(1, total_size)))
                _report(status_callback, f"DOWNLOAD_PROGRESS|{percent}|{name}: {current / (1024**2):.1f} / {file_size / (1024**2):.1f} MB · Datei {index}/{len(filenames)}")
                return result
        try:
            hf_hub_download(repo_id=repo_id, filename=name, repo_type=repo_type,
                            token=token or None, local_dir=str(target), tqdm_class=DownloadProgress)
        except ModelDownloadCancelled:
            raise
        except Exception as exc:
            msg = str(exc)
            if "403" in msg or "gated" in msg.casefold() or "restricted" in msg.casefold():
                raise RuntimeError(f"HTTP 403 beim Laden von {name}. Repository-Freigabe fehlt.") from exc
            raise RuntimeError(f"Download von {name} fehlgeschlagen: {msg}") from exc
        cumulative_bytes += expected or (local.stat().st_size if local.is_file() else 0)
        _report(status_callback, f"DOWNLOAD_PROGRESS|{int(100 * cumulative_bytes / max(1, total_size))}|Datei fertig: {name} ({index}/{len(filenames)})")
    _check_cancel(cancel_event)
    ready, byte_count, detail = model_download_state(model_id)
    if not ready:
        raise RuntimeError(f"Download beendet, Modellprüfung fehlgeschlagen: {detail}. Ziel: {target}")
    _report(status_callback, f"DOWNLOAD_PROGRESS|100|Modellprüfung bestanden · {byte_count / (1024**3):.2f} GB gespeichert")
    return target
