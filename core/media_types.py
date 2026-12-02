"""Leichtgewichtige Medientyp-Konstanten (ohne soundfile/numpy), auch von der Oberfläche beim Start nutzbar."""
from __future__ import annotations

from pathlib import Path

# Eine einzige Quelle der Wahrheit für alle unterstützten Dateitypen. Die
# Oberfläche (Dateidialog, Drag & Drop, Ordnerimport) und prepare_audio()
# verwenden dieselben Listen – früher akzeptierte die Warteschlange z. B. .wma,
# das später in prepare_audio() abgelehnt wurde.
AUDIO_EXTENSIONS = frozenset({
    ".wav", ".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wma", ".aiff", ".aif",
})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm"})
SUPPORTED_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS


def is_video_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def is_supported_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


def format_duration(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "–:––"
    total = int(round(seconds))
    if total < 3600:
        return f"{total // 60}:{total % 60:02d}"
    return f"{total // 3600}:{(total % 3600) // 60:02d}:{total % 60:02d}"
