
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import soundfile as sf

from core.media_types import (AUDIO_EXTENSIONS, SUPPORTED_EXTENSIONS, VIDEO_EXTENSIONS,  # noqa: F401
                             format_duration, is_supported_file, is_video_file)

SAMPLE_RATE = 44100
CHANNELS = 2
REFERENCE_SECONDS = 180


class AudioToolError(RuntimeError):
    """Raised when audio conversion fails."""


def get_ffmpeg_path() -> str:
    """Find system FFmpeg or the locally installed imageio-ffmpeg binary."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            return bundled
    except Exception as exc:
        raise AudioToolError(
            "FFmpeg konnte nicht gefunden werden."
        ) from exc

    raise AudioToolError(
        "FFmpeg fehlt. Installiere FFmpeg oder bündele es mit MusicRipper."
    )


def _run_ffmpeg(arguments: list[str]) -> None:
    command = [
        get_ffmpeg_path(),
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        *arguments,
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    if result.returncode != 0:
        raise AudioToolError(
            f"FFmpeg-Fehler:\n{result.stderr.strip()}"
        )


def export_first_three_minutes(
    input_wav: str | Path,
    output_mp3: str | Path,
    max_seconds: int = REFERENCE_SECONDS,
) -> Path:
    """Export from exactly 00:00, limited to the first 180 seconds."""
    source = Path(input_wav).expanduser().resolve()
    destination = Path(output_mp3).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if not 1 <= max_seconds <= REFERENCE_SECONDS:
        raise ValueError("Die Referenzdauer muss zwischen 1 und 180 Sekunden liegen.")

    destination.parent.mkdir(parents=True, exist_ok=True)

    _run_ffmpeg([
        "-i", str(source),
        "-t", str(max_seconds),
        "-map", "0:a:0",
        "-vn",
        "-ac", str(CHANNELS),
        "-ar", str(SAMPLE_RATE),
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(destination),
    ])

    if not destination.is_file() or destination.stat().st_size == 0:
        raise AudioToolError("Der MP3-Export wurde nicht erstellt.")

    return destination



def extract_audio_to_mp3(
    video_path: str | Path,
    output_mp3: str | Path,
    *,
    mp3_bitrate: str = "320k",
    status_callback=None,
) -> Path:
    """Extract the first audio stream from a local video file to a high-quality MP3.

    The video is never uploaded or modified. The extracted MP3 is stored next to
    the song's other outputs and becomes the canonical audio source for the
    remaining MusicRipper pipeline.
    """
    source = Path(video_path).expanduser().resolve()
    destination = Path(output_mp3).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.suffix.lower() not in VIDEO_EXTENSIONS:
        raise ValueError(f"Keine unterstützte Videodatei: {source.suffix}")
    if mp3_bitrate not in {"192k", "256k", "320k"}:
        raise ValueError("MP3-Bitrate muss 192k, 256k oder 320k sein.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.unlink(missing_ok=True)
    if status_callback:
        status_callback(f"Extrahiere lokal die Audiospur aus {source.name} ...")
    try:
        _run_ffmpeg([
            "-i", str(source),
            "-map", "0:a:0",
            "-vn", "-sn", "-dn",
            "-ac", str(CHANNELS),
            "-ar", str(SAMPLE_RATE),
            "-c:a", "libmp3lame",
            "-b:a", mp3_bitrate,
            "-id3v2_version", "3",
            str(destination),
        ])
    except AudioToolError as exc:
        detail = str(exc)
        lowered = detail.casefold()
        if any(marker in lowered for marker in (
            "matches no streams", "does not contain any stream",
            "stream map '0:a:0'", "could not find codec parameters for stream",
        )):
            raise AudioToolError(
                f"Die Videodatei '{source.name}' enthält keine lesbare Audiospur. "
                "Bitte prüfe, ob im MP4 tatsächlich Ton enthalten ist."
            ) from exc
        raise

    if not destination.is_file() or destination.stat().st_size <= 128:
        destination.unlink(missing_ok=True)
        raise AudioToolError("Die Audiospur konnte nicht als MP3 gespeichert werden.")
    return destination

def prepare_audio(
    input_path: str | Path,
    output_wav: str | Path,
    snippet_mp3: str | Path | None = None,
    *,
    loudness_target: float | None = -16.0,
) -> dict:
    """Convert audio to stereo 44.1 kHz WAV; optionally normalize and export a preview."""
    source = Path(input_path).expanduser().resolve()
    destination = Path(output_wav).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Nicht unterstütztes Audioformat: {source.suffix}")

    destination.parent.mkdir(parents=True, exist_ok=True)

    arguments = [
        "-i", str(source),
        "-map", "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-ac", str(CHANNELS),
        "-ar", str(SAMPLE_RATE),
    ]
    if loudness_target is not None:
        if not -30.0 <= float(loudness_target) <= -8.0:
            raise ValueError("Normalisierungsziel muss zwischen -30 und -8 LUFS liegen.")
        arguments += ["-af", f"loudnorm=I={float(loudness_target):.1f}:TP=-1.5:LRA=11"]
    arguments += ["-c:a", "pcm_s24le", str(destination)]
    _run_ffmpeg(arguments)

    if not destination.is_file():
        raise AudioToolError("Die WAV-Datei wurde nicht erstellt.")

    info = sf.info(str(destination))

    if snippet_mp3 is not None:
        export_first_three_minutes(destination, snippet_mp3)

    return {
        "wav": str(destination),
        "snippet": str(Path(snippet_mp3).resolve()) if snippet_mp3 else None,
        "duration_seconds": float(info.duration),
        "sample_rate": info.samplerate,
        "channels": info.channels,
    }


def probe_duration_seconds(path: str | Path, timeout: float = 15.0) -> float | None:
    """Lese die Laufzeit einer Audio-/Videodatei über FFmpeg (ohne Dekodierung).

    Gibt ``None`` zurück, wenn die Dauer nicht ermittelt werden kann. Die Funktion
    wird für die Warteschlangenanzeige verwendet und darf die Oberfläche nie
    zum Absturz bringen.
    """
    import re

    try:
        result = subprocess.run(
            [get_ffmpeg_path(), "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError, AudioToolError):
        return None
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr or "")
    if not match:
        return None
    hours, minutes, seconds = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return hours * 3600 + minutes * 60 + seconds
