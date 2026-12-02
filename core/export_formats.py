"""Ausgabeformate für fertige Stem-Dateien (WAV bleibt das interne Arbeitsformat)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from core.audio_io import AudioToolError, get_ffmpeg_path

OUTPUT_FORMATS = {
    "wav": "WAV · 24 Bit (verlustfrei, groß)",
    "flac": "FLAC · verlustfrei (ca. 50 % kleiner)",
    "mp3": "MP3 · 320 kbit/s (klein, verlustbehaftet)",
}


def convert_audio_file(source: str | Path, fmt: str, *, mp3_bitrate: str = "320k",
                       remove_source: bool = True) -> Path:
    """Konvertiere eine WAV-Datei in FLAC oder MP3 (lokal mit FFmpeg)."""
    fmt = fmt.lower().strip()
    src = Path(source)
    if fmt == "wav":
        return src
    if fmt not in OUTPUT_FORMATS:
        raise ValueError(f"Unbekanntes Ausgabeformat: {fmt}")
    if not src.is_file():
        raise FileNotFoundError(src)
    dst = src.with_suffix("." + fmt)
    if dst == src:
        return src
    codec = ["-c:a", "flac"] if fmt == "flac" else ["-c:a", "libmp3lame", "-b:a", mp3_bitrate]
    command = [get_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
               "-map", "0:a:0", "-vn", *codec, str(dst)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
        dst.unlink(missing_ok=True)
        raise AudioToolError(f"Konvertierung nach {fmt.upper()} fehlgeschlagen: {result.stderr.strip()}")
    if remove_source:
        src.unlink(missing_ok=True)
    return dst


def convert_stem_folder(folder: str | Path, fmt: str, *, mp3_bitrate: str = "320k") -> list[Path]:
    """Konvertiere alle öffentlichen WAV-Stems eines Ordners (``_internal`` bleibt unberührt)."""
    fmt = fmt.lower().strip()
    root = Path(folder)
    if fmt == "wav" or not root.is_dir():
        return []
    converted: list[Path] = []
    for wav in sorted(root.glob("*.wav")):
        converted.append(convert_audio_file(wav, fmt, mp3_bitrate=mp3_bitrate))
    return converted
