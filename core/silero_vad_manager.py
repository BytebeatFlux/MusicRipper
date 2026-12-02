"""On-demand, checksum-verified Silero VAD asset management.

The Silero model is a third-party model weight, not application code. It must
never be bundled in the repository, PyInstaller output, or installer. It is
stored only in the user's selected model library after explicit consent.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Callable

import requests

from core.model_paths import user_models_root

SILERO_VAD_MODEL_ID = "silero-vad-v6"
SILERO_VAD_FILENAME = "silero_vad_v6.onnx"
SILERO_VAD_VERSION = "6.2.3"
SILERO_VAD_URL = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "5cd7945676eb32225748052e2e6a0580e4686a08/"
    "src/silero_vad/data/silero_vad.onnx"
)
SILERO_VAD_SHA256 = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
SILERO_VAD_LICENSE = "MIT"
_MAX_MODEL_BYTES = 16 * 1024 * 1024


class SileroVADError(RuntimeError):
    """Base error for the separately managed Silero VAD asset."""


class SileroVADConsentRequired(SileroVADError):
    """Raised when the model is missing and the caller did not allow downloads."""


def silero_vad_path(models_root: str | os.PathLike[str] | None = None) -> Path:
    """Return the model path below the user's selected model-library root."""
    root = Path(models_root) if models_root is not None else user_models_root()
    return root.expanduser() / "Transcription" / "SileroVAD" / SILERO_VAD_FILENAME


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_silero_vad_model(
    models_root: str | os.PathLike[str] | None = None,
) -> tuple[bool, int, str, Path]:
    """Return integrity status, byte size, detail text, and the canonical path."""
    path = silero_vad_path(models_root)
    if not path.is_file():
        return False, 0, "Nicht heruntergeladen", path
    try:
        size = path.stat().st_size
        if size <= 0 or size > _MAX_MODEL_BYTES:
            return False, size, "Ungültige Dateigröße", path
        actual = _sha256_file(path)
    except OSError as exc:
        return False, 0, f"Nicht lesbar: {type(exc).__name__}", path
    if actual != SILERO_VAD_SHA256:
        return False, size, "SHA-256 stimmt nicht mit dem offiziellen Modell überein", path
    return True, size, f"Installiert · Silero VAD {SILERO_VAD_VERSION} · SHA-256 geprüft", path


def ensure_silero_vad_model(
    models_root: str | os.PathLike[str] | None = None,
    *,
    allow_download: bool = False,
    status_callback: Callable[[str], None] | None = None,
    cancel_event=None,
) -> Path:
    """Return a verified user-library model, downloading only after consent.

    ``allow_download`` must come from MusicRipper's explicit missing-model
    confirmation. Downloads use a temporary file and become visible only after
    the expected SHA-256 digest has been verified.
    """
    installed, _size, detail, target = inspect_silero_vad_model(models_root)
    if installed:
        return target
    if not allow_download:
        raise SileroVADConsentRequired(
            "Das separate Silero-VAD-Modell fehlt oder ist beschädigt. "
            "Bitte den Modell-Download im MusicRipper-Dialog ausdrücklich erlauben. "
            f"Lizenz: MIT · Version {SILERO_VAD_VERSION}."
        )

    if cancel_event is not None and cancel_event.is_set():
        raise SileroVADError("Silero-VAD-Download wurde abgebrochen.")

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".download")
    try:
        if status_callback:
            status_callback(
                f"Lade Silero VAD {SILERO_VAD_VERSION} separat in den Modellordner "
                "(MIT-Lizenz, SHA-256-Prüfung) ..."
            )
        digest = hashlib.sha256()
        total = 0
        with requests.get(SILERO_VAD_URL, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            with temporary.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    if cancel_event is not None and cancel_event.is_set():
                        raise SileroVADError("Silero-VAD-Download wurde abgebrochen.")
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > _MAX_MODEL_BYTES:
                        raise SileroVADError("Silero-VAD-Datei überschreitet die erlaubte Maximalgröße.")
                    digest.update(chunk)
                    handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())

        actual = digest.hexdigest()
        if actual != SILERO_VAD_SHA256:
            raise SileroVADError(
                "Silero-VAD-Download verworfen: SHA-256-Prüfung fehlgeschlagen "
                f"(erhalten: {actual})."
            )
        if total <= 0:
            raise SileroVADError("Silero-VAD-Download ist leer.")
        os.replace(temporary, target)
        if status_callback:
            status_callback(
                f"Silero VAD {SILERO_VAD_VERSION} installiert · "
                f"{total / (1024 * 1024):.2f} MB · SHA-256 geprüft."
            )
        return target
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def configure_faster_whisper_vad(model_path: str | os.PathLike[str]) -> None:
    """Point faster-whisper's VAD loader to the separately stored model.

    faster-whisper 1.2.1 resolves the fixed ``silero_vad_v6.onnx`` filename
    through ``faster_whisper.vad.get_assets_path``. Override that package-local
    asset directory before its first VAD use; no model is copied into the app.
    """
    path = Path(model_path).expanduser().resolve()
    if not path.is_file():
        raise SileroVADError(f"Silero-VAD-Modell nicht gefunden: {path}")
    try:
        import faster_whisper.vad as vad_module
    except Exception as exc:
        raise SileroVADError(
            f"faster-whisper VAD-Komponente konnte nicht geladen werden: {type(exc).__name__}: {exc}"
        ) from exc

    loader = getattr(vad_module, "get_vad_model", None)
    if not callable(loader) or not hasattr(loader, "cache_clear"):
        raise SileroVADError(
            "Die installierte faster-whisper-Version besitzt nicht die erwartete VAD-Schnittstelle. "
            "Bitte MusicRipper-Abhängigkeiten aktualisieren."
        )
    vad_module.get_assets_path = lambda: str(path.parent)
    loader.cache_clear()
